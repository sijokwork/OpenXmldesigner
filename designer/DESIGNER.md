# XAML Designer

From the directory containing both `.venv` and `designer`, run

```sh
.venv/bin/python -B -m designer.app
QT_QPA_PLATFORM=offscreen .venv/bin/python -B -m unittest -v designer.test_designer designer.test_phase2 designer.test_phase3
QT_QPA_PLATFORM=offscreen .venv/bin/python -B -m designer.benchmark
```

## Projects and tabs

File → Open folder opens a directory. The Solution tab reads .sln, .slnx and .csproj files, follows literal ProjectReference entries and lists package, build, linked file and asset information. The Files tab uses the containing directory. The background scanner inspects local XML and C# text, including referenced project metadata, without executing builds. Conditions appear as text. Wildcards, property expansion and arbitrary imports need evaluated MSBuild. External project folders may need separate indexing. Search matches relative paths. Right-click the tree to create a XAML file, rename a file, refresh the index or open supported text files with their desktop association. Rename changes only that file. It does not update references or code-behind.

Each document tab retains the design, selection, undo history and pending source text in memory. A dot indicates changes. Save before closing. Workspace → Settings sets the recovery interval in seconds. The default is 60 and zero disables periodic snapshots. Each changed tab has an atomic, timestamped recovery file under Qt's AppLocalDataLocation/recovery. These local files contain document text, the visual model, original XAML, source draft, cursor and a file fingerprint. Keep this folder private. Avoid embedding secrets in XAML. Provider settings and credentials are outside the document. Recovery does not reconstruct undo history.

On restart, expand Details and choose Restore, Discard or Later. Workspace → Review recovery files reopens pending choices. Live sessions hold locks. Saving or explicitly discarding a tab clears its snapshot. Recovery cannot capture work since the last interval. Save checks the original content fingerprint immediately before replacement and refuses a changed or missing original. Save to another path and reconcile changes separately. This check is not an exclusive filesystem lock.

Attribute-only saves attempt to patch the original UTF-8 source and compare the resulting model. Other edits require reviewing a structural diff. XML declarations, byte order marks, escaping and whitespace may normalize. The editor displays a normalized representation. This is not a universal lossless XML editor. Opening a second file leaves the first tab available. Choose the XAML or JSON save command explicitly. Saving validates XML before writing XAML and uses atomic replacement.

## Editing

Drag controls from Toolbox or double-click to insert in the selected container. Use the hierarchy for overlapping or hidden controls. Canvas moves use local coordinates. Grid moves select a cell by the item's center. StackPanel moves reorder children. Use View → Fit canvas to reset zoom. Use Preview for a read-only Qt approximation.

Double-click a property value to edit it. Clearing a value removes that attribute. Edit Grid definitions, resources and other property elements in XAML. Apply XAML replaces the design as one undoable action. With an outstanding draft, design changes leave the draft intact. Save applies the draft first. Choose XAML → Discard XAML draft to keep the visual design instead. A discarded draft cannot be recovered through design undo. Use Ctrl+Space for contextual completion and Ctrl+F for find. The hierarchy outlines visual nodes. Click a source line in a synchronized editor to select an element. Click the gutter to fold, Ctrl+Shift+[ or Ctrl+Shift+] to collapse or expand, Ctrl+] to jump between tags and F12 on a local resource key for its definition. Use Find to locate references. Binding completion uses heuristic public property, ObservableProperty and RelayCommand matches from indexed C# files. It does not establish DataContext or type correctness. Check reports XML errors and a limited set of metadata warnings. Syntax colour is disabled on large generated documents over 30,000 characters. Source formatting normalizes whitespace and XML quoting. Keep a backup for documents with significant mixed content or complex namespace scopes.

Ctrl-click, rubber-band or use the hierarchy to select multiple items. Arrange supports Canvas alignment and distribution, grouping siblings, matching sizes, stacking order and visibility. Lock disables pointer moves and resizing and is saved in designer JSON only. Drop hierarchy items onto a compatible container to reparent. Middle drag pans. Edit → Edit Grid tracks opens a header-based editor. Drag header boundaries or select a track, type a size and click Set. Append and Remove last affect the end of the axis. Edit spans in Properties.

Preview is an approximate Qt layout with screen presets, custom dimensions and a background override. It does not execute WPF, templates, triggers or data bindings. ScrollViewer clipping, text measurement, Auto tracks and multi-span sizing are approximate. View → Preview snapshot uses a Qt fallback unless the local Windows helper is present. The normal live preview stays in Qt.

## Libraries and themes

The activity bar raises panels. Workspace → Saved workspaces stores independent Design, Source and Review dock layouts. Workspace → Theme switches between local palettes. Workspace → Settings changes font, density, accent, grid and new canvas dimensions. Appearance import and export use JSON. Panel positions and preferences use Qt user settings. Components includes nine starter fragments and can save a selection in those settings. Only save nonsensitive fragments. Renamed components may need manual binding and resource fixes.

Workspace → Project and NuGet inspects local nuspec metadata, searches nuget.org on request and runs dotnet asynchronously. Explicit evaluation needs MSBuild with -getProperty and -getItem support. Evaluate only projects you trust, including their imports. Installation, version changes and removal use a temporary project copy and show the diff before publishing the project file. No restore runs. Verify references separately before restoring. Central version management, conditional imports and relative paths may not evaluate correctly in a standalone copy. Use normal project tools for those cases.

