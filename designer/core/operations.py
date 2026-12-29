"""A closed set of document operations shared by all chat providers."""
from copy import deepcopy
import json
import math
import re
from designer.backends.wpf.resources import with_resource
from designer.backends.wpf.metadata import WPF_CONTROL_METADATA
from designer.backends.wpf.parser import WpfParser
from designer.backends.wpf.serializer import WpfSerializer
from designer.core.editing import reparent, group_nodes
from designer.backends.wpf.grid import grid_fragments


FIELDS = {
    "InspectDocument": "", "InspectSelection": "", "ListControls": "", "ListResources": "",
    "ValidateDocument": "", "AddControl": "parent type properties alias",
    "RemoveControl": "id", "MoveControl": "id x y", "ResizeControl": "id width height",
    "UpdateProperty": "id key value", "ReparentControl": "id parent",
    "UpdateGridDefinitions": "id tracks", "ApplyStyle": "id key",
    "AddResource": "id key color", "ReplaceXaml": "xaml",
    "UpdateResource": "key color", "CreateResourceDictionary": "xaml",
    "GenerateView": "xaml", "GenerateComponent": "parent xaml",
    "DuplicateControl": "id", "GroupControls": "ids", "ReplaceSelectedXaml": "xaml",
    "SetGridCell": "id row column rowSpan columnSpan"
}
SAFE_KEYS = set(("Name Text Content Width Height Margin Padding HorizontalAlignment VerticalAlignment "
    "Canvas.Left Canvas.Top Grid.Row Grid.Column Grid.RowSpan Grid.ColumnSpan Orientation Background "
    "Foreground BorderBrush BorderThickness CornerRadius FontFamily FontWeight FontSize "
    "AutomationProperties.Name ToolTip Visibility Opacity IsEnabled").split())


def checked(properties):
    if not isinstance(properties, dict):
        raise ValueError("Expected property object")
    for key, value in properties.items():
        if key not in SAFE_KEYS or not isinstance(value, (str, int, float)) or len(str(value)) > 4096:
            raise ValueError(f"Unsupported property or value: {key}")
        text = str(value)
        if text.startswith("{"):
            raise ValueError("Use ApplyStyle for resource references")
        if key in ("Width", "Height", "FontSize", "Canvas.Left", "Canvas.Top", "Opacity"):
            if text == "Auto" and key in ("Width", "Height"):
                continue
            num = float(text)
            if not math.isfinite(num) or abs(num) > 100000 or (num < 0 and not key.startswith("Canvas.")) or (key == "Opacity" and num > 1):
                raise ValueError("Invalid dimension or opacity")
        if key.startswith("Grid.") and (not text.isdigit() or int(text) < int(key.endswith("Span")) or int(text)>10000):
            raise ValueError("Invalid Grid index or span")
        choices = {"Orientation": ("Horizontal", "Vertical"), "Visibility": ("Visible", "Hidden", "Collapsed"),
                   "HorizontalAlignment": ("Left", "Right", "Center", "Stretch"),
                   "VerticalAlignment": ("Top", "Bottom", "Center", "Stretch")}
        if key in choices and text not in choices[key]:
            raise ValueError("Invalid "+key)
        if key in ("Margin", "Padding", "BorderThickness", "CornerRadius"):
            parts = text.split(",")
            if len(parts) not in (1,2,4) or any(not math.isfinite(float(v)) or (float(v)<0 and key!="Margin") for v in parts):
                raise ValueError("Invalid "+key)
        if key == "Name" and not re.fullmatch(r"[A-Za-z_]\w*", text):
            raise ValueError("Invalid XAML name")
    return properties


