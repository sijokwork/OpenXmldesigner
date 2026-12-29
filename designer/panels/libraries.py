"""Project-scoped design metadata. Never loads assemblies or writes project files."""
from pathlib import Path
import json
import os
from hashlib import sha256
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFileDialog, QLabel,
    QMessageBox, QPlainTextEdit, QPushButton, QVBoxLayout)
from designer.backends.wpf.metadata import register_control, MATERIAL_NS, WPF_CONTROL_METADATA

PROFILES = {
    "Standard WPF": ("", "", "", []),
    "MaterialDesignInXamlToolkit": ("MaterialDesignThemes", "materialDesign", MATERIAL_NS,
                                     ["Card", "PackIcon", "Chip", "DialogHost"]),
    "WPF UI": ("WPF-UI", "ui", "http://schemas.lepo.co/wpfui/2022/xaml", ["NavigationView", "Card", "TextBox"]),
    "MahApps.Metro": ("MahApps.Metro", "metro", "http://metro.mahapps.com/winfx/xaml/controls", ["Tile", "ToggleSwitch"]),
    "ModernWpf": ("ModernWpfUI", "modern", "http://schemas.modernwpf.com/2019", ["NavigationView", "NumberBox"]),
}


def cache_versions(package):
    cache = Path(os.environ.get("NUGET_PACKAGES") or Path.home()/".nuget/packages")
    folder = cache / package.lower()
    if package and folder.is_dir():
        return sorted(p.name for p in folder.iterdir() if p.is_dir())
    return []


def profile_key(host):
    return "profiles/" + sha256(str(host.explorer.root).encode()).hexdigest()


def activate(host, name):
    listing = host.toolbox_panel.control_list
    for i in reversed(range(listing.count())):
        if listing.item(i).text() in getattr(host, "profile_controls", []):
            listing.takeItem(i)
    package, prefix, namespace, controls = PROFILES[name]
    host.profile_controls = []
    for control in controls:
        key = prefix+":"+control
        if key not in WPF_CONTROL_METADATA:
            register_control(prefix, namespace, control, {"Width": 180, "Height": 48})
        if not any(listing.item(i).text() == key for i in range(listing.count())):
            listing.addItem(key)
            host.profile_controls.append(key)


def library_dialog(host):
    dialog = QDialog(host)
    dialog.setWindowTitle("Project libraries and resources")
    dialog.resize(570, 510)
    layout = QVBoxLayout(dialog)
    profile = QComboBox()
    profile.addItems(PROFILES)
    settings = QSettings("Designer", "XamlDesigner")
    profile.setCurrentText(settings.value(profile_key(host), "Standard WPF"))
    info = QPlainTextEdit(readOnly=True)
    reference = QComboBox()
    reference.addItems(["StaticResource", "DynamicResource"])
    styles = QComboBox()
    styles.addItem("Leave style unchanged")
    _, dictionaries, found, refs = host.explorer.catalog
    for source, keys in found.items():
        for key in keys:
            styles.addItem(key+"  ·  "+source, key)
    def update():
        package, prefix, ns, controls = PROFILES[profile.currentText()]
        description = dict(package=package, declared=refs.get(package), cached=cache_versions(package),
                           namespace=ns, prefix=prefix, controls=controls or [k for k in WPF_CONTROL_METADATA if ":" not in k],
                           project_packages=refs, project_dictionaries=dictionaries, discovered_styles=found,
                           imported_catalogs=getattr(host, "catalogs", []))
        info.setPlainText(json.dumps(description, indent=2, ensure_ascii=False))
    profile.currentTextChanged.connect(update)
    update()
    def import_dictionary():
        path, _ = QFileDialog.getOpenFileName(dialog, "Open dictionary as document", "", "XAML (*.xaml)")
        if path:
            try:
                if host.parser.parse(Path(path).read_text(encoding="utf-8-sig")).root.type_name != "ResourceDictionary":
                    raise ValueError("Choose a ResourceDictionary document")
                dialog.reject()
                host.open_path(path)
            except Exception as exc:
                QMessageBox.warning(dialog, "Resource dictionary", str(exc))
    load = QPushButton("Open local resource dictionary…")
    load.clicked.connect(import_dictionary)
    buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    for widget in [profile, info, load, QLabel("Apply discovered style to selection (verify scope in WPF)"), reference, styles, buttons]:
        layout.addWidget(widget)
    if dialog.exec():
        settings.setValue(profile_key(host), profile.currentText())
        activate(host, profile.currentText())
        if styles.currentData():
            host._handle_property_changed("Style", "{"+reference.currentText()+" "+styles.currentData()+"}")


