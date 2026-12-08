import json
import subprocess
import sys

from ideasim.licences import forbidden


def test_forbidden_matches_agpl_and_gpl_but_not_lgpl_or_permissive():
    assert forbidden("GNU Affero General Public License v3")
    assert forbidden("AGPL-3.0-only")
    assert forbidden("GPL-3.0-or-later")
    assert forbidden("GNU General Public License v2 (GPLv2)")
    assert not forbidden("GNU Lesser General Public License v3 (LGPLv3)")
    assert not forbidden("MIT License")
    assert not forbidden("Apache-2.0")
    assert not forbidden("Mozilla Public License 2.0 (MPL 2.0)")
    assert not forbidden("BSD-3-Clause")


def test_installed_dependencies_have_no_agpl_or_gpl_licence():
    out = subprocess.run([sys.executable, "-m", "piplicenses", "--format=json", "--from=mixed"],
                         capture_output=True, text=True, check=True).stdout
    pkgs = json.loads(out)
    assert len(pkgs) >= 5  # the scan actually ran over the environment
    bad = [(p["Name"], p["License"]) for p in pkgs if forbidden(p["License"])]
    assert bad == []