def propose(document, selected, operations, context_ids=()):
    if not isinstance(operations, list) or not 1 <= len(operations) <= 100:
        raise ValueError("Expected 1–100 operations")
    doc = deepcopy(document)
    aliases = {"root": doc.root.id, "selection": selected or doc.root.id}
    aliases.update({str(i): key for i, key in enumerate(context_ids)})
    report = []
    serializer = WpfSerializer()

    def resolve(key):
        if not isinstance(key, str):
            raise ValueError("Expected element ID")
        node = doc.find_node(aliases.get(key, key))
        if node is None:
            raise ValueError("Unknown element ID")
        return node

    for op in operations:
        if not isinstance(op, dict) or not isinstance(op.get("op"), str):
            raise ValueError("Each operation needs a name")
        name = op["op"]
        if name not in FIELDS or set(op) != {"op", *FIELDS[name].split()}:
            raise ValueError("Unknown operation or invalid fields: "+name)
        node = resolve(op["id"]) if "id" in op else doc.root
        if name in ("ReplaceXaml", "GenerateView", "CreateResourceDictionary", "GenerateComponent", "ReplaceSelectedXaml"):
            if len(operations) != 1 or not isinstance(op["xaml"], str) or len(op["xaml"]) > 250000:
                raise ValueError("ReplaceXaml must be a single reviewed document")
            replacement = WpfParser().parse(op["xaml"])
            if name == "CreateResourceDictionary" and replacement.root.type_name != "ResourceDictionary":
                raise ValueError("Expected a ResourceDictionary")
            if name == "GenerateComponent":
                if not doc.add_node(resolve(op["parent"]).id, replacement.root):
                    raise ValueError("Invalid component parent")
            elif name == "ReplaceSelectedXaml" and resolve("selection") is not doc.root:
                previous = resolve("selection")
                parent = doc.find_parent_of(previous.id)
                index = parent.children.index(previous)
                parent.remove_child(previous.id)
                if not doc.can_accept_child(parent, replacement.root.type_name):
                    raise ValueError("Invalid replacement parent")
                replacement.root.parent_id = parent.id
                parent.children.insert(index, replacement.root)
            else:
                doc = replacement
            report.append("Review replacement markup, bindings and event references before applying.")
        elif name == "DuplicateControl":
            if not node.parent_id or not doc.add_node(node.parent_id, doc.clone_node_with_new_ids(node)):
                raise ValueError("Cannot duplicate here")
        elif name == "GroupControls":
            keys = op["ids"]
            if not isinstance(keys, list) or not 2 <= len(keys) <= 100:
                raise ValueError("Select 2–100 siblings")
            nodes = [resolve(k) for k in keys]
            if any(not n.parent_id for n in nodes) or len({n.id for n in nodes}) != len(nodes):
                raise ValueError("Select distinct non-root siblings")
            group_nodes(doc, nodes)
        elif name == "SetGridCell":
            if getattr(doc.find_parent_of(node.id), "type_name", None) != "Grid":
                raise ValueError("Expected a Grid parent")
            node.properties.update(checked({"Grid."+k[0].upper()+k[1:]:op[k] for k in ("row","column","rowSpan","columnSpan")}))
        elif name == "UpdateResource":
            from xml.dom import minidom
            if not re.fullmatch(r"#[\da-fA-F]{6}(?:[\da-fA-F]{2})?", op["color"]):
                raise ValueError("Invalid brush colour")
            with minidom.parseString(serializer.serialize_document(doc)) as dom:
                matches = [n for n in dom.getElementsByTagName("SolidColorBrush") if n.getAttribute("x:Key")==op["key"]]
                if len(matches)!=1 or not matches[0].hasAttribute("Color"):
                    raise ValueError("Expected one named SolidColorBrush")
                matches[0].setAttribute("Color", op["color"])
                updated = WpfParser().parse("".join(n.toxml() for n in dom.childNodes))
                pairs = [(doc.root, updated.root)]
                while pairs:
                    old, new = pairs.pop()
                    old.fragments = new.fragments
                    old.properties = new.properties
                    pairs.extend(zip(old.children, new.children))
        elif name == "AddControl":
            if op["type"] not in WPF_CONTROL_METADATA or not isinstance(op["alias"], str) or op["alias"] in aliases:
                raise ValueError("Invalid control or alias")
            defaults = WPF_CONTROL_METADATA[op["type"]]["default_properties"]
            props = {k:v for k,v in defaults.items() if k.startswith("xmlns:")}
            child = doc.create_node(op["type"], {**props, **checked(op["properties"])})
            if not doc.add_node(resolve(op["parent"]).id, child):
                raise ValueError("Invalid parent")
            aliases[op["alias"]] = child.id
        elif name == "RemoveControl":
            if not doc.remove_node(node.id):
                raise ValueError("Cannot remove root")
        elif name == "ReparentControl":
            reparent(doc, node, resolve(op["parent"]))
        elif name == "UpdateGridDefinitions":
            if not isinstance(op["tracks"], dict):
                raise ValueError("Expected tracks object")
            node.fragments = grid_fragments(node, op["tracks"])
        elif name == "MoveControl":
            if getattr(doc.find_parent_of(node.id), "type_name", None) != "Canvas":
                raise ValueError("Only Canvas children accept absolute positions")
            node.properties.update(checked({"Canvas.Left": op["x"], "Canvas.Top": op["y"]}))
        elif name == "ResizeControl":
            node.properties.update(checked({"Width": op["width"], "Height": op["height"]}))
        elif name == "UpdateProperty":
            node.properties.update(checked({op["key"]: op["value"]}))
        elif name in ("ApplyStyle", "AddResource"):
            key = op["key"]
            if not isinstance(key, str) or not re.fullmatch(r"[\w.-]+", key):
                raise ValueError("Invalid resource key")
            if name == "ApplyStyle":
                if not re.search(r"""<Style\b[^>]*x:Key=["']"""+re.escape(key)+r"""["']""", serializer.serialize_document(doc)):
                    report.append("Style not verified in this document: "+key)
                node.properties["Style"] = "{StaticResource "+key+"}"
            else:
                if not re.fullmatch(r"#[\da-fA-F]{6}(?:[\da-fA-F]{2})?", op["color"]):
                    raise ValueError("Use #RRGGBB or #AARRGGBB")
                if node is not doc.root:
                    raise ValueError("Add resources at the root")
                with_resource(doc, "SolidColorBrush", key, op["color"])
        elif name == "ListControls":
            report.append(", ".join(WPF_CONTROL_METADATA))
        elif name == "ListResources":
            report.append(str(re.findall(r"""x:Key=["']([^"']+)""", serializer.serialize_document(doc))))
        elif name.startswith("Inspect"):
            element = resolve("selection") if name == "InspectSelection" else doc.root
            report.append(element.type_name+" • "+str(len(element.children))+" children")
        elif name == "ValidateDocument":
            report.append("XML checked. WPF runtime unchecked.")
    pending = [doc.root]
    while pending:
        element = pending.pop()
        count = WPF_CONTROL_METADATA.get(element.type_name, {}).get("allowed_children")
        if isinstance(count, int) and len(element.children)>count and element.type_name not in ("Button", "TextBlock"):
            raise ValueError("Invalid child count for "+element.type_name)
        pending.extend(element.children)
    WpfParser().parse(serializer.serialize_document(doc))
    return doc.root, report
