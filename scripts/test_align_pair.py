"""Offline tests for ordering two complete text snapshots."""
from itertools import permutations, product
import json
import unittest

from shared_context import split_snapshots


def score(left, right):
    size = 0
    for a, b in zip(left, right):
        if a != b:
            break
        size += len(a.encode("utf-8"))
    return size


class PairTest(unittest.TestCase):
    def aligned(self, a, b):
        common, tails = split_snapshots([a, b], align_pair=True)
        self.assertEqual(common, split_snapshots([a, b])[0])
        self.assertEqual((common, tails[::-1]), split_snapshots([b, a], align_pair=True))
        self.assertEqual((common, tails), split_snapshots([a, b], group_related=True, align_pair=True))
        for snapshot, tail in zip([a, b], tails):
            entries = list(map(json.loads, (common + tail).split("\n")[:-1]))
            self.assertEqual(len(entries), len(snapshot))
            self.assertEqual(dict(entries), snapshot)
        return tails

    def test_late_edit_beats_filename_order(self):
        text = "void run();\n" * 200
        a = {"a.h": "3", "z.h": text + "one", "fixed": ""}
        b = {"fixed": "", "z.h": text + "two", "a.h": "4"}
        default = split_snapshots([a, b])
        self.assertEqual(default, split_snapshots([a, b], group_related=True))
        self.assertTrue(default[1][0].startswith('["a.h"'))
        tails = self.aligned(a, b)
        self.assertTrue(all(t.startswith('["z.h"') for t in tails))
        self.assertGreater(score(*tails), score(*default[1]))
        self.assertEqual(list(map(len, tails)), list(map(len, default[1])))

    def test_filename_ties_and_empty_tails(self):
        for a, b in [
            ({}, {}), ({"a": "one"}, {}), ({"a": ""}, {"a": "", "b": "x"}),
            ({"b": "1", "a": "1"}, {"a": "2", "b": "2"}),
        ]:
            self.assertEqual(self.aligned(a, b), split_snapshots([a, b])[1])
        for size in (0, 1, 3, 4):
            with self.assertRaises(ValueError):
                split_snapshots([{}] * size, align_pair=True)

    def test_best_serialized_prefix_without_splitting_files(self):
        for a, b in [
            ({"a": "one", "z": "abc-def", "b": "éé1"},
             {"z": "abc-dxy", "b": "éé2", "a": "other"}),
            ({"old": "", "long-a": "x", "f": "a"}, {"f": "b", "new": "", "long-b": "y"}),
            ({"a": "1234X", "x": "本本X"}, {"x": "本本Y", "a": "1234Y"}),
            ({"b": 'one"\n\u2028X', "a": "hi"}, {"a": "ho", "b": 'one"\n\u2028Y'}),
        ]:
            choices = [list(permutations(json.dumps(item, ensure_ascii=False) + "\n"
                                         for item in files.items())) for files in (a, b)]
            best = max(score("".join(x), "".join(y)) for x, y in product(*choices))
            tails = self.aligned(a, b)
            self.assertEqual(score(*tails), best)
            self.assertEqual(self.aligned(dict(reversed(list(a.items()))), b), tails)


if __name__ == "__main__":
    unittest.main()
