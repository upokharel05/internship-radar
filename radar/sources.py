"""Source rows retain native IDs even when titles or application URLs change."""
import hashlib
import json
from datetime import datetime, timezone
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

from bs4 import BeautifulSoup

SIMPLIFY = "https://raw.githubusercontent.com/SimplifyJobs/Summer2027-Internships/HEAD/.github/scripts/listings.json"
INTERN = "https://www.intern-list.com/swe-intern-list"
COLLECTIONS = {INTERN:"Software Engineering", "https://www.intern-list.com/da-intern-list":"Data Analytics"}


def canonical(url):
    u = urlsplit(url)
    if u.scheme not in ("http", "https") or not u.hostname or u.username or u.password:
        raise ValueError("Invalid application URL")
    query = [(k, v) for k, v in parse_qsl(u.query, keep_blank_values=True)
             if not k.lower().startswith("utm_") and k not in {"gh_src", "source", "refId", "lever-source"}]
    path = u.path.rstrip("/")
    if u.hostname.endswith("lever.co"):
        path = path.removesuffix("/apply")
    return urlunsplit((u.scheme, u.netloc.lower(), path, urlencode(sorted(query)), ""))


def stable(value):
    return hashlib.sha256(value.encode()).hexdigest()[:24]


def parse_simplify(raw):
    records = json.loads(raw)
    if not isinstance(records, list) or not records:
        raise ValueError("Empty or changed Simplify feed")
    rows = []
    for item in records:
        if not isinstance(item["active"], bool):
            raise ValueError("Invalid activity flag")
        if not item["active"] or not item.get("is_visible", True):
            continue
        rows.append(dict(source="SimplifyJobs", native=item["id"], url=canonical(item["url"]),
                         company=item["company_name"], title=item["title"], location=", ".join(item["locations"]),
                         category=item.get("category") or "Engineering", terms=", ".join(item.get("terms", [])),
                         posted=datetime.fromtimestamp(item["date_posted"], timezone.utc).date().isoformat(),
                         revision=str(item.get("date_updated", "")), origin=SIMPLIFY))
    if not rows:
        raise ValueError("No active Simplify listings")
    return rows


def parse_intern(raw, page=INTERN):
    soup = BeautifulSoup(raw, "html.parser")
    rows = []
    for item in soup.select('[role=listitem]'):
        title = item.select_one(".jobtitle")
        if not title:
            if item.select_one('a[href*="-intern-list/"]'):
                raise ValueError("Changed Intern List card")
            continue
        url = canonical(urljoin(page, title.find_parent("a")["href"]))
        posted = datetime.strptime(item.select_one(".blogtag").get_text(strip=True), "%B %d, %Y")
        rows.append(dict(source="Intern List", native=url, url=url, origin=url, title=title.get_text(strip=True),
                         company=item.select_one(".companyname_list").get_text(strip=True), location="",
                         category=COLLECTIONS.get(page.split("?")[0], "Engineering"), terms="", posted=posted.date().isoformat(), revision=""))
    if not rows:
        raise ValueError("No Intern List cards")
    nxt = soup.select_one("a.w-pagination-next[href]")
    return rows, urljoin(page, nxt["href"]) if nxt else None


def fetch_intern(client):
    rows = []
    for base in COLLECTIONS:
        page = base
        visited = set()
        while page:
            if page.split("?")[0] != base or page in visited or len(visited) >= 30:
                raise ValueError("Unexpected Intern List pagination")
            visited.add(page)
            batch, page = parse_intern(client.get(page).text, page)
            rows.extend(batch)
    return rows

