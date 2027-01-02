from shared_context import advance_snapshot, prefix_bytes, split_snapshots
from itertools import permutations, product
import json
import unittest


class SnapshotTest(unittest.TestCase):
    def test_advance_keeps_complete_current_files(self):
        first = {"z": "last", "a": "v1", "gone": "\n", "c": "é\r\n"}
        state, text = advance_snapshot({}, first)
        self.assertEqual(text, split_snapshots([first])[0])
        current = {"b": "new", "z": "last", "a": "v2", "c": "é\r\n", "🧪": "a\u2028b"}
        advanced, wire = advance_snapshot(state, current)
        self.assertEqual(list(advanced), ["c", "z", "a", "b", "🧪"])
        self.assertEqual([json.loads(row) for row in wire.split("\n")[:-1]],
                         [[p, advanced[p]] for p in advanced])
        self.assertEqual(advanced, current)
        self.assertEqual(state, first)
        self.assertEqual((advanced, wire), advance_snapshot(advanced, current))
        self.assertEqual(advance_snapshot(advanced, {}), ({}, ""))
        for bad in ([], {"": "bad"}, {"p": None}):
            with self.assertRaises(ValueError):
                advance_snapshot(bad, first)
            with self.assertRaises(ValueError):
                advance_snapshot(first, bad)

    def test_new_references_follow_the_existing_snapshot(self):
        target = {"worker.py": "def run():\n    return 1\n"}
        state, first = advance_snapshot({}, target)
        state, second = advance_snapshot(state, {**target, "a.py": "é\n"})
        state, third = advance_snapshot(state, {**state, "0.py": "extra"})
        self.assertTrue(second.startswith(first) and third.startswith(second))
        self.assertEqual(list(state), ["worker.py", "a.py", "0.py"])
        self.assertEqual(dict(map(json.loads, third.split("\n")[:-1])), state)
        _, fourth = advance_snapshot(state, {**state, "worker.py": "return 2"})
        self.assertFalse(fourth.startswith(first))
        self.assertNotIn("return 1", fourth)

    def test_advance_favors_a_repeated_edit_but_can_lose_first(self):
        from os.path import commonprefix

        files = [{"a": "same header" + suffix, "b": "unchanged" * 20} for suffix in "123"]
        state, current, plain = {}, [], []
        for step in files:
            state, text = advance_snapshot(state, step)
            current.append(text)
            plain.append(split_snapshots([step])[0])
        self.assertLess(len(commonprefix(current[:2])), len(commonprefix(plain[:2])))
        self.assertGreater(len(commonprefix(current[1:])), len(commonprefix(plain[1:])))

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
        _, tails = split_snapshots(files, group_related=True)
        self.assertTrue(all(t.startswith('["api.h"') for t in tails))
        self.assertLess(prefix_bytes(tails), prefix_bytes(split_snapshots(files)[1]))

    def test_best_complete_file_prefixes(self):
        # Filename order separates every job. Frequency alone splits a large pair.
        files = [{"a": str(i), "lib": "本" * 64 if i % 2 else "x" * 96} for i in range(4)]
        for f in files[:3]:
            f["b"] = "shared"
        for batch in (files[:3], files, [files[0], files[0], files[1], {}]):
            possibilities = [
                list(permutations(json.dumps(pair, ensure_ascii=False) + "\n"
                                  for pair in sorted(f.items()))) for f in batch
            ]
            expected = min(prefix_bytes(map("".join, order)) for order in product(*possibilities))
            shared, tails = split_snapshots(batch, group_related=True)
            self.assertEqual(prefix_bytes([shared + t for t in tails]), expected)
            for fileset, tail in zip(batch, tails):
                records = list(map(json.loads, (shared + tail).split("\n")[:-1]))
                self.assertEqual(len(records), len(fileset))
                self.assertEqual(dict(records), fileset)
            for order in permutations(range(len(batch))):
                shuffled = [batch[i] for i in order]
                self.assertEqual(split_snapshots(shuffled, group_related=True),
                                 (shared, [tails[i] for i in order]))

    def test_larger_batch_preserves_fallback_and_filename_ties(self):
        batch = [{"a": str(i), "b": str(i % 2)} for i in range(5)]
        _, tails = split_snapshots(batch, group_related=True)
        self.assertTrue(all(t.startswith('["b"') for t in tails))
        different = [{"a": str(i), "b": str(i + 1)} for i in range(4)]
        self.assertEqual(split_snapshots(different, group_related=True),
                         split_snapshots(different))

    def test_only_complete_prefix_records_reuse_bytes(self):
        a, b = '["a", "é\u2028"]\n', '["b", "v"]\n'
        self.assertEqual(prefix_bytes([a, a + b, b]), len((a + b + b).encode("utf-8")))


if __name__ == "__main__":
    unittest.main()
