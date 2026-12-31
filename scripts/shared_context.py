"""Render an unordered, authorized snapshot before each worker's complete changed files."""
import json


def split_snapshots(snapshots):
    """Return a shared file block and a complete task-specific block for each snapshot."""
    if not snapshots:
        raise ValueError("At least one file snapshot is required")
    for files in snapshots:
        if not isinstance(files, dict) or not all(
            isinstance(name, str) and name and isinstance(body, str)
            for name, body in files.items()
        ):
            raise ValueError("Expected a mapping of nonempty file names to text")

    first = snapshots[0]
    same = {name for name in first if all(
        name in files and files[name] == first[name] for files in snapshots[1:]
    )}

    def block(files, names):
        return "".join(
            json.dumps([name, files[name]], ensure_ascii=False) + "\n"
            for name in sorted(names)
        )

    return block(first, same), [block(files, files.keys() - same) for files in snapshots]
