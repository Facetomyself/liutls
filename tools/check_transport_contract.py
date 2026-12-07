"""Check that the typed transport boundary covers the pinned _core.pyi names."""
import ast
from pathlib import Path
from zipfile import ZipFile
ROOT=Path(__file__).resolve().parents[1]
EXPECTED_CLASSES={'CoreCookie','CoreTlsInfo','CoreBodyStream','CoreResponse','CoreSession'}
EXPECTED_FUNCS={'list_presets','runtime_pid'}
def names(source):
 t=ast.parse(source); return ({n.name for n in t.body if isinstance(n,ast.ClassDef)}, {n.name for n in t.body if isinstance(n,ast.FunctionDef)})
def main():
 rows=[]
 for wheel in sorted((ROOT/'wheels').glob('*.whl')):
  with ZipFile(wheel) as z: rows.append(names(z.read('liutls/_core.pyi').decode()))
 assert all(row==rows[0] for row in rows), 'platform stubs differ'
 actual=names((ROOT/'src/liutls/_transport_contract.py').read_text())
 missing=sorted(EXPECTED_CLASSES-actual[0]); print({'classes':sorted(actual[0]),'missing':missing,'stub_functions':sorted(rows[0][1])}); assert not missing
 assert EXPECTED_FUNCS==rows[0][1]
main()
