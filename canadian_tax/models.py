"""Persistent record contracts. Monetary values on disk are decimal strings."""

from typing import TypedDict


class ReturnLine(TypedDict):
    form: str
    line: str
    label: str
    amount: str
    evidence_ids: list[str]
    source: str
    status: str


class Observation(TypedDict):
    id: str
    value: str


class SoftwareCheckpoint(TypedDict):
    product: str
    version: str
    year: int
    section: str
    after_reopen: bool
    observations: list[Observation]
    fingerprint: str


class ReviewIssue(TypedDict):
    kind: str
    detail: str | dict
