"""Local shell personalization, with native KDE modules for device settings."""
from style import *
from art import icon
import style

class Switch(QCheckBox):
    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        y=(self.height()-22)//2
        p.setPen(QPen(QColor(style.accent if self.hasFocus() else '#90a4bb'),1))
        p.setBrush(QColor(style.accent if self.isChecked() else '#54617b'))
        p.drawRoundedRect(2,y+1,39,20,10,10)
        p.setBrush(QColor('white'))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(23 if self.isChecked() else 4,y+3,16,16)
        p.end()
    def hitButton(self,pos):
        return self.rect().contains(pos)
    def __init__(self,text,active,fn):
        super().__init__()
        self.setAccessibleName(text)
        self.setFixedSize(44,28)
        self.setChecked(active)
        self.toggled.connect(fn)

class Settings(Window):
    def __init__(self,desktop=None):
        self.desktop=desktop
        super().__init__('Настройки',icon('settings'))
        self.heading=label('Внешний вид',22,True)
        self.tools.addWidget(self.heading)
        search=QLineEdit()
        search.setPlaceholderText('Поиск')
        search.setClearButtonEnabled(True)
        QShortcut(QKeySequence('Ctrl+F'),self,activated=search.setFocus)
        self.nav.addWidget(search)
        self.group=QButtonGroup(self)
        links=[]
        for caption,sym,item in [('Система','computer','kcm_about-distro'),('Сеть','network-wireless','kcm_networkmanagement'),('Bluetooth','preferences-system-bluetooth','kcm_bluetooth'),('Звук','audio-volume-high','kcm_pulseaudio'),('Внешний вид','applications-graphics',''),('Уведомления','preferences-desktop-notification','kcm_notifications'),('Клавиатура','input-keyboard','kcm_keyboard'),('Питание','battery','kcm_powerdevilprofilesconfig')]:
            b=self.link(caption,sym,lambda k=item,n=caption:self.page(k,n))
            links.append(b)
            b.setCheckable(True)
            self.group.addButton(b)
            if not item:
                b.setChecked(True)
        search.textChanged.connect(lambda t:[b.setVisible(t.casefold() in b.text().casefold()) for b in links])
        self.nav.addStretch()
        self.link('Все настройки','configure',lambda:spawn('systemsettings'))
        inner=QWidget()
        self.stack=QStackedWidget()
        self.body.addWidget(self.stack,1)
        self.stack.addWidget(scroll(inner))
        v=box(inner,m=(0,8,8,4),g=12)
        v.addWidget(label('Оформление',17,True))
        themes=box(h=True)
        v.addLayout(themes)
        self.themes=QButtonGroup(self)
        for key,text in [('light','Светлое'),('dark','Тёмное'),('auto','Авто')]:
            pm=QPixmap(180,104)
            pm.fill(Qt.GlobalColor.transparent)
            painter=QPainter(pm)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            clip=QPainterPath()
            clip.addRoundedRect(QRectF(pm.rect()),10,10)
            painter.setClipPath(clip)
            painter.drawPixmap(pm.rect(),QPixmap(str(WALL)))
            for i in range(2):
                day=key=='light' or key=='auto' and not i
                x,y=22+45*i,14+13*i
                painter.setPen(QPen(QColor(195,226,255,152),1))
                painter.setBrush(QColor('#efedf6ff' if day else '#ed192b4c'))
                painter.drawRoundedRect(x,y,92,63,8,8)
                painter.setPen(Qt.PenStyle.NoPen)
                for j,col in enumerate(('#ff766e','#ffc657','#50dc92')):
                    painter.setBrush(QColor(col))
                    painter.drawEllipse(x+7+j*6,y+6,4,4)
                for j in range(4):
                    painter.setBrush(QColor('#2cb3f7' if not j else '#809bbe'))
                    painter.drawRoundedRect(x+7,y+18+j*10,21,4,2,2)
                painter.drawPixmap(x+36,y+12,46,46,icon('files').pixmap(46,46))
            painter.end()
            w=QToolButton()
            w.setIcon(QIcon(pm))
            w.setText(text)
            w.setIconSize(QSize(174,100))
            w.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            w.setCheckable(True)
            w.setChecked(key==pref.value('theme','dark'))
            w.clicked.connect(lambda checked,k=key:self.change('theme',k))
            self.themes.addButton(w)
            themes.addWidget(w)
        def row(title):
            r=box(h=True,g=5)
            v.addLayout(r)
            text=label(title,15)
            text.setMinimumHeight(36)
            r.addWidget(text,1)
            return r
        tones=row('Цвет акцента')
        self.colors=QButtonGroup(self)
        for col in ['#21dcff','#3191ff','#9a70ff','#fc6b9c','#ff9545','#ffd957','#36db9a']:
            b=btn('',lambda c=col:self.change('accent',c),col)
            b.setFixedSize(29,29)
            b.setStyleSheet(f'QPushButton{{background:{col};border-radius:11px}} QPushButton:checked{{border:3px solid {style.fg}}}')
            b.setCheckable(True)
            b.setChecked(style.accent==col)
            self.colors.addButton(b)
            tones.addWidget(b)
        r=row('Прозрачность панелей')
        bar=QSlider(Qt.Orientation.Horizontal)
        bar.setAccessibleName('Прозрачность панелей')
        bar.setRange(0,100)
        bar.setValue(pref.value('opacity',65,type=int))
        value=label(str(bar.value())+' %')
        r.addWidget(bar,1)
        r.addWidget(value)
        bar.valueChanged.connect(lambda x:(value.setText(str(x)+' %'),self.change('opacity',x)))
        for key,name,default in [('blur','Размытие фона',True),('reduced','Уменьшить движение',False)]:
            row(name).addWidget(Switch(name,pref.value(key,default,type=bool),lambda val,k=key:self.change(k,val)))
        row('Док снизу').addWidget(Switch('Док снизу',pref.value('dockBottom',False,type=bool),
                                           lambda val:self.change('dockBottom',val)))
        v.addStretch()
        self.fit()
    def page(self,key,name):
        import platform,shutil
        from center import run
        self.heading.setText(name)
        if self.stack.count()>1:
            old=self.stack.widget(1)
            self.stack.removeWidget(old)
            old.deleteLater()
        if not key:
            return
        content=QWidget()
        self.stack.addWidget(content)
        self.stack.setCurrentWidget(content)
        v=box(content,m=(0,18,10,8),g=15)
        def action(title,fn):
            button=btn(title,fn)
            button.setProperty('chip',True)
            v.addWidget(button)
        def info(text):
            w=label(text,15)
            w.setWordWrap(True)
            v.addWidget(w)
            return w
        if name=='Система':
            info('Driftlark Linux')
            info(platform.node()+'   ·   '+platform.machine())
            info('Linux '+platform.release())
            info('Процессоры: '+str(os.cpu_count()))
            info('Свободно на диске: %.1f ГБ'%(shutil.disk_usage('/').free/2**30))
        if name=='Сеть':
            state=info('Подключения')
            run(content,['nmcli','-t','-f','NAME,DEVICE','connection','show','--active'],lambda s:state.setText(s or 'Нет активных подключений'))
            for mode,title in [('on','Включить Wi-Fi'),('off','Отключить Wi-Fi')]:
                action(title,lambda m=mode:spawn('nmcli','radio','wifi',m))
        if name=='Bluetooth':
            if any(Path('/sys/class/bluetooth').glob('hci*')):
                for mode,title in [('on','Включить Bluetooth'),('off','Отключить Bluetooth')]:
                    action(title,lambda m=mode:spawn('bluetoothctl','power',m))
            else:
                info('Адаптер Bluetooth не найден')
        if name=='Звук':
            info('Громкость')
            bar=QSlider(Qt.Orientation.Horizontal)
            bar.setRange(0,100)
            v.addWidget(bar)
            import re
            run(content,['pactl','get-sink-volume','@DEFAULT_SINK@'],lambda s:bar.setValue(int(re.search(r'(\d+)%',s)[1])) if '%' in s else None)
            bar.sliderReleased.connect(lambda:spawn('pactl','set-sink-volume','@DEFAULT_SINK@',str(bar.value())+'%'))
            action('Включить или выключить звук',lambda:spawn('pactl','set-sink-mute','@DEFAULT_SINK@','toggle'))
        if name=='Уведомления' and self.desktop:
            info('Не беспокоить')
            v.addWidget(Switch(name,pref.value('focus',False,type=bool),self.desktop.inbox.focus))
            action('Открыть уведомления',lambda:self.desktop.fly('notices'))
        if name=='Клавиатура':
            info('Текущая раскладка')
            current=info('—')
            run(content,['setxkbmap','-query'],lambda s:current.setText(s))
            action('Сочетания клавиш',lambda:spawn('systemsettings','kcm_keys'))
        if name=='Питание':
            import session
            info('Питание от батареи' if any(Path('/sys/class/power_supply').glob('BAT*')) else 'Питание от сети')
            action('Завершение сеанса',session.power)
        v.addStretch()
        action('Дополнительные настройки  ↗',lambda:spawn('systemsettings',key))
    def fit(self):
        super().fit()
        self.resize(min(self.width(),980),min(self.height(),584))
        s=QApplication.primaryScreen().availableGeometry()
        bottom=pref.value('dockBottom',False,type=bool)
        self.move(s.x()+(s.width()-self.width()+(0 if bottom else 62))//2,
                  s.y()+(s.height()-self.height()+(-18 if bottom else 38))//2)
    def change(self,key,value):
        pref.setValue(key,value)
        if key=='dockBottom' and self.desktop:
            self.desktop.layout()
        elif key in ('opacity','blur','reduced'):
            for window in QApplication.topLevelWidgets():
                window.update()
        else:
            update_style()
        pref.sync()
