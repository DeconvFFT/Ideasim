# Where ui-smells comes from, with proof

Researched Dec 17, 2026. Full notes, with every source and fetch time, are in the task's research file; this page keeps what a reader needs to check the claims.

## The reel

- Instagram reel DhBizcjuoQE by @liamjohnston.ai (Liam Johnston, Promptible), posted Dec 16, 2026. About 66 to 67 seconds.
- Caption: "Comment "AUDIT" and I'll send you UI Smells + my full setup guide. Simon Willison ran it on one of his own projects and it caught AI design he'd missed. Run it before your next customer sees your site." Hashtags: #claudecode #webdesign #claudeai #vibecoding.
- Watched in full three times in a cloud browser, with 30 screenshots taken while it played (about one every 10 seconds plus short bursts) and one saved frame from the post page. Every screenshot is listed with its caption and any visible URL in `proof/reel/INDEX.md`. The screenshots are in `proof/reel/` (master copy only; at 7 MB they are left out of each repo's copy).
- Audio: not heard. The cloud browser has no sound, and downloading the video to transcribe it was not possible because Instagram's hosts are not allowed in this project's network settings. The one step that would unblock it: allow Instagram hosts in Network access. Captions and frames were read instead.
- Comments: 67. Without an Instagram sign-in only the first two load ("Audit", "Audit 🙌"); the rest sit behind a sign-in wall, which I did not pass. Neither visible comment, nor the caption, holds a link. The "setup guide" is sent by DM to people who comment, so I did not request it; I found the published original instead (below).

### What it shows, by time (seconds, approximate)

"Saved" names the screenshot that shows the row. "Seen while playing" means I saw it during playback but no screenshot caught it, so it rests on my notes alone.

| Time | On screen | Caption | Saved |
|---|---|---|---|
| 0 to 3 | Simon Willison's photo and name | SIMON WILLISON / CO-CREATOR OF DJANGO / IT CAUGHT HIS / AI DESIGN | `page-…20-35-50-359Z.png` to `…20-35-51-763Z.png` |
| 7 to 9 | the gist page: 7 revisions, 1,609 stars, 155 forks | (seen while playing) | seen while playing |
| 10 to 15 | a dark "Pulsewatch" landing page; its pill badge has a drawn box around it (other flags seen while playing) | EVERYTHING ON YOUR | `page-…20-34-21-527Z.png` |
| 15 to 17 | the same page with the flagged parts removed | TAKE THINGS AWAY (seen while playing) | seen while playing |
| 18 to 20 | a card reading WHAT YOU SELL / WHERE TO CLICK | IT GOES (ONE RULE seen while playing) | `page-…20-34-32-742Z.png` |
| 23 to 26 | a "Flowly" page with "01 / CONNECT" labels above each section, one boxed | STYLE LABELS ABOVE | `page-…20-34-34-360Z.png`, `…20-34-34-506Z.png` |
| 28 to 30 | a purple glow behind a headline | | seen while playing |
| 32 | a "Live" badge | | seen while playing |
| 35 to 40 | Liam's own newsletter page in a phone, then its outline with numbered labels ("01 / THE WEEK") in drawn boxes | BUILT WITH AI, then SITTING ALL OVER | `page-…20-34-45-274Z.png` to `…20-34-48-341Z.png` |
| 46 | presenter only | YOUR COPY / NEXT | `page-…20-34-56-412Z.png`, `…20-34-56-619Z.png` |
| 49 | purple page: "Unleash your potential / Now with next-gen AI", strong purple glow | | `page-…20-34-59-591Z.png` |
| 52 | a privacy app: "Built with encryption, offline-first, and zero tracking", flagged | | seen while playing |
| 55 to 58 | a Claude-style prompt box (model picker set to Medium effort) as the gist URL is typed | THE LINK AND, then SAY AUDIT (RUN THIS BEFORE seen while playing) | `page-…20-34-19-768Z.png`, `…20-34-19-872Z.png`, `frame-58s-gist-id-in-claude-prompt.jpg` |
| 61 | a "ReviewAI" page | IT'LL CATCH EVERY | `page-…20-35-09-338Z.png` |
| 64 | a 3 by 3 grid of AI landing pages | | `page-…20-35-10-877Z.png`, `…20-35-11-006Z.png` |
| 66 | end screen, "Watch again on Instagram" | (COMMENT AUDIT seen while playing) | `page-…20-35-23-338Z.png` and eight more |

The word "audit" appears only as the caption SAY AUDIT; it is never typed in the prompt box, and without audio I can't tell whether it means "say audit to Claude" or "comment AUDIT". The gist page at 7 to 9 s showed 7 revisions; the gist has 10 now, so the clip was filmed before the gist's 8th revision (the 10th is dated Dec 12). That count rests on what I saw while playing; no screenshot caught it.

What it teaches: AI-built pages share a small set of decorations (eyebrow labels, fake live status, purple glow, hype copy, leaked build details). Give Claude the smell guide (the reel types the gist link into its prompt box), have it audit the page against it, and delete what it flags before a customer sees the page. What is said after the link was not seen or heard; "audit for these" is Simon Willison's wording (HN 50784350).

## The original: proof it is the birep gist

- "LLM UI Smells & How to Avoid Them" by Taylor Finley (GitHub `birep`): gist `bb865b2799d3f86d55fde62d7911afbb`. The reel types the URL into a prompt box at about 55 to 58 s. One screenshot shows `ps://gist.github.com` being typed, the next shows `ep/bb865b2799d3f86` (the first 15 characters of this id), and the saved 58 s frame shows `99d3f86d55fde62d7911afbb` (the last 24). The two pieces overlap on `99d3f86` and join into the full id. The gist page seen at 7 to 9 s had the same title and owner, but no screenshot caught it.
- Licence: public domain, stated by the author in the gist's note (Dec 12) and in gist comment 6528865 ("Public domain, do as thou wilt").
- Current text: revision 04209d8 (Dec 12), saved as `upstream/LLM_UI_SMELLS.md`, sha256 `2bff53f9b756caa4e3dc6ff029af48f6453ddcb36f286b6c054d030f229ca13d`, 10,576 bytes. The API reports 10,587 bytes. On Dec 17 I opened the live raw file (blob 523d530) in the cloud browser and compared its text with the saved copy: after collapsing whitespace both are 10,452 characters and match word for word. So the 11-byte gap is whitespace only (the saved copy has no CR and no trailing spaces, so the live file probably has trailing spaces). It is not checked byte for byte, because this session's network blocks gist.githubusercontent.com for direct downloads.
- Ten revisions, all by birep. Revisions 2 to 5 (Nov 13) added Smells 9 to 12 and a five-step String Audit; revisions 6 and 7, minutes later, removed them. I read them through the GitHub API and restored them in my own words in `reference/smells.md`.
- Simon Willison's part: his HN comment 50784350 (Dec 6) says he dropped the raw gist into a project, told it to "audit for these", and it "caught a couple I had missed". His blog link post of Dec 7 links the gist and notes something it flagged that he had not yet removed; the wording differs from the HN comment. Neither names the project or the smells it caught, so the reel's claim is accurate but can't be checked further.
- Hacker News thread 50783703 (1,159 points, 369 comments; 294 readable through Algolia, the rest dead or deleted). The author's comments say the guide was mostly AI-compiled from their notes, is meant to be fed to agents, and sits in their system prompt.

## Liam's "full setup guide"

Not found in public. Liam's GitHub (Liamrjohnston, linked from promptible.io) has 14 repos, none about UI smells; the closest, `landing-page-master-skill` (MIT), audits landing pages but doesn't cite the gist. His other skills link a Notion setup guide sent by DM. So this skill doesn't claim to match his setup; it builds on the original he credits.

## What this skill adds, and what it borrows

Written from scratch: `scripts/scan.py` (41 checks), `scripts/check.py`, the fixtures, the hook and the agent templates. No code was copied from any tool below.

| Prior work | Licence | What I took (ideas only) |
|---|---|---|
| MisreadableMind/llm-ui-smells | none stated | before/after fixtures, "candidates, not verdicts", `--strict`, "the brief overrides", the "invented evidence" and "unmotivated motion" checks. Its scanner's code could not be read (see below) and isn't used. |
| educlopez/ui-craft (ui-craft-detect) | MIT | PostToolUse hook on the edited file only, silent when clean, fails open (mine adds context instead of blocking); the em-dash flood, numbered eyebrow and placeholder copy checks. |
| pbakaus/impeccable | Apache-2.0 | waiver comments; rule names as a cross-check |
| Uncodixfy / design-anti-patterns | not stated | numeric thresholds: radius over 12 px, glow blur |
| MengTo audit-ai-design-slop | not stated | report shape: ranked findings, end with the single biggest removal |
| yage.ai two-step audit | n/a | generate from positive anchors, then audit in a fresh context |
| HN thread and gist comments | n/a | Smell 13 list (thin fonts, green on dark, fake "Connected", motion that follows nothing, arrow glyphs, glass tab bars) |

No source reports a measured before/after effect for any of these tools. The evidence is anecdotal (Simon's "caught a couple", the author's own use, one GitHub issue that removed fake status chips). So the bar for this skill is set on things it can measure: recall on planted smells, silence on clean near-misses, and candidate counts over time in each repo (`proof/baseline.md`).

## Could not open, and why

- Reel audio: the cloud browser has no sound output, and a download to transcribe failed because Instagram hosts are not allowed in Network access. Captions and frames were read instead.
- Reel comments 3 to 67: Instagram shows a sign-in wall after the first two. I did not sign in.
- Liam's setup guide: delivered by DM only.
- news.ycombinator.com: the fetch tool returned a client error twice; the thread was read through hn.algolia.com instead.
- Gist revisions page and raw files: blocked by robots.txt for the fetch tool; revisions were read through api.github.com.
- MisreadableMind/llm-ui-smells scanner source: github.com hit the fetch service's rate limit; jsDelivr returned the .py as binary. Its README was read.
- github.com/cosmicspork/tracon/issues/1573: fetch service rate limit, three tries.
- A Claude artifact linked in the HN thread (jodacola's demo): needs a claude.ai sign-in; not attempted.
- Impeccable's own README: not fetched; its licence and rules come from a botmonster.com write-up.
