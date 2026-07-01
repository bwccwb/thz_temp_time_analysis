"""Plotting and animation -- thin, quantity-aware wrappers over :mod:`series`.

Every temperature-domain plotter accepts ``quantity='power'`` or
``'voltage'``.  Because voltage is signed, ``log_y`` defaults to ``True`` for
power and ``False`` for voltage; an explicit ``log_y`` argument always wins.
"""

from __future__ import annotations

import numpy as np
import matplotlib.pyplot as plt
import matplotlib.animation as animation
from scipy.ndimage import gaussian_filter1d

from . import io
from .series import series_signal

plt.rcParams["font.family"] = "serif"

# Pretty axis words per quantity.
_QWORD = {"power": "Power", "voltage": "Voltage"}


def _default_log_y(quantity: str, log_y):
    if log_y is not None:
        return log_y
    return quantity == "power"


def _smoothing(meta, smoothing_val):
    if smoothing_val is not None:
        return smoothing_val
    return (meta or {}).get("smoothing_val", 2)


def _title_bits(meta, extra=None):
    meta = meta or {}
    bits = []
    if meta.get("resolution"):
        bits.append(f"Resolution {meta['resolution']}")
    if meta.get("time_constant"):
        bits.append(f"Time Constant {meta['time_constant']}")
    sm = meta.get("smoothing_val")
    if sm is not None:
        bits.append(f"{sm}σ Smoothing")
    if meta.get("distance"):
        bits.append(f"{meta['distance']} Distance")
    if extra:
        bits.extend(extra)
    return bits


def plot_water(ax=None):
    """Overlay water-vapor THz absorption lines on *ax* (or current axes)."""
    target = ax if ax is not None else plt
    strong = [556.936, 752.033, 1097.364, 1113.342, 1162.911, 1207.638, 1228.788]
    weak = [1410.618, 1602.219, 1661.007, 1669.904, 1716.769,
            1794.788, 1797.158, 1867.748, 1919.359]
    target.axvline(strong[0], color="red", lw=3, ls="dotted", label="water vapor")
    for f in strong[1:]:
        target.axvline(f, color="red", lw=3, ls="dotted")
    for f in weak:
        target.axvline(f, color="grey", lw=0.5, ls="dotted")


# --- temperature-domain static plot -----------------------------------------

def plot_temperature_series(result, *, quantity="power", smoothing_val=None,
                            cmap_name="plasma", xlim=(100, 1200), log_y=None,
                            use_actual_freq=False, plot_water_fn=None, show=True):
    """Overlay temperature-colored transmission curves for *quantity*."""
    meta = result.get("meta", {})
    log_y = _default_log_y(quantity, log_y)
    sig = series_signal(result, quantity)
    temps = np.asarray(result["temps"])
    freq_req = result["freq_requested"]
    avg_freq = result.get("freq_actual", None)
    sigma = _smoothing(meta, smoothing_val)
    word = _QWORD[quantity]

    norm = plt.Normalize(vmin=temps.min(), vmax=temps.max())
    cmap = plt.get_cmap(cmap_name)

    fig, ax = plt.subplots(figsize=(9, 7))
    for i, T in enumerate(temps):
        y = gaussian_filter1d(sig[:, i], sigma=sigma)
        x = avg_freq[:, i] if (use_actual_freq and avg_freq is not None) else freq_req
        ax.plot(x, y, color=cmap(norm(T)), lw=1)

    ax.set_xlim(*xlim)
    ax.set_xlabel("Frequency (GHz)")
    ax.set_ylabel(f"Smoothed Average {word} (arb)")
    if log_y:
        ax.set_yscale("log")

    plt.suptitle(f"            {word} vs. Temperature", fontweight="bold")
    plt.title(", ".join(_title_bits({**meta, "smoothing_val": sigma},
                                    [f"Chunk size {meta.get('chunk_size', '?')} sweeps"])),
              size=10)

    if plot_water_fn is not None:
        plot_water_fn(ax)

    sm = plt.cm.ScalarMappable(cmap=cmap, norm=norm)
    sm.set_array([])
    cbar = fig.colorbar(sm, ax=ax, pad=0.02)
    cbar.set_label(f"Temperature (K)  [{meta.get('value_id', '')}]")

    plt.grid(True)
    plt.tight_layout()
    if show:
        plt.show()
    return fig, ax


