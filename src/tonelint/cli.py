"""Command line: tonelint clip.wav --hanzi 妈，麻 --pinyin "mā má"."""

from __future__ import annotations

import argparse
import csv
import json
import sys
import wave
from pathlib import Path

from .judge import Result, check
from .pinyin import spoken_tones, written_tones
from .pitch import read_audio

EXIT = {True: 0, False: 1, None: 2}
LABEL = {True: "PASS", False: "FAIL", None: "NOT JUDGED"}
BAD_INPUT = 3


def _check_file(path: Path, hanzi: str, pinyin: str, sandhi: bool) -> Result:
    expected = (spoken_tones if sandhi else written_tones)(hanzi, pinyin)
    samples, rate = read_audio(path)
    return check(samples, rate, expected)


def _print_result(result: Result) -> None:
    print(f"{LABEL[result.ok]}: {result.reason}")
    for number, syllable in enumerate(result.syllables, 1):
        print(f"  {number}. tone {syllable.expected}: {LABEL[syllable.ok]} ({syllable.reason})")


def _run_batch(manifest: Path, sandhi: bool, as_json: bool) -> int:
    with open(manifest, encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        missing = {"file", "hanzi", "pinyin"} - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"{manifest}: missing columns: {', '.join(sorted(missing))}")
        rows = list(reader)
    codes, report = [], []
    for row in rows:
        name = row["file"] or ""
        try:
            result = _check_file(
                manifest.parent / name, row["hanzi"] or "", row["pinyin"] or "", sandhi
            )
        except (OSError, EOFError, ValueError, wave.Error) as error:
            codes.append(BAD_INPUT)
            report.append({"file": name, "error": str(error)})
            if not as_json:
                print(f"ERROR       {name}: {error}")
            continue
        codes.append(EXIT[result.ok])
        report.append({"file": name, **result.to_dict()})
        if not as_json:
            wrong = [str(i) for i, s in enumerate(result.syllables, 1) if s.ok is False]
            detail = f"{result.reason}, syllable {', '.join(wrong)}" if wrong else result.reason
            print(f"{LABEL[result.ok]:<11} {name}: {detail}")
    if as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(
            f"\n{len(rows)} files: {codes.count(0)} passed, {codes.count(1)} failed, "
            f"{codes.count(2)} not judged, {codes.count(BAD_INPUT)} errors"
        )
    return next((code for code in (BAD_INPUT, 1, 2) if code in codes), 0)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="tonelint",
        description="Check Mandarin tones in recordings of pause-separated syllables.",
        epilog="Exit codes: 0 tones fit, 1 tone mismatch, 2 could not judge, 3 bad input.",
    )
    parser.add_argument(
        "audio", nargs="?", type=Path, help="WAV file, or any other format if ffmpeg is installed"
    )
    parser.add_argument("--hanzi", help="Chinese characters spoken")
    parser.add_argument("--pinyin", help="pinyin: 'mā má' or 'ma1 ma2'")
    parser.add_argument(
        "--batch",
        type=Path,
        metavar="CSV",
        help="check many files listed in a UTF-8 CSV with columns file, hanzi, pinyin",
    )
    parser.add_argument(
        "--sandhi", action="store_true", help="apply tone sandhi to the written tones"
    )
    parser.add_argument("--json", action="store_true", help="print full results as JSON")
    args = parser.parse_args(argv)
    single = (args.audio, args.hanzi, args.pinyin)
    if args.batch and any(value is not None for value in single):
        parser.error("--batch cannot be combined with an audio file, --hanzi or --pinyin")
    if not args.batch and any(value is None for value in single):
        parser.error("give an audio file with --hanzi and --pinyin, or use --batch")
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")

    try:
        if args.batch:
            return _run_batch(args.batch, args.sandhi, args.json)
        result = _check_file(args.audio, args.hanzi, args.pinyin, args.sandhi)
    except (OSError, EOFError, ValueError, wave.Error) as error:
        print(f"tonelint: {error}", file=sys.stderr)
        return BAD_INPUT
    if args.json:
        print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
    else:
        _print_result(result)
    return EXIT[result.ok]
