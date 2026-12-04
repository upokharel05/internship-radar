import html
import json
import re
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from .http import AccessError, Closed
from .sources import canonical


def plain(markup):
    soup = BeautifulSoup(html.unescape(str(markup)), "html.parser")
    for element in soup.select("li,p,h1,h2,h3,h4,br,div"):
        element.append("\n")
    return "\n".join(" ".join(line.split()) for line in soup.get_text(" ").splitlines() if line.strip())


def posting(soup):
    def walk(value):
        if isinstance(value, list):
            for element in value:
                yield from walk(element)
        if isinstance(value, dict):
            if "JobPosting" in str(value.get("@type")):
                yield value
            yield from walk(value.get("@graph", []))
    for tag in soup.select('script[type="application/ld+json"]'):
        try:
            item = next(walk(json.loads(tag.get_text())), None)
        except ValueError:
            continue
        if item:
            return item
    return {}


def employer_link(client, url):
    for _ in range(3):
        host = urlsplit(url).hostname or ""
        if host.split(".")[-2:] not in (["intern-list", "com"], ["jobright", "ai"], ["simplify", "jobs"]):
            return url
        response = client.get(url)
        soup = BeautifulSoup(response.text, "html.parser")
        for hidden in soup.select(".w-condition-invisible,[hidden],script:not([type])"):
            hidden.decompose()
        if "This job has closed." in soup.stripped_strings:
            raise Closed("Source reports closure")
        tag = soup.select_one("#jobright-helper-job-detail-info")
        record = json.loads(tag.string)["jobResult"] if tag and tag.string else {}
        target = record.get("applyLink") or record.get("applyUrl")
        if not target:
            target = next((a["href"] for a in soup.select("a[href]") if re.fullmatch(
                r"apply(?: now| for (?:this )?job| on company (?:site|website))?", a.get_text(" ", strip=True), re.I)), "")
        if not target or target.startswith(("#", "/login", "/signin")):
            raise AccessError("Original employer link unavailable")
        url = canonical(urljoin(response.url, target))
    raise AccessError("Employer link unresolved")


def recover_overlap(client, listing, jobs, browser=False):
    """Use another source only after corroborating the actual employer text."""
    detail = posting(BeautifulSoup(client.get(listing["url"]).text, "html.parser"))
    loc = detail.get("jobLocation", {})
    addr = loc.get("address", {}) if isinstance(loc, dict) else {}
    city = addr.get("addressLocality", "").strip()
    if city:
        listing["location"] = ", ".join(filter(None, (city, addr.get("addressRegion"))))
    def words(value):
        return set(re.findall(r"[a-z0-9]+", value.lower())) - {"intern","internship","summer","2027","onsite","the","of","engineering"}
    wanted = words(listing["title"])
    candidates = []
    for other in jobs:
        if not city or other.get("closed") or other["company"].casefold() != listing["company"].casefold() or city.casefold() not in other["location"].casefold():
            continue
        if not any(s["name"] == "SimplifyJobs" and s["active"] for s in other["sources"].values()):
            continue
        tokens = words(other["title"])
        score = len(tokens & wanted) / max(1,len(tokens | wanted))
        if score >= .45 and len(tokens & wanted) >= 2:
            candidates.append(other)
    if len(candidates) == 1:
        other = candidates[0]
        try:
            details = extract(client, other.get("application") or other["url"], browser)
        except Closed:
            raise AccessError("Potential employer match could not be confirmed")
        normalize = lambda s: " ".join(re.findall(r"[a-z0-9]+", s.lower()))
        employer = normalize(details["description"])
        sentences = {normalize(s) for s in plain(detail.get("description", "")).splitlines()}
        evidence = [s for s in sentences if len(s.split()) >= 10 and s in employer]
        if len(evidence) >= 2:
            return details
    raise AccessError("Original employer link unavailable")


