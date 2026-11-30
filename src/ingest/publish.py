"""The synthetic publish clock shared by the two IEX feeds.

There is no publisher timestamp in the IEX response: a delivery date becomes
available sometime after the day-ahead gate closes, and we only ever observe
*when we fetched it*. The spec therefore records a documented assumption —
``delivery_date - 1 day, 13:00 IST`` — and marks whether the fetch happened
close enough to that instant to be treated as the real publication.

Only ``published_ist`` may drive an as-of join; the observation is audit. The
national feed refines the assumption with a live observation inside
:data:`IEX_OBSERVATION_WINDOW_HOURS`; the state-month page cannot (its page
spans many delivery dates), so it always keeps the assumption.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

# Day-ahead gate closes at D-1 12:00 IST and ``DAM(D-1)`` is observed published
# on D-2; 13:00 is the documented proxy for "available after the gate".
IEX_PUBLISH_HOUR = 13

# A fetch this close to the synthetic instant counts as having observed the
# publication. Anything older or newer keeps the assumption.
IEX_OBSERVATION_WINDOW_HOURS = 48


def synthetic_publish(day: date) -> datetime:
    """The assumed publish instant of ``day``'s data: ``D-1 13:00`` (naive IST)."""
    return datetime.combine(day - timedelta(days=1), time(IEX_PUBLISH_HOUR, 0))


def resolve_publish(
    first_ingested_at: datetime,
    day: date,
    *,
    observed: bool = True,
) -> tuple[datetime, str]:
    """Return ``(published_ist, published_source)`` for a revision.

    ``first_ingested_at`` is the revision's earliest observation (naive IST).
    When ``observed`` is true and that clock is within
    :data:`IEX_OBSERVATION_WINDOW_HOURS` of the synthetic instant, the
    observation *is* the publish and the source is ``observed``. Otherwise the
    synthetic instant stands and the source is ``assumed``. The state-month page
    passes ``observed=False`` and always keeps the assumption.
    """
    synthetic = synthetic_publish(day)
    window = timedelta(hours=IEX_OBSERVATION_WINDOW_HOURS)
    if observed and abs(first_ingested_at - synthetic) <= window:
        return first_ingested_at, "observed"
    return synthetic, "assumed"