# --- temperature-domain animation -------------------------------------------

def animate_temperature_series(result, *, quantity="power", smoothing_val=None,
                               save_path="transmission.gif", fps=10,
                               xlim=(100, 1200), ylim=None, log_y=None,
                               cmap_name="plasma", trail_length=0,
                               show_colorbar=True, plot_water_fn=None,
                               use_actual_freq=False):
    """Animate the temperature-colored curves for *quantity* to GIF/MP4."""
    meta = result.get("meta", {})
    log_y = _default_log_y(quantity, log_y)
    sig = series_signal(result, quantity)
    temps = np.asarray(result["temps"])
    freq_req = result["freq_requested"]
    avg_freq = result.get("freq_actual", None)
    sigma = _smoothing(meta, smoothing_val)
    word = _QWORD[quantity]

    n_frames = sig.shape[1]
    smoothed = np.column_stack([gaussian_filter1d(sig[:, i], sigma=sigma)
                               for i in range(n_frames)])

    # Auto y-limits from all data within xlim.
    if ylim is None:
        x_for_mask = avg_freq[:, 0] if (use_actual_freq and avg_freq is not None
                                        and avg_freq.size) else freq_req
        mask = (x_for_mask >= xlim[0]) & (x_for_mask <= xlim[1])
        vals = smoothed[mask, :]
        if log_y:
            vals = vals[vals > 0]          # only meaningful for positive (power) data
        ymin, ymax = np.nanmin(vals), np.nanmax(vals)
        pad = 0.15
        if log_y:
            ylim = (ymin / (1 + pad), ymax * (1 + pad))
        else:
            span = ymax - ymin
            ylim = (ymin - pad * span, ymax + pad * span)

    norm = plt.Normalize(vmin=temps.min(), vmax=temps.max())
    cmap = plt.get_cmap(cmap_name)

    fig, ax = plt.subplots(figsize=(9, 7))
    ax.set_xlim(*xlim)
    ax.set_ylim(*ylim)
    if log_y:
        ax.set_yscale("log")
    ax.set_xlabel("Frequency (GHz)")
    ax.set_ylabel(f"Smoothed Average {word} (arb)")
    ax.grid(True)

    plt.suptitle(f"            {word} vs. Temperature", fontweight="bold")
    ax.set_title(", ".join(_title_bits({**meta, "smoothing_val": sigma})), size=10)

    if plot_water_fn is not None:
        plot_water_fn(ax)

    trail_lines = [ax.plot([], [], lw=1, alpha=0.0)[0] for _ in range(trail_length)]
    main_line, = ax.plot([], [], lw=2)

    temp_text = ax.text(0.98, 0.95, "", transform=ax.transAxes, ha="right", va="top",
                        fontsize=14, fontweight="bold",
                        bbox=dict(boxstyle="round,pad=0.4", facecolor="white",
                                  edgecolor="gray", alpha=0.85))

    marker_line = None
    if show_colorbar:
        sm = plt.cm.ScalarMappable(cmap=cmap, norm=norm)
        sm.set_array([])
        cbar = fig.colorbar(sm, ax=ax, pad=0.02)
        cbar.set_label(f"Temperature (K)  [{meta.get('value_id', '')}]")
        marker_line = cbar.ax.axhline(temps[0], color="black", lw=2)

    plt.tight_layout()

    def get_x(i):
        if use_actual_freq and avg_freq is not None and avg_freq.size:
            return avg_freq[:, i]
        return freq_req

    def init():
        main_line.set_data([], [])
        for line in trail_lines:
            line.set_data([], [])
            line.set_alpha(0.0)
        temp_text.set_text("")
        artists = [main_line, temp_text] + trail_lines
        if marker_line is not None:
            artists.append(marker_line)
        return artists

    def update(frame):
        for k, line in enumerate(trail_lines):
            trail_idx = frame - (trail_length - k)
            if 0 <= trail_idx < frame:
                line.set_data(get_x(trail_idx), smoothed[:, trail_idx])
                age = (trail_length - k) / trail_length
                line.set_alpha(0.15 + 0.35 * (1 - age))
                line.set_color(cmap(norm(temps[trail_idx])))
            else:
                line.set_data([], [])
                line.set_alpha(0.0)

        main_line.set_data(get_x(frame), smoothed[:, frame])
        main_line.set_color(cmap(norm(temps[frame])))
        temp_text.set_text(f"T = {temps[frame]:.2f} K")
        if marker_line is not None:
            marker_line.set_ydata([temps[frame], temps[frame]])

        artists = [main_line, temp_text] + trail_lines
        if marker_line is not None:
            artists.append(marker_line)
        return artists

    anim = animation.FuncAnimation(fig, update, frames=n_frames, init_func=init,
                                   blit=False, interval=1000 / fps)

    lp = save_path.lower()
    if lp.endswith(".gif"):
        try:
            anim.save(save_path, writer=animation.PillowWriter(fps=fps))
        except Exception as e:
            print(f"PillowWriter failed ({e}); trying ImageMagick...")
            anim.save(save_path, writer="imagemagick", fps=fps)
    elif lp.endswith(".mp4"):
        anim.save(save_path, writer=animation.FFMpegWriter(fps=fps, bitrate=2000))
    else:
        raise ValueError("save_path should end with .gif or .mp4")

    print(f"Saved animation to: {save_path}")
    plt.close(fig)
    return anim


