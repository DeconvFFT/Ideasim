#!/usr/bin/env python3
"""ui-smells scanner: lists candidate LLM UI smells with file:line.

Candidates, not verdicts. A person or a fresh-context agent decides each one
with the guide in reference/smells.md. Standard library only, Python 3.8+.

Usage:
  python3 scan.py [PATH ...]            scan files or folders (default: .)
  python3 scan.py --changed origin/main  only files changed against a git ref
  python3 scan.py --strict               exit 1 if any "smell" level finding
  python3 scan.py --json                 machine-readable output
  python3 scan.py --list-rules           print every rule and stop
  python3 scan.py --hook                 Claude Code PostToolUse hook mode (reads JSON on stdin)

Waive one finding with a comment on the same line or the line above:
  ui-smells-ok: <rule-id> <reason>
Skip whole paths with a .ui-smells-ignore file (one glob per line) at the scan root.
"""
import argparse
import fnmatch
import json
import os
import re
import subprocess
import sys

VERSION = "1.1.2"

SKIP_DIRS = {
    "node_modules", ".git", "dist", "build", ".next", "out", "coverage", "vendor",
    "__pycache__", ".venv", "venv", ".claude", ".cursor", ".turbo", ".svelte-kit",
    ".nuxt", ".output", "target", "engine_vendor", "public/vendor",
}
ALWAYS_UI = {".html", ".htm", ".jsx", ".tsx", ".vue", ".svelte", ".astro", ".mdx",
             ".css", ".scss", ".sass", ".less", ".swift", ".erb", ".hbs", ".njk",
             ".liquid", ".heex", ".jinja", ".j2", ".twig"}
GATED = {".js", ".mjs", ".cjs", ".ts", ".py", ".rs"}
RUST_UI = re.compile(r"\b(view|html|rsx)!\s*[{(]")  # Leptos, Yew, Dioxus markup macros
UI_MARKER = re.compile(
    r"className=|class=\"|<(div|span|button|section|main|h[1-6]|p|a|ul|li|label|nav|header|footer)[\s>/]"
    r"|innerHTML|\bst\.(markdown|title|header|subheader|button|caption|write|metric|tabs?|sidebar|set_page_config)"
    r"|\bgr\.(Blocks|Interface|Markdown|Button)|text/html|styled\.|\bcss`|\bhtml`|SwiftUI"
)
STYLE_EXT = {".css", ".scss", ".sass", ".less"}

# Pictographic emoji only; plain dingbats people use as glyphs (check, cross, star) are left out.
EMOJI = re.compile("[\U0001F300-\U0001FAFF\U00002600-\U00002604\U00002607-\U00002712\U00002718-\U000027BF\U00002B50\U00002B06\U00002934\U00002935\U0001F004\U0001F0CF]")
TEST_PATH = re.compile(r"(^|/)(tests?|__tests__|fixtures|e2e|spec|__mocks__)(/|$)|(^|/)test_[^/]*\.py$|_test\.py$|\.(test|spec|stories)\.[jt]sx?$")
GRADIENT_SHAPE = re.compile(r"transparent\s+50%|50%\s*,\s*transparent")
COMMENT_LINE = re.compile(r"^\s*(//|/\*|\*(?!\w)|<!--|\{/\*)")
WAIVER = re.compile(r"ui-smells-ok:\s*([a-z0-9-]+)")
VENDORED = re.compile(r"(^|/)components/ui/")  # shadcn/ui primitives: hints there are library defaults
SKELETON = re.compile(r"(?i)skeleton|(^|/)loading\.[jt]sx?$")
SAME_FADE = re.compile(r"\bfrom-([a-z]+(?:-\d{2,3})?)(?:/\d+)?\b.*\bto-\1(?:/\d+)?\b")
HEX = re.compile(r"#([0-9a-fA-F]{6})\b")
CSS_EYEBROW_NAME = re.compile(r"(?i)(eyebrow|kicker|overline|pretitle|supertitle|section-label|tagline-label)")

