import json
import pytest
from radar import pipeline as p
from radar.budget import reserve
from radar.eligibility import analyze
from radar.ai import Gemini
from radar.sources import parse_simplify


def row(native="1", name="SimplifyJobs"):
    return dict(source=name,native=native,origin="https://example.com/list",url="https://company.example/job/1",
                title="Intern",company="A",location="CA",category="Software",terms="Summer 2027",posted="2026-12-01",revision="0")


def test_merge_and_removal():
    jobs = {}
    p.merge(jobs,[row(),row("x","Intern List")],None,"one")
    assert len(jobs) == 1
    j = next(iter(jobs.values()))
    j["dirty"] = False
    p.merge(jobs,[row()],None,"two")
    assert not j["dirty"]
    modified = {**row(),"title":"Backend Intern","revision":"1"}
    p.merge(jobs,[modified],"SimplifyJobs","three")
    assert j["dirty"] and j["title"]=="Backend Intern"
    p.merge(jobs,[],"SimplifyJobs","four")
    assert p.active(j)
    p.merge(jobs,[],"Intern List","five")
    assert not p.active(j) and j["discovered"]=="one"


def test_resolved_duplicate_keeps_alias():
    jobs = {}
    p.merge(jobs,[row(),{**row("x","Intern List"),"url":"https://other.example/role"}],None,"one")
    for j in jobs.values():
        j["application"]="https://company.example/job/1"
    old_ids=set(jobs)
    p.deduplicate(jobs)
    j=next(iter(jobs.values()))
    assert {j["id"],*j["aliases"]}==old_ids and len(j["sources"])==2


def test_failed_sources_retain_snapshot(tmp_path,monkeypatch):
    monkeypatch.setattr(p,"STATE",tmp_path/"state.json")
    monkeypatch.setattr(p,"FEED",tmp_path/"jobs.json")
    monkeypatch.chdir(tmp_path)
    jobs={}
    p.merge(jobs,[row()],None,"first")
    j=next(iter(jobs.values()))
    j.update(dirty=False,checked=p.time.time(),analysis=analyze("Recent graduates are welcome."))
    p.persist({"jobs":jobs,"lastSuccess":"first"})
    def broken(*args): raise ValueError("source changed")
    monkeypatch.setattr(p.Client,"get",broken)
    assert not p.run(1)
    loaded=p.load_state()
    assert loaded["jobs"]==jobs and loaded["lastSuccess"]=="first"
    assert len(loaded["run"]["errors"])==2
    assert json.loads(p.FEED.read_text())["jobs"][0]["status"]=="Eligible"


def test_failed_recheck_preserves_employer_evidence(tmp_path,monkeypatch):
    monkeypatch.setattr(p,"STATE",tmp_path/"state.json")
    monkeypatch.setattr(p,"FEED",tmp_path/"jobs.json")
    monkeypatch.chdir(tmp_path)
    jobs={}
    p.merge(jobs,[row()],None,"first")
    j=next(iter(jobs.values()))
    j.update(description="Recent graduates are welcome.",analysis=analyze("Recent graduates are welcome."))
    p.persist({"jobs":jobs})
    def broken(*args): raise ValueError()
    monkeypatch.setattr(p.Client,"get",broken)
    monkeypatch.setattr(p,"extract",broken)
    p.run(1)
    j=next(iter(p.load_state()["jobs"].values()))
    assert j["analysis"]["status"]=="Unable to Verify" and j["lastVerified"]["status"]=="Eligible"
    assert j["description"]


def test_quota_survives_cancellation(tmp_path):
    path=tmp_path/"quota.json"
    assert reserve(path,"day",3,2)==2
    assert reserve(path,"day",3,2)==1
    assert reserve(path,"day",3,2)==0
    assert reserve(path,"next",3,2)==2


def test_quota_exhaustion(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY","test")
    monkeypatch.setenv("GOOGLE_ACCESS_TOKEN","test")
    monkeypatch.setenv("DAILY_AI_LIMIT","2")
    ai=Gemini({"count":2},lambda:pytest.fail("called"))
    monkeypatch.setattr("requests.get",lambda *a,**kw:pytest.fail("network request"))
    assert not ai.refine(analyze("Student."),"Student.","","2027-06",False)


@pytest.mark.parametrize("billing,quote,expected",[(True,"Actual quote from employer",0),(False,"Invented qualification",1),(False,"Actual quote from employer",1)])
def test_billing_and_quotes(monkeypatch,billing,quote,expected):
    for k,v in (("GEMINI_API_KEY","test"),("GOOGLE_ACCESS_TOKEN","test"),("DAILY_AI_LIMIT","2")):
        monkeypatch.setenv(k,v)
    class Reply:
        def __init__(self,value): self.value=value
        def json(self): return self.value
        def raise_for_status(self): pass
    replies=iter([Reply({"parent":"projects/123/locations/global"}),Reply({"billingEnabled":billing})])
    monkeypatch.setattr("requests.get",lambda *a,**kw:next(replies))
    answer=json.dumps(dict(status="Likely Eligible",quotes=[quote],explanation="Employer evidence"))
    monkeypatch.setattr("requests.post",lambda *a,**kw:Reply({"candidates":[{"content":{"parts":[{"text":answer}]}}]}))
    ledger={"count":0}
    result=analyze("Student.")
    ok=Gemini(ledger,lambda:None).refine(result,"Actual quote from employer","","2027-06",False)
    assert ledger["count"]==expected
    assert ok==(not billing and quote.startswith("Actual"))

