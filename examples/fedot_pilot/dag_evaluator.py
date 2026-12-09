import hashlib
from copy import deepcopy
from dataclasses import replace

import numpy as np
from fedot.core.data.merge.data_merger import DataMerger


def verify_branching_shape(nodes, edges):
    n = len(nodes)
    names = [node["name"] for node in nodes]
    if not 2 <= n <= 6 or names.count("poly_features") > 1:
        raise ValueError("Pipeline length or polynomial node count is outside the branching workload")
    parents = [[] for _ in nodes]
    roots = set(range(n))
    for parent, child in edges:
        if not (0 <= parent < n and 0 <= child < n) or parent in parents[child]:
            raise ValueError("Pipeline contains an invalid or repeated edge")
        parents[child].append(parent)
        roots.discard(parent)
    if len(roots) != 1:
        raise ValueError("Pipeline must have one classifier root")
    root, = roots
    if (names[root] not in ("logit", "knn") or len(parents[root]) not in (1, 2)
            or len({names[p] for p in parents[root]}) != len(parents[root])):
        raise ValueError("Invalid classifier root or root parents")
    for node in set(range(n)) - roots:
        if names[node] not in ("scaling", "normalization", "poly_features") or len(parents[node]) > 1:
            raise ValueError("Invalid preprocessing node or arity")
        if names[node] == "poly_features" and not parents[node]:
            raise ValueError("Polynomial features require an upstream preprocessor")
    visited = set()
    for parent in parents[root]:
        chain = set()
        while True:
            if parent in chain or len(chain) == 4:
                raise ValueError("Pipeline has a cycle or exceeds depth five")
            chain.add(parent)
            if not parents[parent]:
                break
            parent = parents[parent][0]
        visited.update(chain)
    if len(visited) + 1 != n:
        raise ValueError("Every node must reach the root")


def take_rows(output, positions):
    return replace(output, idx=np.asarray(output.idx)[positions], predict=output.predict[positions],
                   features=None if output.features is None else output.features[positions],
                   target=None if output.target is None else output.target[positions])


def align(output, expected):
    by_row = {row: index for index, row in enumerate(output.idx)}
    if len(by_row) != len(output.idx) or len(by_row) != len(expected) or set(by_row) != set(expected):
        raise ValueError("Parent rows do not match the unique expected IDs")
    return take_rows(output, [by_row[row] for row in expected])


def merge_parents(outputs, inputs, fitting):
    aligned = [align(output, inputs.idx) for output in outputs]
    for output in aligned:
        if fitting:
            if output.target is None or not np.array_equal(output.target.reshape(-1), inputs.target.reshape(-1)):
                raise ValueError("Parent output has conflicting fitting targets")
        elif output.target is not None:
            raise ValueError("Parent output contains scoring targets")
    return DataMerger.get(aligned).merge()


class DagExecution:
    def __init__(self, pipeline, *, trace=False, row_fault=None, before_fit=None):
        self.root = pipeline.root_node
        self.fitted = {}
        self.node_fits = 0
        self.root_fit_invoked = False
        self.node_predictions = 0
        self.root_matrices = {}
        self.shuffled_inputs = 0
        self.trace = trace
        self.row_fault = row_fault
        self.before_fit = before_fit

    def execute(self, inputs, *, fitting):
        if (inputs.target is None) == fitting:
            raise ValueError("Expected fitting targets" if fitting else "Input contains scoring targets")
        outputs = {}

        def visit(node):
            key = id(node)
            if key in outputs:
                return outputs[key]
            parents = sorted(node.nodes_from, key=lambda parent: parent.descriptive_id)
            if parents:
                parent_outputs = [deepcopy(visit(parent)) for parent in parents]
                if node is self.root and len(parents) == 2 and self.row_fault:
                    parent_outputs[0] = self.distort(parent_outputs[0], fitting)
                data = merge_parents(parent_outputs, inputs, fitting)
            else:
                data = deepcopy(inputs)
            if node is self.root and self.trace:
                features = np.asarray(data.features, dtype="<f8")
                self.root_matrices["fit" if fitting else "predict"] = {
                    "shape": list(features.shape),
                    "sha256": hashlib.sha256(features.tobytes()).hexdigest(),
                }
            if fitting:
                if self.before_fit is not None:
                    self.before_fit()
                self.node_fits += 1
                if node is self.root:
                    self.root_fit_invoked = True
                self.fitted[key], output = node.operation.fit(node.parameters, data)
            else:
                self.node_predictions += 1
                output = node.operation.predict(
                    self.fitted[key], data, params=node.parameters,
                    output_mode="labels" if node is self.root else "default",
                )
            outputs[key] = output
            return output

        output = visit(self.root)
        return align(output, inputs.idx)

    def distort(self, output, fitting):
        positions = np.arange(len(output.idx))
        if self.row_fault == "shuffle":
            self.shuffled_inputs += 1
            return take_rows(output, positions[::-1])
        if self.row_fault == "missing":
            return take_rows(output, positions[1:])
        if self.row_fault == "duplicate":
            positions[-1] = positions[0]
            return take_rows(output, positions)
        if self.row_fault == "fit_targets" and fitting:
            output.target = output.target + 1
        if self.row_fault == "score_targets" and not fitting:
            output.target = np.zeros(len(positions))
        return output