# Each rule: id, smell, level ("smell" counts for --strict, "hint" never does),
# pattern, message, and where it applies ("any", "style", "markup").
RULES = [
    # Smell 1: monospace eyebrows and tactical furniture
    ("eyebrow-tracking", 1, "smell",
     r"^(?=.*\buppercase\b)(?=.*\btracking-(wide|wider|widest|\[0?\.[1-9]))(?=.*\b(text-xs|text-\[(9|10|11|12)px\]|text-\[0?\.[67]\d*rem\])(?![\w-]))(?!.*(<button|<Link|<NavLink|<a\s|<select|<option|<summary|href=|onClick|type=\"submit\"|sr-only|aria-hidden))",
     "uppercase + wide tracking label (eyebrow). Keep only if the header alone can't say what the section is.", "any"),
    ("mono-label", 1, "hint",
     r"\bfont-mono\b[^\"'`]*\b(text-xs|text-\[1[01]px\]|uppercase|text-\[10px\])\b|\b(text-xs|uppercase|text-\[1[01]px\])\b[^\"'`]*\bfont-mono\b",
     "small monospace label. Monospace is for real terminal output or serial numbers.", "any"),
    ("numbered-eyebrow", 1, "smell",
     r"(?:>|[\"'`]|^)\s*0\d\s*(?:/{1,2}|\u2014|\u2013|\u00b7|\||\.)\s*[A-Za-z]"
     r"|(?:>|[\"'`]|^)\s*\u00a7\s*([IVXL]+|\d+)\s*(?:\u00b7|\.|\u2014|\u2013|/|\|)\s*[A-Za-z]",
     "numbered section label (01 / Overview). Numbers on unordered sections are decoration.", "markup"),
    ("slash-heading", 1, "smell",
     r"(?:>|[\"'`])\s*//\s+[A-Za-z][A-Za-z0-9 _-]{2,}"
     r"|>\s*[A-Za-z][\w &.-]{1,40}\s//\s+[A-Za-z][\w &.-]*\s*<"
     r"|[\"'`][A-Za-z][\w &.-]{1,40}\s//\s+[A-Za-z][\w &.-]*[\"'`]",
     "// prefix on visible text (tactical furniture).", "markup"),
    # Smell 2 and 10: context leakage, internal concepts in labels
    ("leak-stack", 2, "smell",
     r"(?i)\b(built|made|crafted|written|coded) (with|in|from|using) (react|next\.?js|hugo|tailwind|vite|svelte|astro|fastapi|streamlit|rust|wasm|webassembly|neovim|vim|python|typescript|claude|gpt|ai|llms?)\b"
     r"|(?i)\bpowered by (gpt[-\w]*|openai|claude|anthropic|llms?|ai|react|next\.?js|streamlit|ml/dl/rl)\b"
     r"|\b[A-Z][\w.]*-powered\b|\b(rendered|drawn|generated) (with|by|using) [\w.]+\.js\b|\bper DESIGN\b",
     "the UI explains its build stack. Does the person using it care?", "markup"),
    ("leak-architecture", 2, "smell",
     r"(?i)\b(100% )?client[- ]side\b|\b(processed|runs|stays) (locally )?in your browser\b|\bno data (ever )?leaves\b|\bwebassembly processing\b|\bzero tracking\b|\boffline[- ]first\b|\breal services, no mocks\b|\bno mocks\b|\bend[- ]to[- ]end encrypt",
     "architecture or privacy claim in copy. Keep it only where the person chose the product for that reason, and say it once.", "markup"),
    ("leak-state", 10, "smell",
     r"(?i)\b(in the queue|not processed yet|not yet processed|worker (is )?(busy|idle)|cache (hit|miss|warm)|fetched (at|on)\b|last synced at|as known (people|contacts))\b",
     "server state or a data-model word shown to the person (Smell 10).", "markup"),
    ("placeholder-copy", 2, "smell",
     r"(?i)\blorem ipsum\b|\b(john|jane) doe\b|\bacme (inc|corp|co)\b|\byour (company|product|name) here\b|\bTODO:? (copy|text)\b",
     "placeholder copy or invented person/company left in the UI.", "markup"),
    # Smell 3: pulsing badges and fake telemetry
    ("pulse-dot", 3, "smell",
     r"(?<![.\w-])animate-(pulse|ping)\b|animation(-name)?\s*:[^;]*\b[\w-]*(pulse|ping|blink|breathe|glow)\b|\.symbolEffect\(\s*\.(pulse|breathe)",
     "pulsing element. Animate only an in-flight background process.", "any"),
    ("fake-status", 3, "smell",
     r"(?:>|[\"'`])\s*(?:\u25cf\s*|[^\"'`<>\n]{1,40}:\s*)?(Live|LIVE|Online|ONLINE|Connected|CONNECTED|Synced|SYNCED|Verified|VERIFIED|Active|ACTIVE|System (ready|operational)|SYSTEM (READY|OPERATIONAL)|All systems [a-z]+|Operational|OPERATIONAL|Real-time|REAL-TIME|Realtime)\s*(?:<|[\"'`](?!\s*[,\]:]))",
     "status badge for a normal, permanent state. Badges are for exceptions (Disconnected, Error, Syncing 3 left).", "markup"),
    ("fake-metric", 3, "smell",
     r"(?i)\b\d+(\.\d+)?\s?[kmb]\+?\s+(checks|requests|users|developers|teams|companies|downloads|events|creators|customers|businesses)(/min| per| a)?\b|\b99\.9+%\s*(uptime|availability)\b|\btrusted by (over )?\d",
     "a big number or uptime claim on a page that can't measure it (fake telemetry or invented evidence).", "markup"),
    ("typed-metric", 3, "smell",
     r"\bst\.metric\(\s*[\"'][^\"']+[\"']\s*,\s*[\"'][^\"']*\d[^\"']*[\"']\s*,\s*delta\s*=\s*[\"']",
     "metric with a typed-in value and delta. Show a number the app measured, or nothing.", "markup"),
    ("invented-proof", 3, "smell",
     r"\u2605\u2605\u2605\u2605|\u2b50\u2b50\u2b50|(?i)\brated \d\.\d\b|\b\d\.\d\s*/\s*5\b",
     "star ratings or scores. Show them only if they come from real, linked reviews.", "markup"),
    # Smell 4: purple / aurora monoculture
    ("purple-hex", 4, "smell",
     r"(?i)#(6366f1|8b5cf6|7c3aed|a855f7|9333ea|4f46e5|667eea|764ba2|a78bfa|c084fc|818cf8|6d28d9|5b21b6|4338ca|8a2be2)\b"
     r"|oklch\(\s*[\d.]+%?\s+0?\.(0[89]|[1-9])\d*\s+(2[6-9]\d|30\d)(\.\d+)?\s*[)/]|\bColor\.(purple|indigo)\b",
     "the default AI indigo/violet. Use a brand colour someone chose.", "any"),
    ("purple-class", 4, "smell",
     r"\b(bg|text|from|to|via|border|ring|shadow|fill|stroke|outline|decoration|accent)-(indigo|violet|purple|fuchsia)-(300|400|500|600|700)\b",
     "the default AI indigo/violet Tailwind colour. Use a brand colour someone chose.", "any"),
    ("diagonal-gradient", 4, "smell",
     r"linear-gradient\(\s*1[23]5deg|\bbg-gradient-to-(br|tr|bl|tl)\b|\bbg-linear-(45|135)\b|startPoint:\s*\.topLeading,\s*endPoint:\s*\.bottomTrailing",
     "diagonal gradient. A flat colour usually works better.", "any"),
    ("aurora-blob", 4, "smell",
     r"\bblur-(2xl|3xl|\[([4-9]\d|\d{3,})px\])\b|filter\s*:\s*blur\(\s*([4-9]\d|\d{3,})px",
     "large blurred blob (aurora / glow orb).", "any"),
    ("gradient-text", 4, "smell",
     r"\bbg-clip-text\b|-webkit-background-clip\s*:\s*text|background-clip\s*:\s*text",
     "gradient text.", "any"),
    ("glow-shadow", 4, "smell",
     r"(box|text)-shadow\s*:[^;]*\b0(px)? 0(px)? ([2-9]\d|\d{3,})px|\bdrop-shadow-\[0_0_|\bshadow-(indigo|violet|purple|fuchsia|blue|cyan|emerald)-\d{3}(/\d+)?\b",
     "coloured glow behind an element or headline.", "any"),
    # Smell 5: fingernail cards and card inception
    ("side-stripe", 5, "smell",
     r"\bborder-l-(4|8)\b|border-left\s*:\s*[3-9]px\s+solid",
     "coloured side-stripe card.", "any"),
    ("fingernail", 5, "hint",
     r"\babsolute\b[^\"'`]*-top-[1-9][^\"'`]*\brounded-full\b|\brounded-full\b[^\"'`]*\babsolute\b[^\"'`]*-top-[1-9]",
     "pill tab sticking out of a card's top edge (fingernail).", "markup"),
    ("glass", 5, "hint",
     r"\bbackdrop-blur(-\w+)?\b|backdrop-filter\s*:\s*blur|\.(ultraThin|thin)Material\b",
     "glass blur panel. Keep it only over content that actually scrolls under it.", "any"),
    ("big-radius", 5, "hint",
     r"\brounded-(2xl|3xl|\[(1[3-9]|[2-9]\d)px\])\b|border-radius\s*:\s*(1[3-9]|[2-9]\d)px",
     "radius over 12px. Check it isn't the reason everything looks like the same card.", "any"),
    # Smell 6: emoji and icon over-decoration
    ("emoji-ui", 6, "smell", None,
     "emoji in UI text. Use one consistent icon set, or nothing.", "markup"),
    ("arrow-glyph", 6, "hint",
     r"[\u2192\u2197\u279c\u2794\u27f6]\s*(<|[\"'`])",
     "text arrow used as an icon.", "markup"),
    # Smell 7: performative copy
    ("buzzword", 7, "smell",
     r"(?i)\b(unleash|supercharge|elevate|empower|revolutioni[sz]e|turbocharge|skyrocket)\w*\s+(your|the|every|team|teams|workflow|productivity|potential|business|game|experience|creativity|growth)\b"
     r"|(?i)\b(seamless(ly)?|cutting[- ]edge|next[- ]gen(eration)?|game[- ]chang\w*|blazing(ly)?[- ]fast|world[- ]class|state[- ]of[- ]the[- ]art|harness the power|best[- ]in[- ]class|lightning[- ]fast)\b"
     r"|(?i)\bunlock (your|the|new|powerful)\b|\bintuitive (interface|experience|design|dashboard)\b|\bit'?s not just an? \w+|\b(building|shaping|defining|redefining) the future of\b",
     "performative marketing copy. Say plainly what it does.", "markup"),
    ("explain-hint", 9, "hint",
     r"(?:>|[\"'`])\s*(Click|Tap|Press|Use|Drag|Select|Choose|Hover)\b[^<\"'`]{0,50}\bto\b[^<\"'`]{0,40}(?:<|[\"'`])",
     "a sentence explaining a control (Smell 9). Put the meaning in the control's name and delete the sentence.", "markup"),
    ("disabled-instruction", 9, "smell",
     r"\bdisabled\b[^\n]*>\s*(Select|Choose|Enter|Fill in|Add|Pick|Upload)\s+(a|an|the|your|some|at least|one|files?|first)\b[^<]{0,40}<",
     "disabled button labelled with an instruction. A disabled button keeps its normal label.", "markup"),
    # Smell 8: second-order "tasteful AI" trap
    ("cream-paper", 8, "hint", None,
     "warm cream paper background (the tasteful-AI trap).", "any"),
    ("editorial-font", 8, "hint",
     r"\b(Fraunces|Playfair Display|Playfair|Cormorant( Garamond)?|Instrument Serif|DM Serif Display|Newsreader)\b",
     "editorial serif often paired with a mono (the tasteful-AI trap). Fine if the domain calls for it.", "any"),
    ("terracotta", 8, "hint",
     r"(?i)#(e07a5f|c96442|cb6843|d4693f|b5563a|c2410c|d97757|a3b18a|84a98c)\b",
     "terracotta, clay or sage accent (the tasteful-AI trap).", "any"),
    ("eyebrow-class", 1, "smell", None,
     "CSS class that styles small uppercase wide-tracked labels (an eyebrow style used across the site).", "style"),
    ("css-content-text", 2, "hint",
     r"\bcontent\s*:\s*[\"'][^\"']*[A-Za-z]{3,}[^\"']*[\"']",
     "visible words written into CSS content. Screen readers and translators miss them; is it real information?", "style"),
    # Smell 12: decoration on pictures and panels
    ("window-chrome", 12, "smell",
     r"(?i)#(ff5f56|ffbd2e|27c93f|ff5f57|febc2e|28c840)\b",
     "fake window chrome (three traffic-light dots).", "any"),
    ("accent-bar", 12, "hint",
     r"\bh-(0\.5|1|1\.5)\b[^\"'`]*\bw-(6|8|10|12|16|20|24)\b[^\"'`]*\b(bg-|rounded)|\bw-(6|8|10|12|16|20|24)\b[^\"'`]*\bh-(0\.5|1|1\.5)\b[^\"'`]*\b(bg-|rounded)",
     "short accent bar above a heading.", "markup"),
    # Additions from the Hacker News thread and similar tools
    ("unmotivated-motion", 13, "hint",
     r"\banimate-(bounce|float|spin-slow|wiggle)\b|\bdata-aos=|\bwhileInView\b|\bparallax\b|\btransition-all\b|transition\s*:\s*all\b|\brepeat:\s*Infinity\b|\.repeatForever\(",
     "motion that follows nothing (unmotivated camera move).", "any"),
    ("thin-font", 13, "hint",
     r"\bfont-(thin|extralight)\b|font-weight\s*:\s*(100|200)\b(?!\s+\d)",
     "thin font weight, hard to read on dark backgrounds.", "any"),
    ("neon-green", 13, "hint",
     r"(?i)#(00ff00|0f0|39ff14|00ff41|00e676)\b|\btext-(green|emerald|lime)-(300|400)\b[^\"'`]*\bbg-(black|zinc-9\d\d|neutral-9\d\d|slate-9\d\d|gray-9\d\d)\b",
     "green on dark (terminal cosplay).", "any"),
]

