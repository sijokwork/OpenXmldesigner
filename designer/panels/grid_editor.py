"""Edit Grid definitions while retaining comments and per-track attributes."""
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QHBoxLayout,
    QLabel, QLineEdit, QMessageBox, QPushButton, QTableWidget, QVBoxLayout)
from designer.canvas.layout import definitions
from designer.backends.wpf.grid import GridChange


class GridDialog(QDialog):
    def __init__(self, host, node):
        super().__init__(host)
        self.setWindowTitle("Grid tracks")
        self.resize(620, 430)
        self.node = node
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Drag header boundaries for fixed sizes. Select a track to enter Auto, *, 2* or pixels."))
        self.table = QTableWidget()
        self.specs = {}
        cols, rows = host.design_view.scene_ref.grids[node.id]
        for axis, header, edges in (("Column", self.table.horizontalHeader(), cols), ("Row", self.table.verticalHeader(), rows)):
            sizes = [size for _, xml in node.fragments if "."+axis+"Definitions" in xml for size in definitions(xml, axis)]
            self.specs[axis] = sizes
            self.rebuild(axis)
            for i in range(len(edges)-1):
                header.resizeSection(i, max(32, int(edges[i+1]-edges[i])))
            header.sectionResized.connect(lambda i, old, new, a=axis: self.resize_track(a, i, new))
            header.sectionClicked.connect(lambda i, a=axis: self.select(a, i))
        layout.addWidget(self.table)
        bar = QHBoxLayout()
        self.axis = QComboBox()
        self.axis.addItems(["Column", "Row"])
        self.index = QComboBox()
        self.size_edit = QLineEdit()
        for widget in (self.axis, self.index, self.size_edit):
            bar.addWidget(widget)
        for label, action in (("Set", self.set_size), ("Append", self.append), ("Remove last", self.remove)):
            button = QPushButton(label)
            button.clicked.connect(action)
            bar.addWidget(button)
        self.axis.currentTextChanged.connect(self.populate)
        self.index.currentIndexChanged.connect(self.current)
        layout.addLayout(bar)
        self.populate()
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def rebuild(self, axis):
        labels = self.specs[axis] or ["*"]
        if axis == "Row":
            self.table.setRowCount(len(labels))
            self.table.setVerticalHeaderLabels(labels)
        else:
            self.table.setColumnCount(len(labels))
            self.table.setHorizontalHeaderLabels(labels)

    def populate(self):
        self.index.clear()
        self.index.addItems([str(i) for i in range(len(self.specs[self.axis.currentText()]) or 1)])

    def current(self, i):
        if i >= 0:
            self.size_edit.setText((self.specs[self.axis.currentText()] or ["*"])[i])

    def select(self, axis, i):
        self.axis.setCurrentText(axis)
        self.index.setCurrentIndex(i)

    def resize_track(self, axis, i, size):
        if not hasattr(self, "axis"):
            return
        if i < 0 or i >= (len(self.specs[axis]) or 1):
            return
        self.select(axis, i)
        self.size_edit.setText(str(size))
        self.set_size()

    def set_size(self):
        axis = self.axis.currentText()
        sizes = self.specs[axis] or ["*"]
        sizes[self.index.currentIndex()] = self.size_edit.text().strip()
        self.specs[axis] = sizes
        self.rebuild(axis)

    def append(self):
        axis = self.axis.currentText()
        self.specs[axis] = (self.specs[axis] or ["*"]) + ["*"]
        self.rebuild(axis)
        self.populate()
        self.index.setCurrentIndex(self.index.count()-1)

    def remove(self):
        axis = self.axis.currentText()
        if self.specs[axis]:
            self.specs[axis].pop()
            self.rebuild(axis)
            self.populate()


def edit_grid(host):
    node = host.document.find_node(host.selection.primary_id) or host.document.root
    if node.type_name != "Grid":
        host.statusBar().showMessage("Select a Grid in the hierarchy.", 5000)
        return
    dialog = GridDialog(host, node)
    while dialog.exec():
        try:
            host.undo_stack.do(GridChange(host.document, node, dialog.specs))
            host._refresh_all(full_canvas=False)
            return
        except ValueError as exc:
            QMessageBox.warning(dialog, "Grid sizes", str(exc))
