"""
Main window for the XAML Designer.
"""

from __future__ import annotations

import copy
from difflib import unified_diff
from designer.backends.wpf.serializer import targeted_source
from designer.core.editing import structural, arrange_selected, Batch
from designer.panels.grid_editor import edit_grid
from designer.preview.preview_manager import Screens, snapshot
from pathlib import Path
from designer.panels.project import Documents, Explorer
from PySide6.QtWidgets import QVBoxLayout, QWidget, QScrollArea
from bisect import bisect_right
from designer.canvas.layout import number, thickness
from designer.core.commands import UpdateProperties, ReplaceRoot, ReorderChild

from PySide6.QtCore import Qt, QTimer
from designer.core.recovery import Recovery, atomic_write, digest
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QFileDialog,
    QDockWidget,
    QMainWindow,
    QMessageBox,
    QStatusBar,
    QTabWidget,
)

from designer.backends.wpf.metadata import WPF_CONTROL_METADATA
from designer.backends.wpf.parser import WpfParser
from designer.backends.wpf.serializer import WpfSerializer
from designer.canvas.design_view import DesignView
from designer.core.commands import AddNodeCommand, RemoveNodeCommand, UpdateNodePropertyCommand
from designer.core.document import DesignerDocument
from designer.core.selection import SelectionState
from designer.core.undo_redo import UndoRedoStack
from designer.panels.assistant_panel import AssistantPanel
from designer.panels.workspace import workspace_menu
from designer.panels.git_panel import GitPanel
from designer.panels.hierarchy_panel import HierarchyPanel
from designer.panels.property_panel import PropertyPanel
from designer.panels.toolbox_panel import ToolboxPanel
from designer.panels.xaml_editor_panel import XamlEditorPanel


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("XAML Designer")
        self.resize(1400, 900)

        self.document = DesignerDocument()
        self.selection = SelectionState()
        self.undo_stack = UndoRedoStack()
        self.serializer = WpfSerializer()
        self.parser = WpfParser()
        self._clipboard_node = None
        self._paste_offset = 20

        self._xaml_refresh_timer = QTimer(self)
        self._xaml_refresh_timer.setSingleShot(True)
        self._xaml_refresh_timer.timeout.connect(self._refresh_xaml_only)

        self._interactive_ui_timer = QTimer(self)
        self._interactive_ui_timer.setSingleShot(True)
        self._interactive_ui_timer.timeout.connect(self._refresh_properties_only)

        self._init_ui()
        self._create_actions()
        self._create_menus()
        self._selection_timer = QTimer(self)
        self._selection_timer.setSingleShot(True)
        self._selection_timer.timeout.connect(self._refresh_selection_only)
        menu = workspace_menu(self)
        self.assistant = AssistantPanel(self)
        dock = QDockWidget("Design assistant", self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.assistant)
        scroll.setMinimumWidth(306)
        dock.setWidget(scroll)
        self.addDockWidget(Qt.RightDockWidgetArea, dock)
        self.tabifyDockWidget(self.property_panel.parentWidget(), dock)
        dock.hide()
        dock.toggleViewAction().triggered.connect(lambda shown: QTimer.singleShot(0, dock, dock.raise_) if shown else None)
        menu.addAction(dock.toggleViewAction())
        toolbar = self.addToolBar("Design")
        toolbar.setObjectName("DesignToolbar")
        toolbar.addActions([self.open_action, self.save_action, self.undo_action, self.redo_action,
                            self.snap_to_grid_action, self.apply_xaml_action, dock.toggleViewAction()])
        self._connect_signals()
        self.document.root.properties.update(Width=self.explorer.settings.value("width", 1280, type=int),
                                             Height=self.explorer.settings.value("height", 720, type=int))
        self.documents = Documents(self)
        self.recovery = Recovery(self)
        menu.addAction("Review recovery files…", self.recovery.review)
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.documents)
        layout.addWidget(self.screens)
        layout.addWidget(self.takeCentralWidget())
        self.setCentralWidget(container)
        self.explorer.renamed.connect(self.documents.rename)
        self.explorer.opened.connect(self._project_opened)
        for panel in self.findChildren(QDockWidget):
            panel.setObjectName(panel.windowTitle())
            if panel is not dock:
                menu.addAction(panel.toggleViewAction())

        from designer.panels.components import component_menu
        component_menu(self)
        from designer.panels.workspace import workspace_layout
        workspace_layout(self, menu)
        if self.explorer.settings.contains("workspace/layout"):
            self.restoreState(self.explorer.settings.value("workspace/layout"))

    def _init_ui(self) -> None:
        self._create_central_area()
        self._create_left_docks()
        self._create_right_docks()
        self._create_bottom_dock()
        self._create_status_bar()

    def _create_actions(self) -> None:
        self.new_action = QAction("New", self)
        self.open_action = QAction("Open XAML...", self)
        self.save_action = QAction("Save XAML...", self)
        self.open_project_action = QAction("Open Project...", self)
        self.save_project_action = QAction("Save Project...", self)
        self.apply_xaml_action = QAction("Apply XAML from Editor", self)
        self.undo_action = QAction("Undo", self)
        self.redo_action = QAction("Redo", self)
        self.delete_action = QAction("Delete Selected", self)
        self.copy_action = QAction("Copy", self)
        self.paste_action = QAction("Paste", self)
        self.duplicate_action = QAction("Duplicate", self)

        self.show_grid_action = QAction("Show Grid", self)
        self.show_grid_action.setCheckable(True)
        self.show_grid_action.setChecked(True)

        self.snap_to_grid_action = QAction("Snap to Grid", self)
        self.snap_to_grid_action.setCheckable(True)
        self.snap_to_grid_action.setChecked(True)

        self.new_action.setShortcut("Ctrl+N")
        self.new_action.triggered.connect(self._new_document)
        self.open_action.triggered.connect(self._open_xaml_file)
        self.save_action.triggered.connect(self._save_xaml_file)
        self.open_project_action.triggered.connect(self._open_project_file)
        self.save_project_action.triggered.connect(self._save_project_file)
        self.apply_xaml_action.triggered.connect(self._apply_xaml_from_editor)
        self.undo_action.triggered.connect(self._undo)
        self.redo_action.triggered.connect(self._redo)
        self.delete_action.triggered.connect(self._delete_selected_node)
        self.copy_action.triggered.connect(self._copy_selected_node)
        self.paste_action.triggered.connect(self._paste_node)
        self.duplicate_action.triggered.connect(self._duplicate_selected_node)

        self.show_grid_action.triggered.connect(self._toggle_grid)
        self.snap_to_grid_action.triggered.connect(self._toggle_snap_to_grid)

        self.undo_action.setShortcut("Ctrl+Z")
        self.redo_action.setShortcut("Ctrl+Y")
        self.open_action.setShortcut("Ctrl+O")
        self.save_action.setShortcut("Ctrl+S")
        self.open_project_action.setShortcut("Ctrl+Shift+O")
        self.save_project_action.setShortcut("Ctrl+Shift+S")
        self.delete_action.setShortcut("Delete")
        self.copy_action.setShortcut("Ctrl+C")
        self.paste_action.setShortcut("Ctrl+V")
        self.duplicate_action.setShortcut("Ctrl+D")

    def _create_menus(self) -> None:
        menu_bar = self.menuBar()

        file_menu = menu_bar.addMenu("File")
        file_menu.addAction(self.new_action)
        file_menu.addAction("Open folder…", self.explorer.choose)
        file_menu.addSeparator()
        file_menu.addAction(self.open_action)
        file_menu.addAction(self.save_action)
        file_menu.addSeparator()
        file_menu.addAction(self.open_project_action)
        file_menu.addAction(self.save_project_action)

        edit_menu = menu_bar.addMenu("Edit")
        edit_menu.addAction("Edit Grid tracks…", lambda: edit_grid(self))
        edit_menu.addAction(self.undo_action)
        edit_menu.addAction(self.redo_action)
        edit_menu.addSeparator()
        edit_menu.addAction(self.copy_action)
        edit_menu.addAction(self.paste_action)
        edit_menu.addAction(self.duplicate_action)
        edit_menu.addSeparator()
        edit_menu.addAction(self.delete_action)
        edit_menu.addAction("Cut", self._cut).setShortcut("Ctrl+X")
        self.arrange_menu = menu_bar.addMenu("Arrange")
        for name in ("Group", "Lock", "Unlock", "Hide", "Show", "Front", "Back",
                     "Left", "Right", "Top", "Bottom", "Center X", "Center Y",
                     "Distribute X", "Distribute Y", "Match Width", "Match Height"):
            action = self.arrange_menu.addAction(name, lambda checked=False, op=name: self._arrange(op))
            if name == "Group":
                action.setShortcut("Ctrl+G")
        self.design_view.setContextMenuPolicy(Qt.CustomContextMenu)
        self.design_view.customContextMenuRequested.connect(
            lambda p: self.arrange_menu.exec(self.design_view.viewport().mapToGlobal(p)))
        self.hierarchy_panel.dropped.connect(lambda target: self._arrange("Reparent", target))

        view_menu = menu_bar.addMenu("View")
        view_menu.addAction("Fit canvas", self.design_view.fit_canvas)
        view_menu.addAction("Preview snapshot (native if available)…", lambda: snapshot(self))
        view_menu.addAction(self.show_grid_action)
        view_menu.addAction(self.snap_to_grid_action)

        xaml_menu = menu_bar.addMenu("XAML")
        xaml_menu.addAction(self.apply_xaml_action)
        xaml_menu.addAction("Discard XAML draft", self._discard_draft)

    def _connect_signals(self) -> None:
        self.toolbox_panel.control_double_clicked.connect(self._handle_add_control)
        self.hierarchy_panel.node_selected.connect(self._handle_hierarchy_selection_changed)
        self.design_view.item_selected.connect(self._handle_canvas_selection_changed)
        self.design_view.item_moved.connect(self._handle_canvas_item_moved)
        self.design_view.item_resized.connect(self._handle_canvas_item_resized)
        self.design_view.control_dropped.connect(self._handle_canvas_control_dropped)
        self.property_panel.property_changed.connect(self._handle_property_changed)

    def _create_central_area(self) -> None:
        self.design_view = DesignView()
        self.center_tabs = QTabWidget()
        self.center_tabs.addTab(self.design_view, "Design")
        self.preview = DesignView()
        self.preview.scene_ref.preview = True
        self.preview.setInteractive(False)
        self.preview.setAcceptDrops(False)
        self.preview.set_grid_visible(False)
        self.center_tabs.addTab(self.preview, "Preview")
        self.screens = Screens(self.preview)
        self.screens.hide()
        self.git_panel = GitPanel()
        self.center_tabs.addTab(self.git_panel, "Source control")
        self.center_tabs.currentChanged.connect(self._tab_changed)
        self.setCentralWidget(self.center_tabs)

    def _tab_changed(self, index):
        self.screens.setVisible(self.center_tabs.currentWidget() is self.preview)
        if self.center_tabs.currentWidget() is self.git_panel:
            self.git_panel.refresh()
        elif self.center_tabs.currentWidget() is self.preview:
            self.preview.load_document(self.document)

    def _create_left_docks(self) -> None:
        self.toolbox_panel = ToolboxPanel()
        self.hierarchy_panel = HierarchyPanel()

        toolbox_dock = QDockWidget("Toolbox", self)
        toolbox_dock.setWidget(self.toolbox_panel)

        hierarchy_dock = QDockWidget("Hierarchy", self)
        hierarchy_dock.setWidget(self.hierarchy_panel)

        self.addDockWidget(Qt.LeftDockWidgetArea, toolbox_dock)
        self.addDockWidget(Qt.LeftDockWidgetArea, hierarchy_dock)
        self.tabifyDockWidget(toolbox_dock, hierarchy_dock)
        self.explorer = Explorer()
        self.project_dock = QDockWidget("Project", self)
        self.project_dock.setWidget(self.explorer)
        self.addDockWidget(Qt.LeftDockWidgetArea, self.project_dock)
        self.tabifyDockWidget(toolbox_dock, self.project_dock)
        toolbox_dock.raise_()

    def _create_right_docks(self) -> None:
        self.property_panel = PropertyPanel()
        property_dock = QDockWidget("Properties", self)
        property_dock.setWidget(self.property_panel)
        self.addDockWidget(Qt.RightDockWidgetArea, property_dock)

    def _create_bottom_dock(self) -> None:
        self.xaml_editor_panel = XamlEditorPanel()
        xaml_dock = QDockWidget("XAML", self)
        xaml_dock.setWidget(self.xaml_editor_panel)
        self.addDockWidget(Qt.BottomDockWidgetArea, xaml_dock)

    def _create_status_bar(self) -> None:
        status = QStatusBar(self)
        status.showMessage("Ready")
        self.setStatusBar(status)

    def _schedule_selection_refresh(self) -> None:
        self._selection_timer.start(0)

    def _schedule_xaml_refresh(self, delay_ms: int = 250) -> None:
        self.documents.mark()
        self._xaml_refresh_timer.start(delay_ms)

    def _schedule_interaction_ui_refresh(self, delay_ms: int = 80) -> None:
        self._interactive_ui_timer.start(delay_ms)

    def _new_document(self) -> None:
        doc = DesignerDocument()
        doc.root.properties.update(Width=self.explorer.settings.value("width", 1280, type=int),
                                   Height=self.explorer.settings.value("height", 720, type=int))
        self.documents.add(doc)

    def _project_opened(self, root):
        from designer.panels.libraries import activate, profile_key
        activate(self, self.explorer.settings.value(profile_key(self), "Standard WPF"))
        self.git_panel.path.setText(root)
        self.project_dock.show()
        self.project_dock.raise_()

    def open_path(self, path):
        path = Path(path).resolve()
        if path.is_dir() or path.suffix.lower() in (".csproj", ".sln", ".slnx"):
            self.explorer.open(path)
            return
        for i, session in enumerate(self.documents.sessions):
            if session.document.file_path == str(path):
                self.documents.setCurrentIndex(i)
                return
        try:
            raw = path.read_bytes()
            text = raw.decode("utf-8-sig")
            if path.suffix.lower() == ".json":
                doc = DesignerDocument.from_json(text)
            elif path.suffix.lower() == ".xaml":
                doc = self.parser.parse(text)
            else:
                raise ValueError("Choose XAML or a designer JSON project.")
            doc.file_path = str(path)
            doc.is_dirty = False
            self.documents.add(doc, baseline=digest(raw), original=text if path.suffix.lower()==".xaml" else None)
        except Exception as exc:
            QMessageBox.critical(self, "Open file", str(exc))

    def _open_xaml_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open", "", "Designer (*.xaml *.json *.sln *.slnx *.csproj)")
        if path:
            self.open_path(path)

    def _discard_draft(self):
        self.xaml_editor_panel.editor.document().setModified(False)
        self._refresh_xaml_only()
        self.recovery.save()

    def _ready_to_save(self):
        if self.xaml_editor_panel.editor.document().isModified():
            self._apply_xaml_from_editor()
        return not self.xaml_editor_panel.editor.document().isModified()

    def _write_document(self, file_path, text, suffix):
        path = Path(file_path).resolve()
        if path.suffix.lower() != suffix:
            raise ValueError(f"Choose a {suffix} file.")
        if any(s.document is not self.document and s.document.file_path == str(path)
               for s in self.documents.sessions):
            raise ValueError("This file is open in another tab.")
        state = self.documents.sessions[self.documents.active]
        data = text.encode("utf-8")
        atomic_write(path, data, state.baseline if self.document.file_path == str(path) else None)
        state.baseline = digest(data)
        state.original = text if suffix == ".xaml" else None
        self.recovery.clear(state)
        self.document.file_path = str(path)
        self.document.is_dirty = False
        self.documents.mark()
        if self.explorer.root and path.is_relative_to(self.explorer.root):
            self.explorer.scan()

    def _review_source(self, before, after):
        box = QMessageBox(self)
        box.setWindowTitle("Review structural XAML changes")
        box.setText("Structural edits require rewriting XML. Inspect the diff under Details before saving.")
        box.setDetailedText("\n".join(unified_diff(before.splitlines(), after.splitlines(),
                                                    "Original", "Proposed", lineterm="")))
        box.setStandardButtons(QMessageBox.Save | QMessageBox.Cancel)
        box.setDefaultButton(QMessageBox.Cancel)
        return box.exec() == QMessageBox.Save

    def _save_xaml_file(self) -> None:
        if not self._ready_to_save():
            return
        current = self.document.file_path or ""
        file_path, _ = QFileDialog.getSaveFileName(self, "Save XAML File", current if current.lower().endswith(".xaml") else "", "XAML Files (*.xaml);;All Files (*)")
        if not file_path:
            return
        try:
            state = self.documents.sessions[self.documents.active]
            text = targeted_source(state.original, self.document) if state.original else None
            if text is None:
                text = self.serializer.serialize_document(self.document)
                if state.original and not self._review_source(state.original, text):
                    return
            self.parser.parse(text)
            self._write_document(file_path, text, ".xaml")
        except Exception as exc:
            QMessageBox.critical(self, "Save XAML", f"Failed to save file:\n{exc}")

    def _open_project_file(self):
        self._open_xaml_file()

    def _save_project_file(self) -> None:
        if not self._ready_to_save():
            return
        file_path, _ = QFileDialog.getSaveFileName(self, "Save Project File", "", "Designer Project (*.json);;All Files (*)")
        if not file_path:
            return
        try:
            self._write_document(file_path, self.document.to_json(), ".json")
        except Exception as exc:
            QMessageBox.critical(self, "Save Project", f"Failed to save project:\n{exc}")

    def _apply_xaml_from_editor(self) -> None:
        try:
            parsed = self.parser.parse(self.xaml_editor_panel.get_xaml_text())
            self.undo_stack.do(ReplaceRoot(self.document, parsed.root))
            self.selection.clear()
            self._refresh_all(full_canvas=True)
        except Exception as exc:
            QMessageBox.critical(self, "Apply XAML", f"Failed to parse XAML:\n{exc}")

    def _undo(self) -> None:
        if self.undo_stack.undo():
            self._refresh_all(full_canvas=False)

    def _redo(self) -> None:
        if self.undo_stack.redo():
            self._refresh_all(full_canvas=False)

    def _arrange(self, op, target=None):
        try:
            if op in ("Group", "Lock", "Unlock", "Reparent"):
                structural(self, op, target)
            else:
                arrange_selected(self, op)
        except ValueError as exc:
            self.statusBar().showMessage(str(exc), 5000)

    def _cut(self):
        self._copy_selected_node()
        self._delete_selected_node()

    def _copy_selected_node(self) -> None:
        self._clipboard_node = [copy.deepcopy(self.document.find_node(i))
                                for i in self.selection.selected_ids if i != self.document.root.id]

    def _duplicate_selected_node(self) -> None:
        if len(self.selection.selected_ids) > 1:
            return self._clone_many([self.document.find_node(i) for i in self.selection.selected_ids if i != self.document.root.id])
        node_id = self.selection.primary_id
        if not node_id or node_id == self.document.root.id:
            return
        node = self.document.find_node(node_id)
        if node is None:
            return
        parent = self.document.find_parent_of(node_id) or self.document.root
        self._add_cloned_node(node, parent.id)

    def _paste_node(self) -> None:
        if self._clipboard_node:
            self._clone_many(self._clipboard_node, self._resolve_drop_parent(self.selection.primary_id))

    def _clone_many(self, nodes, target=None):
        doc = DesignerDocument(root=copy.deepcopy(self.document.root))
        ids = []
        for source in nodes:
            parent = doc.find_node(target or source.parent_id)
            cloned = doc.clone_node_with_new_ids(source)
            self._apply_container_defaults(parent, cloned, None, None, is_clone=True)
            if not doc.add_node(parent.id, cloned):
                self.statusBar().showMessage("Choose a container that accepts these controls.", 4000)
                return
            ids.append(cloned.id)
        if ids:
            self.undo_stack.do(ReplaceRoot(self.document, doc.root))
            self.selection.set_many(ids)
            self._refresh_all(full_canvas=False)

    def _add_cloned_node(self, source_node, parent_id: str) -> None:
        cloned = self.document.clone_node_with_new_ids(source_node)
        parent = self.document.find_node(parent_id)
        if parent is None:
            return
        self._apply_container_defaults(parent, cloned, None, None, is_clone=True)
        if self.undo_stack.do(AddNodeCommand(self.document, parent.id, cloned)):
            self.selection.set_single(cloned.id)
            self._refresh_all(full_canvas=False)

    def _delete_selected_node(self) -> None:
        if len(self.selection.selected_ids) > 1:
            return structural(self, "Delete")
        node_id = self.selection.primary_id
        if not node_id or node_id == self.document.root.id:
            return
        if self.undo_stack.do(RemoveNodeCommand(self.document, node_id)):
            self.selection.clear()
            self._refresh_all(full_canvas=False)

    def _toggle_grid(self) -> None:
        self.design_view.set_grid_visible(self.show_grid_action.isChecked())

    def _toggle_snap_to_grid(self) -> None:
        self.design_view.set_snap_enabled(self.snap_to_grid_action.isChecked())

    def _resolve_drop_parent(self, target_node_id: str | None) -> str:
        if not target_node_id:
            return self.document.root.id
        target = self.document.find_node(target_node_id)
        if target is None:
            return self.document.root.id
        if target.type_name in {"Canvas", "Grid", "StackPanel", "WrapPanel", "UniformGrid", "DockPanel", "Border", "materialDesign:Card", "Window", "Page", "UserControl", "ScrollViewer"}:
            return target.id
        parent = self.document.find_parent_of(target.id)
        return parent.id if parent else self.document.root.id

    def _apply_container_defaults(self, parent_node, child_node, x: int | None, y: int | None, is_clone: bool = False) -> None:
        if parent_node.type_name == "Canvas":
            if x is None:
                x = number(child_node.properties.get("Canvas.Left"), 40)
            if y is None:
                y = number(child_node.properties.get("Canvas.Top"), 40)
            if is_clone:
                x += self._paste_offset
                y += self._paste_offset
            if self.design_view.is_snap_enabled():
                x, y = self.design_view.snap_point(x, y)
            child_node.properties["Canvas.Left"] = x
            child_node.properties["Canvas.Top"] = y
            child_node.properties.pop("Grid.Row", None)
            child_node.properties.pop("Grid.Column", None)
            return

        for key in ("Canvas.Left", "Canvas.Top", "Canvas.Right", "Canvas.Bottom"):
            child_node.properties.pop(key, None)
        if parent_node.type_name == "Grid" and x is not None:
            child_node.properties.update(self._grid_position(parent_node, x, y))

    def _grid_position(self, parent, x, y):
        cols, rows = self.design_view.scene_ref.grids[parent.id]
        return {key: max(0, min(len(edges)-2, bisect_right(edges, pos)-1))
                for key, pos, edges in (("Grid.Column", x, cols), ("Grid.Row", y, rows))}

    def _create_default_properties(self, control_type: str, x: int | None = None, y: int | None = None) -> dict:
        metadata = WPF_CONTROL_METADATA.get(control_type, {})
        default_properties = dict(metadata.get("default_properties", {}))
        child_count = len(self.document.root.children)
        if x is None:
            x = 40 + (child_count * 20)
        if y is None:
            y = 40 + (child_count * 20)
        if self.design_view.is_snap_enabled():
            x, y = self.design_view.snap_point(x, y)
        if control_type == "Canvas":
            default_properties.update(Width=360, Height=240)
        else:
            default_properties.setdefault("Canvas.Left", x)
            default_properties.setdefault("Canvas.Top", y)
        return default_properties

    def _handle_add_control(self, control_type: str) -> None:
        parent_id = self._resolve_drop_parent(self.selection.primary_id)
        parent_node = self.document.find_node(parent_id)

        node = self.document.create_node(control_type, self._create_default_properties(control_type))
        self._apply_container_defaults(parent_node, node, None, None)

        if self.undo_stack.do(AddNodeCommand(self.document, parent_id, node)):
            self.selection.set_single(node.id)
            self._refresh_all(full_canvas=False)

    def _handle_canvas_control_dropped(self, control_type: str, x: int, y: int, target_node_id: object) -> None:
        if control_type not in WPF_CONTROL_METADATA:
            return
        parent_id = self._resolve_drop_parent(target_node_id if isinstance(target_node_id, str) else None)
        parent_node = self.document.find_node(parent_id) or self.document.root
        owner = self.design_view.scene_ref.node_item_map.get(parent_id)
        if owner:
            x, y = owner.mapFromScene(x, y).toTuple()
        node = self.document.create_node(control_type, self._create_default_properties(control_type, x, y))
        self._apply_container_defaults(parent_node, node, x, y)

        if self.undo_stack.do(AddNodeCommand(self.document, parent_id, node)):
            self.selection.set_single(node.id)
            self._refresh_all(full_canvas=False)

    def _handle_hierarchy_selection_changed(self, node_id: str) -> None:
        self._handle_canvas_selection_changed(node_id)

    def _handle_canvas_selection_changed(self, node_id):
        ids = node_id if isinstance(node_id, list) else ([node_id] if node_id else [])
        if set(self.selection.selected_ids) == set(ids):
            return
        self.selection.set_many(ids)
        self._schedule_selection_refresh()

    def _handle_canvas_item_moved(self, node_id, x, y):
        if len(self.selection.selected_ids) > 1:
            scene = self.design_view.scene_ref
            changes = []
            for key in self.selection.selected_ids:
                item = scene.node_item_map.get(key)
                parent = item.container if item else None
                if item and parent and parent.type_name == "Canvas" and not getattr(item, "locked", False):
                    l, t, *_ = thickness(item.node.properties.get("Margin", 0))
                    px, py = item.x()-l, item.y()-t
                    if self.design_view.is_snap_enabled():
                        px, py = self.design_view.snap_point(px, py)
                    changes.append(UpdateProperties(self.document, key, {"Canvas.Left": px, "Canvas.Top": py}, item.node))
            if self.undo_stack.do(Batch(changes)):
                self._schedule_xaml_refresh()
                self._schedule_interaction_ui_refresh()
            self._refresh_canvas_only(full_canvas=False)
            return
        self._geometry_change(node_id, x, y)

    def _handle_canvas_item_resized(self, node_id, x, y, width, height):
        self._geometry_change(node_id, x, y, width, height)

    def _geometry_change(self, node_id, x, y, width=None, height=None):
        item = self.design_view.scene_ref.node_item_map.get(node_id)
        if not item:
            return
        node, parent = item.node, item.container
        values = {}
        if parent and parent.type_name == "Canvas":
            left, top, *_ = thickness(node.properties.get("Margin", 0))
            x, y = x-left, y-top
            if width is None and self.design_view.is_snap_enabled():
                x, y = self.design_view.snap_point(x, y)
            values.update({"Canvas.Left": round(x, 3), "Canvas.Top": round(y, 3)})
        if width is None and parent.type_name in ("Grid", "StackPanel"):
            items = self.design_view.scene_ref.node_item_map
            center = items[node_id].mapToParent(items[node_id]._rect.center())
            if parent.type_name == "Grid":
                values = self._grid_position(parent, center.x(), center.y())
            else:
                axis = 0 if parent.properties.get("Orientation") == "Horizontal" else 1
                index = sum(1 for other in parent.children if other is not node and
                            items[other.id].mapToParent(items[other.id]._rect.center()).toTuple()[axis]
                            < center.toTuple()[axis])
                if self.undo_stack.do(ReorderChild(self.document, parent, node, index)):
                    self._refresh_hierarchy_only()
                    self._schedule_xaml_refresh()
        if width is not None:
            values.update(Width=width, Height=height)
        if values and self.undo_stack.do(UpdateProperties(self.document, node_id, values, node)):
            self._schedule_interaction_ui_refresh()
            self._schedule_xaml_refresh()
        self.design_view.scene_ref.refresh_geometry(parent, node)

    def _handle_property_changed(self, property_name, value):
        node_id = self.selection.primary_id or self.document.root.id
        if self.undo_stack.do(UpdateNodePropertyCommand(self.document, node_id, property_name, value)):
            self._refresh_canvas_only(full_canvas=False)
            if property_name == "Name":
                self._refresh_hierarchy_only()
            self._refresh_xaml_only()

    def _refresh_canvas_only(self, *, full_canvas: bool) -> None:
        if self.center_tabs.currentWidget() is self.preview:
            self.preview.refresh_document(self.document)
        if full_canvas:
            self.design_view.load_document(self.document, self.selection.selected_ids)
        else:
            self.design_view.refresh_document(self.document, self.selection.selected_ids)

    def _refresh_hierarchy_only(self) -> None:
        self.hierarchy_panel.load_document(self.document, self.selection.selected_ids)

    def _refresh_properties_only(self) -> None:
        selected_id = self.selection.primary_id or self.document.root.id
        self.property_panel.load_node(self.document.find_node(selected_id), self.document.find_parent_of(selected_id))

    def _refresh_xaml_only(self) -> None:
        if hasattr(self, "documents"):
            self.documents.mark()
        if self.xaml_editor_panel.editor.document().isModified():
            self.statusBar().showMessage("XAML draft retained. Applying it will replace design changes.")
            return
        self.xaml_editor_panel.set_xaml_text(self.serializer.serialize_document(self.document))
        self.statusBar().showMessage("Ready")

    def _refresh_all(self, *, full_canvas: bool) -> None:
        if full_canvas:
            self.xaml_editor_panel.editor.document().setModified(False)
        self.selection.set_many([i for i in self.selection.selected_ids if self.document.find_node(i)])
        self._refresh_canvas_only(full_canvas=full_canvas)
        self._refresh_hierarchy_only()
        self._refresh_properties_only()
        self._refresh_xaml_only()

    def _refresh_selection_only(self) -> None:
        self.design_view.select_node(self.selection.selected_ids)
        self.hierarchy_panel.select_node(self.selection.selected_ids)
        self._refresh_properties_only()

    def closeEvent(self, event):
        self.documents.snapshot()
        if not getattr(self, "_discard_on_close", False) and any(
                s.document.is_dirty or s.draft is not None for s in self.documents.sessions):
            event.ignore()
            box = QMessageBox(QMessageBox.Warning, "Unsaved documents",
                              "Discard all unsaved changes and exit?", QMessageBox.Discard | QMessageBox.Cancel, self)
            box.setDefaultButton(QMessageBox.Cancel)
            box.finished.connect(self._confirm_exit)
            box.open()
            return
        for state in self.documents.sessions:
            self.recovery.clear(state)
        self.explorer.settings.setValue("workspace/layout", self.saveState())
        super().closeEvent(event)

    def _confirm_exit(self, answer):
        if answer == QMessageBox.Discard:
            self._discard_on_close = True
            self.close()
