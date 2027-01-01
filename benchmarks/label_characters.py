"""Copy recordings named after one character (cmn-马.mp3) to labelled names (马_ma3.mp3).

    pip install pypinyin==0.56.0
    python benchmarks/label_characters.py audio-cmn/64k/hsk labelled/

Characters with more than one reading are skipped, and so are 一 and 不, whose
tone depends on the next syllable.
"""

import re
import shutil
import sys
from pathlib import Path

from pypinyin import Style, pinyin

source, target = map(Path, sys.argv[1:3])
target.mkdir(parents=True, exist_ok=True)
copied = 0
for path in sorted(source.iterdir()):
    match = re.fullmatch(r"cmn-([\u4e00-\u9fff])", path.stem)
    if not match or match[1] in "一不":
        continue
    readings = pinyin(
        match[1], style=Style.TONE3, heteronym=True, neutral_tone_with_five=True
    )[0]
    if len(readings) == 1 and readings[0][-1] in "1234":
        shutil.copyfile(path, target / f"{match[1]}_{readings[0]}{path.suffix}")
        copied += 1
print(f"{copied} recordings labelled")
