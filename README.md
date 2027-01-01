# tonelint

Check that a Mandarin recording carries the tones its pinyin calls for.

Speech recognition is a poor test for Mandarin tones. Ask a text-to-speech voice
for 麻 (má) and get 妈 (mā), and a recogniser may simply return whichever
character is more common. `tonelint` ignores the words and looks at the pitch
contour of each syllable instead, so you can reject a bad take before a learner
hears it.

It needs only NumPy. There is no model to download, and audio never leaves your
machine.

## Install

```sh
git clone https://github.com/Elarakaz/tonelint
cd tonelint
pip install .
```

## Use

Syllables must be separated by short pauses, as in pronunciation drills.

```sh
tonelint clip.wav --hanzi "妈，麻，马，骂" --pinyin "mā má mǎ mà"
```

```text
FAIL: tone mismatch
  1. tone 1: PASS (contour fits)
  2. tone 2: PASS (contour fits)
  3. tone 3: FAIL (contour does not fit tone 3)
  4. tone 4: PASS (contour fits)
```

Numbered pinyin (`ma1 ma2`) works too. `--json` prints the measured contours and
`--sandhi` applies tone sandhi before checking.

To check a whole set of recordings, list them in a UTF-8 CSV file. Paths are
relative to the CSV.

```csv
file,hanzi,pinyin
ma.wav,"妈，麻",mā má
hao.wav,好,hǎo
```

```sh
tonelint --batch clips.csv
```

The exit code makes this easy to use as a check in a build script. In batch mode
it is 3 if any file could not be read, otherwise 1 if any tone is wrong,
otherwise 2 if any file could not be judged.

| Exit code | Meaning |
|---|---|
| 0 | Every judged tone fits |
| 1 | At least one tone does not fit |
| 2 | Could not judge, for example because the syllables run together |
| 3 | Bad input |

From Python:

```python
from tonelint import check, read_wav, spoken_tones

spoken_tones("我很好", "wǒ hěn hǎo")  # [2, 2, 3]

samples, rate = read_wav("clip.wav")
result = check(samples, rate, [1, 2, 3, 4])
result.ok         # True, False, or None when it could not judge
result.syllables  # verdict and contour for each syllable
```

## How it works

1. Pinyin is aligned with the characters to get one expected tone per syllable.
2. Pitch is tracked every 10 ms with the
   [YIN](https://doi.org/10.1121/1.1458024) algorithm.
3. The recording is split on pauses. If the number of sounds does not match the
   number of tones, the answer is "not judged" rather than a guess.
4. Each contour, in semitones relative to its onset, is compared with simple
   rules: tone 1 is level, 2 rises, 3 dips and recovers, 4 falls.

## Limits

- It is a screening tool, not a substitute for a native listener.
- It judges citation-form syllables separated by pauses, not continuous speech.
- Neutral tones are not judged. A low tone 3 with no final rise, normal in
  connected speech, will fail.
- Input must be 16-bit PCM WAV.

**Accuracy is not yet established.** The automated tests use synthetic contours.
During development the rules were also run on 79 unique synthetic-speech
syllables, and all 79 were accepted only as their labelled tone. Treat that as a
sanity check: the clips had already been filtered by a related pitch check, one
rule was adjusted using them, and only 2 were tone 3. An evaluation on
independently labelled native speech is the most useful thing missing from this
project. To run one on your own labelled recordings, use
[`benchmarks/evaluate.py`](benchmarks/evaluate.py).

## Contribute

Bug reports are most helpful with a clip you have the right to share, or the
`--json` output if you cannot share audio. To run the tests:

```sh
pip install -e ".[test]"
pytest
```

## License

[MIT](LICENSE)
