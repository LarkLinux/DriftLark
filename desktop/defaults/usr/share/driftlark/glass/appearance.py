"""DriftLark settings and device controls."""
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
        self.search=search
        self.sections={}
        self.navigation=QWidget()
        self.section_list=box(self.navigation,g=5)
        self.sidebar_scroll=scroll(self.navigation)
        self.nav.addWidget(self.sidebar_scroll,1)
        for key,caption,sym in [
            ('system','Система','computer'), ('display','Экран','computer'),
            ('network','Сеть','network-wireless'),
            ('bluetooth','Bluetooth','preferences-system-bluetooth'), ('audio','Звук','audio-volume-high'),
            ('appearance','Внешний вид','applications-graphics'), ('spaces','Рабочие столы','computer'),
            ('notifications','Уведомления','preferences-desktop-notification'),
            ('keyboard','Клавиатура','input-keyboard'), ('pointer','Мышь и тачпад','input-mouse'),
            ('power','Питание','battery'),
            ('lock','Блокировка','system-lock-screen'), ('defaults','Приложения','configure'),
            ('storage','Накопители','drive-harddisk'), ('time','Дата и время','document-open-recent'),
            ('users','Пользователь','user-home'), ('updates','Обновления','configure')]:
            b=btn('  '+caption,lambda k=key:self.open_section(k),caption,sym)
            b.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed)
            b.setFixedHeight(40)
            b.setStyleSheet('text-align:left;padding:4px 8px;')
            self.section_list.addWidget(b)
            self.sections[key]=b
            b.setCheckable(True)
            self.group.addButton(b)
            b.setChecked(key=='appearance')
        search.textChanged.connect(self.filter_sections)
        search.returnPressed.connect(self.open_first)
        self.no_match=label('Нет результатов')
        self.no_match.hide()
        self.section_list.addWidget(self.no_match)
        self.section_list.addStretch()
        inner=QWidget()
        self.stack=QStackedWidget()
        self.body.addWidget(self.stack,1)
        self.options=scroll(inner)
        self.stack.addWidget(self.options)
        v=self.form=box(inner,m=(0,6,10,12),g=16)
        self.flex_rows=[]
        v.addWidget(label('Тема',16,True))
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
            w.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed)
            w.setIcon(QIcon(pm))
            w.setText(text)
            w.setIconSize(QSize(174,100))
            w.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            w.setCheckable(True)
            w.setChecked(key==pref.value('theme','dark'))
            w.clicked.connect(lambda checked,k=key:self.change('theme',k))
            self.themes.addButton(w)
            themes.addWidget(w)
        def row(title,flex=False):
            r=box(h=True,g=12)
            v.addLayout(r)
            text=label(title,15)
            text.setWordWrap(True)
            text.setMinimumHeight(30)
            r.addWidget(text,1)
            if flex:
                self.flex_rows.append(r)
                controls=box(h=True,g=9)
                r.addLayout(controls)
                return controls
            return r
        tones=row('Цвет акцента',True)
        self.colors=QButtonGroup(self)
        for col in ['#21dcff','#3191ff','#9a70ff','#fc6b9c','#ff9545','#ffd957','#36db9a']:
            b=btn('',lambda c=col:self.change('accent',c),col)
            b.setFixedSize(29,29)
            b.setStyleSheet(f'QPushButton{{background:{col};border-radius:11px}} QPushButton:checked{{border:3px solid {style.fg}}}')
            b.setCheckable(True)
            b.setChecked(style.accent==col)
            self.colors.addButton(b)
            tones.addWidget(b)
        r=row('Прозрачность панелей',True)
        bar=QSlider(Qt.Orientation.Horizontal)
        bar.setMinimumWidth(152)
        bar.setAccessibleName('Прозрачность панелей')
        bar.setRange(0,100)
        bar.setValue(pref.value('opacity',65,type=int))
        value=label(str(bar.value())+' %')
        r.addWidget(bar,1)
        value.setMinimumWidth(value.fontMetrics().horizontalAdvance('100 %')+6)
        r.addWidget(value)
        bar.valueChanged.connect(lambda x:(value.setText(str(x)+' %'),self.change('opacity',x)))
        for key,name,default in [('blur','Размытие фона',True),('reduced','Уменьшить движение',False)]:
            row(name).addWidget(Switch(name,pref.value(key,default,type=bool),lambda val,k=key:self.change(k,val)))
        row('Док снизу').addWidget(Switch('Док снизу',pref.value('dockBottom',False,type=bool),
                                           lambda val:self.change('dockBottom',val)))
        v.addStretch()
        self.fit()
    def resizeEvent(self,event):
        super().resizeEvent(event)
        compact=self.width()<820
        short=self.height()<550
        self.form.setSpacing(9 if short else 16)
        self.section_list.setSpacing(3 if short else 5)
        for button in self.sections.values():
            button.setFixedHeight(34 if short else 40)
            space=self.side.width()-85
            caption=button.fontMetrics().elidedText(button.accessibleName(),Qt.TextElideMode.ElideRight,space)
            button.setText('  '+caption)
        pad=16 if compact else 30
        self.body.setContentsMargins(pad,18,pad,16)
        available=self.width()-self.side.width()-2*pad-18
        for row in self.flex_rows:
            row.setDirection(QVBoxLayout.Direction.TopToBottom if compact else QVBoxLayout.Direction.LeftToRight)
            row.setSpacing(5 if compact else 14)
        for button in self.colors.buttons():
            button.setFixedSize(28,28)
        width=max(72,min(190,(available-114)//3))
        for button in self.themes.buttons():
            button.setIconSize(QSize(width,round(width*.57)))
        self.nav.setSpacing(4 if short else 7)

    def filter_sections(self,text):
        aliases={
            'appearance':'dock док theme color glass фон колір тема панель',
            'audio':'volume microphone sound гучність микрофон громкость',
            'display':'brightness resolution яскравість яркость разрешение экран',
            'network':'wi-fi wifi ethernet інтернет мережа сеть',
            'notifications':'focus баннеры сповіщення не беспокоить',
            'power':'battery sleep батарея сон живлення',
            'keyboard':'keyboard layout раскладка мова клавіатура',
            'storage':'disk диск место диски',
            'lock':'password пароль блокування',
        }
        query=text.strip().casefold()
        for key,button in self.sections.items():
            words=' '.join((key,button.accessibleName(),aliases.get(key,'')))
            button.setVisible(query in words.casefold())

        self.no_match.setVisible(all(b.isHidden() for b in self.sections.values()))

    def open_first(self):
        for key,button in self.sections.items():
            if not button.isHidden():
                self.open_section(key)
                break

    def open_section(self,key):
        import platform,shutil
        self.search.clear()
        self.sections[key].setChecked(True)
        self.sidebar_scroll.ensureWidgetVisible(self.sections[key],0,4)
        self.heading.setText(self.sections[key].accessibleName())
        if self.stack.count()>1:
            old=self.stack.widget(1)
            self.stack.removeWidget(old)
            old.deleteLater()
        if key=='appearance':
            self.stack.setCurrentIndex(0)
            return
        content=QWidget()
        page=scroll(content)
        self.stack.addWidget(page)
        self.stack.setCurrentWidget(page)
        v=box(content,m=(0,18,10,8),g=15)
        def action(title,fn):
            button=btn(title,fn)
            button.setProperty('chip',True)
            button.setMinimumHeight(38)
            v.addWidget(button)
        def info(text):
            w=label(text,15)
            w.setTextFormat(Qt.TextFormat.PlainText)
            w.setWordWrap(True)
            v.addWidget(w)
            return w
        if key=='system':
            info('Driftlark Linux')
            info(platform.node()+'   ·   '+platform.machine())
            info('Linux '+platform.release())
            info('Процессоры: '+str(os.cpu_count()))
            info('Свободно на диске: %.1f ГБ'%(shutil.disk_usage('/').free/2**30))
        from devices import DevicePage
        DevicePage(content,v,info,action).build(key)
        if key=='notifications' and not self.desktop:
            info('Уведомления доступны в запущенном сеансе DriftLark.')
        if key=='notifications' and self.desktop:
            for setting,caption in [('focus','Не беспокоить'),('banners','Баннеры DriftLark'),
                                    ('previewBody','Показывать текст в баннерах')]:
                line=box(h=True)
                line.addWidget(label(caption,14),1)
                change=self.desktop.inbox.focus if setting=='focus' else lambda value,k=setting:self.change(k,value)
                switch=Switch(caption,pref.value(setting,setting!='focus',type=bool),change)
                if setting=='focus':
                    self.focus_switch=switch
                line.addWidget(switch)
                v.addLayout(line)
            action('Отправить пробное уведомление',self.desktop.inbox.test_delivery)
            action('Открыть уведомления',lambda:self.desktop.fly('notices'))
        if key=='keyboard':
            info('Сочетания клавиш DriftLark')
            for keys,description in [('Ctrl+F','Поиск'),('Ctrl+W','Закрыть окно'),
                                     ('Ctrl+L','Путь к папке'),('Ctrl+Shift+N','Создать папку'),
                                     ('Ctrl+N','Создать файл'),('Ctrl+H','Скрытые файлы'),('Alt+↑','На уровень выше')]:
                info(keys+'    ·    '+description)
        if key=='spaces':
            import session
            ids,active=session.workspaces()
            if not ids:
                info('Управление рабочими столами недоступно в этом сеансе.')
            for number,uid in enumerate(ids,1):
                action(('✓  ' if uid==active else '')+'Рабочий стол '+str(number),
                       lambda target=uid:session.set_space(target))
            if ids and len(ids)<4:
                action('Добавить рабочий стол',lambda:session.add_space(len(ids)))
            action('Обновить список',lambda:self.open_section('spaces'))
        if key=='power':
            import session
            info('Питание от батареи' if any(Path('/sys/class/power_supply').glob('BAT*')) else 'Питание от сети')
            action('Завершение сеанса',session.power)
        v.setAlignment(align.AlignTop)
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
