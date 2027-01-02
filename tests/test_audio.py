import json
import shutil
import subprocess
import wave

import numpy as np
import pytest

from tonelint import check, read_audio
from tonelint.cli import main
from tonelint.pitch import track

RATE = 16000
# Semitone targets over time, relative to the syllable onset.
CONTOURS = {1: [0, 0, 0], 2: [0, -1, 7], 3: [0, -7, -1], 4: [0, -5, -12]}


def syllable(tone, base=220.0, seconds=0.4, contour=None):
    time = np.arange(int(seconds * RATE)) / RATE
    curve = np.interp(time / seconds, [0, 0.5, 1], contour or CONTOURS[tone])
    phase = 2 * np.pi * np.cumsum(base * 2 ** (curve / 12)) / RATE
    voice = sum(np.sin(k * phase) / k for k in range(1, 6))
    return 0.3 * voice * np.minimum(1, np.minimum(time, seconds - time) / 0.02)


def recording(tones, **kwargs):
    gap = np.zeros(int(0.25 * RATE))
    return np.concatenate([gap, *(x for t in tones for x in (syllable(t, **kwargs), gap))])


@pytest.mark.parametrize("hz", [100, 220, 350])
def test_pitch_tracker_finds_known_frequency(hz):
    time = np.arange(RATE // 2) / RATE
    f0, _ = track(0.5 * np.sin(2 * np.pi * hz * time), RATE)
    assert np.nanmedian(f0) == pytest.approx(hz, rel=0.02)


@pytest.mark.parametrize("base", [120.0, 220.0])
@pytest.mark.parametrize("actual", [1, 2, 3, 4])
@pytest.mark.parametrize("expected", [1, 2, 3, 4])
def test_only_the_right_tone_passes(actual, expected, base):
    result = check(recording([actual], base=base), RATE, [expected])
    assert result.ok is (actual == expected)


def test_creaky_tail_does_not_turn_tone_4_into_tone_3():
    gap = np.zeros(RATE // 4)
    clip = np.concatenate([gap, syllable(4, contour=[0, -11, -8.5]), gap])
    assert check(clip, RATE, [4]).ok is True
    assert check(clip, RATE, [3]).ok is False


def test_wrong_syllable_in_a_series_is_located():
    result = check(recording([1, 2, 4, 4]), RATE, [1, 2, 3, 4])
    assert [s.ok for s in result.syllables] == [True, True, False, True]


def test_refuses_to_guess():
    assert check(recording([1, 2]), RATE, [1, 2, 3]).ok is None
    assert check(np.zeros(RATE), RATE, [1]).ok is None
    assert check(np.zeros(0), RATE, [1]).ok is None
    assert check(recording([1]), RATE, [0]).ok is None


def write_wav(path, samples, channels=1):
    samples = np.repeat(samples, channels)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(channels)
        handle.setsampwidth(2)
        handle.setframerate(RATE)
        handle.writeframes((samples * 32767).astype("<i2").tobytes())


def test_noise_and_volume():
    noise = np.random.default_rng(0).normal(size=RATE)
    assert check(0.1 * noise, RATE, [1]).ok is None
    clip = recording([2])
    assert check(0.02 * clip, RATE, [2]).ok is True
    assert check(clip + 0.002 * np.resize(noise, len(clip)), RATE, [2]).ok is True


def test_stereo_and_unreadable_files(tmp_path):
    clip = tmp_path / "stereo.wav"
    write_wav(clip, 0.9 * recording([4]), channels=2)
    assert main([str(clip), "--hanzi", "骂", "--pinyin", "mà"]) == 0
    clip.write_bytes(b"not audio")
    assert main([str(clip), "--hanzi", "骂", "--pinyin", "mà"]) == 3


def test_cli_exit_codes(tmp_path, capsys):
    clip = tmp_path / "clip.wav"
    write_wav(clip, 0.9 * recording([1, 2]))
    assert main([str(clip), "--hanzi", "妈，麻", "--pinyin", "mā má", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    assert main([str(clip), "--hanzi", "妈，骂", "--pinyin", "mā mà"]) == 1
    assert main([str(clip), "--hanzi", "妈", "--pinyin", "mā"]) == 2
    assert main([str(clip), "--hanzi", "妈", "--pinyin", "mā má"]) == 3
    assert main([str(tmp_path / "missing.wav"), "--hanzi", "妈", "--pinyin", "mā"]) == 3


def test_batch_reports_every_file(tmp_path, capsys):
    write_wav(tmp_path / "good.wav", 0.9 * recording([1]))
    write_wav(tmp_path / "bad.wav", 0.9 * recording([1, 4]))
    manifest = tmp_path / "clips.csv"
    header = "file,hanzi,pinyin\n"
    good, bad = "good.wav,妈,mā\n", "bad.wav,妈麻,mā má\n"

    manifest.write_text(header + good, encoding="utf-8-sig")  # as saved by Excel
    assert main(["--batch", str(manifest)]) == 0
    manifest.write_text(header + good + bad, encoding="utf-8")
    assert main(["--batch", str(manifest)]) == 1
    assert "bad.wav: tone mismatch, syllable 2" in capsys.readouterr().out
    manifest.write_text(header + "missing.wav,妈,mā\n" + bad + good, encoding="utf-8")
    assert main(["--batch", str(manifest), "--json"]) == 3
    report = json.loads(capsys.readouterr().out)
    assert "error" in report[0]
    assert [entry["ok"] for entry in report[1:]] == [False, True]
    manifest.write_text("name,text\n", encoding="utf-8")
    assert main(["--batch", str(manifest)]) == 3


@pytest.mark.parametrize("argv", [[], ["clip.wav"], ["clip.wav", "--batch", "clips.csv"]])
def test_incomplete_arguments_are_rejected(argv):
    with pytest.raises(SystemExit):
        main(argv)


def test_creaky_break_inside_tone_3_is_not_a_second_syllable():
    start = syllable(3, contour=[0, -4, -7])
    end = syllable(3, contour=[2, 3.5, 5])
    noise = np.random.default_rng(0).normal(size=int(0.2 * RATE))
    silence = np.zeros(int(0.1 * RATE))
    creaky = np.concatenate([silence, start, 0.01 * noise, end, silence])
    assert check(creaky, RATE, [3]).ok is True
    assert check(creaky, RATE, [1]).ok is False
    paused = np.concatenate([silence, start, 0 * noise, end, silence])
    assert check(paused, RATE, [3]).ok is None


def test_fast_fall_of_a_high_voice_is_followed():
    # 22 semitones in 150 ms
    clip = recording([4], base=450.0, seconds=0.3, contour=[0, 0, -22])
    result = check(clip, RATE, [4])
    assert result.ok is True
    assert result.syllables[0].shape.fall > 12


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
@pytest.mark.parametrize("name", ["clip.flac", "clip.ogg", "-odd name.flac", "24bit.wav"])
def test_other_formats_are_read_with_ffmpeg(tmp_path, monkeypatch, name):
    source = tmp_path / "source.wav"
    write_wav(source, 0.9 * recording([4]))
    codec = ["-c:a", "pcm_s24le"] if name.endswith(".wav") else []
    command = ["ffmpeg", "-v", "error", "-i", str(source), *codec, str(tmp_path / name)]
    subprocess.run(command, check=True)
    monkeypatch.chdir(tmp_path)
    samples, rate = read_audio(name)
    assert check(samples, rate, [4]).ok is True


def test_helpful_error_without_ffmpeg(tmp_path, monkeypatch):
    clip = tmp_path / "clip.mp3"
    clip.write_bytes(b"not audio")
    monkeypatch.setattr(shutil, "which", lambda name: None)
    with pytest.raises(ValueError, match="install ffmpeg"):
        read_audio(clip)
    with pytest.raises(FileNotFoundError):
        read_audio(tmp_path / "missing.mp3")


def test_abrupt_register_break_is_part_of_the_syllable():
    # level, then 5 semitones up from one frame to the next, as in some tone 2 clips
    time = np.arange(int(0.3 * RATE)) / RATE
    curve = np.where(time < 0.2, 0.0, 5.0 + 20 * (time - 0.2))
    phase = 2 * np.pi * np.cumsum(220 * 2 ** (curve / 12)) / RATE
    voice = 0.3 * sum(np.sin(k * phase) / k for k in range(1, 6))
    silence = np.zeros(RATE // 4)
    clip = np.concatenate([silence, voice, silence])
    assert check(clip, RATE, [2]).ok is True
    assert check(clip, RATE, [1]).ok is False
