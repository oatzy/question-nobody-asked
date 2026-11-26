# Earbud EQ matching

New earbuds sounded "far away" compared to the old ones. Can you measure both sets
with a laptop mic and work out Spotify equaliser settings (±10 dB at 60, 230, 910,
4k and 14k Hz) that make the new ones sound like the old?

## Method

1. Play pink noise from the phone through each set, holding the bud against the
   laptop mic. Keep the phone volume and placement the same, and do 3 takes per set:
   ```
   ffmpeg -f pulse -i default -t 30 -ac 1 old1.wav
   ```
2. Run:
   ```
   python3 eqmatch.py --old old*.wav --new new*.wav
   ```

The laptop mic isn't flat, but both sets go through the same mic, so its colouring
cancels when you subtract one spectrum from the other. What's left is the difference
between the earbuds.

`eqmatch.py` (requires numpy and ffmpeg):
- Averages each recording's power spectrum, ignoring silent frames and glitches such
  as the mic's start-up pop.
- Measures power in 1/3-octave bands every 1/6 octave from 35 Hz to 16 kHz, so pink
  noise through a flat earbud reads flat.
- Takes old minus new: what to add to the new buds to sound like the old.
- Fits Spotify's 5 bands to that curve with least squares. A free volume offset is
  included, since overall loudness isn't the EQ's job.
- Prints a text plot of the target against the fitted EQ, plus the slider values.
- With `--plot out.png` (requires matplotlib), also saves a plot of each set's
  measured spectrum, and of old minus new against the fitted EQ.

`python3 eqmatch.py --selftest` checks that the fit recovers known gains.

### Assumptions

- Spotify doesn't publish its filter shapes, so the bands are modelled as standard
  (RBJ) peaking filters with Q = 0.9. Change it with `--q`.
- A bud held in open air against a mic loses a lot of bass compared to one sealed in
  an ear canal. Bass results are a hint, not a measurement.

## Results

The takes were consistent: within about 1 dB of each other, except one old take
around 14 kHz (5 dB).

Old relative to new:

| Frequency | Old vs new |
|---|---|
| Below 300 Hz | about +1.3 dB |
| ~1 kHz | about −2 dB |
| ~5.5 kHz | about −10 dB |
| ~10 kHz | about +11 dB |

![Old minus new, and the closest Spotify EQ](difference.png)

The recordings were deleted before `--plot` was added, so this was redrawn from the
printed results. There's no plot of each set's own spectrum.

Only the 5–10 kHz difference is large: by this measurement the new buds have a
strong peak at 5.5 kHz and lack the old ones' "air" at 10 kHz. The peak and the dip
are less than an octave apart, between the 4k and 14k bands, so Spotify's 5 bands
can't match them closely.

Suggested settings (2.5 dB rms error after EQ):

| 60 | 230 | 910 | 4k | 14k |
|---|---|---|---|---|
| −2 | −2 | −5 | −10 | +3 |

The −10 at 4k is the fit trying to pull 5.5 kHz down. It also cuts 2.5–4 kHz, where
the two sets matched.

## Unresolved

By ear, these settings with the signs flipped (+10 at 4k, −3 at 14k, and so on)
sounded richer. The code's sign was checked on a synthetic test (a 6 dB cut at 4k
on the "new" recording gave +6 at 4k), so either:

- the old and new recordings were labelled the wrong way round, or
- the flipped settings are simply preferred, even though they move the new buds
  further from the old.

To tell which, compare the old buds with no EQ against the new buds with the flipped
settings. If they sound alike, the recordings were swapped.

The 5–10 kHz features could also partly come from how each bud sits against the mic,
rather than how it sounds in an ear. The takes all used the same placement, so
their consistency doesn't rule this out.
