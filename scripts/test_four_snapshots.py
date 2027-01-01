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

    def test_partial_record_can_beat_an_identical_file(self):
        batch = [{"a": "", "b": "shared " * 64 + "X"}, {"a": ""}, {"b": "shared " * 64 + "Y"}]
        _, tails = split_snapshots(batch, align_edits=True)
        self.assertTrue(tails[0].startswith('["b"'))
        for n in (0, 1, 5):
            with self.assertRaises(ValueError):
                split_snapshots([{}] * n, align_edits=True)

    def test_prefix_boundaries(self):
        from os.path import commonprefix
        from shared_context import _shared_bytes

        for n in (0, 1, 63, 64, 65, 126, 127, 128, 129, 2000, 10001):
            prefix = "😀é\n" * (n // 3) + "a" * (n % 3)
            a = prefix + "Å" * 1300
            for b in [prefix, prefix + "Æ" * 1300, prefix + "Å", a, "z"]:
                self.assertEqual(_shared_bytes(a, b), len(commonprefix((a, b)).encode()))

    def test_edit_alignment_against_every_order(self):
        from itertools import product
        from random import Random

        rng = Random(507713)
        values = ["", "X", "x" * 16 + "A", "x" * 16 + "B", "𓊆", "𓊂", "X\n", "Æ", "π💻", "ab", "a"]
        for k in range(1750):
            n = 2 + k % 3
            batch = [{name: rng.choice(values) for name in rng.sample(["a", "ab", "d", "f"], rng.randrange(4))}
                     for _ in range(n)]
            if k % 17 == 0:
                batch[0] = dict(batch[1])
            choices = [permutations(json.dumps(x, ensure_ascii=False) + "\n" for x in d.items()) for d in batch]
            best = min(distinct_bytes(map("".join, order)) for order in product(*choices))
            common, tails = split_snapshots(batch, align_edits=True)
            self.assertEqual(distinct_bytes([common + t for t in tails]), best)
            for files, tail in zip(batch, tails, strict=True):
                records = [json.loads(x) for x in (common + tail).split("\n")[:-1]]
                self.assertEqual(len(records), len(files))
                self.assertEqual(dict(records), files)
            order = rng.sample(range(n), n)
            other = [dict(reversed(list(batch[i].items()))) for i in order]
            self.assertEqual(split_snapshots(other, align_edits=True), (common, [tails[i] for i in order]))


if __name__ == "__main__":
    unittest.main()
