"""Common native surfaces, controls and scalable artwork for Driftlark."""
from pathlib import Path
import functools, os, subprocess
from PyQt6.QtCore import Qt, QSettings, QSize, QRectF, QPoint, QTimer, QUrl
from PyQt6.QtGui import (QPainter,QPainterPath,QColor,QPen,QLinearGradient,QPixmap,
                         QIcon,QRegion,QDesktopServices,QImage,QShortcut,QKeySequence)
from PyQt6.QtWidgets import (QApplication,QWidget,QLabel,QPushButton,QToolButton,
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
        w.setIcon(ico if isinstance(ico,QIcon) else QIcon.fromTheme(ico))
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
        QLineEdit {padding:7px 12px;background:rgba(TINT,28);border-radius:15px;border:1px solid rgba(TINT,80)}
        QScrollBar:vertical {width:7px}
        QScrollBar::handle:vertical {background:rgba(TINT,80);border-radius:3px;min-height:20px}
        QScrollBar::add-line,QScrollBar::sub-line{height:0;width:0}
        QSlider::groove:horizontal {background:rgba(TINT,70);height:7px;border-radius:3px}
        QSlider::sub-page:horizontal {background:ACC;border-radius:3px}
        QSlider::handle:horizontal {background:white;width:16px;border-radius:8px;margin:-5px 0}
        QCheckBox::indicator {width:38px;height:19px;border-radius:10px;background:rgba(TINT,75);border:1px solid rgba(TINT,120)}
        QCheckBox::indicator:checked {background:ACC}
        QMenu,QMessageBox,QInputDialog{background:MENU}
        QMenu::item{padding:7px 18px}
        QMenu::item:selected{background:FILL}
        QToolTip{background:MENU;color:FG}
    '''.replace('FG',fg).replace('TINT',tint).replace('ACC',accent).replace('FILL',fill.name(QColor.NameFormat.HexArgb)).replace('MENU','#e2efff' if light else '#0f213e'))
    backdrop.cache_clear()
    for window in QApplication.topLevelWidgets():
        window.update()

@functools.lru_cache(4)
def backdrop(w,h,blur):
    im=QPixmap(str(WALL)).scaled(w,h,Qt.AspectRatioMode.KeepAspectRatioByExpanding,mode)
    im=im.copy((im.width()-w)//2,(im.height()-h)//2,w,h)
    if blur:
        im=im.scaled(max(1,w//32),max(1,h//32),Qt.AspectRatioMode.IgnoreAspectRatio,mode).scaled(w,h,Qt.AspectRatioMode.IgnoreAspectRatio,mode)
    return im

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
    def resizeEvent(self,event):
        path=QPainterPath()
        path.addRoundedRect(QRectF(self.rect()),self.radius,self.radius)
        self.setMask(QRegion(path.toFillPolygon().toPolygon()))
        super().resizeEvent(event)
    def moveEvent(self,event):
        self.update()
    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r=QRectF(self.rect()).adjusted(.8,.8,-.8,-.8)
        path=QPainterPath()
        path.addRoundedRect(r,self.radius,self.radius)
        p.setClipPath(path)
        screen=self.screen().geometry()
        bg=backdrop(screen.width(),screen.height(),pref.value('blur',True,type=bool))
        p.drawPixmap(screen.topLeft()-self.geometry().topLeft(),bg)
        t=pref.value('opacity',65,type=int)
        c=QColor('#e9f4ff' if light else '#09132b')
        c.setAlpha(247-int(t*(.7 if light else 1.1)))
        p.fillPath(path,c)
        gloss=QLinearGradient(0,0,0,r.height())
        for a,b in [(0,48),(.09,19),(.6,6),(1,26)]:
            gloss.setColorAt(a,QColor(145,192,245,b))
        p.fillPath(path,gloss)
        if hasattr(self,'side'):
            p.fillRect(0,0,self.side.width(),self.height(),QColor(149,195,255,26))
            p.fillRect(self.side.width(),0,1,self.height(),QColor(155,190,245,65))
        p.setClipping(False)
        line=QLinearGradient(0,0,r.width(),r.height())
        for a,b in [(0,'#fde0bc'),(.09,'#718ba8'),(.55,'#30415d'),(1,'#76c7ec')]:
            line.setColorAt(a,QColor(b))
        p.setPen(QPen(line,1.2))
        p.drawPath(path)
        p.end()
    def mousePressEvent(self,event):
        if not self.panel and event.button()==Qt.MouseButton.LeftButton:
            self.windowHandle().startSystemMove()
    def present(self):
        self.show()
        self.raise_()
        self.activateWindow()

class Window(Surface):
    def __init__(self,title,icon):
        super().__init__(title)
        self.setWindowIcon(icon)
        self.setMinimumSize(620,460)
        row=box(self,True,0,0)
        self.side=QWidget()
        row.addWidget(self.side)
        self.nav=box(self.side,False,(14,18,14,16),6)
        top=box(h=True)
        logo=QLabel()
        logo.setPixmap(icon.pixmap(36,36))
        top.addWidget(logo)
        top.addWidget(label(title,18,True),1)
        self.nav.addLayout(top)
        self.body=box(m=(20,14,20,14),g=10)
        row.addLayout(self.body,1)
        self.head=box(h=True,g=3)
        self.body.addLayout(self.head)
        self.tools=box(h=True,g=4)
        self.head.addLayout(self.tools,1)
        for glyph,tip,act in [('−','Свернуть',self.showMinimized),('□','Развернуть',self.maximize),('×','Закрыть',self.close)]:
            w=btn(glyph,act,tip)
            w.setFixedSize(32,34)
            w.setStyleSheet('font-size:18px;padding:0')
            self.head.addWidget(w)
        self.grip=QSizeGrip(self)
        self.grip.resize(16,16)
        QShortcut(QKeySequence('Ctrl+W'),self,activated=self.close)
        self.fit()
    def fit(self):
        s=QApplication.primaryScreen().availableGeometry()
        self.resize(min(s.width()-110,1090),min(710,s.height()-96))
        self.move(s.x()+(s.width()-self.width()+56)//2,s.y()+(s.height()-self.height()+38)//2)
    def maximize(self):
        self.showNormal() if self.isMaximized() else self.showMaximized()
    def resizeEvent(self,event):
        self.side.setFixedWidth(max(194,min(240,int(self.width()*.24))))
        compact=self.height()<550
        self.nav.setSpacing(2 if compact else 6)
        for b in self.side.findChildren(QPushButton):
            b.setFixedHeight(31 if compact else 38)
            b.setStyleSheet('text-align:left;padding:2px 4px;font-size:13px' if compact else 'text-align:left;padding:5px 5px')
        if hasattr(self,'themes'):
            width=max(78,min(174,(self.width()-self.side.width()-144)//3))
            for card in self.themes.buttons():
                card.setIconSize(QSize(width,int(width*.57)))
        if hasattr(self,'colors'):
            for swatch in self.colors.buttons():
                d=23 if self.width()<750 else 29
                swatch.setFixedSize(d,d)
        if hasattr(self,'query') and hasattr(self.query,'setMaximumWidth'):
            self.query.setMaximumWidth(144 if self.width()<780 else 185)
        self.grip.move(self.width()-22,self.height()-22)
        super().resizeEvent(event)
    def link(self,title,icon,action):
        b=btn('  '+title,action,title,icon)
        b.setStyleSheet('text-align:left;padding:7px 6px;')
        self.nav.addWidget(b)
        return b
