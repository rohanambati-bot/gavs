"""Tamper-evident event chain.

Every event stores prev_hash and hash = SHA-256(prev_hash + canonical JSON of the event).
The chain cannot stop a change; it makes every change visible:

* an edited entry no longer matches its own hash            -> "content_changed"
* a deleted entry leaves a gap in the sequence              -> "missing_entry"
* an inserted or reordered entry breaks the prev_hash link  -> "broken_link"
* a full rewrite (every hash recomputed) still disagrees with
  fingerprints already handed to the karigar                -> "rewritten"
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

HASHED_FIELDS = ("seq", "shop_id", "job_id", "karigar_id", "type", "payload", "actor", "channel", "created_at")


class CanonicalError(ValueError):
    pass


def _check(value: Any, path: str = "$") -> None:
    if isinstance(value, float):
        raise CanonicalError(f"float at {path}: store milligrams and paise as integers")
    if isinstance(value, Mapping):
        for k, v in value.items():
            if not isinstance(k, str):
                raise CanonicalError(f"non-string key at {path}")
            _check(v, f"{path}.{k}")
    elif isinstance(value, list | tuple):
        for i, v in enumerate(value):
            _check(v, f"{path}[{i}]")
    elif value is not None and not isinstance(value, str | int | bool):
        raise CanonicalError(f"unsupported type {type(value).__name__} at {path}")


def canonical_json(obj: Any) -> str:
    """Sorted keys, no whitespace, UTF-8, integers only. Same input -> same bytes, everywhere."""
    _check(obj)
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def genesis_hash(shop_id: str) -> str:
    return hashlib.sha256(f"har-gram-hisab|genesis|{shop_id}".encode()).hexdigest()


def event_body(row: Mapping[str, Any]) -> dict[str, Any]:
    return {k: row.get(k) for k in HASHED_FIELDS}


def compute_hash(prev_hash: str, body: Mapping[str, Any]) -> str:
    return hashlib.sha256((prev_hash + canonical_json(dict(body))).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class ChainBreak:
    seq: int
    reason: str  # content_changed | missing_entry | broken_link | rewritten
    stored_hash: str | None = None
    expected_hash: str | None = None


@dataclass
class VerifyResult:
    ok: bool
    checked: int
    head_seq: int
    head_hash: str
    first_break: ChainBreak | None = None
    anchors_checked: int = 0
    notes: list[str] = field(default_factory=list)


def verify_chain(
    shop_id: str,
    rows: Iterable[Mapping[str, Any]],
    *,
    anchors: Mapping[int, str] | None = None,
) -> VerifyResult:
    """Walk the chain from the first event and stop at the first entry that does not check out.

    rows must be ordered by seq and carry HASHED_FIELDS plus prev_hash and hash.
    anchors maps seq -> hash (or 8-character receipt code) that was witnessed outside the
    database: daily fingerprints and receipt codes already sent to the karigar. A rewrite that
    recomputes every hash still fails here.
    """
    anchors = dict(anchors or {})
    prev = genesis_hash(shop_id)
    expected_seq = 1
    checked = 0
    anchors_checked = 0
    head_seq = 0

    for row in rows:
        seq = int(row["seq"])
        if seq != expected_seq:
            return VerifyResult(False, checked, head_seq, prev, ChainBreak(expected_seq, "missing_entry"))
        if row["prev_hash"] != prev:
            return VerifyResult(
                False, checked, head_seq, prev,
                ChainBreak(seq, "broken_link", stored_hash=row["prev_hash"], expected_hash=prev),
            )
        recomputed = compute_hash(prev, event_body(row))
        if recomputed != row["hash"]:
            return VerifyResult(
                False, checked, head_seq, prev,
                ChainBreak(seq, "content_changed", stored_hash=row["hash"], expected_hash=recomputed),
            )
        if seq in anchors:
            anchors_checked += 1
            # An anchor is either a full fingerprint or an 8-character receipt code (a prefix).
            if not row["hash"].upper().startswith(anchors[seq].replace("-", "").upper()):
                return VerifyResult(
                    False, checked, head_seq, prev,
                    ChainBreak(seq, "rewritten", stored_hash=row["hash"], expected_hash=anchors[seq]),
                    anchors_checked=anchors_checked,
                )
        prev = row["hash"]
        head_seq = seq
        checked += 1
        expected_seq += 1

    unseen = [s for s in anchors if s > head_seq]
    if unseen:
        return VerifyResult(
            False, checked, head_seq, prev, ChainBreak(min(unseen), "missing_entry"),
            anchors_checked=anchors_checked,
        )
    return VerifyResult(True, checked, head_seq, prev, None, anchors_checked=anchors_checked)


def anchor_matches_code(stored_hash: str, code8: str) -> bool:
    """A receipt code is the first 8 hex characters of the event's hash."""
    return stored_hash[:8].upper() == code8.upper()
