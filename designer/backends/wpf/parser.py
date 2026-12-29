"""Keep qualified names and nonvisual XML alongside editable visual nodes."""
from xml.dom import minidom, Node
from uuid import uuid4

from designer.core.document import DesignerDocument
from designer.core.model import UiNode


class WpfParser:
    def parse(self, xaml_text):
        if "<!DOCTYPE" in xaml_text:
            raise ValueError("Document types are unsupported")
        with minidom.parseString(xaml_text) as dom:
            root = self._parse_element(dom.documentElement)
            idx = list(dom.childNodes).index(dom.documentElement)
            root.xml_context["before"] = [n.toxml() for n in dom.childNodes[:idx]]
            root.xml_context["after"] = [n.toxml() for n in dom.childNodes[idx+1:]]
            return DesignerDocument(root=root)

    def _parse_element(self, element, preserve=False):
        props = dict(element.attributes.items())
        preserve = props.get("xml:space", "preserve" if preserve else "default") == "preserve"
        if "x:Name" in props and "Name" in props:
            raise ValueError("Both Name and x:Name are present. Resolve the ambiguity before editing.")
        plain = "Name" in props
        if "x:Name" in props:
            props["Name"] = props.pop("x:Name")
        node = UiNode(uuid4().hex, element.tagName, props)
        if plain:
            node.xml_context["plain_name"] = True
        if preserve:
            node.xml_context["preserve"] = True
        mixed = any(n.nodeType in (Node.TEXT_NODE, Node.CDATA_SECTION_NODE) and n.data.strip()
                    for n in element.childNodes)
        for child in element.childNodes:
            if child.nodeType == Node.ELEMENT_NODE and "." not in child.localName:
                node.add_child(self._parse_element(child, preserve))
            elif preserve or mixed or child.nodeType != Node.TEXT_NODE or child.data.strip():
                node.fragments.append((len(node.children), child.toxml()))
        return node
