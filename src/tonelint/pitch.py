"""Pitch tracking (YIN) and pause-based syllable segmentation."""

from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

HOP = 0.01  # seconds between frames


def read_wav(path: str | Path) -> tuple[np.ndarray, int]:
    """Read a 16-bit PCM WAV file as mono floats in [-1, 1]."""
    with wave.open(str(path), "rb") as handle:
        if handle.getsampwidth() != 2:
            raise ValueError(f"{path}: only 16-bit PCM WAV is supported")
        data = np.frombuffer(handle.readframes(handle.getnframes()), dtype="<i2")
        data = data.reshape(-1, handle.getnchannels()).mean(axis=1)
        return data / 32768.0, handle.getframerate()


def _decimate(samples: np.ndarray, rate: int) -> tuple[np.ndarray, float]:
    step = max(1, round(rate / 8000))
    usable = len(samples) // step * step
    return samples[:usable].reshape(-1, step).mean(axis=1), rate / step


def track(
    samples: np.ndarray,
    rate: int,
    fmin: float = 70.0,
    fmax: float = 500.0,
    threshold: float = 0.35,
) -> tuple[np.ndarray, np.ndarray]:
    """Return (f0, rms), one value per 10 ms. Unvoiced frames have f0 = NaN.

    YIN: de Cheveigné & Kawahara (2002), "YIN, a fundamental frequency
    estimator for speech and music".
    """
    signal, fs = _decimate(np.asarray(samples, dtype=float), rate)
    window, hop = int(0.03 * fs), int(HOP * fs)
    low, high = int(fs / fmax), int(fs / fmin)
    starts = range(0, max(0, len(signal) - window - high), hop)
    f0 = np.full(len(starts), np.nan)
    rms = np.zeros(len(starts))
    for k, start in enumerate(starts):
        frame = signal[start : start + window + high]
        head = frame[:window]
        rms[k] = np.sqrt(np.mean(head**2))
        lagged = np.lib.stride_tricks.sliding_window_view(frame, window)[: high + 1]
        diff = ((lagged - head) ** 2).sum(axis=1)
        running = np.cumsum(diff[1:])
        norm = np.ones(high + 1)
        norm[1:] = np.divide(
            diff[1:] * np.arange(1, high + 1),
            running,
            out=np.ones(high),
            where=running > 0,
        )
        below = np.flatnonzero(norm[low:high] < threshold)
        if not len(below):
            continue
        lag = low + int(below[0])
        while lag + 1 < high and norm[lag + 1] < norm[lag]:
            lag += 1
        left, mid, right = norm[lag - 1], norm[lag], norm[lag + 1]
        curve = left - 2 * mid + right
        shift = 0.5 * (left - right) / curve if curve > 0 else 0.0
        f0[k] = fs / (lag + float(np.clip(shift, -1, 1)))
    peak = rms.max(initial=0.0)
    f0[rms < 0.03 * peak] = np.nan
    return _median_filter(f0), rms


def _median_filter(f0: np.ndarray, radius: int = 2) -> np.ndarray:
    out = f0.copy()
    for i in np.flatnonzero(~np.isnan(f0)):
        out[i] = np.nanmedian(f0[max(0, i - radius) : i + radius + 1])
    return out


def split_on_pauses(
    rms: np.ndarray, min_pause: float = 0.07, min_length: float = 0.08
) -> list[tuple[int, int]]:
    """Frame ranges of sound separated by at least `min_pause` seconds."""
    loud = np.flatnonzero(rms > 0.06 * rms.max(initial=0.0))
    if not len(loud):
        return []
    breaks = np.flatnonzero(np.diff(loud) > round(min_pause / HOP))
    firsts = np.r_[loud[0], loud[breaks + 1]]
    lasts = np.r_[loud[breaks], loud[-1]] + 1
    return [
        (int(a), int(b))
        for a, b in zip(firsts, lasts)
        if b - a >= round(min_length / HOP)
    ]
