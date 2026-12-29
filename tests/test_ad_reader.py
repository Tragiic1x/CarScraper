"""Tests for agent/ad_reader.py. The AI is faked, never contacted."""

import json

import pytest
import requests

from agent import ad_reader
from agent.ad_reader import is_in_ad, load_key, read_ad, read_km

AD = "Runs great, 185,000 km. Some rust on the doors. Call 905-555-0199 or me@example.com"


@pytest.fixture
def ai(monkeypatch):
    """Answer with the next item, and remember what was sent."""
    sent, answers = [], []

    def post(url, json, headers, timeout):
        assert timeout and headers["Authorization"] == "Bearer key"
        sent.append(json)
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        reply = requests.Response()
        reply.status_code, content = answer
        reply.json = lambda: {"choices": [{"message": {"content": content}}]}
        return reply

    monkeypatch.setattr(ad_reader.requests, "post", post)
    monkeypatch.setattr(ad_reader.time, "sleep", lambda seconds: None)
    return sent, answers


def found(mileage, *problems):
    items = [{"kind": kind, "quote": quote} for kind, quote in problems]
    return 200, json.dumps({"mileage_quote": mileage, "problems": items})


def test_reads_km_and_problems(ai):
    ai[1].append(found("185,000 km", ("rust", "Some rust on the doors")))
    facts = read_ad(AD, "key")
    assert facts.error is None
    assert facts.mileage_km == 185_000
    assert facts.problems == ["Rust: “Some rust on the doors”"]


def test_contacts_are_never_sent(ai):
    ai[1].append(found(None))
    facts = read_ad(AD, "key")
    for text in (json.dumps(ai[0][0]), facts.ad_text):
        assert "905" not in text and "me@example.com" not in text
    assert "185,000 km" in facts.ad_text


def test_made_up_answers_are_left_out(ai):
    ai[1].append(found("90,000 km", ("engine", "needs a new engine"), ("rust", "Some rust")))
    facts = read_ad(AD, "key")
    assert facts.mileage_km is None
    assert facts.problems == ["Rust: “Some rust”"]
    assert facts.ignored == 2


@pytest.mark.parametrize(
    ("answer", "message"),
    [
        ((401, ""), "didn't accept your key"),
        ((429, ""), "free limit"),
        ((400, ""), "error 400"),
        ((200, "not json"), "made no sense"),
        ((200, '{"odd": 1}'), "made no sense"),
        ((200, '{"mileage_quote": null, "problems": [{"kind": "new", "quote": "x"}]}'), "sense"),
        (requests.Timeout(), "Couldn't reach"),
        ((503, ""), "error 503"),
    ],
)
def test_failures_become_messages(ai, answer, message):
    ai[1].extend([answer, answer])
    assert message in read_ad(AD, "key").error


def test_nothing_is_sent_without_an_ad_or_key(ai):
    assert read_ad("  ", "key").error
    assert read_ad(AD, "").error
    assert read_ad("x" * 7000, "key").error
    assert ai[0] == []


@pytest.mark.parametrize(
    ("quote", "km"),
    [
        ("185,000 km", 185_000),
        ("185 000 kms", 185_000),
        ("185000KM", 185_000),
        ("185k km", 185_000),
        ("only 92.5k on it", 92_500),
        ("115,000 miles", 185_075),
        ("2006 with 210,000 km", 210_000),
        ("belt done at 180,000 km, now 210,000 km", None),
        ("185xxx km", None),
        ("low km", None),
        ("2006 model", None),
        ("", None),
    ],
)
def test_km_comes_from_the_words(quote, km):
    assert read_km(quote) == km


def test_quotes_ignore_case_spaces_and_curly_quotes():
    assert is_in_ad("doesn't  START", "It doesn’t\nstart")
    assert not is_in_ad("", "anything")


def test_key_file(tmp_path, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "from another project")  # must be ignored
    path = tmp_path / ".env"
    assert load_key(path) == ""
    path.write_text("# note\nGROQ_API_KEY=\n")
    assert load_key(path) == ""
    path.write_text('GROQ_API_KEY = "abc"\n')
    assert load_key(path) == "abc"
