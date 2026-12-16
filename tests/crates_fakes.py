"""Hand-made records shaped like crates.io and GitHub search responses, for the crates backtest tests.

Nothing here is copied from a real crate: names, owners, descriptions and README text are made up."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

# About 1,300 characters of plain English prose, written for these tests.
ENGLISH = (
    "This tool reads the files in your project and tells you which of them are out of date. It is small and it is "
    "fast, and it works with the tools you already use. You can run it by hand or from a script, and it will print "
    "a short report that you can read in a few seconds. The report lists each file, the time it was last changed, "
    "and the reason it needs a fresh build. When a file is fine, the tool says nothing about it, so the report stays "
    "short even in a large project. It keeps a small cache in the build folder, and you can delete that cache at "
    "any time without losing anything. The first run is slower because it has to look at every file once. After "
    "that it only looks at the files that changed, which is why it is quick on a laptop. It does not need a server "
    "and it does not send anything over the network. If you want to use it in a build script, call the library "
    "function with the path to your project and it will return the same list as the command. Errors are plain "
    "values that you can match on, and every error says which file caused it and what to do next. The code is "
    "tested on Linux, macOS and Windows, and it builds on the stable compiler. Bug reports and small patches are "
    "welcome, and the issue tracker has a short guide for your first change to the project."
)


def readme_html(prose=ENGLISH, code_lines=0, extra=""):
    code = "".join(f"let x{i} = {i};\n" for i in range(code_lines))
    pre = f"<pre><code>{code}</code></pre>" if code_lines else ""
    return f"<h1>Title</h1>\n<p>{prose}</p>\n{pre}{extra}"


def version(crate="widget", num="0.1.0", created="2026-09-20T10:00:00.000000Z", license="MIT",
            repo="https://github.com/alice/widget", bins=None, loc=500, desc="Finds stale files in a project.",
            readme_path="default", vid=1001, pub_id=7, yanked=False):
    return {
        "id": vid, "crate": crate, "num": num, "created_at": created, "updated_at": created,
        "license": license, "repository": repo, "bin_names": [] if bins is None else bins,
        "linecounts": None if loc is None else {"languages": {"Rust": {"code_lines": loc, "comment_lines": 3,
                                                                          "files": 2}},
                                                "total_code_lines": loc, "total_comment_lines": 3},
        "published_by": None if pub_id is None else {"id": pub_id, "login": f"user{pub_id}", "name": "A Person",
                                                     "url": f"https://github.com/user{pub_id}"},
        "readme_path": f"/api/v1/crates/{crate}/{num}/readme" if readme_path == "default" else readme_path,
        "dl_path": f"/api/v1/crates/{crate}/{num}/download", "yanked": yanked, "description": desc,
        "has_lib": not bins, "edition": "2024", "crate_size": 12000, "downloads": 0,
    }


def detail(name="widget", versions=None, created=None, downloads=0, repo=None):
    vs = versions if versions is not None else [version(crate=name)]
    first = min(vs, key=lambda v: v["created_at"])
    return {
        "crate": {"id": name, "name": name, "created_at": created or first["created_at"], "downloads": downloads,
                  "repository": repo if repo is not None else first["repository"], "num_versions": len(vs),
                  "versions": [v["id"] for v in vs], "description": first["description"]},
        "versions": vs, "keywords": [], "categories": [],
    }


def listed(name, created, downloads=0, repo=None):
    repo = f"https://github.com/o-{name}/{name}" if repo is None else repo
    return {"id": name, "name": name, "created_at": created, "updated_at": created, "downloads": downloads,
            "recent_downloads": downloads, "repository": repo,
            "description": "made up", "num_versions": 1, "newest_version": "0.1.0", "max_version": "0.1.0",
            "default_version": "0.1.0", "exact_match": False}


def gh_item(full_name, created="2026-09-01T00:00:00Z", fork=False, owner_type="User"):
    owner = full_name.split("/")[0]
    return {"full_name": full_name, "name": full_name.split("/")[1], "created_at": created, "fork": fork,
            "owner": {"login": owner, "type": owner_type}, "stargazers_count": 0, "private": False}


def gh_response(items, incomplete=False):
    return json.dumps({"total_count": len(items), "incomplete_results": incomplete, "items": items}).encode()


class FakeClock:
    """Monotonic seconds and wall time that only move when the code sleeps or a test advances them."""

    def __init__(self, start=1_797_000_000.0):
        self.t = start
        self.sleeps = []

    def monotonic(self):
        return self.t

    def sleep(self, s):
        self.sleeps.append(s)
        self.t += max(0.0, s)

    def now(self):
        import datetime as dt
        return dt.datetime.fromtimestamp(self.t, dt.timezone.utc)

    def advance(self, s):
        self.t += s


class FakeCratesWorld:
    """A made-up crates.io and GitHub: a seeded population of crates, served as listing pages, crate records, READMEs,
    publisher listings and search answers. `truth` holds each crate's label. `page_size` stands in for per_page."""

    def __init__(self, n=1500, seed=1, page_size=10, start="2026-06-20", end="2026-10-15", bulk_owner_crates=14):
        import base64
        import datetime as dt
        import random
        self._b64, self._dt = base64, dt
        rng = random.Random(seed)
        t0 = dt.datetime.fromisoformat(start).replace(tzinfo=dt.timezone.utc).timestamp()
        t1 = dt.datetime.fromisoformat(end).replace(tzinfo=dt.timezone.utc).timestamp()
        self.page_size, self.calls, self.gh_calls = page_size, [], []
        self.crates, self.truth, self.gh = {}, {}, {}
        for i in range(n):
            t = rng.uniform(t0, t1)
            self._add(rng, f"k{i:05d}", t, owner=f"u{rng.randrange(int(n * 0.85))}")
        base = rng.uniform(t0 + 40 * 86400, t1 - 5 * 86400)
        for j in range(bulk_owner_crates):  # one bulk publisher: many crates within a few days
            self._add(rng, f"bulk{j:02d}", base + j * 3600, owner=f"bulkorg{j}", uid=999_999_999)
        self.by_time = sorted(self.crates.values(), key=lambda c: c["t"], reverse=True)

    def _add(self, rng, name, t, owner, uid=None):
        import hashlib
        dt = self._dt
        if rng.random() < 0.12:
            name += "-core"
        created = dt.datetime.fromtimestamp(t, dt.timezone.utc).isoformat().replace("+00:00", "Z")
        repo = None if rng.random() < 0.15 else f"https://github.com/{owner}/{name}"
        dl = rng.choice([rng.randrange(0, 100)] * 6 + [rng.randrange(100, 500)] * 3 + [rng.randrange(500, 6000)] * 3)
        c = {"name": name, "t": t, "created": created, "owner": owner, "repo": repo, "downloads": dl,
             "uid": uid or int(hashlib.sha256(owner.encode()).hexdigest()[:7], 16) + 1,
             "license": "GPL-3.0-only" if rng.random() < 0.08 else "MIT OR Apache-2.0",
             "bins": [name] if rng.random() < 0.3 else [], "loc": 40 if rng.random() < 0.05 else 800,
             "readme_ok": rng.random() > 0.08}
        self.crates[name] = c
        self.truth[name] = int(dl >= 500 and rng.random() < 0.6)
        u = rng.random()
        if repo and u > 0.05:
            created_repo = "2026-01-05T00:00:00Z" if u < 0.1 else "2026-08-01T00:00:00Z"
            self.gh[f"{owner}/{name}".lower()] = gh_item(f"{owner}/{name}", created=created_repo, fork=u > 0.95)

    def put(self, name, t, owner, downloads, y, bins=()):
        """Add a crate that passes every rule, created at epoch seconds t."""
        import hashlib
        dt = self._dt
        created = dt.datetime.fromtimestamp(t, dt.timezone.utc).isoformat().replace("+00:00", "Z")
        self.crates[name] = {"name": name, "t": t, "created": created, "owner": owner,
                             "repo": f"https://github.com/{owner}/{name}", "downloads": downloads,
                             "uid": int(hashlib.sha256(owner.encode()).hexdigest()[:7], 16) + 1,
                             "license": "MIT", "bins": list(bins), "loc": 800, "readme_ok": True}
        self.truth[name] = y
        self.gh[f"{owner}/{name}".lower()] = gh_item(f"{owner}/{name}", created="2026-08-01T00:00:00Z")
        self.by_time = sorted(self.crates.values(), key=lambda c: c["t"], reverse=True)

    # -- record builders, shared with the naive reference in the tests
    def listed(self, c):
        return listed(c["name"], c["created"], downloads=c["downloads"], repo=c["repo"] or "")

    def detail(self, c):
        v = version(crate=c["name"], created=c["created"], license=c["license"], repo=c["repo"], bins=c["bins"],
                    loc=c["loc"], pub_id=c["uid"], vid=int(c["t"] * 1000) % 10_000_000)
        return detail(c["name"], versions=[v])

    def readme(self, c):
        return (200, readme_html()) if c["readme_ok"] else (404, "")

    def user_crates(self, uid):
        return [self.listed(c) for c in self.by_time if c["uid"] == uid]

    # -- transport and gh runner
    def __call__(self, url, headers):
        import json
        from urllib.parse import parse_qs, urlsplit
        self.calls.append(url)
        p = urlsplit(url)
        q = parse_qs(p.query)
        if p.hostname == "static.crates.io":
            name = p.path.split("/")[2]
            st, html = self.readme(self.crates[name])
            return st, html.encode()
        if p.path == "/api/v1/crates" and "seek" in q:
            tok = q["seek"][0]
            us = json.loads(self._b64.urlsafe_b64decode(tok + "=" * (-len(tok) % 4)))[0]
            page = [self.listed(c) for c in self.by_time if c["t"] * 1e6 <= us][:self.page_size]
            return 200, json.dumps({"crates": page, "meta": {"total": len(self.crates), "next_page": None}}).encode()
        if p.path == "/api/v1/crates" and "user_id" in q:
            page = self.user_crates(int(q["user_id"][0]))
            return 200, json.dumps({"crates": page, "meta": {"total": len(page), "next_page": None}}).encode()
        name = p.path.rsplit("/", 1)[1]
        if name in self.crates:
            return 200, json.dumps(self.detail(self.crates[name])).encode()
        return 404, b'{"errors": [{"detail": "Not Found"}]}'

    def gh_runner(self, argv):
        self.gh_calls.append(argv[-1])
        repos = [t.removeprefix("repo:").lower() for t in argv[-1].removeprefix("q=").split() if t.startswith("repo:")]
        return 0, gh_response([self.gh[r] for r in repos if r in self.gh]), b""
