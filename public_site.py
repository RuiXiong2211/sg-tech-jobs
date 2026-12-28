"""Builds the public site, SG Tech Jobs: a static folder from this app's page and its current listings.

Usage: uv run public_site.py [out dir, default site]. Serve the folder with any static host.

Nothing personal goes out: every job is reset to "new" with no notes, and mail and the owner's own added jobs stay
behind. Of each description only the first few lines go out, as a preview. Levels.fyi's and MyCareersFuture's listings are included; the maintainer has approval to show
them. Visitors' shortlists and notes live in their own browser (public/shim.js).
"""
import html
import json
import re
import shutil
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import unquote

import db
import logos
import role_pages
import server
from settings import load_profile

ROOT = Path(__file__).parent
PUBLIC_FIELDS = ("id", "source", "company", "title", "url", "location", "region", "role", "level", "posted", "salary_min", "salary_max",
                 "agency", "team", "salary_from_mcf", "first_seen")
SKIP_SOURCES = {"manual"}
ICON = re.compile(r'<link rel="icon" href="data:image/svg\+xml,([^"]+)">')
PREVIEW_LENGTH = 320
ROLE_HEADING = re.compile(r"^(?:about the (?:role|job|position|opportunity)|the role|the opportunity|role overview|job description|"
                          r"what you(?:['’]ll| will) (?:do|be doing)|(?:key |job )?responsibilities)[ \t]*[:?]?[ \t]*$", re.IGNORECASE | re.MULTILINE)
SWAPS = [  # (text in index.html, text on the public site)
    ('level: ["mid", "senior"], noAgency', "level: Object.keys(LABELS.level), noAgency"),  # visitors start on every level
    ('src: "/logo?company=" + encodeURIComponent(name)', 'src: "logos/" + data.logo_files[name]'),
    ("if (!data.gmail) nodes.push(gmailHelp());", "if (!data.gmail && !window.PUBLIC) nodes.push(gmailHelp());"),
    (("To apply, open Claude Code in this app's folder and say “prepare my shortlist”. You see every answer first, and nothing is submitted until you confirm. "
      "It needs the Claude in Chrome extension, and you do the logins and CAPTCHAs yourself."),
     "Your shortlist, statuses and notes are saved in this browser only. No account needed."),
    ("Jobs are fetched at 9am and 9pm while the schedule is on, or any time with Fetch now.", "Jobs are refreshed twice a day."),
    ("<title>SG tech jobs</title>", "<title>SG Tech Jobs: Singapore tech and finance jobs</title>"),
    ('stroke-width="2.5"/></svg>SG tech jobs</h1>', 'stroke-width="2.5"/></svg>SG Tech Jobs</h1>'),
    ("Can't reach the app. Start it again, then reload this page.", "Couldn't load the jobs. Check your connection, then reload this page."),
    ("No description saved for this job. Open the posting to read it.", "Read the full description on the employer's site."),
    ("The list is in manual_sites in config.json.", "Each link opens the site in a new tab."),
    ("Click Fetch now at the top to get them. The first fetch takes a few minutes.", "The list is being updated. Check back in a few minutes."),
]


TITLE = "SG Tech Jobs: Singapore tech and finance jobs"
SUMMARY = ("tech and finance jobs in Singapore, with pay where it is listed. From employers' careers sites, MyCareersFuture, "
           "Hacker News and Levels.fyi. Free, no account.")
LATEST_ON_PAGE = 50  # also written into the page itself, for search engines that don't wait for scripts
# Pinned, with its hash, so the browser refuses the counter if the file is ever changed. https://www.goatcounter.com/help/countjs-versions
COUNTER_SCRIPT = ('src="https://gc.zgo.at/count.v5.js" crossorigin="anonymous" '
                  'integrity="sha384-atnOLvQb9t+jTSipvd75X2yginT4PjVbqDdlJAmxMm+wYElFmeR6EmLP5bYeoRVQ"')
# robots.txt is a request, not a lock: well-behaved bots follow it and scrapers can ignore it.
WELCOME_BOTS = ("Googlebot", "Google-InspectionTool", "Bingbot", "DuckDuckBot", "Applebot", "LinkedInBot", "Twitterbot", "facebookexternalhit",
                "TelegramBot", "WhatsApp", "Slackbot-LinkExpanding")
