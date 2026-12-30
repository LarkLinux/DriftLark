"""Run only under a disposable KWin session with a private D-Bus and XWayland."""
import os
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"desktop/defaults/usr/share/driftlark/glass"))
from PyQt6.QtTest import QTest
from Xlib import display,Xatom
from main import Desktop,QApplication,update_style,system
from activity import watch_kwin
from integration import register


def wait_for(test):
    for _ in range(80):
        QTest.qWait(50)
        if test():
            return
    raise AssertionError("KWin did not reach the expected state")


def run():
    if os.getenv("DRIFTLARK_ISOLATED_KWIN")!="1":
        sys.exit("Use a disposable KWin session. This test creates a desktop.")
    app=QApplication([])
    app.setQuitOnLastWindowClosed(False)
    app.setStyle("Fusion")
    assert app.platformName()=="xcb"
    update_style()
    wait_for(lambda:bool(system.workspaces()[0]))
    shell=Desktop()
    shell.services=register(shell)
    shell.kwin_watch=watch_kwin(shell)
    conn=display.Display()
    root=conn.screen().root
    def cardinal(window,name):
        value=window.get_full_property(conn.intern_atom(name),Xatom.CARDINAL)
        return list(value.value) if value else []
    def sticky():
        return all(cardinal(conn.create_resource_object("window",int(w.winId())),
                   "_NET_WM_DESKTOP")==[0xffffffff] for w in shell.panels)
    def check():
        wait_for(sticky)
        assert not shell.left.geometry().intersects(shell.right.geometry())
        assert shell.bottom
        assert abs(shell.dock.geometry().center().x()-shell.area.center().x())<=1
        workspace=cardinal(root,"_NET_CURRENT_DESKTOP")[0]
        rect=cardinal(root,"_NET_WORKAREA")[4*workspace:4*workspace+4]
        assert shell.bar.width()==shell.area.width() and shell.bar.height()==34
        assert rect[1]>=shell.bar.geometry().bottom() and rect[1]+rect[3]<=shell.dock.y(),rect
    check()
    shell.show("settings")
    window=shell.windows["settings"]
    window.showMaximized()
    wait_for(lambda:window.isMaximized() and not any(window.geometry().intersects(p.geometry()) for p in shell.panels))
    window.showFullScreen()
    wait_for(lambda:window.isFullScreen() and window.geometry().contains(shell.area))
    window.showMaximized()
    wait_for(lambda:window.isMaximized() and not any(window.geometry().intersects(p.geometry()) for p in shell.panels))
    if os.getenv("DRIFTLARK_TEST_ACCEL"):
        window.showNormal()
        window.activateWindow()
        wait_for(lambda:window.isActiveWindow() and not window.isMaximized())
        QTest.qWait(300)
        original=window.geometry()
        def expand():
            system.call("org.kde.kglobalaccel","/component/kwin","org.kde.kglobalaccel.Component",
                        "invokeShortcut","DriftLark Full Screen")
        expand()
        wait_for(lambda:shell.overlay and not shell.dock.isVisible())
        wait_for(lambda:window.geometry().height()==shell.area.height()-34)
        QTest.qWait(260)
        rect=window.geometry()
        shell.dock_visibility(True)
        QTest.qWait(310)
        assert shell.dock.isVisible() and window.geometry()==rect
        expand()
        wait_for(lambda:not shell.overlay)
        QTest.qWait(400)
        assert window.geometry()==original, (window.geometry(), original)
        print("PASS: Full Screen, overlay dock and restore")
        from PyQt6.QtCore import QProcess
        client=QProcess()
        client.start(sys.executable,["-c","from PyQt6.QtWidgets import QApplication,QWidget; a=QApplication([]); a.setDesktopFileName('org.kde.kate'); w=QWidget(); w.show(); w.activateWindow(); a.exec()"])
        try:
            wait_for(lambda:shell.foreground=="notes" and shell.ids.get("notes"))
            shell.start(6)
            wait_for(lambda:shell.foreground!="notes")
            shell.start(6)
            wait_for(lambda:shell.foreground=="notes")
            print("PASS: external window toggle")
        finally:
            client.terminate()
            client.waitForFinished(2000)
        wait_for(lambda:"notes" not in shell.ids)
    ids,active=system.workspaces()
    from PyQt6.QtCore import Qt
    from PyQt6.QtGui import QContextMenuEvent
    def context(button):
        pos=button.rect().center()
        app.sendEvent(button,QContextMenuEvent(QContextMenuEvent.Reason.Mouse,pos,button.mapToGlobal(pos)))
        wait_for(lambda:bool(app.activePopupWidget()))
        return app.activePopupWidget()
    from style import WindowAction
    actions=context(window.findChild(WindowAction))
    assert any("Meta+F" in action.text() for action in actions.actions())
    QTest.keyClick(actions,Qt.Key.Key_Escape)
    wait_for(lambda:app.activePopupWidget() is None)
    menu=context(shell.space_button)
    assert menu.actions()[-1].isEnabled()==(len(ids)>1)
    menu.setActiveAction(menu.actions()[0])
    QTest.keyClick(menu,Qt.Key.Key_Return)
    wait_for(lambda:len(system.workspaces()[0])==len(ids)+1)
    target=system.workspaces()[0][-1]
    wait_for(lambda:system.workspaces()[1]==target)
    check()
    shell.toggle("spaces")
    QTest.qWait(65)
    first=shell.popup
    shell.toggle("spaces")
    QTest.qWait(25)
    shell.toggle("spaces")
    assert shell.popup is first and shell.retiring is None
    QTest.qWait(250)
    assert first.level==1.
    shell.toggle("spaces")
    wait_for(lambda:shell.retiring is None)
    shell.fly("launcher")
    QTest.qWait(300)
    assert shell.popup.isVisible() and system.workspaces()[1]==target
    shell.fly("controls")
    QTest.qWait(300)
    assert shell.popup.isVisible() and system.workspaces()[1]==target
    QTest.mouseClick(shell.left,Qt.MouseButton.LeftButton)
    wait_for(lambda:shell.popup is None)
    QTest.mouseClick(shell.space_button,Qt.MouseButton.LeftButton)
    wait_for(lambda:shell.popup and shell.popup.isVisible())
    QTest.mouseClick(shell.space_button,Qt.MouseButton.LeftButton)
    wait_for(lambda:shell.popup is None)
    QTest.mouseClick(shell.space_button,Qt.MouseButton.LeftButton)
    QTest.qWait(300)
    assert shell.popup and shell.popup.isVisible()
    QTest.keyClick(shell.popup,Qt.Key.Key_Escape)
    wait_for(lambda:shell.popup is None)
    assert system.workspaces()[1]==target
    menu=context(shell.space_button)
    assert menu.actions()[-1].isEnabled()
    menu.setActiveAction(menu.actions()[-1])
    QTest.keyClick(menu,Qt.Key.Key_Return)
    wait_for(lambda:system.workspaces()[1]==active)
    check()
    wait_for(lambda:system.workspaces()[0]==ids)
    assert cardinal(conn.create_resource_object("window",int(window.winId())),"_NET_WM_ICON_GEOMETRY")
    conn.close()
    from PyQt6.QtCore import QTimer
    QTimer.singleShot(0,app.quit)
    app.exec()
    print("PASS: all panels pinned, centered dock, maximized app, desktop switch and control center")


if __name__=="__main__":
    run()
