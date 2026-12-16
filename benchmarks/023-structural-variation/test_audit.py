"""Check that corruption of one record cannot pass the Spec 023 audit."""
from copy import deepcopy
import json
import unittest

from audit import DATA, check, observations


class AuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.device = json.loads((DATA / "parity.json").read_text())["device"]
        cls.preflight, cls.matrix = observations(DATA)

    def test_incomplete(self):
        for records in (self.matrix[:-1], self.matrix + [self.matrix[0]]):
            with self.assertRaises(ValueError):
                check(self.preflight, records, self.device)

    def test_swapped_or_changed_job(self):
        for path in ("job", "order", "build", "backend", "seed", "warmup",
                     "inputs.raw", "inputs.scored", "trace.history", "trace.front",
                     "timings.score_digest", "timings.variation.insertions", "submitted",
                     "elapsed_ns", "memory.after.peak_rss_bytes", "gpu.dispatches"):
            with self.subTest(path=path):
                rows = self.matrix.copy()
                rows[1] = deepcopy(rows[1])
                target = rows[1]
                *keys, field = path.split(".")
                for key in keys:
                    target = target[key]
                target[field] = 0 if target[field] else 1
                with self.assertRaises(ValueError):
                    check(self.preflight, rows, self.device)

    def test_preflight_history_must_match_matrix(self):
        before = deepcopy(self.preflight)
        for row in before[:8]:
            row["trace"]["history"] = "0000000000000000"
        with self.assertRaisesRegex(ValueError, "Parity mismatch"):
            check(before, self.matrix, self.device)


if __name__ == "__main__":
    unittest.main()
