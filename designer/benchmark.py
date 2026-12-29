"""Synchronous model-to-view work only. Excludes parser, paint and deferred timers."""
from time import perf_counter
from statistics import median
from PySide6.QtWidgets import QApplication
from designer.main_window import MainWindow


def run():
    app = QApplication.instance() or QApplication([])
    w = MainWindow()
    w.show()
    app.processEvents()
    for label, body in [
        ("Canvas 1000", "<Button/>"*1000),
        ("Nested 1000", ("<Canvas>"+"<Button/>"*100+"</Canvas>")*10),
        ("Grid 1000", ("<Grid><Grid.ColumnDefinitions><ColumnDefinition/><ColumnDefinition/></Grid.ColumnDefinitions>"+"<Button Grid.Column='1'/>"*100+"</Grid>")*10),
        ("Canvas 3000", "<Button/>"*3000),
    ]:
        loads, moves = [], []
        for i in range(3):
            w._new_document()
            w.document = w.parser.parse("<Canvas>"+body+"</Canvas>")
            node = w.document.root.children[-1]
            if node.children:
                node = node.children[-1]
            start = perf_counter()
            w._refresh_all(full_canvas=True)
            loads.append((perf_counter()-start)*1000)
            item = w.design_view.scene_ref.node_item_map[node.id]
            start = perf_counter()
            w._handle_canvas_item_moved(node.id, 10, 20)
            moves.append((perf_counter()-start)*1000)
            assert item is w.design_view.scene_ref.node_item_map[node.id]
            app.processEvents()
        print(f"{label}: load {median(loads):.1f} ms, move {median(moves):.3f} ms")
    w.hide()


if __name__ == "__main__":
    run()
