"""Source editing with draft-only diagnostics and context completions."""
import re
from designer.panels.source_index import elements, fold, go
from designer.panels.property_panel import PropertyDelegate
from xml.parsers.expat import ExpatError
from PySide6.QtCore import Qt, QTimer, QRect, QSignalBlocker
from PySide6.QtGui import (QColor, QFont, QPainter, QSyntaxHighlighter, QTextCursor,
    QTextDocument, QShortcut)
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QLineEdit, QMenu, QPlainTextEdit,
    QPushButton, QVBoxLayout, QWidget, QTextEdit)
from designer.backends.wpf.metadata import WPF_CONTROL_METADATA
from designer.backends.wpf.parser import WpfParser
from designer.backends.wpf.serializer import WpfSerializer


class Syntax(QSyntaxHighlighter):
    pattern = re.compile(r"""<!--.*?-->|</?[\w:.]+|[\w:.]+(?=\s*=)|"[^"]*"|'[^']*'""")

    def highlightBlock(self, text):
        for part in self.pattern.finditer(text):
            color = {"<": "#478fea", '"': "#23a887", "'": "#23a887"}.get(part[0][0], "#af80da")
            self.setFormat(part.start(), len(part[0]), QColor(color))


class Source(QPlainTextEdit):
    def __init__(self):
        super().__init__()
        self.setFont(QFont("Monospace"))
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.setViewportMargins(52, 0, 0, 0)
        self.numbers = QWidget(self)
        self.folded = {}
        self.numbers.paintEvent = self.paint_numbers
        self.numbers.mousePressEvent = lambda e: fold(self, self.cursorForPosition(e.position().toPoint()).blockNumber())
        self.textChanged.connect(self.expand_edited)
        QShortcut("F12", self, self.definition, context=Qt.WidgetShortcut)
        QShortcut("Ctrl+]", self, self.matching, context=Qt.WidgetShortcut)
        QShortcut("Ctrl+Shift+[", self, lambda: fold(self), context=Qt.WidgetShortcut)
        QShortcut("Ctrl+Shift+]", self, lambda: fold(self, collapse=False), context=Qt.WidgetShortcut)
        self.setToolTip("Click a line number to fold • Ctrl+] matching tag • F12 local resource • Ctrl+Space suggestions (C# heuristics)")
        self.updateRequest.connect(lambda *_: self.numbers.update())
        self.syntax = Syntax(self.document())
        QShortcut("Ctrl+Space", self, self.complete, context=Qt.WidgetShortcut)

    def expand_edited(self):
        if self.folded:
            fold(self, collapse=False)

    def definition(self):
        c = self.textCursor()
        if not c.hasSelection():
            c.select(QTextCursor.WordUnderCursor)
        _, keys = elements(self.toPlainText())
        if c.selectedText() in keys:
            go(self, keys[c.selectedText()])

    def matching(self):
        line = self.textCursor().blockNumber()
        for a, _, _, b in reversed(elements(self.toPlainText())[0]):
            if a <= line <= b and b > a:
                go(self, a if line == b else b)
                break

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        if self.document().isModified() or not hasattr(self.window(), "document"):
            return
        line = self.textCursor().blockNumber()
        for a, _, idx, b in reversed(elements(self.toPlainText())[0]):
            if idx is not None and a <= line <= b:
                pending = [self.window().document.root]
                while pending:
                    node = pending.pop()
                    if idx == 0:
                        self.window()._handle_canvas_selection_changed(node.id)
                        return
                    idx -= 1
                    pending.extend(reversed(node.children))
                break

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.numbers.setGeometry(0, 0, 48, self.height())

    def paint_numbers(self, event):
        painter = QPainter(self.numbers)
        painter.setPen(QColor("#8397b8"))
        block = self.firstVisibleBlock()
        while block.isValid():
            rect = self.blockBoundingGeometry(block).translated(self.contentOffset())
            if rect.top() > self.height():
                break
            if not block.isVisible():
                block = block.next()
                continue
            if block.blockNumber() in self.folded:
                painter.drawText(1, int(rect.top())+13, "▶")
            painter.drawText(QRect(0, int(rect.top()), 44, int(rect.height())), Qt.AlignRight, str(block.blockNumber()+1))
            block = block.next()
        painter.end()

    def keyPressEvent(self, event):
        if event.text() == ">" and not self.textCursor().hasSelection():
            c = self.textCursor()
            line = c.block().text()
            left, right = line[:c.positionInBlock()], line[c.positionInBlock():]
            tag = re.search(r"<([\w:.]+)(?:\s+[^<>]*)?$", left)
            if tag and not left.endswith("/") and not right.strip():
                closing = "</"+tag[1]+">"
                c.insertText(">"+closing)
                c.movePosition(QTextCursor.Left, QTextCursor.MoveAnchor, len(closing))
                self.setTextCursor(c)
                return
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            c = self.textCursor()
            line = c.block().text()[:c.positionInBlock()]
            indent = re.match(r"\s*", line)[0]
            self.insertPlainText("\n" + indent + ("    " if re.search(r"<[\w:][^<>]*[^/]>\s*$", line) else ""))
            return
        super().keyPressEvent(event)

    def complete(self):
        text = self.toPlainText()
        before = text[:self.textCursor().position()]
        match = re.search(r"[\w:.]*$", before)
        prefix = match[0]
        start = before[:match.start()]
        attr = re.search(r"""([\w.]+)=["']$""", start)
        if attr and attr[1] in PropertyDelegate.choices:
            choices = set(PropertyDelegate.choices[attr[1]])
        elif start.endswith("<"):
            choices = set(WPF_CONTROL_METADATA)
            choices.update(p+":" for p in re.findall(r"xmlns:(\w+)=", text))
        elif re.search(r"\{(?:Static|Dynamic)Resource\s+$", start):
            choices = set(re.findall(r"""x:Key=["']([^"']+)""", text))
        elif re.search(r"\{Binding\s+(?:Path=)?$", start):
            choices = set(re.findall(r"\{Binding\s+(?:Path=)?([\w.]+)", text))
            choices.update(getattr(getattr(self.window(), "explorer", None), "binding_names", ()))
        else:
            tag = re.search(r"<([\w:]+)[^>]*$", start)
            meta = WPF_CONTROL_METADATA.get(tag[1] if tag else "", {})
            keys = set(meta.get("default_properties", {})) | set("Name Width Height Margin Style Grid.Row Grid.Column HorizontalAlignment VerticalAlignment".split())
            choices = {k+'=""' for k in keys}
        menu = QMenu(self)
        for value in sorted(choices):
            if value.lower().startswith(prefix.lower()):
                menu.addAction(value)
        if menu.actions():
            action = menu.exec(self.viewport().mapToGlobal(self.cursorRect().bottomLeft()))
            if action:
                self.insertPlainText(action.text()[len(prefix):])
                if action.text().endswith('""'):
                    self.moveCursor(QTextCursor.Left)


class XamlEditorPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.editor = Source()
        self.search = QLineEdit(placeholderText="Find")
        self.replacement = QLineEdit(placeholderText="Replace")
        self.problems = QLabel("XML • WPF runtime validation unavailable")
        self.problems.setTextFormat(Qt.PlainText)
        self.problems.setMinimumWidth(10)
        self.timer = QTimer(self, singleShot=True, interval=400)
        self.timer.timeout.connect(self.check)
        self.editor.textChanged.connect(self.changed)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 2, 4, 2)
        bar = QHBoxLayout()
        bar.addWidget(self.search)
        bar.addWidget(self.replacement)
        for label, slot in (("Next", self.find), ("Replace", self.replace), ("Format", self.format_xml), ("Check", self.check)):
            button = QPushButton(label)
            button.clicked.connect(slot)
            bar.addWidget(button)
        self.search.returnPressed.connect(self.find)
        QShortcut("Ctrl+F", self, self.search.setFocus, context=Qt.WidgetWithChildrenShortcut)
        layout.addLayout(bar)
        layout.addWidget(self.editor)
        layout.addWidget(self.problems)

    def changed(self):
        self.timer.start()

    def find(self):
        if self.search.text() and not self.editor.find(self.search.text(), QTextDocument.FindCaseSensitively):
            self.editor.moveCursor(QTextCursor.Start)
            self.editor.find(self.search.text(), QTextDocument.FindCaseSensitively)

    def replace(self):
        c = self.editor.textCursor()
        if c.hasSelection() and c.selectedText() == self.search.text():
            c.insertText(self.replacement.text())
        self.find()

    def check(self):
        self.editor.setExtraSelections([])
        try:
            doc = WpfParser().parse(self.get_xaml_text())
            pending = [doc.root]
            while pending:
                node = pending.pop()
                if WPF_CONTROL_METADATA.get(node.type_name, {}).get("allowed_children") == 1 and len(node.children) > 1:
                    self.problems.setText(f"XML valid • Metadata warning: {node.type_name} expects one child")
                    return doc
                pending.extend(node.children)
            self.problems.setText("XML valid • Basic container checks passed • WPF runtime unchecked")
            return doc
        except (ValueError, ExpatError, RecursionError) as exc:
            self.problems.setText(f"Source error • {exc}")
            selection = QTextEdit.ExtraSelection()
            selection.cursor = QTextCursor(self.editor.document().findBlockByNumber(getattr(exc, "lineno", 1)-1))
            selection.cursor.select(QTextCursor.LineUnderCursor)
            selection.format.setBackground(QColor(220, 50, 50, 100))
            self.editor.setExtraSelections([selection])

    def format_xml(self):
        doc = self.check()
        if doc:
            cursor = self.editor.textCursor()
            cursor.select(QTextCursor.Document)
            cursor.insertText(WpfSerializer().serialize_document(doc))

    def set_xaml_text(self, text):
        self.timer.stop()
        with QSignalBlocker(self.editor):
            pos = self.editor.textCursor().position()
            if len(text) > 30000:
                self.editor.syntax.setDocument(None)
            elif self.editor.syntax.document() is None:
                self.editor.syntax.setDocument(self.editor.document())
            self.editor.folded.clear()
            self.editor.setPlainText(text)
            self.editor.setExtraSelections([])
            c = self.editor.textCursor()
            c.setPosition(min(pos, self.editor.document().characterCount()-1))
            self.editor.setTextCursor(c)
            self.problems.setText("Design source • Check for XML and metadata diagnostics • WPF runtime unchecked")

    def get_xaml_text(self):
        return self.editor.toPlainText()
