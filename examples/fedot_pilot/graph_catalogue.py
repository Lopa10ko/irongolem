import argparse
import hashlib
import json
from itertools import product
from pathlib import Path

PREPROCESSORS = ("scaling", "normalization", "poly_features")
CLASSIFIERS = ("logit", "knn")
EDIT_FAMILIES = ("replacement", "insertion", "removal", "branch")


def compact_json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def canonical_graph(graph):
    nodes = graph["nodes"]
    if not 2 <= len(nodes) <= 6:
        raise ValueError("A pipeline must have 2–6 nodes")
    if any(not isinstance(node["params"], dict) for node in nodes):
        raise ValueError("Operation parameters must be objects")
    names = [node["name"] for node in nodes]
    roots = [index for index, name in enumerate(names) if name in CLASSIFIERS]
    if len(roots) != 1 or any(name not in (*PREPROCESSORS, *CLASSIFIERS) for name in names):
        raise ValueError("A pipeline must have one classifier and only approved operations")
    root = roots[0]
    incoming = [[] for _ in nodes]
    for parent, child in graph["edges"]:
        if not (type(parent) is int and type(child) is int
                and 0 <= parent < len(nodes) and 0 <= child < len(nodes)
                and parent != root and parent not in incoming[child]):
            raise ValueError("Invalid pipeline edge")
        incoming[child].append(parent)
    if not 1 <= len(incoming[root]) <= 2 or len({names[p] for p in incoming[root]}) != len(incoming[root]):
        raise ValueError("Classifier parents must have distinct operation names")
    if any(len(parents) > 1 for index, parents in enumerate(incoming) if index != root):
        raise ValueError("A preprocessor may have at most one parent")
    nonlinear = [index for index, name in enumerate(names) if name == "poly_features"]
    if len(nonlinear) > 1 or (nonlinear and not incoming[nonlinear[0]]):
        raise ValueError("Polynomial features require a parent and may appear once")

    indices = {root: 0}
    for parent in sorted(incoming[root], key=names.__getitem__):
        path = set()
        while parent is not None:
            if parent in path or len(path) == 4:
                raise ValueError("Pipeline contains a cycle or exceeds depth five")
            path.add(parent)
            if parent not in indices:
                indices[parent] = len(indices)
            parent = incoming[parent][0] if incoming[parent] else None
    if len(indices) != len(nodes):
        raise ValueError("Every node must reach the classifier")
    return {
        "nodes": [{"name": names[index], "params": nodes[index]["params"]} for index in indices],
        "edges": sorted([indices[parent], indices[child]] for parent, child in graph["edges"]),
    }


def graph_digest(canonical):
    return hashlib.sha256(compact_json(canonical).encode()).hexdigest()


def canonical_id(graph):
    return graph_digest(canonical_graph(graph))


def graph_record(names, edges):
    indices = {node: index for index, node in enumerate(names)}
    return {
        "nodes": [{"name": name, "params": {}} for name in names.values()],
        "edges": [[indices[parent], indices[child]] for parent, child in edges],
    }


def starter_ids():
    starters = [
        graph_record({0: preprocessor, 1: classifier}, [(0, 1)])
        for preprocessor, classifier in product(PREPROCESSORS[:2], CLASSIFIERS)
    ] + [
        graph_record(dict(enumerate(("scaling", "poly_features", "logit"))), [(0, 1), (1, 2)]),
        graph_record(dict(enumerate(("scaling", "normalization", "knn"))), [(0, 2), (1, 2)]),
    ]
    return [canonical_id(graph) for graph in starters]


def pipeline_shapes():
    # Two upstream paths can share only a prefix because each preprocessor has at most one parent.
    for first_len in range(1, 5):
        first = tuple(range(1, first_len + 1))
        edges = set(zip(first, (*first[1:], 0)))
        yield first_len, edges
        for second_len in range(1, first_len + 1):
            for shared in range(second_len + 1):
                length = first_len + second_len - shared
                if length > 5 or first_len == second_len == shared:
                    continue
                second = first[:shared] + tuple(range(first_len + 1, length + 1))
                yield length, edges | set(zip(second, (*second[1:], 0)))


