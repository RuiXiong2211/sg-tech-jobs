"""Static pages for the public site, one per kind of job and per large employer, so a search such as "accounting jobs singapore" has a page to land on.

Each is plain HTML, with one line of script for the light/dark choice made on the main page: how many are open, the pay by level, who is hiring and the latest listings. Its styles are in public/pages.css.
Titles and companies come from other sites, so all of them are escaped.
"""
import base64
import hashlib
import html
import math
import re
import statistics
from collections import Counter
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

MIN_JOBS = 20  # fewer than this makes a thin page, which search engines mark down
MIN_EMPLOYER_JOBS = 5  # lower than the 15 or more each had when chosen, so a page doesn't come and go with a few openings
MIN_PAID = 8  # fewer stated ranges than this say little about how a level's pay spreads
LISTED = 100
SINGAPORE = timezone(timedelta(hours=8))
Job = dict[str, Any]


def having(field: str, value: str) -> Callable[[Job], bool]:
    return lambda job: job[field] == value


def titled(pattern: str) -> Callable[[Job], bool]:
    wanted = re.compile(pattern, re.IGNORECASE)
    return lambda job: bool(wanted.search(job["title"]))


INTERNS = "internships-graduate-jobs-singapore"
PAGES = [  # (folder, heading, which jobs belong on it)
    ("software-engineer-jobs-singapore", "Software engineer jobs", having("role", "software")),
    ("ai-machine-learning-jobs-singapore", "AI and machine learning jobs", having("role", "ai")),
    ("forward-deployed-engineer-jobs-singapore", "Forward deployed engineer jobs", having("role", "fde")),
    ("solutions-architect-jobs-singapore", "Solutions architect jobs", having("role", "architect")),
    ("full-stack-developer-jobs-singapore", "Full stack developer jobs", titled(r"full[- ]?stack")),
    ("backend-developer-jobs-singapore", "Backend developer jobs", titled(r"back[- ]?end")),
    ("java-developer-jobs-singapore", "Java developer jobs", titled(r"\bjava\b")),
    ("cybersecurity-jobs-singapore", "Cybersecurity jobs", titled(r"\bcyber|(?<!physical )\bsecurity\b")),
    ("devops-sre-jobs-singapore", "DevOps and SRE jobs", titled(r"devops|site reliability|\bsre\b|\bplatform engineer")),
    ("data-scientist-jobs-singapore", "Data scientist jobs", titled(r"\bdata scien")),
    ("accounting-jobs-singapore", "Accounting jobs", having("role", "accounting")),
    ("audit-risk-compliance-jobs-singapore", "Audit, risk and compliance jobs", having("role", "risk")),
    ("tax-jobs-singapore", "Tax jobs", having("role", "tax")),
    ("treasury-jobs-singapore", "Treasury jobs", having("role", "treasury")),
    ("fpa-jobs-singapore", "FP&A and business finance jobs", having("role", "fpa")),
    ("finance-manager-jobs-singapore", "Finance manager jobs", having("role", "general")),
    ("investment-banking-jobs-singapore", "Investment and banking jobs", having("role", "investment")),
    (INTERNS, "Internships and graduate jobs", having("level", "junior")),
]
# A fixed list, so an address that search engines know keeps working. Add a name as the app shows it.
EMPLOYERS = ["GovTech", "ByteDance", "TikTok", "Binance", "Citi", "Airwallex", "Google", "OKX", "Apple", "Grab", "Amazon", "PayPal", "Motional", "Wise", "GIC"]
# No junior level: a few employers' very high ranges put interns' median above mid-level pay.
LEVEL_NAMES = {"mid": "Mid", "senior": "Senior", "lead": "Lead, staff, principal", "manager": "Manager"}
ROLE_NAMES = {"software": "Software", "ai": "AI and machine learning", "fde": "Forward deployed", "architect": "Solutions architect", "other": "Other tech",
              "accounting": "Accounting", "risk": "Audit, risk and compliance", "tax": "Tax", "treasury": "Treasury", "fpa": "FP&A", "general": "Finance manager",
              "investment": "Investment and banking", "analysis": "Financial analysis", "finsys": "Finance systems"}
