import calendar
import re
from datetime import datetime, timezone

MONTHS = {name.lower(): i for i, name in enumerate(calendar.month_name) if name}
MONTHS.update({k[:3]: v for k, v in list(MONTHS.items())})
MONTH = "(?:" + "|".join(sorted(MONTHS, key=len, reverse=True)) + ")"
DATE = rf"\b({MONTH})\.?\s+(20\d\d)\b"


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def dates(line):
    out = [(int(y), MONTHS[m]) for m, y in re.findall(DATE, line)]
    short = re.search(rf"\b({MONTH})\s+(?:and|through|to|[-–])\s+({MONTH})\s+(20\d\d)", line)
    if short:
        out.insert(0, (int(short[3]), MONTHS[short[1]]))
    return out


def analyze(description, context="", graduation="2027-06", returning=False):
    year, month = map(int, graduation.split("-"))
    grad = year, month
    fields = {k: [] for k in ("graduation", "enrollment", "returnToSchool", "required", "preferred", "citizenship", "clearance", "internshipDates")}
    flags = {"yes": [], "no": [], "unclear": []}
    preferred = required = False
    context = context.lower()
    for line in description.lower().splitlines():
        if re.search(r"internship (?:will )?(?:runs?|begins?|starts?|ends?)|(?:internship|program) dates", line):
            window = dates(line)
            if len(window) == 2 or (window and "ends" in line):
                context += " end=%04d-%02d" % window[-1]
    for q in re.split(r"\n+|(?<=[.!?])\s+", description):
        q = q.strip()
        if not q:
            continue
        s = q.lower().replace("’", "'")
        if re.fullmatch(r"(preferred|desired)( qualifications| skills| requirements)?[: ]*", s):
            preferred = True
            required = False
            continue
        if re.fullmatch(r"(required|minimum|basic|essential)( qualifications| skills| requirements)?[: ]*|requirements:?", s):
            preferred = False
            required = True
            continue
        if re.match(r"^(responsibilities|benefits|about us)\b", s):
            preferred = False
            required = False
        pref = preferred or bool(re.search(r"\bpreferred\b|nice to have|not required|optional", s))
        if pref:
            fields["preferred"].append(q)
        elif required or re.search(r"\bmust\b|\brequired\b|minimum qualifications", s):
            fields["required"].append(q)
        returning_rule = re.search(r"return(?:ing)? to (?:undergraduate )?(?:school|college|university|studies)|semester .*remaining after", s)
        enrolled = re.search(r"enroll|pursuing|student", s)
        graduating = re.search(r"graduat|class of", s)
        for key, match in (("graduation", graduating), ("enrollment", enrolled), ("returnToSchool", returning_rule),
                           ("citizenship", re.search("citizen|work authorization", s)), ("clearance", "clearance" in s),
                           ("internshipDates", re.search(r"internship (?:starts|ends|runs)|start date|end date", s))):
            if match:
                fields[key].append(q)
        if pref:
            continue
        verdict = None
        windows = dates(s)
        timing = s + " " + context
        term_matches = re.findall(r"\b(spring|summer|fall|autumn|winter)\s+(20\d\d)", timing)
        ends = {(int(y), {"spring":5, "summer":8, "fall":12, "autumn":12, "winter":3}[season]) for season, y in term_matches}
        ending = re.findall(r"end=(\d{4})-(\d\d)", context)
        if ending:
            ends = {(int(y), int(m)) for y, m in ending}
        period = next(iter(ends)) if len(ends) == 1 else None
        if returning_rule and re.search(r"no requirement|need not|not (?:be )?returning|not have to", s):
            verdict = None
        elif returning_rule:
            if returning:
                verdict = "yes"
            elif re.search(rf"fall {year}\b", s) and month < 9:
                verdict = "no"
            elif period:
                verdict = "no" if period > grad else "unclear"
            else:
                verdict = "unclear"
        elif enrolled and re.search(r"throughout|during|through (?:the )?(?:completion|duration|end)", s):
            verdict = ("no" if period > grad else "yes" if period < grad else "unclear") if period else "unclear"
        elif re.search(r"(?:pursuing|enrolled).{0,30}or recently completed.{0,20}bachelor", s):
            verdict = "yes"
        elif graduating and re.search(r"recent graduates? (?:are )?(?:welcome|eligible|accepted)|graduating seniors? (?:are )?(?:welcome|eligible)|graduation before .* (?:permitted|allowed)|may (?:have )?graduate[d]? before", s):
            verdict = "yes"
        elif graduating and len(windows) == 2 and re.search(r"between|through|\bto\b|[-–]", s):
            verdict = "yes" if windows[0] <= grad <= windows[1] else "no"
        elif graduating and len(windows) == 1:
            bound = windows[0]
            if re.search(r"after\b|later than", s) and "or after" not in s and "no later" not in s:
                verdict = "yes" if grad > bound else "no"
            elif re.search(r"or later|or after|no earlier|earliest|at least", s):
                verdict = "yes" if grad >= bound else "no"
            elif re.search(r"\bby\b|no later|on or before", s):
                verdict = "yes" if grad <= bound else "no"
            elif re.search(r"\b(?:must graduate|graduating in|graduation (?:date )?(?:of|in))\b", s):
                verdict = "yes" if grad == bound else "no"
            else:
                verdict = "unclear"
        elif graduating and (bound := re.search(r"\b(20\d\d) (?:or later|or beyond)", s)):
            verdict = "yes" if year >= int(bound[1]) else "no"
        elif re.search(r"(?:must|required to) (?:be )?(?:pursu(?:e|ing)|enrolled in) (?:a |an )?(?:master|ph\.?d|doctoral)|pursuing (?:a |an )?(?:master|ph\.?d|doctoral).{0,25}is required", s) and not re.search("bachelor|undergrad", s):
            verdict = "no"
        elif graduating or enrolled:
            verdict = "unclear" if not re.search(r"at (?:the )?time of application|when applying", s) else None
        if verdict == "no" and re.search(r"\bunless\b|\bexception\b|\bmay (?:graduate|return|qualify)|encouraged|for example|\bor (?:have|hold|be|currently|recent|equivalent)", s):
            verdict = "unclear"
        if verdict:
            flags[verdict].append(q)
    if not description.strip():
        status, confidence, why, quotes = "Unable to Verify", "Low", "Employer qualifications have not been verified.", []
    elif flags["no"] and flags["yes"]:
        status, confidence, why, quotes = "Needs Review", "Low", "Academic requirements point to different outcomes.", flags["no"] + flags["yes"]
    elif flags["no"]:
        status, confidence, why, quotes = "Ineligible", "High", "An explicit academic requirement excludes this graduation or enrollment timeline.", flags["no"]
    elif flags["unclear"]:
        status, confidence, why, quotes = "Needs Review", "Low", "The academic wording leaves the required enrollment or graduation timing unclear.", flags["unclear"] + flags["yes"]
    elif flags["yes"]:
        status, confidence, why, quotes = "Eligible", "High", "The stated academic timing fits the graduation profile.", flags["yes"]
    else:
        status, confidence, why, quotes = "Likely Eligible", "Moderate", "No disqualifying academic timing requirement was found in the employer description.", (fields["enrollment"] or fields["graduation"] or fields["returnToSchool"])[:2]
    return dict(status=status, confidence=confidence, explanation=why, quotes=quotes[:4], analyzed=now(), **fields)

