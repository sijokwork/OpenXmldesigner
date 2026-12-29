"""Explicit, reviewable selected-control edits via chat completions."""
import json
import difflib
from designer.core.operations import FIELDS, propose
from designer.core.commands import ReplaceRoot
from PySide6.QtWidgets import QButtonGroup, QRadioButton, QMenu, QHBoxLayout, QCheckBox, QSpinBox, QCompleter, QFileDialog, QMessageBox
from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QImageReader
import math
from xml.parsers.expat import ExpatError
import re

from PySide6.QtCore import QSettings
from designer.core.providers import PROVIDERS, ProviderManager, credentials
from PySide6.QtNetwork import QNetworkRequest, QNetworkReply
from PySide6.QtWidgets import (QComboBox, QFormLayout, QLineEdit, QPlainTextEdit,
    QPushButton, QWidget)




def parse_patch(text):
    patch = json.loads(text)
    if not isinstance(patch, dict) or not patch or len(patch) > 40:
        raise ValueError("Expected a JSON object with 1–40 properties")
    for key, value in patch.items():
        if not re.fullmatch(r"[A-Za-z_][\w.]*", key) or key.startswith("xmlns"):
            raise ValueError("Invalid property name")
        if not isinstance(value, (str, float, int)) or isinstance(value, float) and not math.isfinite(value):
            raise ValueError("Expected text, numbers or booleans")
    return patch


