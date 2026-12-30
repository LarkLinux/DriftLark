"""Common native surfaces, controls and scalable artwork for Driftlark."""
from larklocale import tr_text
from pathlib import Path
import functools, os, subprocess
from PyQt6.QtCore import QPropertyAnimation, QEasingCurve, Qt, QSettings, QSize, QRectF, QPoint, QTimer, QUrl
from PyQt6.QtGui import (QPainter,QPainterPath,QColor,QPen,QLinearGradient,QPixmap,
                         QIcon,QDesktopServices,QImage,QShortcut,QKeySequence)
from PyQt6.QtWidgets import (QDialog,QDialogButtonBox,QApplication,QWidget,QLabel,QPushButton,QToolButton,
    QHBoxLayout,QVBoxLayout,QGridLayout,QLineEdit,QScrollArea,QFrame,QSizePolicy,
    QSlider,QMessageBox,QCheckBox,QButtonGroup,QStackedWidget,QSizeGrip,QMenu)

from PyQt6.QtWidgets import QComboBox, QProxyStyle, QStyle


def live_disks():
    """None outside Live. Report whole writable disks, never overlay free space."""
    medium = Path('/run/live/medium')
    if not medium.is_mount():
        return None
    try:
        dev = medium.stat().st_dev
        source = Path(f'/sys/dev/block/{os.major(dev)}:{os.minor(dev)}').resolve()
    except OSError:
        return []
    result = []
    for disk in sorted(Path('/sys/block').glob('*')):
        try:
            node = disk.resolve()
            if node == source or node in source.parents:
                continue
            if ('virtual' in node.parts or (disk/'ro').read_text().strip() != '0'
                    or disk.name.startswith(('sr','fd'))):
                continue
            size = int((disk/'size').read_text()) * 512
            if size:
                result.append(f'/dev/{disk.name} · {size/2**30:.1f} GiB')
        except (OSError, ValueError):
            continue
    return result


class ListStyle(QProxyStyle):
    def styleHint(self, hint, option=None, widget=None, returnData=None):
        if hint == QStyle.StyleHint.SH_ComboBox_Popup:
            return 0
        return super().styleHint(hint, option, widget, returnData)


