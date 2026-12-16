"""The licence check (frame section 6, steps 2 to 4) on the first version's package, treated as untrusted data.

1. Fetch `https://static.crates.io/crates/<name>/<name>-<num>.crate` through the build's client (kept in the raw
   store; this adds one download on the build date, after every horizon).
2. Write it into a new, empty folder and unpack only what is read: regular files at the package root named
   LICEN[CS]E*, COPYING* or NOTICE* (any case), and Cargo.toml. Links, devices and anything outside the package root
   are never unpacked; tarfile's "data" filter guards the extraction too. The package is refused if it is not a gzip
   tar, if it is over MAX_PACKAGE_BYTES, or if its members add up to more than MAX_TOTAL_BYTES or MAX_MEMBERS;
   a single file over MAX_FILE_BYTES is skipped. Nothing in the package is run. The folder is removed after reading.
3. Each licence file's text is matched with licence_from_text (the pilot's bin/frame_rules.py, unchanged) against the
   declared SPDX licence: "match" if a declared licence is recognised, "mismatch" if only undeclared ones are,
   "unrecognised" if none is, "no licence file" if the package has none (then the SPDX standard text is used and the
   item is flagged licence_text_source: spdx, the owner's answer 5).
4. licence = "<SPDX>; README text (c) <holder>, used under <MIT if offered, else the first permissive id>; licence
   text in licences/crates-<name>.txt". The holder is the licence file's copyright line, else Cargo.toml authors
   (names only), else the publisher's login.
"""
from __future__ import annotations

import hashlib
import re
import shutil
import tarfile
import tempfile
import tomllib
import zlib
from pathlib import Path
from urllib.parse import quote

from .rules_v2 import PERMISSIVE

PACKAGE_URL = "https://static.crates.io/crates/{name}/{file}"
LICENCE_FILE = re.compile(r"(LICEN[CS]E|COPYING|NOTICE)", re.I)
MAX_PACKAGE_BYTES = 20 * 2 ** 20      # crates.io refuses uploads over 10 MB by default
MAX_TOTAL_BYTES = 600 * 2 ** 20       # declared member sizes, checked before any data is read
MAX_MEMBERS = 50_000
MAX_FILE_BYTES = 2 ** 20              # a licence file or Cargo.toml larger than this is skipped
# licence_from_text cannot tell these apart, so either declared id accepts the text
SAME_TEXT = {"mit": {"mit", "mit-0"}, "isc": {"isc", "0bsd"}, "0bsd": {"isc", "0bsd"},
             "bsd-2-clause": {"bsd-2-clause", "bsd-3-clause"}, "bsd-3-clause": {"bsd-2-clause", "bsd-3-clause"},
             "apache-2.0": {"apache-2.0", "apache-2.0 with llvm-exception"}}
COPYRIGHT = re.compile(r"^\s*copyright\b\s*(?:\(c\)|©)?\s*(.*)$", re.I)
YEARS = re.compile(r"^(?:(?:\d{4}(?:\s*[-–]\s*(?:\d{4}|present))?)[\s,]*)+", re.I)
EMAIL = re.compile(r"\s*[<(][^<>()]*@[^<>()]*[>)]")


class LicenceError(RuntimeError):
    pass


def licence_from_text(lic: str):
    """bin/frame_rules.licence_from_text, unchanged."""
    t = (lic or "").lower()
    if "permission is hereby granted, free of charge" in t:
        return "mit"
    if "apache license" in t and "version 2.0" in t:
        return "apache-2.0"
    if "redistribution and use in source and binary forms" in t:
        return "bsd-3-clause" if "neither the name" in t or "endorse or promote" in t else "bsd-2-clause"
    if "permission to use, copy, modify, and/or distribute this software for any purpose" in t:
        return "0bsd" if "with or without fee is hereby granted." in t and \
            "copyright notice and this permission notice appear" not in t else "isc"
    if "this is free and unencumbered software released into the public domain" in t:
        return "unlicense"
    return None


def declared_ids(lic: str) -> list[str]:
    """The SPDX ids of an expression as written, in order (rules_v2.spdx_ids without the lower-casing)."""
    parts = re.split(r"\s+(?:or|and)\s+|/|\(|\)", lic or "", flags=re.I)
    return [" ".join(p.split()) for p in parts if p.strip()]


def used_under(lic: str) -> str:
    ids = declared_ids(lic)
    if any(i.lower() == "mit" for i in ids):
        return next(i for i in ids if i.lower() == "mit")
    return next(i for i in ids if i.lower() in PERMISSIVE)


def copyright_holder(text: str):
    for line in text.splitlines():
        m = COPYRIGHT.match(line)
        if not m:
            continue
        holder = EMAIL.sub("", YEARS.sub("", m.group(1).strip())).strip(" ,.;")
        if not holder or re.search(r"[\[\]<>{}]", holder) or \
                re.match(r"(notice|holders?|owners?|and|the above|statement)\b", holder, re.I):
            continue
        return holder[:120]
    return None


