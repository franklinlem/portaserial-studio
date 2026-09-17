"""Native desktop UI. All device I/O runs outside the Qt event loop."""
import queue
import sys
from collections import deque

from PySide6.QtCore import QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFileDialog, QFormLayout, QFrame,
    QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMessageBox, QPlainTextEdit,
    QPushButton, QSplitter, QVBoxLayout, QWidget,
)
from serial.tools import list_ports

from .core import LineBuffer, display_bytes, encode_command, export_csv, measurement
from .transport import Transport


class Plot(QWidget):
    def __init__(self):
        super().__init__()
        self.points = []
        self.dark = True
        self.setMinimumSize(300, 240)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = self.rect().adjusted(62, 25, -22, -40)
        ink = QColor("#9bacbf" if self.dark else "#435369")
        p.setPen(QPen(QColor("#293c50" if self.dark else "#d1dce6"), 1))
        for i in range(5):
            y = box.top() + box.height() * i / 4
            p.drawLine(QPointF(box.left(), y), QPointF(box.right(), y))
        if len(self.points) < 2:
            p.setPen(ink)
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, "Aguardando medições…")
            return
        low, high = min(self.points), max(self.points)
        padding = max((high - low) * .12, abs(high) * .001, .01)
        low, high = low - padding, high + padding
        p.setPen(ink)
        for i in range(5):
            y = box.top() + box.height() * i / 4
            p.drawText(2, int(y + 4), f"{high - (high-low)*i/4:.4g}")
        path = QPainterPath()
        for i, value in enumerate(self.points):
            point = QPointF(box.left() + i * box.width() / (len(self.points)-1), box.bottom() - (value-low)/(high-low)*box.height())
            path.moveTo(point) if i == 0 else path.lineTo(point)
        p.setPen(QPen(QColor("#32d8c6" if self.dark else "#008575"), 2.5))
        p.drawPath(path)
        p.setPen(ink)
        p.drawText(box.left(), box.bottom() + 28, f"Últimas {len(self.points)} amostras • ordem de chegada")


