"""Run as the desktop user in an installed DriftLark test session."""
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

def main():
    if sys.platform != "linux" or os.getuid() == 0:
        raise SystemExit("Run inside the unprivileged DriftLark desktop session")
    sys.path.insert(0,"/usr/share/driftlark/glass")
    import fileops
    from integration import Gio,GLib,MANAGER,SERVICE
    for binary in ("bin/larkfiles","bin/larksettings","lib/x86_64-linux-gnu/libexec/kscreenlocker_greet"):
        if not os.access(Path("/usr")/binary,os.X_OK):
            raise SystemExit("Missing "+binary)
    for mime in ("inode/directory","x-scheme-handler/trash"):
        result=subprocess.check_output(["xdg-mime","query","default",mime],text=True).strip()
        if result!="org.driftlark.Files.desktop":
            raise SystemExit(f"{mime} opens with {result!r}")

    bus=Gio.bus_get_sync(Gio.BusType.SESSION,None)
    def owner(service):
        return bus.call_sync("org.freedesktop.DBus","/org/freedesktop/DBus",
            "org.freedesktop.DBus","GetNameOwner",GLib.Variant("(s)",(service,)),
            None,Gio.DBusCallFlags.NONE,3000,None).unpack()[0]
    if owner(SERVICE)!=owner(MANAGER):
        raise SystemExit("FileManager1 belongs to another program")
    with TemporaryDirectory(prefix="larkfiles-",dir=Path.home()) as work:
        folder=Path(work)
        path=folder/"test 100% ї.txt"
        path.write_bytes(b"DriftLark")
        subprocess.run(["larkfiles","--",str(folder)],check=True,timeout=8)
        bus.call_sync(MANAGER,"/org/freedesktop/FileManager1",MANAGER,"ShowItems",
            GLib.Variant("(ass)",([path.as_uri()],"")),None,Gio.DBusCallFlags.NONE,4000,None)
        moved=folder/'move'
        moved.mkdir()
        fileops.transfer([path],moved,move=True)
        if path.exists() or (moved/path.name).read_bytes()!=b'DriftLark':
            raise SystemExit('GIO move failed')
        fileops.transfer([moved/path.name],folder,move=True)
        fileops.discard([str(path)])
        for _ in range(30):
            rows=[row for row in fileops.trash_entries() if row[2]==str(path)]
            if rows:
                break
            time.sleep(.1)
        if len(rows)!=1 or path.exists():
            raise SystemExit("Trash lookup failed for "+str(path))
        path.write_bytes(b'keep')
        try:
            fileops.restore(rows)
        except ValueError:
            pass
        else:
            raise SystemExit("Restore did not reject a name conflict")
        if path.read_bytes()!=b'keep':
            raise SystemExit("Restore replaced a file")
        path.unlink()
        fileops.restore(rows)
        if path.read_bytes()!=b"DriftLark":
            raise SystemExit("Restored file differs")
    subprocess.run(["larksettings","system"],check=True,timeout=8)
    print("Launchers, MIME, FileManager1 and trash checks passed")

if __name__=="__main__":
    main()
