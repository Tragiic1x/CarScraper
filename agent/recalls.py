"""Looks up safety recalls with the free NHTSA service (US, no key needed).

It lists every recall ever issued for that model and year. It can't tell whether
one particular car was already fixed: only a check of its VIN can.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import requests

URL = "https://api.nhtsa.gov/recalls/recallsByVehicle"
TIMEOUT_SECONDS = 8
TRIES = 2
WAIT_SECONDS = 1.0  # doubles after each failed try

# NHTSA's names, where they differ from ours. Each is tried in order.
NHTSA_NAMES: dict[tuple[str, str], list[tuple[str, str]]] = {
    ("Chevrolet", "Silverado"): [("Chevrolet", "Silverado 1500")],
    ("Chrysler", "Town & Country"): [("Chrysler", "Town and Country")],
    ("Dodge", "Ram 1500"): [("Dodge", "Ram 1500"), ("Ram", "1500")],
    ("Dodge", "Ram 2500"): [("Dodge", "Ram 2500"), ("Ram", "2500")],
    ("Mazda", "3"): [("Mazda", "Mazda3")],
    ("Mazda", "5"): [("Mazda", "Mazda5")],
    ("Mazda", "6"): [("Mazda", "Mazda6")],
}


@dataclass(frozen=True)
class Recall:
    """One recall campaign."""

    campaign: str
    component: str
    consequence: str
    do_not_drive: bool


@dataclass(frozen=True)
class RecallReport:
    """Recalls for a model and year, or an error saying why there are none."""

    recalls: list[Recall]
    searched_as: str = ""
    error: str | None = None


def _fetch(make: str, model: str, year: int) -> list[dict]:
    """Ask NHTSA once, retrying temporary problems. Raises on failure."""
    wait = WAIT_SECONDS
    for attempt in range(1, TRIES + 1):
        try:
            reply = requests.get(
                URL,
                params={"make": make, "model": model, "modelYear": year},
                timeout=TIMEOUT_SECONDS,
            )
            # NHTSA answers 400 with an empty list when nothing matches.
            if reply.status_code != 400:
                reply.raise_for_status()
            results = reply.json()["results"]
            if not isinstance(results, list):
                raise ValueError("unexpected answer")
            return results
        except (requests.ConnectionError, requests.Timeout, requests.HTTPError) as error:
            status = getattr(error.response, "status_code", None)
            temporary = status is None or status == 429 or status >= 500
            if attempt == TRIES or not temporary:
                raise
        time.sleep(wait)
        wait *= 2
    return []


def look_up_recalls(make: str | None, model: str | None, year: int | None) -> RecallReport:
    """Return the recalls for a model and year. Never raises for network trouble."""
    if not make or not model or year is None:
        return RecallReport([], error="Make, model and year are all needed to check recalls.")
    names = NHTSA_NAMES.get((make, model), [(make, model)])
    searched_as = ""
    results: list[dict] = []
    try:
        for name in names:
            searched_as = f"{year} {name[0]} {name[1]}"
            results = _fetch(*name, year)
            if results:
                break
    except (requests.RequestException, ValueError, KeyError, TypeError):
        return RecallReport([], searched_as, "Couldn't reach the recall service. Try again later.")
    if not results:
        # The service answers the same way for "no recalls" and "unknown name".
        return RecallReport(
            [], searched_as, "Nothing found. That may mean no recalls, or a different model name."
        )
    recalls = {
        item.get("NHTSACampaignNumber", ""): Recall(
            campaign=item.get("NHTSACampaignNumber") or "Unknown",
            component=(item.get("Component") or "Unknown part").replace(":", ", ").capitalize(),
            consequence=item.get("Consequence") or "",
            do_not_drive=bool(item.get("parkIt")),
        )
        for item in results
    }
    return RecallReport(list(recalls.values()), searched_as)


def recalls_tool(make: str, model: str, year: int) -> str:
    """Return recalls as text, for the Ollama agent to call as a tool."""
    report = look_up_recalls(make, model, year)
    if report.error:
        return f"ERROR: {report.error}"
    lines = [f"- {r.campaign}: {r.component}. {r.consequence}".strip() for r in report.recalls]
    return "\n".join(
        [
            f"{len(lines)} US recalls were issued for the {report.searched_as}. "
            "This does not show whether this car was repaired; check its VIN.",
            *lines,
        ]
    )
