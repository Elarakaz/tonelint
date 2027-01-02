"""Compare the pitch contour of each syllable with the tone it should carry."""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np

from .pitch import split_on_pauses, track

MIN_VOICED_FRAMES = 6
MIN_RUN = 4  # shorter voiced stretches are treated as noise
MAX_STEP = 4.0  # semitones between neighbouring frames
MAX_BREAK = 6.0  # the same while the voice is loud: registers can switch abruptly
LOUD = 0.25  # of the loudest frame
QUIET = 0.06  # of the loudest frame; quieter frames are ignored


@dataclass(frozen=True)
class Shape:
    """Pitch movement of one syllable. Sizes are in semitones, positions in 0-1."""

    fall: float  # from the highest point to the end
    rise: float  # from the lowest point to the end
    dip: float  # from the highest point before the lowest point down to it
    low_position: float
    high_position: float
    late_rise: float  # from the middle to the end
    late_range: float  # spread once the onset is over
    gap: int  # longest break in voicing, in 10 ms frames


@dataclass(frozen=True)
class Syllable:
    expected: int
    ok: bool | None  # None: not judged
    reason: str
    shape: Shape | None = None


@dataclass(frozen=True)
class Result:
    ok: bool | None  # None: nothing could be judged
    reason: str
    syllables: tuple[Syllable, ...] = ()

    def to_dict(self) -> dict:
        return asdict(self)


def _main_contour(f0: np.ndarray, rms: np.ndarray) -> tuple[np.ndarray, np.ndarray] | None:
    """Frames and semitones of the loudest voiced stretch and those connected to it.

    Two stretches connect when the step between them is plausible for the time in
    between. This keeps a third tone whole when its middle is creaky, and drops
    consonant noise that the tracker took for a pitch.
    """
    frames = np.flatnonzero((rms >= QUIET * rms.max()) & ~np.isnan(f0))
    if len(frames) < MIN_VOICED_FRAMES:
        return None
    pitch = 12 * np.log2(f0[frames] / 100)

    def connected(before: int, after: int) -> bool:
        pause = frames[after] - frames[before] - 1
        limit = min(MAX_STEP + 0.8 * pause, 18)
        if pause == 0 and rms[frames[[before, after]]].min() >= LOUD * rms.max():
            limit = MAX_BREAK
        return abs(pitch[after] - pitch[before]) <= limit

    breaks = [
        i
        for i in range(1, len(frames))
        if frames[i] - frames[i - 1] > 3 or not connected(i - 1, i)
    ]
    runs = np.split(np.arange(len(frames)), breaks)
    main = max(range(len(runs)), key=lambda i: rms[frames[runs[i]]].sum())
    kept = [runs[main]]
    for run in reversed(runs[:main]):
        if len(run) >= MIN_RUN and connected(run[-1], kept[0][0]):
            kept.insert(0, run)
    for run in runs[main + 1 :]:
        if len(run) >= MIN_RUN and connected(kept[-1][-1], run[0]):
            kept.append(run)
    chosen = np.concatenate(kept)
    if len(chosen) < MIN_VOICED_FRAMES:
        return None
    return frames[chosen], pitch[chosen]


def describe(f0: np.ndarray, rms: np.ndarray) -> Shape | None:
    contour = _main_contour(f0, rms)
    if contour is None:
        return None
    frames, pitch = contour
    count = len(pitch)
    radius = max(1, count // 12)
    curve = np.array(
        [np.median(pitch[max(0, i - radius) : i + radius + 1]) for i in range(count)]
    )
    position = (frames - frames[0]) / (frames[-1] - frames[0])
    low, high = int(np.argmin(curve)), int(np.argmax(curve))
    late = curve[position >= 0.35]
    values = (
        curve[high] - curve[-1],
        curve[-1] - curve[low],
        curve[: low + 1].max() - curve[low],
        position[low],
        position[high],
        curve[-1] - np.interp(0.5, position, curve),
        late.max() - late.min(),
    )
    return Shape(*(round(float(v), 2) for v in values), int(np.diff(frames).max()) - 1)


def matches(tone: int, s: Shape) -> bool:
    """Does the contour look like a citation-form realisation of `tone`?

    Voiced initials such as l, m or n glide into the tone, so the rules look at
    the movement after the onset rather than at the distance from the first frame.
    """
    if tone == 1:  # level once the onset is over
        return s.late_range <= 2.0 and s.fall <= 2.0
    if tone == 2:  # rises through the second half, by clearly more than it dipped
        return (
            s.rise >= 2.0
            and s.late_rise >= 1.2
            and s.low_position <= 0.6
            and (s.dip <= 2.5 or s.rise >= 1.7 * s.dip)
            and s.gap <= 10
        )
    if tone == 3:  # dips and partly recovers, or turns creaky in the middle and rises
        if s.gap >= 12 and s.rise >= 2.0 and s.high_position > 0.5:
            return True
        return (
            s.dip >= 2.0
            and 0.1 <= s.low_position <= 0.95
            and s.rise >= max(1.0, 0.25 * s.dip)
        )
    if tone == 4:  # falls from an early peak; a creaky end may bounce slightly
        return s.fall >= 1.5 and s.high_position <= 0.75 and s.rise <= max(1.0, 0.3 * s.dip)
    raise ValueError(f"tone must be 1-4, got {tone}")


def _is_creak(rms: np.ndarray, first: tuple[int, int], second: tuple[int, int]) -> bool:
    """Is the break inside one creaky syllable, rather than a silent pause?"""
    between = rms[first[1] : second[0]]
    return len(between) <= 60 and float(np.median(between)) > 0.01 * rms.max()


def check(samples: np.ndarray, rate: int, tones: list[int]) -> Result:
    """Judge a recording of syllables separated by pauses.

    `tones` holds one expected tone per syllable; 0 (neutral) is not judged.
    When the number of sounds differs from the number of tones the result is
    "not judged" rather than a guess.
    """
    return check_pitch(*track(samples, rate), tones)


def check_pitch(f0: np.ndarray, rms: np.ndarray, tones: list[int]) -> Result:
    """Like `check`, for pitch that has already been tracked (see `track`)."""
    spans = split_on_pauses(rms)
    if len(tones) == 1 and len(spans) == 2 and _is_creak(rms, *spans):
        spans = [(spans[0][0], spans[1][1])]
    if len(spans) != len(tones):
        return Result(None, f"found {len(spans)} separated sounds, expected {len(tones)}")
    syllables = []
    for (start, end), tone in zip(spans, tones):
        if tone == 0:
            syllables.append(Syllable(tone, None, "neutral tone is not judged"))
            continue
        shape = describe(f0[start:end], rms[start:end])
        if shape is None:
            syllables.append(Syllable(tone, None, "too few voiced frames"))
            continue
        ok = matches(tone, shape)
        reason = "contour fits" if ok else f"contour does not fit tone {tone}"
        syllables.append(Syllable(tone, ok, reason, shape))
    verdicts = [s.ok for s in syllables if s.ok is not None]
    if not verdicts:
        return Result(None, "no syllable could be judged", tuple(syllables))
    ok = all(verdicts)
    return Result(ok, "ok" if ok else "tone mismatch", tuple(syllables))
