"""Selection operations. Structural edits run on a detached tree before publication."""
import copy
from designer.canvas.layout import number, thickness
from designer.core.commands import ReplaceRoot, UpdateProperties
from designer.core.document import DesignerDocument


class Batch:
    def __init__(self, commands):
        self.commands = commands

    def execute(self):
        self.applied = []
        for command in self.commands:
            if command.execute():
                self.applied.append(command)
        return bool(self.applied)

    def undo(self):
        return all(command.undo() for command in reversed(self.applied))


def reparent(doc, node, target):
    old = doc.find_parent_of(node.id)
    if not old or node.find_by_id(target.id) or not doc.can_accept_child(target, node.type_name):
        raise ValueError("Choose a compatible container outside the selected subtree.")
    old.remove_child(node.id)
    target.add_child(node)
    for key in list(node.properties):
        if key.startswith(("Grid.", "Canvas.", "DockPanel.")) and not key.startswith(target.type_name+"."):
            node.properties.pop(key)


def group_nodes(doc, nodes, items=None):
    parent = doc.find_node(nodes[0].parent_id)
    if any(n.parent_id != parent.id for n in nodes) or parent.type_name not in ("Canvas", "Grid", "StackPanel"):
        raise ValueError("Group siblings in Canvas, Grid or StackPanel.")
    nodes.sort(key=parent.children.index)
    index = parent.children.index(nodes[0])
    if parent.type_name == "Canvas":
        if items is None:
            from designer.canvas.layout import arrange
            boxes, _, _ = arrange(parent, number(parent.properties.get("Width"), 1280),
                                  number(parent.properties.get("Height"), 720), nodes)
        else:
            boxes = [items[n.id].model_state[0] for n in nodes]
        x, y = min(b[0] for b in boxes), min(b[1] for b in boxes)
        attrs = {"Canvas.Left": x, "Canvas.Top": y,
                 "Width": max(b[0]+b[2] for b in boxes)-x, "Height": max(b[1]+b[3] for b in boxes)-y}
        for n, box in zip(nodes, boxes):
            ml, mt, *_ = thickness(n.properties.get("Margin", 0))
            n.properties.update({"Canvas.Left": box[0]-x-ml, "Canvas.Top": box[1]-y-mt})
    elif parent.type_name == "StackPanel":
        attrs = {"Orientation": parent.properties.get("Orientation", "Vertical")}
    else:
        attrs = {k:v for k,v in nodes[0].properties.items() if k.startswith("Grid.")}
        if any({k:v for k,v in n.properties.items() if k.startswith("Grid.")} != attrs for n in nodes):
            raise ValueError("Select controls sharing a Grid cell and span.")
        for n in nodes:
            for k in attrs:
                del n.properties[k]
    group = doc.create_node(parent.type_name, attrs)
    group.parent_id = parent.id
    parent.children.insert(index, group)
    for n in nodes:
        reparent(doc, n, group)
    return group


def structural(host, action, target=None):
    doc = DesignerDocument(root=copy.deepcopy(host.document.root))
    nodes = [doc.find_node(i) for i in host.selection.selected_ids]
    nodes = [n for n in nodes if n and n.parent_id and not any(
        other and other is not n and other.find_by_id(n.id) for other in nodes)]
    if not nodes:
        return
    ids = [n.id for n in nodes]
    if action == "Group":
        group = group_nodes(doc, nodes, host.design_view.scene_ref.node_item_map)
        ids = [group.id]
    elif action == "Reparent":
        dest = doc.find_node(target)
        for n in nodes:
            reparent(doc, n, dest)
    elif action == "Delete":
        for n in nodes:
            doc.remove_node(n.id)
        ids = []
    elif action in ("Lock", "Unlock"):
        for n in nodes:
            n.xml_context["locked"] = action == "Lock"
    else:
        raise ValueError(action)
    host.undo_stack.do(ReplaceRoot(host.document, doc.root))
    host.selection.set_many(ids)
    host._refresh_all(full_canvas=False)


def arrange_selected(host, action):
    doc = host.document
    nodes = [doc.find_node(i) for i in host.selection.selected_ids if i != doc.root.id]
    if not nodes:
        return
    parent = doc.find_node(nodes[0].parent_id)
    items = host.design_view.scene_ref.node_item_map
    boxes = {n.id: items[n.id].model_state[0] for n in nodes}
    values = {}
    if action in ("Hide", "Show"):
        values = {n.id: {"Visibility": "Collapsed" if action == "Hide" else "Visible"} for n in nodes}
    elif action.startswith("Match"):
        key = action.split()[1]
        values = {n.id: {key: boxes[nodes[0].id][2 if key == "Width" else 3]} for n in nodes}
    elif action in ("Front", "Back"):
        direction = 1 if action == "Front" else -1
        edge = max(direction*number(n.properties.get("Panel.ZIndex")) for n in parent.children)
        values = {n.id: {"Panel.ZIndex": int(direction*(edge+1))} for n in nodes}
    else:
        if parent.type_name != "Canvas" or any(n.parent_id != parent.id for n in nodes):
            raise ValueError("Position commands require siblings on a Canvas.")
        axis = int(action in ("Top", "Bottom", "Center Y", "Distribute Y"))
        key = ("Canvas.Left", "Canvas.Top")[axis]
        fraction = 1 if action in ("Right", "Bottom") else .5 if action.startswith("Center") else 0
        ordered = sorted(nodes, key=lambda n: boxes[n.id][axis])
        first, last = boxes[ordered[0].id], boxes[ordered[-1].id]
        anchor = boxes[nodes[0].id]
        pos = first[axis]
        gap = (last[axis]+last[axis+2]-pos-sum(b[axis+2] for b in boxes.values())) / max(1, len(nodes)-1)
        for n in ordered:
            size = boxes[n.id][axis+2]
            start = pos if action.startswith("Distribute") else anchor[axis]+fraction*(anchor[axis+2]-size)
            values[n.id] = {key: start-thickness(n.properties.get("Margin", 0))[axis]}
            pos += size+gap
    if host.undo_stack.do(Batch([UpdateProperties(doc, key, props) for key,props in values.items()])):
        host._refresh_all(full_canvas=False)
