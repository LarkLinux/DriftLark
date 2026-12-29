"""Open the active shell or start a standalone window if the shell is absent."""
import os
import sys
from pathlib import Path
from integration import Gio, GLib, SERVICE, PATH, MANAGER, show_files

def main():
    settings=sys.argv[1]=="settings"
    args=sys.argv[2:]
    if args[:1]==["--"]:
        args=args[1:]
    section=args[0] if args else ""
    locations=[path if path.startswith(("file:","trash:")) else os.path.abspath(path)
               for path in args] or [str(Path.home())]
    try:
        bus=Gio.bus_get_sync(Gio.BusType.SESSION,None)
        route=(SERVICE,PATH,SERVICE,"Settings",GLib.Variant("(s)",(section,))) if settings else (
            SERVICE,"/org/freedesktop/FileManager1",MANAGER,"ShowFolders",GLib.Variant("(ass)",(locations,"")))
        bus.call_sync(*route,None,Gio.DBusCallFlags.NO_AUTO_START,4000,None)
        return 0
    except GLib.Error:
        pass
    from style import QApplication,update_style
    app=QApplication([sys.argv[0]])
    app.setStyle("Fusion")
    update_style()
    if settings:
        from appearance import Settings
        window=Settings()
        if section in window.sections:
            window.open_section(section)
    else:
        from files import Files
        window=Files()
        show_files(window,locations)
    window.present()
    return app.exec()

if __name__=="__main__":
    sys.exit(main())
