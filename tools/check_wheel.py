"""Build and smoke-test the reconstruction wheel using local build dependencies."""
from hashlib import sha256
import os
from pathlib import Path
from shutil import copy2, copytree, ignore_patterns
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


def main():
    env = dict(os.environ, PIP_CONFIG_FILE=os.devnull)
    env.pop('PYTHONPATH', None)
    env.pop('PYTHONHOME', None)
    # Use the earliest ZIP timestamp by default; release automation can supply its own epoch.
    env.setdefault('SOURCE_DATE_EPOCH', '315532800')
    with TemporaryDirectory(prefix='liutls-wheel-check-') as folder:
        work = Path(folder)
        output = work / 'output'
        site = work / 'site'
        source = work / 'source'
        source.mkdir()
        for config in ('pyproject.toml', 'setup.cfg'):
            copy2(ROOT / config, source / config)
        copytree(ROOT / 'src', source / 'src',
                 ignore=ignore_patterns('__pycache__', '*.pyc', '*.egg-info'))

        def pip(*args):
            subprocess.run([sys.executable, '-I', '-m', 'pip', '--isolated',
                            '--disable-pip-version-check', *args],
                           cwd=work, env=env, check=True)

        pip('wheel', '--no-deps', '--no-build-isolation', '--no-index',
            '--no-cache-dir', str(source), '-w', str(output))
        wheels = list(output.glob('*.whl'))
        if len(wheels) != 1 or not wheels[0].name.endswith('-py3-none-any.whl'):
            raise RuntimeError('Expected exactly one pure Python reconstruction wheel')
        wheel = wheels[0]
        with ZipFile(wheel) as archive:
            members = archive.namelist()
            if (archive.testzip() is not None or 'liutls/__init__.py' not in members
                    or any(not (name.startswith('liutls/') and name.endswith('.py')
                                or name.partition('/')[0].endswith('.dist-info'))
                           for name in members)):
                raise RuntimeError('Unexpected wheel inventory or invalid ZIP data')
        pip('install', '--no-deps', '--no-index', '--no-cache-dir',
            '--target', str(site), str(wheel))
        smoke = '''
import sys
from pathlib import Path
from importlib.metadata import version
site = Path(sys.argv[1])
sys.path.insert(0, str(site))
import liutls
assert Path(liutls.__file__).resolve().parent == site / 'liutls'
assert version('liutls-reconstruction') == liutls.__version__
prepared = liutls.Request('get', 'http://example.test/', params={'id': 1}).prepare()
assert prepared.method == 'GET' and prepared.path_url == '/?id=1'
with liutls.Session(trust_env=False) as session:
    assert session.http_version == 'auto'
'''
        subprocess.run([sys.executable, '-I', '-c', smoke, str(site.resolve())],
                       cwd=work, env=env, check=True)
        print(f'{wheel.name}: sha256={sha256(wheel.read_bytes()).hexdigest()}')


if __name__ == '__main__':
    main()