# --- band-statistic-vs-temperature plot -------------------------------------

def plot_band_stat_vs_temperature(result, freq_band=(1000, 1100), statistic="mean", *,
                                  quantity="power", min_temp=None, use_actual_freq=False,
                                  log_y=None, show_errorbars=True, show_peak_freq=False,
                                  color="C0", marker="o", ax=None, show=True):
    """Plot a per-chunk band statistic vs. temperature (see series.band_stat)."""
    from .series import band_stat_vs_temperature

    meta = result.get("meta", {})
    log_y = _default_log_y(quantity, log_y)
    word = _QWORD[quantity]
    stats = band_stat_vs_temperature(result, freq_band, statistic,
                                     quantity=quantity, use_actual_freq=use_actual_freq)

    T = stats["temps"]
    val = stats["value"]
    spread = stats["spread"]
    peak = stats.get("peak_freq")
    n_band = int(stats["n_points"][0]) if stats["n_points"].size else 0

    # Plot-only temperature filter.
    if min_temp is not None:
        pmask = T > min_temp
    else:
        pmask = np.ones(T.shape, dtype=bool)

    f_lo, f_hi = freq_band
    stat_word = {"mean": "Mean", "max": "Peak", "min": "Min",
                 "median": "Median", "std": "Std"}[statistic]
    label = f"{stat_word} in {f_lo}–{f_hi} GHz"

    created_fig = ax is None
    show_peak_panel = show_peak_freq and statistic == "max" and created_fig
    if created_fig:
        if show_peak_panel:
            fig, (ax, ax_pf) = plt.subplots(2, 1, figsize=(8, 8), sharex=True,
                                            gridspec_kw={"height_ratios": [3, 1]})
        else:
            fig, ax = plt.subplots(figsize=(8, 6))

    if show_errorbars and statistic in ("mean", "median"):
        ax.errorbar(T[pmask], val[pmask], yerr=spread[pmask], fmt=marker + "-",
                    color=color, lw=1.2, ms=5, capsize=3, elinewidth=0.8,
                    alpha=0.9, label=label)
    else:
        ax.plot(T[pmask], val[pmask], marker=marker, linestyle="None",
                color=color, lw=1.2, ms=5, label=label)

    ax.set_ylabel(f"{stat_word} {word} (arb)")
    if log_y:
        ax.set_yscale("log")
    ax.grid(True, which="both", alpha=0.4)
    ax.legend()
    if not show_peak_panel:
        ax.set_xlabel(f"Temperature (K)  [{meta.get('value_id', '')}]")

    if show_peak_panel and peak is not None:
        ax_pf.plot(T[pmask], peak[pmask], marker="s", linestyle="-",
                   color="C3", lw=1, ms=4)
        ax_pf.set_ylabel("Peak freq (GHz)")
        ax_pf.set_xlabel(f"Temperature (K)  [{meta.get('value_id', '')}]")
        ax_pf.grid(True, alpha=0.4)
        ax_pf.set_ylim(f_lo, f_hi)

    if created_fig:
        plt.suptitle(f"     {stat_word} {word} vs. Temperature", fontweight="bold")
        ax.set_title(", ".join(_title_bits(meta, [f"Band {f_lo}–{f_hi} GHz ({n_band} pts)"])),
                     size=10)
        plt.tight_layout()
        if show:
            plt.show()
    return stats


