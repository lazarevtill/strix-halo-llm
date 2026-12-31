from shared_context import prefix_bytes, split_snapshots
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

    def test_related_pairs_keep_both_versions_and_missing_files(self):
        files = [{"all": "", "edit": str(i), "lib": str(i % 2)} for i in range(4)]
        files[1]["extra"] = "only here"
        common, tails = split_snapshots(files, group_related=True)
        self.assertEqual(common, '["all", ""]\n')
        self.assertTrue(split_snapshots(files)[1][0].startswith('["edit"'))
        for i, tail in enumerate(tails):
            self.assertTrue(tail.startswith(f'["lib", "{i % 2}"]\n'))
            self.assertEqual(dict(map(json.loads, (common + tail).splitlines())), files[i])
        self.assertEqual(split_snapshots(files[::-1], group_related=True),
                         (common, tails[::-1]))

    def test_popular_note_must_not_split_a_longer_pair_prefix(self):
        files = [{"api.h": str(i % 2) * 8192, "edit": str(i)} for i in range(4)]
        for worker in files[:3]:
            worker["note"] = "x"
        self.assertEqual(split_snapshots(files, group_related=True), split_snapshots(files))

    def test_only_complete_prefix_records_reuse_bytes(self):
        a, b = '["a", "é\u2028"]\n', '["b", "v"]\n'
        self.assertEqual(prefix_bytes([a, a + b, b]), len((a + b + b).encode("utf-8")))


if __name__ == "__main__":
    unittest.main()
