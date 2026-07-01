"""Compute layer: chunk-averaging, temperature assignment, and band statistics.

Everything here is plotting-free so results can be reused across static plots,
animations, and further analysis.  Functions are *quantity-aware*: they operate
on either the ``'power'`` or ``'voltage'`` sweeps carried by the result dict.
"""

from __future__ import annotations

import datetime as _dt
import re

import numpy as np
import pandas as pd
from scipy.ndimage import gaussian_filter1d

from . import config, io

QUANTITIES = ("power", "voltage")


# --- time coercion ----------------------------------------------------------

def _coerce_utc(t) -> pd.Timestamp | None:
    """Coerce a time to a UTC pandas Timestamp.

    * ``None`` -> ``None``.
    * tz-aware datetime / ISO string with 'Z' or offset -> converted to UTC.
    * naive datetime / string -> interpreted as acquisition-PC local (Pacific).
    """
    if t is None:
        return None
    if isinstance(t, _dt.datetime):
        if t.tzinfo is not None:
            return pd.Timestamp(t).tz_convert("UTC")
        return pd.Timestamp(config.to_utc(t))
    s = str(t).strip()
    # UTC if it ends with 'Z' or a +HH:MM / -HH:MM offset (after the date part).
    has_tz = s.endswith("Z") or bool(re.search(r"[+-]\d{2}:?\d{2}$", s[10:]))
    if has_tz:
        return pd.Timestamp(pd.to_datetime(s, utc=True))
    # Naive string: treat as acquisition-PC local (Pacific) time.
    naive = pd.to_datetime(s).to_pydatetime()
    return pd.Timestamp(config.to_utc(naive))


# --- chunking + temperature assignment --------------------------------------

def chunk_average_scans(scans, chunk_size, drop_remainder=True):
    """Average consecutive sweeps into chunks.

    Returns ``(averaged (n_points, n_chunks), chunk_indices)`` where each entry
    of ``chunk_indices`` is the ``(start, end)`` inclusive sweep-index range.
    """
    n_points, n_scans = scans.shape
    n_full = n_scans // chunk_size

    chunks, chunk_indices = [], []
    for i in range(n_full):
        s, e = i * chunk_size, (i + 1) * chunk_size
        chunks.append(scans[:, s:e].mean(axis=1))
        chunk_indices.append((s, e - 1))

    if not drop_remainder and n_scans % chunk_size != 0:
        s, e = n_full * chunk_size, n_scans
        chunks.append(scans[:, s:e].mean(axis=1))
        chunk_indices.append((s, e - 1))

    return np.column_stack(chunks), chunk_indices


def assign_temperatures(chunk_indices, scan_start_time, sweep_duration_s, fridge_df,
                        scan_end_time=None, n_sweeps_total=None):
    """Map each chunk to a fridge temperature via time interpolation.

    If ``scan_end_time`` is given, per-sweep timing is linearly interpolated
    between start and end across ``n_sweeps_total`` sweeps (overriding
    ``sweep_duration_s``); otherwise the nominal ``sweep_duration_s`` is used.

    Times must already be UTC (use :func:`_coerce_utc`).
    """
    scan_start_time = pd.Timestamp(scan_start_time)
    # Work in float seconds-since-epoch so we're independent of the datetime64
    # resolution (pandas >= 3.0 may store us/ns; Series.astype('int64') and
    # Timestamp.value can then disagree by 1000x). See regression note below.
    _epoch = pd.Timestamp("1970-01-01", tz="UTC")
    fridge_sec = (fridge_df["time"] - _epoch).dt.total_seconds().to_numpy()
    fridge_T = fridge_df["T"].to_numpy()

    if scan_end_time is not None:
        if n_sweeps_total is None:
            raise ValueError("Provide n_sweeps_total when using scan_end_time.")
        scan_end_time = pd.Timestamp(scan_end_time)
        total_seconds = (scan_end_time - scan_start_time).total_seconds()
        effective_sweep_s = total_seconds / n_sweeps_total
    else:
        effective_sweep_s = sweep_duration_s

    temps, chunk_times = [], []
    for (s, e) in chunk_indices:
        midpoint_idx = (s + e) / 2.0
        midpoint_time = scan_start_time + pd.Timedelta(seconds=midpoint_idx * effective_sweep_s)
        chunk_times.append(midpoint_time)
        mid_sec = (midpoint_time - _epoch).total_seconds()
        T = np.interp(mid_sec, fridge_sec, fridge_T)
        temps.append(float(T))

    return temps, chunk_times


