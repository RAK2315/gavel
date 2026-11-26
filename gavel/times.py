"""All timestamps are UTC ISO 8601 strings with a Z suffix, so they sort as text."""

from datetime import UTC, datetime, timedelta


def now() -> datetime:
    return datetime.now(UTC)


def iso(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def parse(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def later(dt: datetime, seconds: float) -> datetime:
    return dt + timedelta(seconds=seconds)
