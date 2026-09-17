import csv
import io

import pytest

from portaserial.core import LineBuffer, display_bytes, encode_command, export_csv, measurement


def test_fragmentation_crlf_and_multiple_frames():
    parser = LineBuffer()
    assert parser.feed(b"temperat") == []
    assert parser.feed(b"ura=25.4\r") == []
    assert parser.feed(b"\ntensao=3.3\nnext") == [b"temperatura=25.4", b"tensao=3.3"]
    assert parser.feed(b"\n") == [b"next"]


def test_oversized_frame_is_discarded_and_parser_recovers():
    parser = LineBuffer(limit=8)
    assert parser.feed(b"x" * 100000) == []
    assert len(parser.pending) == 0
    assert parser.feed(b"=123\nok=1\n") == [b"ok=1"]
    assert parser.dropped == 1


@pytest.mark.parametrize("text", ["a=NaN", "a=inf", "a=1e999", "a=1e101", "abc", "x=2<script>"])
def test_invalid_measurements(text):
    assert measurement(text) is None


def test_negative_exponent_and_command_encoding():
    assert measurement("volts=-2.5e-3") == ("volts", -.0025)
    assert encode_command("41 00 FF", "HEX", "Nenhum") == b"A\x00\xff"
    assert encode_command("STATUS", "ASCII", "CRLF") == b"STATUS\r\n"
    for text in ["F", "ZZ", " "]:
        with pytest.raises(ValueError):
            encode_command(text, "HEX")
    with pytest.raises(ValueError):
        encode_command("olá")


def test_export_preserves_binary_and_neutralizes_formula():
    stream = io.StringIO()
    export_csv(stream, [("2026-09-17T10:00Z", "RX", b"=1+1\x00\xff")])
    rows = list(csv.reader(io.StringIO(stream.getvalue())))
    assert bytes.fromhex(rows[1][2]) == b"=1+1\x00\xff"
    assert rows[1][3].startswith("'=1+1")
    assert display_bytes(b"<b>\x1b", "ASCII") == "<b>\\x1B"