# --- single-scan bench-test plotters ----------------------------------------

def plot_all(dfs, res, stp, d, date, scan, smooth=2):
    """Three-panel voltage / power / smoothed-power for each processed scan."""
    from .series import gauss_smooth
    for df, scan_count in zip(dfs, scan):
        fig, (ax1, ax2, ax3) = plt.subplots(3, figsize=(8, 12), sharex=True)
        ax1.plot(io.get_freq(df), io.get_volt(df), lw=1, color="red", label="Voltage")
        ax2.plot(io.get_freq(df), io.get_pow(df), lw=1, color="dodgerblue", label="Power")
        ax3.plot(io.get_freq(df), gauss_smooth(smooth, df), lw=1, color="deeppink",
                 label=f"{smooth}σ Smoothed Power")
        ax2.set_xlim(100, 1000)
        ax3.set_xlabel("Frequency (GHz)")
        ax1.set_ylabel("Average Voltage (arb)")
        ax2.set_ylabel("Average Power (arb)")
        ax3.set_ylabel("Average Smoothed Power (arb)")
        ax2.set_yscale("log")
        ax3.set_yscale("log")
        for a in (ax1, ax2, ax3):
            a.grid()
            a.legend(loc="upper right")
        fig.suptitle(f"      Cryomixer Bench Test: {date}", fontweight="bold")
        ax1.set_title(f"Resolution {res} MHz, Step Size {stp} ms, {d} cm Distance, "
                      f"#of Scans: {scan_count}", size=10)
        plt.tight_layout()
        plt.show()


def _plot_single(dfs, res, stp, d, date, scan, kind, smooth=None):
    for df, scan_count in zip(dfs, scan):
        fig, ax = plt.subplots()
        if kind == "volt":
            ax.plot(io.get_freq(df), io.get_volt(df), lw=1, label="Voltage")
            ax.set_ylabel("Average Voltage (arb)")
        elif kind == "pow":
            ax.plot(io.get_freq(df), io.get_pow(df), lw=1, label="Power")
            ax.set_ylabel("Average Power (arb)")
            ax.set_yscale("log")
        elif kind == "smooth":
            from .series import gauss_smooth
            ax.plot(io.get_freq(df), gauss_smooth(smooth, df), lw=1, label="Power")
            ax.set_ylabel("Average Power (arb)")
            ax.set_yscale("log")
        ax.set_xlim(100, 1000)
        ax.set_xlabel("Frequency (GHz)")
        fig.suptitle(f"      Cryomixer Bench Test: {date}", fontweight="bold")
        extra = f", Smooth {smooth}σ" if kind == "smooth" else ""
        plt.title(f"Resolution {res} MHz, Step Size {stp} ms, {d} cm Distance"
                  f"{extra}, #of Scans {scan_count}", size=10)
        plt.legend(loc="upper right")
        plt.tight_layout()
        plt.show()


def plot_volt(dfs, res, stp, d, date, scan):
    """Average voltage vs. frequency for each processed scan."""
    _plot_single(dfs, res, stp, d, date, scan, "volt")


def plot_pow(dfs, res, stp, d, date, scan):
    """Average power vs. frequency for each processed scan."""
    _plot_single(dfs, res, stp, d, date, scan, "pow")


def plot_smooth_pow(dfs, smooth, res, stp, d, date, scan):
    """Smoothed average power vs. frequency for each processed scan."""
    _plot_single(dfs, res, stp, d, date, scan, "smooth", smooth=smooth)
