"""Design-time layout in parent-local coordinates."""
from math import isfinite
from functools import lru_cache


def number(value, default=0):
    try:
        n = float(value)
        return n if isfinite(n) and abs(n) <= 1e7 else default
    except (TypeError, ValueError, OverflowError):
        return default


def thickness(value):
    values = [number(v) for v in str(value).replace(",", " ").split()]
    return tuple(values * (4 // len(values))) if len(values) in (1, 2, 4) else (0,) * 4


@lru_cache(256)
def track_specs(xml, axis):
    # Property elements may inherit namespace aliases from the root.
    from xml.parsers import expat
    parser = expat.ParserCreate()
    sizes = []

    def start(tag, attrs):
        if tag.split(":")[-1] == axis + "Definition":
            dimension = "Width" if axis == "Column" else "Height"
            minimum = max(0, number(attrs.get("Min"+dimension)))
            maximum = max(minimum, number(attrs.get("Max"+dimension), 1e7))
            sizes.append((attrs.get(dimension, "*").strip(), minimum, maximum))

    parser.StartElementHandler = start
    parser.Parse(xml, True)
    return sizes


def definitions(xml, axis):
    return [spec[0] for spec in track_specs(xml, axis)]


def tracks(parent, axis, available, desired):
    constraints = []
    for _, xml in parent.fragments:
        if "." + axis + "Definitions" in xml:
            constraints.extend(track_specs(xml, axis))
    specs, minimum, maximum = zip(*(constraints or [("*", 0, 1e7)]))
    fixed = [max(0, number(s)) for s in specs]
    stars = [max(0, number(s[:-1], 1)) if s.endswith("*") else 0 for s in specs]
    for child, size in zip(parent.children, desired):
        i = min(len(specs)-1, max(0, int(number(child.properties.get("Grid." + axis)))))
        if specs[i].lower() == "auto" and number(child.properties.get("Grid."+axis+"Span"), 1) == 1:
            fixed[i] = max(fixed[i], size)
    active = {i for i, weight in enumerate(stars) if weight}
    for i in range(len(specs)):
        if i not in active:
            fixed[i] = max(minimum[i], min(fixed[i], maximum[i]))
    while active:
        unit = max(0, available - sum(fixed)) / sum(stars[i] for i in active)
        limited = {i for i in active if stars[i]*unit < minimum[i]}
        if not limited:
            limited = {i for i in active if stars[i]*unit > maximum[i]} or active.copy()
        for i in limited:
            fixed[i] = max(minimum[i], min(maximum[i], stars[i]*unit))
        active -= limited
    edges = [0]
    for length in fixed:
        edges.append(edges[-1] + length)
    return edges


def cell(edges, props, key):
    index = min(len(edges)-2, max(0, int(number(props.get(key)))))
    span = max(1, int(number(props.get(key + "Span"), 1)))
    return edges[index], edges[min(len(edges)-1, index+span)] - edges[index]


def measure(node, margin):
    p = node.properties
    if p.get("Visibility") == "Collapsed":
        return 0, 0
    w, h = 120, 40
    if node.children and node.type_name in ("StackPanel", "Border", "materialDesign:Card", "ScrollViewer"):
        sizes = [measure(child, thickness(child.properties.get("Margin", 0))) for child in node.children]
        widths, heights = zip(*sizes)
        horizontal = p.get("Orientation") == "Horizontal"
        w, h = (sum(widths), max(heights)) if horizontal else (max(widths), sum(heights))
        for prop in ("BorderThickness", "Padding"):
            l, t, r, b = thickness(p.get(prop, 0))
            w += l+r
            h += t+b
    elif node.type_name == "TextBlock":
        font = number(p.get("FontSize"), 12)
        w = max(1, len(str(p.get("Text", "")))) * font * .58
        h = font * 1.35
    w = max(0, number(p.get("MinWidth")), min(number(p.get("Width"), w), number(p.get("MaxWidth"), 1e7)))
    h = max(0, number(p.get("MinHeight")), min(number(p.get("Height"), h), number(p.get("MaxHeight"), 1e7)))
    return w+margin[0]+margin[2], h+margin[1]+margin[3]


def arrange(parent, width, height, children):
    padding = thickness(parent.properties.get("Padding", 0))
    l, t, r, b = [a+b for a,b in zip(padding, thickness(parent.properties.get("BorderThickness", 0)))]
    width, height = max(0, width-l-r), max(0, height-t-b)
    margins = [thickness(c.properties.get("Margin", 0)) for c in children]
    sizes = [measure(c, m) for c, m in zip(children, margins)]
    widths, heights = zip(*sizes) if sizes else ([], [])
    grid = parent.type_name == "Grid"
    cols = tracks(parent, "Column", width, widths) if grid else [0, width]
    rows = tracks(parent, "Row", height, heights) if grid else [0, height]
    if parent.type_name == "UniformGrid":
        from math import ceil, sqrt
        count = sum(c.properties.get("Visibility") != "Collapsed" for c in children)
        nx = max(0, int(number(parent.properties.get("Columns"))))
        ny = max(0, int(number(parent.properties.get("Rows"))))
        first = max(0, int(number(parent.properties.get("FirstColumn"))))
        if first >= nx or ny:
            first = 0
        nx = nx or max(1, ceil(count / ny if ny else sqrt(count)))
        ny = ny or max(1, ceil((count+first)/nx))
    offset = line = extent = 0
    left, top, right, bottom = 0, 0, width, height
    boxes = []
    for child, margin, dw, dh in zip(children, margins, widths, heights):
        p = child.properties
        x, y, w, h = 0, 0, width, height
        if grid:
            x, w = cell(cols, p, "Grid.Column")
            y, h = cell(rows, p, "Grid.Row")
        elif parent.type_name == "UniformGrid":
            w, h = width/nx, height/ny
            x, y = (offset+first)%nx*w, (offset+first)//nx*h
            offset += p.get("Visibility") != "Collapsed"
        elif parent.type_name == "ScrollViewer":
            if parent.properties.get("HorizontalScrollBarVisibility", "Disabled") != "Disabled":
                w = max(width, dw)
            if parent.properties.get("VerticalScrollBarVisibility") != "Disabled":
                h = max(height, dh)
        elif parent.type_name == "Canvas":
            w, h = dw, dh
            x = number(p.get("Canvas.Left"), width-w-number(p["Canvas.Right"]) if "Canvas.Right" in p else 0)
            y = number(p.get("Canvas.Top"), height-h-number(p["Canvas.Bottom"]) if "Canvas.Bottom" in p else 0)
        elif parent.type_name == "DockPanel":
            x, y = left, top
            w, h = max(0, right-left), max(0, bottom-top)
            fill = str(parent.properties.get("LastChildFill", True)).lower() == "true"
            if child is not children[-1] or not fill:
                dock = p.get("DockPanel.Dock", "Left")
                if dock == "Top":
                    h = dh
                    top += dh
                elif dock == "Bottom":
                    bottom -= dh
                    y, h = bottom, dh
                elif dock == "Right":
                    right -= dw
                    x, w = right, dw
                else:
                    w = dw
                    left += dw
        elif parent.type_name == "WrapPanel":
            vertical = parent.properties.get("Orientation") == "Vertical"
            w = number(parent.properties.get("ItemWidth"), dw)
            h = number(parent.properties.get("ItemHeight"), dh)
            length, depth, available = (h, w, height) if vertical else (w, h, width)
            if offset and offset + length > available:
                line += extent
                offset = extent = 0
            x, y = (line, offset) if vertical else (offset, line)
            if p.get("Visibility") != "Collapsed":
                offset += length
                extent = max(extent, depth)
        elif parent.type_name == "StackPanel":
            horizontal = parent.properties.get("Orientation") == "Horizontal"
            if horizontal:
                x, w = offset, dw
            else:
                y, h = offset, dh
            if p.get("Visibility") != "Collapsed":
                offset += dw if horizontal else dh
        ml, mt, mr, mb = margin
        w, h = max(0, w-ml-mr), max(0, h-mt-mb)

        def align(axis, key, space, natural):
            mode = p.get(axis+"Alignment", "Stretch")
            size = number(p.get(key), space if mode == "Stretch" else natural)
            size = max(0, number(p.get("Min"+key)), min(size, number(p.get("Max"+key), size)))
            fraction = {"Right": 1, "Bottom": 1, "Center": .5, "Stretch": .5}.get(mode, 0)
            return (space-size)*fraction, size

        dx, w = align("Horizontal", "Width", w, dw-ml-mr)
        dy, h = align("Vertical", "Height", h, dh-mt-mb)
        x, y = l+x+ml+dx, t+y+mt+dy
        if str(p.get("UseLayoutRounding", parent.properties.get("UseLayoutRounding", False))).lower() == "true":
            w, h = round(x+w)-round(x), round(y+h)-round(y)
            x, y = round(x), round(y)
        boxes.append((x, y, w, h))
    return boxes, cols, rows
