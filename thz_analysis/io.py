"""Loading THz scan data, scan-notes metadata, and fridge temperature logs.

The central function here is :func:`load_raw_sweeps`, which generalizes the
original ``raw_scan_data`` so that both the **Power** and **Voltage** sweeps are
extracted (previously only Power was), keeping every downstream analysis able to
treat voltage as a first-class quantity.
"""

from __future__ import annotations

import csv
import datetime as _dt
import re
from pathlib import Path

import numpy as np
import pandas as pd

from . import config

# Column-name regexes shared by the raw loader.
_POWER_RE = re.compile(r"\bPower\s*\(([-+]?\d*\.?\d+)\)", re.IGNORECASE)
_VOLT_RE = re.compile(r"\bVoltage\s*\(([-+]?\d*\.?\d+)\)", re.IGNORECASE)
_FREQ_ACTUAL_RE = re.compile(r"\bFrequency\s+Actual\s*\(([-+]?\d*\.?\d+)\)", re.IGNORECASE)


def _normalize_columns(cols) -> list[str]:
    """Collapse whitespace/newlines in raw CSV column names."""
    return [re.sub(r"\s+", " ", str(c)).strip() for c in cols]


def _labeled_columns(columns, pattern) -> list[tuple[float, str]]:
    """Return ``(sweep_label, column_name)`` pairs matching *pattern*, sorted."""
    out = []
    for col in columns:
        m = pattern.search(col)
        if m:
            out.append((float(m.group(1)), col))
    out.sort(key=lambda x: x[0])
    return out


def load_raw_sweeps(date: str, time: str, *, verbose: bool = True) -> dict:
    """Load a ``Scan Data (Raw).csv`` and extract per-sweep signal matrices.

    Un-acquired sweeps (all-NaN, all-zero, mostly-NaN, or constant placeholder
    columns left behind by the DAQ) are dropped.  Validity is decided on the
    Power column and the *same* kept set is applied to Voltage and Frequency
    Actual so all matrices stay column-aligned with ``labels``.

    Returns
    -------
    dict with keys:
        ``freq_requested`` : (n_points,) array
        ``freq_actual``    : (n_points, n_sweeps) array (empty if absent)
        ``labels``         : list[float] sweep labels kept
        ``signals``        : {'power': (n_points, n_sweeps),
                              'voltage': (n_points, n_sweeps)}
    """
    filepath = config.scan_path(date, time, kind="Raw")
    df = pd.read_csv(filepath)
    df.columns = _normalize_columns(df.columns)

    freq_req_col = next(
        c for c in df.columns if c.lower().startswith("frequency requested")
    )
    freq_req = df[freq_req_col].to_numpy()

    power_cols = _labeled_columns(df.columns, _POWER_RE)
    volt_cols = _labeled_columns(df.columns, _VOLT_RE)
    freq_cols = _labeled_columns(df.columns, _FREQ_ACTUAL_RE)

    if not power_cols:
        raise ValueError(
            "No 'Power (N)' columns found. Column names look like:\n  "
            + "\n  ".join(repr(c) for c in df.columns[:15])
        )

    volt_by_label = {lbl: c for lbl, c in volt_cols}
    freq_by_label = {lbl: c for lbl, c in freq_cols}

    # Decide sweep validity on the Power column (DAQ placeholders live there).
    n_total = len(power_cols)
    kept_labels: list[float] = []
    kept_power_cols: list[str] = []
    for lbl, c in power_cols:
        vals = pd.to_numeric(df[c], errors="coerce").to_numpy()
        finite = vals[np.isfinite(vals)]
        if finite.size == 0:
            continue                               # all NaN  -> drop
        if np.all(finite == 0):
            continue                               # all zero -> drop
        if finite.size < 0.5 * vals.size:
            continue                               # mostly NaN -> partial sweep
        if np.nanstd(vals) == 0:
            continue                               # constant placeholder -> drop
        kept_labels.append(lbl)
        kept_power_cols.append(c)

    n_dropped = n_total - len(kept_power_cols)
    if n_dropped > 0 and verbose:
        print(
            f"Dropped {n_dropped} empty/un-acquired sweep column(s); "
            f"keeping {len(kept_power_cols)} of {n_total}."
        )

    def _stack(colnames):
        return np.column_stack(
            [pd.to_numeric(df[c], errors="coerce").to_numpy() for c in colnames]
        )

    power = _stack(kept_power_cols)

    # Voltage aligned to the kept labels (fall back to NaNs if a label is absent).
    volt_colnames = [volt_by_label.get(lbl) for lbl in kept_labels]
    if all(cn is not None for cn in volt_colnames):
        voltage = _stack(volt_colnames)
    else:
        voltage = np.full_like(power, np.nan)

    freq_colnames = [freq_by_label[lbl] for lbl in kept_labels if lbl in freq_by_label]
    if freq_colnames and len(freq_colnames) == len(kept_labels):
        freq_actual = _stack(freq_colnames)
    else:
        freq_actual = np.empty((len(freq_req), 0))

    if verbose:
        print(f"Loaded {power.shape[1]} sweeps, {power.shape[0]} frequency points.")
        if kept_labels:
            print(f"Sweep labels: {kept_labels[:5]} ... {kept_labels[-5:]}")

    return {
        "freq_requested": freq_req,
        "freq_actual": freq_actual,
        "labels": kept_labels,
        "signals": {"power": power, "voltage": voltage},
    }


