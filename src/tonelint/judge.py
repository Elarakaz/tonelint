"""Compare the pitch contour of each syllable with the tone it should carry."""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np

from .pitch import split_on_pauses, track

MIN_VOICED_FRAMES = 6


@dataclass(frozen=True)
class Shape:
    """Contour summary in semitones relative to the syllable onset."""

    end: float
    low: float
    low_position: float  # 0 = onset, 1 = offset
    high: float
    middle: float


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


def describe(f0: np.ndarray) -> Shape | None:
    voiced = f0[~np.isnan(f0)]
    if len(voiced) < MIN_VOICED_FRAMES:
        return None
    curve = 12 * np.log2(voiced / np.median(voiced[:4]))
    lowest = int(np.argmin(curve))
    return Shape(
        end=round(float(np.median(curve[-3:])), 1),
        low=round(float(curve[lowest]), 1),
        low_position=round(lowest / (len(curve) - 1), 2),
        high=round(float(curve.max()), 1),
        middle=round(float(np.median(curve[int(len(curve) * 0.45) :][:3])), 1),
    )


def matches(tone: int, s: Shape) -> bool:
    """Does the contour look like a citation-form realisation of `tone`?"""
    # Tone 4 often ends in creaky voice, where the tracked pitch creeps back up a
    # little. Only a substantial recovery counts as the rise of a full tone 3.
    recovery = s.end - s.low
    recovers = recovery >= max(2.0, -0.4 * s.low)
    if tone == 1:  # level
        return s.high - s.low <= 3.5 and abs(s.end) <= 2.5
    if tone == 2:  # rising, possibly after a short dip
        return recovery >= 3.0 and s.end >= 1.5 and s.low_position <= 0.5
    if tone == 3:  # dips well below the onset, then recovers
        return s.low <= -3.0 and 0.2 <= s.low_position <= 0.9 and recovers
    if tone == 4:  # falling throughout
        return s.end <= -4.0 and s.middle <= -1.0 and not recovers
    raise ValueError(f"tone must be 1-4, got {tone}")


def check(samples: np.ndarray, rate: int, tones: list[int]) -> Result:
    """Judge a recording of syllables separated by pauses.

    `tones` holds one expected tone per syllable; 0 (neutral) is not judged.
    When the number of sounds differs from the number of tones the result is
    "not judged" rather than a guess.
    """
    f0, rms = track(samples, rate)
    spans = split_on_pauses(rms)
    if len(spans) != len(tones):
        return Result(None, f"found {len(spans)} separated sounds, expected {len(tones)}")
    syllables = []
    for (start, end), tone in zip(spans, tones):
        if tone == 0:
            syllables.append(Syllable(tone, None, "neutral tone is not judged"))
            continue
        loud = rms[start:end] >= 0.12 * rms[start:end].max()
        shape = describe(np.where(loud, f0[start:end], np.nan))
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
