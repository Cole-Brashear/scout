#!/usr/bin/env python3
"""List open roles from company job boards on Greenhouse, Ashby or Lever, newest first.

  jobs.py greenhouse:stripe ashby:ramp lever:palantir [-k KEYWORD]... [-l LOCATION]... [-x EXCLUDE]... [--days N] [--json]
  jobs.py scan --entry -l Chicago [-k KEYWORD]... [--days N]   search every company in assets/boards.txt
  jobs.py find "Company Name"                                  find a company's board by name
  jobs.py detect URL                                           find a company's board from its careers page
  jobs.py show URL                                             print one full posting, with the lines that usually rule a role out

-k keeps titles containing any keyword, -l keeps locations containing any location ("remote" also
matches roles flagged remote), -x drops titles containing any term. All matching ignores case.
--entry keeps junior-sounding titles and drops senior ones. --max-years N reads every match and drops the
ones asking for more experience. Both are first passes; the posting itself still has to be read.
The board name is the slug in the company's job links. A 404 means the wrong board or the wrong ATS.
Standard library only.
"""
import argparse
import html
import json
import os
import re
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

HEADERS = {"User-Agent": "scout-job-search/1.0", "Accept": "application/json"}

ATS_PATTERNS = [
    ("greenhouse", r"greenhouse\.io/(?:embed/job_board\?for=)?([A-Za-z0-9_-]+)"),
    ("ashby", r"jobs\.ashbyhq\.com/([A-Za-z0-9_.-]+)"),
    ("lever", r"jobs\.lever\.co/([A-Za-z0-9_-]+)"),
]
JUNIOR = re.compile(r"\b(associate|coordinator|specialist|analyst|representative|new grad(uate)?|early career|graduate|"
                    r"assistant|junior|entry[- ]level|rotational|apprentice|fellow|trainee)\b", re.I)
SENIOR = re.compile(r"\b(senior|sr|lead|manager|principal|staff|director|head|vp|vice president|intern|internship|"
                    r"ii|iii|iv|counsel|physician|nurse|phd|mba|talent community)\b", re.I)
RULE_OUT = re.compile(r"\d+\s*(\+|-|–|to)?\s*\d*\s*\+?\s*years?|\bdegree\b|sponsor|\$\s?\d|commission|\bOTE\b|\btravel\b|"
                      r"graduat|artificial intelligence|\bAI (tool|assist|generat)|language model|\bLLM", re.I)
BOARDS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "boards.txt")
NOT_BOARDS = {"embed", "v1", "boards", "jobs", "api"}


def fetch(url, as_json=True):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30) as r:
        body = r.read()
    return json.loads(body) if as_json else body.decode("utf-8", "replace")


