"""Reads the 2025 State of Rust report's charts from the PDF itself: which answer, which year, what share.

The panel's shares (scripts/make_rust_developer_population.py) were first checked by looking for each number on its
page. That let 6.8 through for "Other" on page 45, which is the 2024 bar; 2025's is 7.1. So this reads the drawing: a
bar's year is its colour in the legend and its share is its height against the 0% and 100% marks, a pie slice's share
is its angle. The share kept is the printed one that the drawing shows. The answers are typed in below, in the order the
page shows them, and must spell the page's own labels.

Usage: python tests/rust_survey_report.py REPORT.pdf   (surveys/2025/annual-survey/report/ in rust-lang/surveys)
Needs poppler (pdftotext, pdftocairo). Rewrites tests/data/rust_survey_2025.json for test_rust_survey_shares.py.
"""
import hashlib
import json
import math
import re
import subprocess
import sys
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path

OUT = Path(__file__).resolve().parent / "data" / "rust_survey_2025.json"
BARS = {
    2: ["Yes, I use Rust", "No, I don't currently use Rust, but I have in the past", "No, I have never used Rust"],
    7: ["Daily or nearly so", "Weekly or nearly so", "Monthly or nearly so", "Rarely"],
    8: ["I am productive writing Rust", "I can write useful, production-ready code, but it is a struggle",
        "I can write simple programs in Rust", "I can't write Rust code"],
    15: ["Linux (desktop or server)", "Windows", "macOS", "WebAssembly (for browsers)",
         "Embedded platforms (bare metal)",
         "Explicitly platform-independent (e.g., a library which does not interact with the operating system)",
         "Embedded platforms (with an operating system)", "Android", "WebAssembly (for other hosts)", "iOS", "Other"],
    41: ["Yes, for the majority of my coding", "No", "Yes, but I only use it occasionally",
         "Yes, a few times per week on average"],
    42: ["My organisation makes non-trivial use of Rust (e.g., used in production or in significant tooling)",
         "My organisation has not seriously considered Rust for any use",
         "My organisation has experimented with Rust or is considering using it",
         "I am unsure whether my organisation has considered using or currently uses Rust",
         "I don't work for an organisation or my organisation does not develop software of any kind",
         "I don't work for a organisation or my organisation does not develop software of any kind"],
    45: ['Server-side or "backend" application', "Cloud computing applications", "Distributed systems",
         "Computer networking", "Cloud computing infrastructure or utilities",
         "Embedded devices (with operating systems)", "WebAssembly", "Computer security",
         "Embedded devices (bare metal)", "Data science", "Programming languages and related tools",
         "Web application frontend", "Desktop computer application frontend", "Database implementation",
         "Scientific and/or numerical computing", "Machine learning", "IoT (Internet of Things)",
         "Desktop computer or mobile phone libraries or services", "Computer graphics", "Simulation", "Blockchain",
         "Other", "Automotive", "HPC (High-performance [Super]Computing)", "Robotics", "Audio programming",
         "Computer games", "Mobile phone application frontend"],
}
PIES = {  # one year only; page 57 goes on past these ten
    9: ["During 2023 or 2024", "During 2021 or 2022", "I'm still actively trying to learn Rust",
        "During 2018 or before", "During 2019 or 2020", "During 2025"],
    39: ["Yes", "No"],
    40: ["Yes, primarily as an individual contributor (i.e., non-manager)", "I primarily manage others who do", "No"],
    47: ["Under 10", "11-49", "50-99", "100-500", "500-1,000", "1,000-10,000", "Over 10,000"],
    56: ["> 10 years", "< 10 years", "< 5 years", "< 3 years", "< 1 year"],
    57: ["United States of America", "Germany", "France", "United Kingdom of Great Britain and Northern Ireland",
         "China", "Canada", "Netherlands", "Australia", "Poland", "Japan"],
}


def _poppler(tool: str, page: int, pdf: Path, *flags) -> str:
    return subprocess.run([tool, *flags, "-f", str(page), "-l", str(page), str(pdf), "-"], check=True,
                          capture_output=True, text=True).stdout


def _packed(text: str) -> str:
    return "".join(unicodedata.normalize("NFKC", text).split())


