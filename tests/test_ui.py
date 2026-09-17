import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication
from portaserial.app import Window


def pump(app, condition, timeout=3):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        app.processEvents()
        if condition():
            return
        time.sleep(.01)
    raise AssertionError("UI condition was not reached")


def test_simulator_ui_send_theme_and_clean_shutdown():
    app = QApplication.instance() or QApplication([])
    window = Window()
    window.show()
    try:
        window.connect_button.click()
        pump(app, lambda: window.ready and len(window.records) > 0)
        window.command.setText("STATUS")
        window.send_button.click()
        pump(app, lambda: any(r[1] == "TX" for r in window.records))
        assert window.channel.count() == 2
        assert window.reading.text() != "—"
        window.mode.setCurrentText("HEX")
        assert "53 54 41 54 55 53" in window.terminal.toPlainText()
        window.theme.click()
        assert not window.dark
        window.close()
        pump(app, lambda: window.worker is None)
        assert not window.isVisible()
    finally:
        if window.worker:
            window.worker.stop()
            window.worker.join(2)
        window.close()
