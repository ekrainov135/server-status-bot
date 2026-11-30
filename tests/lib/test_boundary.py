"""The engine must stay reusable: nothing in `lib/` may import `app`."""

import ast
from pathlib import Path

LIB = Path(__file__).resolve().parents[2] / 'lib'


def _imports(path: Path) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module)
    return names


def test_lib_does_not_import_the_application():
    offenders = {
        str(path.relative_to(LIB)): sorted(n for n in _imports(path) if n.split('.')[0] == 'app')
        for path in LIB.rglob('*.py')
    }
    assert {k: v for k, v in offenders.items() if v} == {}


def test_engine_modules_use_relative_imports_of_each_other():
    """So the package can be moved under another name without edits."""
    offenders = {
        str(path.relative_to(LIB)): sorted(n for n in _imports(path) if n.startswith('lib.'))
        for path in (LIB / 'aiogram_keyboard').rglob('*.py')
    }
    assert {k: v for k, v in offenders.items() if v} == {}
