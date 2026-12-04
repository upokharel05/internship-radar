# Internship Radar

A personal internship dashboard that checks employer qualifications against a June 2027 graduation. The included dataset came from live source scans. The default feed shows active Eligible and Likely Eligible listings, newest discoveries first. Select **All** to see the backlog and unverified roles. The job-level confidence describes academic eligibility. Employers can also have skills, clearance, GPA and other selection criteria.

## Run locally

Use Node 22.18+ and Python 3.12. From the project root in PowerShell:

```powershell
npm.cmd ci
npm.cmd run dev
```

Open the localhost URL printed by Vite. The checked-in feed works immediately. To refresh it:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m radar.pipeline --batch 40
```

On Linux/macOS use `python3 -m venv .venv`, `.venv/bin/python` and `npm`. To enable the optional same-origin Playwright fallback locally:

```powershell
.\.venv\Scripts\python -m pip install -r requirements-browser.txt
.\.venv\Scripts\python -m playwright install chromium
$env:RADAR_BROWSER='1'
```

Settings in `.env.example` are examples for your shell or GitHub repository variables. Python reads the process environment. Export the settings you want to override.

## Deploy and schedule

1. Push the project, including `data/`, `public/data/`, the lockfile and `.github/workflows/radar.yml`, to the default branch of a **public** repository.
2. In **Settings → Pages → Build and deployment**, choose **GitHub Actions**. Enable Actions and allow the workflow to write repository contents and deploy Pages. Branch rules must permit the Actions bot to persist the data snapshot.
3. Open **Actions → Internship Radar → Run workflow**, select the default branch and run it. The refresh job runs tests, fetches listings, processes a bounded batch, commits its data, builds the dashboard and uploads a one-day Pages artifact. The deploy job publishes that build.
4. Open the URL from the deploy job or Settings → Pages. For this repository the expected address is `https://upokharel05.github.io/internship-radar/`. The schedule requests a run at minute 17 of every even UTC hour. Runs use GitHub-hosted Linux runners while your computer is off.

The workflow serializes refresh and deployment. A manual run may queue behind an active run. GitHub can delay or drop scheduled events under load. Schedules run from the default branch. Public repositories inactive for 60 days can have schedules disabled. Re-enable the workflow in Actions if needed. [GitHub scheduling documentation](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)

## Sources and processing

| Component | Behavior |
| --- | --- |
| SimplifyJobs | Reads the repository's machine-maintained `.github/scripts/listings.json` from its default branch. Filters active, visible rows and retains source IDs, locations, terms, posting dates and update revisions. |
| Intern List | Reads the server-rendered Software Engineering and Data Analytics Webflow collections and follows their public next-page links. Detects visible closure markers on detail pages. Resolves public Apply links through Jobright when available. |
| Employer extraction | Requests and BeautifulSoup prefer JobPosting JSON-LD and public ATS data. Includes Lever, Greenhouse, Workday, Ashby and SmartRecruiters paths, semantic employer HTML and iCIMS markup. Optional Chromium rendering handles selected dynamic job-description containers. |
| Classification | Applies graduation, return-to-school and enrollment rules to employer text, using term and end-date context. Preferred requirements have separate treatment. Ambiguous wording goes to Needs Review and optionally Gemini. Unavailable employer qualifications go to Unable to Verify. Pending listings display Awaiting check. |
| Storage | Native IDs and normalized URLs identify a job across updates. Verified employer URLs can merge source records and preserve previous tracking IDs. The content-addressed JSON shards switch through an atomic manifest. Source failures preserve previously gathered listings. |
| Dashboard | React, TypeScript, Tailwind and Vite serve static assets. Search and filters run locally. Application stages and theme persist in browser localStorage. |

