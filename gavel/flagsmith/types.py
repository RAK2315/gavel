from dataclasses import dataclass
from typing import Literal


class FlagsmithUnavailable(Exception):
    """Flagsmith or its MCP server did not answer, or answered 5xx. Shown as an error state, never as numbers."""

    def __init__(self, where: str, message: str):
        super().__init__(f"{where}: {message}")
        self.where = where


class FlagsmithRefused(Exception):
    """Flagsmith answered and said no (4xx other than the expected ones, or an MCP tool error)."""

    def __init__(self, status: int | None, message: str):
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class RefreshOutcome:
    state: Literal["accepted", "throttled", "final"]
    status: int
    retry_after: float | None = None


@dataclass(frozen=True)
class CompleteOutcome:
    status: int
    transitioned: bool
    body: object