def authors_of(toml_text) -> list[str]:
    try:
        authors = (tomllib.loads(toml_text).get("package") or {}).get("authors")
    except tomllib.TOMLDecodeError:
        return []
    if not isinstance(authors, list):
        return []
    return [a for a in (EMAIL.sub("", str(x)).strip() for x in authors) if a]


def check_text(declared: str, detected: dict) -> str:
    if not detected:
        return "no licence file"
    want = {i.lower() for i in declared_ids(declared)}
    found = {d for d in detected.values() if d}
    if not found:
        return "unrecognised"
    return "match" if any(SAME_TEXT.get(d, {d}) & want for d in found) else "mismatch"


def unpack_root_files(body: bytes, root: str, work: Path) -> tuple[dict, list]:
    """{file name: text} for the licence files and Cargo.toml at the package root, and what was skipped."""
    if len(body) > MAX_PACKAGE_BYTES:
        raise LicenceError(f"package is {len(body)} bytes, larger than {MAX_PACKAGE_BYTES}")
    work.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="pkg-", dir=work))  # new and empty
    try:
        pkg = folder / "package.crate"
        pkg.write_bytes(body)
        dest = folder / "unpacked"
        dest.mkdir()
        picked, skipped, total = [], [], 0
        try:
            with tarfile.open(pkg, mode="r:gz") as tar:
                for k, m in enumerate(tar, 1):
                    total += max(m.size, 0)
                    if k > MAX_MEMBERS or total > MAX_TOTAL_BYTES:
                        raise LicenceError(f"package unpacks larger than {MAX_TOTAL_BYTES} bytes or "
                                           f"{MAX_MEMBERS} files")
                    rel = m.name[len(root):] if m.name.startswith(root) else ""
                    if not rel or "/" in rel or not (LICENCE_FILE.match(rel) or rel == "Cargo.toml"):
                        continue
                    if not m.isreg():
                        skipped.append({"file": rel, "why": "not a regular file"})
                    elif m.size > MAX_FILE_BYTES:
                        skipped.append({"file": rel, "why": f"over {MAX_FILE_BYTES} bytes"})
                    else:
                        picked.append(m)
                tar.extractall(dest, members=picked, filter="data")
        except (tarfile.TarError, EOFError, OSError, zlib.error) as e:
            raise LicenceError(f"package is not a gzip tar that can be read safely: {e}") from e
        texts = {m.name[len(root):]: (dest / m.name).read_text(encoding="utf-8", errors="replace") for m in picked}
        return texts, sorted(skipped, key=lambda s: s["file"])
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def spdx_texts(lic: str, spdx_dir) -> list[tuple[str, str]]:
    """The SPDX standard text of the licence the item is used under (and its exception, if any)."""
    parts = [p.strip() for p in re.split(r"\s+with\s+", used_under(lic), flags=re.I)]
    files = [Path(spdx_dir) / f"{p}.txt" for p in parts] if spdx_dir else [Path(f"{p}.txt") for p in parts]
    missing = [f.name for f in files if not spdx_dir or not f.is_file()]
    if missing:
        raise LicenceError(f"the package has no licence file; put the SPDX standard text in {', '.join(missing)} "
                           "in the folder given as --spdx-texts (SPDX license-list-data, text/<id>.txt)")
    return [(p, f.read_text(encoding="utf-8")) for p, f in zip(parts, files)]


def check_licence(client, name: str, num: str, declared: str, login, work: Path, spdx_dir=None) -> dict:
    url = PACKAGE_URL.format(name=name, file=quote(f"{name}-{num}.crate", safe=""))
    e = client.get(url)
    if e.status != 200:
        raise LicenceError(f"GET {url} returned HTTP {e.status}")
    texts, skipped = unpack_root_files(e.body, f"{name}-{num}/", Path(work))
    files = {k: v for k, v in sorted(texts.items()) if k != "Cargo.toml"}
    detected = {k: licence_from_text(v) for k, v in files.items()}
    status = check_text(declared, detected)
    holder, source = None, None
    for text in files.values():
        holder = holder or copyright_holder(text)
    if holder:
        source = "licence file"
    elif authors_of(texts.get("Cargo.toml", "")):
        holder, source = ", ".join(authors_of(texts["Cargo.toml"])), "Cargo.toml authors"
    else:
        holder, source = login, "publisher login"
    path = f"licences/crates-{name}.txt"
    under = used_under(declared)
    blocks = list(files.items()) if files else [(f"SPDX {p}", t) for p, t in spdx_texts(declared, spdx_dir)]
    head = (f"crate: {name} {num}\ndeclared licence: {declared}\nlicence text source: "
            f"{'package' if files else 'spdx'}\ncheck: {status}\nholder: {holder} (from {source})\n"
            f"package: {url} sha256 {e.sha256}\n")
    text = head + "".join(f"\n==> {k} <==\n{v}" + ("" if v.endswith("\n") else "\n") for k, v in blocks)
    return {"licence": f"{declared}; README text (c) {holder}, used under {under}; licence text in {path}",
            "licence_text_source": "package" if files else "spdx", "check": status, "detected": detected,
            "holder": holder, "holder_from": source, "skipped": skipped, "path": path, "text": text,
            "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
            "package": {"url": url, "sha256": e.sha256, "retrieved_at": e.retrieved_at}}
