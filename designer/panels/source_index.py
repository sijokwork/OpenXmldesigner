"""Line-based navigation for well-formed drafts, independent of the WPF renderer."""
from xml.parsers import expat
from PySide6.QtGui import QTextCursor


def elements(text):
    if "<!DOCTYPE" in text:
        return [], {}
    parser = expat.ParserCreate()
    stack, ranges, keys = [], [], {}
    count = 0

    def start(name, attrs):
        nonlocal count
        line = parser.CurrentLineNumber-1
        visual = not stack or (stack[-1][2] is not None and "." not in name.split(":")[-1])
        entry = [line, name, count if visual else None, line]
        count += int(visual)
        stack.append(entry)
        ranges.append(entry)
        if "x:Key" in attrs:
            keys[attrs["x:Key"]] = line

    def end(name):
        stack.pop()[3] = parser.CurrentLineNumber-1

    parser.StartElementHandler = start
    parser.EndElementHandler = end
    try:
        parser.Parse(text, True)
    except expat.ExpatError:
        return [], {}
    return ranges, keys


def fold(editor, line=None, collapse=True):
    ranges, _ = elements(editor.toPlainText())
    blocks = editor.document()
    if line is None:
        editor.folded = {a:b for a,_,_,b in ranges if b>a} if collapse else {}
    elif line in editor.folded:
        editor.folded.pop(line)
    else:
        for a,_,_,b in ranges:
            if a == line and b>a:
                editor.folded[line] = b
                break
    until = -1
    block = blocks.firstBlock()
    while block.isValid():
        n = block.blockNumber()
        block.setVisible(n > until)
        block.setLineCount(int(n > until))
        until = max(until, editor.folded.get(n, -1))
        block = block.next()
    blocks.markContentsDirty(0, blocks.characterCount())
    editor.viewport().update()
    editor.numbers.update()


def go(editor, line):
    fold(editor, collapse=False)
    editor.setTextCursor(QTextCursor(editor.document().findBlockByNumber(line)))
    editor.centerCursor()