# --- the core builder -------------------------------------------------------

def build_temperature_series(date, time, chunk_size, *,
                             temp_file,
                             start_time=None,
                             end_time=None,
                             sweep_duration_s=110.0,
                             value_id="4K_TEMPERATURE",
                             drop_remainder=True,
                             distance=None,
                             smoothing_val=2,
                             verbose=True):
    """Load a raw scan, chunk-average *both* signals, and assign temperatures.

    Metadata (resolution, time constant, start time) is auto-loaded from the
    scan notes; ``start_time`` / ``end_time`` overrides win.  A naive override is
    interpreted as acquisition-PC local (Pacific) time; an ISO string with 'Z'
    or an offset is taken as UTC.

    Returns a dict carrying both ``avg_power`` and ``avg_voltage`` so a single
    build serves either quantity without reloading.
    """
    raw = io.load_raw_sweeps(date, time, verbose=verbose)
    notes = io.parse_scan_notes(date, time)

    freq_req = raw["freq_requested"]
    freq_actual = raw["freq_actual"]
    power = raw["signals"]["power"]
    voltage = raw["signals"]["voltage"]
    n_sweeps = power.shape[1]

    avg_power, chunk_indices = chunk_average_scans(power, chunk_size, drop_remainder=drop_remainder)
    avg_voltage, _ = chunk_average_scans(voltage, chunk_size, drop_remainder=drop_remainder)
    if freq_actual.size:
        avg_freq, _ = chunk_average_scans(freq_actual, chunk_size, drop_remainder=drop_remainder)
    else:
        avg_freq = None

    # Resolve timing.
    start_utc = _coerce_utc(start_time) if start_time is not None else notes["start_time_utc"]
    if start_utc is None:
        raise ValueError(
            "No start time available: scan notes lacked a Date field and no "
            "start_time override was provided."
        )
    start_utc = pd.Timestamp(start_utc)
    end_utc = _coerce_utc(end_time)

    fridge_df = io.load_fridge_temps(temp_file, value_id=value_id)
    temps, chunk_times = assign_temperatures(
        chunk_indices, start_utc, sweep_duration_s, fridge_df,
        scan_end_time=end_utc, n_sweeps_total=n_sweeps,
    )

    meta = {
        "date": date,
        "time": time,
        "resolution": notes["resolution"],
        "time_constant": notes["time_constant"],
        "distance": distance,
        "smoothing_val": smoothing_val,
        "value_id": value_id,
        "n_sweeps": n_sweeps,
        "chunk_size": chunk_size,
        "start_time_utc": start_utc,
        "end_time_utc": end_utc,
        "note": notes["note"],
    }

    return {
        "freq_requested": freq_req,
        "freq_actual": avg_freq,
        "avg_power": avg_power,
        "avg_voltage": avg_voltage,
        "temps": temps,
        "chunk_times": chunk_times,
        "chunk_indices": chunk_indices,
        "labels": raw["labels"],
        "meta": meta,
    }


def series_signal(result, quantity="power"):
    """Return the averaged matrix for *quantity* from a result dict."""
    if quantity not in QUANTITIES:
        raise ValueError(f"quantity must be one of {QUANTITIES}, got {quantity!r}")
    return result[f"avg_{quantity}"]


# --- band statistics --------------------------------------------------------

