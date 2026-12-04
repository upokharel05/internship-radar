import json
import pytest
from radar.sources import canonical, parse_intern, parse_simplify


def test_canonical_keeps_requisition():
    assert canonical("https://jobs.lever.co/x/123/apply?utm_medium=ref") == "https://jobs.lever.co/x/123"
    assert canonical("https://a.example/job?req=45&gh_src=a") == "https://a.example/job?req=45"


def test_simplify():
    row = dict(active=True, id="j", company_name="A", title="SWE", locations=["CA"],
               url="https://a.example/jobs/1", date_posted=1750000000)
    assert len(parse_simplify(json.dumps([row, {"active": False}]))) == 1
    with pytest.raises(ValueError):
        parse_simplify("[]")


def test_intern():
    html = '<div role="listitem"><a href="/swe-intern-list/a"><p class="jobtitle">SWE</p><p class="blogtag">December 3, 2026</p><p class="companyname_list">A</p></a></div><a class="w-pagination-next" href="?page=2"></a>'
    rows, nxt = parse_intern(html)
    assert rows[0]["company"] == "A" and nxt.endswith("?page=2")
    with pytest.raises(ValueError):
        parse_intern("<html></html>")

