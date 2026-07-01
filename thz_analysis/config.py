"""Path and timezone resolution for the THz temperature/time analysis package.

The same analysis code needs to run from a plain text editor, a local Jupyter
kernel, or Google Colab, with the code and data living in the research group's
git repository.  This module centralizes the two things that differ between
those environments:

* **Where the data lives** -- a "data root" holding the ``<DATE>`` scan folders
  and the ``RufusTempData`` fridge logs.
* **What local time the acquisition PC recorded** -- scan timestamps are written
  in the acquisition computer's *local Pacific* time (PDT in summer, PST in
  winter), while the fridge logs are always UTC.

Resolution precedence for the data root (first hit wins):

1. An explicit path set via :func:`set_data_root`.
2. The ``THZ_DATA_ROOT`` environment variable.
3. The Google Colab default ``/content/drive/MyDrive`` (only if running in Colab).
4. The repository root -- the folder that actually contains the ``<DATE>`` scan
   directories, discovered by walking up from this file.
"""

from __future__ import annotations

import os
from pathlib import Path
from zoneinfo import ZoneInfo
import datetime as _dt

# --- timezone ---------------------------------------------------------------

# Named zone (not a fixed -7 offset) so PDT<->PST is handled automatically.
_LOCAL_TZ = ZoneInfo("America/Los_Angeles")
UTC = _dt.timezone.utc


def set_timezone(tz_name: str) -> None:
    """Override the acquisition-PC local timezone (default America/Los_Angeles)."""
    global _LOCAL_TZ
    _LOCAL_TZ = ZoneInfo(tz_name)


def get_timezone() -> ZoneInfo:
    """Return the configured acquisition-PC local timezone."""
    return _LOCAL_TZ


def to_utc(local_dt: _dt.datetime) -> _dt.datetime:
    """Interpret a naive datetime as acquisition-PC local time and return UTC.

    A tz-aware datetime is simply converted to UTC.
    """
    if local_dt.tzinfo is None:
        local_dt = local_dt.replace(tzinfo=_LOCAL_TZ)
    return local_dt.astimezone(UTC)


# --- data root --------------------------------------------------------------

_EXPLICIT_ROOT: Path | None = None
# Directory name Colab historically nested the scan folders under.
_SCANS_SUBDIR_CANDIDATES = ("Data",)
_FRIDGE_DIRNAME = "RufusTempData"


def set_data_root(path: str | os.PathLike | None) -> None:
    """Explicitly set the data root (highest precedence). Pass ``None`` to clear."""
    global _EXPLICIT_ROOT
    _EXPLICIT_ROOT = Path(path).expanduser().resolve() if path is not None else None


def _in_colab() -> bool:
    try:
        import google.colab  # noqa: F401
        return True
    except Exception:
        return False


def _looks_like_data_root(path: Path) -> bool:
    """True if *path* holds scan date folders or the fridge-log directory."""
    if (path / _FRIDGE_DIRNAME).is_dir():
        return True
    # Date folders look like 2026.05.22 -- YYYY.MM.DD
    for child in path.iterdir() if path.is_dir() else []:
        name = child.name
        if child.is_dir() and len(name) == 10 and name[4] == "." and name[7] == ".":
            return True
    return False


def get_data_root() -> Path:
    """Resolve the data root using the documented precedence."""
    if _EXPLICIT_ROOT is not None:
        return _EXPLICIT_ROOT

    env = os.environ.get("THZ_DATA_ROOT")
    if env:
        return Path(env).expanduser().resolve()

    if _in_colab():
        return Path("/content/drive/MyDrive")

    # Walk up from this file looking for the folder that contains the data.
    here = Path(__file__).resolve()
    for candidate in (here.parent, *here.parents):
        if _looks_like_data_root(candidate):
            return candidate
    # Fall back to the package's parent (repo root) even if empty.
    return here.parent.parent


def get_scans_root() -> Path:
    """Directory holding the ``<DATE>`` scan folders.

    Colab historically nested them under ``Data/``; locally they sit directly at
    the data root.  Prefer a ``Data/`` subdir when present.
    """
    root = get_data_root()
    for sub in _SCANS_SUBDIR_CANDIDATES:
        if (root / sub).is_dir():
            return root / sub
    return root


def get_fridge_root() -> Path:
    """Directory holding the dilution-fridge temperature logs."""
    return get_data_root() / _FRIDGE_DIRNAME


def scan_path(date: str, time: str, kind: str = "Raw") -> Path:
    """Full path to a scan file.

    Parameters
    ----------
    date, time : str
        e.g. ``"2026.05.22"`` and ``"15.49.08"``.
    kind : str
        One of ``"Raw"``, ``"Avg"``, ``"Data"`` (the processed single-scan file),
        or ``"Notes"``.
    """
    folder = get_scans_root() / date
    if kind == "Raw":
        return folder / f"{time} Scan Data (Raw).csv"
    if kind == "Avg":
        return folder / f"{time} Scan Data (Avg).csv"
    if kind == "Data":
        return folder / f"{time} Scan Data.csv"
    if kind == "Notes":
        return folder / f"{time} Scan Notes.txt"
    raise ValueError(f"Unknown scan file kind: {kind!r}")


def fridge_path(name_or_path: str | os.PathLike) -> Path:
    """Resolve a fridge-log reference.

    Accepts an absolute/relative path or a bare filename that lives under the
    fridge-log directory.
    """
    p = Path(name_or_path).expanduser()
    if p.is_absolute() or p.exists():
        return p
    return get_fridge_root() / p