def resource_dialog(host):
    from copy import deepcopy
    from PySide6.QtWidgets import QLineEdit
    from designer.backends.wpf.resources import TYPES, with_resource
    from designer.core.commands import ReplaceRoot
    if host.xaml_editor_panel.editor.document().isModified():
        host.statusBar().showMessage("Resolve your draft before editing resources.", 5000)
        return
    dialog = QDialog(host)
    dialog.setWindowTitle("WPF resources")
    layout = QVBoxLayout(dialog)
    kind, key, value = QComboBox(), QLineEdit(), QLineEdit()
    kind.addItems(TYPES)
    key.setPlaceholderText("Resource key")
    value.setPlaceholderText("Colour, font family or thickness")
    sample = QPlainTextEdit(readOnly=True)
    sample.setMinimumWidth(460)
    buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    for widget in (QLabel("Add to the open root's resources. Review generated XAML below."), kind, key, value, sample, buttons):
        layout.addWidget(widget)
    def preview():
        from designer.backends.wpf.resources import entry
        try:
            sample.setPlainText(entry(kind.currentText(), key.text(), value.text()))
        except ValueError as exc:
            sample.setPlainText(str(exc))
    kind.currentTextChanged.connect(preview)
    key.textChanged.connect(preview)
    value.textChanged.connect(preview)
    while dialog.exec():
        try:
            doc = deepcopy(host.document)
            with_resource(doc, kind.currentText(), key.text(), value.text())
            host.parser.parse(host.serializer.serialize_document(doc))
            host.undo_stack.do(ReplaceRoot(host.document, doc.root))
            host._refresh_all(full_canvas=False)
            return
        except Exception as exc:
            QMessageBox.warning(dialog, "Resources", str(exc))


def merge_dictionary(host):
    """Preview a verified local dictionary URI in the current application."""
    from xml.dom import minidom
    from urllib.parse import quote
    from designer.core.commands import ReplaceRoot
    doc = host.document
    if doc.root.type_name != "Application" or not doc.file_path or host.xaml_editor_panel.editor.document().isModified():
        QMessageBox.information(host, "Merge dictionary", "Open App.xaml and resolve any source draft first.")
        return
    base = Path(doc.file_path).parent
    path, _ = QFileDialog.getOpenFileName(host, "Select a project dictionary", str(base), "XAML (*.xaml)")
    if not path:
        return
    try:
        target = Path(path).resolve()
        uri = quote(target.relative_to(base).as_posix(), safe="/")
        if host.parser.parse(target.read_text(encoding="utf-8-sig")).root.type_name != "ResourceDictionary":
            raise ValueError("Choose a local ResourceDictionary under the application folder.")
        original = host.serializer.serialize_document(doc)
        with minidom.parseString(original) as dom:
            def child(parent, name):
                for node in parent.childNodes:
                    if getattr(node, "tagName", None) == name:
                        return node
                return parent.insertBefore(dom.createElement(name), parent.firstChild)
            resources = child(dom.documentElement, "Application.Resources")
            if any(n.nodeType == n.ELEMENT_NODE and n.tagName != "ResourceDictionary" for n in resources.childNodes):
                raise ValueError("Inline resources need manual integration.")
            dictionary = child(resources, "ResourceDictionary")
            if dictionary.hasAttribute("Source"):
                raise ValueError("Edit the referenced dictionary separately.")
            merged = child(dictionary, "ResourceDictionary.MergedDictionaries")
            from urllib.parse import unquote
            for entry in merged.getElementsByTagName("ResourceDictionary"):
                if (base/unquote(entry.getAttribute("Source"))).resolve() == target:
                    raise ValueError("Dictionary already present.")
            entry = merged.appendChild(dom.createElement("ResourceDictionary"))
            entry.setAttribute("Source", uri)
            changed = "".join(n.toxml() for n in dom.childNodes)
        updated = host.parser.parse(changed)
        if host._review_source(original, host.serializer.serialize_document(updated)):
            host.undo_stack.do(ReplaceRoot(doc, updated.root))
            host._refresh_all(full_canvas=False)
    except Exception as exc:
        QMessageBox.warning(host, "Dictionary retained unchanged", str(exc))