FILE_RULES = [
    # (id, smell, level, message)
    ("em-dash-flood", 7, "hint", "{n} em dashes in visible text in one file (copy reads machine-written)."),
    ("card-grid", 5, "hint", "{n} bordered rounded cards in one file. Try spacing and type contrast instead of boxes."),
    ("eyebrow-flood", 1, "smell", "{n} eyebrow labels in one file: one above every heading."),
]
CARD = re.compile(r"\brounded-(lg|xl|2xl|3xl)\b[^\"'`]*\bborder\b|\bborder\b[^\"'`]*\brounded-(lg|xl|2xl|3xl)\b")

def _compile(p):
    if p is None:
        return None
    if "(?i)" in p:  # one global flag, at the start, as Python 3.11+ requires
        p = "(?i)" + p.replace("(?i)", "")
    return re.compile(p)


COMPILED = [(rid, smell, level, _compile(p), msg, scope) for rid, smell, level, p, msg, scope in RULES]
RULE_IDS = {r[0] for r in RULES} | {r[0] for r in FILE_RULES}


def load_ignores(root):
    path = os.path.join(root, ".ui-smells-ignore")
    if not os.path.isfile(path):
        path = os.path.join(root, ".claude", "ui-smells-ignore")  # for repos that keep agent files under .claude/
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8") as fh:
        return [ln.strip() for ln in fh if ln.strip() and not ln.startswith("#")]


