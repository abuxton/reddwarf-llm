"""Tests for SRT subtitle parsing."""

from reddwarf.corpus.srt import Cue, format_timestamp, parse_srt


def _srt(*blocks: str) -> str:
    return "\n\n".join(blocks) + "\n"


def test_parse_basic() -> None:
    text = _srt(
        "1\n00:00:01,000 --> 00:00:02,500\nHello there,\nship's computer.",
        "2\n00:00:03,000 --> 00:00:04,000\nHello yourself.",
    )
    cues = parse_srt(text)
    assert cues == [
        Cue(start_ms=1_000, end_ms=2_500, text="Hello there, ship's computer."),
        Cue(start_ms=3_000, end_ms=4_000, text="Hello yourself."),
    ]


def test_parse_strips_bom_and_crlf() -> None:
    text = (
        "\ufeff1\r\n00:00:01,000 --> 00:00:02,000\r\nFirst line\r\n\r\n"
        "2\r\n00:00:03,000 --> 00:00:04,000\r\nSecond\r\n"
    )
    cues = parse_srt(text)
    assert [c.text for c in cues] == ["First line", "Second"]


def test_parse_removes_stage_directions() -> None:
    text = _srt(
        '1\n00:00:01,000 --> 00:00:02,000\n(DRAMATIC "2001"-TYPE MUSIC)',
        "2\n00:00:03,000 --> 00:00:04,000\nHello (SIGHS) there",
        "3\n00:00:05,000 --> 00:00:06,000\n(whispering) hi",
    )
    assert [c.text for c in parse_srt(text)] == ["Hello there", "(whispering) hi"]


def test_parse_song_markers() -> None:
    text = _srt("1\n00:00:01,000 --> 00:00:02,000\n# To Ganymede and Titan #")
    assert parse_srt(text)[0].text == "To Ganymede and Titan"


def test_parse_dialogue_turns() -> None:
    text = _srt(
        "1\n00:00:01,000 --> 00:00:02,000\n- I'm only humming!\n- Well, don't,\nnot in here."
    )
    assert parse_srt(text)[0].text == "I'm only humming!\nWell, don't, not in here."


def test_parse_skips_malformed_blocks() -> None:
    text = _srt(
        "1\n00:00:01,000 --> 00:00:02,000\nKept",
        "2\nno timestamp here\nDropped",
        "garbage",
        "3\n00:00:05,000 --> 00:00:06,000\nAlso kept",
    )
    assert [c.text for c in parse_srt(text)] == ["Kept", "Also kept"]


def test_parse_empty_input() -> None:
    assert parse_srt("") == []


def test_format_timestamp() -> None:
    assert format_timestamp(3_723_000) == "01:02:03"
    assert format_timestamp(65_040) == "00:01:05"
