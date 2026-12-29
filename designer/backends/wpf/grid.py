"""Nonvisual Grid property element updates."""
import re
from xml.dom import minidom
from designer.core.commands import DesignerCommand


def grid_fragments(node, specs):
    if node.type_name != "Grid":
        raise ValueError("Select a Grid")
    result = list(node.fragments)
    for axis, values in specs.items():
        if axis not in ("Row", "Column") or not isinstance(values, list) or len(values) > 512:
            raise ValueError("Use up to 512 row or column definitions")
        if any(not isinstance(v, str) or not re.fullmatch(r"Auto|\*|(?:\d+(?:\.\d+)?|\.\d+)\*?", v) for v in values):
            raise ValueError("Use Auto, 120, * or 2*")
        name = axis + "Definition"
        tag = "Grid." + name + "s"
        key = "Width" if axis == "Column" else "Height"
        index = next((i for i, (_, xml) in enumerate(result) if re.match(r"<"+re.escape(tag)+r"[\s/>]", xml)), None)
        if index is None and not values:
            continue
        pos, xml = (0, f"<{tag}/>") if index is None else result[index]
        prefixes = set(re.findall(r"(?:<|\s)([\w.-]+):", xml)) - {"xml", "xmlns"}
        attrs = "".join(f' xmlns:{p}="urn:temporary:{p}"' for p in prefixes)
        with minidom.parseString("<wrapper"+attrs+">"+xml+"</wrapper>") as dom:
            group = dom.documentElement.firstChild
            tracks = [n for n in group.childNodes if getattr(n, "tagName", "") == name]
            for i, size in enumerate(values):
                if i < len(tracks):
                    track = tracks[i]
                    if track.getAttribute(key) == size:
                        continue
                else:
                    track = group.appendChild(dom.createElement(name))
                track.setAttribute(key, size)
            for track in tracks[len(values):]:
                group.removeChild(track)
            pair = (pos, group.toxml())
            if index is None:
                result.insert(0, pair)
            else:
                result[index] = pair
    return result


class GridChange(DesignerCommand):
    def __init__(self, doc, node, specs):
        self.doc, self.node = doc, node
        self.after = grid_fragments(node, specs)

    def execute(self):
        self.before = self.node.fragments
        self.node.fragments = self.after
        self.doc.is_dirty = True
        return True

    def undo(self):
        self.node.fragments = self.before
        self.doc.is_dirty = True
        return True
