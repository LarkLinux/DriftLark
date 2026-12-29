"""Common native surfaces, controls and scalable artwork for Driftlark."""
from pathlib import Path
import functools, os, subprocess
from PyQt6.QtCore import QPropertyAnimation, QEasingCurve, Qt, QSettings, QSize, QRectF, QPoint, QTimer, QUrl
from PyQt6.QtGui import (QPainter,QPainterPath,QColor,QPen,QLinearGradient,QPixmap,
                         QIcon,QDesktopServices,QImage,QShortcut,QKeySequence)
from PyQt6.QtWidgets import (QDialog,QDialogButtonBox,QApplication,QWidget,QLabel,QPushButton,QToolButton,
    QHBoxLayout,QVBoxLayout,QGridLayout,QLineEdit,QScrollArea,QFrame,QSizePolicy,
    QSlider,QMessageBox,QCheckBox,QButtonGroup,QStackedWidget,QSizeGrip,QMenu)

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

def scroll(child):
    area=QScrollArea()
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

def update_style():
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
        QFrame#notice {background:rgba(TINT,23);border:1px solid rgba(TINT,44);border-radius:16px}
        QPushButton[chip="true"] {border-radius:17px;font-weight:600}
        QPushButton[chip="true"]:checked {background:FILL;border-color:ACC}
        QLineEdit {padding:7px 12px;background:rgba(TINT,28);border-radius:15px;border:1px solid rgba(TINT,80)}
        QScrollBar:vertical {width:7px}
        QScrollBar::handle:vertical {background:rgba(TINT,80);border-radius:3px;min-height:20px}
        QScrollBar::add-line,QScrollBar::sub-line{height:0;width:0}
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
    '''.replace('FG',fg).replace('TINT',tint).replace('ACC',accent).replace('FILL',fill.name(QColor.NameFormat.HexArgb)).replace('MENU','#e2efff' if light else '#0f213e'))
    backdrop.cache_clear()
    from art import symbol
    for button in QApplication.allWidgets():
        if isinstance(button,QPushButton) and (name:=button.property('symbol')):
            button.setIcon(symbol(name,light))
    for window in QApplication.topLevelWidgets():
        window.update()

@functools.lru_cache(1)
def backdrop(w,h,blur):
    # Store only a small texture for the blurred background, even on a 4K display.
    if blur:
        w,h=max(1,w//32),max(1,h//32)
    im=QPixmap(str(WALL)).scaled(w,h,Qt.AspectRatioMode.KeepAspectRatioByExpanding,mode)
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
        animate=playing and not pref.value('reduced',False,type=bool)
        if animate!=self.pulse.isActive():
            self.pulse.start() if animate else self.pulse.stop()
        state=(running,active,playing,bottom)
        if self.state!=state:
            self.state=state
            self.setAccessibleDescription('Воспроизведение' if playing else
                'Активно' if active else 'Запущено' if running else '')
            self.update()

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
        if not running and not playing:
            return
        p=QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        w,h=self.width(),self.height()
        if running:
            p.setBrush(QColor('#0b507f' if light else '#f2fbff'))
            x,y=(w/2,h-3) if bottom else (3,h/2)
            p.drawEllipse(QRectF(x-2,y-2,4,4))
        if playing:
            p.setBrush(QColor('#0b2340'))
            p.drawRoundedRect(QRectF(w-22,h-21,21,17),6,6)
            p.setBrush(QColor('#63ebff'))
            for n in range(4):
                height=(4,8,11,6,9,5)[(self.phase+n*2+n//2)%6]
                p.drawRoundedRect(QRectF(w-19+4*n,h-12-height/2,2.5,height),1,1)
        p.end()

    def animate(self,inside):
        self.zoom.stop()
        if pref.value('reduced',False,type=bool):
            self.setIconSize(self.rest)
            return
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
            flags|=flag.Tool|flag.WindowStaysOnTopHint
        super().__init__(None,flags)
        self.setWindowTitle(title)
        self.radius=radius
        self.panel=panel
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        # Keep the antialiased alpha fringe. A binary QRegion clips it to a staircase.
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
        bg=backdrop(screen.width(),screen.height(),pref.value('blur',True,type=bool))
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        if not screen.contains(self.geometry()):
            p.drawPixmap(self.rect(),bg)
        else:
            p.drawPixmap(screen.translated(-self.geometry().topLeft()),bg)
        t=max(0,min(100,pref.value('opacity',65,type=int)))
        c=QColor('#e9f4ff' if light else '#09132b')
        c.setAlpha(255-int(t*(.85 if light else 1.02)))
        p.fillPath(path,c)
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
        cancel=buttons.addButton('Отмена',QDialogButtonBox.ButtonRole.RejectRole)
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
        dlg=cls(parent,'Переименовать' if old else ('Новый файл' if create_file else 'Новая папка'),'Имя',
                'Переименовать' if old else 'Создать')
        if old:
            dlg.input.setText(old.name)
            dlg.input.selectAll()
        try:
            return dlg.input.text() if dlg.exec()==QDialog.DialogCode.Accepted else None
        finally:
            dlg.deleteLater()

    @classmethod
    def confirm_trash(cls,parent,path):
        dlg=cls(parent,'Переместить в корзину?',str(path),'В корзину',True)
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
        if hot:
            ink=QColor('#30212a')
            p.setPen(QPen(ink,1.6,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap))
            if self.glyph=='×':
                p.drawLine(-3,-3,3,3)
                p.drawLine(-3,3,3,-3)
            elif self.glyph=='−':
                p.drawLine(-4,0,4,0)
            else:
                if self.window().isMaximized() or self.window().geometry()==getattr(self.window(),'expandedRect',None):
                    p.rotate(90)
                for _ in range(2):
                    arrow=QPainterPath()
                    arrow.moveTo(-4,-4)
                    arrow.lineTo(2,-4)
                    arrow.lineTo(-4,2)
                    p.fillPath(arrow,ink)
                    p.rotate(180)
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
        for glyph,color,tip,act in [('×','#ff766e','Закрыть',self.close),
                                    ('−','#ffc657','Свернуть',self.showMinimized),
                                    ('+','#50dc92','Развернуть',self.maximize)]:
            button=WindowAction(glyph,color,tip,act)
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
        s=QApplication.primaryScreen().availableGeometry()
        bottom=pref.value('dockBottom',False,type=bool)
        self.resize(min(s.width()-110,1090),min(710,s.height()-(156 if bottom else 96)))
        self.move(s.x()+(s.width()-self.width()+(0 if bottom else 56))//2,s.y()+(s.height()-self.height()+(-18 if bottom else 38))//2)
    def maximize(self):
        if self.isMaximized():
            self.showNormal()
        elif getattr(self,'restoreRect',None) is not None and self.geometry()==self.expandedRect:
            self.setGeometry(self.restoreRect)
            self.restoreRect=None
        else:
            self.restoreRect=self.geometry()
            area=self.screen().availableGeometry()
            bottom=pref.value('dockBottom',False,type=bool)
            self.expandedRect=area.adjusted(12 if bottom else 88,66,-12,-90 if bottom else -12)
            if self.expandedRect.width()<self.minimumWidth() or self.expandedRect.height()<self.minimumHeight():
                self.restoreRect=None
                self.showMaximized()
            else:
                self.setGeometry(self.expandedRect)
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
