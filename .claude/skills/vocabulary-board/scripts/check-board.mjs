#!/usr/bin/env node
// check-board.mjs: checks a vocabulary board before you deliver it.
//
//   node check-board.mjs board.html [--scope terms.txt] [--glossary vocabulary.md]
//
// Static checks always run. Interaction checks run when jsdom can be loaded
// (npm i jsdom in any parent folder, or set NODE_PATH). Layout and marker
// placement still need a look in a real browser; the report says so.
// --scope: a file with one required term per line; fails if any is missing.
// --glossary: writes a Markdown glossary (term, request, group) from the tiles,
//   so agents can reuse the same words outside the board.
// Exit code 0 = PASS, 1 = FAIL, 2 = usage error.

import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";

const args = process.argv.slice(2);
const file = args.find(a => !a.startsWith("--"));
const opt = name => { const i = args.indexOf(name); return i >= 0 ? args[i + 1] : null; };
if (!file || !fs.existsSync(file)) {
  console.error("usage: node check-board.mjs board.html [--scope terms.txt] [--glossary vocabulary.md]");
  process.exit(2);
}

const html = fs.readFileSync(file, "utf8");
const noComments = html.replace(/<!--[\s\S]*?-->/g, "");
const results = [];
const pass = (name, detail = "") => results.push({ ok: true, name, detail });
const fail = (name, detail = "") => results.push({ ok: false, name, detail });
const note = (name, detail = "") => results.push({ ok: null, name, detail });
const check = (cond, name, detail) => (cond ? pass(name) : fail(name, detail));

