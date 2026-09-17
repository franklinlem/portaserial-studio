"""Parsing and export without GUI dependencies or filesystem side effects."""
import csv
import math
import re


class LineBuffer:
    """Frames LF/CRLF across reads; discards oversized lines until next LF."""

    def __init__(self, limit=8192):
        self.limit = limit
        self.pending = bytearray()
        self.discarding = False
        self.dropped = 0

    def feed(self, chunk):
        lines = []
        for byte in chunk:
            if byte == 10:
                if not self.discarding:
                    lines.append(bytes(self.pending).removesuffix(b"\r"))
                self.pending.clear()
                self.discarding = False
            elif not self.discarding:
                self.pending.append(byte)
                if len(self.pending) > self.limit:
                    self.pending.clear()
                    self.discarding = True
                    self.dropped += 1
        return lines


def encode_command(text, mode="ASCII", ending="LF"):
    if not text:
        raise ValueError("Digite um comando.")
    if len(text) > 8192:
        raise ValueError("Comando muito longo (máximo 8192 caracteres).")
    try:
        payload = bytes.fromhex(text) if mode == "HEX" else text.encode("ascii")
    except (ValueError, UnicodeEncodeError) as exc:
        raise ValueError("Use pares hexadecimais (ex.: 41 0A) ou caracteres ASCII válidos.") from exc
    if not payload:
        raise ValueError("O comando não pode conter apenas espaços em modo HEX.")
    return payload + {"Nenhum": b"", "LF": b"\n", "CR": b"\r", "CRLF": b"\r\n"}[ending]


def measurement(line):
    """Accept one name=value per line. Reject nonfinite/unreasonably large data."""
    match = re.fullmatch(r"\s*([\w.-]{1,48})\s*=\s*([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)\s*", line)
    if not match:
        return None
    value = float(match[2])
    return (match[1], value) if math.isfinite(value) and abs(value) <= 1e100 else None


def display_bytes(data, mode):
    if mode == "HEX":
        return data.hex(" ").upper()
    # Keep control bytes visible and prevent terminal escape interpretation.
    return "".join(chr(b) if 32 <= b <= 126 else f"\\x{b:02X}" for b in data)


def export_csv(stream, records):
    writer = csv.writer(stream)
    writer.writerow(["timestamp", "direcao", "hex", "ascii"])
    for stamp, direction, data in records:
        value = display_bytes(data, "ASCII")
        if value.startswith(("=", "+", "-", "@")):
            value = "'" + value  # Avoid spreadsheet formula execution.
        writer.writerow([stamp, direction, data.hex(" "), value])
