from shared_context import split_snapshots
import json
import unittest


class SnapshotTest(unittest.TestCase):
    def test_no_stale_or_missing_files(self):
        variants = [
            {"src.py": "alpha", "same": "é\r\n", "old": "removed"},
            {"same": "é\r\n", "src.py": "beta"},
            {"new": "", "same": "é\r\n", "src.py": "beta"},
        ]
        common, tails = split_snapshots(variants)
        self.assertEqual(dict(map(json.loads, common.split("\n")[:-1])), {"same": "é\r\n"})
        for source, tail in zip(variants, tails):
            self.assertEqual(dict(map(json.loads, (common + tail).split("\n")[:-1])), source)

    def test_order_and_whitespace(self):
        a = {"b": "x", "a": "\na"}
        b = dict(reversed(list(a.items())))
        self.assertEqual(split_snapshots([a, b]), split_snapshots([b, a]))
        self.assertEqual(split_snapshots([a, b])[1], ["", ""])
        b["a"] = "a"
        self.assertNotIn('"a"', split_snapshots([a, b])[0])

    def test_invalid_input(self):
        for cases in ([], [{"": "text"}], [{"name": None}], [[]]):
            with self.assertRaises(ValueError):
                split_snapshots(cases)


if __name__ == "__main__":
    unittest.main()
