"""
Design scene for the XAML Designer canvas.
"""

from __future__ import annotations

import math
from PySide6.QtCore import QSignalBlocker
from designer.canvas.layout import arrange, number

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QBrush, QPen
from PySide6.QtWidgets import QGraphicsRectItem, QGraphicsScene

from designer.backends.wpf.design_renderer import WpfDesignRenderer
from designer.canvas.design_item import DesignItem
from designer.core.document import DesignerDocument



class DesignScene(QGraphicsScene):
    """
    Graphics scene representing the editable design surface.
    """

    item_moved = Signal(str, float, float)
    item_resized = Signal(str, float, float, float, float)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)

        self._renderer = WpfDesignRenderer()
        self._canvas_width = 1280
        self._canvas_height = 720
        self.canvas_item: QGraphicsRectItem | None = None
        self.node_item_map: dict[str, DesignItem] = {}
        self._grid_visible = True
        self._grid_size = 20
        self._document: DesignerDocument | None = None

        self._init_scene()

    def _init_scene(self) -> None:
        self.setSceneRect(0, 0, 4000, 4000)
        self.setBackgroundBrush(QBrush(QColor("#2b2b2b")))
        self._create_canvas()

    def _create_canvas(self) -> None:
        canvas_rect = QRectF(0, 0, self._canvas_width, self._canvas_height)

        self.canvas_item = QGraphicsRectItem(canvas_rect)
        self.canvas_item.setBrush(Qt.NoBrush)
        self.canvas_item.setPen(QPen(QColor("#999999"), 1, Qt.SolidLine))
        self.addItem(self.canvas_item)

    def _reset_scene(self) -> None:
        self.clear()
        self.node_item_map.clear()
        self._create_canvas()

    def set_grid_visible(self, visible: bool) -> None:
        self._grid_visible = visible
        self.invalidate()

    def is_grid_visible(self) -> bool:
        return self._grid_visible

    def grid_size(self) -> int:
        return self._grid_size

    def load_document(self, document: DesignerDocument) -> None:
        """
        Full rebuild. Use only for file open/new/apply-xaml or major resets.
        """
        self._document = document
        with QSignalBlocker(self):
            self._reset_scene()
        self.refresh_from_document()

    def refresh_from_document(self):
        root = self._document.root
        width = max(1, number(root.properties.get("Width"), 1280))
        height = max(1, number(root.properties.get("Height"), 720))
        width, height = getattr(self, "screen_size", None) or (width, height)
        if self.canvas_item.rect() != QRectF(0, 0, width, height):
            self.canvas_item.setRect(0, 0, width, height)
            self.invalidate()
        self.setSceneRect(-1000, -1000, width+2000, height+2000)
        color = QColor(getattr(self, "paper_override", None) or str(root.properties.get("Background", "white")))
        if color != getattr(self, "_paper", None):
            self._paper = color if color.isValid() else QColor("white")
            self.invalidate()
        self.grids = {}
        live = set()
        self._sync(root, None, width, height, live)
        with QSignalBlocker(self):
            # Hold references until every stale branch is detached. Qt owns descendants.
            stale = self.node_item_map.keys() - live
            removed = [self.node_item_map.pop(key) for key in stale]
            for item in removed:
                owner = item.parentItem()
                if owner is None or owner.node_id not in stale:
                    item.setParentItem(None)
                    self.removeItem(item)

    def refresh_geometry(self, parent, node):
        # Canvas positioning is independent of siblings.
        if parent.type_name not in ("Canvas", "Grid", "StackPanel"):
            self.refresh_from_document()
            return
        owner = self.node_item_map.get(parent.id)
        bounds = owner._rect if owner else self.canvas_item.rect()
        self._sync(parent, owner, bounds.width(), bounds.height(), set(), node if parent.type_name == "Canvas" else None)

    def _sync(self, parent, owner, width, height, live, only=None):
        children = [only] if only else parent.children
        boxes, cols, rows = arrange(parent, width, height, children)
        if parent.type_name == "Grid":
            self.grids[parent.id] = cols, rows
        for node, box in zip(children, boxes):
            live.add(node.id)
            kind, props = node.type_name, node.properties
            item = self.node_item_map.get(node.id)
            created = item is None
            if created:
                item = DesignItem(node.id, self._renderer.get_display_text(kind, props), *box,
                                  self._renderer.get_background(kind, props), self._renderer.get_foreground(kind, props))
                item.preview = getattr(self, "preview", False)
                item.moved.connect(self.item_moved.emit)
                item.resized.connect(self.item_resized.emit)
                self.node_item_map[node.id] = item
                self.addItem(item)
            item.node, item.container = node, parent
            if item.parentItem() is not owner:
                item.setParentItem(owner)
            movable = parent.type_name in ("Canvas", "StackPanel", "Grid")
            locked = node.xml_context.get("locked", False)
            item.setFlag(DesignItem.ItemIsMovable, movable and not locked)
            if getattr(item, "locked", False) != locked:
                item.locked = locked
                item._update_handle_visibility()
            if kind == "ScrollViewer":
                item.setFlag(DesignItem.ItemClipsChildrenToShape, True)
            item.setZValue(number(props.get("Panel.ZIndex")))
            state = (box, kind, props)
            if item.model_state != state or item.pos() != QPointF(*box[:2]) or item._rect != QRectF(0,0,*box[2:]):
                if not created:
                    item.apply_model_state(x=box[0], y=box[1], width=box[2], height=box[3],
                    title=self._renderer.get_display_text(kind, props),
                    background=self._renderer.get_background(kind, props),
                    foreground=self._renderer.get_foreground(kind, props))
                font = item.label.font()
                font.setPixelSize(max(1, min(512, int(number(props.get("FontSize"), 12)))))
                item.label.setFont(font)
                if item.preview:
                    self._preview_label(item, kind, props, box[2], box[3])
                item.setVisible(props.get("Visibility") not in ("Collapsed", "Hidden"))
                item.setOpacity(max(0, min(1, number(props.get("Opacity"), 1))))
                item.model_state = box, kind, props.copy()
            if node.children or kind == "Grid":
                self._sync(node, item, *box[2:], live)

    @staticmethod
    def _preview_label(item, kind, props, width, height):
        from PySide6.QtGui import QFontMetricsF
        from designer.canvas.layout import thickness
        left, top, right, bottom = thickness(props.get("Padding", 0))
        label = item.label
        metrics = QFontMetricsF(label.font())
        available = max(0, width-left-right)
        if props.get("TextWrapping") in ("Wrap", "WrapWithOverflow"):
            lines = []
            for paragraph in label.text().split("\n"):
                line = ""
                for word in paragraph.split():
                    candidate = (line+" "+word).strip()
                    if line and metrics.horizontalAdvance(candidate) > available:
                        lines.append(line)
                        line = word
                    else:
                        line = candidate
                lines.append(line)
            label.setText("\n".join(lines))
        elif label.text() and kind in ("TextBlock", "Button", "TextBox"):
            label.setText(metrics.elidedText(label.text(), Qt.ElideRight, available))
        default = "Center" if kind=="Button" else "Left"
        align = props.get("HorizontalContentAlignment", props.get("TextAlignment", default))
        vertical = props.get("VerticalContentAlignment", default)
        x = (available-label.boundingRect().width()) * {"Center":.5, "Right":1}.get(align,0)
        y = (height-top-bottom-label.boundingRect().height()) * {"Center":.5, "Bottom":1}.get(vertical,0)
        label.setPos(left+max(0,x), top+max(0,y))

    def select_node(self, node_id):
        ids = node_id if isinstance(node_id, list) else [node_id]
        wanted = {self.node_item_map[key] for key in ids if key in self.node_item_map}
        selected = set(self.selectedItems())
        if wanted == selected:
            return
        with QSignalBlocker(self):
            for item in selected - wanted:
                item.setSelected(False)
            for item in wanted - selected:
                item.setSelected(True)
            if len(wanted) == 1:
                next(iter(wanted)).setFocus()

    def item_at_scene_pos(self, x: float, y: float) -> str | None:
        found_items = self.items(QPointF(x, y))
        for item in found_items:
            if isinstance(item, DesignItem):
                return item.node_id
        return None

    def drawBackground(self, painter, rect: QRectF) -> None:
        super().drawBackground(painter, rect)

        if self.canvas_item is None:
            return

        canvas_rect = self.canvas_item.rect()
        visible_rect = rect.intersected(canvas_rect)

        painter.fillRect(visible_rect, getattr(self, "_paper", QColor("white")))
        if not self._grid_visible or visible_rect.isEmpty():
            return

        grid = self._grid_size
        left = int(math.floor(visible_rect.left() / grid) * grid)
        top = int(math.floor(visible_rect.top() / grid) * grid)
        right = int(math.ceil(visible_rect.right()))
        bottom = int(math.ceil(visible_rect.bottom()))

        painter.save()
        painter.setPen(QPen(QColor("#ececec"), 1, Qt.SolidLine))

        x = left
        while x <= right:
            painter.drawLine(x, visible_rect.top(), x, visible_rect.bottom())
            x += grid

        y = top
        while y <= bottom:
            painter.drawLine(visible_rect.left(), y, visible_rect.right(), y)
            y += grid

        painter.restore()