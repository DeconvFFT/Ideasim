"""The licence check of frame section 6: the first version's package, unpacked as untrusted data.

Packages here are built in memory by the tests; licence texts are short made-up stand-ins that carry the phrases
licence_from_text looks for."""
import io
import tarfile

import pytest

from crates_fakes import FakeClock, FakeRegistry
from crates_backtest import licence as LC
from crates_backtest.client import Client

MIT = ("MIT License\n\nCopyright (c) 2026 Jane Doe <jane@mail.invalid>\n\nPermission is hereby granted, free of "
       "charge, to any person obtaining a copy of this software.\n")
APACHE = ("                                 Apache License\n"
          "                           Version 2.0, January 2004\n\n"
          "   APPENDIX: How to apply the Apache License to your work.\n\n"
          "   Copyright [yyyy] [name of copyright owner]\n")
ZLIB = "Copyright (c) 2026 Some One\n\nThis software is provided 'as-is', without any express or implied warranty.\n"
TOML = '[package]\nname = "widget"\nversion = "0.1.0"\nauthors = ["Jane Doe <jane@mail.invalid>", "Bo Li"]\n'


def package(files, root="widget-0.1.0", links=()):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name, text in files.items():
            data = text.encode() if isinstance(text, str) else text
            info = tarfile.TarInfo(f"{root}/{name}" if root else name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        for name, target, kind in links:
            info = tarfile.TarInfo(f"{root}/{name}")
            info.type = kind
            info.linkname = target
            tar.addfile(info)
    return buf.getvalue()


def check(tmp_path, files=None, declared="MIT OR Apache-2.0", body=None, spdx_dir="default", login="user7", **kw):
    if spdx_dir == "default":
        spdx_dir = tmp_path / "spdx-default"
        spdx_dir.mkdir(parents=True)
        for i in ("MIT", "Apache-2.0", "Zlib", "MIT-0"):
            (spdx_dir / f"{i}.txt").write_text(f"{i} standard text\n")
    clock = FakeClock()
    reg = FakeRegistry(clock)
    reg.packages[("widget", "0.1.0")] = body if body is not None else package(files, **kw)
    client = Client(tmp_path / "out", transport=reg, clock=clock)
    rec = LC.check_licence(client, "widget", "0.1.0", declared, login, work=tmp_path / "out" / "work",
                           spdx_dir=spdx_dir)
    return rec, reg, client


def test_matching_licence_files_give_the_holder_the_text_and_the_licence_line(tmp_path):
    rec, reg, _ = check(tmp_path, {"Cargo.toml": TOML, "LICENSE-MIT": MIT, "LICENSE-APACHE": APACHE,
                                   "src/lib.rs": "pub fn f() {}\n", "src/LICENSE": "not at the root\n"})
    assert rec["check"] == "match" and rec["licence_text_source"] == "package"
    assert rec["detected"] == {"LICENSE-APACHE": "apache-2.0", "LICENSE-MIT": "mit"}
    assert (rec["holder"], rec["holder_from"]) == ("Jane Doe", "licence file")
    assert rec["licence"] == ("MIT OR Apache-2.0; README text (c) Jane Doe, used under MIT; licence text in "
                              "licences/crates-widget.txt")
    assert rec["path"] == "licences/crates-widget.txt"
    assert "==> LICENSE-APACHE <==\n" + APACHE in rec["text"] and "==> LICENSE-MIT <==\n" + MIT in rec["text"]
    assert "not at the root" not in rec["text"]
    assert reg.calls == ["https://static.crates.io/crates/widget/widget-0.1.0.crate"]
    assert rec["package"]["url"] == reg.calls[0] and len(rec["package"]["sha256"]) == 64
    assert not any((tmp_path / "out" / "work").iterdir())  # the unpacked folder is removed after reading


def test_the_first_permissive_id_is_used_when_mit_is_not_offered_and_authors_give_the_holder(tmp_path):
    rec, *_ = check(tmp_path, {"Cargo.toml": TOML, "LICENSE": APACHE}, declared="Apache-2.0 OR Zlib")
    assert rec["check"] == "match"
    assert (rec["holder"], rec["holder_from"]) == ("Jane Doe, Bo Li", "Cargo.toml authors")  # emails left out
    assert rec["licence"].startswith("Apache-2.0 OR Zlib; README text (c) Jane Doe, Bo Li, used under Apache-2.0;")


def test_a_package_without_a_licence_file_keeps_the_spdx_text_and_is_flagged(tmp_path):
    spdx = tmp_path / "spdx"
    spdx.mkdir()
    (spdx / "MIT.txt").write_text("MIT License (standard text)\n")
    toml = '[package]\nname = "widget"\nversion = "0.1.0"\nauthors.workspace = true\n'
    rec, *_ = check(tmp_path, {"Cargo.toml": toml, "src/lib.rs": "\n"}, declared="MIT", spdx_dir=spdx)
    assert (rec["check"], rec["licence_text_source"]) == ("no licence file", "spdx")
    assert (rec["holder"], rec["holder_from"]) == ("user7", "publisher login")
    assert rec["text"].endswith("==> SPDX MIT <==\nMIT License (standard text)\n")
    with pytest.raises(LC.LicenceError, match="MIT.txt"):
        check(tmp_path / "again", {"Cargo.toml": toml}, declared="MIT", spdx_dir=None)


def test_text_that_names_another_licence_is_a_mismatch_and_unknown_text_is_kept_as_unrecognised(tmp_path):
    rec, *_ = check(tmp_path / "a", {"LICENSE": APACHE}, declared="MIT")
    assert rec["check"] == "mismatch" and rec["detected"] == {"LICENSE": "apache-2.0"}
    rec, *_ = check(tmp_path / "b", {"LICENSE": ZLIB}, declared="Zlib")
    assert rec["check"] == "unrecognised" and rec["holder"] == "Some One"
    rec, *_ = check(tmp_path / "c", {"LICENSE": MIT}, declared="MIT-0")  # the pilot's test cannot tell these apart
    assert rec["check"] == "match"


def test_links_and_paths_outside_the_package_are_never_unpacked(tmp_path):
    files = {"Cargo.toml": TOML, "LICENSE-MIT": MIT}
    links = [("LICENSE-APACHE", "/etc/passwd", tarfile.SYMTYPE), ("COPYING", "widget-0.1.0/LICENSE-MIT",
                                                                     tarfile.LNKTYPE)]
    rec, *_ = check(tmp_path, files, links=links)
    assert rec["skipped"] == [{"file": "COPYING", "why": "not a regular file"},
                              {"file": "LICENSE-APACHE", "why": "not a regular file"}]
    assert rec["detected"] == {"LICENSE-MIT": "mit"} and "root:" not in rec["text"]
    evil = package({"../LICENSE": MIT, "widget-0.1.0/../../LICENSE": MIT}, root="")
    rec, *_ = check(tmp_path / "evil", body=evil)
    assert (rec["check"], rec["detected"]) == ("no licence file", {})
    assert not (tmp_path / "LICENSE").exists() and not (tmp_path / "evil" / "LICENSE").exists()


def test_size_limits_stop_a_package_before_it_is_unpacked(tmp_path, monkeypatch):
    monkeypatch.setattr(LC, "MAX_TOTAL_BYTES", 1000)
    with pytest.raises(LC.LicenceError, match="larger than"):
        check(tmp_path, {"LICENSE": MIT, "src/big.rs": "x" * 2000})
    monkeypatch.setattr(LC, "MAX_TOTAL_BYTES", 10 ** 9)
    monkeypatch.setattr(LC, "MAX_FILE_BYTES", 50)
    rec, *_ = check(tmp_path / "b", {"LICENSE": MIT, "Cargo.toml": TOML})
    assert {"file": "LICENSE", "why": "over 50 bytes"} in rec["skipped"]
    with pytest.raises(LC.LicenceError, match="not a gzip tar"):
        check(tmp_path / "c", body=b"not an archive")


def test_the_package_size_and_member_limits_stop_the_check_and_their_edges_pass(tmp_path, monkeypatch):
    files = {"LICENSE": MIT, "Cargo.toml": TOML, "a.rs": "a", "b.rs": "b"}
    body = package(files)
    monkeypatch.setattr(LC, "MAX_PACKAGE_BYTES", len(body))
    assert check(tmp_path / "a", body=body)[0]["check"] == "match"
    monkeypatch.setattr(LC, "MAX_PACKAGE_BYTES", len(body) - 1)
    with pytest.raises(LC.LicenceError, match=f"package is {len(body)} bytes"):
        check(tmp_path / "b", body=body)
    monkeypatch.setattr(LC, "MAX_PACKAGE_BYTES", 10 ** 9)
    monkeypatch.setattr(LC, "MAX_MEMBERS", 4)
    assert check(tmp_path / "c", files)[0]["check"] == "match"
    with pytest.raises(LC.LicenceError, match="4 files"):
        check(tmp_path / "d", {**files, "c.rs": "c"})


@pytest.mark.parametrize("declared, used", [("Apache-2.0 OR MIT", "MIT"), ("Apache-2.0/MIT", "MIT"),
                                            ("(Zlib OR Apache-2.0) AND mit", "mit"), ("Zlib OR Apache-2.0", "Zlib")])
def test_mit_is_used_wherever_it_is_offered_else_the_first_permissive_id(declared, used):
    assert LC.used_under(declared) == used


def test_a_missing_package_stops_the_check(tmp_path):
    clock = FakeClock()
    client = Client(tmp_path, transport=FakeRegistry(clock), clock=clock)
    with pytest.raises(LC.LicenceError, match="HTTP 404"):
        LC.check_licence(client, "widget", "0.1.0", "MIT", "user7", work=tmp_path / "work")


def test_holder_lines_skip_templates_and_years():
    assert LC.copyright_holder("Copyright (c) 2024-2026 The Widget Authors\n") == "The Widget Authors"
    assert LC.copyright_holder("  Copyright © 2026, Jane Doe <j@mail.invalid>\n") == "Jane Doe"
    assert LC.copyright_holder("Copyright (c) <year> <copyright holders>\n") is None
    assert LC.copyright_holder("copyright notice and this permission notice appear\n") is None
    assert LC.licence_from_text("THIS IS FREE AND UNENCUMBERED SOFTWARE released into the public domain") == \
        "unlicense"
    assert LC.declared_ids("MIT OR Apache-2.0 WITH LLVM-exception") == ["MIT", "Apache-2.0 WITH LLVM-exception"]
