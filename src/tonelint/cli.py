"""Command line: tonelint clip.wav --hanzi 妈，麻 --pinyin "mā má"."""

from __future__ import annotations

import argparse
import json
import sys
import wave

from .judge import check
from .pinyin import spoken_tones, written_tones
from .pitch import read_wav

EXIT = {True: 0, False: 1, None: 2}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="tonelint",
        description="Check Mandarin tones in a WAV file of pause-separated syllables.",
        epilog="Exit codes: 0 tones fit, 1 tone mismatch, 2 could not judge, 3 bad input.",
    )
    parser.add_argument("wav", help="16-bit PCM WAV file")
    parser.add_argument("--hanzi", required=True, help="Chinese characters spoken")
    parser.add_argument("--pinyin", required=True, help="pinyin: 'mā má' or 'ma1 ma2'")
    parser.add_argument(
        "--sandhi", action="store_true", help="apply tone sandhi to the written tones"
    )
    parser.add_argument("--json", action="store_true", help="print the full result as JSON")
    args = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")

    try:
        expected = (spoken_tones if args.sandhi else written_tones)(args.hanzi, args.pinyin)
        samples, rate = read_wav(args.wav)
    except (OSError, EOFError, ValueError, wave.Error) as error:
        print(f"tonelint: {error}", file=sys.stderr)
        return 3

    result = check(samples, rate, expected)
    if args.json:
        print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
    else:
        label = {True: "PASS", False: "FAIL", None: "NOT JUDGED"}
        print(f"{label[result.ok]}: {result.reason}")
        for number, syllable in enumerate(result.syllables, 1):
            print(f"  {number}. tone {syllable.expected}: {label[syllable.ok]} ({syllable.reason})")
    return EXIT[result.ok]
