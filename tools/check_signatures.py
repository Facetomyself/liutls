"""Audit public callable names and parameter shapes against the pinned Python layer."""
import ast
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
MODULES = ('api', 'sessions', 'models', 'profiles')


def shape(node):
    args = node.args
    positional = [a.arg for a in args.posonlyargs + args.args]
    defaults = [None] * (len(positional) - len(args.defaults)) + [ast.unparse(d) for d in args.defaults]
    keyword_only = [(a.arg, None if d is None else ast.unparse(d)) for a, d in zip(args.kwonlyargs, args.kw_defaults)]
    return tuple(positional), tuple(defaults), tuple(keyword_only), args.vararg is not None, args.kwarg is not None


def declared(source, module):
    tree = ast.parse(source, filename=module)
    result = {}
    for node in tree.body:
        candidates = node.body if isinstance(node, ast.ClassDef) else (node,)
        for item in candidates:
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and not item.name.startswith('_'):
                result[(getattr(node, 'name', ''), item.name)] = shape(item)
    return result


def main():
    wheels = sorted((ROOT / 'wheels').glob('*.whl'))
    if len(wheels) != 4:
        raise RuntimeError('expected four pinned wheels')
    baseline = []
    for wheel in wheels:
        with ZipFile(wheel) as archive:
            baseline.append({module: declared(archive.read('liutls/' + module + '.py').decode(), module) for module in MODULES})
    reference = baseline[0]
    if any(item != reference for item in baseline[1:]):
        raise SystemExit('platform Python signatures differ')
    actual = {module: declared((ROOT / 'src/liutls' / (module + '.py')).read_text(), module) for module in MODULES}
    actual = {module: dict(value) for module, value in actual.items()}
    # The reconstruction splits response and shared session/profile methods into implementation helpers.
    response = declared((ROOT / 'src/liutls/_response.py').read_text(), '_response.py')
    actual['models'].update({(owner, name): value for (owner, name), value in response.items() if owner in {'Response', 'TlsInfo'}})
    shared = {name: value for (owner, name), value in actual['sessions'].items() if owner == '_BaseSession'}
    for concrete in ('Session', 'AsyncSession'):
        for name, value in shared.items(): actual['sessions'].setdefault((concrete, name), value)
    shared_specs = {name: value for (owner, name), value in actual['profiles'].items() if owner == '_Spec'}
    for concrete in ('TlsSpec', 'Http2Spec', 'Http3Spec'):
        for name, value in shared_specs.items(): actual['profiles'].setdefault((concrete, name), value)
    differences = {module: {'missing': sorted(set(reference[module]) - set(actual[module])),
                            'additional': sorted(key for key in set(actual[module]) - set(reference[module])
                                                if key[0] in {'api', 'models', 'profiles'} or (key[0] in {'Session', 'AsyncSession'} and key[1] != 'cookies')),
                            'changed': sorted(key for key in set(reference[module]) & set(actual[module])
                                              if reference[module][key] != actual[module][key])}
                   for module in MODULES}
    print(differences)
    if any(any(values.values()) for values in differences.values()):
        raise SystemExit('public signature audit failed')


if __name__ == '__main__':
    main()
