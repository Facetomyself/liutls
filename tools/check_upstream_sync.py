"""Record and validate the upstream main ref against the pinned reconstruction baseline."""
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / 'docs/evidence/baseline.json'

def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT, text=True).strip()

def main():
    baseline = json.loads(BASELINE.read_text())
    pinned = baseline['commit']
    upstream = git('rev-parse', 'origin/main')
    current = git('rev-parse', 'HEAD')
    delta = git('diff', '--stat', f'{pinned}..origin/main') or '(no upstream changes)'
    result = {'pinned_main': pinned, 'origin_main': upstream, 'current_reconstruction': current,
              'upstream_changed': upstream != pinned, 'delta': delta}
    print(json.dumps(result, indent=2))
    if upstream != pinned:
        raise SystemExit('upstream main changed: record new samples before implementation changes')

if __name__ == '__main__':
    main()
