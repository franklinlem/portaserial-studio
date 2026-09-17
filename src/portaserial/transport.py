"""Bounded queues; serial access belongs exclusively to the worker thread."""
import math
import queue
import threading
import time
from datetime import datetime, timezone

import serial


class Transport(threading.Thread):
    def __init__(self, port, settings=None):
        super().__init__(daemon=True)
        self.port = port
        self.settings = settings or {}
        self.events = queue.Queue(maxsize=512)
        self.commands = queue.Queue(maxsize=32)
        self.stop_event = threading.Event()
        self.error = None
        self.dropped = 0

    def emit(self, kind, payload):
        if self.error is not None:
            return
        try:
            self.events.put_nowait((kind, datetime.now(timezone.utc).isoformat(timespec="milliseconds"), payload))
        except queue.Full:
            self.dropped += 1
            self.error = "A captura foi interrompida porque a fila encheu. Os dados restantes podem estar incompletos. Exporte a sessão antes de reconectar."
            self.stop_event.set()

    def send(self, payload):
        self.commands.put_nowait(payload)

    def stop(self):
        self.stop_event.set()

    def run(self):
        connection = None
        try:
            if self.port != "simulator":
                # Only local ports and an explicit loopback test endpoint are allowed.
                if "://" in self.port and self.port != "loop://":
                    raise ValueError("Somente portas locais são permitidas.")
                connection = serial.serial_for_url(self.port, timeout=0.05, write_timeout=0.25, **self.settings)
            self.emit("connected", b"")
            tick = 0
            next_sample = time.monotonic()
            while not self.stop_event.is_set():
                try:
                    command = self.commands.get_nowait()
                except queue.Empty:
                    command = None
                if command is not None:
                    if connection is not None:
                        written = connection.write(command)
                        if written != len(command):
                            raise serial.SerialTimeoutException("Envio incompleto; comando não reenviado.")
                    self.emit("TX", command)
                    if connection is None:
                        self.emit("RX", b"SIM: " + command)
                if connection is not None:
                    data = connection.read(min(max(connection.in_waiting, 1), 4096))
                    if data:
                        self.emit("RX", data)
                else:
                    if time.monotonic() >= next_sample:
                        tick += 1
                        data = f"temperatura={25 + 2 * math.sin(tick / 12):.2f}\ntensao={3.3 + .08 * math.sin(tick / 7):.3f}\n"
                        self.emit("RX", data.encode("ascii"))
                        next_sample = time.monotonic() + 0.2
                    self.stop_event.wait(0.02)
        except (serial.SerialException, OSError, ValueError) as exc:
            self.error = str(exc)
        finally:
            if connection is not None:
                connection.close()
