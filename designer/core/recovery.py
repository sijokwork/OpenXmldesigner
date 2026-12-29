"""Per-tab crash snapshots. Only the document and editor state cross this boundary."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import QIODevice, QLockFile, QSaveFile, QStandardPaths, QTimer
from PySide6.QtWidgets import QMessageBox
from designer.core.document import DesignerDocument


def digest(data):
    return sha256(data).hexdigest()


def atomic_write(path, data, expected=None):
    out = QSaveFile(str(path))
    if not out.open(QIODevice.WriteOnly) or out.write(data) != len(data):
        raise OSError(out.errorString())
    if expected is not None and (not path.is_file() or digest(path.read_bytes()) != expected):
        out.cancelWriting()
        raise ValueError("The original file changed outside Designer. Reopen it or save a separate copy.")
    if not out.commit():
        raise OSError(out.errorString())


class Recovery:
    def __init__(self, host, folder=None):
        self.host = host
        self.folder = Path(folder or QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation)) / "recovery"
        self.timer = QTimer(host)
        self.timer.timeout.connect(self.save)
        self.interval(host.explorer.settings.value("autosave", 60, type=int))

    def interval(self, seconds):
        self.timer.stop()
        if seconds:
            self.timer.start(max(1, seconds)*1000)

    def save(self):
        self.host.documents.snapshot()
        for state in self.host.documents.sessions:
            try:
                if not state.document.is_dirty and state.draft is None:
                    self.clear(state)
                    continue
                data = dict(version=1, document=state.document.to_dict(), draft=state.draft,
                            cursor=state.cursor, baseline=state.baseline, original=state.original)
                payload = json.dumps(data, ensure_ascii=False)
                signature = digest(payload.encode())
                if signature == state.saved_signature and state.recovery_path and state.recovery_path.exists():
                    continue
                self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
                if not state.recovery_path:
                    path = self.folder / (uuid4().hex+".json")
                    lock = QLockFile(str(path)+".lock")
                    lock.setStaleLockTime(0)
                    if not lock.tryLock(0):
                        raise OSError("Cannot claim recovery file")
                    state.recovery_path, state.lock = path, lock
                data["timestamp"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
                atomic_write(state.recovery_path, json.dumps(data, ensure_ascii=False).encode())
                state.saved_signature = signature
            except (OSError, ValueError, TypeError) as exc:
                self.host.statusBar().showMessage(f"Recovery failed: {exc}")

    def clear(self, state):
        if state.recovery_path:
            try:
                state.recovery_path.unlink(missing_ok=True)
            except OSError as exc:
                self.host.statusBar().showMessage(f"Recovery cleanup failed: {exc}")
                return
            state.lock.unlock()
            state.lock = state.recovery_path = state.saved_signature = None

    def review(self):
        for path in sorted(self.folder.glob("*.json")):
            lock = QLockFile(str(path)+".lock")
            lock.setStaleLockTime(0)
            if not lock.tryLock(0):
                continue
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if data["version"] != 1:
                    raise ValueError("Unknown recovery format")
                doc = DesignerDocument.from_dict(data["document"])
                box = QMessageBox(self.host)
                box.setWindowTitle("Recover document")
                box.setText(f"{doc.file_path or 'Untitled'}\n{data['timestamp']}")
                box.setDetailedText("Visual model\n"+self.host.serializer.serialize_document(doc)
                                    +"\n\nSource draft\n"+(data["draft"] or ""))
                restore = box.addButton("Restore", QMessageBox.AcceptRole)
                discard = box.addButton("Discard", QMessageBox.DestructiveRole)
                later = box.addButton("Later", QMessageBox.RejectRole)
                box.setDefaultButton(later)
                box.exec()
                if box.clickedButton() == restore:
                    self.host.documents.add(doc, draft=data["draft"], cursor=data["cursor"],
                        original=data.get("original"), baseline=data["baseline"], recovery_path=path, lock=lock)
                    lock = None
                elif box.clickedButton() == discard:
                    path.unlink()
            except Exception as exc:
                QMessageBox.warning(self.host, "Recovery retained", str(exc))
            finally:
                if lock:
                    lock.unlock()
