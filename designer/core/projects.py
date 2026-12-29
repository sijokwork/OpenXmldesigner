"""Static MSBuild and solution inventory. Conditions are displayed, never executed."""
from pathlib import Path
import re
import xml.etree.ElementTree as ET


def read_xml(path):
    if path.stat().st_size > 8000000:
        raise ValueError("File exceeds static index limit")
    data = path.read_bytes()
    if b"<!DOCTYPE" in data:
        raise ValueError("DTD unsupported")
    return ET.fromstring(data)


def local(path, name):
    return (path.parent / name.replace("\\", "/")).resolve()


def solution(path, files=()):
    path = Path(path)
    root = path if path.is_dir() else path.parent
    if path.is_dir():
        todo = [root/f for f in files if f.lower().endswith(".csproj")]
    elif path.suffix.lower() == ".sln":
        todo = [local(path, n) for n in re.findall(r'(?im)^\s*Project\(.*?\)\s*=\s*"[^"]*",\s*"([^"]+\.csproj)"', path.read_text(encoding="utf-8-sig"))]
    elif path.suffix.lower() == ".slnx":
        todo = [local(path, e.get("Path")) for e in read_xml(path).iter() if e.get("Path","").lower().endswith(".csproj")]
    else:
        todo = [path]
    graph = {}
    while todo and len(graph) < 256:
        project = todo.pop()
        if project in graph:
            continue
        info = graph[project] = {}
        def add(section, value, link=None):
            info.setdefault(section, []).append((value, link))
        central = {}
        try:
            inputs = []
            for name in ("Directory.Build.props", "Directory.Packages.props", "Directory.Build.targets"):
                found = next((p/name for p in project.parents if (p/name).is_file()), None)
                if found:
                    inputs.append(found)
                    add("Shared", str(found), found)
            for source in inputs + [project]:
                for group in read_xml(source):
                    for item in group:
                        kind = item.tag.split("}")[-1]
                        name = item.get("Include") or item.get("Update") or ""
                        cond = " ".join(filter(None, [group.get("Condition"), item.get("Condition")]))
                        suffix = "  ["+cond+"]" if cond else ""
                        version = item.get("Version") or item.findtext("{*}Version")
                        if kind == "PackageVersion":
                            central[name] = version
                        elif kind == "PackageReference":
                            add("Packages", name+" "+(version or central.get(name) or "managed")+suffix)
                        elif kind in ("TargetFramework", "TargetFrameworks", "TargetFrameworkVersion", "Configurations", "Configuration", "UseWPF"):
                            add("Build", kind+" = "+(item.text or "")+suffix)
                        elif kind == "ProjectReference" and name:
                            target = local(project, name)
                            add("Dependencies", name+suffix, target)
                            if target.suffix.lower() == ".csproj" and target.is_file():
                                todo.append(target)
                        elif kind in ("Page", "ApplicationDefinition", "Resource", "EmbeddedResource", "Compile", "Content") and name:
                            target = local(project, name)
                            label = item.findtext("{*}Link") or item.get("Link") or name
                            add(kind, label+suffix, target)
            for name in files:
                f = root/name
                if not f.is_relative_to(project.parent):
                    continue
                if f.suffix.lower() == ".xaml":
                    add("Views", str(f.relative_to(project.parent)), f)
                    if Path(str(f)+".cs").is_file():
                        add("Views", "    ↳ "+f.name+".cs", Path(str(f)+".cs"))
                elif f.suffix.lower() in (".png",".jpg",".jpeg",".ico",".ttf",".otf"):
                    add("Assets", f.name, f)
        except (OSError, ET.ParseError, ValueError, LookupError) as exc:
            add("Diagnostics", str(exc))
    return graph


def bindings(root, files):
    names = set()
    for name in files:
        path = root/name
        if not name.endswith(".cs") or path.is_symlink():
            continue
        try:
            if path.stat().st_size > 1000000:
                continue
            text = path.read_text(encoding="utf-8-sig", errors="replace")
            names.update(re.findall(r'public\s+(?:virtual\s+)?[\w<>.,?\[\]]+\s+(\w+)\s*(?:\{\s*get|=>)', text))
            for field in re.findall(r'\[ObservableProperty\]\s*(?:private\s+)?[\w<>?]+\s+_?(\w+)', text):
                names.add(field[0].upper()+field[1:])
            names.update(n.removesuffix("Async")+"Command" for n in re.findall(r'\[RelayCommand\][^;{]*?\b(\w+)\s*\(', text))
        except OSError:
            continue
    return names