MARK = ('<svg viewBox="0 0 32 32" aria-hidden="true"><rect width="32" height="32" rx="8" fill="#047857"/>'
        '<path d="M8 12h16v12H8zM13 12V8h6v4" fill="none" stroke="#fff" stroke-width="2.5"/></svg>')
THEME = 'try { const saved = localStorage.getItem("theme"); if (saved === "light" || saved === "dark") document.documentElement.dataset.theme = saved; } catch {}'
THEME_HASH = "'sha256-" + base64.b64encode(hashlib.sha256(THEME.encode()).digest()).decode() + "'"  # lets this script run, and no other inline one
Page = tuple[str, str]  # (folder, heading)


def money(value: float) -> str:
    return f"S${value:,.0f}"


def pay(job: Job) -> str:
    low, high = job["salary_min"], job["salary_max"]
    if not high:
        return ""
    return f"{money(low)} to {money(high)}" if low and low != high else money(high)


def when(job: Job) -> str:
    return job["posted"] or job["first_seen"]


def day(moment: datetime) -> str:
    return f"{moment.day} {moment:%b %Y}"


def midpoints(rows: list[Job]) -> list[float]:
    """The middle of each pay range an employer stated, so not Levels.fyi's, which can be estimates."""
    return [((job["salary_min"] or job["salary_max"]) + job["salary_max"]) / 2 for job in rows if job["salary_max"] and job["source"] != "levels"]


def facts(rows: list[Job], with_median: bool, employer: str = "") -> str:
    text = f"{len(rows):,} open tech and finance roles." if employer else f"{len(rows):,} open roles from {len({job['company'] for job in rows}):,} employers."
    paid = midpoints(rows)
    if with_median and len(paid) >= 10:
        text += f" Median pay is {money(statistics.median(paid))} a month, from the {len(paid):,} listings that state it."
    return text


def pay_by_level(rows: list[Job]) -> str:
    """A pay scale for each level, or nothing if fewer than two levels have enough stated pay to compare."""
    levels = [(name, [job for job in rows if job["level"] == level]) for level, name in LEVEL_NAMES.items()]
    paid = [(name, len(group), midpoints(group)) for name, group in levels if group]
    # The lower quartile, the median and the upper quartile
    spread = {name: statistics.quantiles(middles, n=4, method="inclusive") for name, _, middles in paid if len(middles) >= MIN_PAID}
    if len(spread) < 2:
        return ""
    highest = max(quartiles[2] for quartiles in spread.values())
    step = 5000 if highest <= 25_000 else 10_000
    end = math.ceil(highest / step) * step
    ticks = "".join(f'<i style="left:{value / end:.2%}">{f"S${value // 1000}k" if value else "S$0"}</i>' for value in range(0, end + 1, step))
    lines = ""
    for name, count, middles in paid:
        bar, median = "", "<small>Too few state pay</small>"
        if name in spread:
            low, middle, high = spread[name]
            bar = (f'<span class="track" style="--step:{step / end:.2%}"><i style="left:{low / end:.2%};width:{(high - low) / end:.2%}"></i>'
                   f'<b style="left:{middle / end:.2%}"></b></span>')
            median = f"{money(middle)}<small>{money(low)} to {money(high)}</small>"
        stated = f"{len(middles):,} of {count:,} state pay"
        lines += f'<tr><td class="level">{name}<small>{stated}</small></td><td class="bar">{bar}</td><td class="median">{median}</td></tr>\n'
    return (f'<section>\n<h2>Monthly pay by level</h2>\n<table class="scale">\n<tr><th class="level">Level</th><th class="bar"><span class="ticks">{ticks}</span></th>'
            f'<th class="median">Median</th></tr>\n{lines}</table>\n<p class="hint">Each bar covers the middle half of listings, and the line marks the median. '
            "Both use the middle of each stated range. Levels are read from job titles. Internships and junior roles are left out, as a few very high ranges skew them.</p>\n</section>\n")