Workspace → Merge local dictionary into open App.xaml verifies a local dictionary under the application directory and previews its URI change. Accepting makes an unsaved undoable edit. It does not inspect compiled third-party resources or infer pack URIs.

Workspace → Libraries and resources selects a project profile and lists discovered keys. Verify referenced styles are in scope. New WPF resource dictionary and Add WPF resource edit the current design separately from designer themes. Use the source editor for merged dictionaries, complex styles and existing entries.

 Workspace → Import WPF control catalog adds controls for the current session. Example JSON

```json
{
  "prefix": "charts",
  "namespace": "clr-namespace:Example.Charts;assembly=Example.Charts",
  "controls": {
    "BarChart": {"Width": 300, "Height": 180, "Title": "Sales"}
  }
}
```

The built-in Material Design Card and PackIcon use the MaterialDesignInXamlToolkit namespace. Supply the corresponding references, styles and resource dictionaries in your WPF project. Importing metadata does not install packages, load assemblies or execute controls.

## Source control and design assistant

Source control starts in the designer repository or the active project folder. Choose a file or commit and use the operation list and Run. Changes require confirmation. Git runs asynchronously with the existing environment. Fetch, pull and push require preconfigured authentication. Pull uses fast-forward only. Save or reconcile open tabs before switching branches or updating files on disk. File history uses the active saved document. Review XAML revision reads the current path at a selected commit. Restore reviewed revision loads it as an undoable change, leaving disk untouched until Save.

Design assistant is optional. Local / Ollama uses the loopback OpenAI-compatible chat endpoint. Cloud and compatible providers require HTTPS. Enter the full chat completions URL and model. Session keys are the default. Run key action offers environment loading (OLLAMA_API_KEY, OPENAI_API_KEY or XAML_DESIGNER_API_KEY), explicit save, retrieval and deletion. Persistent credentials require optional Python keyring with an available Secret Service, Windows or macOS backend. Other backends are rejected. No fallback writes credentials to settings. Keys are scoped by provider and endpoint. Never embed credentials in endpoint URLs, prompts or project files. Test / models calls the associated models endpoint. Use Stream only on providers that emit chat completions SSE. The transfer timeout is 60 seconds.

Requests include the instruction, selected type and bounded layout context with temporary IDs, element types and numeric dimensions. Names, content, bindings, code files and Git data are excluded. Do not put secrets into prompts or reference images. Enable Vision model only for a model known to accept images. Sending requires selecting a file and approving the destination.

Proposals use a closed list of operations in core/operations.py. Review the source diff and optional approximate preview before applying. Cancel / reject discards the proposal. Ask ignores edits. Review is the default. Auto-edit permissions initially allow only MoveControl and ResizeControl. Grid placement, adding and duplication require opt-in. Removing or replacing elements, changing resources and full document generation require review. Generated views and dictionaries replace the active document after confirmation. Start from a new tab to retain the old design. The local agent never receives a shell or file-writing tool. XML and structural checks do not establish WPF validity or trust. Inspect generated XAML before compiling or running it outside the designer.

## Performance and testing

The benchmark reports medians of three synchronous model-to-view refreshes and single move handlers per fixture. XML parsing, deferred timers and painting are excluded. The nested and Grid cases each have ten containers with 100 buttons each. The Grid move measures cell resolution and layout of the affected Grid. Tests use temporary Git repositories and loopback mock providers. For isolation set XDG_CONFIG_HOME and XDG_DATA_HOME to temporary directories before testing.

### Optional manual verification

- For vision, use a provider with a known multimodal model. Run Test / models. The panel recognizes image or vision in reported capability lists. When metadata is absent, manually confirm vision support. Choose a nonsensitive screenshot, first decline submission, then approve it and request a responsive Grid. Inspect the diff and approximate preview, apply and undo. Do not expect pixel fidelity.
- For authenticated Git, use a disposable clone and an authorized test remote with an existing SSH agent or credential helper. Verify Remotes and Fetch, create and switch to a test branch, stage a sample file and explicitly commit. Push only to a preconfigured test upstream. Verify with a second clone and pull a fast-forward change. Merge without commit leaves the result for manual review. Resolve conflicts externally. Use no production remote for verification.
- On a trusted Windows machine with .NET 8 Desktop SDK, build from the repository via `dotnet build preview/windows/DesignerPreview.csproj -c Release`. Use View → Preview snapshot with a simple Canvas and Button. Verify a PNG and bounds, then check rejection of a Click handler and markup extensions. Do not run this binary from an untrusted checkout.
- The Windows process reads one JSON line over stdin with version 1, xaml, width, height and theme. It returns version 1 plus png (base64) and bounds in preorder or an error. It constructs only a small explicit control and attribute set. No project assemblies, network listener, arbitrary XAML loader, scripts or event bindings are used. Process separation is not an OS sandbox. There is no remote preview service.

Outstanding work includes full semantic analysis, evaluated dependency graph parity, tooling for complex resource merges, package restore and compiled resource inspection, interactive native preview, authenticated remote rendering, and live provider and vault validation.
