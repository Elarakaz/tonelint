"""Pitch tracking (YIN) and pause-based syllable segmentation."""

from __future__ import annotations

import shutil
import subprocess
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


def read_audio(path: str | Path) -> tuple[np.ndarray, int]:
    """Read any recording as mono floats. All but 16-bit PCM WAV needs ffmpeg."""
    path = Path(path).resolve()
    if path.suffix.lower() == ".wav":
        try:
            return read_wav(path)
        except (EOFError, ValueError, wave.Error):
            if not shutil.which("ffmpeg"):
                raise
    if not path.is_file():
        raise FileNotFoundError(f"{path}: no such file")
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise ValueError(f"{path}: install ffmpeg to read formats other than 16-bit PCM WAV")
    rate = 16000
    command = [ffmpeg, "-nostdin", "-v", "error", "-protocol_whitelist", "file", "-i", str(path)]
    command += ["-vn", "-ac", "1", "-ar", str(rate), "-f", "s16le", "-c:a", "pcm_s16le", "pipe:1"]
    done = subprocess.run(command, capture_output=True)
    if done.returncode:
        detail = done.stderr.decode("utf-8", "replace").strip().splitlines()
        raise ValueError(f"{path}: ffmpeg could not read it ({detail[-1] if detail else 'unknown'})")
    return np.frombuffer(done.stdout, dtype="<i2") / 32768.0, rate


def _decimate(samples: np.ndarray, rate: int) -> tuple[np.ndarray, float]:
    step = max(1, round(rate / 8000))
    usable = len(samples) // step * step
    return samples[:usable].reshape(-1, step).mean(axis=1), rate / step


WINDOW = 0.02  # seconds; longer windows lose the pitch in a fast tone 4
CANDIDATES = 6
UNVOICED_COST = 0.5  # a frame is voiced when its best candidate is cheaper than this
SWITCH_COST = 0.15  # starting or ending voicing
JUMP_COST = 0.04  # per semitone of movement between neighbouring frames
SHORT_LAG_BONUS = 0.04  # per octave; breaks ties between a pitch and its subharmonics


def track(
    samples: np.ndarray, rate: int, fmin: float = 60.0, fmax: float = 650.0
) -> tuple[np.ndarray, np.ndarray]:
    """Return (f0, rms), one value per 10 ms. Unvoiced frames have f0 = NaN.

    Candidates come from the normalised difference function of YIN (de Cheveigné
    & Kawahara, 2002). Instead of deciding frame by frame, the cheapest continuous
    path through the candidates is chosen, which avoids most octave jumps.
    """
    signal, fs = _decimate(np.asarray(samples, dtype=float), rate)
    window, hop = int(WINDOW * fs), int(HOP * fs)
    low, high = int(fs / fmax), int(fs / fmin)
    count = len(range(0, max(0, len(signal) - window - high), hop))
    if not count:
        return np.full(0, np.nan), np.zeros(0)
    frames = np.lib.stride_tricks.sliding_window_view(signal, window + high + 1)[::hop][:count]
    energy = np.cumsum(np.pad(frames**2, ((0, 0), (1, 0))), axis=1)
    energy = energy[:, window:] - energy[:, :-window]  # of the window at each lag
    size = 1 << int(np.ceil(np.log2(2 * window + high)))
    spectrum = np.fft.rfft(frames, size) * np.conj(np.fft.rfft(frames[:, :window], size))
    product = np.fft.irfft(spectrum, size)[:, : high + 2]
    diff = np.maximum(energy[:, :1] + energy[:, : high + 2] - 2 * product, 0)[:, : high + 2]
    rms = np.sqrt(np.maximum(energy[:, 0], 0) / window)

    lags = np.arange(1, high + 2)
    running = np.cumsum(diff[:, 1:], axis=1)
    norm = np.ones_like(diff)
    np.divide(diff[:, 1:] * lags, running, out=norm[:, 1:], where=running > 1e-12)

    left, mid, right = norm[:, low - 1 : high], norm[:, low : high + 1], norm[:, low + 1 : high + 2]
    is_dip = (mid <= left) & (mid < right)
    bend = left - 2 * mid + right
    shift = 0.5 * np.divide(left - right, bend, out=np.zeros_like(bend), where=bend > 1e-12)
    hertz = fs / (np.arange(low, high + 1) + np.clip(shift, -1, 1))
    cost = np.where(is_dip, mid - SHORT_LAG_BONUS * np.log2(hertz / fmin), np.inf)
    cost[rms < 0.02 * rms.max()] = np.inf
    best = np.argsort(cost, axis=1)[:, :CANDIDATES]
    cost = np.take_along_axis(cost, best, axis=1)
    hertz = np.take_along_axis(hertz, best, axis=1)
    return _median_filter(_cheapest_path(cost, hertz)), rms


def _cheapest_path(cost: np.ndarray, hertz: np.ndarray) -> np.ndarray:
    count, unvoiced = len(cost), cost.shape[1]
    local = np.column_stack([cost, np.full(count, UNVOICED_COST)])
    semitones = 12 * np.log2(hertz)
    total, back = local[0], np.zeros(local.shape, dtype=int)
    for k in range(1, count):
        move = np.full((unvoiced + 1, unvoiced + 1), SWITCH_COST)
        move[:-1, :-1] = JUMP_COST * np.abs(semitones[k - 1][:, None] - semitones[k])
        move[-1, -1] = 0.0
        reach = total[:, None] + move
        back[k] = np.argmin(reach, axis=0)
        total = reach[back[k], np.arange(unvoiced + 1)] + local[k]
    path = np.empty(count, dtype=int)
    path[-1] = int(np.argmin(total))
    for k in range(count - 1, 0, -1):
        path[k - 1] = back[k][path[k]]
    f0 = np.full(count, np.nan)
    voiced = np.flatnonzero(path < unvoiced)
    f0[voiced] = hertz[voiced, path[voiced]]
    return f0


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
