"""Deterministic deal scoring. No database, network or LLM calls here."""

from __future__ import annotations

import re

from models import MIN_REAL_PRICE_CAD, Listing, PeerStats, ScoreResult

# Rough estimates, tune freely. Keys are lowercase.
DEFAULT_LIFESPAN_KM = 250_000
LIFESPAN_KM_BY_MAKE = {"toyota": 350_000, "honda": 350_000}

# Score settings, tune freely.
AVERAGE_COST_PER_10K_KM = 500  # a car costing this much gets 50/100 for value
VALUE_WEIGHT = 0.6  # share of the score from cost per 10k km
MARKET_WEIGHT = 0.4  # share of the score from price compared with similar cars
AS_IS_PENALTY = 5  # points taken off

# Search patterns (regular expressions) for each serious problem.
# "?" marks an optional part, "|" means "or", and (?! ...) means "not followed by".
RED_FLAG_PATTERNS = {
    "parts_only": r"\b(parts only|for parts or repairs?|parts car)\b",
    "rebuilt_title": (
        r"\b(rebuilt (title|status|brand)"
        r"|(title|status|branded)( is|:)? rebuilt(?! (engine|motor|trans)))"
    ),
    "salvage_title": r"\bsalvaged?\b(?! yard)",
    "needs_engine": (
        r"\bneeds? (an? )?(new |another |replacement )?(engine|motor)\b"
        r"(?! (mount|oil|light|wash))"
    ),
    "transmission_slipping": (
        r"\b(trans|transmission|tranny) (is )?(starting to )?slip(s|ping)?\b"
        r"|\bslipping (trans|transmission|tranny)\b"
    ),
    "rust_bucket": r"\brust ?bucket\b",
}

# Matches a "no" word right before a problem, such as "not a" or "never had a".
# Only small linking words may sit in between, so "no rust rebuilt title" still counts.
NEGATION_BEFORE = re.compile(
    r"\b(no|not|never|without|isn't|wasn't|hasn't|doesn't|does not|don't|didn't)"
    r"( \w+ or)?( (a|an|any|the|been|had|have|has))* $"
)


def get_lifespan_km(make: str | None) -> int:
    """Return the expected lifespan for a make, ignoring upper/lower case.

    Unknown or missing makes use DEFAULT_LIFESPAN_KM.
    """

    return LIFESPAN_KM_BY_MAKE.get((make or "").lower(), DEFAULT_LIFESPAN_KM)


def find_red_flags(text: str) -> list[str]:
    """Return codes for serious problems mentioned in the text.

    Codes: "parts_only", "rebuilt_title", "salvage_title", "needs_engine",
    "transmission_slipping", "rust_bucket".

    Negations such as "never rebuilt" must not count.
    """
    cleaned = text.lower().replace("’", "'").replace("-", " ")
    # Check each phrase separately, so "No rust. Rebuilt title." is still caught.
    phrases = [" ".join(part.split()) for part in re.split(r"[.,;!?\n]|\bbut\b", cleaned)]

    found = []
    for code, pattern in RED_FLAG_PATTERNS.items():
        for phrase in phrases:
            matches = re.finditer(pattern, phrase)
            if any(not NEGATION_BEFORE.search(phrase[: m.start()]) for m in matches):
                found.append(code)
                break
    return found


def find_warnings(text: str) -> list[str]:
    """Return codes for minor concerns. Code: "as_is" ("as is" or "as-is")."""
    cleaned = text.lower().replace("-", " ")
    # \b means "edge of a word", so "has issues" does not match.
    if re.search(r"\bas is\b", cleaned):
        return ["as_is"]
    return []


def calculate_remaining_km(mileage_km: int, lifespan_km: int) -> int:
    """Return max(lifespan_km - mileage_km, 1)."""

    remaining = lifespan_km - mileage_km

    return max(remaining, 1)


def calculate_cost_per_10k_km(price_cad: int, remaining_km: int) -> float:
    """Return price_cad / (remaining_km / 10000)."""
    cost = price_cad / (remaining_km / 10000)

    return cost


def score_listing(
    listing: Listing,
    *,
    max_km: int | None = None,
    peers: PeerStats | None = None,
) -> ScoreResult:
    """Score one listing from 0 to 100, with reasons and flags.

    - Check both the title and the description for flags.
    - Reject if mileage is over max_km or there is any red flag. A rejected
      listing has deal_score=None and at least one reason.
    - If price or mileage is unknown, don't reject for that: use
      deal_score=None and add a reason.
    - A price under MIN_REAL_PRICE_CAD counts as unknown.
    - If peers is None, score without the median comparison
      (price_vs_median_pct=None).
    - Past the lifespan, cost per 10k km becomes enormous, so cap its effect.
    """
    text = f"{listing.title}\n{listing.description}"
    red_flags = find_red_flags(text)
    warnings = find_warnings(text)
    price, mileage = listing.price_cad, listing.mileage_km
    reasons: list[str] = []
    if price is not None and price < MIN_REAL_PRICE_CAD:
        reasons.append(f"Listed at ${price}, which is probably not the real price")
        price = None

    # 1. Work out the numbers we can. Unknown values stay None.
    remaining_km = cost = price_vs_median = None
    lifespan_km = get_lifespan_km(listing.make)
    if mileage is not None:
        remaining_km = calculate_remaining_km(mileage, lifespan_km)
    if price is not None and remaining_km is not None:
        cost = calculate_cost_per_10k_km(price, remaining_km)
    if price is not None and peers is not None:
        price_vs_median = (price / peers.median_price_cad - 1) * 100

    # 2. Check for reasons to reject.
    for flag in red_flags:
        reasons.append(f"Rejected: ad mentions {flag.replace('_', ' ')}")
    too_many_km = max_km is not None and mileage is not None and mileage > max_km
    if too_many_km:
        reasons.append(f"Rejected: {mileage:,} km is over your {max_km:,} km limit")
    rejected = bool(red_flags) or too_many_km

    # 3. Explain the numbers.
    if price is None:
        reasons.append("Price unknown, so no score")
    if mileage is None:
        reasons.append("Mileage unknown, so no score")
    elif mileage >= lifespan_km:
        reasons.append(f"Past its estimated {lifespan_km:,} km lifespan")
    elif cost is not None:
        reasons.append(f"About ${cost:,.0f} per 10,000 km of estimated life left")
    if price_vs_median is not None:
        side = "below" if price_vs_median < 0 else "above"
        reasons.append(
            f"{abs(price_vs_median):.0f}% {side} the median of {peers.count} similar cars"
        )
    elif price is not None:
        reasons.append("Not enough similar cars to compare the price")
    if "as_is" in warnings:
        reasons.append("Sold as-is: get it inspected before buying")

    # 4. Score it, unless it was rejected or the cost is unknown.
    deal_score = None
    if not rejected and cost is not None:
        # Falls from 100 towards 0 as cost rises, so huge costs can't break it.
        score = 100 / (1 + cost / AVERAGE_COST_PER_10K_KM)
        if price_vs_median is not None:
            # At the median = 50, 50% below = 100, 50% above = 0.
            market_score = max(0, min(100, 50 - price_vs_median))
            score = VALUE_WEIGHT * score + MARKET_WEIGHT * market_score
        if "as_is" in warnings:
            score -= AS_IS_PENALTY
        deal_score = round(max(0, min(100, score)))

    return ScoreResult(
        rejected=rejected,
        deal_score=deal_score,
        remaining_km=remaining_km,
        cost_per_10k_km=cost,
        price_vs_median_pct=price_vs_median,
        reasons=reasons,
        flags=red_flags + warnings,
    )
