# Changelog

## Unreleased

- An abrupt register break inside a loud syllable is no longer mistaken for a
  tracking error, which used to hide the end of some tone 2 and tone 4 clips.

## 0.3.0 - 2027-01-02

- MP3, M4A, OGG, FLAC and other formats are read when ffmpeg is installed.
  `read_audio` does the same from Python.

## 0.2.0 - 2027-01-02

- New pitch tracker: follows high voices up to 650 Hz and fast falls, and makes
  far fewer octave errors.
- New contour rules, including creaky third tones. See `benchmarks/` for measured
  accuracy.
- `--batch` checks every recording listed in a CSV file.
- `benchmarks/evaluate.py` measures accuracy on labelled recordings.
- Changed: the fields of `Shape` and the `track` parameters.

## 0.1.0 - 2027-01-01

- First version.
