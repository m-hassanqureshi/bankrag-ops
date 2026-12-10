"""Small stdlib settings object shared by services.

Only environment variables are read. Nothing here imports pydantic so the
module stays usable in a minimal image and in unit tests without dependencies.

Covers: ARCH-08, MON-05.
"""

from __future__ import annotations

import os
from typing import Any, Mapping

_TRUE = {"1", "true", "yes", "on"}
_FALSE = {"0", "false", "no", "off"}
_SECRET_MARKERS = ("SECRET", "PASSWORD", "PASS", "TOKEN", "API_KEY", "SALT", "CREDENTIAL")


def env_str(name: str, default: str = "") -> str:
    """Return a stripped string value or the default when unset or empty."""
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip()


def env_int(name: str, default: int) -> int:
    """Return an integer value or the default when unset or unparseable."""
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw.strip())
    except ValueError:
        return default


def env_float(name: str, default: float) -> float:
    """Return a float value or the default when unset or unparseable."""
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return float(raw.strip())
    except ValueError:
        return default


def env_bool(name: str, default: bool) -> bool:
    """Return a boolean value or the default when unset or unrecognised."""
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    value = raw.strip().lower()
    if value in _TRUE:
        return True
    if value in _FALSE:
        return False
    return default


def is_secret_name(name: str) -> bool:
    """True when a setting name looks like it holds a credential."""
    upper = name.upper()
    return any(marker in upper for marker in _SECRET_MARKERS)


class Settings:
    """Mapping of resolved settings with a secret-safe repr.

    Values are resolved by the caller so this object never touches os.environ
    on attribute access and stays trivially testable.
    """

    def __init__(self, service: str, values: Mapping[str, Any] | None = None) -> None:
        self.service = service
        self.values: dict[str, Any] = dict(values or {})

    def get(self, key: str, default: Any = None) -> Any:
        return self.values.get(key, default)

    def require(self, key: str) -> Any:
        value = self.values.get(key)
        if value is None or (isinstance(value, str) and value == ""):
            raise KeyError(f"missing required setting: {key}")
        return value

    def as_dict(self, redact: bool = True) -> dict[str, Any]:
        if not redact:
            return dict(self.values)
        return {
            key: ("***" if is_secret_name(key) and value else value)
            for key, value in self.values.items()
        }

    def __repr__(self) -> str:
        return f"Settings(service={self.service!r}, values={self.as_dict()!r})"

    __str__ = __repr__
