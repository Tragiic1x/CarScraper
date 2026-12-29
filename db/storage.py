"""SQLite storage for listings, price history and peer medians."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import median

from models import MIN_REAL_PRICE_CAD, Listing, PeerStats

SCHEMA = """
CREATE TABLE IF NOT EXISTS listings (
    id            INTEGER PRIMARY KEY,
    source        TEXT NOT NULL,
    source_id     TEXT NOT NULL,
    url           TEXT NOT NULL,
    title         TEXT NOT NULL,
    description   TEXT NOT NULL DEFAULT '',
    make          TEXT COLLATE NOCASE,
    model         TEXT COLLATE NOCASE,
    year          INTEGER,
    price_cad     INTEGER CHECK (price_cad IS NULL OR price_cad >= 0),
    mileage_km    INTEGER CHECK (mileage_km IS NULL OR mileage_km >= 0),
    location      TEXT,
    distance_km   INTEGER,
    image_url     TEXT,
    ad_text       TEXT,
    ad_problems   TEXT,
    raw_json      TEXT,
    first_seen_at TEXT NOT NULL,   -- UTC ISO 8601
    last_seen_at  TEXT NOT NULL,
    UNIQUE (source, source_id)
);
CREATE TABLE IF NOT EXISTS price_snapshots (
    id         INTEGER PRIMARY KEY,
    listing_id INTEGER NOT NULL REFERENCES listings(id) ON DELETE CASCADE,
    price_cad  INTEGER NOT NULL CHECK (price_cad >= 0),
    seen_at    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_listings_peers ON listings (make, model, year);
CREATE INDEX IF NOT EXISTS idx_snapshots_listing ON price_snapshots (listing_id, id);
"""

# A missing price becomes unknown, because the seller may have removed it.
# Other missing fields keep the last value we actually saw.
UPSERT = """
INSERT INTO listings (
    source, source_id, url, title, description, make, model, year,
    price_cad, mileage_km, location, distance_km, image_url, ad_text, ad_problems,
    raw_json, first_seen_at, last_seen_at
) VALUES (
    :source, :source_id, :url, :title, :description, :make, :model, :year,
    :price_cad, :mileage_km, :location, :distance_km, :image_url, :ad_text, :ad_problems,
    :raw_json, :seen_at, :seen_at
)
ON CONFLICT (source, source_id) DO UPDATE SET
    url          = excluded.url,
    title        = excluded.title,
    description  = COALESCE(NULLIF(excluded.description, ''), description),
    make         = COALESCE(excluded.make, make),
    model        = COALESCE(excluded.model, model),
    year         = COALESCE(excluded.year, year),
    price_cad    = excluded.price_cad,
    mileage_km   = COALESCE(excluded.mileage_km, mileage_km),
    location     = COALESCE(excluded.location, location),
    distance_km  = COALESCE(excluded.distance_km, distance_km),
    image_url    = COALESCE(excluded.image_url, image_url),
    ad_text      = COALESCE(excluded.ad_text, ad_text),
    ad_problems  = COALESCE(excluded.ad_problems, ad_problems),
    raw_json     = COALESCE(excluded.raw_json, raw_json),
    last_seen_at = excluded.last_seen_at
"""

LISTING_COLUMNS = (
    "source, source_id, url, title, description, make, model, year, "
    "price_cad, mileage_km, location, distance_km, image_url, ad_text, ad_problems, raw_json"
)


def _utc(moment: datetime | None) -> datetime:
    """Return the moment in UTC, using the current time if None."""
    return (moment or datetime.now(timezone.utc)).astimezone(timezone.utc)


def _to_text(moment: datetime) -> str:
    # A fixed format, so comparing the text also compares the dates.
    return moment.isoformat(timespec="seconds")


def _clean(text: str | None) -> str | None:
    """Trim spaces and treat blank text as unknown."""
    return (text or "").strip() or None


class Storage:
    """Saves listings. Can be used as `with Storage(path) as storage:`."""

    def __init__(self, db_path: str | Path = "car_deals.db") -> None:
        self._conn = sqlite3.connect(db_path, timeout=10)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.executescript(SCHEMA)
        self._add_missing_columns()

    def _add_missing_columns(self) -> None:
        """Update a database made by an older version. Keeps every car."""
        columns = {row["name"] for row in self._conn.execute("PRAGMA table_info(listings)")}
        for name in ("image_url", "ad_text", "ad_problems"):
            if name not in columns:
                with self._conn:
                    self._conn.execute(f"ALTER TABLE listings ADD COLUMN {name} TEXT")

    def __enter__(self) -> Storage:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def close(self) -> None:
        """Close the database connection."""
        self._conn.close()

    def upsert_listing(self, listing: Listing, *, now: datetime | None = None) -> int:
        """Insert or update a listing and return its database ID.

        A price snapshot is saved only when the known price is new or changed.
        """
        seen_at = _to_text(_utc(now))
        values = {
            **vars(listing),
            "make": _clean(listing.make),
            "model": _clean(listing.model),
            "seen_at": seen_at,
        }
        with self._conn:  # saves everything, or nothing if an error occurs
            self._conn.execute(UPSERT, values)
            listing_id = self._conn.execute(
                "SELECT id FROM listings WHERE source = ? AND source_id = ?",
                (listing.source, listing.source_id),
            ).fetchone()["id"]

            if listing.price_cad is not None:
                last = self._conn.execute(
                    "SELECT price_cad FROM price_snapshots "
                    "WHERE listing_id = ? ORDER BY id DESC LIMIT 1",
                    (listing_id,),
                ).fetchone()
                if last is None or last["price_cad"] != listing.price_cad:
                    self._conn.execute(
                        "INSERT INTO price_snapshots (listing_id, price_cad, seen_at) "
                        "VALUES (?, ?, ?)",
                        (listing_id, listing.price_cad, seen_at),
                    )
        return listing_id

    def set_mileage(self, source: str, source_id: str, mileage_km: int) -> bool:
        """Save km the user found out. Returns whether that ad exists.

        Later pages that don't show the km keep this value.
        """
        with self._conn:
            changed = self._conn.execute(
                "UPDATE listings SET mileage_km = ? WHERE source = ? AND source_id = ?",
                (mileage_km, source, source_id),
            )
        return changed.rowcount > 0

    def set_ad_details(
        self, source: str, source_id: str, ad_text: str, problems: list[str]
    ) -> None:
        """Save the seller's description and the problems found in it."""
        with self._conn:
            self._conn.execute(
                "UPDATE listings SET ad_text = ?, ad_problems = ? "
                "WHERE source = ? AND source_id = ?",
                (ad_text, "\n".join(problems), source, source_id),
            )

    def get_listing(self, listing_id: int) -> Listing | None:
        """Return a saved listing, or None if the ID does not exist."""
        row = self._conn.execute(
            f"SELECT {LISTING_COLUMNS} FROM listings WHERE id = ?", (listing_id,)
        ).fetchone()
        return Listing(**dict(row)) if row else None

    def find_by_source_id(
        self, source: str, source_id: str, *, exact: bool = False
    ) -> list[Listing]:
        """Return a site's saved ads whose ID starts with source_id, or equals it."""
        test = "source_id = ?" if exact else "substr(source_id, 1, length(?)) = ?"
        values = (source, source_id) if exact else (source, source_id, source_id)
        rows = self._conn.execute(
            f"SELECT {LISTING_COLUMNS} FROM listings WHERE source = ? AND {test} ORDER BY id",
            values,
        )
        return [Listing(**dict(row)) for row in rows]

    def get_first_seen(self, listing_id: int) -> datetime | None:
        """Return when a listing was first saved, or None if it does not exist."""
        row = self._conn.execute(
            "SELECT first_seen_at FROM listings WHERE id = ?", (listing_id,)
        ).fetchone()
        return datetime.fromisoformat(row["first_seen_at"]) if row else None

    def get_recent_ids(self, *, max_age_days: int, now: datetime | None = None) -> list[int]:
        """Return the IDs of listings seen within the last max_age_days."""
        cutoff = _to_text(_utc(now) - timedelta(days=max_age_days))
        rows = self._conn.execute(
            "SELECT id FROM listings WHERE last_seen_at >= ? ORDER BY id", (cutoff,)
        )
        return [row["id"] for row in rows]

    def get_price_history(self, listing_id: int) -> list[tuple[str, int]]:
        """Return (seen_at, price_cad) pairs, oldest first."""
        rows = self._conn.execute(
            "SELECT seen_at, price_cad FROM price_snapshots "
            "WHERE listing_id = ? ORDER BY id",
            (listing_id,),
        )
        return [(row["seen_at"], row["price_cad"]) for row in rows]

    def get_price_drop(self, listing_id: int) -> int | None:
        """Return how many dollars the latest price change took off.

        None means the price rose, never changed, or is currently unknown.
        Placeholder prices such as $1 are ignored.
        """
        listing = self.get_listing(listing_id)
        if listing is None or listing.price_cad is None:
            return None
        current = listing.price_cad
        if current < MIN_REAL_PRICE_CAD:
            return None
        for _, earlier in reversed(self.get_price_history(listing_id)):
            if earlier >= MIN_REAL_PRICE_CAD and earlier != current:
                return earlier - current if earlier > current else None
        return None

    def get_peer_stats(
        self,
        make: str | None,
        model: str | None,
        year: int | None,
        *,
        exclude_id: int | None = None,
        year_window: int = 2,
        min_peers: int = 3,
        max_age_days: int = 90,
        skip_text: Callable[[str], bool] | None = None,
        now: datetime | None = None,
    ) -> PeerStats | None:
        """Return the median price of similar, recently seen cars.

        None means make, model or year is unknown, or there are too few peers.
        skip_text gets each ad's title and description, and returns True to
        leave that car out, for example because it has a rebuilt title.
        """
        make, model = _clean(make), _clean(model)
        if make is None or model is None or year is None:
            return None

        cutoff = _to_text(_utc(now) - timedelta(days=max_age_days))
        rows = self._conn.execute(
            "SELECT price_cad, title, description, ad_text FROM listings "
            "WHERE make = ? AND model = ? AND year BETWEEN ? AND ? "
            "AND price_cad >= ? AND last_seen_at >= ? AND id IS NOT ?",
            (make, model, year - year_window, year + year_window,
             MIN_REAL_PRICE_CAD, cutoff, exclude_id),
        )
        prices = [
            row["price_cad"]
            for row in rows
            if skip_text is None
            or not skip_text(f"{row['title']}\n{row['description']}\n{row['ad_text'] or ''}")
        ]
        if len(prices) < max(min_peers, 1):
            return None
        return PeerStats(median_price_cad=float(median(prices)), count=len(prices))
