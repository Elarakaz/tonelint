# tonelint

[![CI](https://github.com/Elarakaz/tonelint/actions/workflows/ci.yml/badge.svg)](https://github.com/Elarakaz/tonelint/actions/workflows/ci.yml)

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
pip install tonelint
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
from tonelint import check, read_audio, spoken_tones

spoken_tones("我很好", "wǒ hěn hǎo")  # [2, 2, 3]

samples, rate = read_audio("clip.mp3")
result = check(samples, rate, [1, 2, 3, 4])
result.ok         # True, False, or None when it could not judge
result.syllables  # verdict and contour for each syllable
```

## How it works

1. Pinyin is aligned with the characters to get one expected tone per syllable.
2. Pitch is tracked every 10 ms. Candidates come from the
   [YIN](https://doi.org/10.1121/1.1458024) difference function, and the smoothest
   path through them is kept, which avoids most octave errors.
3. The recording is split on pauses. If the number of sounds does not match the
   number of tones, the answer is "not judged" rather than a guess.
4. Each contour, in semitones, is compared with simple rules: tone 1 is level, 2
   rises, 3 dips and recovers, 4 falls. A creaky break in the middle of a tone 3
   is recognised.

## Accuracy

On 952 single-syllable recordings by a speaker who was not used to develop the
rules, 97.7% of correct tone labels were accepted and 3.9% of wrong ones slipped
through. On three other voices the figures were 91–94% and 4–10%.

The most common miss is a tone 2 that dips first, which may also pass as tone 3.
See [`benchmarks/`](https://github.com/Elarakaz/tonelint/tree/main/benchmarks)
for the data, the method, the caveats and a script to test your own recordings.

## Limits

- It is a screening tool, not a substitute for a native listener.
- It judges citation-form syllables separated by pauses, not continuous speech.
- Neutral tones are not judged. A low tone 3 with no final rise, normal in
  connected speech, will fail.
- 16-bit PCM WAV is read directly. MP3, M4A, OGG and other formats need
  [ffmpeg](https://ffmpeg.org/) on your PATH.

## Contribute

Bug reports are most helpful with a clip you have the right to share, or the
`--json` output if you cannot share audio. To run the tests:

```sh
pip install -e ".[test]"
pytest
```

## License

[MIT](LICENSE)