# --- scan notes -------------------------------------------------------------

_NOTES_DATE_FMT = "%m/%d/%Y %H:%M:%S"


def parse_scan_notes(date: str, time: str) -> dict:
    """Parse ``<TIME> Scan Notes.txt`` into a metadata dict.

    The ``Date:`` field is the acquisition PC's *local Pacific* time; it is
    converted to a tz-aware UTC datetime in ``start_time_utc`` so it can be
    matched directly against the fridge logs.  Pretty ``resolution`` and
    ``time_constant`` strings (matching the historical plot titles) are also
    provided.
    """
    path = config.scan_path(date, time, kind="Notes")
    fields: dict[str, str] = {}
    note_lines: list[str] = []
    in_note = False
    with open(path, "r") as fh:
        for raw_line in fh:
            line = raw_line.rstrip("\n")
            if in_note:
                if line.strip():
                    note_lines.append(line.strip())
                continue
            if ":" in line:
                key, _, val = line.partition(":")
                key, val = key.strip(), val.strip()
                if key.lower() == "note":
                    in_note = True
                    if val:
                        note_lines.append(val)
                else:
                    fields[key] = val

    def _num(key):
        val = fields.get(key)
        if val is None or val == "":
            return None
        try:
            f = float(val)
            return int(f) if f.is_integer() else f
        except ValueError:
            return None

    start_utc = None
    if "Date" in fields:
        try:
            local = _dt.datetime.strptime(fields["Date"], _NOTES_DATE_FMT)
            start_utc = config.to_utc(local)
        except ValueError:
            start_utc = None

    resolution_mhz = _num("Resolution(MHz)")
    time_constant_ms = _num("Time Constant(mS)")

    return {
        "raw": fields,
        "date_local_str": fields.get("Date"),
        "start_time_utc": start_utc,
        "start_freq_ghz": _num("Start Frequency(GHz)"),
        "stop_freq_ghz": _num("Stop Frequency(GHz)"),
        "resolution_mhz": resolution_mhz,
        "time_constant_ms": time_constant_ms,
        "n_scans": _num("Number of Scans"),
        "resolution": f"{resolution_mhz} MHz" if resolution_mhz is not None else None,
        "time_constant": f"{time_constant_ms} ms" if time_constant_ms is not None else None,
        "note": " ".join(note_lines) if note_lines else "",
    }


# --- fridge logs ------------------------------------------------------------

def load_fridge_temps(name_or_path, value_id: str = "4K_TEMPERATURE") -> pd.DataFrame:
    """Load a dilution-fridge temperature log, filtered to *value_id*.

    Returns a DataFrame with tz-aware UTC ``time`` and numeric ``T`` columns,
    sorted by time.
    """
    path = config.fridge_path(name_or_path)
    tdf = pd.read_csv(path)
    tdf = tdf[tdf["valueId"] == value_id].copy()
    tdf["time"] = pd.to_datetime(tdf["datetime"], utc=True)
    tdf = tdf.rename(columns={"value": "T"})
    tdf = tdf.sort_values("time").reset_index(drop=True)
    return tdf[["time", "T"]]


# --- processed single-scan files (bench-test workflow) ----------------------

def load_scan_data(date: str, time: str, *, verbose: bool = False) -> pd.DataFrame:
    """Load a processed ``<TIME> Scan Data.csv`` (6-line header block)."""
    filepath = config.scan_path(date, time, kind="Data")
    df = pd.read_csv(filepath, delimiter=",", skiprows=6)
    if verbose:
        with open(filepath, "r") as fh:
            for i, row in enumerate(csv.reader(fh)):
                if i >= 6:
                    break
                print(row)
        print()
    return df


def load_scan_data_many(date_time_list, *, verbose: bool = False) -> list[pd.DataFrame]:
    """Load several processed scan files; see :func:`load_scan_data`."""
    return [load_scan_data(date, time, verbose=verbose) for date, time in map(list, date_time_list)]


# Column accessors for processed Scan Data files (columns are positional).
def get_freq(df):
    """Frequency column [GHz]."""
    return df[df.columns[0]]


def get_volt(df):
    """Average Voltage column [arb]."""
    return df[df.columns[2]]


def get_pow(df):
    """Average Power column [arb]."""
    return df[df.columns[3]]


def get_smooth(df):
    """Smoothed Average Power column [arb]."""
    return df[df.columns[4]]


def get_bkd(df):
    """Background Average Power column [arb]."""
    return df[df.columns[6]]


def smooth_bkd(df):
    """Smoothed Background Average Power column [arb]."""
    return df[df.columns[7]]


def get_norm(df):
    """Normalized Average Power column [arb]."""
    return df[df.columns[9]]


def get_norm_smooth(df):
    """Normalized Smoothed Average Power column [arb]."""
    return df[df.columns[10]]
