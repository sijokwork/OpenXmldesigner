"""
Simple undo/redo stack for designer commands.
"""

from __future__ import annotations

from designer.core.commands import DesignerCommand


class UndoRedoStack:
    """
    Stores executed commands and supports undo/redo.
    """

    def __init__(self) -> None:
        self._undo_stack: list[DesignerCommand] = []
        self._redo_stack: list[DesignerCommand] = []

    def do(self, command: DesignerCommand) -> bool:
        """
        Execute a command and push it to the undo stack.
        """
        if not command.execute():
            return False

        self._undo_stack.append(command)
        self._redo_stack.clear()
        return True

    def undo(self) -> bool:
        """
        Undo the most recent command.
        """
        if not self._undo_stack:
            return False

        command = self._undo_stack.pop()
        if not command.undo():
            self._undo_stack.append(command)
            return False

        self._redo_stack.append(command)
        return True

    def redo(self) -> bool:
        """
        Redo the most recently undone command.
        """
        if not self._redo_stack:
            return False

        command = self._redo_stack.pop()
        if not command.execute():
            self._redo_stack.append(command)
            return False

        self._undo_stack.append(command)
        return True

    def clear(self) -> None:
        """
        Clear both stacks.
        """
        self._undo_stack.clear()
        self._redo_stack.clear()