"""Create local dictionary entries without evaluating markup or loading a WPF assembly."""
import re
from xml.sax.saxutils import quoteattr, escape
from PySide6.QtGui import QColor

from designer.backends.wpf.parser import WpfParser
from designer.backends.wpf.serializer import WpfSerializer

TYPES = ("Color", "SolidColorBrush", "FontFamily", "Thickness", "Button style")


def entry(kind, key, value):
    if kind not in TYPES or not re.fullmatch(r"[\w.-]+", key):
        raise ValueError("Choose a type and a key containing letters, numbers, dots, underscores or dashes.")
    key = quoteattr(key)
    if kind == "Thickness":
        if len(value.split(",")) not in (1, 2, 4) or not all(re.fullmatch(r"\d+(?:\.\d+)?", v.strip()) for v in value.split(",")):
            raise ValueError("Use one, two or four comma-separated dimensions.")
    elif kind != "FontFamily" and not QColor(value).isValid():
        raise ValueError("Enter a colour, for example #3564AD.")
    if kind == "Button style":
        return f'<Style x:Key={key} TargetType="Button"><Setter Property="Background" Value={quoteattr(value)} /></Style>'
    if kind == "SolidColorBrush":
        return f'<SolidColorBrush x:Key={key} Color={quoteattr(value)} />'
    return f'<{kind} x:Key={key}>{escape(value)}</{kind}>'


def with_resource(document, kind, key, value):
    xml = WpfSerializer().serialize_document(document)
    fragment = entry(kind, key, value)
    if re.search(r"""x:Key\s*=\s*["']"""+re.escape(key)+r"""["']""", xml):
        raise ValueError("Key already present. Edit its value in source.")
    node = document.root
    if node.type_name == "ResourceDictionary":
        if "Source" in node.properties:
            raise ValueError("Open the referenced dictionary to edit it.")
        node.fragments.append((len(node.children), fragment))
        return
    tag = node.type_name+".Resources"
    for i, (position, source) in enumerate(node.fragments):
        if source.startswith("<"+tag):
            if "<ResourceDictionary" in source:
                raise ValueError("Edit merged or explicit dictionaries in source.")
            if source.endswith("/>"):
                source = source[:-2]+"></"+tag+">"
            closing = source.rindex("</"+tag+">")
            node.fragments[i] = (position, source[:closing]+fragment+source[closing:])
            break
    else:
        node.fragments.insert(0, (0, f"<{tag}>{fragment}</{tag}>"))
    WpfParser().parse(WpfSerializer().serialize_document(document))
