import pytest

from tonelint import spoken_tones, written_tones


@pytest.mark.parametrize(
    "hanzi, pinyin, tones",
    [
        ("妈，麻，马，骂", "mā má mǎ mà", [1, 2, 3, 4]),
        ("妈麻马骂", "ma1 ma2 ma3 ma4", [1, 2, 3, 4]),
        ("谢谢", "xièxie", [4, 0]),
        ("对不起", "duìbuqǐ", [4, 0, 3]),
        ("你叫什么名字？", "nǐ jiào shénme míngzi", [3, 4, 2, 0, 2, 0]),
        ("西安", "Xī'ān", [1, 1]),
        ("女", "nǚ", [3]),
        ("绿", "lü4", [4]),
        ("嗯", "ńg", [2]),
    ],
)
def test_written_tones(hanzi, pinyin, tones):
    assert written_tones(hanzi, pinyin) == tones


@pytest.mark.parametrize(
    "hanzi, pinyin, tones",
    [
        ("你好", "nǐ hǎo", [2, 3]),
        ("我很好", "wǒ hěn hǎo", [2, 2, 3]),
        ("你，好", "nǐ hǎo", [3, 3]),
        ("不是", "bù shì", [2, 4]),
        ("不好", "bù hǎo", [4, 3]),
        ("一个", "yī gè", [2, 4]),
        ("一天", "yī tiān", [4, 1]),
        ("第一天", "dì yī tiān", [4, 1, 1]),
        ("一", "yī", [1]),
        ("一百", "yī bǎi", [4, 3]),
        ("一万", "yī wàn", [2, 4]),
        ("十一天", "shí yī tiān", [2, 1, 1]),
        ("一二三", "yī èr sān", [1, 4, 1]),
    ],
)
def test_spoken_tones_apply_sandhi(hanzi, pinyin, tones):
    assert spoken_tones(hanzi, pinyin) == tones


@pytest.mark.parametrize(
    "hanzi, pinyin",
    [("妈妈", "mā"), ("", "mā"), ("妈", ""), ("妈", "m\u0430")],  # \u0430: Cyrillic "а"
)
def test_misaligned_input_is_rejected(hanzi, pinyin):
    with pytest.raises(ValueError):
        written_tones(hanzi, pinyin)