ABOUT_STYLE = """.headline { margin-bottom:14px; }
.popular { display:flex; align-items:baseline; gap:18px; margin:8px 0 -4px; font-size:14px; } .popular h2 { color:var(--band-soft); font-size:14px; font-weight:400; letter-spacing:0; white-space:nowrap; }
.popular ul { display:flex; flex-wrap:wrap; gap:0 18px; margin:0; padding:0; list-style:none; }
.popular a { display:inline-flex; align-items:center; min-height:28px; font-weight:500; text-decoration-color:#ffffff59; text-underline-offset:4px; white-space:nowrap; } .popular a:hover { text-decoration-color:#fff; }
.about { max-width:1208px; margin:0 auto; padding:0 24px 56px; color:var(--soft); font-size:14px; } .about::before { content:""; display:block; margin-bottom:32px; border-top:1px solid var(--line); }
.about h2 { color:var(--ink); } .about h3 { margin:24px 0 10px; color:var(--ink); font-size:14px; } .about p { margin-top:6px; max-width:80ch; } .about nav { scroll-margin-top:8px; } .about summary { margin-top:24px; }
.about li { margin-bottom:4px; overflow-wrap:anywhere; } .about .pills { display:flex; flex-wrap:wrap; gap:8px; margin:0; padding:0; list-style:none; } .about .pills li { margin:0; }
.about .pills a { display:inline-flex; align-items:center; min-height:38px; padding:0 14px; border:1px solid var(--line); border-radius:999px; background:var(--panel); color:var(--ink); font-weight:500; text-decoration:none; }
.about .pills a:hover { border-color:var(--accent); color:var(--accent); }
@media (max-width:900px) { .headline { margin-bottom:12px; } .about { padding:0 16px 48px; } .about .pills a { min-height:40px; } .about summary { margin-top:14px; padding:10px 0; }
  .popular { overflow-x:auto; scrollbar-width:none; margin:4px -16px -10px; padding:0 16px; } .popular h2 { position:absolute; clip-path:inset(50%); } .popular ul { flex-wrap:nowrap; } .popular a { min-height:40px; outline-offset:-2px; } }
"""
POPULAR = ("software-engineer-jobs-singapore", "ai-machine-learning-jobs-singapore", "cybersecurity-jobs-singapore", "accounting-jobs-singapore",
           "govtech-jobs-singapore", "google-jobs-singapore")
HEADLINE_SPOT, POPULAR_SPOT = "<!-- public: headline -->", "<!-- public: popular searches -->"  # in index.html, around the search box


def counted(jobs: list[dict[str, Any]], text: str) -> str:
    """The text, opening with the number of jobs in Singapore, rounded down to a hundred."""
    count = sum(job["region"] == "singapore" for job in jobs) // 100 * 100
    return f"{count:,}+ {text}" if count else text[0].upper() + text[1:]


def summary(jobs: list[dict[str, Any]]) -> str:
    """What search results show under the title."""
    return counted(jobs, SUMMARY)


def head_tags(profile: dict[str, Any], description: str) -> str:
    counter, site = profile.get("goatcounter"), str(profile.get("site_url", "")).rstrip("/")
    count_host = f" https://{counter}.goatcounter.com" if counter else ""
    script_host = " https://gc.zgo.at" if counter else ""
    # Only this site's own files (and the visit counter) may load or be sent to.
    policy = (f"default-src 'self'; script-src 'self' 'unsafe-inline'{script_host}; style-src 'self' 'unsafe-inline'; "
              f"img-src 'self' data:{count_host}; connect-src 'self'{count_host}; object-src 'none'; base-uri 'none'; form-action 'self'")
    tags = [f'<meta http-equiv="Content-Security-Policy" content="{policy}">', '<meta name="referrer" content="strict-origin-when-cross-origin">',
            f'<meta name="description" content="{html.escape(description)}">', '<meta property="og:type" content="website">',
            f'<meta property="og:title" content="{html.escape(TITLE)}">', f'<meta property="og:description" content="{html.escape(description)}">']
    if site:
        tags += [f'<link rel="canonical" href="{html.escape(site)}/">', f'<meta property="og:url" content="{html.escape(site)}/">',
                 role_pages.social_image(site)]
    if site:  # the name Google shows above the page's title
        name = json.dumps({"@context": "https://schema.org", "@type": "WebSite", "name": "SG Tech Jobs", "url": site + "/"})
        tags.append('<script type="application/ld+json">' + name.replace("<", "\\u003c") + "</script>")
    if token := profile.get("google_verification"):  # from Google Search Console
        tags.append(f'<meta name="google-site-verification" content="{html.escape(str(token))}">')
    return "".join(tag + "\n" for tag in tags)