def combo(items):
    widget = QComboBox()
    widget.addItems(items)
    return widget


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.worker = None
        self.ready = False
        self.dark = True
        self.closing = False
        self.records = deque(maxlen=10000)
        self.samples = {}
        self.parser = LineBuffer()
        self.received = self.transmitted = 0
        self.setWindowTitle("PortaSerial Studio • v0.1.0")
        self.resize(1240, 780)
        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(24, 20, 24, 16)
        layout.setSpacing(18)
        header = QHBoxLayout()
        title = QLabel("∿  PortaSerial Studio")
        title.setObjectName("title")
        header.addWidget(title)
        header.addStretch()
        header.addWidget(QLabel("FRANKLEM  /  ENGENHARIA"))
        self.theme = QPushButton("Modo claro")
        self.theme.clicked.connect(self.toggle_theme)
        header.addWidget(self.theme)
        layout.addLayout(header)
        subtitle = QLabel("Seu laboratório serial. Local, simples e sob seu controle.")
        layout.addWidget(subtitle)
        splitter = QSplitter()
        layout.addWidget(splitter, 1)

        side = QFrame()
        side.setObjectName("panel")
        side.setMinimumWidth(220)
        side.setMaximumWidth(310)
        form = QVBoxLayout(side)
        form.setContentsMargins(18, 18, 18, 18)
        form.addWidget(QLabel("01  /  CONEXÃO"))
        fields = QFormLayout()
        fields.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        self.port = QComboBox()
        self.refresh = QPushButton("Atualizar portas")
        self.refresh.clicked.connect(self.refresh_ports)
        self.baud = combo(["9600", "19200", "38400", "57600", "115200", "230400"])
        self.baud.setCurrentText("115200")
        self.bits = combo(["8", "7", "6", "5"])
        self.parity = combo(["N", "E", "O"])
        self.stop_bits = combo(["1", "2"])
        self.flow = combo(["Nenhum", "RTS/CTS", "XON/XOFF"])
        for label, widget in [("Origem", self.port), ("Velocidade (baud)", self.baud), ("Bits de dados", self.bits), ("Paridade", self.parity), ("Bits de parada", self.stop_bits), ("Controle de fluxo", self.flow)]:
            fields.addRow(label, widget)
        form.addLayout(fields)
        form.addWidget(self.refresh)
        self.connect_button = QPushButton("Conectar")
        self.connect_button.setObjectName("primary")
        self.connect_button.clicked.connect(self.toggle_connection)
        form.addWidget(self.connect_button)
        self.state = QLabel("●  Desconectado")
        self.state.setWordWrap(True)
        form.addWidget(self.state)
        form.addStretch()
        note = QLabel("SIMULADOR\nDados sintéticos para explorar o app sem conectar um dispositivo.\n\nPortas reais usam as configurações acima.")
        note.setWordWrap(True)
        form.addWidget(note)
        splitter.addWidget(side)

        terminal_panel = QFrame()
        terminal_panel.setObjectName("panel")
        term = QVBoxLayout(terminal_panel)
        term.setContentsMargins(18, 18, 18, 18)
        tools = QHBoxLayout()
        tools.addWidget(QLabel("02  /  TERMINAL"))
        tools.addStretch()
        self.mode = combo(["ASCII", "HEX"])
        self.mode.currentTextChanged.connect(self.render_records)
        tools.addWidget(self.mode)
        self.timestamps = QCheckBox("Horário")
        self.timestamps.setChecked(True)
        self.timestamps.toggled.connect(self.render_records)
        tools.addWidget(self.timestamps)
        term.addLayout(tools)
        self.terminal = QPlainTextEdit()
        self.terminal.setReadOnly(True)
        self.terminal.setMaximumBlockCount(2000)
        self.terminal.setFont(QFont("DejaVu Sans Mono", 10))
        term.addWidget(self.terminal, 1)
        term.addWidget(QLabel("Enviar comando  /  Enter"))
        self.command = QLineEdit()
        self.command.setPlaceholderText("Ex.: STATUS ou 53 54 41 54 55 53")
        self.command.setMaxLength(8192)
        self.command.returnPressed.connect(self.send)
        term.addWidget(self.command)
        sending = QHBoxLayout()
        self.send_mode = combo(["ASCII", "HEX"])
        self.ending = combo(["LF", "CRLF", "CR", "Nenhum"])
        self.send_button = QPushButton("Enviar")
        self.send_button.setEnabled(False)
        self.send_button.clicked.connect(self.send)
        sending.addWidget(self.send_mode)
        sending.addWidget(self.ending)
        sending.addWidget(self.send_button)
        term.addLayout(sending)
        splitter.addWidget(terminal_panel)

        measures = QFrame()
        measures.setObjectName("panel")
        metrics = QVBoxLayout(measures)
        metrics.setContentsMargins(18, 18, 18, 18)
        metrics.addWidget(QLabel("03  /  MEDIÇÕES"))
        self.channel = QComboBox()
        self.channel.currentTextChanged.connect(self.update_plot)
        metrics.addWidget(self.channel)
        self.reading = QLabel("—")
        self.reading.setObjectName("reading")
        metrics.addWidget(self.reading)
        metrics.addWidget(QLabel("Formato: nome=valor seguido de LF"))
        self.plot = Plot()
        metrics.addWidget(self.plot, 1)
        self.export_button = QPushButton("Exportar sessão CSV")
        self.export_button.clicked.connect(self.export)
        metrics.addWidget(self.export_button)
        clear = QPushButton("Limpar sessão…")
        clear.clicked.connect(self.clear)
        metrics.addWidget(clear)
        retention = QLabel("Memória: 10.000 blocos • gráfico: 300 amostras por canal. Exportação inclui RX/TX e bytes em hexadecimal.")
        retention.setWordWrap(True)
        metrics.addWidget(retention)
        splitter.addWidget(measures)
        splitter.setSizes([240, 570, 380])
        self.footer = QLabel("Processamento local • Sem telemetria • Por Franklin Martins")
        layout.addWidget(self.footer)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(50)
        self.refresh_ports()
        self.apply_theme()

    def refresh_ports(self):
        selected = self.port.currentData()
        self.port.clear()
        self.port.addItem("Simulador (dados sintéticos)", "simulator")
        for device in list_ports.comports():
            self.port.addItem(f"{device.device} — {device.description}", device.device)
        index = self.port.findData(selected)
        if index >= 0:
            self.port.setCurrentIndex(index)

    def configuration_enabled(self, enabled):
        for widget in [self.port, self.baud, self.bits, self.parity, self.stop_bits, self.flow, self.refresh]:
            widget.setEnabled(enabled)

    def toggle_connection(self):
        if self.worker is not None:
            self.ready = False
            self.send_button.setEnabled(False)
            self.worker.stop()
            self.connect_button.setEnabled(False)
            self.state.setText("●  Desconectando…")
            return
        # A fresh connection never joins partial frames from another device.
        if self.records:
            answer = QMessageBox.question(self, "Nova sessão", "Uma nova conexão limpa a sessão em memória. Já exportou os dados que deseja guardar?", QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                return
        self.reset_data()
        settings = dict(baudrate=int(self.baud.currentText()), bytesize=int(self.bits.currentText()), parity=self.parity.currentText(), stopbits=int(self.stop_bits.currentText()), rtscts=self.flow.currentText() == "RTS/CTS", xonxoff=self.flow.currentText() == "XON/XOFF")
        self.worker = Transport(self.port.currentData(), settings)
        self.configuration_enabled(False)
        self.state.setText("●  Conectando…")
        self.connect_button.setText("Desconectar")
        self.worker.start()

    def send(self):
        if self.worker is None or not self.ready:
            return
        try:
            self.worker.send(encode_command(self.command.text(), self.send_mode.currentText(), self.ending.currentText()))
        except (ValueError, queue.Full) as exc:
            QMessageBox.warning(self, "Não foi possível enviar", str(exc) or "Fila de envio cheia; aguarde.")

    def format_record(self, record):
        stamp, direction, payload = record
        prefix = f"[{stamp[11:23]} UTC] " if self.timestamps.isChecked() else ""
        return f"{prefix}{direction}  {display_bytes(payload, self.mode.currentText())}"

    def poll(self):
        worker = self.worker
        if worker is None:
            return
        lines = []
        for _ in range(128):
            try:
                kind, stamp, payload = worker.events.get_nowait()
            except queue.Empty:
                break
            if kind == "connected":
                self.ready = not worker.stop_event.is_set()
                self.send_button.setEnabled(self.ready)
                self.state.setText("●  Simulador ativo" if worker.port == "simulator" else "●  Conectado")
                continue
            record = (stamp, kind, payload)
            self.records.append(record)
            lines.append(self.format_record(record))
            if kind == "TX":
                self.transmitted += len(payload)
            else:
                self.received += len(payload)
                for line in self.parser.feed(payload):
                    item = measurement(line.decode("ascii", errors="replace"))
                    if item is not None:
                        name, value = item
                        if name not in self.samples and len(self.samples) < 32:
                            self.samples[name] = deque(maxlen=300)
                            self.channel.addItem(name)
                        if name in self.samples:
                            self.samples[name].append(value)
        if lines:
            self.terminal.appendPlainText("\n".join(lines))
        self.update_plot()
        self.footer.setText(f"Local • RX {self.received:,} B / TX {self.transmitted:,} B • Perdas: {worker.dropped} blocos / {self.parser.dropped} linhas longas • Memória: {len(self.records)}/10.000 blocos")
        if not worker.is_alive() and worker.events.empty():
            self.worker = None
            self.ready = False
            self.send_button.setEnabled(False)
            self.configuration_enabled(True)
            self.connect_button.setText("Conectar")
            self.connect_button.setEnabled(True)
            self.state.setText("●  Erro de conexão" if worker.error else "●  Desconectado")
            if worker.error:
                QMessageBox.warning(self, "Conexão serial", worker.error)
            if self.closing:
                self.close()

    def render_records(self, *_):
        self.terminal.setPlainText("\n".join(self.format_record(r) for r in list(self.records)[-2000:]))

    def update_plot(self, *_):
        values = list(self.samples.get(self.channel.currentText(), []))
        self.reading.setText(f"{values[-1]:.5g}" if values else "—")
        self.plot.points = values
        self.plot.update()

    def export(self):
        if not self.records:
            QMessageBox.information(self, "Exportar", "Conecte uma porta ou o simulador para iniciar uma sessão.")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Exportar últimos 10.000 blocos da sessão", "sessao-serial.csv", "CSV (*.csv)")
        if path:
            try:
                with open(path, "w", encoding="utf-8-sig", newline="") as stream:
                    export_csv(stream, self.records)
            except OSError as exc:
                QMessageBox.warning(self, "Falha ao exportar", str(exc))

    def reset_data(self):
        self.records.clear()
        self.samples.clear()
        self.channel.clear()
        self.parser = LineBuffer()
        self.received = self.transmitted = 0
        self.terminal.clear()
        self.update_plot()

    def clear(self):
        if QMessageBox.question(self, "Limpar sessão", "Apagar terminal e medições da memória? Arquivos exportados serão preservados.", QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes:
            self.reset_data()

    def toggle_theme(self):
        self.dark = not self.dark
        self.apply_theme()

    def apply_theme(self):
        bg, panel, field, ink, border = ("#0b1420", "#101f2e", "#09131e", "#e4edf5", "#2a4055") if self.dark else ("#eaf0f5", "#ffffff", "#f3f7fa", "#192e40", "#b6c8d5")
        self.setStyleSheet(f"""
            QWidget {{ background:{bg}; color:{ink}; font-size:13px; }}
            QFrame#panel {{ background:{panel}; border:1px solid {border}; border-radius:9px; }}
            QFrame#panel QLabel {{ background:transparent; }}
            QLabel#title {{ font-size:27px; font-weight:700; }}
            QLabel#reading {{ font-size:44px; font-weight:700; color:{'#32d8c6' if self.dark else '#008575'}; }}
            QLineEdit, QComboBox, QPlainTextEdit {{ background:{field}; border:1px solid {border}; border-radius:5px; padding:8px; selection-background-color:#147f78; }}
            QPushButton {{ background:{panel}; border:1px solid {border}; border-radius:5px; padding:9px; }}
            QPushButton:hover {{ border-color:#32d8c6; }}
            QPushButton#primary {{ background:#32d8c6; color:#082421; font-weight:700; }}
            QPushButton:disabled, QComboBox:disabled {{ color:#718397; }}
            QSplitter::handle {{ background:{bg}; width:12px; }}
        """)
        self.theme.setText("Modo claro" if self.dark else "Modo escuro")
        self.plot.dark = self.dark
        self.plot.update()

    def closeEvent(self, event):
        if self.worker is not None:
            self.closing = True
            self.ready = False
            self.send_button.setEnabled(False)
            self.connect_button.setEnabled(False)
            self.worker.stop()
            event.ignore()
        else:
            event.accept()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("PortaSerial Studio")
    app.setOrganizationName("Franklem")
    app.setStyle("Fusion")
    window = Window()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
