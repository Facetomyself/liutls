"""Compare pinned wheel exports with the reconstruction, without loading a vendor wheel."""
import ast
import json
from pathlib import Path
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


def archived_exports(archive_path):
    with ZipFile(archive_path) as wheel:
        module = ast.parse(wheel.read('liutls/__init__.py'), filename='liutls/__init__.py')
    for node in module.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == '__all__' for t in node.targets):
            names = ast.literal_eval(node.value)
            if not isinstance(names, (list, tuple)) or any(not isinstance(name, str) for name in names):
                raise ValueError(f'Malformed export declaration in {archive_path.name}')
            if len(set(names)) != len(names):
                raise ValueError(f'Duplicate exports in {archive_path.name}')
            return set(names)
    raise ValueError(f'Missing export declaration in {archive_path.name}')


def inventory(root, actual):
    manifest = json.loads((root / 'docs/evidence/baseline.json').read_text(encoding='utf-8'))
    archives = {row['path']: archived_exports(root / row['path']) for row in manifest['wheels']}
    reference = set.union(*archives.values())
    shared = set.intersection(*archives.values())
    return {
        'baseline': manifest['commit'],
        'reference_count': len(reference),
        'implemented': sorted(reference & actual),
        'missing': sorted(reference - actual),
        'additional': sorted(actual - reference),
        'platform_specific': {p: sorted(exports - shared) for p, exports in archives.items() if exports != shared},
    }


def main():
    sys.path.insert(0, str(ROOT / 'src'))
    import liutls

    actual = set(liutls.__all__)
    if not all(hasattr(liutls, name) for name in actual):
        raise RuntimeError('The reconstruction declares a missing attribute')
    print(json.dumps(inventory(ROOT, actual), indent=2))


if __name__ == '__main__':
    main()
