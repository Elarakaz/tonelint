"""Measure tonelint on a folder of single-syllable recordings labelled by tone.

    python benchmarks/evaluate.py path/to/syllables

The tone is the last digit of the file name (ma3.mp3, cmn-ma3.wav). Files ending
in any other character, or in tone 5, are skipped. Every recording is checked
against all four tones, so the table shows both correct labels that are rejected
and wrong labels that are accepted. Formats other than WAV need ffmpeg.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import subprocess
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from tonelint import read_wav
from tonelint.judge import check_pitch
from tonelint.pitch import track

TONES = (1, 2, 3, 4)
AUDIO = {".wav", ".mp3", ".flac", ".ogg", ".opus", ".m4a"}


def load(path: Path) -> tuple[np.ndarray, int]:
    if path.suffix.lower() == ".wav":
        return read_wav(path)
    command = ["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", "16000"]
    raw = subprocess.run(
        [*command, "-f", "s16le", "-"], stdout=subprocess.PIPE, check=True
    ).stdout
    return np.frombuffer(raw, dtype="<i2") / 32768.0, 16000


def verdicts(path: Path) -> list[bool | None]:
    f0, rms = track(*load(path))
    return [check_pitch(f0, rms, [tone]).ok for tone in TONES]


def label(path: Path) -> int | None:
    match = re.search(r"([1-4])$", path.stem)
    return int(match[1]) if match and path.suffix.lower() in AUDIO else None


def half(path: Path) -> str:
    """Fixed split by syllable, so that all tones of a syllable stay together."""
    syllable = path.stem[:-1].removeprefix("cmn-")
    return "dev" if hashlib.sha256(syllable.encode()).digest()[0] % 2 else "test"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--exclude", help="skip file names matching this regex")
    parser.add_argument("--half", choices=["dev", "test"], help="use only this half")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--show-errors", action="store_true", help="list rejected files")
    args = parser.parse_args()

    clips = [(p, label(p)) for p in sorted(args.folder.iterdir())]
    clips = [(p, t) for p, t in clips if t]
    if args.exclude:
        clips = [(p, t) for p, t in clips if not re.search(args.exclude, p.name)]
    if args.half:
        clips = [(p, t) for p, t in clips if half(p) == args.half]
    if not clips:
        parser.error("no labelled recordings found")

    accepted = {tone: Counter() for tone in TONES}
    total, unjudged = Counter(), Counter()
    rejected = []
    with ProcessPoolExecutor(args.workers) as pool:
        results = pool.map(verdicts, [p for p, _ in clips], chunksize=8)
        for (path, tone), oks in zip(clips, results):
            total[tone] += 1
            if oks[0] is None:
                unjudged[tone] += 1
                continue
            accepted[tone].update(t for t, ok in zip(TONES, oks) if ok)
            if not oks[tone - 1]:
                rejected.append(path.name)

    print("| Recorded tone | Clips | Not judged | Accepted as 1 | 2 | 3 | 4 |")
    print("|---|---|---|---|---|---|---|")
    for tone in TONES:
        cells = [total[tone], unjudged[tone], *(accepted[tone][t] for t in TONES)]
        print(f"| {tone} | " + " | ".join(map(str, cells)) + " |")
    judged = sum(total.values()) - sum(unjudged.values())
    right = sum(accepted[t][t] for t in TONES)
    wrong = sum(sum(accepted[t].values()) for t in TONES) - right
    if judged:
        print(f"\nCorrect label accepted: {right}/{judged} ({right / judged:.1%})")
        print(f"Wrong label accepted: {wrong}/{3 * judged} ({wrong / (3 * judged):.1%})")
    if args.show_errors:
        print("\nRejected:", ", ".join(rejected) or "none")


if __name__ == "__main__":
    main()
