"""Exercise real packaged QML without connecting any power or authentication handlers."""
import os
from pathlib import Path
import sys
from PyQt6.QtCore import QUrl, QRect, QPointF, QObject, Qt, pyqtProperty, pyqtSignal
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtQuick import QQuickItem, QQuickView
from PyQt6.QtTest import QTest, QSignalSpy

if not os.getenv("DRIFTLARK_ISOLATED_KWIN") or not os.getenv("WAYLAND_DISPLAY"):
    sys.exit("Run inside an isolated KWin Wayland test session")
app=QGuiApplication([])
assert app.platformName()=="wayland"
share=Path(sys.argv[1]).resolve()

def wait_for(condition):
    for _ in range(250):
        if condition():
            return
        QTest.qWait(12)
    raise AssertionError(condition.__code__.co_firstlineno)

def view(path, **props):
    window=QQuickView()
    window.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
    window.resize(1024,680)
    for key,value in props.items():
        window.rootContext().setContextProperty(key,value)
    window.setSource(QUrl.fromLocalFile(str(share/path)))
    assert window.status()==QQuickView.Status.Ready,window.errors()
    window.show()
    QTest.qWait(560)
    return window

def click(window,name):
    def find(item):
        if item.objectName()==name:
            return item
        for child in item.childItems():
            found=find(child)
            if found is not None:
                return found
    target=find(window.rootObject())
    assert target and target.isVisible() and target.isEnabled(),name
    QTest.mouseClick(window,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,
                     target.mapToScene(QPointF(target.width()/2,target.height()/2)).toPoint())

face=view("driftlark/access/LockFace.qml")
clock=face.rootObject().findChild(QObject,"lockClock")
wait_for(lambda:clock.opacity()==1)
class PromptState(QQuickItem):
    changed=pyqtSignal()
    shown=False

    @pyqtProperty(bool,notify=changed)
    def lockScreenUiVisible(self):
        return self.shown

    def toggle(self):
        self.shown=not self.shown
        self.changed.emit()

prompt=PromptState()
assert face.rootObject().setProperty("prompt",prompt)
prompt.toggle()
wait_for(lambda:0.88<clock.scale()<1)
prompt.toggle()
wait_for(lambda:clock.scale()==1)
face.close()
dialog=view("plasma/look-and-feel/org.driftlark.desktop/contents/logout/Logout.qml",
            screenGeometry=QRect(0,0,1024,680),sdtype=-1,maysd=True,canLogout=True,
            ShutdownType={"ShutdownTypeDefault":-1,"ShutdownTypeNone":0,"ShutdownTypeHalt":1,
                          "ShutdownTypeReboot":2},softwareUpdatePending=False,
            rebootToFirmwareSetup=False,rebootToBootLoaderMenu=False,
            spdMethods={"SuspendState":True,"HibernateState":False})
root=dialog.rootObject()
pane=root.findChild(QObject,"sessionPane")
width=pane.width()
submitted=QSignalSpy(root.logoutRequested)
click(dialog,"choice-logout")
wait_for(lambda:440<pane.width()<width)
click(dialog,"cancel")
wait_for(lambda:pane.width()==width)
assert not len(submitted)
click(dialog,"choice-logout")
wait_for(lambda:pane.width()==440)
click(dialog,"confirm")
assert len(submitted)==1
wait_for(lambda:pane.opacity()==0)
print("PASS clock, logout transition, cancellation, isolated confirm signal")
dialog.close()
