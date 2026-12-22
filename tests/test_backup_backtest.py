"""scripts/backup_backtest.sh copies private/backtest into a clone and pushes it, and never deletes from the backup."""
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "backup_backtest.sh"


def git(*args, cwd):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def setup(tmp_path):
    repo = tmp_path / "repo"
    (repo / "scripts").mkdir(parents=True)
    shutil.copy(SCRIPT, repo / "scripts" / "backup_backtest.sh")
    store = repo / "private" / "backtest" / "set"
    (store / "raw").mkdir(parents=True)
    (store / "labels.jsonl").write_text('{"name": "a", "y": 1}\n')
    (store / "raw" / "x.gz").write_bytes(b"\x1f\x8b raw")
    remote = tmp_path / "remote.git"
    git("init", "-q", "--bare", str(remote), cwd=tmp_path)
    clone = tmp_path / "clone"
    git("clone", "-q", str(remote), str(clone), cwd=tmp_path)
    git("config", "user.name", "Owner", cwd=clone)
    git("config", "user.email", "owner@example.invalid", cwd=clone)
    return repo, store, remote, clone


def run(repo, clone, *extra):
    return subprocess.run(["bash", str(repo / "scripts" / "backup_backtest.sh"), str(clone), *extra],
                          capture_output=True, text=True)


def remote_files(remote, tmp_path):
    return set(git("--git-dir", str(remote), "ls-tree", "-r", "--name-only", "main", cwd=tmp_path).split("\n"))


def test_it_copies_the_store_and_pushes_it_to_main(tmp_path):
    repo, _, remote, clone = setup(tmp_path)
    r = run(repo, clone, "first copy")
    assert r.returncode == 0, r.stderr
    assert "backup: pushed" in r.stdout
    assert remote_files(remote, tmp_path) == {"backtest/set/labels.jsonl", "backtest/set/raw/x.gz"}
    assert git("--git-dir", str(remote), "log", "-1", "--format=%s %an", "main", cwd=tmp_path) == "first copy Owner"


def test_a_file_gone_from_the_store_stays_in_the_backup(tmp_path):
    repo, store, remote, clone = setup(tmp_path)
    assert run(repo, clone).returncode == 0
    (store / "labels.jsonl").unlink()
    r = run(repo, clone)
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == "backup: nothing new"
    assert "backtest/set/labels.jsonl" in remote_files(remote, tmp_path)


def test_a_changed_file_is_pushed_again(tmp_path):
    repo, store, remote, clone = setup(tmp_path)
    assert run(repo, clone).returncode == 0
    (store / "labels.jsonl").write_text('{"name": "a", "y": 0}\n')
    assert "backup: pushed" in run(repo, clone).stdout
    shown = git("--git-dir", str(remote), "show", "main:backtest/set/labels.jsonl", cwd=tmp_path)
    assert shown == '{"name": "a", "y": 0}'


def test_a_missing_store_stops_without_a_push(tmp_path):
    repo, store, remote, clone = setup(tmp_path)
    shutil.rmtree(store.parent)
    r = run(repo, clone)
    assert r.returncode == 1
    assert "does not exist" in r.stderr
    assert git("--git-dir", str(remote), "branch", "--list", cwd=tmp_path) == ""
