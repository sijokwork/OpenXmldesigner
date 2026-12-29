"""Qt preview controls and optional backend boundary."""
from typing import Protocol
from PySide6.QtWidgets import QComboBox, QInputDialog, QLabel, QPushButton, QWidget, QHBoxLayout


class PreviewProvider(Protocol):
    def request(self, xaml: str, width: int, height: int, theme: str, completed) -> None:
        """Deliver a rendered image or an error via completed without blocking."""


class Screens(QWidget):
    def __init__(self, view):
        super().__init__()
        self.view = view
        self.preset = QComboBox()
        self.preset.addItems(["Document", "800 × 480", "1024 × 768", "1280 × 800", "1366 × 768", "1920 × 1080", "2560 × 1440"])
        custom = QPushButton("Custom…")
        self.theme = QComboBox()
        self.theme.addItems(["Document background", "Light", "Dark"])
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        for widget in (QLabel("Qt approximation"), self.preset, custom, self.theme):
            layout.addWidget(widget)
        self.preset.currentTextChanged.connect(self.apply)
        self.theme.currentTextChanged.connect(self.apply)
        custom.clicked.connect(self.custom)

    def custom(self):
        width, ok = QInputDialog.getInt(self, "Preview", "Width", 1280, 100, 16384)
        if ok:
            height, ok = QInputDialog.getInt(self, "Preview", "Height", 720, 100, 16384)
            if ok:
                self.preset.addItem(f"{width} × {height}")
                self.preset.setCurrentIndex(self.preset.count()-1)

    def apply(self):
        scene = self.view.scene_ref
        scene.screen_size = tuple(map(int, self.preset.currentText().split(" × "))) if self.preset.currentIndex() else None
        scene.paper_override = [None, "#ffffff", "#172132"][self.theme.currentIndex()]
        if scene._document:
            scene.refresh_from_document()
            self.view.fit_canvas()


class QtPreview:
    """In-process rendering for the existing read-only view."""
    def __init__(self, view):
        self.view = view

    def request(self, xaml, width, height, theme, completed):
        from designer.backends.wpf.parser import WpfParser
        scene = self.view.scene_ref
        scene.screen_size = (width, height)
        scene.paper_override = "#172132" if theme=="Dark" else "#ffffff"
        self.view.load_document(WpfParser().parse(xaml))
        self.view.fit_canvas()
        completed(self.view.grab(), [], None)


class WindowsPreview:
    def __init__(self, owner, executable):
        from PySide6.QtCore import QProcess
        self.executable = executable
        self.job = QProcess(owner)
        self.job.finished.connect(self.finished)
        self.job.errorOccurred.connect(self.failed)
        self.callback = None

    def failed(self, *_):
        if self.callback:
            callback, self.callback = self.callback, None
            callback(None, [], self.job.errorString())

    def request(self, xaml, width, height, theme, completed):
        import json
        from PySide6.QtCore import QTimer, QProcess
        if self.callback or self.job.state() != QProcess.NotRunning:
            return
        self.callback = completed
        self.job.start(str(self.executable), [])
        self.job.write(json.dumps(dict(version=1,xaml=xaml,width=width,height=height,theme=theme)).encode()+b"\n")
        self.job.closeWriteChannel()
        QTimer.singleShot(15000, self.job, lambda: self.job.kill() if self.callback is completed else None)

    def finished(self, *_):
        import json
        from base64 import b64decode
        from PySide6.QtGui import QPixmap
        if not self.callback:
            return
        callback, self.callback = self.callback, None
        try:
            response = json.loads(bytes(self.job.readAllStandardOutput()))
            if response["version"] != 1 or "error" in response:
                raise ValueError(response.get("error","Unknown preview protocol"))
            pixmap = QPixmap()
            if not pixmap.loadFromData(b64decode(response["png"]), "PNG"):
                raise ValueError("Invalid image")
            callback(pixmap, response["bounds"], None)
        except (ValueError, TypeError, KeyError) as exc:
            callback(None, [], str(exc))


def provider(view, native=False):
    import sys
    from pathlib import Path
    exe = Path(__file__).parent/"windows/bin/Release/net8.0-windows/DesignerPreview.exe"
    if native and sys.platform == "win32" and exe.is_file():
        return WindowsPreview(view, exe)
    return QtPreview(view)


def snapshot(host):
    from PySide6.QtWidgets import QDialog, QVBoxLayout, QMessageBox
    from PySide6.QtCore import Qt
    from designer.canvas.design_view import DesignView
    dialog = QDialog(host)
    layout = QVBoxLayout(dialog)
    view = DesignView(dialog)
    view.resize(860, 530)
    view.scene_ref.preview = True
    view.set_grid_visible(False)
    view.setInteractive(False)
    view.hide()
    engine = provider(view, True)
    native = isinstance(engine, WindowsPreview)
    if native and QMessageBox.question(host, "Native preview", "Run the locally built preview executable for this trusted document?", defaultButton=QMessageBox.No) != QMessageBox.Yes:
        dialog.deleteLater()
        return
    dialog.setWindowTitle("Windows WPF • restricted controls" if native else "Qt approximation • native host unavailable")
    label = QLabel("Rendering…")
    label.setTextFormat(Qt.PlainText)
    layout.addWidget(label)
    def display(image, bounds, error):
        if error:
            label.setText(error)
        else:
            label.setPixmap(image.scaled(900, 600, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            label.setToolTip(f"{len(bounds)} native control bounds returned")
    width, height = host.screens.view.scene_ref.screen_size if getattr(host.screens.view.scene_ref,"screen_size",None) else host.design_view.scene_ref.canvas_item.rect().size().toTuple()
    engine.request(host.serializer.serialize_document(host.document), int(width), int(height), host.screens.theme.currentText(), display)
    dialog.exec()
    if native:
        engine.job.kill()
    dialog.deleteLater()