def iso(value):
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value / 1000, tz=timezone.utc)
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def greenhouse(board):
    data = fetch(f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs")
    for j in data.get("jobs", []):
        yield {
            "title": j.get("title", ""),
            "location": (j.get("location") or {}).get("name", ""),
            "posted": iso(j.get("first_published") or j.get("updated_at")),
            "url": j.get("absolute_url", ""),
            "pay": "",
            "remote": None,
        }


def ashby(board):
    data = fetch(f"https://api.ashbyhq.com/posting-api/job-board/{board}?includeCompensation=true")
    for j in data.get("jobs", []):
        if j.get("isListed") is False:
            continue
        locations = [j.get("location") or ""]
        locations += [s.get("location", "") for s in j.get("secondaryLocations") or [] if isinstance(s, dict)]
        comp = j.get("compensation") or {}
        yield {
            "title": j.get("title", ""),
            "location": "; ".join(l for l in locations if l),
            "posted": iso(j.get("publishedAt")),
            "url": j.get("jobUrl", ""),
            "pay": comp.get("compensationTierSummary") or comp.get("scrapeableCompensationSalarySummary") or "",
            "remote": j.get("isRemote"),
            "type": j.get("employmentType", ""),
        }


def lever(board):
    data = fetch(f"https://api.lever.co/v0/postings/{board}?mode=json")
    for j in data:
        cats = j.get("categories") or {}
        locations = cats.get("allLocations") or [cats.get("location") or ""]
        pay = ""
        sr = j.get("salaryRange") or {}
        if sr.get("min") and sr.get("max"):
            pay = f"{sr.get('currency', '')} {sr['min']:,}-{sr['max']:,} {sr.get('interval', '')}".strip()
        yield {
            "title": j.get("text", ""),
            "location": "; ".join(l for l in locations if l),
            "posted": iso(j.get("createdAt")),
            "url": j.get("hostedUrl", ""),
            "pay": pay,
            "remote": (j.get("workplaceType") == "remote") if j.get("workplaceType") else None,
            "type": cats.get("commitment", ""),
        }


SOURCES = {"greenhouse": greenhouse, "ashby": ashby, "lever": lever}


def matches(job, keywords, locations, excludes, since, entry=False):
    title = job["title"].lower()
    if entry and (SENIOR.search(title) or not JUNIOR.search(title)):
        return False
    if keywords and not any(k in title for k in keywords):
        return False
    if excludes and any(x in title for x in excludes):
        return False
    if locations:
        loc = job["location"].lower()
        remote_ok = "remote" in locations and job.get("remote")
        if not remote_ok and not any(l in loc for l in locations):
            return False
    if since and job["posted"] and job["posted"] < since:
        return False
    return True


def find(name):
    """Boards whose slug is a plain variant of the company name. A match can be a different company with the same name."""
    words = re.findall(r"[a-z0-9]+", name.lower())
    slugs = dict.fromkeys(["".join(words), "-".join(words), words[0]] if words else [])
    slugs.update(dict.fromkeys(["join" + "".join(words), "".join(words) + "inc", "".join(words) + "careers"]))

    def probe(pair):
        ats, slug = pair
        try:
            jobs = list(SOURCES[ats](slug))
        except (urllib.error.URLError, ValueError, OSError):
            return None
        return (f"{ats}:{slug}", jobs) if jobs else None

    with ThreadPoolExecutor(8) as pool:
        return [r for r in pool.map(probe, [(a, s) for s in slugs for a in SOURCES]) if r]


def describe(hits):
    return "\n".join(f"{board}  {len(jobs)} open, e.g. {jobs[0]['title']} ({jobs[0]['location']})" for board, jobs in hits)


def detect(url):
    for ats, pat in ATS_PATTERNS:
        m = re.search(pat, url)
        if m and m.group(1).lower() not in NOT_BOARDS:
            return f"{ats}:{m.group(1)}"
    try:
        page = fetch(url, as_json=False)
    except (OSError, ValueError):
        page = ""
    found = []
    for ats, pat in ATS_PATTERNS:
        for board in re.findall(pat, page):
            tag = f"{ats}:{board}"
            if board.lower() not in NOT_BOARDS and tag not in found:
                found.append(tag)
    if found:
        return " ".join(found)
    host = re.sub(r"^https?://", "", url).split("/")[0].split(".")
    hits = find(host[-2] if len(host) > 1 else host[0])
    if hits:
        return "guessed from the web address, so check it's the right company:\n" + describe(hits)
    return "no Greenhouse, Ashby or Lever board found; this site may use Workday or its own system, so read the page directly"


def plain(markup):
    text = html.unescape(markup or "")
    text = re.sub(r"<li[^>]*>", "\n- ", text)
    text = re.sub(r"<(br|/p|/h\d|/ul|/div)[^>]*>", "\n", text)
    text = html.unescape(re.sub(r"<[^>]+>", "", text))
    return re.sub(r"\n\s*\n+", "\n", re.sub(r"[ \t\xa0]+", " ", text)).strip()


class Unreadable(Exception):
    pass


def read_posting(url, spec):
    """Title, location and full text of one posting."""
    ats, name = spec.split(":", 1)
    try:
        if ats == "greenhouse":
            m = re.search(r"gh_jid=(\d+)", url) or re.search(r"/jobs/(\d+)", url)
            if not m:
                raise Unreadable("no job number in that link")
            j = fetch(f"https://boards-api.greenhouse.io/v1/boards/{name}/jobs/{m.group(1)}")
            return j["title"], (j.get("location") or {}).get("name", ""), plain(j.get("content"))
        m = re.search(r"[0-9a-f]{8}-[0-9a-f-]{27}", url)
        if not m:
            raise Unreadable("no job id in that link")
        if ats == "ashby":
            data = fetch(f"https://api.ashbyhq.com/posting-api/job-board/{name}?includeCompensation=true")
            j = next((x for x in data.get("jobs", []) if x.get("id") == m.group(0)), None)
            if not j:
                raise Unreadable("not on the board any more, so the role is probably closed")
            pay = (j.get("compensation") or {}).get("compensationTierSummary") or "not listed"
            return j["title"], j.get("location", ""), (j.get("descriptionPlain") or plain(j.get("descriptionHtml"))) + f"\nPay: {pay}"
        j = fetch(f"https://api.lever.co/v0/postings/{name}/{m.group(0)}")
        parts = [j.get("descriptionPlain") or plain(j.get("description"))]
        parts += [x["text"] + "\n" + plain(x["content"]) for x in j.get("lists", [])]
        return j["text"], (j.get("categories") or {}).get("location", ""), "\n".join(
            parts + [j.get("additionalPlain") or plain(j.get("additional")), j.get("salaryDescriptionPlain") or ""])
    except urllib.error.HTTPError as e:
        raise Unreadable("not on the board any more, so the role is probably closed" if e.code == 404 else f"HTTP {e.code}")
    except (OSError, ValueError) as e:
        raise Unreadable(f"could not read the posting ({e})")


def years_asked(body):
    """The most years of experience any required line asks for, using the low end of a range. None if no line says."""
    asked = []
    for line in body.split("\n"):
        needed = "experience" in line.lower() or re.match(r"\s*[-•*·]", line)
        if not needed or re.search(r"prefer|a plus|nice to have|bonus|ideally \d|in a row|after \d|vest|leave|sabbatical", line, re.I):
            continue
        asked += [int(n) for n in re.findall(r"(\d{1,2})\s*(?:\+|(?:-|–|to)\s*\d+\+?)?\s*(?:years?|yrs)", line, re.I)]
    return max(asked) if asked else None


def show(url, board=None):
    spec = board or (detect(url) if re.search(r"greenhouse|ashby|lever", url) else None)
    if not spec or ":" not in spec or "\n" in spec:
        return "add the board, for example: jobs.py show URL greenhouse:asana"
    try:
        title, where, body = read_posting(url, spec)
    except Unreadable as e:
        return str(e)
    flags = []
    for line in body.split("\n"):
        m = RULE_OUT.search(line)
        if m:
            flags.append("> " + line[max(0, m.start() - 120):m.end() + 160].strip())
    return f"{title} | {where}\n\nCHECK THESE FIRST\n" + "\n".join(flags) + "\n\nFULL POSTING\n" + body


def main():
    if len(sys.argv) >= 2 and sys.argv[1] == "detect":
        if len(sys.argv) != 3:
            sys.exit("usage: jobs.py detect URL")
        print(detect(sys.argv[2]))
        return
    if len(sys.argv) >= 2 and sys.argv[1] == "find":
        if len(sys.argv) < 3:
            sys.exit('usage: jobs.py find "Company Name"')
        hits = find(" ".join(sys.argv[2:]))
        print(describe(hits) if hits else "no board found by name; open the company's careers page and look at where its Apply links go")
        return
    if len(sys.argv) >= 2 and sys.argv[1] == "show":
        if len(sys.argv) not in (3, 4):
            sys.exit("usage: jobs.py show URL [ats:board]")
        print(show(*sys.argv[2:]))
        return

    ap = argparse.ArgumentParser(description="List open roles from Greenhouse, Ashby or Lever boards.")
    ap.add_argument("boards", nargs="+", help="ats:board, e.g. greenhouse:stripe ashby:ramp lever:palantir, or scan for every company in assets/boards.txt")
    ap.add_argument("-k", "--keyword", action="append", default=[], help="keep titles containing this (repeatable)")
    ap.add_argument("-l", "--location", action="append", default=[], help="keep locations containing this (repeatable)")
    ap.add_argument("-x", "--exclude", action="append", default=[], help="drop titles containing this (repeatable)")
    ap.add_argument("--days", type=int, help="only roles posted in the last N days")
    ap.add_argument("--entry", action="store_true", help="keep junior-sounding titles, drop senior ones")
    ap.add_argument("--max-years", type=int, help="read each match and drop those asking for more years of experience")
    ap.add_argument("--json", action="store_true", help="print JSON instead of a table")
    args = ap.parse_args()

    keywords = [k.lower() for k in args.keyword]
    locations = [l.lower() for l in args.location]
    excludes = [x.lower() for x in args.exclude]
    since = datetime.now(timezone.utc) - timedelta(days=args.days) if args.days else None

    scanning = args.boards[0] == "scan"
    if scanning:
        with open(BOARDS_FILE) as f:
            listed = [line.strip() for line in f if line.strip() and not line.startswith("#")]
        args.boards = list(dict.fromkeys(listed + args.boards[1:]))

    def load(spec):
        ats, _, board = spec.partition(":")
        if ats not in SOURCES or not board:
            return [], f"{spec}: use ats:board with ats one of greenhouse, ashby, lever"
        try:
            jobs = list(SOURCES[ats](board))
        except urllib.error.HTTPError as e:
            hint = " (wrong board name or wrong ATS, not 'no openings')" if e.code == 404 else ""
            return [], f"{spec}: HTTP {e.code}{hint}"
        except (urllib.error.URLError, ValueError, OSError) as e:
            return [], f"{spec}: {e}"
        kept = [dict(j, company=board, board=spec) for j in jobs if matches(j, keywords, locations, excludes, since, args.entry)]
        return kept, None if scanning else f"{spec}: {len(kept)} of {len(jobs)} open roles match"

    with ThreadPoolExecutor(12) as pool:
        loaded = list(pool.map(load, args.boards))
    results = [j for kept, _ in loaded for j in kept]
    notes = [note for _, note in loaded if note]
    if args.max_years is not None:
        def ask(j):
            try:
                return years_asked(read_posting(j["url"], j["board"])[2])
            except Unreadable:
                return None

        with ThreadPoolExecutor(8) as pool:
            for j, y in zip(results, pool.map(ask, results)):
                j["years"] = y
        dropped = [j for j in results if (j["years"] or 0) > args.max_years]
        results = [j for j in results if (j["years"] or 0) <= args.max_years]
        notes.append(f"dropped {len(dropped)} asking for more than {args.max_years} years")
    if scanning:
        notes.append(f"scanned {len(args.boards)} boards, {len(results)} roles match")

    results.sort(key=lambda j: j["posted"] or datetime.min.replace(tzinfo=timezone.utc), reverse=True)

    if args.json:
        for j in results:
            j["posted"] = j["posted"].date().isoformat() if j["posted"] else None
        print(json.dumps(results, indent=2))
    else:
        for j in results:
            date = j["posted"].date().isoformat() if j["posted"] else "----------"
            pay = f" | {j['pay']}" if j.get("pay") else ""
            if "years" in j:
                pay += f" | asks {j['years']}+ yrs" if j["years"] is not None else " | years not stated"
            print(f"{date} | {j['company']} | {j['title']} | {j['location'] or 'n/a'}{pay}\n           {j['url']}")
    for n in notes:
        print(n, file=sys.stderr)


if __name__ == "__main__":
    main()
