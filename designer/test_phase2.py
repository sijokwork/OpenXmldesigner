import json
import subprocess
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import Qt, QProcess
from PySide6.QtTest import QTest, QSignalSpy
from PySide6.QtWidgets import QApplication, QMessageBox
from designer.main_window import MainWindow
from designer.panels.project import inventory
from designer.panels.grid_editor import GridChange, GridDialog
from designer.core.operations import propose
from designer.panels.components import TEMPLATES
from designer.panels.libraries import cache_versions

APP = QApplication.instance() or QApplication([])


def wait_for(predicate):
    for _ in range(200):
        QTest.qWait(15)
        if predicate():
            return
    raise AssertionError("Timed out waiting for Qt operation")


class PhaseTwo(unittest.TestCase):
    def setUp(self):
        self.w = MainWindow()
        self.w.show()
        self.scene = self.w.design_view.scene_ref
        self.editor = self.w.xaml_editor_panel.editor
        self.temp = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp.name)
        QTest.qWait(10)

    def tearDown(self):
        self.w.hide()
        self.w.deleteLater()
        QTest.qWait(10)
        self.temp.cleanup()

    def load(self, text):
        self.editor.setPlainText(text)
        self.w._apply_xaml_from_editor()
        return self.w.document.root

    def test_project_index(self):
        sln = self.folder/"Test.sln"
        sln.touch()
        (self.folder/"Demo.csproj").write_text('<Project><ItemGroup><PackageReference Include="Kit" Version="1.2"/></ItemGroup></Project>')
        (self.folder/"Theme.xaml").write_text('<ResourceDictionary xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"><Style x:Key="RealStyle"/></ResourceDictionary>')
        code = self.folder/"Main.xaml.cs"
        code.write_text('do not execute')
        with patch.object(self.w.explorer.settings, "setValue"):
            self.w.open_path(sln)
            wait_for(lambda: self.w.explorer.catalog[0])
        self.assertEqual(self.w.explorer.catalog, inventory(self.folder))
        _, dictionaries, styles, packages = self.w.explorer.catalog
        self.assertEqual(dictionaries, ["Theme.xaml"])
        self.assertEqual(styles["Theme.xaml"], ["RealStyle"])
        self.assertEqual(packages, {"Kit":"1.2"})
        self.w.explorer.search.setText(".cs")
        self.assertEqual(self.w.explorer.results.count(), 2)
        self.assertEqual(code.read_text(), "do not execute")
        (self.folder/"kit/1.2").mkdir(parents=True)
        with patch.dict("os.environ", NUGET_PACKAGES=str(self.folder)):
            self.assertEqual(cache_versions("Kit"), ["1.2"])

    def test_documents(self):
        self.w._handle_add_control("Button")
        doc = self.w.document
        self.editor.insertPlainText("broken draft")
        path = self.folder/"Other.xaml"
        path.write_text("<Grid/>")
        self.w.open_path(path)
        self.w.open_path(path)
        self.assertEqual(self.w.documents.count(), 2)
        self.assertFalse(self.w.undo_stack.undo())
        self.w.documents.setCurrentIndex(0)
        self.assertIs(doc, self.w.document)
        self.assertIn("broken draft", self.editor.toPlainText())
        self.assertTrue(self.editor.document().isModified())
        self.assertIn("•", self.w.documents.tabText(0))
        self.w._discard_draft()
        self.w._undo()
        self.assertFalse(doc.root.children)

    def test_grid_edit_and_resize(self):
        root = self.load('<Grid Width="600" Height="400"><Grid.ColumnDefinitions><!--keep--><ColumnDefinition MinWidth="20" Width="100"/><ColumnDefinition/></Grid.ColumnDefinitions><Button Grid.Column="1"/></Grid>')
        dialog = GridDialog(self.w, root)
        dialog.table.horizontalHeader().resizeSection(0, 160)
        self.assertEqual(dialog.specs["Column"][0], "160")
        dialog.append()
        dialog.remove()
        dialog.specs["Row"] = ["Auto","2*"]
        self.w.undo_stack.do(GridChange(self.w.document, root, dialog.specs))
        self.w._refresh_all(full_canvas=False)
        self.assertEqual(self.scene.grids[root.id][0], [0,160,600])
        self.assertIn("<!--keep-->", self.editor.toPlainText())
        self.assertIn('MinWidth="20"', self.editor.toPlainText())
        self.w._undo()
        self.assertEqual(self.scene.grids[root.id][0], [0,100,600])
        self.w._redo()
        self.assertEqual(len(self.scene.grids[root.id][1]), 3)

    def test_preview_uniform(self):
        root = self.load('<Grid><UniformGrid Columns="3" UseLayoutRounding="True"><Button/><Button/><Button/></UniformGrid></Grid>')
        self.w.center_tabs.setCurrentWidget(self.w.preview)
        self.w.screens.preset.setCurrentIndex(1)
        child = root.children[0].children[-1]
        graphic = self.w.preview.scene_ref.node_item_map[child.id]
        self.assertEqual(graphic.x()+graphic._rect.width(), 800)
        self.assertFalse(graphic.handles)
        self.assertNotIn("Width", root.properties)

    def test_xml_and_diagnostics(self):
        source = '<!--before--><Grid xmlns:q="urn:test" xmlns:d="urn:d" d:Width="900"><Grid.Resources><q:Thing Value="{Binding Name}"/></Grid.Resources><TextBlock xml:space="preserve">   </TextBlock></Grid><!--after-->'
        root = self.load(source)
        for piece in ('<!--before-->', '<!--after-->', 'd:Width="900"', 'q:Thing', '{Binding Name}', '>   </TextBlock>'):
            self.assertIn(piece, self.editor.toPlainText())
        self.editor.setPlainText("<Grid>\n</Canvas>")
        self.assertIsNone(self.w.xaml_editor_panel.check())
        self.assertEqual(len(self.editor.extraSelections()), 1)
        self.assertIs(self.w.document.root, root)

    def test_group_undo_and_selection(self):
        root = self.load('<Canvas><Button Canvas.Left="20"/><Button Canvas.Left="200"/></Canvas>')
        ids = [n.id for n in root.children]
        self.w._handle_canvas_selection_changed(ids)
        QTest.qWait(20)
        spy = QSignalSpy(self.scene.selectionChanged)
        for _ in range(20):
            self.w._refresh_selection_only()
        self.assertEqual(spy.count(), 0)
        self.assertEqual(len(self.scene.selectedItems()), 2)
        self.w._arrange("Group")
        group = self.w.document.root.children[0]
        self.assertEqual([n.id for n in group.children], ids)
        self.w._undo()
        self.assertIs(root, self.w.document.root)
        self.assertEqual(self.scene.node_item_map[ids[1]].x(), 200)
        self.w._redo()
        self.assertEqual(len(self.scene.node_item_map), 3)

    def test_alignment_clipboard(self):
        root = self.load('<Canvas><Button Canvas.Top="20"/><Button Canvas.Top="200"/></Canvas>')
        self.w.selection.set_many([n.id for n in root.children])
        self.w._arrange("Top")
        self.assertEqual(root.children[1].properties["Canvas.Top"], 20)
        self.w._undo()
        self.assertEqual(root.children[1].properties["Canvas.Top"], "200")
        self.w._cut()
        self.assertEqual(len(self.w.document.root.children), 0)
        self.w._paste_node()
        self.assertEqual(len(self.w.document.root.children), 2)
        self.w._undo()
        self.assertFalse(self.w.document.root.children)

    def test_templates(self):
        for source in TEMPLATES.values():
            self.w.parser.parse(self.w.serializer.serialize_document(self.w.parser.parse(source)))

    def test_ai_proposal_and_rollback(self):
        ops = [{"op":"AddControl", "type":"Grid", "parent":"root", "properties":{}, "alias":"g"},
               {"op":"UpdateGridDefinitions", "id":"g", "tracks":{"Row":["Auto", "*"]}},
               {"op":"AddControl","type":"Button","parent":"g","properties":{"Grid.Row":1},"alias":"b"}]
        panel = self.w.assistant
        panel.target = panel.selected()
        panel.before = self.w.serializer.serialize_document(self.w.document)
        panel.auto_requested = False
        panel.prepare(json.dumps({"operations":ops}))
        self.assertFalse(self.w.document.root.children)
        self.assertIn("+", panel.review.toPlainText())
        panel.apply()
        self.assertEqual(self.w.document.root.children[0].children[0].type_name, "Button")
        self.w._undo()
        self.assertFalse(self.w.document.root.children)
        for bad in [{"op":"Execute","command":"no"}, {"op":"RemoveControl","id":"root"},
                    {"op":"ReparentControl","id":"g","parent":"g"},
                    {"op":"UpdateProperty","key":"Click","value":"no","id":"b"}]:
            with self.assertRaises(ValueError):
                propose(self.w.document, None, ops+[bad])
            self.assertFalse(self.w.document.root.children)

    def test_ai_error_and_cancel(self):
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                self.send_error(503)
            def log_message(self, *_):
                pass
        panel = self.w.assistant
        with HTTPServer(("127.0.0.1",0), Handler) as server, patch.object(panel.settings, "setValue"):
            server.timeout = 1
            threading.Thread(target=server.handle_request, daemon=True).start()
            panel.endpoint.setText("http://127.0.0.1:%d/test" % server.server_port)
            panel.model.setText("mock")
            panel.prompt.setText("resize")
            panel.request()
            wait_for(panel.send.isEnabled)
            self.assertFalse(panel.apply_button.isEnabled())
            self.assertIn("503", panel.review.toPlainText())
            panel.request()
            panel.reject()
            wait_for(panel.send.isEnabled)
            self.assertFalse(panel.apply_button.isEnabled())

    def test_git_temporary_repo(self):
        panel = self.w.git_panel
        panel.path.setText(str(self.folder))
        def git(*args):
            return subprocess.check_output(["git", *args], cwd=self.folder, text=True).strip()
        def run(args):
            panel.run(args)
            wait_for(lambda: panel.process.state() == QProcess.NotRunning)
        run(["init"])
        git("config","user.email","test@example.invalid")
        git("config","user.name","Local Test")
        git("config","commit.gpgsign","false")
        (self.folder/"A B.xaml").write_text("<Grid/>")
        panel.refresh()
        wait_for(lambda: panel.files.count())
        panel.files.setCurrentRow(0)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            panel.file_action("Stage file")
            wait_for(lambda: panel.process.state() == QProcess.NotRunning)
            self.assertEqual(git("diff","--cached","--name-only"), "A B.xaml")
            panel.files.setCurrentRow(0)
            panel.file_action("Unstage file")
            wait_for(lambda: panel.process.state() == QProcess.NotRunning)
            self.assertEqual(git("diff","--cached","--name-only"), "")
        run(["add","-A"])
        run(["commit","-m","Temporary fixture"])
        run(["branch","sample"])
        run(["switch","sample"])
        self.assertEqual(git("branch","--show-current"), "sample")
        self.assertEqual(panel.graph.count(), 1)
        path = self.folder / "A B.xaml"
        self.w.open_path(path)
        self.w._handle_add_control("Button")
        panel.graph.setCurrentRow(0)
        panel.file_action("Review XAML revision")
        wait_for(lambda: panel.process.state() == QProcess.NotRunning)
        self.assertIsNotNone(panel.revision, panel.details.toPlainText())
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            panel.file_action("Restore reviewed revision")
        self.assertFalse(self.w.document.root.children)
        self.assertTrue(self.w.document.is_dirty)
        self.w._undo()
        self.assertEqual(len(self.w.document.root.children), 1)
        self.assertEqual(path.read_text(), "<Grid/>")

    def test_stream_discovery_privacy(self):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"data":[{"id":"mock-model"}]}')
            def do_POST(self):
                self.server.received = self.rfile.read(int(self.headers["Content-Length"]))
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                for part in ['{"Width":', '150}']:
                    event = {"choices":[{"delta":{"content":part}}]}
                    self.wfile.write(("data: "+json.dumps(event)+"\n\n").encode())
                self.wfile.write(b"data: [DONE]\n\n")
            def log_message(self, *_):
                pass
        panel = self.w.assistant
        self.w.document.root.properties["Tag"] = "private_value"
        with HTTPServer(("127.0.0.1", 0), Handler) as server, patch.object(panel.settings, "setValue"):
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                panel.endpoint.setText("http://127.0.0.1:%d/v1/chat/completions" % server.server_port)
                panel.model.clear()
                panel.request(discover=True)
                wait_for(panel.send.isEnabled)
                self.assertEqual(panel.model.text(), "mock-model")
                panel.prompt.setText("resize")
                panel.stream.setChecked(True)
                panel.request()
                wait_for(panel.send.isEnabled)
                self.assertNotIn(b"private_value", server.received)
                self.assertTrue(panel.apply_button.isEnabled(), panel.review.toPlainText())
                panel.apply()
                self.assertEqual(self.w.document.root.properties["Width"], 150)
            finally:
                server.shutdown()
                thread.join()

    def test_incremental_geometry(self):
        root = self.load("<Canvas>"+"<Button/>"*80+"</Canvas>")
        original = self.scene.node_item_map.copy()
        self.assertFalse(any(i.handles for i in original.values()))
        with patch.object(self.scene, "load_document", wraps=self.scene.load_document) as load, \
             patch.object(self.w.serializer, "serialize_document", wraps=self.w.serializer.serialize_document) as serialize:
            for i in range(25):
                self.w._handle_canvas_item_moved(root.children[0].id, i*20, 40)
            load.assert_not_called()
            serialize.assert_not_called()
            QTest.qWait(320)
            self.assertEqual(serialize.call_count, 1)
            self.assertEqual(original, self.scene.node_item_map)

    def test_track_constraints(self):
        root = self.load("""<Grid Width="400"><Grid.ColumnDefinitions>
          <ColumnDefinition Width="*" MaxWidth="60"/><ColumnDefinition Width="2*"/>
          <ColumnDefinition Width="10" MinWidth="40"/></Grid.ColumnDefinitions></Grid>""")
        self.assertEqual(self.scene.grids[root.id][0], [0,60,360,400])

    def test_resources_preserved(self):
        from designer.backends.wpf.resources import with_resource
        self.load('<Grid><Grid.Resources><!--retain--></Grid.Resources></Grid>')
        with_resource(self.w.document, "Color", "Ocean", "#336699")
        with_resource(self.w.document, "Thickness", "Gap", "4,8")
        source = self.w.serializer.serialize_document(self.w.document)
        self.assertIn("<!--retain-->", source)
        self.assertIn('x:Key="Ocean"', source)
        self.assertIn('x:Key="Gap"', source)
        with self.assertRaises(ValueError):
            with_resource(self.w.document, "Color", "Ocean", "#123456")

    def test_atomic_save_and_code_behind_guard(self):
        path = self.folder/"Main.xaml"
        text = self.w.serializer.serialize_document(self.w.document)
        self.w._write_document(path, text, ".xaml")
        self.assertEqual(path.read_text(), text)
        other = self.folder/"Main.xaml.cs"
        other.write_text("// keep")
        with self.assertRaises(ValueError):
            self.w._write_document(other, text, ".xaml")
        self.assertEqual(other.read_text(), "// keep")

    def test_auto_mode_scope(self):
        panel = self.w.assistant
        panel.target = panel.selected()
        panel.before = self.w.serializer.serialize_document(self.w.document)
        panel.auto_requested = True
        panel.auto.setChecked(True)
        panel.prepare(json.dumps({"operations":[{"op":"ResizeControl","id":"root","width":321,"height":123}]}))
        self.assertEqual(self.w.document.root.properties["Width"], 321)
        panel.target = panel.selected()
        panel.before = self.w.serializer.serialize_document(self.w.document)
        panel.prepare(json.dumps({"operations":[{"op":"ReplaceXaml", "xaml":"<Grid/>"}]}))
        self.assertEqual(self.w.document.root.type_name, "Canvas")
        self.assertTrue(panel.apply_button.isEnabled())
        panel.reject()
        self.assertFalse(panel.apply_button.isEnabled())
