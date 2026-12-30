"""One interruptible Qt timeline per owner/channel. No idle frame loop."""
from PyQt6.QtCore import QEasingCurve, QVariantAnimation, QSettings, QObject, QEvent, Qt
from PyQt6.QtWidgets import (QApplication, QGraphicsOpacityEffect, QAbstractButton,
                             QLineEdit, QMenu, QAbstractSlider, QDialog)
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import QWidget, QSlider, QStyle, QStyleOptionSlider, QStylePainter
from PyQt6.QtCore import QSignalBlocker
from PyQt6 import sip

prefs = QSettings("Driftlark","Glass")
times = dict(hover=105, press=90, toggle=150, menu=155, panel=190, dock=245,
             resize=235, wallpaper=420, page=175, launch=285, focus=125)


def duration(name):
    if (not prefs.value("animations",True,type=bool) or prefs.value("reduced",False,type=bool)
            or prefs.value("profile","Balanced") == "Performance"):
        return 0
    return round(times[name]*100/max(50,min(200,prefs.value("speed",100,type=int))))


def tween(owner, channel, start, end, apply, kind="panel", done=None, curve=None):
    tracks = owner.__dict__.setdefault("_tracks", {})
    old = tracks.pop(channel,None)
    if old:
        start = old.currentValue() if old.currentValue() is not None else start
        old.stop()
        old.deleteLater()
    ms = duration(kind)
    if not ms or start == end:
        apply(end)
        if done:
            done()
        return
    track = QVariantAnimation(owner)
    tracks[channel] = track
    track.setDuration(ms)
    track.setStartValue(start)
    track.setEndValue(end)
    track.setEasingCurve(curve or QEasingCurve.Type.OutCubic)
    track.valueChanged.connect(apply)
    def finish():
        if tracks.get(channel) is track:
            del tracks[channel]
            track.deleteLater()
            if done:
                done()
    track.finished.connect(finish)
    apply(start)
    track.start()


def cancel(owner, channel):
    track = getattr(owner, "_tracks", {}).pop(channel, None)
    if track:
        track.stop()
        track.deleteLater()


class LevelSlider(QSlider):
    """Only interpolate the painted position. Device writes always use the real level."""
    display = None

    def __init__(self):
        super().__init__(Qt.Orientation.Horizontal)
        self.valueChanged.connect(self.take_control)
        self.sliderPressed.connect(self.take_control)

    def take_control(self):
        cancel(self, "level")
        self.display = None
        self.update()

    def sync_level(self, value):
        before = self.value()
        with QSignalBlocker(self):
            self.setValue(value)
        if self.value() == before:
            return
        def paint(position):
            self.display = position
            self.update()
        tween(self, "level", before, self.value(), paint, "toggle", self.take_control)

    def paintEvent(self, event):
        if self.display is None:
            return super().paintEvent(event)
        option = QStyleOptionSlider()
        self.initStyleOption(option)
        option.sliderPosition = option.sliderValue = self.display
        painter = QStylePainter(self)
        painter.drawComplexControl(QStyle.ComplexControl.CC_Slider, option)


class PaletteFade(QWidget):
    """Blend the previous Glass client area over the newly styled live widgets."""
    def __init__(self, surface, image):
        super().__init__(surface)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.image=image
        self.opacity=1.
        self.setGeometry(surface.rect())
        self.show()
        self.raise_()
        tween(self,"theme",1.,0.,self.blend,"resize",self.dispose,QEasingCurve.Type.InOutCubic)

    def blend(self,value):
        self.opacity=value
        self.update()

    def paintEvent(self,event):
        painter=QPainter(self)
        painter.setOpacity(self.opacity)
        painter.drawPixmap(0,0,self.image)

    def dispose(self):
        cancel(self,"theme")
        self.hide()
        self.image=None
        self.deleteLater()


def change_palette(surface_type, apply):
    layers=[]
    budget=12_000_000
    for w in QApplication.topLevelWidgets():
        if not isinstance(w,surface_type):
            continue
        previous=[layer for layer in w.findChildren(PaletteFade) if layer.isVisible()]
        pixels=w.width()*w.height()*w.devicePixelRatioF()**2
        if (duration("resize") and w.isVisible() and not w.isMinimized() and pixels<=budget
                and not any(e.echoMode()!=QLineEdit.EchoMode.Normal for e in w.findChildren(QLineEdit))):
            layers.append((w,w.grab()))
            budget-=pixels
        for layer in previous:
            layer.dispose()
    apply()
    for w,image in layers:
        if not sip.isdeleted(w) and w.isVisible():
            PaletteFade(w,image)


def reveal(widget):
    if not duration("page"):
        return
    effect = widget.graphicsEffect()
    if effect is None:
        effect = QGraphicsOpacityEffect(widget)
        widget.setGraphicsEffect(effect)
    if isinstance(effect,QGraphicsOpacityEffect):
        effect.setEnabled(True)
        tween(effect,"fade",.52,1.,effect.setOpacity,"page",lambda:effect.setEnabled(False))


