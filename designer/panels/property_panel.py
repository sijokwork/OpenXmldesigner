"""Filterable inspector for metadata, attached properties and custom attributes."""
from PySide6.QtCore import Signal, QSignalBlocker, Qt
from PySide6.QtWidgets import QComboBox, QStyledItemDelegate, QLineEdit, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget
from designer.backends.wpf.metadata import WPF_CONTROL_METADATA


class PropertyDelegate(QStyledItemDelegate):
    choices = {
        "LastChildFill": ["True", "False"],
        "DockPanel.Dock": ["Top", "Bottom", "Left", "Right"],
        "Orientation": ["Vertical", "Horizontal"],
        "HorizontalAlignment": ["Left", "Center", "Right", "Stretch"],
        "VerticalAlignment": ["Top", "Center", "Bottom", "Stretch"],
        "Visibility": ["Visible", "Hidden", "Collapsed"],
        "Stretch": ["None", "Fill", "Uniform", "UniformToFill"],
        "IsEnabled": ["True", "False"],
        "IsChecked": ["True", "False"],
    }

    def createEditor(self, parent, option, index):
        if index.column() == 0:
            return None
        key = index.siblingAtColumn(0).data()
        if key in self.choices:
            combo = QComboBox(parent)
            combo.setEditable(True)
            combo.addItems([""] + self.choices[key])
            return combo
        return super().createEditor(parent, option, index)


class PropertyPanel(QWidget):
    property_changed = Signal(str, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.search = QLineEdit(placeholderText="Filter properties")
        self.tree = QTreeWidget()
        self.tree.setItemDelegate(PropertyDelegate(self.tree))
        self.tree.setHeaderLabels(["Property", "Value"])
        self.tree.setRootIsDecorated(False)
        self.tree.setColumnWidth(0, 145)
        layout = QVBoxLayout(self)
        layout.addWidget(self.search)
        layout.addWidget(self.tree)
        self.search.textChanged.connect(self._filter)
        self.tree.itemChanged.connect(self._edit)

    def load_node(self, node, parent=None):
        with QSignalBlocker(self.tree):
            self.tree.clear()
            if not node:
                return
            keys = set("Name Width Height MinWidth MinHeight MaxWidth MaxHeight Margin HorizontalAlignment VerticalAlignment Visibility Opacity UseLayoutRounding Style IsEnabled ToolTip Panel.ZIndex".split())
            keys.update(WPF_CONTROL_METADATA.get(node.type_name, {}).get("default_properties", {}))
            keys.update({"UniformGrid": ["Columns", "Rows", "FirstColumn"], "StackPanel": ["Orientation"], "WrapPanel": ["Orientation", "ItemWidth", "ItemHeight"],
                         "DockPanel": ["LastChildFill"], "Border": ["Padding", "BorderThickness", "BorderBrush", "CornerRadius"],
                         "Image": ["Source", "Stretch"], "Button": ["Padding", "Command"]}.get(node.type_name, []))
            if parent:
                keys.update({"DockPanel": ["DockPanel.Dock"], "Canvas": ["Canvas.Left", "Canvas.Top", "Canvas.Right", "Canvas.Bottom"],
                             "Grid": ["Grid.Column", "Grid.Row", "Grid.RowSpan", "Grid.ColumnSpan"]}.get(parent.type_name, []))
            keys.update(node.properties)
            for key in sorted(keys):
                if key.startswith("xmlns"):
                    continue
                item = QTreeWidgetItem(self.tree, [key, str(node.properties.get(key, ""))])
                item.setData(0, Qt.UserRole, key)
                item.setFlags(item.flags() | Qt.ItemIsEditable)
            self._filter()

    def _filter(self):
        for i in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(i)
            item.setHidden(self.search.text().lower() not in item.text(0).lower())

    def _edit(self, item, column):
        key = item.data(0, Qt.UserRole)
        if column == 0:
            with QSignalBlocker(self.tree):
                item.setText(0, key)
        else:
            self.property_changed.emit(key, item.text(1) or None)
