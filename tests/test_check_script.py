"""scripts/check.sh tests the checkout it lives in (C22).

In a git worktree whose .venv links to the main checkout's, the editable install imports ideasim from the main
checkout's src, so a gate that left the import path alone tested other code than the checkout's. Each test copies the
real check.sh and pyproject.toml into a tiny checkout under tmp_path, with a stub ideasim in its src, and runs it with
the current interpreter, whose installed ideasim (if any) lives elsewhere."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

OWN_SRC_TESTS = '''import os
import sys
from pathlib import Path

import ideasim

HERE = Path(__file__).resolve().parent.parent


def test_ideasim_comes_from_this_checkouts_src():
    assert Path(ideasim.__file__).resolve().is_relative_to(HERE / "src"), ideasim.__file__


def test_a_pythonpath_the_caller_set_is_kept_after_it():
    path = [Path(p).resolve() for p in sys.path if p]
    keep = os.environ.get("CALLER_SRC")
    assert keep is None or path.index(HERE / "src") < path.index(Path(keep).resolve()), sys.path
'''


def checkout(tmp_path: Path) -> Path:
    co = tmp_path / "checkout"
    (co / "scripts").mkdir(parents=True)
    shutil.copy(ROOT / "scripts" / "check.sh", co / "scripts" / "check.sh")
    shutil.copy(ROOT / "pyproject.toml", co / "pyproject.toml")
    (co / "src" / "ideasim").mkdir(parents=True)
    (co / "src" / "ideasim" / "__init__.py").write_text("")
    (co / "tests").mkdir()
    return co


def other_src(tmp_path: Path) -> Path:
    """A second ideasim, standing in for the main checkout's src that the editable install points at."""
    src = tmp_path / "other-checkout" / "src"
    (src / "ideasim").mkdir(parents=True)
    (src / "ideasim" / "__init__.py").write_text("")
    return src


def env_with(pythonpath: Path | None, **extra: str) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    if pythonpath is not None:
        env["PYTHONPATH"] = str(pythonpath)
    return {**env, "PY": sys.executable, **extra}


def gate(co: Path, env: dict[str, str], *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["bash", str(co / "scripts" / "check.sh"), *args], cwd=co.parent, env=env,
                          capture_output=True, text=True, timeout=120)


@pytest.mark.parametrize("callers_path", ["unset", "another ideasim"])
def test_check_sh_tests_the_checkout_it_lives_in_not_an_ideasim_installed_elsewhere(tmp_path, callers_path):
    co = checkout(tmp_path)
    (co / "tests" / "test_own_src.py").write_text(OWN_SRC_TESTS)
    other = other_src(tmp_path) if callers_path == "another ideasim" else None
    env = env_with(other, **({"CALLER_SRC": str(other)} if other else {}))
    found = subprocess.run([sys.executable, "-c", "import ideasim; print(ideasim.__file__)"], cwd=co, env=env,
                           capture_output=True, text=True)
    assert not found.stdout.strip() or not Path(found.stdout.strip()).resolve().is_relative_to(co.resolve()), \
        "the setup must make a plain import miss this checkout's src, or the test proves nothing"
    p = gate(co, env, "tests/test_own_src.py")
    assert p.returncode == 0 and "2 passed" in p.stdout, p.stdout + p.stderr


def test_check_sh_stops_before_the_tests_when_ideasim_would_still_come_from_elsewhere(tmp_path):
    co = checkout(tmp_path)
    (co / "tests" / "test_imports.py").write_text("import ideasim\n\n\ndef test_imports():\n    assert ideasim\n")
    (co / "ideasim.py").write_text("")  # a stray module at the root comes before src for `python -m pytest`
    p = gate(co, env_with(None))
    assert p.returncode != 0 and "passed" not in p.stdout, p.stdout + p.stderr
    assert "check.sh: ideasim imports from" in p.stderr and str(co.resolve() / "ideasim.py") in p.stderr, p.stderr
