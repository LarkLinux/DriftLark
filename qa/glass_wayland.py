"""Run only inside the disposable nested KWin compositor with XWayland."""
import os
import sys
from pathlib import Path
from PyQt6.QtCore import QPoint,QPointF,Qt,QProcess,QTimer
from PyQt6.QtGui import QWheelEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication,QWidget

if os.getenv("DRIFTLARK_ISOLATED_KWIN")!="1" or not os.getenv("WAYLAND_DISPLAY") or not os.getenv("XDG_CONFIG_HOME"):
    sys.exit("Requires a private Wayland test session")
app=QApplication(sys.argv)
if "--client" in sys.argv:
    assert app.platformName()=="wayland"
    app.setDesktopFileName("firefox-esr")
    windows=[QWidget(),QWidget()]
    for i,w in enumerate(windows):
        w.setWindowTitle(f"Wayland test {i}")
        w.resize(540,360)
        w.show()
    print("Native Wayland clients ready",flush=True)
    sys.exit(app.exec())

from main import Desktop,system,update_style,pref,available_pins
from activity import watch_kwin
from integration import register
from gi.repository import Gio,GLib
import tempfile

def wait(fn):
    for i in range(120):
        if fn():
            return
        QTest.qWait(35)
    raise AssertionError(fn.__code__.co_firstlineno)

def active():
    return system.property_value("org.kde.KWin","/Effects","org.kde.kwin.Effects","activeEffects") or []

def script(source):
    bus=Gio.bus_get_sync(Gio.BusType.SESSION,None)
    with tempfile.NamedTemporaryFile(suffix=".js",mode="w") as file:
        file.write(source)
        file.flush()
        idx=bus.call_sync("org.kde.KWin","/Scripting","org.kde.kwin.Scripting","loadScript",
             GLib.Variant("(ss)",(file.name,file.name)),None,Gio.DBusCallFlags.NONE,2000,None).unpack()[0]
        assert idx>=0
        bus.call_sync("org.kde.KWin","/Scripting/Script"+str(idx),"org.kde.kwin.Script","run",
                      None,None,Gio.DBusCallFlags.NONE,2000,None)
        QTest.qWait(85)

def swipe(delta):
    for phase,x in [(Qt.ScrollPhase.ScrollBegin,0),(Qt.ScrollPhase.ScrollUpdate,delta),(Qt.ScrollPhase.ScrollEnd,0)]:
        app.sendEvent(shell.dock,QWheelEvent(QPointF(1,1),QPointF(1,1),QPoint(0,x),QPoint(),
                      Qt.MouseButton.NoButton,Qt.KeyboardModifier.NoModifier,phase,False))

