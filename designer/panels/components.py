"""Offline WPF starter fragments, inserted through the normal command system."""
from PySide6.QtWidgets import QInputDialog, QMessageBox
from designer.core.commands import AddNodeCommand
from designer.core.document import DesignerDocument

TEMPLATES = {
    "Login": '<StackPanel Width="320" VerticalAlignment="Center"><TextBlock Text="Sign in" FontSize="26"/><TextBox Margin="0,12" Height="36" AutomationProperties.Name="User name"/><PasswordBox Height="36" AutomationProperties.Name="Password"/><Button Content="Sign in" Height="40" Margin="0,16"/></StackPanel>',
    "Dashboard": '<UniformGrid Columns="3"><Border Background="#DAE7FA" Margin="8" Padding="16"><TextBlock Text="Orders"/></Border><Border Background="#CAEFE5" Margin="8" Padding="16"><TextBlock Text="Revenue"/></Border><Border Background="#E7DAFA" Margin="8" Padding="16"><TextBlock Text="Deliveries"/></Border></UniformGrid>',
    "Navigation": '<StackPanel Width="200" HorizontalAlignment="Left"><Button Content="Overview" Height="42"/><Button Content="Activity" Height="42"/><Button Content="Settings" Height="42"/></StackPanel>',
    "Settings": '<StackPanel><TextBlock Text="Preferences" FontSize="22"/><CheckBox Content="Show notifications"/><CheckBox Content="Compact view"/></StackPanel>',
    "Data table": '<DataGrid AutoGenerateColumns="True" IsReadOnly="True" ItemsSource="{Binding Items}"/>',
    "Form": '<StackPanel><TextBlock Text="Display name"/><TextBox Height="36"/><Button Content="Save" Margin="0,12" Height="36"/></StackPanel>',
    "Dialog": '<Border Width="340" Background="White" Padding="24"><StackPanel><TextBlock Text="Confirm changes?" FontSize="20"/><Button Content="Confirm" Margin="0,18,0,0"/></StackPanel></Border>',
    "Status card": '<Border CornerRadius="10" Padding="16" Background="#D4F7E7"><TextBlock Text="Online" Foreground="#135C47" FontSize="18"/></Border>',
    "Toolbar": '<StackPanel Orientation="Horizontal" Height="40"><Button Content="New"/><Button Content="Open"/><Button Content="Save"/></StackPanel>',
}


def component_menu(host):
    settings = host.explorer.settings
    menu = host.menuBar().addMenu("Components")

    def insert(xml):
        try:
            child = host.parser.parse(xml).root
            host.document._regenerate_node_ids(child)
            parent = host.document.find_node(host._resolve_drop_parent(host.selection.primary_id))
            host._apply_container_defaults(parent, child, None, None)
            if not host.undo_stack.do(AddNodeCommand(host.document, parent.id, child)):
                raise ValueError("Select a compatible container.")
            host.selection.set_single(child.id)
            host._refresh_all(full_canvas=False)
        except Exception as exc:
            QMessageBox.warning(host, "Insert component", str(exc))

    def save():
        from copy import deepcopy
        node = deepcopy(host.document.find_node(host.selection.primary_id) or host.document.root)
        ancestor = host.document.find_parent_of(node.id)
        while ancestor:
            for key, value in ancestor.properties.items():
                if key.startswith("xmlns"):
                    node.properties.setdefault(key, value)
            ancestor = host.document.find_parent_of(ancestor.id)
        name, ok = QInputDialog.getText(host, "Save selection locally", "Unique name (stored in user settings)")
        if ok and name.strip() and "/" not in name and not settings.contains("components/"+name):
            settings.setValue("components/"+name, host.serializer.serialize_document(DesignerDocument(root=node)))
            menu.addAction(name, lambda: insert(settings.value("components/"+name)))

    menu.addAction("Save selection…", save)
    menu.addSeparator()
    for name, xml in TEMPLATES.items():
        menu.addAction(name, lambda checked=False, source=xml: insert(source))
    settings.beginGroup("components")
    for name in settings.childKeys():
        menu.addAction(name, lambda checked=False, source=settings.value(name): insert(source))
    settings.endGroup()
