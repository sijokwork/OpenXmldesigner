"""Explicit, asynchronous .NET operations. Publish only reviewed project bytes."""
import json
import os
import re
import tempfile
from pathlib import Path
from difflib import unified_diff
from xml.etree import ElementTree as ET
from PySide6.QtCore import QProcess, QUrl, QUrlQuery
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest, QNetworkReply
from PySide6.QtWidgets import (QDialog, QFormLayout, QComboBox, QPushButton, QPlainTextEdit,
    QLineEdit, QMessageBox, QFileDialog)
from designer.core.recovery import digest, atomic_write


def metadata(name, version):
    if not all(re.fullmatch(r"[\w-][\w.+-]*", v) for v in (name, version)):
        raise ValueError("Enter a package and exact version")
    cache = Path(os.getenv("NUGET_PACKAGES") or Path.home()/".nuget/packages")
    folder = cache/name.lower()/version.lower()
    manifest = next(folder.glob("*.nuspec"), None)
    if not manifest:
        raise ValueError("No cached manifest for this version")
    root = ET.parse(manifest).getroot()
    return dict(dependencies=[e.attrib for e in root.findall(".//{*}dependency")],
                targets=[p.name for p in (folder/"lib").glob("*") if p.is_dir()],
                dictionaries=[str(p.relative_to(folder)) for p in folder.rglob("*.xaml")])


class Packages(QDialog):
    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.setWindowTitle("Project and NuGet • explicit actions only")
        self.resize(670, 500)
        self.project = QComboBox()
        self.project.addItems([str(p) for p in getattr(host.explorer, "graph", {}) if p.suffix.lower()==".csproj"])
        self.name = QLineEdit()
        self.version = QLineEdit()
        self.output = QPlainTextEdit(readOnly=True)
        self.network = QNetworkAccessManager(self)
        self.process = QProcess(self)
        self.process.setProcessChannelMode(QProcess.MergedChannels)
        self.process.finished.connect(self.done)
        self.process.errorOccurred.connect(lambda: self.output.setPlainText(self.process.errorString()))
        form = QFormLayout(self)
        form.addRow("Project", self.project)
        form.addRow("Package", self.name)
        form.addRow("Exact version", self.version)
        for label, slot in [("Inspect local version", self.inspect), ("Search nuget.org", self.search),
                            ("Evaluate trusted project", lambda: self.start("evaluate")),
                            ("Preview install / update", lambda: self.start("add")),
                            ("Preview removal", lambda: self.start("remove"))]:
            button = QPushButton(label)
            button.clicked.connect(slot)
            form.addRow(button)
        form.addRow(self.output)

    def inspect(self):
        try:
            self.output.setPlainText(json.dumps(metadata(self.name.text(), self.version.text()), indent=2))
        except (OSError, ValueError, ET.ParseError) as exc:
            self.output.setPlainText(str(exc))

    def search(self):
        url = QUrl("https://azuresearch-usnc.nuget.org/query")
        query = QUrlQuery()
        query.addQueryItem("q", self.name.text())
        query.addQueryItem("take", "10")
        url.setQuery(query)
        request = QNetworkRequest(url)
        request.setTransferTimeout(15000)
        reply = self.network.get(request)
        def received():
            reply.deleteLater()
            try:
                if reply.error() != QNetworkReply.NoError:
                    raise ValueError(reply.errorString())
                data = json.loads(bytes(reply.readAll()))["data"]
                lines = [p["id"]+"  "+", ".join(v["version"] for v in p["versions"][-10:]) for p in data]
                self.output.setPlainText("\n".join(lines) or "No packages found")
            except (ValueError, KeyError, TypeError) as exc:
                self.output.setPlainText(str(exc))
        reply.finished.connect(received)

    def start(self, action):
        if self.process.state() != QProcess.NotRunning:
            return
        path = Path(self.project.currentText())
        name, version = self.name.text(), self.version.text()
        if not path.is_file():
            self.output.setPlainText("Open a solution or project first. Static analysis remains available.")
            return
        if action != "evaluate" and not all(re.fullmatch(r"[\w-][\w.+-]*", v) for v in [name]+([version] if action=="add" else [])):
            self.output.setPlainText("Enter a valid package and exact version.")
            return
        if QMessageBox.question(self, "Trust project?", f".NET may execute project logic. Run {action} only if you trust {path} and its imports.",
                                defaultButton=QMessageBox.No) != QMessageBox.Yes:
            return
        self.path, self.action = path, action
        self.output.setPlainText("Running dotnet…")
        if action == "evaluate":
            self.process.setWorkingDirectory(str(path.parent))
            args = ["msbuild", str(path), "-getProperty:TargetFramework,TargetFrameworks,Configuration", "-getItem:PackageReference,ProjectReference"]
        else:
            try:
                self.tmp = tempfile.TemporaryDirectory()
                self.staged = Path(self.tmp.name)/path.name
                self.old = path.read_bytes()
                self.staged.write_bytes(self.old)
                self.process.setWorkingDirectory(self.tmp.name)
                args = [action, str(self.staged), "package", name]
                if action=="add":
                    args += ["--version", version, "--no-restore"]
            except OSError as exc:
                self.output.setPlainText(str(exc))
                return
        self.process.start("dotnet", args)

    def done(self, code, status):
        output = bytes(self.process.readAll()).decode(errors="replace")
        if code or self.action == "evaluate":
            self.output.setPlainText(output+("\nEvaluation needs recent MSBuild with -getProperty support. Use static mode." if code and self.action=="evaluate" else ""))
            return
        try:
            data = self.staged.read_bytes()
            ET.fromstring(data)
            diff = "\n".join(unified_diff(self.old.decode("utf-8-sig").splitlines(), data.decode("utf-8-sig").splitlines(), "Current", "Proposed", lineterm=""))
            self.output.setPlainText(diff or "No project change")
            if diff and QMessageBox.question(self, "Apply project change?", f"{self.path}\n{diff}\nNo package restore will run.", defaultButton=QMessageBox.No) == QMessageBox.Yes:
                atomic_write(self.path, data, digest(self.old))
                self.host.explorer.scan()
        except (OSError, ValueError, ET.ParseError) as exc:
            self.output.setPlainText(str(exc))
        finally:
            self.tmp.cleanup()

    def reject(self):
        if self.process.state() != QProcess.NotRunning:
            self.process.kill()
            return
        super().reject()