def ignored(rel, globs):
    rel = rel.replace(os.sep, "/")
    return any(fnmatch.fnmatch(rel, g) or fnmatch.fnmatch(rel, g.rstrip("/") + "/*") for g in globs)


def is_ui_file(path, text=None):
    ext = os.path.splitext(path)[1].lower()
    if ".min." in os.path.basename(path):
        return False
    if ext in ALWAYS_UI:
        return True
    if ext in GATED:
        if text is None:
            try:
                with open(path, encoding="utf-8", errors="replace") as fh:
                    text = fh.read(400000)
            except OSError:
                return False
        if ext == ".rs" and not RUST_UI.search(text):
            return False
        return bool(UI_MARKER.search(text))
    return False


def walk(paths, globs, root):
    for p in paths:
        if os.path.isfile(p):
            yield p
            continue
        for dirpath, dirnames, filenames in os.walk(p):
            rel_dir = os.path.relpath(dirpath, root)
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS
                                 and not ignored(os.path.join(rel_dir, d), globs))
            for f in sorted(filenames):
                full = os.path.join(dirpath, f)
                rel = os.path.relpath(full, root).replace(os.sep, "/")
                if TEST_PATH.search(rel):  # test strings are not UI; pass a test file by name to scan it
                    continue
                if not ignored(rel, globs):
                    yield full


