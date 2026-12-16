"""Calendar dates come from the client (the user's local day), but the server runs on UTC.

A user ahead of UTC can legitimately be on "tomorrow" by the server's clock, so the
future-date check allows one day of slack instead of comparing to the server's today.
"""
from datetime import date, timedelta


def latest_allowed_day() -> date:
    return date.today() + timedelta(days=1)


def is_future(day: date) -> bool:
    return day > latest_allowed_day()