def _shapes(svg: str) -> tuple[list, list]:
    """The page's filled shapes as (colour, points) and its lines as points, in page coordinates, in drawing order."""
    filled, lines = [], []
    for el in ET.fromstring(svg).iter("{http://www.w3.org/2000/svg}path"):
        a, b, c, d, e, f = map(float, re.findall(r"-?[\d.]+", el.get("transform", "matrix(1,0,0,1,0,0)")))
        xy = list(map(float, re.findall(r"-?[\d.]+", el.get("d"))))
        points = [(a * x + c * y + e, b * x + d * y + f) for x, y in zip(xy[::2], xy[1::2], strict=True)]
        if el.get("fill", "").startswith("rgb"):
            filled.append((el.get("fill"), points))
        elif el.get("stroke"):
            lines.append(points)
    return filled, lines


def _box(points) -> tuple[float, float, float, float]:
    xs, ys = zip(*points)
    return min(xs), min(ys), max(xs), max(ys)


def _words(page: int, pdf: Path) -> list[tuple[str, float, float]]:
    """(word, left edge, middle height)"""
    return [(t, float(x), (float(y0) + float(y1)) / 2) for x, y0, y1, t in re.findall(
        r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="[\d.]+" yMax="([\d.]+)">(.*?)</word>',
        _poppler("pdftotext", page, pdf, "-bbox"))]


def bars(page: int, pdf: Path) -> dict:
    """{answer: {year: share}} for a bar chart; a bar the page marks N/A is left out."""
    filled, lines = _shapes(_poppler("pdftocairo", page, pdf, "-svg"))
    words = _words(page, pdf)
    mark = {t: y for t, _, y in words if t in ("0%", "100%")}
    left, _, right, _ = max(map(_box, lines), key=lambda b: b[2] - b[0])
    answers = BARS[page]
    out = {a: {} for a in answers}
    for year, x, y in sorted(w for w in words if re.fullmatch(r"20\d\d", w[0])):
        colour = max((_box(p)[2], c) for c, p in filled if _box(p)[2] < x and abs(sum(_box(p)[1::2]) / 2 - y) < 3)[1]
        for c, points in filled:
            x0, top, x1, bottom = _box(points)
            share = 100 * (bottom - top) / (mark["0%"] - mark["100%"])
            if c == colour and abs(bottom - mark["0%"]) < 1 and share > 0:
                answer = answers[int(((x0 + x1) / 2 - left) / (right - left) * len(answers))]
                assert year not in out[answer], (page, answer, year)
                out[answer][year] = share
    return out


def pie(page: int, pdf: Path) -> dict:
    """{answer: {"2025": share}} for a pie: slices and legend squares are drawn in one order, in the same colours."""
    filled, _ = _shapes(_poppler("pdftocairo", page, pdf, "-svg"))
    coloured = [(c, p) for c, p in filled if c != "rgb(100%, 100%, 100%)"]
    slices, squares = [(c, p) for c, p in coloured if len(p) > 5], [c for c, p in coloured if len(p) == 5]
    out = {}
    for k, answer in enumerate(PIES[page]):
        colour, ((cx, cy), start, *_, end, _centre) = slices[k]
        assert squares[k] == colour, (page, answer)
        turn = math.atan2(end[1] - cy, end[0] - cx) - math.atan2(start[1] - cy, start[0] - cx)
        out[answer] = {"2025": 100 * (turn % math.tau) / math.tau}
    return out


def read(pdf: Path) -> dict:
    pages = {}
    for page in sorted([*BARS, *PIES]):
        got = bars(page, pdf) if page in BARS else pie(page, pdf)
        raw = _packed(_poppler("pdftotext", page, pdf, "-raw"))
        assert _packed("".join(got)) in raw, f"page {page} words its answers differently"
        printed = [float(x) for x in re.findall(r"([\d.]+)%", raw)]
        for answer, years in got.items():
            for year, drawn in years.items():
                years[year] = min(printed, key=lambda x: abs(x - drawn))
                assert abs(years[year] - drawn) < 0.06, f"page {page} draws {drawn}% ({answer}, {year}), prints none"
        pages[str(page)] = got
    return {"report": pdf.name, "sha256": hashlib.sha256(pdf.read_bytes()).hexdigest(), "pages": pages}


if __name__ == "__main__":
    OUT.write_text(json.dumps(read(Path(sys.argv[1])), indent=1, ensure_ascii=False) + "\n")
    print(OUT)