def _cream(hexv):
    r, g, b = (int(hexv[i:i + 2], 16) / 255 for i in (0, 2, 4))
    mx, mn = max(r, g, b), min(r, g, b)
    light = (mx + mn) / 2
    if mx == mn or light < 0.86 or light > 0.975:
        return False
    sat = (mx - mn) / (1 - abs(2 * light - 1))
    h = ((g - b) / (mx - mn)) % 6 if mx == r else ((b - r) / (mx - mn) + 2 if mx == g else (r - g) / (mx - mn) + 4)
    return 25 <= h * 60 <= 60 and 0.2 <= sat <= 0.75


def _css_px(value):
    m = re.match(r"\s*(-?[\d.]+)\s*(em|rem|px)?", value)
    if not m:
        return None
    n, unit = float(m.group(1)), m.group(2) or "px"
    return n * 16 if unit in ("em", "rem") else n


def _css_eyebrows(path, lines):
    """Plain CSS blocks that style an eyebrow: uppercase + letter-spacing >= 0.08em, small or unset size."""
    out = []
    text = "\n".join(lines)
    for m in re.finditer(r"\{([^{}]*)\}", text):  # innermost blocks; selector is the text before the brace
        start = max(text.rfind("}", 0, m.start()), text.rfind("{", 0, m.start()), text.rfind(";", 0, m.start())) + 1
        sel, body = re.sub(r"/\*.*?\*/", " ", text[start:m.start()], flags=re.S).strip(), m.group(1)
        if sel.startswith("@") or not re.search(r"text-transform\s*:\s*uppercase", body):
            continue
        ls = re.search(r"letter-spacing\s*:\s*([^;]+)", body)
        if not ls or ls.group(1).strip().startswith("var("):
            continue
        px = _css_px(ls.group(1))
        if px is None or px < 1.2:  # 0.08em at 16px
            continue
        fs = re.search(r"font-size\s*:\s*([^;]+)", body)
        size = _css_px(fs.group(1)) if fs else None
        if size is not None and size > 14:
            continue
        if re.search(r"(?i)\b(button|btn|nav|tab|menu|select|input|badge|kbd)\b|(^|[\s,>])(a|button)([\s:.,>]|$)", sel):
            continue
        line_no = text.count("\n", 0, m.start()) + 1  # the line with the opening brace
        named = bool(CSS_EYEBROW_NAME.search(sel))
        out.append((line_no, sel.splitlines()[-1].strip()[:80], "smell" if named else "hint"))
    return out


