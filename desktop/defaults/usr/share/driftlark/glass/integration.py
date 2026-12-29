"""Session routing for the launchers, desktop portals and browser downloads."""
import os
from pathlib import Path
from PyQt6.QtCore import QUrl
from gi.repository import Gio,GLib

SERVICE="org.driftlark.Desktop"
PATH="/org/driftlark/Desktop"
MANAGER="org.freedesktop.FileManager1"


def show_files(view,locations,method="ShowFolders"):
    first=True
    for location in locations or [str(Path.home())]:
        if location in ("trash:/","trash:///"):
            view.show_trash()
            continue
        url=QUrl(location)
        if not url.isLocalFile() and not os.path.isabs(location):
            view.status.setText("Поддерживаются локальные пути и подключённые тома")
            continue
        source=Path(url.toLocalFile() if url.isLocalFile() else location)
        if not source.is_absolute():
            continue
        select=method!="ShowFolders" or not source.is_dir()
        folder=source.parent if select else source
        if not folder.is_dir():
            view.status.setText("Папка недоступна")
            continue
        if select and source.name.startswith("."):
            view.hidden=True
        if first:
            view.open(folder)
            first=False
        elif folder!=view.folder:
            view.new_tab(folder)
        if select:
            for i in range(view.items.count()):
                item=view.items.item(i)
                if item.toolTip()==str(source):
                    item.setSelected(True)
                    view.items.scrollToItem(item)
                    break
            if method=="ShowItemProperties":
                view.properties()
                break


def register(shell):
    connection=Gio.bus_get_sync(Gio.BusType.SESSION,None)
    methods="".join(f'<method name="{name}"><arg type="as" direction="in"/><arg type="s" direction="in"/></method>'
                    for name in ("ShowFolders","ShowItems","ShowItemProperties"))
    node=Gio.DBusNodeInfo.new_for_xml(f"""<node>
      <interface name="{MANAGER}">{methods}</interface>
      <interface name="{SERVICE}"><method name="DockState"><arg type="s" direction="in"/></method><method name="Settings"><arg type="s" direction="in"/></method></interface>
    </node>""")
    def dispatch(conn,sender,path,interface,method,parameters,invocation):
        try:
            if method=="DockState":
                if sender!=shell.kwin_owner:
                    invocation.return_dbus_error("org.driftlark.Error","Invalid window manager")
                    return
                shell.window_state(parameters.unpack()[0])
            elif method=="Settings":
                shell.show("settings")
                page=parameters.unpack()[0]
                view=shell.windows["settings"]
                if page in view.sections:
                    view.open_section(page)
            else:
                shell.show("files")
                show_files(shell.windows["files"],parameters.unpack()[0],method)
            invocation.return_value(None)
        except Exception as error:
            invocation.return_dbus_error("org.driftlark.Error",str(error))
    handles=[]
    for name,path,interface in [(SERVICE,PATH,node.interfaces[1]),(MANAGER,"/org/freedesktop/FileManager1",node.interfaces[0])]:
        handles.append(connection.register_object(path,interface,dispatch,None,None))
        handles.append(Gio.bus_own_name_on_connection(connection,name,Gio.BusNameOwnerFlags.NONE,None,None))
    return connection,node,handles,dispatch