def page_links(pages: list[tuple[str, str]]) -> str:
    return "".join(f'<li><a href="{folder}/">{html.escape(heading)}</a></li>' for folder, heading in pages)


def popular(pages: list[tuple[str, str]]) -> str:
    """A row of links under the search box, to the pages in POPULAR that were built."""
    headings = dict(pages)
    chosen = [(folder, headings[folder].removesuffix(" jobs")) for folder in POPULAR if folder in headings]
    return (f'<div class="popular" role="navigation" aria-labelledby="popularTitle"><h2 id="popularTitle">Popular searches</h2>'
            f'<ul>{page_links(chosen)}<li><a href="#browse">See all</a></li></ul></div>') if chosen else ""


def about(jobs: list[dict[str, Any]], pages: list[tuple[str, str]], employers: list[tuple[str, str]]) -> str:
    """A short introduction and the latest jobs as plain HTML. Titles and companies come from other sites, so all of it is escaped."""
    listed = [job for job in jobs if job["region"] == "singapore" and job["url"].startswith(("https://", "http://"))]
    newest = sorted(listed, key=lambda job: job["posted"] or job["first_seen"], reverse=True)[:LATEST_ON_PAGE]
    items = "".join(f'<li><a href="{html.escape(job["url"])}" target="_blank" rel="noopener noreferrer">{html.escape(job["title"])}</a>'
                    f' at {html.escape(job["company"])}</li>' for job in newest)
    groups = "".join(f'<h3>{label}</h3><ul class="pills">{page_links(group)}</ul>' for label, group in (("Jobs by type", pages), ("Jobs by employer", employers)) if group)
    browse = f'<nav id="browse" aria-label="All job pages">{groups}</nav>'
    return (f'<footer class="about"><h2>Singapore tech and finance jobs</h2><p>{html.escape(summary(jobs))}</p>{browse}'
            f'<details><summary>Latest {len(newest)} jobs</summary><ul>{items}</ul></details></footer>')


def robots(site: str) -> str:
    welcome = "".join(f"User-agent: {bot}\n" for bot in WELCOME_BOTS)
    text = f"# Search engines and link previews may read the site. Other bots are asked not to.\n{welcome}Allow: /\n\nUser-agent: *\nDisallow: /\n"
    return text + (f"\nSitemap: {site}/sitemap.xml\n" if site else "")


def sitemap(site: str, pages: list[tuple[str, str]]) -> str:
    today = datetime.now(UTC).date().isoformat()
    urls = "".join(f"<url><loc>{html.escape(site)}/{folder}</loc><lastmod>{today}</lastmod></url>" for folder in ["", *(f"{name}/" for name, _ in pages)])
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>\n'


def preview(description: str) -> str:
    """The first lines of a description, from its "About the role" heading if it has one, since many open with the same company blurb."""
    found = ROLE_HEADING.search(description)
    text = " ".join(description[found.end() if found else 0:].split()) or " ".join(description.split())
    if len(text) <= PREVIEW_LENGTH:
        return text
    return text[:PREVIEW_LENGTH - 1].rsplit(" ", 1)[0].rstrip(" ,;:.") + "…"


def without_shared_lines(jobs: list[dict[str, Any]], texts: dict[str, str]) -> dict[str, str]:
    """Each description without the lines its company repeats under three or more job titles, such as an introduction to the company."""
    titles: dict[tuple[str, str], set[str]] = {}
    for job in jobs:
        for line in texts.get(job["id"], "").splitlines():
            titles.setdefault((job["company"], line.strip()), set()).add(job["title"])
    own = {}
    for job in jobs:
        if text := texts.get(job["id"]):
            kept = "\n".join(line for line in text.splitlines() if len(titles[job["company"], line.strip()]) < 3)
            own[job["id"]] = kept if kept.strip() else text
    return own