def logo(name: str, files: dict[str, str]) -> str:
    if name in files:
        return f'<span class="logo img"><img src="../logos/{html.escape(files[name])}" alt="" loading="lazy" decoding="async"></span>'
    hue = 0
    for char in name:  # the same colour as in the app
        hue = (hue * 31 + ord(char)) % 360
    initial = re.search(r"[A-Za-z0-9]", name)
    return f'<span class="logo" style="--h:{hue}" aria-hidden="true">{initial[0].upper() if initial else "?"}</span>'


def links(title: str, pages: list[Page]) -> str:
    items = "".join(f'<li><a href="../{folder}/">{html.escape(name)}</a></li>\n' for folder, name in pages)
    return f'<section>\n<h2>{title}</h2>\n<ul class="pills">\n{items}</ul>\n</section>\n' if pages else ""


def listing(job: Job, employer: str, files: dict[str, str]) -> str:
    e = html.escape
    posted = "Posted " + day(datetime.fromisoformat(when(job)).astimezone(SINGAPORE))
    source = "a month, Levels.fyi estimate" if job["source"] == "levels" else "a month"
    amount = f"<b>{pay(job)}</b>{source}<br>" if pay(job) else ""
    preview = f'<p>{e(job["preview"])}</p>' if job.get("preview") else ""
    firm = "" if employer else f'<span class="firm">{e(job["company"])}</span>'
    return (f'<li>{"" if employer else logo(job["company"], files)}<div><a href="{e(job["url"])}" target="_blank" rel="noopener noreferrer">{e(job["title"])}</a>{firm}{preview}</div>'
            f'<div class="side">{amount}{posted}</div></li>\n')


def top(rows: list[Job], employer: str, folder: str, employers: list[Page], files: dict[str, str]) -> str:
    """Who is hiring most or, on an employer's page, for what."""
    e = html.escape
    if employer:
        kinds = Counter(ROLE_NAMES[job["role"]] for job in rows if job["role"] in ROLE_NAMES).most_common(8)
        title, items = "What they are hiring for", [f"<span>{e(name)} <b>{count}</b></span>" for name, count in kinds]
    else:
        firms = Counter(job["company"] for job in rows if not job["agency"]).most_common(8)
        own = {name: f"{slug(name)}-jobs-singapore" for name in EMPLOYERS}
        made = {page for page, _ in employers}
        title, items = "Hiring most", []
        for name, count in firms:
            inside = f"{logo(name, files)}{e(name)} <b>{count}</b>"
            items.append(f'<a href="../{own[name]}/">{inside}</a>' if own.get(name) in made else f"<span>{inside}</span>")
    return f'<section>\n<h2>{title}</h2>\n<ul class="pills">\n{"".join(f"<li>{item}</li>" for item in items)}\n</ul>\n</section>\n' if items else ""


