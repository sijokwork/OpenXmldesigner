# OpenXmlDesigner

A Python-powered visual XAML designer featuring drag-and-drop UI development, modern glass themes, Git source control and AI-assisted design editing.

## Overview

OpenXmlDesigner is a desktop visual UI development tool designed to simplify and accelerate XAML-based application development.

Built primarily using Python and PySide6, the application initially targets WPF XAML, with an extensible architecture designed to support Avalonia, OpenSilver, WinUI and .NET MAUI in the future.

The project combines visual interface design, XAML source editing, reusable design libraries, version control and AI-powered assistance within a unified development environment.

## Features

### Visual UI Designer

- Drag-and-drop control placement.
- Interactive control selection, movement and resizing.
- Nested layout containers.
- Grid snapping and alignment.
- Dynamic property inspector.
- Visual document hierarchy.
- Copy, cut, paste and duplicate controls.
- Undo and redo.
- Responsive layout design.
- Incremental rendering for improved performance.

### WPF XAML Editor

- Visual and source-code editing.
- XAML import and export.
- Syntax highlighting.
- XAML validation and diagnostics.
- Namespace and resource preservation.
- Binding and markup extension support.
- Project and solution exploration.
- Design-time preview.

### Modern UI and Themes

- Professional glass-inspired interface.
- Light and dark themes.
- Fluent-inspired styling.
- Material-inspired styling.
- Configurable accent colours.
- Offline theme management.
- Dockable and resizable panels.
- Extensible theme architecture.

### Material Design and External UI Libraries

- MaterialDesignInXamlToolkit integration.
- External control catalogs.
- Custom control metadata.
- Resource dictionary management.
- Reusable styles and components.
- Configurable design library profiles.

Additional library integrations under development include:

- WPF UI / Fluent.
- MahApps.Metro.
- ModernWpf.
- Custom WPF control libraries.

### Integrated Git Source Control

- Repository management.
- Visual commit graph.
- Commit history.
- Branch management.
- Working-tree status.
- Staged and unstaged changes.
- XAML file comparison.
- Commit operations.
- Fetch, pull and push operations.

### AI-Powered Design Assistant

- Natural language UI generation.
- AI-assisted XAML editing.
- Intelligent layout improvements.
- Responsive layout generation.
- Configurable local and cloud LLM providers.
- Ollama integration.
- OpenAI-compatible API integration.
- Structured and validated document operations.
- Review and approval of AI-generated changes.
- Undoable AI editing transactions.
- Screenshot-to-XAML generation under development.

## Technology Stack

| Component | Technology |
|---|---|
| Primary Language | Python |
| Desktop Framework | PySide6 / Qt |
| Visual Rendering | QGraphicsScene / QGraphicsView |
| Target Framework | WPF XAML |
| Source Control | Git |
| AI Integration | Ollama / OpenAI-compatible APIs |
| Theme Engine | QSS / JSON |
| Native WPF Integration | C# / .NET companion services |
| Primary Platform | Linux |

## Architecture

The application uses a modular architecture that separates the visual designer, document model, framework-specific integrations, source control, theme management and AI services.

```text
OpenXmlDesigner/
├── designer/
│   ├── core/
│   ├── canvas/
│   ├── panels/
│   ├── backends/
│   ├── preview/
│   ├── themes/
│   ├── libraries/
│   ├── git/
│   ├── ai/
│   └── assets/
└── tests/
```

## Getting Started

### Prerequisites

- Python 3.10 or later.
- PySide6.
- Git.
- Linux or a compatible desktop operating system.
- .NET SDK for optional advanced WPF integrations.

### Installation on Ubuntu

Clone the repository:

```bash
git clone https://github.com/sijokwork/OpenXmldesigner.git
cd OpenXmldesigner
```

Install the required system dependencies:

```bash
sudo apt update
sudo apt install -y python3 python3-pip python3-venv git libxcb-cursor0
```

Create and activate a Python virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Install Python dependencies:

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

### Run the Application

```bash
python -B -m designer.app
```

### Run Automated Tests

```bash
QT_QPA_PLATFORM=offscreen python -B -m unittest -v designer.test_designer
```

## Development Roadmap

| Feature | Status |
|---|---|
| Visual Drag-and-Drop Designer | Implemented |
| Incremental Canvas Rendering | Implemented |
| Nested Container Editing | Implemented |
| Dynamic Property Inspector | Implemented |
| Glass-Style Workspace | Implemented |
| Offline Theme Management | Implemented |
| WPF Layout Engine | In Progress |
| Lossless XAML Editing | In Progress |
| Material Design Integration | In Progress |
| External Control Libraries | In Progress |
| Visual Git Source Control | In Progress |
| AI-Powered Smart Editing | In Progress |
| Screenshot-to-XAML | Under Verification |
| Roslyn IntelliSense | Planned |
| Comprehensive MSBuild Integration | In Progress |
| Advanced NuGet Integration | Planned |
| Native Windows WPF Preview | In Progress |
| Remote WPF Preview | Planned |
| Avalonia Support | Planned |
| OpenSilver Support | Planned |
| WinUI Support | Planned |
| .NET MAUI Support | Planned |

## Current Limitations

OpenXmlDesigner is under active development.

- Linux design-time rendering provides an approximation of native WPF behaviour.
- Complete lossless XAML structural transformations remain under development.
- Advanced WPF templates, behaviours and runtime rendering are not fully supported.
- Native WPF execution requires a Windows environment.
- Advanced Roslyn, MSBuild and NuGet integration remains incomplete.
- Live AI provider and credential-vault verification is ongoing.
- Authenticated external Git remote operations require further verification.

## Project Vision

The long-term objective is to provide a powerful, accessible and extensible visual UI development environment that allows developers to:

- Design interfaces visually.
- Generate clean and maintainable XAML.
- Accelerate application development.
- Modernise legacy application interfaces.
- Build responsive layouts.
- Create reusable UI components.
- Integrate external design systems.
- Preserve existing MVVM bindings and application logic.
- Manage source control without leaving the designer.
- Use AI to automate repetitive UI development tasks.
- Support multiple UI frameworks through extensible backends.

## Design Principles

- **Open Architecture:** Extensible framework and plugin integrations.
- **Python First:** Maintainable and accessible development.
- **Offline First:** Core functionality without internet connectivity.
- **Performance Focused:** Efficient rendering and document synchronisation.
- **AI Assisted:** Intelligent editing with user control.
- **Source Code Safety:** Preserve existing application logic and resources.
- **Cross-Platform Development:** Linux-first architecture with Windows interoperability.
- **Framework Independent:** Support additional UI frameworks through backend adapters.

## Security and Privacy

- AI integration is optional.
- Local AI models can operate without cloud connectivity.
- API credentials must not be committed to source control.
- AI-generated changes are subject to validation.
- Destructive Git operations require user confirmation.
- Native preview services must use appropriate isolation and authentication.

## Contributing

Contributions, bug reports, feature requests and architectural improvements are welcome.

1. Fork the repository.
2. Create a feature branch.
3. Implement and test your changes.
4. Commit your changes.
5. Submit a pull request.

Report issues through:

https://github.com/sijokwork/OpenXmldesigner/issues

## License

Project opensource licensing is currently being finalised.

## Author

**Sijo K Saju**

- GitHub: https://github.com/sijokwork
- Repository: https://github.com/sijokwork/OpenXmldesigner

---

**OpenXmlDesigner — Design Visually. Develop Intelligently. Build Faster.**
