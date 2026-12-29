"""Offline appearance and library catalog."""
import json
from designer.panels.libraries import library_dialog, resource_dialog
from pathlib import Path
from PySide6.QtCore import QSettings
from PySide6.QtGui import QColor, QActionGroup
from PySide6.QtWidgets import (QFileDialog, QMessageBox, QDialog, QFormLayout, QSpinBox,
    QFontComboBox, QLineEdit, QDialogButtonBox, QCheckBox, QComboBox)
from designer.backends.wpf.metadata import register_control


THEMES = {
    "Fluent Dark": ["#161719", "#27282c", "#f8fafc", "#1163a2"],
    "Fluent Light": ["#e8ebf0", "#ffffff", "#1d2935", "#0067b8"],
    "Material Dark": ["#17141e", "#282334", "#f7f1ff", "#7043a4"],
    "Material Light": ["#f0ebfa", "#fffbfe", "#231e2d", "#6941a0"],
    "High Contrast": ["#000000", "#080808", "#ffffff", "#034daa"],
    "Glass Dark": ["#10182a", "#1c2941", "#e2eafa", "#355fa3"],
    "Glass Light": ["#dbe5f2", "#f9fcff", "#203350", "#2762b2"],
    "Lagoon": ["#0b222a", "#15353d", "#defafa", "#05756e"],
}


def workspace_menu(window):
    settings = QSettings("Designer", "XamlDesigner")
    menu = window.menuBar().addMenu("Workspace")
    themes = menu.addMenu("Theme")
    group = QActionGroup(window)

    def apply(name):
        base, panel, ink, accent = THEMES[name]
        accent = settings.value("accent", "") or accent
        spacing = settings.value("spacing", 5, type=int)
        font = window.font()
        font.setFamily(settings.value("family", font.family()))
        font.setPointSize(settings.value("points", 10, type=int))
        window.setFont(font)
        panel_color = QColor(panel)
        glass = f"rgba({panel_color.red()}, {panel_color.green()}, {panel_color.blue()}, 218)"
        window.setStyleSheet(f"""
            QMainWindow {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 {base},stop:1 {panel}); }}
            QWidget {{ color:{ink}; selection-background-color:{accent}; selection-color:white; }}
            QMenuBar,QMenu,QStatusBar,QToolBar,QTabBar::tab,QComboBox,QPushButton {{background:{panel}; padding:{spacing}px;}}
            QDockWidget::title,QHeaderView::section {{background:{base}; padding:7px; font-weight:600;}}
            QAbstractItemView,QPlainTextEdit,QLineEdit,QTabWidget::pane,QPushButton,QComboBox {{
                background:{glass}; border:1px solid rgba(130,160,200,85); border-radius:7px; padding:4px; }}
            QMenu::item:selected,QToolButton:hover,QPushButton:hover,QTabBar::tab:selected,QMenuBar::item:selected {{
                background:{accent}; color:white; border-radius:5px; }}
            QToolBar {{spacing:6px; border:none;}}
        """)
        window.design_view.scene_ref.setBackgroundBrush(QColor(base))

    def preferences():
        dialog = QDialog(window)
        dialog.setWindowTitle("Workspace settings")
        form = QFormLayout(dialog)
        palette = QComboBox()
        palette.addItems(THEMES)
        palette.setCurrentText(settings.value("theme", current))
        form.addRow("Appearance", palette)
        font = QFontComboBox()
        font.setCurrentFont(window.font())
        form.addRow("Font", font)
        accent = QLineEdit(settings.value("accent", ""))
        accent.setPlaceholderText("Theme default")
        form.addRow("Accent", accent)
        fields = {}
        for key, label, default, low, high in [
            ("autosave", "Recovery seconds (0 disables)", 60, 0, 3600),
            ("points", "Font size", 10, 8, 20), ("spacing", "Padding", 5, 1, 12),
            ("grid", "Grid spacing", 20, 2, 100), ("width", "New width", 1280, 100, 16384),
            ("height", "New height", 720, 100, 16384)]:
            field = QSpinBox()
            field.setRange(low, high)
            field.setValue(settings.value(key, default, type=int))
            form.addRow(label, field)
            fields[key] = field
        snap = QCheckBox()
        snap.setChecked(window.snap_to_grid_action.isChecked())
        form.addRow("Snap to grid", snap)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if dialog.exec():
            if accent.text() and not QColor(accent.text()).isValid():
                QMessageBox.warning(window, "Accent", "Choose a valid colour")
                return
            settings.setValue("accent", QColor(accent.text()).name() if accent.text() else "")
            settings.setValue("family", font.currentFont().family())
            for key, field in fields.items():
                settings.setValue(key, field.value())
            window.recovery.interval(fields["autosave"].value())
            settings.setValue("snap", snap.isChecked())
            window.snap_to_grid_action.setChecked(snap.isChecked())
            window._toggle_snap_to_grid()
            window.design_view.scene_ref._grid_size = fields["grid"].value()
            window.design_view.scene_ref.invalidate()
            for action in group.actions():
                if action.text() == palette.currentText():
                    action.trigger()

    menu.addAction("Settings…", preferences)
    window.design_view.scene_ref._grid_size = settings.value("grid", 20, type=int)
    window.snap_to_grid_action.setChecked(settings.value("snap", True, type=bool))
    window._toggle_snap_to_grid()

    def choose(action):
        settings.setValue("theme", action.text())
        apply(action.text())

    current = settings.value("theme", "Glass Dark")
    if current not in THEMES:
        current = "Glass Dark"
    for name in THEMES:
        action = themes.addAction(name)
        action.setCheckable(True)
        group.addAction(action)
        action.setChecked(name == current)
    group.triggered.connect(choose)
    apply(current)

    def theme_file(export):
        choose_file = QFileDialog.getSaveFileName if export else QFileDialog.getOpenFileName
        path, _ = choose_file(window, "Designer appearance", "", "Theme (*.json)")
        if not path:
            return
        try:
            defaults = {"theme": current, "family": window.font().family(), "accent": "", "points": 10, "spacing": 5}
            if export:
                values = {key: settings.value(key, default, type=type(default)) for key, default in defaults.items()}
                Path(path).write_text(json.dumps(values, indent=2), encoding="utf-8")
                return
            values = json.loads(Path(path).read_text(encoding="utf-8"))
            if (not isinstance(values, dict) or set(values) != set(defaults)
                    or any(type(values[k]) is not type(v) for k,v in defaults.items())
                    or values["theme"] not in THEMES or not 8 <= values["points"] <= 20
                    or not 1 <= values["spacing"] <= 12
                    or values["accent"] and not QColor(values["accent"]).isValid()):
                raise ValueError("Invalid appearance settings")
            for key, value in values.items():
                settings.setValue(key, value)
            for action in group.actions():
                if action.text() == values["theme"]:
                    action.trigger()
        except (OSError, ValueError, TypeError) as exc:
            QMessageBox.warning(window, "Designer appearance", str(exc))

    menu.addAction("Import appearance…", lambda: theme_file(False))
    menu.addAction("Export appearance…", lambda: theme_file(True))

    def load_library():
        path, _ = QFileDialog.getOpenFileName(window, "Import control catalog", "", "JSON (*.json)")
        if not path:
            return
        try:
            catalog = json.loads(Path(path).read_text(encoding="utf-8"))
            for name, defaults in catalog["controls"].items():
                key = register_control(catalog["prefix"], catalog["namespace"], name, defaults)
                listing = window.toolbox_panel.control_list
                if not any(listing.item(i).text() == key for i in range(listing.count())):
                    listing.addItem(key)
            window.catalogs = [*getattr(window, "catalogs", []), catalog]
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
            QMessageBox.warning(window, "Control catalog", str(exc))

    from designer.panels.packages import Packages
    from designer.panels.libraries import merge_dictionary
    menu.addAction("Project and NuGet…", lambda: Packages(window).exec())
    menu.addAction("Merge local dictionary into open App.xaml…", lambda: merge_dictionary(window))

    def export_catalog():
        catalogs = getattr(window, "catalogs", [])
        if not catalogs:
            QMessageBox.information(window, "Catalog", "Import a control catalog first.")
            return
        path, _ = QFileDialog.getSaveFileName(window, "Export most recent catalog", "", "JSON (*.json)")
        if path:
            try:
                Path(path).write_text(json.dumps(catalogs[-1], indent=2), encoding="utf-8")
            except OSError as exc:
                QMessageBox.warning(window, "Catalog", str(exc))

    menu.addAction("Export last catalog…", export_catalog)
    menu.addAction("Libraries and resources…", lambda: library_dialog(window))
    menu.addAction("New WPF resource dictionary", lambda: window.documents.add(window.parser.parse("<ResourceDictionary/>")))
    menu.addAction("Add WPF resource…", lambda: resource_dialog(window))
    menu.addAction("Import WPF control catalog…", load_library)
    return menu