app.setQuitOnLastWindowClosed(False)
app.setStyle("Fusion")
update_style()
pref.remove("pinOrder")
shell=Desktop()
shell.services=register(shell)
shell.kwin_watch=watch_kwin(shell)
client=QProcess()
client.setProcessChannelMode(QProcess.ProcessChannelMode.ForwardedChannels)
try:
    QTest.qWait(450)
    before=shell.pins.copy()
    b=shell.dock_buttons["files"]
    QtLeft=Qt.MouseButton.LeftButton
    QTest.mousePress(b,QtLeft)
    QTest.mouseMove(b,b.rect().center()+QPoint(b.width()+4,0))
    QTest.mouseRelease(b,QtLeft)
    assert shell.pins[1]==0 and shell.pins==available_pins() and not shell.windows, shell.pins
    saved=shell.pins.copy()
    QTest.mousePress(b,QtLeft)
    QTest.mouseMove(b,b.rect().center()-QPoint(b.width()+4,0))
    QTest.keyClick(b,Qt.Key.Key_Escape)
    QTest.mouseRelease(b,QtLeft)
    assert shell.pins==saved and not shell.dragging and not shell.windows
    shell.layout()
    QTest.qWait(270)
    assert shell.pins==saved
    print("PASS reorder and cancel",shell.pins)
    swipe(-30)
    wait(lambda:not shell.popup and not shell.retiring)
    swipe(-120)
    assert shell.popup and shell.view=="launcher"
    swipe(120)
    wait(lambda:shell.retiring is None and not shell.popup)
    print("PASS swipe threshold, open, close")
    import motion,fileops
    level=motion.LevelSlider()
    level.setRange(0,100)
    writes=[]
    level.valueChanged.connect(writes.append)
    level.show()
    level.sync_level(90)
    QTest.qWait(38)
    level.sync_level(12)
    assert not writes and level.value()==12
    level.setValue(55)
    QTest.qWait(220)
    assert writes==[55] and level.value()==55 and level.display is None
    level.close()
    shell.show("files")
    files=shell.windows["files"]
    if files.items.count():
        files.items.setCurrentRow(0)
        QTest.qWait(50)
        files.items.clearSelection()
        wait(lambda:not files.items.itemDelegate().levels)
    files.new_tab(files.folder)
    files.tabs.setCurrentIndex(0)
    wait(lambda:"tab" not in getattr(files.tabs,"_tracks",{}))
    files.close_tab(1)
    before=files.grid
    files.switch()
    QTest.qWait(46)
    files.switch()
    QTest.qWait(240)
    assert files.grid==before and files.items.iconSize().width()==(86 if before else 24)
    with tempfile.TemporaryDirectory() as folder:
        src=Path(folder)/"source"
        src.write_bytes(b"motion"*400000)
        dest=Path(folder)/"dest"
        dest.mkdir()
        files.run_job(lambda:fileops.transfer([src],dest))
        wait(lambda:files.job is None)
        assert (dest/src.name).read_bytes()==src.read_bytes()
        assert files.progress.isHidden() and not getattr(files.progress,"_tracks",{})
    files.hide()
    from PyQt6.QtWidgets import QLineEdit
    with tempfile.TemporaryDirectory() as folder:
        base=Path(folder)
        for name,size in (("a.txt",2),("b.py",7),("c.md",5)):
            (base/name).write_bytes(b"x"*size)
        files.show()
        files.open(base)
        files.sort_by("name")
        wait(lambda:not files.items.moving)
        files.items.setCurrentRow(0)
        files.sort_by("size")
        assert files.items.moving and files.items.item(0).text()=="b.py"
        QTest.qWait(54)
        files.sort_by("type")
        wait(lambda:not files.items.moving)
        assert [files.items.item(i).text() for i in range(3)]==["c.md","b.py","a.txt"]
        assert files.items.currentItem().text()=="a.txt" and files.items.currentItem().isSelected()
        files.sort_by("name")
        files.query.setText("c.md")
        assert not files.items.moving
        files.query.clear()
        files.switch()
        wait(lambda:"icons" not in getattr(files.items,"_tracks",{}))
        files.sort_by("size")
        wait(lambda:not files.items.moving)
        assert files.items.item(0).text()=="b.py"
        files.switch()
        files.open(Path.home())
    shell.show("settings")
    settings=shell.windows["settings"]
    for theme in ("light","dark","light"):
        settings.change("theme",theme)
        assert any(layer.isVisible() for layer in settings.findChildren(motion.PaletteFade))
        QTest.qWait(38)
    wait(lambda:not settings.findChildren(motion.PaletteFade))
    pref.setValue("reduced",True)
    settings.change("theme","dark")
    assert not settings.findChildren(motion.PaletteFade)
    pref.setValue("reduced",False)
    settings.hide()
    files.hide()
    print("PASS sort interruption, selection identity, filter cancellation and theme switching")
    shell.inbox.rows[:]=[(101,"First","Check","","12:00",[]),(102,"Second","Other","","12:01",[])]
    shell.fly("notices")
    drawer=shell.popup
    query=drawer.findChild(QLineEdit)
    query.setText("Check")
    shell.inbox.rows.pop()
    shell.redraw_notices()
    assert shell.popup is drawer and query.isVisible() and query.text()=="Check"
    shell.inbox.rows.clear()
    shell.dismiss()
    wait(lambda:shell.retiring is None)
    print("PASS notification drawer retains search")
    shell.preview([123,"Test","Test banner"])
    QTest.qWait(40)
    shell.hide_toast()
    assert shell.toast is None
    old_size=pref.value("dockSize",40,type=int)
    pref.setValue("dockSize",old_size+6)
    shell.layout()
    QTest.qWait(95)
    pref.setValue("dockSize",old_size)
    shell.layout()
    wait(lambda:"resize" not in getattr(shell.dock,"_tracks",{}))
    assert shell.dock.pos()==shell.dock_home
    assert shell.dock_buttons["web"].width()==old_size
    print("PASS selection, banner interruption and dock resize")
    print("PASS device levels, files mode reversal and worker transfer")
    if "--shell-only" in sys.argv:
        print("PASS shell-only run. Skipped compositor effects.")
        sys.exit(0)
    script("workspace.showOutline(0,34,640,690);")
    script("workspace.hideOutline();")
    print("PASS outline calls")
    client.start(sys.executable,["-Bu",__file__,"--client","-platform","wayland"])
    wait(lambda:len(shell.ids.get("web",[]))==2)
    uid=shell.ids["web"][0]
    pref.setValue("autoDock",True)
    shell.dock_visibility(False)
    wait(lambda:not shell.dock.isVisible())
    point=shell.dock_home+shell.dock_buttons["web"].pos()
    print("Expected target",point)
    QTest.qWait(180)
    def minimize(state):
        script("workspace.windowList().find(w=>String(w.internalId)==='"+uid+"').minimized="+state+";")
        wait(lambda:"larkgenie" in active())
    for state in ("true","false"):
        minimize(state)
        wait(lambda:"larkgenie" not in active())
    minimize("true")
    # Reversal can finish in less time than a D-Bus round trip.
    script("workspace.windowList().find(w=>String(w.internalId)==='"+uid+"').minimized=false;")
    wait(lambda:"larkgenie" not in active())
    print("PASS minimize, restore and reverse")
    pref.setValue("autoDock",False)
    shell.dock_visibility(True)
    shell.preview_group("web",1)
    wait(lambda:"windowview" in active())
    QTest.qWait(400)
    assert "windowview" in active()
    print("PASS grouped Wayland thumbnails")
    print("PASS hidden dock target",point.x(),point.y(),shell.dock_buttons["web"].width())
finally:
    client.terminate()
    client.waitForFinished(2000)
    QTimer.singleShot(0,app.quit)
    app.exec()
