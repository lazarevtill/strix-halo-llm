"""Check four-worker grouping without a server or client."""
from itertools import permutations
import json
import unittest

from four_snapshots import distinct_bytes, split_four
from shared_context import split_snapshots
from replay_snapshots import compare_four


class FourTests(unittest.TestCase):
    def layout(self, snapshots):
        common, tails = split_four(snapshots)
        base, old = split_snapshots(snapshots, group_related=True)
        self.assertEqual(common, base)
        self.assertLessEqual(distinct_bytes(tails), distinct_bytes(old))
        for files, tail in zip(snapshots, tails, strict=True):
            records = [json.loads(line) for line in (common + tail).split("\n") if line]
            self.assertEqual(len(records), len(files))
            self.assertEqual(dict(records), files)
        return tails

    def test_character_boundaries(self):
        texts = ["", "a", "a", "aÆ", "aÇ", "aÆ🙂", "b\n"]
        prefixes = {s[:i] for s in texts for i in range(1, len(s) + 1)}
        self.assertEqual(distinct_bytes(texts), sum(len(p[-1].encode()) for p in prefixes))

    def test_ties_missing_files_and_empty_workers(self):
        for workers in ([{}] * 4, [{"a": ""}] * 4, [{}, {"x": ""}, {"a": "b"}, {}],
                        [{"a": str(i), "b": str(i)} for i in range(4)]):
            self.assertEqual(self.layout(workers), split_snapshots(workers, group_related=True)[1])
        for workers in ([], [{}] * 3, [{}] * 5, [{}, {}, {}, {"": "body"}], [{}, {}, {}, {"x": 3}]):
            with self.assertRaises(ValueError):
                split_four(workers)

    def test_replay_skips_unrelated_and_repeated_versions(self):
        states = [{"src/a": str(i), "other": str(j)} for j, i in enumerate([0, 0, 1, 2, 3, 3, 4])]
        self.assertEqual(compare_four(states, "src")[:3], (5, 2, 0))
        self.assertEqual(compare_four(states, "missing"), (0, 0, 0, 0, 0))

    def test_nearby_edits_keep_their_owner(self):
        jobs = [{"common": "第一\n", "a": str(i), "b": str(i % 2),
                 "z": str(i // 2) * 1024 + str(i)} for i in range(4)]
        original = [d.copy() for d in jobs]
        target = self.layout(jobs)
        self.assertLess(distinct_bytes(target), distinct_bytes(split_snapshots(jobs, group_related=True)[1]))
        for order in permutations(range(4)):
            permuted = [dict(reversed(list(jobs[i].items()))) for i in order]
            self.assertEqual(self.layout(permuted), [target[i] for i in order])
        self.assertEqual(original, jobs)


if __name__ == "__main__":
    unittest.main()