def workspace_layout(window, menu):
    from PySide6.QtWidgets import QDockWidget, QStyle, QToolBar
    from PySide6.QtCore import Qt
    settings = window.explorer.settings
    rail = QToolBar("Activity", window)
    rail.setObjectName("Activity")
    window.addToolBar(Qt.LeftToolBarArea, rail)
    icons = {"Project": QStyle.SP_DirIcon, "Toolbox": QStyle.SP_FileDialogListView,
             "Hierarchy": QStyle.SP_FileDialogDetailedView, "Properties": QStyle.SP_FileDialogContentsView,
             "XAML": QStyle.SP_FileIcon, "Design assistant": QStyle.SP_MessageBoxInformation}
    for dock in window.findChildren(QDockWidget):
        title = dock.windowTitle()
        if title in icons:
            def show(checked=False, panel=dock):
                panel.show()
                panel.raise_()
            rail.addAction(window.style().standardIcon(icons[title]), title, show)
    rail.addAction(window.style().standardIcon(QStyle.SP_BrowserReload), "Source control",
                   lambda: window.center_tabs.setCurrentWidget(window.git_panel))
    menu.addAction(rail.toggleViewAction())
    layouts = menu.addMenu("Saved workspaces")
    for slot in ("Design", "Source", "Review"):
        key = "workspace/slots/"+slot
        section = layouts.addMenu(slot)
        section.addAction("Save current layout", lambda checked=False, k=key: settings.setValue(k, window.saveState()))
        def restore(checked=False, k=key):
            if not settings.contains(k) or not window.restoreState(settings.value(k)):
                window.statusBar().showMessage("Save this workspace first.", 4000)
        section.addAction("Restore", restore)