def edits(graph):
    names = {index: node["name"] for index, node in enumerate(graph["nodes"])}
    edges = {tuple(edge) for edge in graph["edges"]}
    root = 0
    new = len(names)
    for node in names:
        for operation in (CLASSIFIERS if node == root else PREPROCESSORS):
            if operation != names[node]:
                yield "replacement", names | {node: operation}, edges
    for upstream, downstream in edges:
        for operation in PREPROCESSORS:
            yield "insertion", names | {new: operation}, edges - {(upstream, downstream)} | {
                (upstream, new), (new, downstream),
            }
    preprocessors = set(names) - {root}
    for node in preprocessors:
        outgoing = {child for parent, child in edges if parent == node}
        incoming = {parent for parent, child in edges if child == node}
        yield "removal", {index: name for index, name in names.items() if index != node}, {
            (parent, child) for parent, child in edges if parent != node and child != node
        } | set(product(incoming, outgoing))
    parents = {parent for parent, child in edges if child == root}
    if len(parents) == 1:
        for node in preprocessors - parents:
            yield "branch", names, edges | {(node, root)}
        for operation in PREPROCESSORS:
            for upstream in (None, *preprocessors):
                tail = set() if upstream is None else {(upstream, new)}
                yield "branch", names | {new: operation}, edges | {(new, root)} | tail
    else:
        for dropped in parents:
            links = edges - {(dropped, root)}
            keep, pending = {root}, [root]
            while pending:
                node = pending.pop()
                for parent, child in links:
                    if child == node and parent not in keep:
                        keep.add(parent)
                        pending.append(parent)
            yield "branch", {index: names[index] for index in keep}, {
                (parent, child) for parent, child in links if parent in keep and child in keep
            }


def build_catalogue():
    graphs = {}
    for length, edges in pipeline_shapes():
        for operations in product(CLASSIFIERS, *([PREPROCESSORS] * length)):
            try:
                graph = canonical_graph(graph_record(dict(enumerate(operations)), edges))
            except ValueError:
                continue
            graphs[graph_digest(graph)] = graph
    neighbors = {}
    for graph_id, graph in graphs.items():
        destinations = {family: set() for family in EDIT_FAMILIES}
        for family, names, edges in edits(graph):
            try:
                destination = canonical_id(graph_record(names, edges))
            except ValueError:
                continue
            if destination != graph_id:
                if destination not in graphs:
                    raise ValueError(f"{family} from {graph_id} reaches an unlisted graph")
                destinations[family].add(destination)
        neighbors[graph_id] = {family: sorted(ids) for family, ids in destinations.items()}
    return {"version": 1, "graphs": graphs, "neighbors": neighbors, "starters": starter_ids()}


def parse_catalogue(data):
    catalogue = json.loads(data)
    graphs, neighbors = catalogue["graphs"], catalogue["neighbors"]
    if (catalogue["version"] != 1 or catalogue["starters"] != starter_ids()
            or len(graphs) != 1110 or graphs.keys() != neighbors.keys()
            or any(starter not in graphs for starter in catalogue["starters"])):
        raise ValueError("Invalid branching graph catalogue")
    for graph_id, graph in graphs.items():
        if (canonical_graph(graph) != graph or graph_digest(graph) != graph_id
                or any(node["params"] != {} for node in graph["nodes"])):
            raise ValueError(f"Invalid catalogue graph {graph_id}")
        families = neighbors[graph_id]
        if families.keys() != set(EDIT_FAMILIES) or not any(families.values()):
            raise ValueError(f"Invalid edit families for {graph_id}")
        for ids in families.values():
            if ids != sorted(set(ids)) or graph_id in ids or not graphs.keys() >= set(ids):
                raise ValueError(f"Invalid edit destinations for {graph_id}")
    return catalogue


def load_catalogue(path):
    return parse_catalogue(Path(path).read_bytes())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.write_text(compact_json(build_catalogue()) + "\n", encoding="utf-8")
    print(args.output)


if __name__ == "__main__":
    main()