_STAT_FUNCS = {
    "mean": np.nanmean,
    "max": np.nanmax,
    "min": np.nanmin,
    "median": np.nanmedian,
    "std": lambda v: np.nanstd(v, ddof=1) if v.size > 1 else 0.0,
}


def band_stat_vs_temperature(result, freq_band=(1000, 1100), statistic="mean", *,
                             quantity="power", use_actual_freq=False):
    """Per-chunk statistic of a signal within a frequency band, vs. temperature.

    Parameters
    ----------
    statistic : {'mean','max','min','median','std'}
    quantity  : {'power','voltage'}

    Returns a dict (sorted by temperature) with ``temps``, ``value``, ``spread``
    (in-band std), ``n_points``, and -- for ``statistic='max'`` -- ``peak_freq``.
    """
    if statistic not in _STAT_FUNCS:
        raise ValueError(f"statistic must be one of {list(_STAT_FUNCS)}")
    fn = _STAT_FUNCS[statistic]

    avg = series_signal(result, quantity)
    temps = np.asarray(result["temps"])
    freq_req = result["freq_requested"]
    avg_freq = result.get("freq_actual", None)

    f_lo, f_hi = freq_band
    n_chunks = avg.shape[1]

    values = np.empty(n_chunks)
    spreads = np.empty(n_chunks)
    n_pts = np.empty(n_chunks, dtype=int)
    peak_freqs = np.empty(n_chunks)

    for i in range(n_chunks):
        x = avg_freq[:, i] if (use_actual_freq and avg_freq is not None and avg_freq.size) else freq_req
        mask = (x >= f_lo) & (x <= f_hi)
        band_vals = avg[mask, i]
        band_freqs = x[mask]
        finite = np.isfinite(band_vals)
        band_vals, band_freqs = band_vals[finite], band_freqs[finite]

        if band_vals.size == 0:
            values[i] = spreads[i] = peak_freqs[i] = np.nan
            n_pts[i] = 0
            continue

        values[i] = fn(band_vals)
        spreads[i] = np.nanstd(band_vals, ddof=1) if band_vals.size > 1 else 0.0
        n_pts[i] = band_vals.size
        peak_freqs[i] = band_freqs[np.nanargmax(band_vals)]

    order = np.argsort(temps)
    out = {
        "temps": temps[order],
        "value": values[order],
        "spread": spreads[order],
        "n_points": n_pts[order],
    }
    if statistic == "max":
        out["peak_freq"] = peak_freqs[order]
    return out


def coefficient_of_variation(result, freq_band=(1000, 1200), *, quantity="power"):
    """In-band std/mean vs. temperature (both aligned, sorted by temperature)."""
    mean_out = band_stat_vs_temperature(result, freq_band, "mean", quantity=quantity)
    std_out = band_stat_vs_temperature(result, freq_band, "std", quantity=quantity)
    cv = std_out["value"] / mean_out["value"]
    return {"temps": mean_out["temps"], "cv": cv,
            "mean": mean_out["value"], "std": std_out["value"]}


# --- single-scan smoothing / fitting helpers --------------------------------

def gauss_smooth(val, df):
    """Gaussian-smoothed Average Power column of a processed scan DataFrame."""
    return gaussian_filter1d(io.get_pow(df).to_numpy(dtype=float), sigma=val)


def gauss_bkd(val, df):
    """Gaussian-smoothed Background Average Power column."""
    return gaussian_filter1d(io.get_bkd(df).to_numpy(dtype=float), sigma=val)


def gaussian(x, peak, center, fwhm):
    """Gaussian parameterized by FWHM."""
    return peak * np.e ** ((-4 * np.log(2) * (x - center) ** 2) / fwhm ** 2)


def erf(peak, fwhm):
    """Integral (area) of the FWHM-parameterized :func:`gaussian`."""
    return (np.sqrt(np.pi) * peak * fwhm) / (2 * np.sqrt(np.log(2)))
