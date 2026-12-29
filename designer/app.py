#!/usr/bin/env python3
"""
Application entry point for the XAML Designer.
"""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from designer.main_window import MainWindow


def main() -> int:
    """
    Create and run the Qt application.
    """
    app = QApplication(sys.argv)
    app.setApplicationName("XAML Designer")
    app.setOrganizationName("Designer")

    window = MainWindow()
    window.show()
    window.recovery.review()

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())