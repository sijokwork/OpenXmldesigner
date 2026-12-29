from xml.sax.saxutils import quoteattr


class WpfSerializer:
    XAML_NS = "http://schemas.microsoft.com/winfx/2006/xaml/presentation"
    XAML_X_NS = "http://schemas.microsoft.com/winfx/2006/xaml"

    def serialize_document(self, document):
        ctx = document.root.xml_context
        return "\n".join([*ctx.get("before", []), self._serialize_node(document.root, 0), *ctx.get("after", [])])

    def _serialize_node(self, node, level):
        attrs = {**node.extra_attributes, **node.properties}
        if level == 0:
            attrs.setdefault("xmlns", self.XAML_NS)
            attrs.setdefault("xmlns:x", self.XAML_X_NS)
        if "Name" in attrs and not node.xml_context.get("plain_name"):
            attrs["x:Name"] = attrs.pop("Name")
        start = "<" + node.type_name + "".join(
            f" {key}={quoteattr(str(value))}" for key, value in sorted(attrs.items(), key=lambda pair: not pair[0].startswith("xmlns")))
        if not node.children and not node.fragments:
            return start + " />"
        parts = [self._serialize_node(c, level + 1) for c in node.children]
        for index, xml in reversed(node.fragments):
            parts.insert(min(index, len(node.children)), xml)
        if node.xml_context.get("preserve") or any(not xml.startswith("<") or xml.startswith("<![CDATA[") for _, xml in node.fragments):
            body = "".join(parts)
        else:
            indent = "\n" + "    " * level
            body = "".join(indent + "    " + part for part in parts) + indent
        return f"{start}>{body}</{node.type_name}>"


def targeted_source(original, document):
    """Patch only changed start-tag attributes. Return None for structural changes."""
    import re
    from xml.parsers import expat
    from designer.backends.wpf.parser import WpfParser

    old = WpfParser().parse(original)
    source = original.encode()
    starts = []
    stack = []
    parser = expat.ParserCreate()

    def start(name, attrs):
        visual = not stack or (stack[-1] and "." not in name.split(":")[-1])
        stack.append(visual)
        if visual:
            starts.append(parser.CurrentByteIndex)

    parser.StartElementHandler = start
    parser.EndElementHandler = lambda _: stack.pop()
    parser.Parse(source, True)
    edits = []
    pending = [(old.root, document.root)]
    for offset in starts:
        before, after = pending.pop()
        if (before.type_name != after.type_name or len(before.children) != len(after.children)
                or [tuple(f) for f in before.fragments] != [tuple(f) for f in after.fragments]
                or any(before.xml_context.get(k) != after.xml_context.get(k) for k in ("before", "after"))):
            return None
        pending.extend(reversed(list(zip(before.children, after.children))))
        if before.properties == after.properties:
            continue
        tag = re.compile(rb"""<(?:[^'">]|"[^"]*"|'[^']*')*>""").match(source, offset)
        if not tag:
            return None
        raw = tag[0]
        for key in before.properties.keys() | after.properties.keys():
            if before.properties.get(key) == after.properties.get(key):
                continue
            name = "x:Name" if key == "Name" and not before.xml_context.get("plain_name") else key
            pattern = rb"""\s+"""+re.escape(name.encode())+rb"""\s*=\s*(?:"[^"]*"|'[^']*')"""
            attr = b"" if key not in after.properties else (" "+name+"="+quoteattr(str(after.properties[key]))).encode()
            if key in before.properties:
                raw = re.sub(pattern, lambda _: attr, raw, count=1)
            else:
                end = -2 if raw.endswith(b"/>") else -1
                raw = raw[:end]+attr+raw[end:]
        edits.append((offset, tag.end(), raw))
    for start, end, text in reversed(edits):
        source = source[:start]+text+source[end:]
    candidate = source.decode()
    serializer = WpfSerializer()
    try:
        if serializer.serialize_document(WpfParser().parse(candidate)) == serializer.serialize_document(document):
            return candidate
    except expat.ExpatError:
        pass
    return None