def export() -> dict[str, Any]:
    listed = server.list_jobs()
    # The age cutoff again, without the app's exception for tracked jobs, so nothing hints at what the owner tracks.
    cutoff = (datetime.now(UTC) - timedelta(days=server.load_config().get("max_age_days", 182))).isoformat()
    jobs = [{key: job[key] for key in PUBLIC_FIELDS} | {"status": "new", "notes": "", "status_at": None, "view_only": 0, "closed": 0}
            for job in listed["jobs"] if job["source"] not in SKIP_SOURCES and not job["view_only"] and not job["closed"]
            and (job["posted"] or job["first_seen"]) >= cutoff]
    with db.connect() as connection:
        texts = {row["id"]: row["description"] for row in connection.execute("SELECT id, description FROM jobs WHERE description != ''")}
    texts = without_shared_lines(jobs, texts)
    for job in jobs:
        if job["id"] in texts:
            job["preview"] = preview(texts[job["id"]])
    companies = {job["company"] for job in jobs}
    files = {name: entry["file"] for name, entry in logos.load_index().items() if entry.get("file") and name in companies}
    runs = [{"source": run["source"], "at": run["at"], "count": run["count"], "error": None} for run in listed["runs"] if run["source"] not in SKIP_SOURCES | {"gmail"}]
    return {"jobs": jobs, "runs": runs, "tracked": listed["tracked"], "pay_target": 3000, "logo_files": files, "manual_sites": listed["manual_sites"]}


def page(jobs: list[dict[str, Any]] | None = None, pages: list[tuple[str, str]] | None = None, employers: list[tuple[str, str]] | None = None) -> str:
    text = (ROOT / "index.html").read_text(encoding="utf-8")
    shim = (ROOT / "public" / "shim.js").read_text(encoding="utf-8")
    text = text.replace("<script>", "<script>\n" + shim + "\n", 1).replace("</style>", "#fetch { display:none; }\n" + ABOUT_STYLE + "</style>", 1)
    for old, new in SWAPS:
        if old not in text:
            raise ValueError(f"index.html changed, update SWAPS: {old[:60]}")
        text = text.replace(old, new)
    profile = load_profile()  # your site's address and counter code are kept there, so this code doesn't name them
    text = text.replace('<meta charset="utf-8">\n', '<meta charset="utf-8">\n' + head_tags(profile, summary(jobs or [])), 1)
    text = ICON.sub('<link rel="icon" type="image/svg+xml" href="favicon.svg">', text, count=1)  # a file, which search results can show
    headline = f'<p class="headline">{counted(jobs or [], "tech and finance jobs in Singapore")}</p>'
    for spot, content in ((HEADLINE_SPOT, headline), (POPULAR_SPOT, popular((pages or []) + (employers or [])))):
        if spot not in text:
            raise ValueError(f"index.html changed, put back {spot}")
        text = text.replace(spot, content, 1)
    text = text.replace("</main>", "</main>\n" + about(jobs or [], pages or [], employers or []), 1)
    if counter := profile.get("goatcounter"):
        tag = f'<script data-goatcounter="https://{counter}.goatcounter.com/count" async {COUNTER_SCRIPT}></script>'
        text = text.replace("</body>", tag + "\n</body>", 1)
    return text


def build(out: Path) -> dict[str, Any]:
    data = export()
    shutil.rmtree(out, ignore_errors=True)
    (out / "logos").mkdir(parents=True)
    (out / "jobs.json").write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
    for file in set(data["logo_files"].values()):
        shutil.copy(logos.LOGOS / file, out / "logos" / file)
    profile = load_profile()
    site = str(profile.get("site_url", "")).rstrip("/")
    pages, employers = role_pages.build(out, data["jobs"], data["logo_files"], site, str(profile.get("goatcounter") or ""), COUNTER_SCRIPT)
    (out / "index.html").write_text(page(data["jobs"], pages, employers), encoding="utf-8")
    if icon := ICON.search((ROOT / "index.html").read_text(encoding="utf-8")):
        (out / "favicon.svg").write_text(unquote(icon[1]).replace("<svg ", "<svg width='48' height='48' ", 1), encoding="utf-8")  # search results need a size
    for name in ("social.png", "pages.css"):
        shutil.copy(ROOT / "public" / name, out / name)
    (out / "robots.txt").write_text(robots(site), encoding="utf-8")
    if site:
        (out / "sitemap.xml").write_text(sitemap(site, pages + employers), encoding="utf-8")
    return data


if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "site"
    data = build(out)
    print(f"{len(data['jobs'])} jobs and {len(data['logo_files'])} logos in {out}")
