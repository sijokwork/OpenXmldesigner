"""Asynchronous Git graph, commit details and working tree."""
import re
from pathlib import Path
from PySide6.QtCore import QProcessEnvironment, QProcess, Qt, QSize
from PySide6.QtGui import QFont, QColor, QIcon, QPainter, QPen, QPixmap, QSyntaxHighlighter
from PySide6.QtWidgets import (QComboBox, QInputDialog, QMessageBox, QFileDialog, QHBoxLayout, QLineEdit, QListWidget,
    QPlainTextEdit, QPushButton, QSplitter, QVBoxLayout, QWidget)


class DiffColors(QSyntaxHighlighter):
    def highlightBlock(self, text):
        for prefix, color in (("+", "#299d76"), ("-", "#e55c65"), ("@@", "#598dff")):
            if text.startswith(prefix):
                self.setFormat(0, len(text), QColor(color))
                break


def lanes(graph):
    """Draw the lane topology calculated by git log --graph."""
    pixmap = QPixmap(max(20, len(graph)*10), 22)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    for i, char in enumerate(graph):
        x = i*10 + 8
        color = QColor(("#458bea", "#28aa90", "#a17cf3", "#ee994a")[i//2 % 4])
        painter.setPen(QPen(color, 2))
        if char in "|*":
            painter.drawLine(x, 0, x, 22)
        elif char in "/\\":
            dx = 10 if char == "/" else -10
            painter.drawLine(x+dx, 0, x-dx, 22)
        elif char in "_.-":
            painter.drawLine(x-6, 11, x+6, 11)
        if char == "*":
            painter.setBrush(color)
            painter.drawEllipse(x-4, 7, 8, 8)
    painter.end()
    return QIcon(pixmap)


class GitPanel(QWidget):
    def __init__(self):
        super().__init__()
        self.path = QLineEdit(str(Path(__file__).resolve().parents[1]))
        self.graph = QListWidget()
        self.details = QPlainTextEdit(readOnly=True)
        self.colors = DiffColors(self.details.document())
        self.graph.setIconSize(QSize(280, 22))
        for widget in (self.graph, self.details):
            widget.setFont(QFont("Monospace"))
        split = QSplitter()
        split.addWidget(self.graph)
        split.addWidget(self.details)
        layout = QVBoxLayout(self)
        bar = QHBoxLayout()
        bar.addWidget(self.path)
        for name, slot in [("Folder", self.browse), ("Refresh", self.refresh),
                           ("Unstaged", lambda: self.run(["diff"])),
                           ("Staged", lambda: self.run(["diff", "--cached"]))]:
            button = QPushButton(name)
            button.clicked.connect(slot)
            bar.addWidget(button)
        layout.addLayout(bar)
        self.files = QListWidget()
        self.files.itemDoubleClicked.connect(lambda item: self.file_action("Diff file"))
        split.insertWidget(0, self.files)
        split.setSizes([160, 330, 360])
        self.search = QLineEdit(placeholderText="Filter commits")
        self.search.textChanged.connect(self.filter_graph)
        self.operations = QComboBox()
        self.operations.addItems(["Diff file", "Review XAML revision", "Restore reviewed revision", "Stage file", "Unstage file", "Stage all", "Commit staged",
                                  "Remotes", "Add remote", "Compare with HEAD", "Merge without commit", "Branches", "New branch", "Checkout", "Fetch", "Pull fast-forward", "Push",
                                  "Stash", "Apply latest stash", "Initialize repository", "File history", "More history"])
        execute = QPushButton("Run")
        execute.clicked.connect(lambda: self.file_action(self.operations.currentText()))
        actions = QHBoxLayout()
        self.cancel = QPushButton("Cancel")
        self.cancel.setEnabled(False)
        self.cancel.clicked.connect(lambda: self.process.terminate())
        self.execute = execute
        for widget in (self.search, self.operations, execute, self.cancel):
            actions.addWidget(widget)
        layout.addLayout(actions)
        layout.addWidget(split)
        self.revision = None
        self.limit = 150
        self.notice = ""
        self.path.textChanged.connect(self.reset_repo)
        self.path.returnPressed.connect(self.refresh)
        self.graph.itemClicked.connect(self.inspect)
        self.process = QProcess(self)
        env = QProcessEnvironment.systemEnvironment()
        env.insert("GIT_TERMINAL_PROMPT", "0")
        self.process.setProcessEnvironment(env)
        self.process.setProcessChannelMode(QProcess.MergedChannels)
        self.process.stateChanged.connect(self.progress)
        self.process.finished.connect(self.finished)
        self.process.errorOccurred.connect(lambda: self.details.setPlainText(self.process.errorString()))

    def progress(self, state):
        busy = state != QProcess.NotRunning
        self.execute.setText("Running…" if busy else "Run")
        self.execute.setEnabled(not busy)
        self.cancel.setEnabled(busy and self.mode in ("fetch", "log", "diff", "history", "show"))

    def browse(self):
        path = QFileDialog.getExistingDirectory(self, "Repository")
        if path:
            self.path.setText(path)
            self.refresh()

    def reset_repo(self):
        self.graph.clear()
        self.files.clear()
        self.notice = ""
        self.revision = None
        self.limit = 150

    def filter_graph(self):
        for index in range(self.graph.count()):
            item = self.graph.item(index)
            item.setHidden(self.search.text().lower() not in item.text().lower())

    def file_action(self, choice):
        item = self.files.currentItem()
        path = item.data(Qt.UserRole) if item else None
        if choice == "Review XAML revision":
            current = self.graph.currentItem()
            sha = current.data(Qt.UserRole) if current else None
            doc = getattr(self.window(), "document", None)
            if not sha or not re.fullmatch("[0-9a-f]{4,64}", sha) or not doc or not (doc.file_path or "").lower().endswith(".xaml"):
                self.details.setPlainText("Open a saved XAML file and select a commit first.")
                return
            try:
                path = Path(doc.file_path).resolve().relative_to(Path(self.path.text()).resolve())
            except ValueError:
                self.details.setPlainText("Document is outside this repository.")
                return
            self.pending = (doc, doc.file_path, sha)
            self.run(["show", "--no-textconv", f"{sha}:./{path}"], "revision")
            return
        if choice == "Restore reviewed revision":
            host = self.window()
            if not self.revision or host.document is not self.revision[0] or host.document.file_path != self.revision[1]:
                self.details.setPlainText("Review a revision of the current XAML file first.")
                return
            doc, file, sha, source = self.revision
            if host.xaml_editor_panel.editor.document().isModified():
                self.details.setPlainText("Resolve the current XAML draft before restoring.")
                return
            if QMessageBox.question(self, "Restore revision", f"Load {sha} into {file} as an unsaved, undoable edit?",
                                    defaultButton=QMessageBox.No) == QMessageBox.Yes:
                host.xaml_editor_panel.editor.setPlainText(source)
                host._apply_xaml_from_editor()
                host.center_tabs.setCurrentWidget(host.design_view)
                self.revision = None
            return
        if choice == "More history":
            self.limit += 150
            self.refresh()
            return
        args = {"Stage all": ["add", "-A"], "Branches": ["branch", "-avv"],
                "Fetch": ["fetch"], "Pull fast-forward": ["pull", "--ff-only"], "Push": ["push"],
                "Stash": ["stash", "push"], "Apply latest stash": ["stash", "apply"],
                "Initialize repository": ["init"]}.get(choice)
        if choice == "Remotes":
            self.run(["remote", "-v"])
            return
        if choice == "Compare with HEAD":
            current = self.graph.currentItem()
            revision = current.data(Qt.UserRole) if current else None
            if revision and re.fullmatch("[0-9a-f]{4,64}", revision):
                self.run(["diff", revision, "HEAD"])
            else:
                self.details.setPlainText("Select a revision first.")
            return
        if choice == "Merge without commit":
            branch, ok = QInputDialog.getText(self, choice, "Branch to merge into current branch")
            if not ok or not branch or branch.startswith("-"):
                return
            args = ["merge", "--no-commit", "--no-ff", branch]
        if choice == "Add remote":
            name, ok = QInputDialog.getText(self, choice, "Remote name")
            if not ok or not re.fullmatch(r"[A-Za-z0-9][\w.-]*", name):
                return
            url, ok = QInputDialog.getText(self, choice, "HTTPS or git@host:path URL without credentials")
            if not ok or not re.fullmatch(r"(?:https://[^@/:\s]+/|git@[\w.-]+:)[\w./-]+", url):
                self.details.setPlainText("Use a credential-free HTTPS or SSH URL.")
                return
            args = ["remote", "add", name, url]
        if choice in ("Stage file", "Unstage file", "Diff file", "File history"):
            if choice == "File history" and getattr(self.window(), "document", None) and self.window().document.file_path:
                try:
                    path = str(Path(self.window().document.file_path).relative_to(Path(self.path.text()).resolve()))
                except ValueError:
                    self.details.setPlainText("Open a document in this repository.")
                    return
            if not path:
                self.details.setPlainText("Select a changed file or open a saved document for history.")
                return
            args = {"Stage file": ["add", "--", path], "Unstage file": ["reset", "--", path],
                    "Diff file": ["diff", "--no-ext-diff", "--no-textconv", "HEAD", "--", path],
                    "File history": ["log", "--follow", "--oneline", "--", path]}[choice]
        if choice in ("New branch", "Checkout", "Commit staged"):
            text, ok = QInputDialog.getText(self, choice, "Commit message" if choice == "Commit staged" else "Branch name")
            if not ok or not text.strip() or text.startswith("-"):
                return
            args = {"New branch": ["branch", text], "Checkout": ["switch", text],
                    "Commit staged": ["commit", "-m", text]}[choice]
        if args:
            if choice not in ("Branches", "Diff file", "File history"):
                if QMessageBox.question(self, choice, self.path.text()+"\n"+"git "+" ".join(args)+"?",
                                        defaultButton=QMessageBox.No) != QMessageBox.Yes:
                    return
            self.run(args, mode="history" if choice == "File history" else None)

    def refresh(self):
        self.run(["rev-parse", "--show-toplevel"], "root")

    def log(self):
        self.run(["log", "--all", "--graph", "--decorate=short", "--format=%h %d %s  ·  %an %ad", "--date=format:%Y-%m-%d %H:%M", f"-{self.limit}"])

    def inspect(self, item):
        revision = item.data(Qt.UserRole)
        if revision:
            self.run(["show", revision])

    def run(self, args, mode=None):
        if self.process.state() != QProcess.NotRunning:
            return
        if not self.path.text() or not Path(self.path.text()).is_dir():
            self.details.setPlainText("Choose an existing repository folder.")
            return
        self.revision = None
        self.mode = mode or args[0]
        self.started_at = self.path.text()
        self.process.setWorkingDirectory(self.path.text())
        if self.mode in ("diff", "show") and "--" not in args:
            args += ["--no-ext-diff", "--no-textconv", "--"]
        self.process.start("git", ["--no-pager", "--no-optional-locks", "--literal-pathspecs", *args])

    def finished(self, code, status):
        output = bytes(self.process.readAll()).decode(errors="replace")
        if self.path.text() != self.started_at:
            return
        if self.mode in ("remote", "fetch", "pull", "push") or code:
            output = re.sub(r"(https?://)[^/\s]+@", r"\1[redacted]@", output)
        if code and "CONFLICT" in output:
            self.notice = "Resolve conflicts before committing.\n"+output
            self.refresh()
            return
        if code and self.mode in ("fetch", "pull", "push"):
            output = "Check the remote address, network, SSH agent or Git credential helper.\n"+output
        if not code and self.mode == "root":
            if self.path.text() != output.strip():
                self.path.setText(output.strip())
            self.log()
            return
        if not code and self.mode == "revision":
            try:
                self.window().parser.parse(output)
                if "�" in output:
                    raise ValueError("Only UTF-8 revisions can be restored.")
                self.revision = (*self.pending, output)
                self.details.setPlainText(output)
            except Exception as exc:
                self.details.setPlainText(f"Cannot restore revision: {exc}")
            return
        if not code and self.mode in ("add", "merge", "reset", "init", "commit", "pull", "push", "fetch", "stash", "switch"):
            self.notice = output or "Git operation completed."
            self.refresh()
            return
        if not code and self.mode == "status":
            self.files.clear()
            entries = iter(output.rstrip("\0").split("\0"))
            lines = []
            for entry in entries:
                lines.append(entry)
                if entry.startswith("##") or len(entry) < 4:
                    continue
                if "R" in entry[:2] or "C" in entry[:2]:
                    next(entries, None)
                conflict = "U" in entry[:2] or entry[:2] in ("AA", "DD")
                self.files.addItem(("Conflict  " if conflict else "") + entry)
                self.files.item(self.files.count()-1).setData(Qt.UserRole, entry[3:])
            output = "\n".join(lines) + "\n" + self.notice
            self.notice = ""
        if self.mode == "log":
            self.graph.clear()
            if not code:
                for line in output.splitlines():
                    topology, label = re.match(r"([|* /\\._-]*)(.*)", line).groups()
                    self.graph.addItem(label)
                    item = self.graph.item(self.graph.count()-1)
                    item.setIcon(lanes(topology))
                    if "*" in topology and label:
                        item.setData(Qt.UserRole, label.split()[0])
                self.filter_graph()
                self.run(["status", "--short", "--branch", "-z", "--untracked-files=all"])
                return
        self.details.setPlainText(output[:500000] or "No changes")
