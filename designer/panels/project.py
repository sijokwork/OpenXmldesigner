"""Project navigation and per-document editor state."""
from dataclasses import dataclass, field
from pathlib import Path
import os
from designer.core.projects import solution, bindings
from PySide6.QtWidgets import QTreeWidget, QTreeWidgetItem, QTabWidget
from xml.etree import ElementTree as ET

from PySide6.QtCore import Qt, QSettings, QSignalBlocker, QThreadPool, Signal, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QComboBox, QFileDialog, QFileSystemModel, QInputDialog,
    QLineEdit, QListWidget, QMenu, QMessageBox, QTabBar, QTreeView, QVBoxLayout, QWidget)

from designer.core.document import DesignerDocument
from designer.core.selection import SelectionState
from designer.core.undo_redo import UndoRedoStack


def inventory(root):
    files, dictionaries, styles, packages = [], [], {}, {}
    for folder, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("obj", "bin", "node_modules")]
        for name in names:
            path = Path(folder, name)
            if path.is_symlink():
                continue
            key = str(path.relative_to(root))
            files.append(key)
            try:
                if path.suffix.lower() not in (".xaml", ".csproj") or path.stat().st_size > 4000000:
                    continue
                data = path.read_bytes()
                if b"<!DOCTYPE" in data:
                    continue
                doc = ET.fromstring(data)
                if doc.tag.split("}")[-1] == "ResourceDictionary":
                    dictionaries.append(key)
                for element in doc.iter():
                    kind = element.tag.split("}")[-1]
                    if kind == "PackageReference" and element.get("Include"):
                        packages[element.get("Include")] = element.get("Version") or element.findtext("{*}Version", "managed")
                    if kind == "Style":
                        style = element.get("{http://schemas.microsoft.com/winfx/2006/xaml}Key")
                        if style:
                            styles.setdefault(key, []).append(style)
            except (OSError, ET.ParseError, ValueError, LookupError):
                continue
    return sorted(files), sorted(dictionaries), styles, packages


class Explorer(QWidget):
    scanned = Signal(object, object)
    opened = Signal(str)
    renamed = Signal(str, str)

    def __init__(self):
        super().__init__()
        self.generation = 0
        self.settings = QSettings("Designer", "XamlDesigner")
        self.root = None
        self.catalog = ([], [], {}, {})
        self.recent = QComboBox()
        self.recent.addItem("Recent projects")
        self.recent.addItems(self.settings.value("recent", [], type=list))
        self.recent.textActivated.connect(lambda p: self.open(Path(p)) if self.recent.currentIndex() else None)
        self.search = QLineEdit(placeholderText="Filter paths or extensions")
        self.search.setClearButtonEnabled(True)
        self.tree = QTreeView()
        self.model = QFileSystemModel(self)
        self.tree.setModel(self.model)
        self.tree.setSortingEnabled(True)
        self.tree.sortByColumn(0, Qt.AscendingOrder)
        self.tree.setHeaderHidden(True)
        for i in range(1, 4):
            self.tree.hideColumn(i)
        self.results = QListWidget()
        self.results.hide()
        layout = QVBoxLayout(self)
        self.projects = QTreeWidget()
        self.projects.setHeaderLabel("Static project information")
        self.projects.itemDoubleClicked.connect(self.follow)
        self.tabs = QTabWidget()
        self.tabs.addTab(self.tree, "Files")
        self.tabs.addTab(self.projects, "Solution")
        for widget in (self.recent, self.search, self.tabs, self.results):
            layout.addWidget(widget)
        self.search.textChanged.connect(self.filter)
        self.tree.doubleClicked.connect(lambda idx: self.activate(Path(self.model.filePath(idx))))
        self.results.itemActivated.connect(lambda item: self.activate(self.root / item.text()))
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.context)
        self.scanned.connect(self.loaded, Qt.QueuedConnection)

    def choose(self):
        path = QFileDialog.getExistingDirectory(self, "Open folder")
        if path:
            self.open(Path(path))

    def open(self, path):
        path = Path(path).resolve()
        if not path.exists():
            QMessageBox.warning(self, "Project unavailable", str(path))
            return
        self.entry = path
        self.root = path if path.is_dir() else path.parent
        self.tree.setRootIndex(self.model.setRootPath(str(self.root)))
        existing = [self.recent.itemText(i) for i in range(1, self.recent.count())]
        entries = list(dict.fromkeys([str(path), *existing]))[:10]
        self.settings.setValue("recent", entries)
        self.recent.clear()
        self.recent.addItems(["Recent projects", *entries])
        self.recent.setToolTip(str(self.root))
        self.search.clear()
        self.catalog = ([], [], {}, {})
        self.scan()
        self.opened.emit(str(self.root))

    def scan(self):
        root, entry = self.root, self.entry
        self.generation += 1
        generation = self.generation
        def job():
            result = inventory(root)
            try:
                try:
                    graph = solution(entry, result[0])
                except Exception as exc:
                    graph = {entry: {"Diagnostics": [(str(exc), None)]}}
                self.scanned.emit(generation, (result, graph, bindings(root, result[0])))
            except RuntimeError:  # window closed during scan
                pass
        QThreadPool.globalInstance().start(job)

    def loaded(self, generation, result):
        if generation == self.generation:
            self.catalog, self.graph, self.binding_names = result
            self.projects.clear()
            for project, groups in self.graph.items():
                top = QTreeWidgetItem(self.projects, [project.name])
                top.setData(0, Qt.UserRole, str(project))
                top.setToolTip(0, str(project))
                for title, items in groups.items():
                    branch = QTreeWidgetItem(top, [title])
                    for label, link in items:
                        item = QTreeWidgetItem(branch, [label])
                        if link:
                            item.setData(0, Qt.UserRole, str(link))
                            item.setToolTip(0, str(link))
                top.setExpanded(True)
            self.tabs.setCurrentIndex(int(self.entry.is_file()))
            self.filter()

    def follow(self, item, column):
        path = item.data(0, Qt.UserRole)
        if path and path.lower().endswith(".xaml"):
            self.activate(Path(path))

    def filter(self):
        query = self.search.text().lower()
        self.tabs.setVisible(not query)
        self.results.setVisible(bool(query))
        self.results.clear()
        if query:
            self.results.addItems([f for f in self.catalog[0] if query in f.lower()][:2000])

    def activate(self, path):
        if path.is_file() and path.suffix.lower() in (".xaml", ".json", ".csproj", ".sln", ".slnx"):
            self.window().open_path(path)

    def context(self, point):
        if not self.root:
            return
        idx = self.tree.indexAt(point)
        path = Path(self.model.filePath(idx)) if idx.isValid() else self.root
        menu = QMenu(self)
        menu.addAction("New XAML…", lambda: self.change(path, True))
        if path.is_file():
            menu.addAction("Rename…", lambda: self.change(path, False))
            if path.suffix.lower() in (".xaml", ".cs", ".csproj", ".sln", ".slnx", ".json", ".xml", ".config", ".txt"):
                menu.addAction("Open externally", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))))
        menu.addAction("Refresh index", self.scan)
        menu.exec(self.tree.viewport().mapToGlobal(point))

    def change(self, path, create):
        name, ok = QInputDialog.getText(self, "File", "Name", text="View.xaml" if create else path.name)
        if not ok or not name or Path(name).name != name or name in (".", ".."):
            return
        target = (path if path.is_dir() else path.parent) / name
        try:
            if not target.resolve().is_relative_to(self.root) or os.path.lexists(target):
                raise ValueError("Choose an unused filename inside the project.")
            if create:
                if target.suffix.lower() != ".xaml":
                    raise ValueError("Use a .xaml extension.")
                with target.open("x", encoding="utf-8") as out:
                    out.write('<Grid xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation" />')
                self.activate(target)
            else:
                if target.suffix.lower() != path.suffix.lower():
                    raise ValueError("Keep the file extension.")
                path.rename(target)
                self.renamed.emit(str(path), str(target))
            self.scan()
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "File operation", str(exc))


