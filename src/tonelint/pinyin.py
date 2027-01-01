"""Split pinyin into syllables and derive the tones expected in speech.

Tones are integers: 1-4, and 0 for the neutral tone.
"""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

_INITIALS = "zh ch sh b p m f d t n l g k h j q x r z c s y w".split() + [""]
_FINALS = (
    "a o e i u v ai ei ao ou an en ang eng ong er ia ie iao iu ian in iang ing "
    "iong ua uo uai ui uan un uang ue ve van vn"
).split()
# Deliberately over-generates (e.g. "bong"): we only need unambiguous splitting.
_SYLLABLES = {i + f for i in _INITIALS for f in _FINALS} | {"r"}
_INTERJECTIONS = {"m", "n", "ng", "hm", "hng"}  # 呣, 嗯, ...: whole words only

_COMBINING_TONES = {"\u0304": 1, "\u0301": 2, "\u030c": 3, "\u0300": 4}
_HANZI = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\u3007]")
_PHRASE_BREAK = re.compile(r"[，。！？、；：,.!?;:…—]+")
_WORD_BREAK = re.compile(r"[\s，。！？、；：,.!?;:…—'’\-()（）]+")
_DIGITS = set("零〇一二三四五六七八九")
_NUMERALS = _DIGITS | set("十百千万")


def _strip_tones(word: str) -> tuple[str, list[int]]:
    """Return plain letters and, for each letter, the tone mark it carried."""
    letters: list[str] = []
    tones: list[int] = []
    for ch in unicodedata.normalize("NFD", word.lower()):
        if ch in _COMBINING_TONES and letters:
            tones[-1] = _COMBINING_TONES[ch]
        elif ch == "\u0308" and letters:  # diaeresis: ü is written v internally
            letters[-1] = "v"
        elif ch in "012345" and letters:  # numbered pinyin: ma3, ma5, ma0
            tones[-1] = int(ch) % 5
        elif ch.isascii() and ch.isalpha():
            letters.append(ch)
            tones.append(0)
        else:
            raise ValueError(f"unexpected character {ch!r} in pinyin {word!r}")
    return "".join(letters), tones


def _split_word(word: str, count: int) -> list[int] | None:
    """Tones of `word` when read as exactly `count` syllables, else None."""
    letters, tones = _strip_tones(word)
    if letters in _INTERJECTIONS:
        return [max(tones)] if count == 1 else None

    @lru_cache(maxsize=None)
    def walk(start: int, left: int) -> tuple[int, ...] | None:
        if start == len(letters):
            return () if left == 0 else None
        if left == 0:
            return None
        for end in range(min(len(letters), start + 6), start, -1):
            marks = [t for t in tones[start:end] if t]
            if letters[start:end] in _SYLLABLES and len(marks) <= 1:
                rest = walk(end, left - 1)
                if rest is not None:
                    return (marks[0] if marks else 0, *rest)
        return None

    found = walk(0, count)
    return None if found is None else list(found)


def written_tones(hanzi: str, pinyin: str) -> list[int]:
    """One tone per Chinese character, exactly as written in the pinyin.

    Raises ValueError if the pinyin cannot be aligned with the characters.
    """
    count = len(_HANZI.findall(hanzi))
    words = [w for w in _WORD_BREAK.split(pinyin) if w]
    if not count or not words:
        raise ValueError("both Chinese characters and pinyin are required")

    @lru_cache(maxsize=None)
    def walk(index: int, left: int) -> tuple[int, ...] | None:
        if index == len(words):
            return () if left == 0 else None
        for size in range(1, left + 1):
            head = _split_word(words[index], size)
            if head is not None:
                rest = walk(index + 1, left - size)
                if rest is not None:
                    return (*head, *rest)
        return None

    found = walk(0, count)
    if found is None:
        raise ValueError(f"cannot align pinyin {pinyin!r} with {hanzi!r}")
    return list(found)


def spoken_tones(hanzi: str, pinyin: str) -> list[int]:
    """Tones expected in connected speech, after common tone sandhi.

    Covers 不 and 一 sandhi and third-tone sandhi within a phrase. Third-tone
    runs are treated as one group (3 3 3 -> 2 2 3); real speakers may group long
    runs differently depending on syntax.
    """
    written = written_tones(hanzi, pinyin)
    result = list(written)
    start = 0
    for phrase in _PHRASE_BREAK.split(hanzi):
        chars = _HANZI.findall(phrase)
        end = start + len(chars)
        for offset, char in enumerate(chars):
            i = start + offset
            following = written[i + 1] if i + 1 < end else None
            if char == "不" and written[i] and following == 4:
                result[i] = 2
            elif char == "一" and written[i] and following is not None:
                before = chars[offset - 1] if offset else ""
                after = chars[offset + 1]
                if before == "第" or before in _NUMERALS or after in _DIGITS:
                    continue  # ordinals and digit strings keep tone 1
                result[i] = 2 if following in (0, 4) else 4
        for i in range(start, end - 1):
            if written[i] == 3 and written[i + 1] == 3:
                result[i] = 2
        start = end
    return result