def render(heading: str, folder: str, about: str, rows: list[Job], others: list[Page], employers: list[Page], employer: str,
           files: dict[str, str], site: str, counter: str, counter_script: str) -> str:
    e = html.escape
    title = f"{heading} in Singapore ({len(rows):,} open) | SG Tech Jobs"
    summary = f"{heading} in Singapore: {about}"
    count_host = f" https://{counter}.goatcounter.com" if counter else " 'none'"
    script_host = f" {THEME_HASH}" + (" https://gc.zgo.at" if counter else "")
    policy = (f"default-src 'none'; style-src 'self' 'unsafe-inline'; img-src 'self'{count_host if counter else ''}; script-src{script_host}; "
              f"connect-src{count_host}; base-uri 'none'; form-action 'none'")
    canonical = f'<link rel="canonical" href="{e(site)}/{folder}/">\n<meta property="og:url" content="{e(site)}/{folder}/">\n{social_image(site)}\n' if site else ""
    note = f'<p class="small">SG Tech Jobs is independent and not connected to {e(employer)}. Each link opens the original posting.</p>\n' if employer else ""
    tag = f'<script data-goatcounter="https://{counter}.goatcounter.com/count" async {counter_script}></script>\n' if counter else ""
    return (f'<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n<meta http-equiv="Content-Security-Policy" content="{policy}">\n'
            f'<meta name="viewport" content="width=device-width, initial-scale=1">\n<meta name="referrer" content="strict-origin-when-cross-origin">\n'
            f'<title>{e(title)}</title>\n<meta name="description" content="{e(summary)}">\n<meta property="og:type" content="website">\n'
            f'<meta property="og:title" content="{e(title)}">\n<meta property="og:description" content="{e(summary)}">\n{canonical}'
            f'<link rel="icon" type="image/svg+xml" href="../favicon.svg">\n<script>{THEME}</script>\n<link rel="stylesheet" href="../pages.css">\n</head>\n<body>\n'
            f'<header class="top"><div class="wrap"><a class="brand" href="../">{MARK}SG Tech Jobs</a><a class="all" href="../">All jobs</a></div></header>\n<main>\n'
            f'<div class="band"><div class="wrap">\n{logo(employer, files) if employer else ""}<h1>{e(heading)} in Singapore</h1>\n'
            f'<p>{e(about)}</p>\n<p class="small">Updated {day(datetime.now(SINGAPORE))}.</p>\n{note}'
            f'<a class="button" href="../">Search and filter every job</a>\n</div></div>\n<div class="wrap">\n'
            f'{"" if folder == INTERNS else pay_by_level(rows)}{top(rows, employer, folder, employers, files)}'
            f'<section>\n<h2>Latest {len(rows[:LISTED])} openings</h2>\n<ul class="jobs{" plain" if employer else ""}">\n'
            f'{"".join(listing(job, employer, files) for job in rows[:LISTED])}</ul>\n</section>\n'
            f'<nav aria-label="More jobs">\n{links("Jobs by type", others)}{links("Jobs by employer", employers)}</nav>\n</div>\n</main>\n'
            f'<footer class="foot"><div class="wrap">SG Tech Jobs gathers tech and finance jobs in Singapore. Free, no account.</div></footer>\n{tag}</body>\n</html>\n')


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def social_image(site: str) -> str:
    """The picture that chat apps and social networks show with a link. They need its full address."""
    return (f'<meta property="og:image" content="{html.escape(site)}/social.png">\n<meta property="og:image:width" content="1200">\n'
            '<meta property="og:image:height" content="630">\n<meta name="twitter:card" content="summary_large_image">')


def without_blurbs(jobs: list[Job]) -> list[Job]:
    """Drops each preview that opens like more than two others: it is the employer's blurb, and says nothing about the job."""
    openings = Counter(job["preview"][:60] for job in jobs if job.get("preview"))
    return [job | {"preview": ""} if openings[job.get("preview", "")[:60]] > 2 else job for job in jobs]


def build(out: Path, jobs: list[Job], files: dict[str, str], site: str, counter: str, counter_script: str) -> tuple[list[Page], list[Page]]:
    """Write a page for each kind of job, and each listed employer, with enough Singapore jobs. Returns the (folder, heading) of both."""
    listed = sorted((job for job in jobs if job["region"] == "singapore" and job["url"].startswith(("https://", "http://"))), key=when, reverse=True)
    listed = without_blurbs(listed)
    kinds = [(folder, heading, "", [job for job in listed if belongs(job)]) for folder, heading, belongs in PAGES]
    kinds = [group for group in kinds if len(group[3]) >= MIN_JOBS]
    firms = [(f"{slug(name)}-jobs-singapore", f"{name} jobs", name, [job for job in listed if job["company"] == name]) for name in EMPLOYERS]
    firms = [group for group in firms if len(group[3]) >= MIN_EMPLOYER_JOBS]
    made, hiring = ([(folder, heading) for folder, heading, _, _ in groups] for groups in (kinds, firms))
    for folder, heading, employer, rows in kinds + firms:
        (out / folder).mkdir(parents=True, exist_ok=True)
        others, employers = ([page for page in pages if page[0] != folder] for pages in (made, hiring))
        about = facts(rows, with_median=folder != INTERNS, employer=employer)  # a few employers' very high ranges would make an interns' median misleading
        text = render(heading, folder, about, rows, others, employers, employer, files, site, counter, counter_script)
        (out / folder / "index.html").write_text(text, encoding="utf-8")
    return made, hiring