def scan_text(path, text):
    """Return findings for one file's text."""
    ext = os.path.splitext(path)[1].lower()
    rel = path.replace(os.sep, "/")
    is_style = ext in STYLE_EXT
    styled = is_style or ext in (".html", ".htm", ".vue", ".svelte", ".astro")
    vendored = bool(VENDORED.search(rel))
    skeleton_file = bool(SKELETON.search(rel))
    lines = text.splitlines()
    out = []
    dash_count = cards = eyebrows = 0
    in_block = False
    in_html_comment = False
    for i, line in enumerate(lines):
        if len(line) > 2000:  # minified or data line
            continue
        stripped = line.strip()
        if in_block:
            if "*/" in line:
                in_block = False
            continue
        if re.match(r"^(\{\s*)?/\*", stripped) and "*/" not in stripped:
            in_block = True
            continue
        if in_html_comment:
            if "-->" in line:
                in_html_comment = False
            continue
        if stripped.startswith("<!--") and "-->" not in stripped:
            in_html_comment = True
            continue
        waived = set(WAIVER.findall(line))
        if i > 0:
            waived |= set(WAIVER.findall(lines[i - 1]))
        is_comment = bool(COMMENT_LINE.match(line))
        if ext in (".py",) and stripped.startswith("#"):
            is_comment = True
        if is_comment:
            continue
        code = line
        if ext == ".py":
            cut = re.search(r"\s#\s", line)
            if cut and line[:cut.start()].count('"') % 2 == 0 and line[:cut.start()].count("'") % 2 == 0:
                code = line[:cut.start()]  # a trailing comment describes the code; it isn't UI
        elif ext in TRAILING_COMMENT_EXTS:
            code = strip_trailing_comment(line)
        for rid, smell, level, rx, msg, scope in COMPILED:
            if scope == "markup" and is_style:
                continue
            if scope == "style" and not styled:
                continue
            if level == "hint" and vendored:
                continue
            if rid == "eyebrow-class":
                continue  # block rule, below
            if rid == "emoji-ui":
                m = None if "page_icon=" in code else EMOJI.search(code)
            elif rid == "cream-paper":
                m = next((h for h in HEX.findall(code) if _cream(h)), None)
            else:
                m = rx.search(code)
            if not m:
                continue
            if rid == "diagonal-gradient" and (GRADIENT_SHAPE.search(line) or SAME_FADE.search(line)):
                continue  # hard-stop shapes (chevrons) and one-colour fades are not decoration
            if rid == "pulse-dot" and (skeleton_file or SKELETON.search(line)):
                continue  # loading skeletons stand in for real in-flight work
            if rid in ("gradient-text", "glass") and stripped.startswith("-webkit-"):
                near = " ".join(lines[max(0, i - 2):i + 3]).replace(stripped, "")
                if rx.search(near):
                    continue  # the unprefixed twin is reported instead
            if rid in waived:
                continue
            out.append({"file": path, "line": i + 1, "rule": rid, "smell": smell, "level": level,
                        "message": msg, "snippet": stripped[:160]})
            if rid in ("eyebrow-tracking", "numbered-eyebrow", "slash-heading"):
                eyebrows += 1
        if not is_style:
            dash_count += len(re.findall(r"\w[\s\u00a0]*\u2014[\s\u00a0]*\w", line))
        if CARD.search(line):
            cards += 1
    if styled:
        msg = next(r[4] for r in RULES if r[0] == "eyebrow-class")
        for line_no, sel, level in _css_eyebrows(path, lines):
            near = lines[line_no - 1] + (lines[line_no - 2] if line_no > 1 else "")
            if "eyebrow-class" in WAIVER.findall(near) or (level == "hint" and vendored):
                continue
            out.append({"file": path, "line": line_no, "rule": "eyebrow-class", "smell": 1, "level": level,
                        "message": msg, "snippet": sel})
    for rid, smell, level, msg in FILE_RULES:
        n = {"em-dash-flood": dash_count, "card-grid": cards, "eyebrow-flood": eyebrows}[rid]
        limit = {"em-dash-flood": 6, "card-grid": 8, "eyebrow-flood": 4}[rid]
        if n >= limit and not re.search(r"ui-smells-ok:\s*" + rid, text):
            out.append({"file": path, "line": 1, "rule": rid, "smell": smell, "level": level,
                        "message": msg.format(n=n), "snippet": ""})
    return out