// 1. One self-contained file, no network.
const kb = (Buffer.byteLength(html) / 1024).toFixed(0);
const allowedNs = /https?:\/\/www\.w3\.org\/(2000\/svg|1999\/xlink|1999\/xhtml|XML\/1998\/namespace)/g;
const scrubbed = html.replace(allowedNs, "");
const remote = [];
const patterns = [
  [/<script\b[^>]*\bsrc\s*=/gi, "<script src>"],
  [/<link\b[^>]*\bhref\s*=\s*["']?(?!data:)/gi, "<link href> to a file"],
  [/\b(?:src|href|srcset|poster|data|action|xlink:href)\s*=\s*["']?\s*(?:https?:|\/\/)/gi, "remote src/href"],
  [/url\(\s*["']?\s*(?:https?:|\/\/)/gi, "remote url()"],
  [/@import\b/gi, "@import"],
  [/\bfetch\s*\(/g, "fetch()"],
  [/\bXMLHttpRequest\b/g, "XMLHttpRequest"],
  [/\bWebSocket\b/g, "WebSocket"],
  [/\bEventSource\b/g, "EventSource"],
  [/\bsendBeacon\b/g, "sendBeacon"],
  [/\bimport\s*\(/g, "dynamic import()"],
  [/<iframe\b/gi, "<iframe>"],
];
for (const [re, label] of patterns) if (re.test(scrubbed)) remote.push(label);
check(remote.length === 0, "No network calls or external files", "found: " + remote.join(", "));
check(/<meta[^>]+name=["']viewport["']/i.test(html), "Has a mobile viewport tag", "add <meta name=viewport>");
check(/prefers-reduced-motion/.test(html), "Respects reduced motion", "add a prefers-reduced-motion rule");
check(!/<h[1-6]\b/i.test(noComments.replace(/<script[\s\S]*?<\/script>/gi, "")), "No page heading", "remove h1-h6");

// 2. Tile data (template boards keep it in <script id="tiles">).
let tiles = null;
const m = noComments.match(/<script[^>]*id=["']tiles["'][^>]*>([\s\S]*?)<\/script>/i);
if (m) {
  try { tiles = JSON.parse(m[1]); pass("Tile data parses", tiles.length + " tiles"); }
  catch (e) { fail("Tile data parses", e.message); }
} else {
  note("Tile data", "no <script id=\"tiles\"> found; skipped tile checks (board not built from the template)");
}

const stem = w => w.toLowerCase().replace(/[^a-z0-9\u00c0-\uffff ]/g, " ").replace(/\s+/g, " ").trim();
const usesTerm = (term, req) => {
  const t = stem(term), r = " " + stem(req) + " ";
  if (!t) return false;
  if (r.includes(" " + t + " ") || r.includes(" " + t)) return true;
  // allow simple inflection on the last word ("easing" -> "ease", "handles")
  const words = t.split(" "), last = words.pop(), root = last.replace(/(ing|ed|es|s|e)$/, "");
  return root.length >= 3 && r.includes(" " + [...words, root].join(" "));
};

if (Array.isArray(tiles)) {
  const problems = [], seenTerms = new Map(), seenReq = new Set(), seenIds = new Set();
  tiles.forEach((t, i) => {
    const where = `tile ${i + 1} (${t.term || t.id || "?"})`;
    for (const k of ["id", "term", "request", "alt"]) if (!t[k] || !String(t[k]).trim()) problems.push(`${where}: missing ${k}`);
    if (!t.visual && !(Array.isArray(t.frames) && t.frames.length)) problems.push(`${where}: no visual or frames`);
    if (t.id && !/^[A-Za-z0-9-]+$/.test(t.id)) problems.push(`${where}: id must be letters, digits, dashes`);
    if (t.id && seenIds.has(t.id)) problems.push(`${where}: duplicate id`);
    seenIds.add(t.id);
    const mk = t.marker || {};
    if (!(mk.x >= 0 && mk.x <= 100 && mk.y >= 0 && mk.y <= 100)) problems.push(`${where}: marker x/y must be 0-100`);
    if (t.term) {
      const key = stem(t.term);
      if (seenTerms.has(key)) problems.push(`${where}: same term as tile ${seenTerms.get(key)}`);
      seenTerms.set(key, i + 1);
    }
    if (t.term && t.request && !usesTerm(t.term, t.request)) problems.push(`${where}: request doesn't use the term`);
    if (t.request && t.request.length > 140) problems.push(`${where}: request over 140 characters`);
    if (t.request && seenReq.has(stem(t.request))) problems.push(`${where}: duplicate request`);
    if (t.request) seenReq.add(stem(t.request));
    if (t.request && /\b(is|are|means|refers to)\b.{0,12}\b(a|an|the)\b/i.test(t.request.split(/[.!?]/)[0]) && !/^(make|add|move|use|change|give|set|turn|swap|show|keep|drop|try|let|put|replace|remove|tighten|loosen|increase|reduce|shorten|lengthen|slow|speed|align|space|round|darken|lighten|fix|can)/i.test(t.request.trim()))
      problems.push(`${where}: request reads like a definition, not something to ask for`);
    const svgs = [t.visual, ...(t.frames || [])].filter(v => typeof v === "string");
    for (const s of svgs) if (/<script\b|\son\w+\s*=/i.test(s)) problems.push(`${where}: visual contains script or event handlers`);
  });
  check(problems.length === 0, "Every tile has term, request, alt, visual and a valid marker", problems.join("\n      "));

  const scopeFile = opt("--scope");
  if (scopeFile) {
    const want = fs.readFileSync(scopeFile, "utf8").split(/\r?\n/).map(s => s.trim()).filter(s => s && !s.startsWith("#"));
    const missing = want.filter(w => !seenTerms.has(stem(w)));
    check(missing.length === 0, `Covers the scope (${want.length - missing.length}/${want.length} terms)`, "missing: " + missing.join(", "));
  }

  const glossary = opt("--glossary");
  if (glossary) {
    const rows = tiles.map(t => `| ${t.term} | ${String(t.request).replace(/\|/g, "\\|")} | ${t.group || ""} |`);
    const md = `# Vocabulary: ${path.basename(file, ".html")}\n\nWords from the vocabulary board (${path.basename(file)}). Use them when you ask for changes.\n\n| Term | Request that uses it | Group |\n| --- | --- | --- |\n${rows.join("\n")}\n`;
    fs.writeFileSync(glossary, md);
    note("Glossary written", glossary);
  }
}

// 3. Interaction checks in a simulated browser.
let JSDOM = null;
for (const base of [process.cwd() + "/", path.dirname(new URL(import.meta.url).pathname) + "/"]) {
  try { ({ JSDOM } = createRequire(base)("jsdom")); break; } catch { /* try next */ }
}
if (!JSDOM) {
  note("Interaction checks", "skipped: jsdom not found (npm i jsdom, then rerun)");
} else {
  const errors = [];
  const dom = new JSDOM(html, {
    runScripts: "dangerously",
    pretendToBeVisual: true,
    beforeParse(w) {
      w.matchMedia = q => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {} });
      w.addEventListener("error", e => errors.push(e.message));
    },
  });
  const w = dom.window, d = w.document;
  await new Promise(r => setTimeout(r, 50));
  check(errors.length === 0, "Page script runs without errors", errors.join("; "));

  const tileEls = [...d.querySelectorAll(".tile")];
  if (Array.isArray(tiles)) check(tileEls.length === tiles.length, "Every tile renders", `${tileEls.length} of ${tiles.length}`);

  // No visible text at rest, except text inside the visuals (SVG) and screen-reader text.
  const loose = [];
  const walker = d.createTreeWalker(d.body, w.NodeFilter.SHOW_TEXT);
  for (let n; (n = walker.nextNode());) {
    if (!n.textContent.trim()) continue;
    const el = n.parentElement;
    if (el.closest("script, style, svg, .sr, [hidden], [aria-hidden='true'] .note")) continue;
    if (el.closest(".note") && el.closest(".note").hidden) continue;
    loose.push(JSON.stringify(n.textContent.trim().slice(0, 40)));
  }
  check(loose.length === 0, "Only visuals and markers show at rest", "visible text: " + loose.slice(0, 5).join(", "));

  const ev = (el, type, extra = {}) => {
    const e = new w.Event(type, { bubbles: type !== "pointerenter" && type !== "pointerleave", cancelable: true });
    Object.assign(e, extra);
    for (const [k, v] of Object.entries(extra)) Object.defineProperty(e, k, { value: v });
    el.dispatchEvent(e);
  };
  const openCount = () => d.querySelectorAll('.tile[aria-expanded="true"]').length;
  const isOpen = el => el.getAttribute("aria-expanded") === "true" && !el.querySelector(".note").hidden;
  const bad = [];
  for (const el of tileEls) {
    const name = el.dataset.term;
    // keyboard
    ev(d, "keydown", { key: "Tab" });
    el.focus();
    if (!isOpen(el) || openCount() !== 1) bad.push(`${name}: focus doesn't open exactly one note`);
    const noteText = el.querySelector(".note").textContent;
    if (!noteText.includes(name)) bad.push(`${name}: note doesn't show the term`);
    ev(d, "keydown", { key: "Escape" });
    if (isOpen(el)) bad.push(`${name}: Escape doesn't close`);
    el.blur();
    // mouse hover
    ev(el, "pointerenter", { pointerType: "mouse" });
    if (!isOpen(el)) bad.push(`${name}: hover doesn't open`);
    ev(el, "pointerleave", { pointerType: "mouse" });
    if (isOpen(el)) bad.push(`${name}: pointer exit doesn't close`);
    // touch: tap opens, second tap closes, outside tap closes
    ev(el, "pointerdown", { pointerType: "touch" }); el.focus(); el.click();
    if (!isOpen(el)) bad.push(`${name}: tap doesn't open`);
    ev(el, "pointerdown", { pointerType: "touch" }); el.click();
    if (isOpen(el)) bad.push(`${name}: second tap doesn't close`);
    ev(el, "pointerdown", { pointerType: "touch" }); el.click();
    ev(d.body, "pointerdown", { pointerType: "touch" });
    if (isOpen(el)) bad.push(`${name}: outside tap doesn't close`);
    el.blur();
  }
  // one at a time
  if (tileEls.length > 1) {
    tileEls[0].focus(); ev(tileEls[1], "pointerenter", { pointerType: "mouse" });
    if (openCount() !== 1) bad.push("two notes open at once");
    ev(tileEls[1], "pointerleave", { pointerType: "mouse" }); tileEls[0].blur();
  }
  check(bad.length === 0, "Hover, focus, tap, second tap, outside tap and Escape all work", bad.join("\n      "));

  const focusable = tileEls.every(el => el.tagName === "BUTTON" || el.tabIndex >= 0);
  const labelled = tileEls.every(el => (el.querySelector(".sr")?.textContent || el.getAttribute("aria-label") || "").length > 0);
  check(focusable && labelled, "Tiles are keyboard-focusable and labelled for screen readers", "every tile needs to be a button with screen-reader text");
  w.close();
}

note("Look at it in a real browser", "open the file at phone (390 px) and desktop widths; confirm each marker sits on the named feature and no note hides its target");

const failed = results.filter(r => r.ok === false).length;
for (const r of results) {
  const tag = r.ok === true ? "PASS" : r.ok === false ? "FAIL" : "NOTE";
  console.log(`${tag}  ${r.name}${r.detail && r.ok !== true ? "\n      " + r.detail : r.detail ? " (" + r.detail + ")" : ""}`);
}
console.log(`\n${path.basename(file)}: ${kb} KB, ${failed ? "FAIL (" + failed + ")" : "PASS"}`);
process.exit(failed ? 1 : 0);