@dataclass
class Session:
    document: DesignerDocument
    selection: SelectionState = field(default_factory=SelectionState)
    history: UndoRedoStack = field(default_factory=UndoRedoStack)
    draft: str | None = None
    cursor: int = 0
    baseline: str | None = None
    original: str | None = None
    recovery_path: Path | None = None
    saved_signature: str | None = None
    lock: object = None


class Documents(QTabBar):
    def __init__(self, host):
        super().__init__()
        self.host = host
        self.sessions = []
        self.active = -1
        self.setTabsClosable(True)
        self.setExpanding(False)
        self.setUsesScrollButtons(True)
        self.currentChanged.connect(self.switch)
        self.tabCloseRequested.connect(self.close_tab)
        self.editor = host.xaml_editor_panel.editor
        self.editor.modificationChanged.connect(self.mark)
        self.add(host.document)

    def add(self, doc, **kwargs):
        self.sessions.append(Session(doc, **kwargs))
        with QSignalBlocker(self):
            index = self.addTab("Untitled")
        self.setCurrentIndex(index)
        if self.active != index:
            self.switch(index)

    def snapshot(self):
        if self.active >= 0:
            state = self.sessions[self.active]
            state.draft = self.editor.toPlainText() if self.editor.document().isModified() else None
            state.cursor = self.editor.textCursor().position()

    def switch(self, index):
        if index < 0:
            return
        self.snapshot()
        h = self.host
        for timer in (h._selection_timer, h._xaml_refresh_timer, h._interactive_ui_timer):
            timer.stop()
        state = self.sessions[index]
        self.active = index
        h.document, h.selection, h.undo_stack = state.document, state.selection, state.history
        h.center_tabs.setCurrentWidget(h.design_view)
        h._refresh_all(full_canvas=True)
        if state.draft is not None:
            self.editor.setPlainText(state.draft)
            self.editor.document().setModified(True)
        cursor = self.editor.textCursor()
        cursor.setPosition(min(state.cursor, self.editor.document().characterCount()-1))
        self.editor.setTextCursor(cursor)
        self.mark()

    def mark(self):
        if self.active < 0:
            return
        doc = self.host.document
        name = Path(doc.file_path).name if doc.file_path else "Untitled"
        dirty = doc.is_dirty or self.editor.document().isModified()
        self.setTabText(self.active, name + (" •" if dirty else ""))
        self.setTabToolTip(self.active, doc.file_path or name)

    def rename(self, old, new):
        for index, state in enumerate(self.sessions):
            if state.document.file_path == old:
                state.document.file_path = new
                self.setTabText(index, self.tabText(index).replace(Path(old).name, Path(new).name))
                self.setTabToolTip(index, new)

    def close_tab(self, index):
        self.snapshot()
        state = self.sessions[index]
        if state.document.is_dirty or state.draft is not None:
            if QMessageBox.question(self, "Close document", "Discard unsaved edits?", defaultButton=QMessageBox.No) != QMessageBox.Yes:
                return
        self.active = -1
        self.host.recovery.clear(state)
        self.sessions.pop(index)
        with QSignalBlocker(self):
            self.removeTab(index)
        if self.sessions:
            self.switch(self.currentIndex())
        else:
            self.host._new_document()
