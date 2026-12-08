import hashlib

import pytest
from hypothesis import given, settings, strategies as st

from ideasim import ingest


def _pdf_with_text(text: str) -> bytes:
    """Build a minimal one-page PDF whose content stream draws `text` (no external tools)."""
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offs = []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += f"{i} 0 obj\n".encode() + o + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for o in offs:
        out += f"{o:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


@given(st.text(min_size=0, max_size=3000), st.integers(50, 600), st.integers(0, 40))
@settings(max_examples=200, deadline=None)
def test_chunks_are_bounded_and_reconstruct_the_text(text, size, overlap):
    chunks = ingest.chunk(text, max_chars=size, overlap=overlap)
    assert all(0 < len(c.text) <= size for c in chunks)
    assert ingest.reconstruct(chunks) == text
    assert [c.index for c in chunks] == list(range(len(chunks)))


def test_chunking_prefers_paragraph_boundaries():
    text = "para one " * 10 + "\n\n" + "para two " * 10
    chunks = ingest.chunk(text, max_chars=120, overlap=0)
    assert chunks[0].text.endswith("\n\n")


def test_content_hash_is_sha256_of_bytes():
    assert ingest.content_hash(b"abc") == hashlib.sha256(b"abc").hexdigest()


def test_load_markdown_and_text(tmp_path):
    (tmp_path / "a.md").write_text("# Title\nhello")
    (tmp_path / "b.txt").write_text("plain")
    assert ingest.load(tmp_path / "a.md").text == "# Title\nhello"
    d = ingest.load(tmp_path / "b.txt")
    assert d.text == "plain" and d.sha256 == hashlib.sha256(b"plain").hexdigest() and d.kind == "txt"


def test_load_pdf_extracts_text(tmp_path):
    p = tmp_path / "c.pdf"
    p.write_bytes(_pdf_with_text("Seed fact about travellers"))
    assert "Seed fact about travellers" in ingest.load(p).text


def test_unsupported_type_is_refused(tmp_path):
    (tmp_path / "x.exe").write_bytes(b"MZ")
    with pytest.raises(ingest.UnsupportedFile):
        ingest.load(tmp_path / "x.exe")
