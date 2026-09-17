import queue
import time

from portaserial.transport import Transport


def until(worker, predicate, timeout=3):
    events = []
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            events.append(worker.events.get(timeout=.1))
        except queue.Empty:
            pass
        if predicate(events):
            return events
    raise AssertionError(f"Timeout waiting for transport: {worker.error}; {events}")


def test_loopback_send_receive_and_stop():
    worker = Transport("loop://", {"baudrate": 115200})
    worker.start()
    try:
        until(worker, lambda events: any(e[0] == "connected" for e in events))
        worker.send(b"temperature=25\n")
        events = until(worker, lambda es: b"temperature=25\n" in b"".join(e[2] for e in es if e[0] == "RX"))
        assert any(e[0] == "TX" for e in events)
    finally:
        worker.stop()
        worker.join(2)
    assert not worker.is_alive()
    assert worker.error is None


def test_simulator_and_queue_limit():
    worker = Transport("simulator")
    worker.start()
    try:
        until(worker, lambda es: any(e[0] == "RX" and b"temperatura=" in e[2] for e in es))
    finally:
        worker.stop()
        worker.join(2)
    for _ in range(1000):
        worker.emit("RX", b"x")
    assert worker.events.qsize() == 512
    assert worker.dropped > 0


def test_network_transport_rejected():
    worker = Transport("socket://localhost:9999")
    worker.start()
    worker.join(2)
    assert "locais" in worker.error


def test_missing_device_reports_error():
    worker = Transport("/nonexistent/portaserial-test-device")
    worker.start()
    worker.join(2)
    assert not worker.is_alive()
    assert worker.error
