"""Check that Mandarin recordings carry the tones their pinyin calls for."""

from .judge import Result, Shape, Syllable, check
from .pinyin import spoken_tones, written_tones
from .pitch import read_wav

__version__ = "0.1.0"
__all__ = [
    "Result",
    "Shape",
    "Syllable",
    "check",
    "read_wav",
    "spoken_tones",
    "written_tones",
]
