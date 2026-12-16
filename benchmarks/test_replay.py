"""Check archived benchmark outputs without a GPU or a Rust build."""
from hashlib import sha256
import subprocess
import sys
import unittest

from replay import HERE, RELOCATIONS, expected_hash


class ReplayTests(unittest.TestCase):
    def test_only_the_recorded_file_and_hash_are_translated(self):
        for name, pins in RELOCATIONS.items():
            with self.subTest(name=name):
                path = HERE.parent / name
                current = sha256(path.read_bytes()).hexdigest()
                recorded = pins["recorded"]
                self.assertEqual(expected_hash(path, recorded), current)
                self.assertEqual(expected_hash(path, current), current)
                self.assertEqual(expected_hash(path, "0" * 64), "0" * 64)
                self.assertEqual(expected_hash(HERE / "other", recorded), recorded)

    def test_saved_reports(self):
        for number in range(17, 24):
            with self.subTest(number=number):
                script, = HERE.glob(f"{number:03}-*/audit.py")
                data = script.parent / "data"
                command = [sys.executable, "-B", str(script)]
                output = subprocess.check_output(command)
                if number >= 19:
                    self.assertEqual(output, (data / "summary.csv").read_bytes())
                if number >= 21:
                    overall = subprocess.check_output([*command, "--overall"])
                    self.assertEqual(overall, (data / "overall.json").read_bytes())


if __name__ == "__main__":
    unittest.main()
