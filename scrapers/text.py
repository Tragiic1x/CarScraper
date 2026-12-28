"""Works out the make, model, year and km from ad text. Shared by every site."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from models import Listing
from scrapers.catalog import MAKE_NICKNAMES, MODELS_BY_MAKE

MAX_REAL_KM = 1_000_000
MIN_KM_PER_YEAR = 2_500  # older cars with less than this probably have a typo
YEAR = r"\b(19[5-9]\d|20\d\d)\b"

NOT_A_CAR_FOR_SALE = re.compile(
    r"\bwanted\b|\bin search of\b|\bcash (today )?(for|4)\b|\bget cash\b"
    r"|\bsell your (car|vehicle)\b|\bdo you have an? (older|used)\b"
    r"|\b\d{3}/\d{2} ?z?r\d{2}\b",  # a tire size, such as 205/55R16
    re.IGNORECASE,
)


class PasteError(ValueError):
    """The pasted text could not be read. The message is shown to the user."""


@dataclass(frozen=True)
class PastedPage:
    """Cars found in the pasted text, and how many other ads were skipped."""

    listings: list[Listing]
    skipped: int


def _word(text: str) -> str:
    """Return a pattern for a name, so "F-150" also matches "F150" and "f 150"."""
    return r"[-\s]?".join(re.escape(part) for part in re.split(r"[-\s]", text))


def _has(name: str, text: str) -> bool:
    return re.search(rf"\b{_word(name)}\b", text, re.IGNORECASE) is not None


def _find_make(text: str) -> str | None:
    names = {**{make: make for make in MODELS_BY_MAKE}, **MAKE_NICKNAMES}
    # "mini van" is not the make MINI.
    # "Mazda3" is written as one word, so a digit may follow the make.
    return next(
        (
            make
            for name, make in names.items()
            if re.search(rf"\b{_word(name)}(?![a-z]| vans?\b)", text, re.IGNORECASE)
        ),
        None,
    )


def _find_model(make: str, text: str) -> str | None:
    # Longest first, so "Grand Caravan" is found before "Caravan".
    for model in sorted(MODELS_BY_MAKE[make], key=len, reverse=True):
        # A bare "3" could mean anything, so it must come right after the make.
        if _has(f"{make} {model}" if model.isdigit() else model, text):
            return model
    return None


def find_make_and_model(title: str, description: str) -> tuple[str | None, str | None]:
    """Work out the car from the title, then the description. None if unclear."""
    for text in (title, description):
        make = _find_make(text)
        if make:
            return make, _find_model(make, text) or _find_model(make, description)
        if text is title:
            for possible, models in MODELS_BY_MAKE.items():
                for model in models:
                    if len(model) >= 4 and _has(model, title):
                        return possible, model
    return None, None


def find_year(title: str, description: str, make: str | None, model: str | None) -> int | None:
    """Return the year from the title, or from next to the car's name in the text."""
    latest = date.today().year + 1
    years = {int(year) for year in re.findall(YEAR, title)}
    if not years:
        for name in filter(None, (make, model)):
            pattern = rf"{YEAR} {_word(name)}\b|\b{_word(name)} {YEAR}"
            for before, after in re.findall(pattern, description, re.IGNORECASE):
                years.add(int(before or after))
    years = {year for year in years if year <= latest}
    return years.pop() if len(years) == 1 else None


def check_km(km: int | None, year: int | None) -> tuple[int | None, str]:
    """Return the km, or None and a note if it can't be right."""
    if km is None:
        return None, ""
    age = 0 if year is None else date.today().year - year
    if km > MAX_REAL_KM or (age >= 5 and km < age * MIN_KM_PER_YEAR):
        return None, f"Listed at {km:,} km, which looks like a typo. "
    return km, ""
