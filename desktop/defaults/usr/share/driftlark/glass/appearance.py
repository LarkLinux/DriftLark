"""DriftLark settings and device controls."""
from larklocale import tr_text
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
        p.drawEllipse(round(4+19*self.position),y+3,16,16)
        p.end()
    def hitButton(self,pos):
        return self.rect().contains(pos)
    def __init__(self,text,active,fn):
        super().__init__()
        self.setAccessibleName(text)
        self.setFixedSize(44,28)
        self.setChecked(active)
        self.position=float(active)
        self.toggled.connect(lambda on:motion.tween(self,'toggle',self.position,float(on),self.slide,'toggle'))
        self.toggled.connect(fn)

    def slide(self,position):
        self.position=position
        self.update()

class Settings(Window):
    def __init__(self,desktop=None):
        self.desktop=desktop
        super().__init__(tr_text('Settings'),icon('settings'))
        self.history=[]
        self.current_page='appearance'
        self.back=btn('',self.go_back,tr_text('Back  Alt+←'),'back',19)
        self.back.setFixedSize(34,34)
        self.back.setEnabled(False)
        self.tools.addWidget(self.back)
        QShortcut(QKeySequence('Alt+Left'),self,activated=self.go_back)
        self.heading=label(tr_text('Appearance'),21,True)
        self.heading.setWordWrap(True)
        self.tools.addWidget(self.heading,1)
        search=QLineEdit()
        search.setPlaceholderText(tr_text('Find a setting'))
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
        self.groups={}
        self.group_titles={}
        group_names={'system':tr_text('Device'),'network':tr_text('Connections'),'appearance':tr_text('Personalization'),
                     'keyboard':tr_text('Input'),'lock':tr_text('Account'),'defaults':tr_text('Apps and data')}
        for key,caption,sym in [
            ('system',tr_text('System'),'processor'), ('display',tr_text('Display'),'computer'),
            ('audio',tr_text('Sound'),'audio-volume-high'), ('power',tr_text('Power'),'battery'),
            ('network',tr_text('Network'),'network-wireless'),('bluetooth','Bluetooth','preferences-system-bluetooth'),
            ('appearance',tr_text('Appearance'),'applications-graphics'),('spaces',tr_text('Desktops'),'workspaces'),
            ('notifications',tr_text('Notifications'),'preferences-desktop-notification'),
            ('keyboard',tr_text('Keyboard'),'input-keyboard'), ('pointer',tr_text('Mouse and touchpad'),'input-mouse'),
            ('lock',tr_text('Lock screen'),'system-lock-screen'), ('users',tr_text('User'),'user-home'),
            ('defaults',tr_text('Apps'),'configure'), ('storage',tr_text('Storage'),'drive-harddisk'),
            ('time',tr_text('Date and time'),'document-open-recent'),('updates',tr_text('Updates'),'configure')]:
            if key in group_names:
                group=key
                title=label(group_names[key],12,True)
                title.setContentsMargins(6,9,0,2)
                title.setWordWrap(True)
                title.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
                self.section_list.addWidget(title)
                self.group_titles[group]=title
                self.groups[group]=[]
            self.groups[group].append(key)
            b=btn('  '+caption,lambda k=key:self.open_section(k),caption,sym)
            b.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed)
            b.setFixedHeight(40)
            b.setObjectName('settingsSection')
            self.section_list.addWidget(b)
            self.sections[key]=b
            b.setCheckable(True)
            self.group.addButton(b)
            b.setChecked(key=='appearance')
        search.textChanged.connect(self.filter_sections)
        search.returnPressed.connect(self.open_first)
        self.no_match=label(tr_text('No results'))
        self.no_match.hide()
        self.section_list.addWidget(self.no_match)
        self.section_list.addStretch()
        inner=QWidget()
        self.stack=QStackedWidget()
        self.stack.currentChanged.connect(self.transition)
        self.body.addWidget(self.stack,1)
        self.options=scroll(inner)
        self.stack.addWidget(self.options)
        v=self.form=box(inner,m=(0,6,10,12),g=16)
        self.flex_rows=[]
        v.addWidget(label(tr_text('Theme'),16,True))
        themes=box(h=True)
        v.addLayout(themes)
        self.themes=QButtonGroup(self)
        for key,text in [('light',tr_text('Light')),('dark',tr_text('Dark')),('auto',tr_text('Automatic'))]:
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
            w.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed)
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
            frame=QFrame()
            frame.setObjectName('settingRow')
            v.addWidget(frame)
            r=box(frame,True,(13,8,13,8),12)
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
        tones=row(tr_text('Accent color'),True)
        self.colors=QButtonGroup(self)
        for col in ['#21dcff','#3191ff','#9a70ff','#fc6b9c','#ff9545','#ffd957','#36db9a']:
            b=btn('',lambda c=col:self.change('accent',c),col)
            b.setFixedSize(29,29)
            b.setStyleSheet(f'QPushButton{{background:{col};border-radius:11px}} QPushButton:checked{{border:3px solid {style.fg}}}')
            b.setCheckable(True)
            b.setChecked(style.accent==col)
            self.colors.addButton(b)
            tones.addWidget(b)
        r=row(tr_text('Panel opacity'),True)
        bar=QSlider(Qt.Orientation.Horizontal)
        bar.setMinimumWidth(152)
        bar.setAccessibleName(tr_text('Panel opacity'))
        bar.setRange(0,100)
        bar.setValue(pref.value('opacity',65,type=int))
        value=label(str(bar.value())+' %')
        r.addWidget(bar,1)
        value.setMinimumWidth(value.fontMetrics().horizontalAdvance('100 %')+6)
        r.addWidget(value)
        bar.valueChanged.connect(lambda x:(value.setText(str(x)+' %'),self.change('opacity',x)))
        for key,name,default in [('blur',tr_text('Background blur'),True),('reduced',tr_text('Reduce motion'),False)]:
            row(name).addWidget(Switch(name,pref.value(key,default,type=bool),lambda val,k=key:self.change(k,val)))
        for key,name,default in [('animations','Animations',True),('magnify','Dock magnification',True),
                                 ('autoDock','Hide dock automatically',False),('effects','Window effects',True)]:
            row(tr_text(name)).addWidget(Switch(tr_text(name),pref.value(key,default,type=bool),
                                                lambda val,k=key:self.change(k,val)))
        for key,title,options in [('profile','Motion profile',['Performance','Balanced','Enhanced']),
                                  ('minimize','Minimize effect',['Genie','Magic Lamp','Scale','Off'])]:
            choice=Dropdown()
            choice.setAccessibleName(tr_text(title))
            for option in options:
                choice.addItem(tr_text(option),option)
            choice.setCurrentIndex(max(0,choice.findData(pref.value(key,'Balanced' if key=='profile' else 'Genie'))))
            choice.activated.connect(lambda idx,k=key,b=choice:self.change(k,b.itemData(idx)))
            row(tr_text(title),True).addWidget(choice)
        speed=QSlider(Qt.Orientation.Horizontal)
        speed.setAccessibleName(tr_text('Animation speed'))
        speed.setRange(50,200)
        speed.setTracking(False)
        speed.setValue(pref.value('speed',100,type=int))
        rate=row(tr_text('Animation speed'),True)
        rate.addWidget(speed,1)
        percent=label(str(speed.value())+' %')
        rate.addWidget(percent)
        speed.valueChanged.connect(lambda x:(percent.setText(str(x)+' %'),self.change('speed',x)))
        row(tr_text('Dock at bottom')).addWidget(Switch(tr_text('Dock at bottom'),pref.value('dockBottom',True,type=bool),
                                           lambda val:self.change('dockBottom',val)))
        wallpaper=row(tr_text('Wallpaper'),True)
        wallpaper.addWidget(btn(tr_text('Choose image'),self.select_wallpaper))
        wallpaper.addWidget(btn(tr_text('Restore'),lambda:self.wallpaper(WALL)))
        sizes=row(tr_text('Dock size'),True)
        size=QSlider(Qt.Orientation.Horizontal)
        size.setAccessibleName(tr_text('Dock size'))
        size.setRange(32,56)
        size.setValue(pref.value('dockSize',40,type=int))
        size.setTracking(False)
        sizes.addWidget(size)
        size.valueChanged.connect(lambda value:self.change('dockSize',value))
        v.addStretch()
        self.fit()
        QTimer.singleShot(0,lambda:self.sidebar_scroll.ensureWidgetVisible(self.sections[self.current_page],0,8))
    def resizeEvent(self,event):
        super().resizeEvent(event)
        compact=self.width()<820
        short=self.height()<550
        self.form.setSpacing(6 if short else 8)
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

    def select_wallpaper(self):
        from PyQt6.QtWidgets import QFileDialog
        path,_=QFileDialog.getOpenFileName(self,tr_text('Wallpaper'),str(Path.home()),'PNG, JPEG, WebP (*.png *.jpg *.jpeg *.webp)')
        if path:
            self.wallpaper(Path(path))

    def wallpaper(self,path):
        from devices import command
        def failure(message):
            QMessageBox.warning(self,tr_text('Wallpaper'),message)
        def applied(_):
            for window in QApplication.topLevelWidgets():
                if isinstance(window,Surface) and window.isVisible():
                    screen=window.screen().geometry()
                    window.wallpaper_transition(backdrop(screen.width(),screen.height(),
                        pref.value('blur',True,type=bool) and pref.value('profile')!='Performance'))
            pref.setValue('wallpaper',str(path))
            pref.sync()
            backdrop.cache_clear()
            for window in QApplication.topLevelWidgets():
                window.update()
        command(self,['plasma-apply-wallpaperimage',str(path)],applied,failure)

    def transition(self,index):
        if index<0 or not self.isVisible() or pref.value('reduced',False,type=bool):
            return
        motion.reveal(self.stack.currentWidget())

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
            visible=query in words.casefold()
            entering=visible and button.isHidden()
            button.setVisible(visible)
            if entering:
                motion.reveal(button)

        for group,keys in self.groups.items():
            self.group_titles[group].setVisible(any(not self.sections[k].isHidden() for k in keys))
        empty=all(b.isHidden() for b in self.sections.values())
        entering=empty and self.no_match.isHidden()
        self.no_match.setVisible(empty)
        if entering:
            motion.reveal(self.no_match)

    def open_first(self):
        for key,button in self.sections.items():
            if not button.isHidden():
                self.open_section(key)
                break

    def go_back(self):
        if self.history:
            self.open_section(self.history.pop(),False)

    def open_section(self,key,remember=True):
        if key not in self.sections:
            return
        if remember and self.current_page!=key:
            self.history=(self.history+[self.current_page])[-32:]
        self.current_page=key
        self.back.setEnabled(bool(self.history))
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
        v=box(content,m=(0,4,10,8),g=8)
        if key in ('system','display','power','audio','storage'):
            group='system'
        else:
            group=next(g for g,keys in self.groups.items() if key in keys)
        trail=label(self.group_titles[group].text()+'   /   '+self.heading.text(),13)
        trail.setWordWrap(True)
        v.addWidget(trail)
        def action(title,fn,symbol=None):
            button=btn(title,fn,ico=symbol)
            button.setObjectName('settingsAction')
            button.setToolTip(title)
            button.setAccessibleName(title)
            button.setMinimumHeight(44)
            button.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed)
            v.addWidget(button)
        def info(text):
            w=label(text,14)
            w.setObjectName("settingsInfo")
            w.setTextFormat(Qt.TextFormat.PlainText)
            w.setWordWrap(True)
            v.addWidget(w)
            return w
        if key=='system':
            import socket
            identity=QFrame()
            identity.setObjectName('settingRow')
            line=box(identity,True,(14,14,14,14),12)
            logo=QLabel()
            logo.setPixmap(QIcon('/usr/share/pixmaps/driftlark.png').pixmap(42,42))
            line.addWidget(logo)
            caption=label('DriftLark Linux\n'+socket.gethostname(),16,True)
            caption.setWordWrap(True)
            line.addWidget(caption,1)
            v.addWidget(identity)
            for dest in ('display','audio','power','storage'):
                section=self.sections[dest]
                action('  '+section.accessibleName()+'   ›',lambda k=dest:self.open_section(k),section.property('symbol'))
            v.addWidget(label(tr_text('Device information'),16,True))
            group=QFrame()
            group.setObjectName('settingRow')
            stats=box(group,m=14,g=9)
            disks = live_disks()
            storage = ((tr_text('Disk capacity'), '\n'.join(disks) or tr_text('No writable disks'))
                       if disks is not None else (tr_text('Free disk space'),tr_text('%.1f GB')%(shutil.disk_usage('/').free/2**30)))
            for name,value in [(tr_text('Architecture'),platform.machine()),(tr_text('Linux kernel'),platform.release()),
                               (tr_text('Logical processors'),str(os.cpu_count())),
                               storage]:
                line=box(h=True)
                for text in (name,value):
                    part=label(text,14)
                    part.setWordWrap(True)
                    line.addWidget(part,1)
                stats.addLayout(line)
            v.addWidget(group)
        from devices import DevicePage
        DevicePage(content,v,info,action).build(key)
        if key=='time':
            title=tr_text('24-hour clock')
            line=box(h=True)
            line.addWidget(label(title),1)
            line.addWidget(Switch(title,pref.value('clock24',True,type=bool),lambda value:self.change('clock24',value)))
            v.addLayout(line)
        if key=='notifications' and not self.desktop:
            info(tr_text('Notifications require an active DriftLark session.'))
        if key=='notifications' and self.desktop:
            for setting,caption in [('focus',tr_text('Do not disturb')),('banners',tr_text('DriftLark banners')),
                                    ('previewBody',tr_text('Show message previews'))]:
                line=box(h=True)
                line.addWidget(label(caption,14),1)
                change=self.desktop.inbox.focus if setting=='focus' else lambda value,k=setting:self.change(k,value)
                switch=Switch(caption,pref.value(setting,setting!='focus',type=bool),change)
                if setting=='focus':
                    self.focus_switch=switch
                line.addWidget(switch)
                v.addLayout(line)
            action(tr_text('Send a test notification'),self.desktop.inbox.test_delivery)
            action(tr_text('Open notifications'),lambda:self.desktop.fly('notices'))
        if key=='keyboard':
            info(tr_text('DriftLark shortcuts'))
            for keys,description in [('Win+Space',tr_text('Applications')),('Win+Ctrl+Space',tr_text('Desktops')),('Win+E','LarkFiles'),('Win+I',tr_text('Settings')),('Win+A',tr_text('Control Center')),('Win+N',tr_text('Notifications')),('Alt+←',tr_text('Back')),('Ctrl+F',tr_text('Search')),('Ctrl+W',tr_text('Close window')),
                                     ('Ctrl+Shift+T',tr_text('Reopen closed tab in LarkFiles')),('Ctrl+L',tr_text('Folder path')),('Ctrl+Shift+N',tr_text('New folder')),
                                     ('Ctrl+N',tr_text('New file')),('Ctrl+H',tr_text('Hidden files')),('Alt+↑',tr_text('Go up'))]:
                info(keys+'    ·    '+description)
        if key=='spaces':
            import session
            ids,active=session.workspaces()
            if not ids:
                info(tr_text('Desktops are unavailable in this session.'))
            for number,uid in enumerate(ids,1):
                action(('✓  ' if uid==active else '')+tr_text('Desktop ')+str(number),
                       lambda target=uid:session.set_space(target))
                if len(ids)>1:
                    action(tr_text('Remove desktop ')+str(number),lambda target=uid:session.remove_space(target))
            info('Win+Ctrl+Space   ·   '+tr_text('Desktops'))
            info('Win+Ctrl+D   ·   '+tr_text('Add desktop'))
            info('Win+Ctrl+F4   ·   '+tr_text('Close desktop'))
            if ids and len(ids)<20:
                action(tr_text('Add desktop'),lambda:session.add_space(len(ids)))
            action(tr_text('Refresh list'),lambda:self.open_section('spaces'))
        if key=='power':
            import session
            info(tr_text('On battery') if any(Path('/sys/class/power_supply').glob('BAT*')) else tr_text('Plugged in'))
            action(tr_text('Power and session'),session.power)
        v.setAlignment(align.AlignTop)
    def change(self,key,value):
        pref.setValue(key,value)
        if key in ('profile','effects','minimize','animations','reduced','speed','blur'):
            motion.configure_kwin()
            if self.desktop:
                self.desktop.activity_changed()
                self.desktop.publish_targets()
            for window in QApplication.topLevelWidgets():
                window.update()
        elif key=='clock24' and self.desktop:
            self.desktop.update_clock()
        elif key in ('dockSize','dockBottom','autoDock') and self.desktop:
            self.desktop.layout()
        elif key=='opacity':
            for window in QApplication.topLevelWidgets():
                if isinstance(window,Surface):
                    window.update_tint()
        elif key in ('theme','accent'):
            motion.change_palette(Surface,update_style)
        else:
            update_style()
        pref.sync()
