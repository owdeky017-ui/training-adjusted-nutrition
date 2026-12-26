"""Indexed comparisons on the application's zero-padded local ISO timestamps."""
from datetime import date, timedelta

from sqlalchemy import and_


def within_days(column, start, end):
    # A bare date lower bound includes both space- and T-separated timestamps.
    lower = column >= start.isoformat()
    if end == date.max:
        return lower
    return and_(lower, column < (end + timedelta(days=1)).isoformat())