TRAILING_COMMENT_EXTS = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".css", ".scss", ".less",
                         ".vue", ".svelte", ".astro", ".swift", ".rs"}


def _quotes_balanced(text):
    return all(text.count(q) % 2 == 0 for q in ('"', "'", "`"))


def strip_trailing_comment(line):
    """Drop inline /* ... */ notes and a trailing ` // ...` note so a comment about old code isn't read as UI.

    Conservative: only when the quotes before it are balanced, and never when the
    `//` text holds markup (`<`, `>`) or follows a colon (a URL like https://).
    """
    if "/*" in line and _quotes_balanced(line):
        line = re.sub(r"/\*.*?\*/", " ", line)
    m = re.search(r"(?<![:/])\s//\s?(.*)$", line)
    if m and "<" not in m.group(1) and ">" not in m.group(1) and _quotes_balanced(line[:m.start()]):
        return line[:m.start()]
    return line


def changed_files(base, root):
    cmd = ["git", "-C", root, "diff", "--name-only", "--diff-filter=ACMR", base]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        sys.exit("ui-smells: git diff against %s failed: %s" % (base, res.stderr.strip()))
    files = res.stdout.splitlines()
    new = subprocess.run(["git", "-C", root, "ls-files", "--others", "--exclude-standard"], capture_output=True, text=True)
    if new.returncode == 0:
        files += new.stdout.splitlines()  # new files not yet added count as changed too
    return [os.path.join(root, f) for f in dict.fromkeys(files) if f]


