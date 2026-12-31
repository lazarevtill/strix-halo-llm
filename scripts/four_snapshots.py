"""Arrange four complete snapshots from one authorized project for exact prefix reuse."""
from os.path import commonprefix

if __package__:
    from .shared_context import split_snapshots
else:
    from shared_context import split_snapshots


def distinct_bytes(texts):
    """Count UTF-8 bytes once per distinct text prefix, including partial records."""
    # Each string shares its longest earlier prefix with its sorted predecessor.
    previous = ""
    size = 0
    for text in sorted(texts):
        matched = len(commonprefix((previous, text)))
        size += len(text[matched:].encode("utf-8"))
        previous = text
    return size


def split_four(snapshots):
    """Try the three pairings. Keep whole-file grouping on ties and preserve worker order."""
    if len(snapshots) != 4:
        raise ValueError("Expected four unordered file snapshots")
    shared, best = split_snapshots(snapshots, group_related=True)
    common = {k for k, v in snapshots[0].items() if all(d.get(k) == v for d in snapshots)}
    rest = [{k: v for k, v in d.items() if k not in common} for d in snapshots]
    if all(len(d) <= 1 for d in rest):
        return shared, best

    cost = distinct_bytes(best)
    # Use canonical worker order so a tie between improvements survives reordering.
    ids = sorted(range(4), key=lambda i: sorted(rest[i].items()))
    for second in ids[1:]:
        candidate = [""] * 4
        others = [i for i in ids[1:] if i != second]
        for a, b in [(ids[0], second), others]:
            front, (left, right) = split_snapshots([rest[a], rest[b]], align_pair=True)
            candidate[a] = front + left
            candidate[b] = front + right
        size = distinct_bytes(candidate)
        if size < cost:
            best, cost = candidate, size
    return shared, best
