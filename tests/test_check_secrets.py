"""The secret scan must stay a real check: planted secrets fail, look-alikes and placeholders pass, and output never
echoes a value."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import check_secrets  # noqa: E402

# Built at run time, never as adjacent literals, so this file holds no secret-shaped string.
GH = "".join(["gh", "p_", "A1b2" * 10])
PAT = "".join(["github", "_pat_", "Z9" * 20])
ANT = "".join(["sk-", "ant-", "api03-", "Xy7Kq2" * 5])
AWS = "".join(["AK", "IA", "ABCDEFGHIJKLMNOP"])
KEY = "".join(["-----BEGIN ", "RSA PRIVATE KEY-----"])
LONG = "q7Wz" * 8
SCRIPT = str(ROOT / "scripts" / "check_secrets.py")


def run(tmp_path, files):
    for rel, text in files.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    return sorted((h["rule"], h["file"]) for h in check_secrets.scan(tmp_path))


def test_planted_secrets_fail(tmp_path):
    hits = run(tmp_path, {"a.py": f"T = '{GH}'\n", "b.md": f"{PAT}\n", "c.txt": f"id {AWS}\n", "d.pem": f"{KEY}\n",
                          "e.env.example": f"api_key = {LONG}\n", "f.py": f"K = '{ANT}'\n"})
    assert hits == [("anthropic_api_key", "f.py"), ("assigned_secret", "e.env.example"), ("aws_access_key", "c.txt"),
                    ("github_pat", "b.md"), ("github_token", "a.py"), ("openai_api_key", "f.py"),
                    ("private_key", "d.pem")]


def test_split_literals_are_joined_only_when_adjacent(tmp_path):
    half = len(GH) // 2
    split = f'T = "{GH[:half]}" "{GH[half:]}"\n'
    plus = f"T = '{GH[:half]}' + '{GH[half:]}'\n"
    apart = 'h["Authorization"] == "Bearer sk-or-v1-testkey123" and b["model"] == "x"\n'
    assert run(tmp_path, {"s.py": split, "p.py": plus, "ok.py": apart}) == [("github_token", "p.py"),
                                                                           ("github_token", "s.py")]


def test_placeholders_short_values_env_refs_and_calls_pass(tmp_path):
    text = ("password = changeme\ntoken: short\nsecret = ${{ secrets.X_TOKEN_FROM_THE_STORE }}\n"
            "api_key = example-value-for-docs-only\ntoken = srv.token_path.read_text().strip()\n")
    assert run(tmp_path, {"cfg.py": text}) == []


def test_an_allowed_fixture_line_is_scanned_again_once_edited(tmp_path):
    line = next(ln for ln in (ROOT / "tests" / "test_security.py").read_text().splitlines()
                if ln.startswith("AWS_KEY = "))
    assert run(tmp_path, {"t.py": line + "\n"}) == []
    assert run(tmp_path, {"t.py": line + f"  # {AWS}\n"}) == [("aws_access_key", "t.py")]


def test_binary_and_skipped_dirs_are_ignored(tmp_path):
    (tmp_path / "blob.bin").write_bytes(b"\0" + GH.encode())
    assert run(tmp_path, {".venv/lib/x.py": GH, "runs/r.txt": GH}) == []


def test_cli_exit_codes_and_no_echo(tmp_path):
    (tmp_path / "leak.txt").write_text(f"x {GH}\n")
    bad = subprocess.run([sys.executable, "-I", SCRIPT, "--root", str(tmp_path)], capture_output=True, text=True)
    assert bad.returncode == 1 and "leak.txt:1 [github_token]" in bad.stdout and GH not in bad.stdout + bad.stderr
    (tmp_path / "leak.txt").write_text("clean\n")
    good = subprocess.run([sys.executable, "-I", SCRIPT, "--root", str(tmp_path)], capture_output=True, text=True)
    assert good.returncode == 0 and good.stdout.strip().endswith("PASS")
    missing = subprocess.run([sys.executable, "-I", SCRIPT, "--root", str(tmp_path / "nope")],
                             capture_output=True, text=True)
    assert missing.returncode == 2


def test_this_repo_is_clean():
    assert check_secrets.scan(ROOT) == []