def scan(paths, root=".", globs=None):
    globs = load_ignores(root) if globs is None else globs
    findings, scanned = [], 0
    for path in walk(paths, globs, root):
        try:
            with open(path, encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError:
            continue
        if not is_ui_file(path, text):
            continue
        scanned += 1
        for f in scan_text(path, text):
            f["file"] = os.path.relpath(f["file"], root).replace(os.sep, "/")
            findings.append(f)
    return findings, scanned


SMELL_NAMES = {1: "eyebrows", 2: "context leakage", 3: "fake telemetry", 4: "purple/aurora",
               5: "cards", 6: "emoji/icons", 7: "marketing copy", 8: "tasteful-AI trap",
               9: "explaining instead of naming", 10: "internal concepts", 12: "decoration",
               13: "extra (HN thread)"}


def report(findings, scanned):
    lines = []
    for f in findings:
        lines.append("%s:%d: [S%d %s] %s%s" % (f["file"], f["line"], f["smell"], f["rule"],
                     "(hint) " if f["level"] == "hint" else "", f["message"]))
        if f["snippet"]:
            lines.append("    " + f["snippet"])
    smells = [f for f in findings if f["level"] == "smell"]
    by = {}
    for f in smells:
        by[f["smell"]] = by.get(f["smell"], 0) + 1
    summary = ", ".join("S%d %s: %d" % (k, SMELL_NAMES.get(k, ""), v) for k, v in sorted(by.items()))
    lines.append("ui-smells %s: %d UI files, %d smell candidates, %d hints%s" % (
        VERSION, scanned, len(smells), len(findings) - len(smells), (" (" + summary + ")") if summary else ""))
    return "\n".join(lines)


def hook_mode():
    """PostToolUse hook: scan the one file just written; tell the model, never block."""
    try:
        data = json.load(sys.stdin)
        tool_input = data.get("tool_input") or {}
        path = tool_input.get("file_path") or tool_input.get("notebook_path") or ""
        root = data.get("cwd") or os.environ.get("CLAUDE_PROJECT_DIR") or "."
        if not path or not os.path.isfile(path):
            return 0
        rel = os.path.relpath(path, root)
        if rel.startswith("..") or TEST_PATH.search(rel.replace(os.sep, "/")) or any(part in SKIP_DIRS for part in rel.replace(os.sep, "/").split("/")):
            return 0
        if ignored(rel, load_ignores(root)):
            return 0
        with open(path, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
        if not is_ui_file(path, text):
            return 0
        smells = [f for f in scan_text(path, text) if f["level"] == "smell"]
        if not smells:
            return 0
        shown = smells[:8]
        msg = ["ui-smells: %d candidate(s) in %s. Check each against the ui-smells skill "
               "(.claude/skills/ui-smells/SKILL.md); fix by deleting, or waive with 'ui-smells-ok: <rule> <reason>'." % (len(smells), rel)]
        for f in shown:
            msg.append("- line %d [S%d %s] %s" % (f["line"], f["smell"], f["rule"], f["message"]))
        if len(smells) > len(shown):
            msg.append("- and %d more" % (len(smells) - len(shown)))
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse",
                                                 "additionalContext": "\n".join(msg)}}))
    except Exception:  # fail open: a broken hook must never stop the work
        return 0
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="List candidate LLM UI smells.")
    ap.add_argument("paths", nargs="*")
    ap.add_argument("--root", default=".", help="repo root for relative paths and .ui-smells-ignore")
    ap.add_argument("--changed", metavar="REF", help="only files changed against this git ref")
    ap.add_argument("--strict", action="store_true", help="exit 1 if any smell-level finding")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--no-hints", action="store_true", help="hide hint-level findings")
    ap.add_argument("--list-rules", action="store_true")
    ap.add_argument("--hook", action="store_true", help="Claude Code PostToolUse hook mode")
    args = ap.parse_args(argv)
    if args.hook:
        return hook_mode()
    if args.list_rules:
        for rid, smell, level, _, msg, _ in RULES:
            print("S%-2d %-20s %-5s %s" % (smell, rid, level, msg))
        for rid, smell, level, msg in FILE_RULES:
            print("S%-2d %-20s %-5s %s" % (smell, rid, level, msg.replace("{n}", "N")))
        return 0
    root = args.root
    paths = changed_files(args.changed, root) if args.changed else (args.paths or [root])
    findings, scanned = scan(paths, root)
    if args.no_hints:
        findings = [f for f in findings if f["level"] == "smell"]
    if args.json:
        print(json.dumps({"version": VERSION, "files_scanned": scanned, "findings": findings}, indent=1))
    else:
        print(report(findings, scanned))
    if args.strict and any(f["level"] == "smell" for f in findings):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