class Highlight(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.level = 0.
        self.setGeometry(parent.rect())
        self.show()

    def paintEvent(self,event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = QColor(prefs.value("accent","#21dcff"))
        color.setAlpha(round(120*self.level))
        painter.setPen(QPen(color,1))
        color.setAlpha(round(38*self.level))
        painter.setBrush(color)
        painter.drawRoundedRect(self.rect().adjusted(1,1,-1,-1),8,8)

    def change(self,value):
        self.level = value
        self.update()


class Feedback(QObject):
    def eventFilter(self,w,event):
        if QApplication.closingDown():
            return False
        kind = event.type()
        E = QEvent.Type
        if kind in (E.Hide,E.Resize) and isinstance(w,QWidget) and w.isWindow():
            for layer in w.findChildren(PaletteFade):
                if layer.isVisibleTo(w):
                    layer.dispose()
        if kind == E.Show and isinstance(w,(QMenu,QDialog)) and QApplication.platformName()=="xcb":
            tween(w,"show",.58,1.,w.setWindowOpacity,"menu")
        if not isinstance(w,(QAbstractButton,QLineEdit,QAbstractSlider)):
            return False
        if kind == E.MouseButtonPress and isinstance(w,QAbstractSlider):
            track=getattr(w,"_tracks",{}).pop("scroll",None)
            if track:
                track.stop()
                track.deleteLater()
        if not w.isVisible() and kind != E.Resize:
            return False
        overlay = getattr(w,"_feedback",None)
        if kind == E.Resize and overlay:
            overlay.setGeometry(w.rect())
        if kind not in (E.Enter,E.Leave,E.FocusIn,E.FocusOut,E.MouseButtonPress,E.MouseButtonRelease):
            return False
        if not duration("hover"):
            if overlay:
                overlay.hide()
            return False
        if not overlay:
            overlay = w._feedback = Highlight(w)
        pressed = kind == E.MouseButtonPress
        focused = kind == E.FocusIn or (kind != E.FocusOut and w.hasFocus())
        hovered = kind == E.Enter or (kind != E.Leave and w.underMouse())
        target = 1. if pressed else .72 if focused else .42 if hovered else 0.
        overlay.show()
        tween(overlay,"ink",overlay.level,target,overlay.change,"press" if pressed else "hover",
              None if target else overlay.hide)
        return False


def install():
    app = QApplication.instance()
    if not hasattr(app,"glass_feedback"):
        app.glass_feedback = Feedback(app)
        app.installEventFilter(app.glass_feedback)
        # PyQt can dispatch Hide during QApplication teardown after wrappers died.
        import atexit
        def detach():
            if not sip.isdeleted(app) and not sip.isdeleted(app.glass_feedback):
                app.removeEventFilter(app.glass_feedback)
        app.aboutToQuit.connect(detach)
        atexit.register(detach)


def configure_kwin():
    """Use KConfig's writer, serializing updates without blocking GUI events."""
    import shutil
    from PyQt6.QtCore import QProcess
    from PyQt6.QtDBus import QDBusConnection, QDBusMessage
    app = QApplication.instance()
    if not shutil.which("kwriteconfig6"):
        return
    enabled = bool(duration("panel") and prefs.value("effects",True,type=bool))
    effect = prefs.value("minimize","Genie")
    plugins = {name:enabled for name in ("scale","maximize","slide","slidingpopups","fadingpopups","windowaperture")}
    plugins.update(larkgenie=enabled and effect=="Genie",magiclamp=enabled and effect=="Magic Lamp",squash=enabled and effect=="Scale",
                   blur=prefs.value("profile")!="Performance" and prefs.value("blur",True,type=bool),
                   dimscreen=enabled and prefs.value("profile")=="Enhanced")
    app.pending_motion = [["--file","kwinrc","--group","Plugins","--key",k+"Enabled",str(v).lower()]
                          for k,v in plugins.items()]
    app.pending_motion.append(["--file","kwinrc","--group","Effect-magiclamp","--key",
                               "AnimationDuration",str(round(34000/max(50,prefs.value("speed",100,type=int))))])
    if getattr(app,"motion_writer",None):
        return
    writer = app.motion_writer = QProcess(app)
    def advance(*args):
        if app.pending_motion:
            writer.start("kwriteconfig6",app.pending_motion.pop(0))
        else:
            app.motion_writer = None
            writer.deleteLater()
            bus=QDBusConnection.sessionBus()
            bus.asyncCall(QDBusMessage.createMethodCall("org.kde.KWin","/KWin","org.kde.KWin","reconfigure"))
    writer.finished.connect(advance)
    writer.errorOccurred.connect(lambda error:advance() if error==QProcess.ProcessError.FailedToStart else None)
    advance()