def extract(client, url, browser=False):
    url = employer_link(client, url)
    response = client.get(url)
    u = urlsplit(response.url)
    if u.hostname in {"www.intern-list.com", "jobright.ai", "simplify.jobs"}:
        raise AccessError("Aggregator redirect")
    soup = BeautifulSoup(response.text, "html.parser")
    for hidden in soup.select("[hidden],.w-condition-invisible,style"):
        hidden.decompose()
    if any(re.fullmatch(r"(?:this (?:job|position|posting) (?:has been filled|has closed|is no longer available)|no longer accepting applications)[.!]?",
                        s.strip(), re.I) for s in soup.stripped_strings):
        raise Closed("Employer reports closure")
    if soup.select_one('input[type=password], [class*=captcha]') and not posting(soup):
        raise AccessError("Employer page requires authentication or verification")
    job = posting(soup)
    description = job.get("description", "")
    for key in ("qualifications", "educationRequirements", "experienceRequirements", "eligibilityToWorkRequirement"):
        if job.get(key):
            description += "\n" + str(job[key])
    path = u.path.strip("/").split("/")
    def api(endpoint):
        try:
            return client.get(endpoint).json()
        except Closed:
            raise AccessError("Employer structured feed unavailable")

    if not description and u.hostname in {"job-boards.greenhouse.io", "boards.greenhouse.io"} and len(path) >= 3 and path[1] == "jobs":
        description = api(f"https://boards-api.greenhouse.io/v1/boards/{path[0]}/jobs/{path[2]}").get("content", "")
    if not description and u.hostname == "jobs.smartrecruiters.com" and len(path) >= 2:
        identifier = path[1].split("-")[0]
        sections = api(f"https://api.smartrecruiters.com/v1/companies/{path[0]}/postings/{identifier}").get("jobAd", {}).get("sections", {})
        description = "\n".join(str(v.get("title","")) + "\n" + str(v.get("text","")) for v in sections.values())
    if not description and u.hostname == "jobs.ashbyhq.com" and len(path) >= 2:
        board = api(f"https://api.ashbyhq.com/posting-api/job-board/{path[0]}")
        item = next((j for j in board.get("jobs", []) if urlsplit(j.get("jobUrl","")).path.rstrip("/") == "/" + "/".join(path[:2])), {})
        description = item.get("descriptionHtml", "")
    if not description and u.hostname in ("jobs.lever.co", "jobs.eu.lever.co") and len(path) >= 2:
        base = "api.eu.lever.co" if ".eu." in u.hostname else "api.lever.co"
        data = api(f"https://{base}/v0/postings/{path[0]}/{path[1]}?mode=json")
        description = "\n".join([data.get("description", ""), *(x["text"] + "\n" + x["content"] for x in data.get("lists", [])), data.get("additional", "")])
    if not description and u.hostname and u.hostname.endswith(".myworkdayjobs.com") and "job" in path:
        idx = path.index("job")
        if idx:
            endpoint = f"https://{u.netloc}/wday/cxs/{u.hostname.split('.')[0]}/{path[idx-1]}/" + "/".join(path[idx:])
            data = api(endpoint)["jobPostingInfo"]
            description = data.get("jobDescription", "")
    if not description:
        node = soup.select_one('[itemprop=description],#content .job__description,.job__description,#job-description,.posting-page,.iCIMS_JobContent,#st-jobDescription,.job-detail-description,article,main')
        if node and re.search(r"qualifications|responsibilit|requirements|what you.ll|who you are|about the role", node.get_text(" "), re.I):
            for tag in node.select("nav,footer,header,form,script,style,[hidden]"):
                tag.decompose()
            description = str(node)
    body = plain(description)
    if len(body) < 120 and browser:
        body = rendered(client, response.url)
    if len(body) < 120 or re.search(r"verify (?:that )?you are human|captcha challenge", body, re.I):
        raise AccessError("Insufficient employer description")
    salary = job.get("baseSalary") or {}
    pay = salary.get("value", {}) if isinstance(salary, dict) else {}
    compensation = ""
    if isinstance(pay, dict) and any(pay.get(k) for k in ("value", "minValue", "maxValue")):
        compensation = " ".join(str(v) for v in [salary.get("currency"), pay.get("value") or pay.get("minValue"), pay.get("maxValue"), pay.get("unitText")] if v)
    place = job.get("jobLocation", [])
    places = place if isinstance(place, list) else [place]
    location = ", ".join(p["address"].get("addressLocality", "") for p in places if isinstance(p, dict) and isinstance(p.get("address"), dict))
    return dict(description=body[:80000], application=canonical(response.url), compensation=compensation,
                actualTitle=job.get("title", ""), actualCompany=(job.get("hiringOrganization") or {}).get("name", "") if isinstance(job.get("hiringOrganization"), dict) else "",
                location=location, start=job.get("jobStartDate", ""), end=job.get("jobEndDate", ""))


def rendered(client, url):
    from playwright.sync_api import sync_playwright

    # Fetch same-origin page assets through the same robots-aware transport.
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(user_agent=client.agent, service_workers="block")
        def route(req):
            target = req.request.url
            if urlsplit(target).netloc != urlsplit(url).netloc or req.request.method != "GET" or req.request.resource_type not in {"document", "script", "xhr", "fetch"}:
                return req.abort()
            try:
                response = client.get(target)
                req.fulfill(status=response.status_code, body=response.content, content_type=response.headers.get("content-type", "text/plain"))
            except Exception:
                req.abort()
        page.route("**/*", route)
        try:
            page.goto(url, timeout=20000)
            selector = '[itemprop=description], [data-automation-id=jobPostingDescription], .job__description, #job-description'
            return page.locator(selector).first.inner_text(timeout=5000)
        finally:
            browser.close()