class AssistantPanel(QWidget):
    def __init__(self, window):
        super().__init__()
        self.host = window
        self.settings = QSettings("Designer", "XamlDesigner")
        self.network = ProviderManager(self)
        self.provider = QComboBox()
        self.provider.addItems(PROVIDERS)
        self.endpoint = QLineEdit()
        self.model = QLineEdit(placeholderText="Enter model or discover")
        self.reply = None
        self.stream = QCheckBox("Stream")
        self.modes = QButtonGroup(self)
        modes = QHBoxLayout()
        self.ask, review, self.auto = [QRadioButton(label) for label in ("Ask", "Review", "Auto-edit")]
        for button in (self.ask, review, self.auto):
            self.modes.addButton(button)
            modes.addWidget(button)
        review.setChecked(True)
        self.review_mode = review
        self.permissions = QPushButton("Auto-edit permissions")
        menu = QMenu(self)
        self.permissions.setMenu(menu)
        for name in ("MoveControl", "ResizeControl", "SetGridCell", "AddControl", "DuplicateControl"):
            item = menu.addAction(name)
            item.setCheckable(True)
            item.setChecked(name in ("MoveControl", "ResizeControl"))
        self.ask_requested = False
        self.capabilities = {}
        self.vision = QCheckBox("Vision model")
        self.image = QPushButton("Send image…")
        self.image.setEnabled(False)
        self.vision.toggled.connect(self.image.setEnabled)
        self.image.clicked.connect(lambda: self.request(image=True))
        self.limit = QSpinBox()
        self.limit.setRange(1, 500)
        self.limit.setValue(50)
        self.limit.setToolTip("Maximum controls shared as type and layout context")
        self.discover = QPushButton("Test / models")
        self.discover.clicked.connect(lambda: self.request(discover=True))
        self.cancel = QPushButton("Cancel / reject")
        self.cancel.clicked.connect(self.reject)
        self.token = QLineEdit(echoMode=QLineEdit.Password, placeholderText="Optional, session only")
        self.prompt = QLineEdit(placeholderText="Describe a change to the selected element")
        self.send = QPushButton("Send instruction and layout")
        self.review = QPlainTextEdit(readOnly=True, placeholderText="Review proposed JSON here before applying")
        self.preview_button = QPushButton("Preview proposal")
        self.preview_button.clicked.connect(self.preview)
        self.apply_button = QPushButton("Apply reviewed changes")
        self.preview_button.setEnabled(False)
        self.apply_button.setEnabled(False)
        form = QFormLayout(self)
        for label, widget in [("Provider", self.provider), ("Endpoint", self.endpoint),
                              ("Model", self.model), ("API key", self.token), ("Edit", self.prompt)]:
            form.addRow(label, widget)
        self.keys = QComboBox()
        self.keys.addItems(["Environment", "Save key", "Load key", "Remove key"])
        button = QPushButton("Run key action")
        button.clicked.connect(self.key_action)
        form.addRow(self.keys, button)
        form.addRow("Context nodes", self.limit)
        form.addRow(self.discover, self.stream)
        form.addRow(self.vision, self.image)
        form.addRow(modes)
        form.addRow(self.permissions)
        for widget in (self.send, self.review, self.preview_button, self.apply_button, self.cancel):
            form.addRow(widget)
        self.provider.setItemText(0, "Local / Ollama")
        self.provider.setItemText(2, "Cloud / OpenAI")
        self.provider.currentTextChanged.connect(self.configure)
        self.endpoint.textChanged.connect(self.token.clear)
        self.model.textChanged.connect(self.update_vision)
        self.endpoint.textChanged.connect(self.reset_capabilities)
        self.ask.toggled.connect(self.reject)
        self.configure("Local")
        self.send.clicked.connect(self.request)
        self.apply_button.clicked.connect(self.apply)

    def reset_capabilities(self):
        self.capabilities.clear()
        self.update_vision()

    def update_vision(self):
        supported = self.capabilities.get(self.model.text())
        self.vision.setEnabled(supported is not False)
        self.vision.setChecked(supported is True)
        self.vision.setText({None:"Confirm vision", True:"Vision supported", False:"Text only"}[supported])

    def profile(self):
        return self.provider.currentText().split(" / ")[0]

    def key_action(self):
        try:
            url = self.network.endpoint(self.profile(), self.endpoint.text())
            self.token.setText(credentials(self.keys.currentText(), self.profile(), url.toString(), self.token.text()))
            self.host.statusBar().showMessage("Credential action complete", 3000)
        except ValueError as exc:
            self.host.statusBar().showMessage(str(exc), 6000)

    def configure(self, name):
        name = name.split(" / ")[0]
        self.vision.setChecked(False)
        self.review_mode.setChecked(True)
        self.token.clear()
        for field, default in zip(("endpoint", "model"), PROVIDERS[name]):
            getattr(self, field).setText(self.settings.value(name + "/" + field, default))

    def selected(self):
        return self.host.document.find_node(self.host.selection.primary_id) or self.host.document.root

    def reject(self):
        if self.reply:
            self.reply.abort()
        self.preview_button.setEnabled(False)
        self.apply_button.setEnabled(False)
        self.review.clear()

    def request(self, checked=False, discover=False, image=False):
        if self.reply:
            return
        self.preview_button.setEnabled(False)
        self.apply_button.setEnabled(False)
        try:
            url = self.network.endpoint(self.profile(), self.endpoint.text())
        except ValueError as exc:
            self.review.setPlainText(str(exc))
            return
        if not discover and (not self.prompt.text().strip() or not self.model.text().strip()):
            self.review.setPlainText("Enter a model and instruction.")
            return
        if self.token.text() and any(self.token.text() in field.text() for field in (self.model, self.endpoint)):
            self.review.setPlainText("Keep the API key out of the model name and URL.")
            return
        for field in ("endpoint", "model"):
            self.settings.setValue(self.provider.currentText().split(" / ")[0]+"/"+field, getattr(self, field).text())
        self.target = self.selected()
        self.before = self.host.serializer.serialize_document(self.host.document) if not discover else ""
        self.auto_requested = self.auto.isChecked()
        self.ask_requested = self.ask.isChecked()
        self.discovery = discover
        if not discover and self.host.xaml_editor_panel.editor.document().isModified():
            self.review.setPlainText("Apply or discard the source draft before proposing visual changes.")
            return
        prompt = self.prompt.text()
        if (self.token.text() and self.token.text() in prompt) or re.search(r"(?i)(password|api[_ -]?key|token|secret)\s*[:=]|sk-[a-zA-Z0-9_-]{10,}|Bearer\s+", prompt):
            self.review.setPlainText("Remove credentials from the instruction.")
            return
        layout = []
        self.context_ids = []
        pending = [self.host.document.root]
        while pending and len(layout) < self.limit.value():
            node = pending.pop()
            # Exclude names, content, binding expressions, arbitrary strings and file paths.
            dims = {k:v for k,v in node.properties.items() if k in ("Width", "Height", "Margin", "Grid.Row", "Grid.Column", "Canvas.Left", "Canvas.Top")
                    and re.fullmatch(r"[-0-9,. ]{1,40}", str(v))}
            self.context_ids.append(node.id)
            owner = self.context_ids.index(node.parent_id) if node.parent_id in self.context_ids else None
            layout.append(dict(id=str(len(layout)), parent=owner, type=node.type_name, dimensions=dims))
            pending.extend(reversed(node.children))
        context = dict(control=self.target.type_name, layout=layout, instruction=prompt)
        content = json.dumps(context)
        if image:
            if not self.vision.isChecked():
                return
            path, _ = QFileDialog.getOpenFileName(self, "Design reference", "", "Images (*.png *.jpg *.jpeg *.webp)")
            if not path:
                return
            picture = QImageReader(path).read()
            if picture.isNull():
                self.review.setPlainText("Cannot decode image.")
                return
            from PySide6.QtGui import QPixmap
            from PySide6.QtCore import Qt
            box = QMessageBox(self)
            box.setIconPixmap(QPixmap.fromImage(picture.scaled(340, 240, Qt.KeepAspectRatio)))
            box.setText(f"Send reference to {url.host()} for {self.model.text()}? Check for sensitive data.")
            box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
            box.setDefaultButton(QMessageBox.No)
            if box.exec() != QMessageBox.Yes:
                return
            buffer = QBuffer()
            buffer.open(QIODevice.WriteOnly)
            picture.scaledToWidth(min(1280, picture.width())).save(buffer, "PNG")
            encoded = bytes(buffer.data().toBase64()).decode()
            content = [{"type":"text", "text":content}, {"type":"image_url", "image_url":{"url":"data:image/png;base64,"+encoded}}]
        instructions = ("Return JSON only: an object with operations array or explanation string. Each operation has op and exactly the listed fields. "
                        "Use selection or root or a layout id string or a previously added alias for id and parent. Grid tracks example: "
                        '{"Row":["Auto","*"],"Column":["2*","*"]}. Prefer responsive Grid and StackPanel. '
                        "Use ReplaceXaml alone for a complete screen. Never add event handlers, code or external files. "+json.dumps(FIELDS))
        if image:
            instructions += " Infer sections, spacing, colours and typography from the image. Use responsive WPF containers."
        if self.ask_requested:
            instructions = 'Return only {"explanation":"..."} as JSON. Analyse layout without proposing edits.'
        data = dict(model=self.model.text(), stream=self.stream.isChecked(), messages=[
            dict(role="system", content=instructions), dict(role="user", content=content)])
        self.send.setEnabled(False)
        self.review.setPlainText("Waiting for response…")
        self.partial = b""
        self.chunks = []
        reply = self.network.submit(url, self.token.text(), None if discover else data)
        self.reply = reply
        if self.stream.isChecked() and not discover:
            reply.readyRead.connect(self.receive)
        reply.finished.connect(lambda: self.finished(reply))

    def receive(self):
        self.partial = (self.partial + bytes(self.reply.readAll())).lstrip()
        while self.partial.startswith(b"data:") and b"\n" in self.partial:
            line, self.partial = self.partial.split(b"\n", 1)
            self.partial = self.partial.lstrip()
            if line[5:].strip() == b"[DONE]":
                break
            try:
                part = json.loads(line[5:])["choices"][0]["delta"].get("content")
                if isinstance(part, str):
                    self.chunks.append(part)
            except (ValueError, KeyError, IndexError, TypeError, AttributeError):
                continue
        self.partial = self.partial.lstrip()
        if self.chunks:
            self.review.setPlainText("".join(self.chunks))

    def finished(self, reply):
        self.send.setEnabled(True)
        self.reply = None
        reply.deleteLater()
        try:
            if reply.error() != QNetworkReply.NoError:
                raise ValueError(f"{reply.attribute(QNetworkRequest.HttpStatusCodeAttribute)} {reply.errorString()}")
            if self.chunks:
                text = "".join(self.chunks)
            else:
                result = json.loads(self.partial + bytes(reply.readAll()))
                if self.discovery:
                    models = [m["id"] for m in result["data"]]
                    for m in result["data"]:
                        capabilities = m.get("input_modalities", m.get("capabilities"))
                        if isinstance(capabilities, list):
                            self.capabilities[m["id"]] = bool({"image","vision"} & set(capabilities))
                    self.update_vision()
                    self.model.setCompleter(QCompleter(models, self.model))
                    self.review.setPlainText("Available models\n"+"\n".join(models))
                    if models and not self.model.text():
                        self.model.setText(models[0])
                    return
                text = result["choices"][0]["message"]["content"]
            self.prepare(text)
        except (ExpatError, ValueError, KeyError, IndexError, TypeError, AttributeError, OverflowError, RecursionError) as exc:
            self.review.setPlainText(str(exc))

    def stale(self):
        return (self.selected() is not self.target or self.host.xaml_editor_panel.editor.document().isModified()
                or self.host.serializer.serialize_document(self.host.document) != self.before)

    def prepare(self, text):
        if self.stale():
            raise ValueError("Document changed. Request a new edit.")
        response = json.loads(text)
        if not isinstance(response, dict):
            raise ValueError("Expected a JSON proposal")
        if self.ask_requested or self.ask.isChecked():
            self.review.setPlainText(str(response.get("explanation", "Ask mode ignored proposed edits.")))
            return
        if "explanation" in response:
            self.review.setPlainText(str(response["explanation"]))
            return
        ops = response.get("operations")
        if ops is None:
            ops = [dict(op="UpdateProperty", id="selection", key=k, value=v) for k,v in parse_patch(text).items()]
        self.proposed, report = propose(self.host.document, self.target.id, ops, getattr(self, "context_ids", ()))
        from designer.core.document import DesignerDocument
        after = self.host.serializer.serialize_document(DesignerDocument(root=self.proposed))
        diff = difflib.unified_diff(self.before.splitlines(), after.splitlines(), "Design", "Proposal", lineterm="")
        self.review.setPlainText("\n".join([*report, *diff]))
        self.preview_button.setEnabled(after != self.before)
        self.apply_button.setEnabled(after != self.before)
        allowed = {a.text() for a in self.permissions.menu().actions() if a.isChecked()}
        # Replacing bindings or resources always needs explicit review.
        protected = any(line.startswith("-") and "{" in line for line in self.review.toPlainText().splitlines())
        if self.auto_requested and self.auto.isChecked() and not protected and not report and all(o["op"] in allowed for o in ops):
            self.apply()

    def preview(self):
        from PySide6.QtWidgets import QDialog, QVBoxLayout
        from designer.canvas.design_view import DesignView
        from designer.core.document import DesignerDocument
        dialog = QDialog(self)
        dialog.setWindowTitle("Proposed design • Qt approximation")
        dialog.resize(850, 560)
        view = DesignView()
        view.setInteractive(False)
        view.setAcceptDrops(False)
        view.set_grid_visible(False)
        view.scene_ref.preview = True
        QVBoxLayout(dialog).addWidget(view)
        view.load_document(DesignerDocument(root=self.proposed))
        dialog.exec()

    def apply(self):
        if self.ask.isChecked() or self.stale():
            self.review.setPlainText("Document changed. Request a new edit.")
        elif self.apply_button.isEnabled():
            self.host.undo_stack.do(ReplaceRoot(self.host.document, self.proposed))
            self.host._refresh_all(full_canvas=False)
        self.preview_button.setEnabled(False)
        self.apply_button.setEnabled(False)
