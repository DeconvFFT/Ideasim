"""The secret scan must stay a real check: planted secrets fail, look-alikes, placeholders and code that reads a
value pass, and output never echoes a value [G-207].

Template from ambition-verify. Copy next to the repo's tests (tests/test_check_secrets.py) with check_secrets.py
in scripts/ or tools/. Stdlib plus pytest: `python3 -m pytest -q tests/test_check_secrets.py` runs without the
project's requirements. test_this_repo_is_clean makes the scan part of the Verify command's test run.

Every fixture is built at run time so that no line of this file looks like a secret, even to scanners that join
all the quoted strings on a line: prefixes are case-folded with .upper() and key names are joined from pieces.
This repo's layer: the Anthropic rule, the wider call exemption, the allowed fixture lines and the extra skipped
folders.
"""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = next((d / "check_secrets.py" for d in (HERE, HERE.parent / "scripts", HERE.parent / "tools")
               if (d / "check_secrets.py").is_file()), None)
assert SCRIPT is not None, "check_secrets.py not found beside this test or in scripts/ or tools/"
REPO = SCRIPT.parent.parent
sys.path.insert(0, str(SCRIPT.parent))
import check_secrets  # noqa: E402

GH = "".join(["gh", "p_", "A1b2" * 10])
PAT = "".join(["github", "_pat_", "Z9" * 20])
AWS = ("ak" + "ia").upper() + "ABCDEFGHIJKLMNOP"
KEY = "-----BEGIN " + "rsa private key-----".upper()
LONG = "q7Wz" * 8
ANT = "".join(["sk", "-ant-", "api03-", "Xy7Kq2" * 5])
# Key names, joined so no source line reads as `name = value`.
AK, PW, TK, SC = "api" + "_key", "pass" + "word", "to" + "ken", "sec" + "ret"
AKC = "api" + "Key"


def run(tmp_path, files):
    for rel, text in files.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    return sorted((h["rule"], h["file"]) for h in check_secrets.scan(tmp_path))


def cli(*args):
    return subprocess.run([sys.executable, "-I", str(SCRIPT), *args], capture_output=True, text=True)


def test_planted_secrets_fail(tmp_path):
    hits = run(tmp_path, {"a.py": f"T = '{GH}'\n", "b.md": f"{PAT}\n", "c.txt": f"id {AWS}\n",
                          "d.pem": f"{KEY}\n", "e.env.example": f"{AK} {'='} {LONG}\n", "f.py": f"K = '{ANT}'\n"})
    assert hits == [("anthropic_api_key", "f.py"), ("assigned_secret", "e.env.example"), ("aws_access_key", "c.txt"),
                    ("github_pat", "b.md"), ("github_token", "a.py"), ("openai_api_key", "f.py"),
                    ("private_key", "d.pem")]


def test_split_literals_are_joined_only_when_adjacent(tmp_path):
    half = len(GH) // 2
    split = f'T = "{GH[:half]}" "{GH[half:]}"\n'
    plus = f"T = '{GH[:half]}' + '{GH[half:]}'\n"
    apart = 'h["Authorization"] == "Bearer short-test-value" and b["model"] == "x"\n'
    hits = run(tmp_path, {"s.py": split, "p.py": plus, "ok.py": apart})
    assert hits == [("github_token", "p.py"), ("github_token", "s.py")]


def test_placeholders_short_values_and_template_refs_pass(tmp_path):
    text = (f"{PW} = changeme\n{TK}: short\n{SC} = ${{{{ secrets.X_TOKEN_FROM_THE_STORE }}}}\n"
            f"{AK} = example-value-for-docs-only\n")
    assert run(tmp_path, {"cfg.yml": text}) == []


def test_env_reads_pass(tmp_path):
    code = (f"const {AKC} = process.env.OPENROUTER_API_KEY_VALUE;\n"
            f"const {TK} = import.meta.env.VITE_PUBLIC_TOKEN_NAME;\n"
            f"{SC} = os.environ.get_the_secret_by_name\n")
    assert run(tmp_path, {"env.ts": code}) == []


def test_unquoted_variable_reads_pass_but_quoted_or_unknown_roots_fail(tmp_path):
    code = (f"{AK} = self.config.openrouter_api_key\n"
            f"{TK}s = this.tokenizer.encode_for_the_model\n"
            f"{PW} = settings.database.password_from_vault\n")
    quoted = f'{AK} = "self.config.{LONG}"\n'
    unknown_root = f"{TK} = other.{LONG}\n"
    assert run(tmp_path, {"ok.py": code, "q.py": quoted, "u.py": unknown_root}) == [
        ("assigned_secret", "q.py"), ("assigned_secret", "u.py")]


def test_method_calls_pass_but_the_same_name_without_a_call_fails(tmp_path):
    call = f"{TK} = srv.token_path.read_text()\n{SC} = vault_client.secrets.read_secret_version(path)\n"
    bare = f"{TK} = srv.token_path.read_text_value\n"
    assert run(tmp_path, {"call.py": call, "bare.py": bare}) == [("assigned_secret", "bare.py")]


def test_repo_layer_any_call_is_code_not_a_secret(tmp_path):
    assert run(tmp_path, {"srv.py": f"{TK} = build_token_for_the_request(cfg)\n"}) == []
    assert run(tmp_path, {"srv.py": f"{TK} = srv.{LONG}\n"}) == [("assigned_secret", "srv.py")]


def test_an_allowed_fixture_line_is_scanned_again_once_edited(tmp_path):
    line = next(ln for ln in (REPO / "tests" / "test_security.py").read_text().splitlines()
                if ln.startswith("AWS_KEY = "))
    assert run(tmp_path, {"t.py": line + "\n"}) == []
    assert run(tmp_path, {"t.py": line + f"  # {AWS}\n"}) == [("aws_access_key", "t.py")]


def test_binary_and_skipped_dirs_are_ignored(tmp_path):
    (tmp_path / "blob.bin").write_bytes(b"\0" + GH.encode())
    assert run(tmp_path, {".venv/lib/x.py": GH, "out/r.txt": GH, "web/node_modules/m.js": GH,
                          "rust/target/t.txt": GH, "web/.next/n.js": GH, "runs/r.txt": GH,
                          ".hypothesis/h.txt": GH, "private/p.txt": GH}) == []


def test_cli_exit_codes_and_no_echo(tmp_path):
    (tmp_path / "leak.txt").write_text(f"x {GH}\n")
    bad = cli("--root", str(tmp_path))
    assert bad.returncode == 1 and "leak.txt:1 [github_token]" in bad.stdout and GH not in bad.stdout + bad.stderr
    (tmp_path / "leak.txt").write_text("clean\n")
    good = cli("--root", str(tmp_path))
    assert good.returncode == 0 and good.stdout.strip().endswith("PASS")
    assert cli("--root", str(tmp_path / "nope")).returncode == 2


def test_this_repo_is_clean():
    assert check_secrets.scan(REPO) == []