Public sources: [SimplifyJobs](https://github.com/SimplifyJobs/Summer2027-Internships), [Intern List software](https://www.intern-list.com/swe-intern-list), [Intern List analytics](https://www.intern-list.com/da-intern-list).

The first run discovers the available source inventory and checks up to `BATCH_SIZE` employer pages (default 40, maximum 150). Further runs prioritize changed records and newer postings, with some capacity reserved for overdue checks and both sources. An active employer listing is due for a recheck after seven days, or after one day on retrieval failure. Actual recheck time depends on backlog. The analyzer reuses results for identical employer text, profile and timing context. The 96 most recent run summaries are in `data/state.json`. Job shards hold extraction errors, employer text, status, exact quotes, analysis time, and available employment and qualification details.

An Intern List entry may expose only an intermediary requiring sign-in. When possible the pipeline cross-checks a unique same-company, same-city SimplifyJobs role with matching title terms and employer text. Otherwise it retains the source link and an unverified status. Equal company and title alone are insufficient to merge requisitions. Some unresolved overlaps can remain. Intern List coverage is the two public technical collections, which can differ from its home-page embedded search inventory.

## Eligibility and candidate settings

Set `GRADUATION_MONTH` (YYYY-MM) and `RETURNING_AFTER_SUMMER` (true or false) in your shell or **Settings → Secrets and variables → Actions → Variables**. The default profile is a US citizen pursuing a bachelor's in Computer Science. The relevant degree and citizenship inputs for optional AI analysis are in `radar/ai.py`, and deterministic academic rules are in `radar/eligibility.py`. University identity is unnecessary for the current rules. A graduation-month change invalidates the eligibility signature. When changing degree assumptions or classifier semantics, update rules and bump `VERSION` in `radar/pipeline.py`.

For example, required enrollment throughout Summer 2027 is incompatible with a June graduation. Enrollment at application time alone does not establish that exclusion. A preferred return to school does not disqualify the candidate. Conflicting or underspecified timing warrants review. Academic status is an estimate, and each card links to the source or the verified employer page.

## Free operation and optional Gemini

The default configuration makes zero model calls. A public repository on a standard GitHub-hosted runner qualifies for free execution. GitHub Free supports public Pages sites, including project sites. Pages has a 1 GB published-site limit and a soft 100 GB/month bandwidth limit. Monitor repository size and retention as history grows. The workflow uses standard runners, no external database, no paid storage service and no paid upgrade action. [GitHub Actions billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions) · [GitHub Pages limits](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits)

To enable Gemini:

1. Use a dedicated Google project on the Gemini free tier with **no linked billing account**. Create a Gemini API key and store it as the repository Actions **secret** `GEMINI_API_KEY`. Free-tier availability varies by model, region and project. Select an available free text model with the `GEMINI_MODEL` variable. [Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing) · [Gemini billing](https://ai.google.dev/gemini-api/docs/billing)
2. For unattended verification, configure Google Workload Identity Federation for this repository and default branch. Grant its federated identity permission to impersonate a read-only service account. Enable the API Keys and Cloud Billing APIs and give that account read access for key lookup and project billing status. Set the repository variables `GOOGLE_PROVIDER` (provider resource name) and `GOOGLE_SERVICE_ACCOUNT` (service account email). Local runs can use a short-lived OAuth bearer token in `GOOGLE_ACCESS_TOKEN`. [GitHub Actions Google authentication](https://github.com/google-github-actions/auth) · [Key lookup](https://cloud.google.com/api-keys/docs/reference/rest/v2/keys/lookupKey) · [Project billing lookup](https://cloud.google.com/billing/docs/reference/rest/v1/projects/getBillingInfo)
3. Set `DAILY_AI_LIMIT` to a small positive integer within your actual quota. The hard application ceiling is 100 per UTC day. CI commits a reservation of at most 10 requests per run before model access. A failed or canceled run may leave some reserved capacity unused. Local usage records reservations before requests in `data/quota.json`. Use one authoritative checkout for a shared quota.
4. Every attempted generation first resolves the key's owning project and verifies its billing state. Linked billing, failed verification, missing credentials, exhaustion and unavailable APIs fall back to the rule result. Keep billing disabled for the lifetime of the key. Exact quotes are checked against employer text. Model-only exclusions stay in Needs Review. Free-tier input may be used by Google to improve products. Only public employer text and the minimal academic profile are sent.

## Privacy and limitations

GitHub Pages and the repository can be read publicly. The public feed contains listings and academic assessments. Application history stays on the browser and origin where you entered it. Clearing site data removes that history. Frontend components render external strings as text and accept HTTP(S) links. Never put credentials or personal application notes in source files, tracked JSON or `VITE_` variables.

Robots policies, crawl delays, HTTP restrictions, challenge screens and sign-in requirements can prevent verification. Requests have time and size limits. The renderer fetches allowed same-origin GET assets and does not interact with challenges. Some employer templates need additional selectors. Missing dates, ambiguous semantics, and inferred seasonal end months can require personal review. The directory feed may include older internships still marked active by the source. An application page can close between checks.

## Project structure and tests

- `radar/sources.py` parses discovery data. Add an adapter returning rows with source, native ID, origin, URL, company, title, category, location, terms, posted and revision. Wire it into `run` and reconcile removals only after a complete successful fetch.
- `radar/http.py` and `radar/extract.py` implement access policy, employer resolution and extraction.
- `radar/eligibility.py`, `ai.py` and `budget.py` implement eligibility, quote validation and daily limits.
- `radar/pipeline.py` handles state, change detection, scheduling priorities and the public feed.
- `src/` contains the dashboard. `tests/` covers parsers, extraction, eligibility, persistence, failures, quota and dashboard behavior.

```powershell
.\.venv\Scripts\python -m pytest -q
npm.cmd test
npm.cmd run build
# Optional real-browser test of the build, with Playwright installed
$env:RADAR_TEST_URL='built'
.\.venv\Scripts\python -m pytest -q tests/test_browser.py
```

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| No cards in Matches | Select All. Pending listings need an employer check. Needs Review and unverified listings are visible under their tabs. |
| Source update delayed | Inspect `data/state.json` and the Actions log. A changed collection selector or missing JSON key halts reconciliation for that source. |
| Employer text unavailable | Open the source link. The company may require a login, use an unsupported template, or have removed the job. |
| Workflow skipped or deployment fails | Verify public visibility, default branch, workflow permissions, Pages source and allowed branch/environment rules. Use Run workflow after changing settings. |
| Gemini never runs | Check project billing state, federation, token permissions, enabled APIs, model availability, the daily reservation, and whether the result actually requires review. |
| Large backlog | Check the queued count and recent failure rate. Tune `BATCH_SIZE` within the run timeout. Source discovery and existing dashboard data remain available while checks continue. |

