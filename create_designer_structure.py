#!/usr/bin/env python3
"""
create_designer_structure.py

Creates the designer folder structure and adds __init__.py files
to Python package folders.

Usage:
    python create_designer_structure.py
    python create_designer_structure.py /path/to/output
"""

from __future__ import annotations

import sys
from pathlib import Path


PROJECT_STRUCTURE: dict[str, object] = {
    "designer": {
        "app.py": "",
        "main_window.py": "",
        "core": {
            "model.py": "",
            "document.py": "",
            "selection.py": "",
            "commands.py": "",
            "undo_redo.py": "",
        },
        "canvas": {
            "design_scene.py": "",
            "design_view.py": "",
            "design_item.py": "",
            "handles.py": "",
            "layout_helpers.py": "",
        },
        "panels": {
            "toolbox_panel.py": "",
            "property_panel.py": "",
            "hierarchy_panel.py": "",
            "xaml_editor_panel.py": "",
        },
        "backends": {
            "wpf": {
                "parser.py": "",
                "serializer.py": "",
                "metadata.py": "",
                "validators.py": "",
                "design_renderer.py": "",
            },
            "shared": {
                "color_parser.py": "",
                "property_types.py": "",
            },
        },
        "preview": {
            "preview_manager.py": "",
            "bridges": {
                "wpf_bridge.py": "",
            },
        },
        "assets": {},
    }
}

PACKAGE_DIRS = {
    "designer",
    "designer/core",
    "designer/canvas",
    "designer/panels",
    "designer/backends",
    "designer/backends/wpf",
    "designer/backends/shared",
    "designer/preview",
    "designer/preview/bridges",
}


def create_structure(base_path: Path, structure: dict[str, object]) -> None:
    for name, value in structure.items():
        current_path = base_path / name

        if isinstance(value, dict):
            current_path.mkdir(parents=True, exist_ok=True)
            print(f"[DIR ] {current_path}")
            create_structure(current_path, value)
        else:
            current_path.parent.mkdir(parents=True, exist_ok=True)
            if not current_path.exists():
                current_path.write_text(str(value), encoding="utf-8")
                print(f"[FILE] {current_path}")
            else:
                print(f"[SKIP] {current_path} already exists")


def create_init_files(output_root: Path) -> None:
    for rel_dir in PACKAGE_DIRS:
        init_file = output_root / rel_dir / "__init__.py"
        if not init_file.exists():
            init_file.write_text("", encoding="utf-8")
            print(f"[FILE] {init_file}")
        else:
            print(f"[SKIP] {init_file} already exists")


def main() -> int:
    output_root = Path(sys.argv[1]).expanduser().resolve() if len(sys.argv) > 1 else Path.cwd()

    try:
        create_structure(output_root, PROJECT_STRUCTURE)
        create_init_files(output_root)
        print("\nProject structure with __init__.py files created successfully.")
        print(f"Root: {output_root / 'designer'}")
        return 0
    except Exception as exc:
        print(f"\nError: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
