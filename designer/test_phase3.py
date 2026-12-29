import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PySide6.QtWidgets import QApplication, QMessageBox
from PySide6.QtTest import QTest
from designer.main_window import MainWindow
from designer.backends.wpf.serializer import targeted_source

APP = QApplication.instance() or QApplication([])


class Production(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.w = MainWindow()
        self.w.recovery.folder = self.root/"recovery"

    def tearDown(self):
        for state in self.w.documents.sessions:
            if state.lock:
                state.lock.unlock()
        self.w.hide()
        self.w.deleteLater()
        QTest.qWait(10)
        self.temp.cleanup()

    def test_crash(self):
        w = self.w
        w._handle_add_control("Button")
        w.xaml_editor_panel.editor.insertPlainText("unapplied")
        w._new_document()
        w._handle_add_control("Grid")
        w._new_document()
        w.recovery.save()
        paths = list(w.recovery.folder.glob("*.json"))
        self.assertEqual(len(paths), 2)
        for state in w.documents.sessions[:2]:
            state.lock.unlock()
        with patch.object(QMessageBox, "exec", return_value=0), patch.object(
                QMessageBox, "clickedButton", lambda box: next(b for b in box.buttons() if b.text()=="Restore")):
            w.recovery.review()
        recovered = [s for s in w.documents.sessions[3:] if s.draft]
        self.assertEqual(recovered[0].document.root.children[0].type_name, "Button")
        self.assertIn("unapplied", recovered[0].draft)
        w._write_document(self.root/"copy.json", w.document.to_json(), ".json")
        self.assertEqual(len(list(w.recovery.folder.glob("*.json"))), 1)

    def test_conflict(self):
        path = self.root/"Main.xaml"
        path.write_text("<Grid/>")
        self.w.open_path(path)
        path.write_text("<Button/>")
        with self.assertRaises(ValueError):
            self.w._write_document(path, "<Grid/>", ".xaml")
        self.assertEqual(path.read_text(), "<Button/>")

    def test_enterprise(self):
        raw = (Path(__file__).parent/"fixtures/enterprise.xaml").read_text()
        doc = self.w.parser.parse(raw)
        self.assertEqual(targeted_source(raw, doc), raw)
        doc.root.children[0].children[0].children[0].properties["Width"] = 320
        self.assertEqual(targeted_source(raw, doc), raw.replace("Width='120'", 'Width="320"'))
        doc.root.children.clear()
        self.assertIsNone(targeted_source(raw, doc))

    def test_solution(self):
        from designer.core.projects import solution, bindings
        p = self.root/"Ui.csproj"
        p.write_text('<Project><PropertyGroup Condition="x"><TargetFrameworks>net8.0;net9.0</TargetFrameworks></PropertyGroup><ItemGroup><ProjectReference Include="Core.csproj"/><Page Include="../Shared.xaml"><Link>Page.xaml</Link></Page><PackageReference Include="Kit"/></ItemGroup></Project>')
        (self.root/"Core.csproj").write_text('<Project xmlns="http://schemas.microsoft.com/developer/msbuild/2003"/>')
        (self.root/"Directory.Packages.props").write_text('<Project><ItemGroup><PackageVersion Include="Kit" Version="3.1"/></ItemGroup></Project>')
        for name, text in [("A.slnx", '<Solution><Project Path="Ui.csproj"/></Solution>'),
                           ("A.sln", 'Project("x") = "Ui", "Ui.csproj", "x"')]:
            path = self.root/name
            path.write_text(text)
            graph = solution(path)
            self.assertEqual(len(graph), 2)
            self.assertEqual(graph[p]["Packages"][0][0], "Kit 3.1")
            self.assertIn("[x]", graph[p]["Build"][0][0])
        (self.root/"Vm.cs").write_text("[ObservableProperty] private string _title; [RelayCommand] void Run(){}")
        self.assertEqual(bindings(self.root, ["Vm.cs"]), {"RunCommand","Title"})

    def test_folding(self):
        from designer.panels.source_index import fold, elements
        editor = self.w.xaml_editor_panel.editor
        editor.setPlainText('<Grid>\n<Border>\n<Button x:Key="Item"/>\n</Border>\n</Grid>')
        fold(editor, 1)
        self.assertFalse(editor.document().findBlockByNumber(2).isVisible())
        fold(editor, collapse=False)
        self.assertTrue(editor.document().findBlockByNumber(2).isVisible())
        self.assertEqual(elements(editor.toPlainText())[1]["Item"], 2)

    def test_credentials(self):
        from designer.core.providers import credentials
        with patch("designer.core.providers.secure_backend", return_value=None):
            with self.assertRaises(ValueError):
                credentials("Save key","Cloud","https://example.invalid","fixture")
        with patch("designer.core.providers.secure_backend") as backend:
            backend.return_value.get_password.return_value = "fixture"
            for action in ("Save key", "Load key", "Remove key"):
                credentials(action,"Cloud","https://example.invalid","fixture")
            backend.return_value.delete_password.assert_called_once()
        self.w.assistant.token.setText("fake-session-test-key")
        self.w._handle_add_control("Button")
        self.w.recovery.save()
        self.assertNotIn("fake-session-test-key", self.w.documents.sessions[0].recovery_path.read_text())

    def test_structural(self):
        from designer.core.operations import propose
        panel = self.w.assistant
        panel.target = panel.selected()
        panel.before = self.w.serializer.serialize_document(self.w.document)
        panel.auto_requested = False
        ops = [{"op":"AddControl","parent":"root","alias":"grid","type":"Grid","properties":{}}]
        for alias in ("first", "second"):
            ops.append({"op":"AddControl","parent":"grid","alias":alias,"type":"Button","properties":{}})
            ops.append({"op":"SetGridCell","id":alias,"row":0,"column":0,"rowSpan":1,"columnSpan":1})
        ops.append({"op":"GroupControls","ids":["first","second"]})
        panel.prepare(json.dumps({"operations":ops}))
        panel.apply()
        self.assertEqual(len(self.w.document.root.children[0].children[0].children), 2)
        self.w._undo()
        self.assertFalse(self.w.document.root.children)
        with self.assertRaises(ValueError):
            propose(self.w.document, None, ops+[{"op":"RemoveControl","id":"root"}])
        self.assertFalse(self.w.document.root.children)
        self.w._redo()
        self.assertTrue(self.w.document.root.children)
        panel.ask.setChecked(True)
        panel.before = self.w.serializer.serialize_document(self.w.document)
        panel.target = panel.selected()
        panel.prepare(json.dumps({"operations":ops}))
        self.assertFalse(panel.apply_button.isEnabled())

    def test_mock_vision(self):
        from PySide6.QtGui import QImage
        from PySide6.QtCore import QObject, Signal
        from PySide6.QtNetwork import QNetworkReply
        class Reply(QObject):
            finished = Signal()
            def error(self):
                return QNetworkReply.NoError
            def readAll(self):
                return json.dumps({"choices":[{"message":{"content":json.dumps({"operations":[{"op":"GenerateView","xaml":"<Grid/>"}]})}}]}).encode()
        panel = self.w.assistant
        panel.prompt.setText("Generate a view")
        panel.model.setText("mock")
        panel.capabilities["mock"] = False
        panel.update_vision()
        self.assertFalse(panel.image.isEnabled())
        panel.capabilities["mock"] = True
        panel.update_vision()
        path = self.root/"image.png"
        image = QImage(10,10,QImage.Format_RGB32)
        image.fill(0)
        image.save(str(path))
        reply = Reply()
        with patch("designer.panels.assistant_panel.QFileDialog.getOpenFileName", return_value=(str(path),"")), patch.object(panel.settings,"setValue"), patch.object(panel.network,"submit",return_value=reply) as send:
            with patch.object(QMessageBox,"exec",return_value=QMessageBox.No):
                panel.request(image=True)
                send.assert_not_called()
            with patch.object(QMessageBox,"exec",return_value=QMessageBox.Yes):
                panel.request(image=True)
            self.assertIn("data:image/png",str(send.call_args))
            reply.finished.emit()
            self.assertTrue(panel.apply_button.isEnabled(), panel.review.toPlainText())
            self.assertEqual(self.w.document.root.type_name,"Canvas")

    def test_local_bare_remote(self):
        import subprocess
        from PySide6.QtCore import QProcess
        from designer.test_phase2 import wait_for
        repo, remote = self.root/"repo", self.root/"test.git"
        repo.mkdir()
        def git(*args):
            return subprocess.check_output(["git", *args], cwd=repo, text=True, stderr=subprocess.STDOUT).strip()
        git("init","--bare","-b","main",str(remote))
        git("init","-b","main")
        git("config","user.name","Fixture")
        git("config","user.email","fixture@example.invalid")
        git("config","commit.gpgsign","false")
        git("remote","add","origin",str(remote))
        (repo/"test.xaml").write_text("<Grid/>")
        git("add","test.xaml")
        git("commit","-m","Temporary test")
        panel = self.w.git_panel
        panel.path.setText(str(repo))
        def run(args):
            panel.run(args)
            wait_for(lambda: panel.process.state()==QProcess.NotRunning)
        run(["push","-u","origin","main"])
        self.assertEqual(git("rev-parse","HEAD"),git("--git-dir="+str(remote),"rev-parse","main"))
        git("clone",str(remote),str(self.root/"peer"))
        peer = str(self.root/"peer")
        git("-C",peer,"-c","user.name=Test","-c","user.email=test@example.invalid","-c","commit.gpgsign=false","commit","--allow-empty","-m","Peer")
        git("-C",peer,"push","origin","main")
        run(["fetch"])
        self.assertNotEqual(git("rev-parse","origin/main"),git("rev-parse","HEAD"))
        run(["pull","--ff-only"])
        self.assertEqual(git("rev-parse","origin/main"),git("rev-parse","HEAD"))

    def test_preview_provider(self):
        from designer.preview.preview_manager import provider, QtPreview
        with patch("sys.platform", "linux"):
            engine = provider(self.w.preview, True)
        self.assertIsInstance(engine, QtPreview)
        result = []
        engine.request("<Grid/>", 300, 200, "Dark", lambda *args: result.extend(args))
        self.assertFalse(result[0].isNull())
        self.assertIsNone(result[2])

    def test_terminated_writer(self):
        import os, subprocess, sys
        writer = """
import os, sys
from pathlib import Path
from PySide6.QtWidgets import QApplication
from designer.main_window import MainWindow
app = QApplication([])
w = MainWindow()
w.recovery.folder = Path(sys.argv[1])
w._handle_add_control('Button')
w.xaml_editor_panel.editor.insertPlainText('unsaved source')
w.recovery.save()
os._exit(9)
"""
        result = subprocess.run([sys.executable,"-B","-c",writer,str(self.w.recovery.folder)],
                                cwd=Path(__file__).resolve().parents[1],
                                env={**os.environ, "QT_QPA_PLATFORM":"offscreen", "XDG_CONFIG_HOME":str(self.root)})
        self.assertEqual(result.returncode, 9)
        with patch.object(QMessageBox,"exec",return_value=0), patch.object(
                QMessageBox,"clickedButton",lambda box: next(b for b in box.buttons() if b.text()=="Restore")):
            self.w.recovery.review()
        self.assertIn("unsaved source", self.w.xaml_editor_panel.editor.toPlainText())
        self.assertEqual(self.w.document.root.children[0].type_name, "Button")

    def test_nuget_metadata_and_dictionary(self):
        from designer.panels.packages import metadata
        from designer.panels.libraries import merge_dictionary
        folder = self.root/"kit/1.0"
        (folder/"lib/net8.0").mkdir(parents=True)
        (folder/"kit.nuspec").write_text('<package><metadata><dependencies><dependency id="Test" version="4"/></dependencies></metadata></package>')
        with patch.dict("os.environ",NUGET_PACKAGES=str(self.root)):
            info = metadata("Kit","1.0")
        self.assertIn("net8.0",info["targets"])
        self.assertEqual(info["dependencies"][0]["id"],"Test")
        app = self.root/"App.xaml"
        app.write_text("<Application/>")
        theme = self.root/"Theme.xaml"
        theme.write_text("<ResourceDictionary/>")
        self.w.open_path(app)
        with patch("designer.panels.libraries.QFileDialog.getOpenFileName",return_value=(str(theme),"")), patch.object(self.w,"_review_source",return_value=True), patch.object(QMessageBox,"warning") as warning:
            merge_dictionary(self.w)
            self.assertIn('Source="Theme.xaml"', self.w.xaml_editor_panel.editor.toPlainText())
            merge_dictionary(self.w)
            warning.assert_called_once()
        self.assertEqual(app.read_text(),"<Application/>")
