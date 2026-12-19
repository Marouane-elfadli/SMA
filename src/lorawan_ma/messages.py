"""Message format shared by every agent (common JSON schema).

Envelope keys follow the assignment example:
    {"ts": "...Z", "source": "...", "valeur": ..., "unite": "...", "sf": 9}
plus optional fields (type, channel, cycle, seq).
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Any, Optional

import jsonschema

MESSAGE_SCHEMA: dict = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "title": "LoRaWAN-MAS message",
    "type": "object",
    "required": ["ts", "source", "valeur", "unite"],
    "properties": {
        "ts": {"type": "string", "pattern": r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z$"},
        "source": {"type": "string", "minLength": 1},
        "valeur": {
            "oneOf": [
                {"type": "number"},
                {"type": "string"},
                {"type": "array", "items": {"type": "number"}},
                {"type": "object"},
            ]
        },
        "unite": {"type": "string"},
        "type": {"type": "string"},
        "sf": {"type": "integer", "minimum": 7, "maximum": 12},
        "channel": {"type": "integer", "minimum": 0},
        "cycle": {"type": "integer", "minimum": 0},
        "round": {"type": "integer", "minimum": 0},
        "critical": {"type": "boolean"},
    },
    "additionalProperties": False,
}

_validator = jsonschema.Draft7Validator(MESSAGE_SCHEMA)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


@dataclass
class Message:
    """Common envelope. `valeur` carries a number, a string, a vector or a dict."""

    source: str
    valeur: Any
    unite: str = ""
    ts: str = field(default_factory=utc_now_iso)
    type: Optional[str] = None
    sf: Optional[int] = None
    channel: Optional[int] = None
    cycle: Optional[int] = None
    round: Optional[int] = None
    critical: Optional[bool] = None

    def to_dict(self) -> dict:
        d = asdict(self)
        return {k: v for k, v in d.items() if v is not None}

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), separators=(",", ":"))

    @classmethod
    def from_json(cls, payload: str | bytes) -> "Message":
        data = json.loads(payload)
        validate(data)
        return cls(**data)


def validate(data: dict) -> None:
    """Raise jsonschema.ValidationError when `data` violates the common schema."""
    _validator.validate(data)
