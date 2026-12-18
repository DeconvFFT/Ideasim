"""No module or class body defines the same function or class name twice: in scripts/control_o22.py a second
`_ideas` (for rendering) replaced the first (for `collect`), so `collect` could not run, and nothing failed until
someone ran it (open-items C25). A test defined twice is the same trap: the first silently never runs.

The stdlib's intended rebinding passes: a property's setter, getter or deleter, `typing.overload` and
`singledispatch`'s `register`."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REBINDS = ("setter", "getter", "deleter", "overload", "register")


def _rebinds(node: ast.AST) -> bool:
    return any(ast.unparse(d).split("(")[0].rsplit(".", 1)[-1] in REBINDS for d in getattr(node, "decorator_list", []))


def _scan(body: list, where: str, found: list[str]) -> None:
    first: dict[str, int] = {}
    for node in body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if node.name in first and not _rebinds(node):
                found.append(f"{where}:{node.lineno} {node.name} (first at line {first[node.name]})")
            first.setdefault(node.name, node.lineno)
            if isinstance(node, ast.ClassDef):
                _scan(node.body, f"{where}::{node.name}", found)


def redefinitions(root: Path = ROOT) -> list[str]:
    found: list[str] = []
    for top in ("src", "scripts", "tests"):
        for f in sorted((root / top).rglob("*.py")):
            if "__pycache__" not in f.parts:
                _scan(ast.parse(f.read_text(encoding="utf-8")).body, f.relative_to(root).as_posix(), found)
    return found


def test_no_module_or_class_defines_a_function_or_class_name_twice():
    assert redefinitions() == []


def test_the_check_sees_a_second_def_in_a_module_and_a_class_and_lets_a_property_setter_pass(tmp_path):
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "a.py").write_text(
        "def f():\n    pass\n\n\ndef f(x):\n    pass\n\n\n"
        "class C:\n    def g(self):\n        pass\n\n    def g(self):\n        pass\n\n"
        "    @property\n    def p(self):\n        return 1\n\n    @p.setter\n    def p(self, v):\n        pass\n",
        encoding="utf-8")
    assert redefinitions(tmp_path) == ["scripts/a.py:5 f (first at line 1)", "scripts/a.py::C:13 g (first at line 10)"]
