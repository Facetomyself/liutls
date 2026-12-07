"""Check pinned wheel size and digest without loading or importing vendor code."""
import hashlib
import json
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]


def verify(root, manifest):
    entries = manifest['wheels']
    paths = [row['path'] for row in entries]
    if len(paths) != 4 or len(set(paths)) != 4:
        raise ValueError('expected four distinct wheel paths')
    for name in paths:
        rel = PurePosixPath(name)
        if len(rel.parts) != 2 or rel.parts[0] != 'wheels' or rel.suffix != '.whl':
            raise ValueError(f'invalid wheel path: {name}')
    errors = []
    for row in entries:
        name = row['path']
        path = root / name
        if path.resolve().parent != (root / 'wheels').resolve() or not path.is_file():
            errors.append(f'{name}: missing or invalid path')
            continue
        h = hashlib.sha256()
        size = 0
        with path.open('rb') as fh:
            for buf in iter(lambda: fh.read(1024 * 1024), b''):
                size += len(buf)
                h.update(buf)
        if (size, h.hexdigest()) != (row['size'], row['sha256']):
            errors.append(f'{name}: size or SHA-256 mismatch')
    return errors


def main():
    manifest = json.loads((ROOT / 'docs/evidence/baseline.json').read_text())
    errors = verify(ROOT, manifest)
    print('\n'.join(errors) if errors else f"Verified 4 wheels against {manifest['commit']}")
    return int(bool(errors))


if __name__ == '__main__':
    raise SystemExit(main())
