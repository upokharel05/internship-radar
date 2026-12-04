import json
import pytest
from radar.extract import extract, employer_link
from radar.http import AccessError, Closed


class Response:
    def __init__(self,url,body):
        self.url=url
        self.text=body if isinstance(body,str) else json.dumps(body)
    def json(self): return json.loads(self.text)


class Client:
    def __init__(self,pages): self.pages=pages
    def get(self,url): return Response(url,self.pages[url])


BODY="<p>Build software for aerospace systems and collaborate with engineers on safety-critical tooling for the next generation of aircraft.</p><h2>Required Qualifications</h2><p>Recent graduates are welcome.</p>"


def test_structured_data():
    url="https://employer.example/job"
    structured={"@graph":[{"@type":"JobPosting","title":"Intern","description":BODY,"baseSalary":{"currency":"USD","value":{"minValue":30,"unitText":"HOUR"}}}]}
    result=extract(Client({url:'<script type="application/ld+json">'+json.dumps(structured)+'</script>'}),url)
    assert result["actualTitle"]=="Intern" and result["compensation"]=="USD 30 HOUR"
    assert "Recent graduates are welcome." in result["description"]


def test_workday():
    url="https://a.wd5.myworkdayjobs.com/en-US/Careers/job/CA/Intern_R100"
    endpoint="https://a.wd5.myworkdayjobs.com/wday/cxs/a/Careers/job/CA/Intern_R100"
    assert extract(Client({url:"<html/>",endpoint:{"jobPostingInfo":{"jobDescription":BODY}}}),url)["description"]


def test_source_links_and_hidden_closed_marker():
    url="https://www.intern-list.com/swe-intern-list/test"
    intermediary="https://jobright.ai/jobs/info/1"
    original="https://employer.example/job"
    pages={url:f'<div class="w-condition-invisible">This job has closed.</div><a href="{intermediary}">Apply Now</a>',
           intermediary:f'<a href="{original}">Apply on company site</a>'}
    assert employer_link(Client(pages),url)==original
    pages[intermediary]="<h1>Sign in</h1>"
    with pytest.raises(AccessError):
        employer_link(Client(pages),url)
    pages[url]="<div>This job has closed.</div>"
    with pytest.raises(Closed):
        employer_link(Client(pages),url)


@pytest.mark.parametrize("body",["<main>Sign in</main>","<article>Job directory</article>",""])
def test_missing(body):
    url="https://employer.example/job"
    with pytest.raises(AccessError):
        extract(Client({url:body}),url)

