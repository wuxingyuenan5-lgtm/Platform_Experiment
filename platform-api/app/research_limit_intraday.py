"""Serve the minute segment of the stock's dated review chart."""

from app.research_limit_prices import read_limit_chart


def get_limit_minutes(day: str, code: str):
    return read_limit_chart(day, code, "min")
