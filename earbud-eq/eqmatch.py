#!/usr/bin/env python3
"""Suggest Spotify EQ settings that make NEW earbuds sound like OLD ones.

Record pink noise played through each set (same mic, position, phone volume):
    ffmpeg -f pulse -i default -t 30 -ac 1 old1.wav
Then:
    python3 eqmatch.py --old old*.wav --new new*.wav
"""
import argparse, subprocess, sys
import numpy as np

FS = 48000
BANDS = [60, 230, 910, 4000, 14000]  # Spotify's slider centres
# shortcut: Spotify doesn't publish its filter shape; assumes RBJ peaking filters with Q=0.9. Tweak --q if results sound off.
LIMIT = 10
CENTRES = 1000 * 2 ** np.arange(-4.83, 4.01, 1 / 6)  # 1/6-octave grid, ~35 Hz .. 16 kHz


def load(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(FS), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).astype(float)


def spectrum_db(x, n=8192):
    """1/3-octave band power in dB on CENTRES (pink noise reads flat), ignoring silence and glitches."""
    win = np.hanning(n)
    frames = np.array([x[i:i + n] * win for i in range(0, len(x) - n, n // 2)])
    if len(frames) < 4:
        sys.exit("recording too short")
    energy = (frames ** 2).sum(1)
    med = np.median(energy)
    frames = frames[(energy > med / 10) & (energy < med * 10)]  # drop silence and glitches (mic start-up pop, bumps)
    p = (np.abs(np.fft.rfft(frames, axis=1)) ** 2).mean(0)
    f = np.fft.rfftfreq(n, 1 / FS)
    return np.array([10 * np.log10(p[(f >= c * 2 ** (-1 / 6)) & (f < c * 2 ** (1/6))].sum() + 1e-20) for c in CENTRES])


def peaking_db(f, f0, gain_db, q):
    """Magnitude response (dB) of an RBJ peaking biquad."""
    A, w0 = 10 ** (gain_db / 40), 2 * np.pi * f0 / FS
    alpha = np.sin(w0) / (2 * q)
    b = [1 + alpha * A, -2 * np.cos(w0), 1 - alpha * A]
    a = [1 + alpha / A, -2 * np.cos(w0), 1 - alpha / A]
    z = np.exp(-1j * 2 * np.pi * f / FS)
    h = (b[0] + b[1] * z + b[2] * z ** 2) / (a[0] + a[1] * z + a[2] * z ** 2)
    return 20 * np.log10(np.abs(h))


def eq_db(gains, q):
    return sum(peaking_db(CENTRES, f0, g, q) for f0, g in zip(BANDS, gains))


def fit(target, q, ridge=1e-3, iters=10):
    """Gains (+ a free volume offset) best matching target, clamped to +/-LIMIT.
    Gauss-Newton: the response in dB is only roughly linear in gain, so refine a few times."""
    eps = 0.1
    gains = np.zeros(5)
    for _ in range(iters):
        base = eq_db(gains, q)
        J = np.array([(eq_db(gains + eps * np.eye(5)[i], q) - base) / eps for i in range(5)]).T
        A = np.column_stack([J, np.ones(len(CENTRES))])
        # small ridge on gain steps only: the 14k band barely overlaps the measured range
        A_reg = np.vstack([A, np.sqrt(ridge) * np.eye(6)[:5]])
        step = np.linalg.lstsq(A_reg, np.concatenate([target - base, np.zeros(5)]), rcond=None)[0][:5]
        gains = np.clip(gains + step, -LIMIT, LIMIT)
    return gains


def selftest(q):
    true = np.array([3, -2, 0, 5, -4])
    got = fit(eq_db(true, q) + 7.0, q)  # +7 dB = arbitrary volume difference
    assert np.allclose(got, true, atol=0.5), got
    print("selftest ok:", np.round(got, 1))


def plot(path, target, eq, old=None, new=None):
    """Save a PNG: each set's spectrum (if given) above old-minus-new vs the fitted EQ."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ink, muted, grid = "#191919", "#666666", "#e5e5e5"
    plt.rcParams.update({"axes.edgecolor": muted, "axes.labelcolor": ink, "xtick.color": muted,
                         "ytick.color": muted, "font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
    panels = [("old", "new")] if old is not None else []
    fig, axes = plt.subplots(len(panels) + 1, 1, figsize=(9, 4 + 3.5 * len(panels)), sharex=True, squeeze=False)
    axes = axes[:, 0]

    def style(ax, title):
        ax.set_xscale("log")
        ax.set_xlim(CENTRES[0], CENTRES[-1])
        ax.grid(True, which="major", color=grid, lw=0.8)
        ax.axhline(0, color=muted, lw=0.8)
        for f0 in BANDS:  # Spotify slider positions
            ax.axvline(f0, color="#b0b0b0", lw=1, ls=":")
        ax.set_ylabel("dB")
        ax.set_title(title, loc="left", color=ink, fontsize=11)

    def line(ax, y, colour, label, **kw):
        ax.plot(CENTRES, y, color=colour, lw=2, label=label, **kw)

    if panels:  # level-matched; both include the laptop mic's own colouring
        ax = axes[0]
        style(ax, "Measured spectrum of each set (includes laptop mic colouring)")
        line(ax, old - old.mean(), "#257de0", "old")
        line(ax, new - new.mean(), "#f47230", "new")
        ax.legend(frameon=False, loc="lower right", bbox_to_anchor=(1, 1), ncol=2)

    ax = axes[-1]
    style(ax, "Old minus new, and the closest Spotify EQ")
    line(ax, target, ink, "old − new")
    line(ax, eq, "#00b894", "EQ fit", ls="--")
    ax.legend(frameon=False, loc="lower right", bbox_to_anchor=(1, 1), ncol=2)
    ax.set_xticks(BANDS + [35, 100, 10000])
    ax.set_xticklabels(["60", "230", "910", "4k", "14k", "35", "100", "10k"])
    ax.set_xlabel("Frequency (Hz); dotted lines = Spotify bands")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    print(f"plot saved to {path}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--old", nargs="+", help="recordings through the old earbuds")
    ap.add_argument("--new", nargs="+", help="recordings through the new earbuds")
    ap.add_argument("--q", type=float, default=0.9, help="assumed EQ band Q (default 0.9)")
    ap.add_argument("--plot", metavar="PNG", help="also save a plot (requires matplotlib)")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        return selftest(args.q)
    if not (args.old and args.new):
        ap.error("need --old and --new")

    old = np.array([spectrum_db(load(p)) for p in args.old])
    new = np.array([spectrum_db(load(p)) for p in args.new])
    for name, s in (("old", old), ("new", new)):
        if len(s) > 1:  # level-matched spread between takes = how repeatable your placement is
            s = s - s.mean(1, keepdims=True)
            print(f"{name}: take-to-take spread up to {np.ptp(s, 0).max():.1f} dB")

    target = old.mean(0) - new.mean(0)  # what to add to NEW to sound like OLD
    target -= target.mean()
    gains = np.round(fit(target, args.q)) + 0.0  # +0.0 turns -0 into 0
    result = eq_db(gains, args.q)
    offset = np.mean(target - result)

    print("\n    Hz   target   EQ   (each # = 1 dB; T=target, E=EQ)")
    for c, t, e in zip(CENTRES, target, result + offset):
        row = [" "] * 41
        row[20] = "|"
        for ch, v in (("T", t), ("E", e)):
            row[int(np.clip(round(v) + 20, 0, 40))] = ch
        print(f"{c:7.0f} {t:+6.1f} {e:+6.1f}  {''.join(row)}")
    print(f"\nrms error after EQ: {np.sqrt(np.mean((target - result - offset) ** 2)):.1f} dB")
    print("\nSpotify EQ:")
    for f0, g in zip(BANDS, gains):
        print(f"  {f0 if f0 < 1000 else str(f0 // 1000) + 'k':>4} Hz: {g:+.0f} dB")
    if args.plot:
        plot(args.plot, target, result + offset, old.mean(0), new.mean(0))


if __name__ == "__main__":
    main()
