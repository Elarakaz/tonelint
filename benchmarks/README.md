# Evaluation

Measured on 2027-01-01 with tonelint 0.2.0. Each recording of one syllable is
checked against all four tones. A useful checker accepts the right label and
rejects the three wrong ones.

| Recordings | Used to tune the rules? | Clips | Right tone accepted | Wrong tone accepted |
|---|---|---|---|---|
| audio-cmn, Yue Tan | **No, speaker never used** | 952 | **97.7%** | **3.9%** |
| audio-cmn, Chen Wang, test half | Other half was | 841 | 91.4% | 3.5% |
| CNS11643, female voice, test half | Other half was | 709 | 91.3% | 9.9% |
| CNS11643, male voice, test half | Other half was | 709 | 93.8% | 4.8% |

Percentages are of the clips that could be judged; 9 of 3,211 could not.
"Wrong tone accepted" counts three wrong labels per clip.

The unused speaker in detail:

| Recorded tone | Clips | Accepted as 1 | 2 | 3 | 4 |
|---|---|---|---|---|---|
| 1 | 233 | 230 | 0 | 0 | 11 |
| 2 | 201 | 0 | 200 | 60 | 0 |
| 3 | 195 | 2 | 18 | 183 | 10 |
| 4 | 323 | 0 | 0 | 11 | 317 |

## What the numbers do and do not show

- The weak spot is a tone 2 that dips before it rises. It is often accepted as
  tone 3 as well: 60 of 201 clips above, and 133 of 146 for the CNS11643 female
  voice.
- Four voices are few. Expect different figures for other voices, and lower ones
  for noisy recordings. Learners' speech has not been tested.
- The labels come from file names and were not checked by ear, so some
  "errors" may be mislabelled or unusual recordings.
- The rules were written while looking at the development halves. The Chen Wang
  test half was also scored once with an earlier draft; that draft did worse on
  other voices and was replaced. The unused speaker was scored only after the
  rules were final.
- Version 0.1.0 scored 85.2% / 3.4% on the unused speaker, and 78.5% / 3.7%,
  47.4% / 12.2% and 54.5% / 8.6% on the three test halves. It also refused to
  judge a quarter of the CNS11643 female clips.

## Since 0.2.0

0.3.0 has the same rules. The unreleased register-break fix was found by comparing
rejected Chen Wang clips, from both halves, with [Praat](https://www.praat.org/),
so her test half is no longer independent of it. Its limits were chosen on the
development halves. In the order of the first table it scores 97.7% / 4.0%,
92.4% / 3.0%, 91.2% / 10.0% and 93.8% / 4.8%.

## Reproduce

Needs ffmpeg. The recordings are not included in this repository.

```sh
pip install . pypinyin==0.56.0

# audio-cmn, commit 3b48e38
python benchmarks/label_characters.py audio-cmn/64k/hsk labelled
python benchmarks/evaluate.py labelled
python benchmarks/evaluate.py audio-cmn/64k/syllabs --exclude "cmn-_" --half test

# mandarin-syllables-voice1-opus-48k.zip and voice2, release 26.12.23-5
python benchmarks/evaluate.py mandarin_syllables_voice1_opus_48k --half test
python benchmarks/evaluate.py mandarin_syllables_voice2_opus_48k --half test
```

`--half` splits by syllable using a hash of its spelling. Use `--half dev` when
changing the rules.

## Sources

- [Audio-CMN](https://github.com/hugolpz/audio-cmn/) (CC BY-SA 4.0, 2015), Chen
  Wang, Yue Tan, Nicolas Vion, Hugo Pierre Lopez.
- Ministry of Digital Affairs, Taiwan, [CNS11643 中文標準交換碼全字庫](https://data.gov.tw/dataset/5961),
  as repackaged by [shenzhen-mandarin-audio](https://github.com/carr-engineering/shenzhen-mandarin-audio).
  The Open Data is made available to the public under the Open Government Data
  License, User can make use of it when complying to the condition and obligation
  of its terms: <https://data.gov.tw/license>. The repackager describes two
  speakers; the source page does not say how the voices were recorded.