class Dropdown(QComboBox):
    """Keep the selected field visible, including inside a scrolled form."""
    def __init__(self):
        super().__init__()
        self.list_style = ListStyle("Fusion")
        self.setStyle(self.list_style)

    def showPopup(self):
        scroll = self.parentWidget()
        while scroll and not isinstance(scroll, QScrollArea):
            scroll = scroll.parentWidget()
        if scroll:
            scroll.ensureWidgetVisible(self, 0, min(185, scroll.viewport().height() // 3))
        below = self.mapToGlobal(QPoint(0, self.height()+4))
        area = self.screen().availableGeometry()
        room = area.bottom()-below.y()-5
        self.setMaxVisibleItems(max(1, min(10, (room-16)//38)))
        super().showPopup()
        popup = self.view().window()
        if popup is self.window() or not popup.isVisible():
            return
        width = min(self.width(), area.width())
        x = max(area.left(), min(below.x(), area.right()-width+1))
        y = below.y()
        if room < 54:
            room = self.mapToGlobal(QPoint(0, -4)).y()-area.top()
            y = area.top()+max(0, room-popup.height())
        popup.setGeometry(x, y, width, max(1, min(popup.height(), room)))
        self.view().scrollTo(self.view().currentIndex())
        if QApplication.platformName()=="xcb":
            motion.tween(popup,"dropdown",.55,1.,popup.setWindowOpacity,"menu")
        else:
            motion.reveal(self.view().viewport())


ROOT=Path(__file__).resolve().parent
WALL=ROOT/'wing.png'
pref=QSettings('Driftlark','Glass')
flag=Qt.WindowType
align=Qt.AlignmentFlag
mode=Qt.TransformationMode.SmoothTransformation
def spawn(*args):
    try:
        return subprocess.Popen(args,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    except OSError as e:
        QMessageBox.warning(None,'Driftlark',str(e))

def box(parent=None,h=False,m=0,g=8):
    layout=(QHBoxLayout if h else QVBoxLayout)(parent)
    layout.setContentsMargins(*((m,)*4 if isinstance(m,int) else m))
    layout.setSpacing(g)
    return layout

def label(text,size=14,bold=False):
    w=QLabel(str(text))
    w.setTextFormat(Qt.TextFormat.PlainText)
    w.setStyleSheet(f'font-size:{size}px;font-weight:{650 if bold else 400};')
    return w

def btn(text,fn,tip='',ico=None,size=20):
    w=QPushButton(text)
    if tip:
        w.setToolTip(tip)
        w.setAccessibleName(tip)
    if ico:
        if isinstance(ico,QIcon):
            w.setIcon(ico)
        else:
            from art import symbol
            w.setProperty('symbol',ico)
            w.setIcon(symbol(ico,light))
        w.setIconSize(QSize(size,size))
    w.clicked.connect(lambda checked=False: fn())
    w.setCursor(Qt.CursorShape.PointingHandCursor)
    return w

class ScrollArea(QScrollArea):
    def wheelEvent(self,event):
        bar=self.verticalScrollBar()
        delta=event.angleDelta().y()
        # Precision devices already supply continuous pixel deltas.
        if (not delta or event.modifiers() or not event.pixelDelta().isNull()
                or not motion.duration("hover") or not bar.isVisible()):
            return super().wheelEvent(event)
        track=getattr(bar,"_tracks",{}).get("scroll")
        start=bar.value()
        base=track.endValue() if track and (track.endValue()-start)*delta<0 else start
        target=max(bar.minimum(),min(bar.maximum(),base-round(delta/120*max(45,bar.singleStep()*3))))
        if target==start and not track:
            return super().wheelEvent(event)
        motion.tween(bar,"scroll",start,target,bar.setValue,"hover")
        event.accept()


def scroll(child):
    area=ScrollArea()
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setWidgetResizable(True)
    area.setWidget(child)
    area.viewport().setAutoFillBackground(False)
    child.setAutoFillBackground(False)
    return area

def clear(layout):
    while layout.count():
        item=layout.takeAt(0)
        if item.widget():
            item.widget().hide()
            item.widget().deleteLater()
        elif item.layout():
            clear(item.layout())

import motion

def update_style():
    motion.install()
    global light,accent,fg
    theme=pref.value('theme','dark')
    light=theme=='light' or (theme=='auto' and QApplication.styleHints().colorScheme()==Qt.ColorScheme.Light)
    accent=pref.value('accent','#21dcff')
    fg='#102441' if light else '#f3f7ff'
    tint='30,74,122' if light else '180,211,255'
    fill=QColor(accent)
    fill.setAlpha(62)
    QApplication.instance().setStyleSheet('''
        QWidget {font-family:"Noto Sans";font-size:14px;color:FG;background:transparent}
        QPushButton,QToolButton {padding:6px;border:1px solid transparent;border-radius:10px}
        QPushButton:hover,QToolButton:hover,QPushButton[chip="true"] {background:rgba(TINT,34);border-color:rgba(TINT,55)}
        QPushButton:checked,QToolButton:checked,QPushButton:pressed {background:FILL;border-color:ACC}
        QPushButton:focus,QToolButton:focus,QLineEdit:focus {border:1px solid ACC}
        QPushButton:disabled {color:rgba(TINT,120)}
        QFrame#settingRow, QPushButton#settingsAction, QLabel#settingsInfo {
            background:rgba(TINT,19);border:1px solid rgba(TINT,35);border-radius:12px}
        QLabel#settingsInfo {padding:10px 13px}
        QPushButton#settingsAction {text-align:left;padding:8px 13px}
        QPushButton#settingsSection {text-align:left;padding:4px 8px;border-left:3px solid transparent}
        QPushButton#settingsSection:checked {background:rgba(TINT,34);border-color:transparent;border-left:3px solid ACC}
        QPushButton#settingsAction:hover {background:rgba(TINT,43)}
        QPushButton#settingsAction:focus,QPushButton#settingsSection:focus {border:1px solid ACC}
        QComboBox {padding:7px 12px;background:rgba(TINT,24);border:1px solid rgba(TINT,70);border-radius:9px}
        QComboBox:hover {border-color:ACC}
        QComboBox::drop-down {border:0;width:30px}
        QComboBox::down-arrow {image:url(ARROW);width:16px;height:16px}
        QComboBox QAbstractItemView {background:MENU;color:FG;selection-background-color:FILL;
            padding:5px;outline:none;border:1px solid rgba(TINT,95)}
        QComboBox QAbstractItemView::item {min-height:34px;padding:2px 10px;border-radius:7px}
        QComboBox QAbstractItemView::item:selected {background:FILL;color:FG}
        QMenu::item:disabled {color:rgba(TINT,120)}
        QFrame#notice {background:rgba(TINT,23);border:1px solid rgba(TINT,44);border-radius:16px}
        QPushButton[chip="true"] {border-radius:17px;font-weight:600}
        QPushButton[chip="true"]:checked {background:FILL;border-color:ACC}
        QLineEdit {padding:7px 12px;background:rgba(TINT,28);border-radius:15px;border:1px solid rgba(TINT,80)}
        QScrollBar:vertical {width:7px}
        QScrollBar::handle:vertical {background:rgba(TINT,80);border-radius:3px;min-height:20px}
        QScrollBar::add-line,QScrollBar::sub-line{height:0;width:0}
        QProgressBar {background:rgba(TINT,50);border:0;border-radius:2px}
        QProgressBar::chunk {background:ACC;border-radius:2px}
        QSlider::groove:horizontal {background:rgba(TINT,70);height:7px;border-radius:3px}
        QSlider::sub-page:horizontal {background:ACC;border-radius:3px}
        QSlider::handle:horizontal {background:white;width:16px;border-radius:8px;margin:-5px 0}
        QSlider::handle:horizontal:disabled {background:#8094ae}
        QCheckBox::indicator {width:38px;height:19px;border-radius:10px;background:rgba(TINT,75);border:1px solid rgba(TINT,120)}
        QCheckBox::indicator:checked {background:ACC}
        QMenu,QMessageBox,QInputDialog{background:MENU}
        QMenu {padding:5px;border:1px solid rgba(TINT,95)}
        QMenu::separator {height:1px;background:rgba(TINT,65);margin:4px 9px}
        QMessageBox QLabel,QInputDialog QLabel {padding:6px;font-size:15px}
        QDialogButtonBox QPushButton {background:rgba(TINT,35);border:1px solid rgba(TINT,75);
            min-width:82px;padding:7px 14px;border-radius:15px}
        QDialogButtonBox QPushButton:hover {background:rgba(TINT,62)}
        QDialogButtonBox QPushButton:default {background:ACC;color:#071528}
        QDialogButtonBox QPushButton:focus {border:2px solid FG}
        QInputDialog QLineEdit {min-width:255px}
        QMenu::item{padding:7px 18px;border-radius:7px}
        QMenu::item:selected{background:FILL}
        QToolTip{background:MENU;color:FG}
    '''.replace('FG',fg).replace('BASE','#edf5ff' if light else '#132443').replace('TINT',tint).replace('ACC',accent).replace('FILL',fill.name(QColor.NameFormat.HexArgb)).replace('ARROW',(ROOT/('down-dark.svg' if light else 'down.svg')).as_posix()).replace('MENU','#e2efff' if light else '#0f213e'))
    backdrop.cache_clear()
    from art import symbol
    for button in QApplication.allWidgets():
        if isinstance(button,QPushButton) and (name:=button.property('symbol')):
            button.setIcon(symbol(name,light))
    for window in QApplication.topLevelWidgets():
        if isinstance(window,Surface):
            window.update_tint()
        window.update()

@functools.lru_cache(1)
def backdrop(w,h,blur):
    # Store only a small texture for the blurred background, even on a 4K display.
    if blur:
        w,h=max(1,w//32),max(1,h//32)
    source=QPixmap(pref.value('wallpaper',str(WALL),type=str))
    if source.isNull():
        source=QPixmap(str(WALL))
    im=source.scaled(w,h,Qt.AspectRatioMode.KeepAspectRatioByExpanding,mode)
    im=im.copy((im.width()-w)//2,(im.height()-h)//2,w,h)
    return im

class DockButton(QPushButton):
    def __init__(self,image,title,side,action):
        super().__init__()
        self.setAccessibleName(title)
        self.setToolTip(title)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clicked.connect(lambda checked=False:action())
        self.setIcon(image)
        self.setFixedSize(side,side)
        self.setStyleSheet('padding:0;border-radius:13px')
        self.marker=0.
        self.progress=None
        self.pressed.connect(lambda:self.bounce(True))
        self.released.connect(lambda:self.bounce(False))
        self.state=(False,False,False,False)
        self.phase=0
        self.pulse=QTimer(self)
        self.pulse.setInterval(140)
        self.pulse.timeout.connect(self.advance)
        self.rest=QSize(side-8,side-8)
        self.setIconSize(self.rest)
        self.zoom=QPropertyAnimation(self,b'iconSize',self)
        self.zoom.setDuration(140)
        self.zoom.setEasingCurve(QEasingCurve.Type.OutCubic)
    def indicate(self,running,active,playing,bottom):
        animate=bool(playing and not pref.value('reduced',False,type=bool) and motion.duration('hover'))
        if animate!=self.pulse.isActive():
            self.pulse.start() if animate else self.pulse.stop()
        state=(running,active,playing,bottom)
        if self.state!=state:
            if running!=self.state[0]:
                motion.tween(self,'marker',self.marker,float(running),self.set_marker,'toggle')
                self.lifecycle(running)
            self.state=state
            self.setAccessibleDescription(tr_text('Playing') if playing else
                tr_text('Active') if active else tr_text('Running') if running else '')
            self.update()

    def set_progress(self,value):
        def draw(level):
            self.progress=level
            self.update()
        if value is None:
            motion.tween(self,"progress",0.,0.,draw,"toggle",lambda:draw(None))
        else:
            motion.tween(self,"progress",self.progress or 0.,value,draw,"toggle")

    def set_marker(self,value):
        self.marker=value
        self.update()

    def lifecycle(self, running):
        self.zoom.stop()
        target=QSize(self.rest)
        if pref.value("magnify",True,type=bool) and self.underMouse():
            target+=QSize(5,5)
        self.zoom.setDuration(motion.duration("launch" if running else "panel"))
        self.zoom.setEasingCurve(QEasingCurve.Type.InOutSine)
        peak=min(self.width(),self.rest.width()+7) if running else self.rest.width()-5
        self.zoom.setKeyValues([(0.,self.iconSize()),(.46,QSize(peak,peak)),(1.,target)])
        self.zoom.start()

    def bounce(self,pressed):
        self.zoom.stop()
        self.zoom.setDuration(motion.duration('press' if pressed else 'launch'))
        self.zoom.setEasingCurve(QEasingCurve.Type.OutCubic if pressed else QEasingCurve.Type.OutBack)
        self.zoom.setKeyValues([])
        self.zoom.setStartValue(self.iconSize())
        grow=pref.value('magnify',True,type=bool) and self.underMouse()
        self.zoom.setEndValue(self.rest+QSize(-4,-4) if pressed else self.rest+QSize(5,5) if grow else self.rest)
        self.zoom.start()

    def advance(self):
        self.phase=(self.phase+1)%6
        self.update()

    def paintEvent(self,event):
        running,active,playing,bottom=self.state
        if active:
            p=QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(QPen(QColor(110,215,255,160),1))
            p.setBrush(QColor(58,170,255,80))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1,1,-1,-1),13,13)
            p.end()
        super().paintEvent(event)
        if self.progress is not None:
            p=QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#162842"))
            p.drawRoundedRect(QRectF(4,self.height()-10,self.width()-8,5),2,2)
            p.setBrush(QColor(accent))
            p.drawRoundedRect(QRectF(5,self.height()-9,(self.width()-10)*self.progress,3),1.5,1.5)
            p.end()
        if not self.marker and not playing:
            return
        p=QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        w,h=self.width(),self.height()
        if self.marker:
            p.setOpacity(self.marker)
            p.setBrush(QColor('#0b507f' if light else '#f2fbff'))
            x,y=(w/2,h-3) if bottom else (3,h/2)
            p.drawEllipse(QRectF(x-2,y-2,4,4))
        if playing:
            p.setOpacity(1.)
            p.setBrush(QColor('#0b2340'))
            p.drawRoundedRect(QRectF(w-22,h-21,21,17),6,6)
            p.setBrush(QColor('#63ebff'))
            for n in range(4):
                height=(4,8,11,6,9,5)[(self.phase+n*2+n//2)%6]
                p.drawRoundedRect(QRectF(w-19+4*n,h-12-height/2,2.5,height),1,1)
        p.end()

    def animate(self,inside):
        self.zoom.stop()
        self.zoom.setDuration(motion.duration('hover'))
        self.zoom.setEasingCurve(QEasingCurve.Type.OutCubic)
        if not motion.duration('hover') or not pref.value('magnify',True,type=bool):
            self.setIconSize(self.rest)
            return
        self.zoom.setKeyValues([])
        self.zoom.setStartValue(self.iconSize())
        self.zoom.setEndValue(self.rest+QSize(5,5) if inside else self.rest)
        self.zoom.start()
    def enterEvent(self,event):
        self.animate(True)
        super().enterEvent(event)
    def leaveEvent(self,event):
        self.animate(False)
        super().leaveEvent(event)

class Surface(QWidget):
    def __init__(self,title,radius=23,panel=False):
        flags=flag.FramelessWindowHint|flag.NoDropShadowWindowHint
        if panel:
            flags|=flag.Tool
        super().__init__(None,flags)
        self.setWindowTitle(title)
        self.radius=radius
        self.panel=panel
        self.glass_color=None
        self.wall_mix=1.
        self.old_wall=None
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        # Keep the antialiased alpha fringe. A binary QRegion clips it to a staircase.
    def update_tint(self):
        def apply(value):
            self.glass_color=value
            self.update()
        target=self.tint()
        motion.tween(self,"tint",self.glass_color or target,target,apply,"panel")

    def tint(self):
        t=max(0,min(100,pref.value("opacity",65,type=int)))
        color=QColor("#e9f4ff" if light else "#09132b")
        color.setAlpha(255-int(t*(.85 if light else 1.02)))
        return color

    def wallpaper_transition(self,previous):
        self.old_wall=previous
        def blend(value):
            self.wall_mix=value
            self.update()
        def finish():
            self.old_wall=None
        motion.tween(self,"wallpaper",0.,1.,blend,"wallpaper",finish)

    def moveEvent(self,event):
        self.update()
    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        # Align the stroke to physical pixels at fractional display scales.
        dpr=self.devicePixelRatioF()
        stroke=max(1,round(1.1*dpr))/dpr
        inset=stroke/2
        r=QRectF(self.rect()).adjusted(inset,inset,-inset,-inset)
        path=QPainterPath()
        path.addRoundedRect(r,self.radius-inset,self.radius-inset)
        p.setClipPath(path)
        screen=self.screen().geometry()
        bg=backdrop(screen.width(),screen.height(),pref.value('blur',True,type=bool) and pref.value('profile')!='Performance')
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        target=screen.translated(-self.geometry().topLeft()) if screen.contains(self.geometry()) else self.rect()
        p.drawPixmap(target,bg)
        if self.old_wall is not None:
            p.setOpacity(1.-self.wall_mix)
            p.drawPixmap(target,self.old_wall)
            p.setOpacity(1.)
        if self.glass_color is None:
            self.glass_color=self.tint()
        p.fillPath(path,self.glass_color)
        gloss=QLinearGradient(0,0,0,r.height())
        for a,b in [(0,54),(.045,27),(.35,7),(.82,2),(1,19)]:
            gloss.setColorAt(a,QColor(145,192,245,b))
        p.fillPath(path,gloss)
        sheen=QLinearGradient(0,0,r.width(),r.height()*.4)
        sheen.setColorAt(0,QColor(214,234,255,35))
        sheen.setColorAt(.42,QColor(180,202,255,0))
        sheen.setColorAt(1,QColor(100,153,255,14))
        p.fillPath(path,sheen)
        if hasattr(self,'side'):
            p.fillRect(0,0,self.side.width(),self.height(),QColor(255,255,255,52) if light else QColor(5,14,36,72))
            p.fillRect(self.side.width(),0,1,self.height(),QColor(155,190,245,65))
        p.setClipping(False)
        line=QLinearGradient(0,0,r.width(),r.height())
        for a,b in [(0,'#b8d3ed'),(.18,'#829ab9'),(.57,'#586f92'),(1,'#85bcdb')]:
            line.setColorAt(a,QColor(b))
        p.setPen(QPen(line,stroke))
        p.drawPath(path)
        p.end()
    def mouseDoubleClickEvent(self,event):
        if isinstance(self,Window) and event.button()==Qt.MouseButton.LeftButton and event.position().y()<60:
            self.maximize()
    def mousePressEvent(self,event):
        if not self.panel and event.button()==Qt.MouseButton.LeftButton:
            self.windowHandle().startSystemMove()
    def present(self):
        self.show()
        self.raise_()
        self.activateWindow()

class Sheet(QDialog):
    """Modal native sheet. No global grabs and no authentication handling."""
    def __init__(self,parent,title,description,action,destructive=False):
        super().__init__(parent,flag.Dialog|flag.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle(title)
        self.setAccessibleName(title)
        self.setFixedWidth(min(420,self.screen().availableGeometry().width()-24))
        self.radius=22
        content=box(self,m=22,g=14)
        head=box(h=True)
        image=QLabel()
        image.setPixmap(parent.windowIcon().pixmap(34,34))
        head.addWidget(image)
        head.addWidget(label(title,18,True),1)
        content.addLayout(head)
        body=label(description)
        body.setWordWrap(True)
        body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        content.addWidget(body)
        self.input=QLineEdit()
        self.input.setAccessibleName(description)
        self.input.setVisible(not destructive)
        content.addWidget(self.input)
        buttons=QDialogButtonBox()
        cancel=buttons.addButton(tr_text('Cancel'),QDialogButtonBox.ButtonRole.RejectRole)
        self.submit=buttons.addButton(action,QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        content.addWidget(buttons)
        if destructive:
            self.submit.setStyleSheet('QPushButton {background:#9c3144;color:white}')
            self.submit.setAutoDefault(False)
            cancel.setDefault(True)
            cancel.setFocus()
        else:
            self.submit.setDefault(True)
            self.submit.setEnabled(False)
            self.input.textChanged.connect(lambda name:self.submit.setEnabled(
                bool(name.strip()) and name not in ('.','..') and '/' not in name))
            self.input.setFocus()
    def paintEvent(self,event):
        Surface.paintEvent(self,event)
    def mousePressEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton:
            self.windowHandle().startSystemMove()

    @classmethod
    def file_name(cls,parent,old,create_file=False):
        dlg=cls(parent,tr_text('Rename') if old else (tr_text('New file') if create_file else tr_text('New folder')),tr_text('Name'),
                tr_text('Rename') if old else tr_text('Create'))
        if old:
            dlg.input.setText(old.name)
            dlg.input.selectAll()
        try:
            return dlg.input.text() if dlg.exec()==QDialog.DialogCode.Accepted else None
        finally:
            dlg.deleteLater()

    @classmethod
    def confirm_trash(cls,parent,path):
        dlg=cls(parent,tr_text('Move to Trash?'),str(path),tr_text('Move to Trash'),True)
        try:
            return dlg.exec()==QDialog.DialogCode.Accepted
        finally:
            dlg.deleteLater()

class WindowAction(QPushButton):
    """The whole cell is clickable, including the space around the disc."""
    def __init__(self,glyph,color,tip,action):
        super().__init__()
        self.glyph=glyph
        self.color=QColor(color)
        self.setFixedSize(30,32)
        self.setObjectName('windowAction')
        self.setAccessibleName(tip)
        self.setToolTip(tip)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clicked.connect(lambda checked=False:action())

    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(self.width()/2,self.height()/2)
        hot=self.underMouse() or self.hasFocus() or self.isDown()
        c=self.color if self.window().isActiveWindow() or hot else QColor('#97a6ba')
        if self.isDown():
            c=c.darker(120)
        p.setPen(QPen(c.darker(115),.8))
        p.setBrush(c)
        p.drawEllipse(QRectF(-8,-8,16,16))
        if self.hasFocus():
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(fg),1.5))
            p.drawEllipse(QRectF(-11,-11,22,22))
        p.end()

class Window(Surface):
    def __init__(self,title,icon):
        super().__init__(title)
        self.setWindowIcon(icon)
        self.setMinimumSize(620,460)
        row=box(self,True,0,0)
        self.side=QWidget()
        row.addWidget(self.side)
        self.nav=box(self.side,False,(14,10,14,12),5)
        top=box(h=True)
        logo=QLabel()
        logo.setPixmap(icon.pixmap(36,36))
        top.addWidget(logo)
        top.addWidget(label(title,18,True),1)
        controls=box(h=True,g=0)
        for glyph,color,tip,act in [('×','#ff766e',tr_text('Close'),self.close),
                                    ('−','#ffc657',tr_text('Minimize'),self.showMinimized),
                                    ('+','#50dc92',tr_text('Maximize'),self.maximize)]:
            button=WindowAction(glyph,color,tip,act)
            button.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            button.customContextMenuRequested.connect(lambda pos,b=button:self.window_menu(b.mapToGlobal(pos)))
            controls.addWidget(button)
        controls.addStretch()
        self.nav.addLayout(controls)
        self.nav.addLayout(top)
        self.body=box(m=(20,14,20,14),g=10)
        row.addLayout(self.body,1)
        self.head=box(h=True,g=3)
        self.body.addLayout(self.head)
        self.tools=box(h=True,g=4)
        self.head.addLayout(self.tools,1)
        self.grip=QSizeGrip(self)
        self.grip.resize(16,16)
        QShortcut(QKeySequence('Ctrl+W'),self,activated=self.close)
        self.fit()
    def fit(self):
        screen=QApplication.primaryScreen()
        s=screen.availableGeometry()
        # Some Wayland clients only receive the full output geometry.
        if s==screen.geometry() and os.getenv("XDG_CURRENT_DESKTOP","").startswith("KDE"):
            dock=pref.value('dockSize',40,type=int)+24
            if pref.value('dockBottom',True,type=bool):
                s=s.adjusted(0,34,0,-dock)
            else:
                s=s.adjusted(dock,34,0,0)
        self.resize(min(max(620,s.width()-40),1090),min(710,max(460,s.height()-28)))
        self.move(s.x()+(s.width()-self.width())//2,s.y()+(s.height()-self.height())//2)
    def window_menu(self,point):
        menu=QMenu(self)
        menu.aboutToHide.connect(menu.deleteLater)
        menu.addAction(tr_text('Minimize'),self.showMinimized)
        def full_screen():
            import session
            session.call("org.kde.kglobalaccel","/component/kwin","org.kde.kglobalaccel.Component","invokeShortcut","DriftLark Full Screen")
        menu.addAction(tr_text("Full Screen")+"   Meta+F",full_screen)
        menu.addAction(tr_text('Restore' if self.isMaximized() else 'Maximize'),self.maximize)
        menu.addSeparator()
        menu.addAction(tr_text('Close'),self.close)
        menu.popup(point)

    def maximize(self):
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()
    def resizeEvent(self,event):
        self.side.setFixedWidth(max(194,min(240,int(self.width()*.24))))
        compact=self.height()<550
        self.nav.setSpacing(2 if compact else 6)
        for b in self.side.findChildren(QPushButton,options=Qt.FindChildOption.FindDirectChildrenOnly):
            if b.objectName()=='windowAction':
                continue
            b.setFixedHeight(29 if compact else 37)
            b.setStyleSheet('text-align:left;padding:2px 4px;font-size:13px' if compact else 'text-align:left;padding:5px 5px')
        if hasattr(self,'query') and hasattr(self.query,'setMaximumWidth'):
            self.query.setMaximumWidth(144 if self.width()<780 else 185)
        self.grip.move(self.width()-22,self.height()-22)
        super().resizeEvent(event)
    def link(self,title,icon,action):
        b=btn('  '+title,action,title,icon)
        b.setStyleSheet('text-align:left;padding:7px 6px;')
        self.nav.addWidget(b)
        return b
