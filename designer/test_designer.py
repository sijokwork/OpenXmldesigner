"""Run from the package parent with QT_QPA_PLATFORM=offscreen python -B -m unittest designer.test_designer."""
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import patch
from xml.dom import minidom

from PySide6.QtCore import Qt, QPointF
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import QApplication

from designer.backends.wpf.parser import WpfParser
from designer.backends.wpf.serializer import WpfSerializer
from designer.core.document import DesignerDocument
from designer.main_window import MainWindow
from designer.panels.assistant_panel import parse_patch

APP = QApplication.instance() or QApplication([])


class DesignerTests(unittest.TestCase):
    def setUp(self):
        self.w = MainWindow()
        self.w.show()
        self.view = self.w.design_view
        self.scene = self.view.scene_ref
        QTest.qWait(10)

    def tearDown(self):
        self.w.close()
        self.w.deleteLater()
        QTest.qWait(5)

    def load(self, xml):
        self.w.xaml_editor_panel.editor.setPlainText(xml)
        self.w._apply_xaml_from_editor()
        return self.w.document.root

    def test_selection(self):
        self.w._handle_add_control("Button")
        key = self.w.selection.primary_id
        item = self.scene.node_item_map[key]
        spy = QSignalSpy(self.scene.selectionChanged)
        for _ in range(50):
            self.w._refresh_selection_only()
        self.assertEqual(spy.count(), 0)
        self.scene.clearSelection()
        item.setSelected(True)
        QTest.qWait(60)
        self.assertEqual(spy.count(), 2)
        self.assertFalse(self.w._selection_timer.isActive())
        self.assertEqual(self.w.selection.primary_id, key)
        self.assertEqual(self.w.hierarchy_panel.tree.selectedItems()[0].text(2), key)
        self.w._handle_property_changed("Name", "Go")
        self.assertIs(self.scene.node_item_map[key], item)
        self.assertEqual(self.w.document.find_node(key).properties["Name"], "Go")

    def test_gestures(self):
        root = self.load('<Canvas><Canvas Canvas.Left="300" Canvas.Top="200" Width="400" Height="300"/></Canvas>')
        parent = root.children[0]
        self.w._handle_canvas_control_dropped("Button", 341, 241, parent.id)
        node = parent.children[0]
        item = self.scene.node_item_map[node.id]
        self.assertEqual(item.scenePos(), QPointF(340,240))
        self.view.centerOn(item)
        QTest.qWait(30)

        def drag(x, y, dx, dy):
            start = self.view.mapFromScene(item.mapToScene(x, y))
            end = self.view.mapFromScene(item.mapToScene(x+dx, y+dy))
            widget = self.view.viewport()
            QTest.mousePress(widget, Qt.LeftButton, pos=start)
            QTest.mouseMove(widget, end, 10)
            QTest.mouseRelease(widget, Qt.LeftButton, pos=end)
            QTest.qWait(10)

        drag(30, 20, 38, 21)
        self.assertEqual(item.pos(), QPointF(80,60))
        self.assertEqual(node.properties["Canvas.Left"], 80)
        drag(120, 40, 41, 20)
        self.assertEqual(node.properties["Width"], 160)
        self.assertEqual(node.properties["Height"], 60)
        drag(0, 0, 20, 20)
        self.assertEqual(item.pos(), QPointF(100,80))
        self.assertEqual(node.properties["Width"], 140)
        self.w._undo()
        self.assertEqual(item.pos(), QPointF(80,60))
        self.w._undo()
        self.assertEqual(node.properties["Width"], 120)
        self.w._undo()
        self.assertEqual(item.pos(), QPointF(40,40))
        self.w._redo()
        self.assertEqual(item.pos(), QPointF(80,60))

    def test_layout(self):
        root = self.load("""<Grid Width="500" Height="300">
        <Grid.ColumnDefinitions><ColumnDefinition Width="100"/><ColumnDefinition Width="*"/>
        <ColumnDefinition Width="3*"/></Grid.ColumnDefinitions>
        <Grid.RowDefinitions><RowDefinition Height="Auto"/><RowDefinition/></Grid.RowDefinitions>
        <Button Height="50"/><StackPanel Grid.Row="1" Grid.Column="1" Grid.ColumnSpan="2" Orientation="Horizontal">
        <Button Width="60" Margin="5"/><Border Width="100" Padding="8"><TextBlock/></Border></StackPanel></Grid>""")
        stack = root.children[1]
        item = self.scene.node_item_map[stack.id]
        self.assertEqual(item.pos(), QPointF(100,50))
        self.assertEqual(item._rect.width(), 400)
        text = stack.children[1].children[0]
        self.assertEqual(self.scene.node_item_map[text.id].scenePos(), QPointF(178,58))
        self.w._handle_canvas_control_dropped("Button", 220, 55, root.id)
        self.assertEqual(root.children[-1].properties["Grid.Column"], 2)
        self.assertNotIn("Canvas.Left", root.children[-1].properties)

    def test_roundtrip(self):
        xml = """<Window xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml" xmlns:c="clr-namespace:Demo" x:Class="Demo.Main">
        <Window.Resources><c:Brush x:Key="K"/></Window.Resources><!--keep-->
        <Grid><StackPanel><Button/></StackPanel><StackPanel><Button/></StackPanel>
        <c:Box c:Box.Mode="A" Width="{Binding W}">A &amp; B</c:Box></Grid></Window>"""
        root = self.load(xml)
        self.assertEqual(len(self.scene.node_item_map), 6)
        root.properties["Title"] = 'a "quote" & <tag>'
        saved = WpfSerializer().serialize_document(DesignerDocument.from_json(self.w.document.to_json()))
        with minidom.parseString(saved) as dom:
            self.assertEqual(dom.documentElement.getAttribute("Title"), root.properties["Title"])
            self.assertEqual(dom.getElementsByTagName("c:Box")[0].firstChild.data, "A & B")
        self.assertIn("<!--keep-->", saved)
        self.assertIn('x:Key="K"', saved)
        self.assertEqual(saved, WpfSerializer().serialize_document(WpfParser().parse(saved)))

    def test_draft_and_inspector(self):
        self.w._handle_add_control("Button")
        editor = self.w.xaml_editor_panel.editor
        editor.insertPlainText("draft")
        tree = self.w.property_panel.tree
        tree.findItems("Width", Qt.MatchExactly)[0].setText(1, "Auto")
        self.w._refresh_xaml_only()
        self.assertIn("draft", editor.toPlainText())
        before = self.w.document
        with patch("designer.main_window.QMessageBox.critical") as warning:
            self.w._apply_xaml_from_editor()
            warning.assert_called_once()
        self.assertIs(self.w.document, before)

    def test_delete_nested(self):
        root = self.load("<Canvas><Border><Button/></Border><Button/></Canvas>")
        border = root.children[0]
        self.w.selection.set_single(border.id)
        self.w._refresh_selection_only()
        self.w._delete_selected_node()
        self.assertEqual(len(self.scene.node_item_map), 1)
        self.w._undo()
        self.assertIs(root.children[0], border)
        self.assertEqual(len(self.scene.node_item_map), 3)

    def test_material(self):
        self.w._handle_add_control("materialDesign:Card")
        self.w._handle_add_control("materialDesign:PackIcon")
        with minidom.parseString(self.w.xaml_editor_panel.get_xaml_text()) as dom:
            icon = dom.getElementsByTagName("materialDesign:PackIcon")[0]
            self.assertEqual(icon.parentNode.tagName, "materialDesign:Card")

    def test_assistant(self):
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                self.server.payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps({"choices":[{"message":{"content":'{"Width": 660}'}}]}).encode())

        with HTTPServer(("127.0.0.1", 0), Handler) as server:
            server.timeout = 2
            thread = threading.Thread(target=server.handle_request, daemon=True)
            thread.start()
            panel = self.w.assistant
            panel.endpoint.setText("http://127.0.0.1:%d/test" % server.server_port)
            panel.model.setText("mock")
            panel.prompt.setText("resize")
            with patch.object(panel.settings, "setValue"):
                panel.request()
                for _ in range(100):
                    QTest.qWait(20)
                    if panel.send.isEnabled():
                        break
            self.assertTrue(panel.apply_button.isEnabled(), panel.review.toPlainText())
            self.assertEqual(self.w.document.root.properties["Width"], 1280)
            panel.apply()
            self.assertEqual(self.w.document.root.properties["Width"], 660)
            self.w._undo()
            self.assertEqual(self.w.document.root.properties["Width"], 1280)
        with self.assertRaises(ValueError):
            parse_patch('{"xmlns": "bad"}')

    def test_startup_preview_and_git(self):
        QTest.qWait(30)
        self.assertTrue(self.view.mapToScene(self.view.viewport().rect()).boundingRect().contains(self.scene.canvas_item.rect()))
        self.w._handle_add_control("Button")
        self.w.center_tabs.setCurrentWidget(self.w.preview)
        self.assertEqual(len(self.w.preview.scene_ref.node_item_map), 1)
        self.assertFalse(self.w.preview.isInteractive())
        git = self.w.git_panel
        self.w.center_tabs.setCurrentWidget(git)
        for _ in range(100):
            QTest.qWait(20)
            if git.details.toPlainText():
                break
        self.assertGreater(git.graph.count(), 0)
        self.assertIn("##", git.details.toPlainText())
        self.assertFalse(git.graph.item(0).icon().isNull())
        git.inspect(git.graph.item(0))
        for _ in range(100):
            QTest.qWait(20)
            if git.details.toPlainText().startswith("commit "):
                break
        self.assertTrue(git.details.toPlainText().startswith("commit "))

    def test_reorder_and_xaml_undo(self):
        previous = self.w.document.root
        stack = self.load('<StackPanel><Button Height="40"/><Button Height="40"/></StackPanel>')
        first = stack.children[0]
        item = self.scene.node_item_map[first.id]
        item.setPos(0, 80)
        self.w._handle_canvas_item_moved(first.id, 0, 80)
        self.assertIs(stack.children[-1], first)
        self.assertEqual(item.pos().y(), 40)
        self.w._undo()
        self.assertIs(stack.children[0], first)
        self.w._undo()
        self.assertIs(self.w.document.root, previous)
        self.w._redo()
        self.assertIs(self.w.document.root, stack)

    def test_grid_move_and_dynamic_inspector(self):
        grid = self.load('<Grid Width="400"><Grid.ColumnDefinitions><ColumnDefinition/><ColumnDefinition/></Grid.ColumnDefinitions><Button/></Grid>')
        button = grid.children[0]
        item = self.scene.node_item_map[button.id]
        item.setPos(210, 0)
        self.w._handle_canvas_item_moved(button.id, 210, 0)
        self.assertEqual(item.pos().x(), 200)
        self.assertEqual(button.properties["Grid.Column"], 1)
        self.w._handle_canvas_selection_changed(button.id)
        QTest.qWait(10)
        tree = self.w.property_panel.tree
        self.assertTrue(tree.findItems("Grid.Column", Qt.MatchExactly))
        self.assertFalse(tree.findItems("Canvas.Left", Qt.MatchExactly))

    def test_dock_wrap_measure(self):
        root = self.load("""<DockPanel Width="250" Height="200">
          <StackPanel DockPanel.Dock="Top"><Button Height="25"/><Button Height="35"/></StackPanel>
          <WrapPanel><Button Width="160" Height="35"/><Button Width="120" Height="25"/></WrapPanel>
        </DockPanel>""")
        panel = root.children[-1]
        self.assertEqual(self.scene.node_item_map[panel.id].pos().y(), 60)
        self.assertEqual(self.scene.node_item_map[panel.children[-1].id].scenePos(), QPointF(0, 95))

    def test_catalog_and_theme(self):
        from designer.backends.wpf.metadata import register_control, WPF_CONTROL_METADATA
        from designer.panels.workspace import THEMES
        with patch.dict(WPF_CONTROL_METADATA):
            key = register_control("charts", "clr-namespace:Demo", "Plot", {"Width": 200})
            self.w._handle_add_control(key)
            saved = self.w.xaml_editor_panel.get_xaml_text()
            self.assertEqual(WpfParser().parse(saved).root.children[-1].type_name, "charts:Plot")
        from PySide6.QtGui import QActionGroup
        group = next(g for g in self.w.findChildren(QActionGroup)
                     if {a.text() for a in g.actions()} == set(THEMES))
        with patch("designer.panels.workspace.QSettings.setValue"):
            for action in group.actions():
                action.trigger()
                self.assertIn(THEMES[action.text()][0], self.w.styleSheet())
