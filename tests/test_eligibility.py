import pytest
from radar.eligibility import analyze


@pytest.mark.parametrize("text,term,result", [
    ("Graduating between May and December 2027.", "", "Eligible"),
    ("Graduation in 2028 or later.", "", "Ineligible"),
    ("Must return to school in Fall 2027.", "", "Ineligible"),
    ("Recent graduates are welcome.", "", "Eligible"),
    ("Currently pursuing a bachelor's degree.", "", "Needs Review"),
    ("Must be enrolled throughout the internship.", "Summer 2027", "Ineligible"),
    ("Must be enrolled throughout the internship.", "Spring 2027", "Eligible"),
    ("Build backend services.", "", "Likely Eligible"),
    ("Returning to school is preferred but not required.", "", "Likely Eligible"),
    ("Preferred Qualifications\nReturning to school after the internship.", "Summer 2027", "Likely Eligible"),
    ("Graduation before the internship starts is permitted.", "", "Eligible"),
    ("Recent graduates are welcome. Must return to school in Fall 2027.", "", "Needs Review"),
    ("Must be enrolled at the time of application.", "Summer 2027", "Likely Eligible"),
    ("Applicants may graduate after June 2027.", "", "Needs Review"),
    ("Pursuing a PhD is required, preferably in Computer Science.", "", "Ineligible"),
    ("Graduating between May and December 2028.", "", "Ineligible"),
    ("Internship runs from March 2027 to May 2027.\nMust be enrolled throughout the internship.", "Summer 2027", "Eligible"),
    ("Graduation in 2028 or later unless the candidate has already graduated.", "", "Needs Review"),
    ("", "", "Unable to Verify"),
])
def test_rules(text, term, result):
    verdict = analyze(text, term)
    assert verdict["status"] == result
    assert all(q in text for q in verdict["quotes"])


def test_absent_requirement_does_not_quote_unrelated_sentence():
    verdict = analyze("Build infrastructure and ship new features.")
    assert verdict["status"] == "Likely Eligible" and not verdict["quotes"]

