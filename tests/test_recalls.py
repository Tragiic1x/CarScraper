"""Tests for agent/recalls.py. The recall service is faked, never contacted."""

import pytest
import requests

from agent import recalls
from agent.recalls import look_up_recalls, recalls_tool

AIR_BAG = {
    "NHTSACampaignNumber": "20V396000",
    "Component": "AIR BAGS:FRONTAL",
    "Consequence": "Risk of injury.",
    "parkIt": True,
}


@pytest.fixture
def service(monkeypatch):
    """Answer each request with the next item, and remember what was asked."""
    asked, answers = [], []

    def get(url, params, timeout):
        assert timeout
        asked.append((params["make"], params["model"], params["modelYear"]))
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        status, body = answer
        reply = requests.Response()
        reply.status_code = status
        reply.json = lambda: body
        return reply

    monkeypatch.setattr(recalls.requests, "get", get)
    monkeypatch.setattr(recalls.time, "sleep", lambda seconds: None)
    return asked, answers


def test_reads_recalls_once_each(service):
    asked, answers = service
    answers.append((200, {"results": [AIR_BAG, AIR_BAG]}))
    report = look_up_recalls("Mazda", "3", 2010)
    assert asked == [("Mazda", "Mazda3", 2010)]
    assert report.error is None
    [recall] = report.recalls
    assert (recall.campaign, recall.component) == ("20V396000", "Air bags, frontal")
    assert recall.do_not_drive


def test_tries_the_other_name(service):
    asked, answers = service
    answers += [(400, {"results": []}), (200, {"results": [AIR_BAG]})]
    assert len(look_up_recalls("Dodge", "Ram 1500", 2010).recalls) == 1
    assert asked[1] == ("Ram", "1500", 2010)


def test_nothing_found_is_not_reported_as_safe(service):
    service[1].append((400, {"results": []}))
    assert "different model name" in look_up_recalls("Ford", "Edge", 2010).error


@pytest.mark.parametrize(
    "failure", [requests.ConnectionError(), requests.Timeout(), (503, {}), (200, {"odd": 1})]
)
def test_failures_become_messages(service, failure):
    service[1].extend([failure, failure])
    assert "Couldn't reach" in look_up_recalls("Ford", "Edge", 2010).error


def test_recovers_after_one_failure(service):
    service[1].extend([requests.Timeout(), (200, {"results": [AIR_BAG]})])
    assert look_up_recalls("Ford", "Edge", 2010).error is None


def test_missing_details_are_never_sent(service):
    assert look_up_recalls("Ford", None, 2010).error
    assert service[0] == []


def test_tool_text(service):
    service[1].append((200, {"results": [AIR_BAG]}))
    text = recalls_tool("BMW", "X5", 2008)
    assert "1 US recalls" in text and "VIN" in text and "20V396000" in text
    assert recalls_tool("BMW", "", 2008).startswith("ERROR:")
