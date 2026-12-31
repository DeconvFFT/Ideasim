# Where this skill comes from

Checked Dec 17, 2026 (UTC). Every step below was opened and read in full unless it says otherwise.

## The answer

The skill in the reel is `vocabulary-board`, published by the reel's author, Olaf Adam Bobryk, in his own GitHub repo:
https://github.com/olafBobryk/skills/blob/6a0521396d4db8a9766c6ede79b5f17109e4c27a/vocabulary-board/SKILL.md

The original file is kept byte for byte in `upstream/SKILL.md`, with its license in `upstream/LICENSE`.

## 1. The reel

- URL: https://www.instagram.com/reel/DhBhD_Psz4m/ by @olaf.bobryk ("Olaf"), posted Dec 16, 2026, about 21:00 UTC.
- Caption: "What I tell my agent to learn a domain visually / Comment WORDS to do that effectively". About 4.1K likes and 1.5K comments, nearly all "Words" (a comment-to-DM offer).
- Words burned into the video, in order: "...told him." (over an X card of Lauren Tan, @poteto), "So I use this skill", "that turns my task", "into a vocabulary board.", "So here's how" (over an xQc stream clip). Screenshots: `proof/01` to `proof/04`.
- The frames show a grid of interface examples (a budget slider from $5K to $100K+, timing chips "ASAP / Next week / Next month", a "280 ms" timing, a "44 px" handle). That is the kind of board this skill makes.
- Not seen: everything after about 7 seconds. Instagram stops playback for signed-out viewers, this session's network settings block downloads from instagram.com (HTTP 403 from the proxy), and a safety check blocked fetching the reel's data page. Nothing after that point was needed to identify the skill, but it wasn't watched.

## 2. The discussion the reel quotes

- Lauren Tan (@poteto), X, Dec 14, 2026, 1:00 AM: "learn more words", quoting vishal (@vishalvinjapuri)'s clip of xQc building with agents. https://x.com/poteto/status/2132279637657235527 (311 replies, 13.7K likes, about 1M views). Screenshot: `proof/05`.
- Her replies in the same thread: "i was being genuine btw lmao / know more words/concepts/mental models = you can describe your vision more clearly" (https://x.com/poteto/status/2132279889122476512) and a link to "You Are NOT Dumb, You Just Lack the Prerequisites" on lelouch.dev (https://x.com/poteto/status/2132284698831507849).
- No skill file in that thread. It's the idea; Olaf's skill is the tool that puts it into practice.

## 3. Finding the skill

- GitHub code search for `"vocabulary-board"` and `"vocabulary board"` returned `olafBobryk/skills vocabulary-board/SKILL.md`.
- Ruled out as the reel's skill (none are by the reel's author): kevindechang/xqc-cook-mode (a fan skill from the same xQc stream with a "board" step), IdoCohen560/quickvocab, kentoje's design vocabulary skill, masterjaso/game-vocab-skills, qdrant-labs/qdrant-video-suite.

## 4. Why this repo is the reel author's

- Same person: the GitHub profile (https://github.com/olafBobryk, screenshot `proof/06`) is "Olaf", README "Olaf Adam Bobryk". The repo's LICENSE says "Copyright (c) 2026 Olaf Bobryk". The Instagram handle is olaf.bobryk.
- Same words: the repo README describes the skill as "Turns your task into an offline visual glossary". The reel says "So I use this skill that turns my task into a vocabulary board."
- Same timing: the skill was first committed on Dec 16, 2026 at 18:11 +0100 (17:11 UTC), about four hours before the reel went up.
- Not checked: a direct link between the Instagram account and the GitHub account. The Instagram profile page needs a sign-in, and his portfolio site lists LinkedIn but not Instagram.

## 5. What was fetched

Cloned https://github.com/olafBobryk/skills.git at commit `6a0521396d4db8a9766c6ede79b5f17109e4c27a` ("Restore the original vocabulary board introduction", Dec 16, 2026 18:34 +0100).

| File | sha256 |
| --- | --- |
| vocabulary-board/SKILL.md → `upstream/SKILL.md` | cb6e9ded9de6ea738162d3bbbb6e5954b9addb84720161fbdd8ade565df06887 |
| LICENSE → `upstream/LICENSE` | 98289323acb82e1b2b980f31a20cb2126469ebb89e7b1a0747b8e58bb413bcec |
| README.md (read, not copied) | 5c62078374499064f1ce196f368a3d0efee9009d723fcc1527ad3226baaebabb |

History of the skill file: added at `ebb04d6`, a line added at `3c9f21a` ("Use this skill in any field...") and removed again at `6a05213`. The copy here is the latest.

The author's own install command is `npx skills add olafBobryk/skills --skill vocabulary-board`.

## 6. License

MIT. Copying, changing and sharing are allowed as long as the copyright and license notice stay with it. `upstream/LICENSE` and the credit line at the top of `SKILL.md` do that.
