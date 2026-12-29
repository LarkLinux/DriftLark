#!/usr/bin/python3
"""Driftlark session panels and native application launcher."""
import sys,time,pwd,traceback,shutil
from PyQt6.QtCore import QPropertyAnimation,QLockFile,QStandardPaths
from style import *
from art import icon
from appearance import Settings
from files import Files
import session as system

DEV=os.getenv('DRIFT_DEV')=='1'
apps=[('files','Файлы',None),('web','Браузер','firefox-esr'),('mail','Почта','mailto:'),
      ('music','Музыка','vlc'),('terminal','Терминал','larkterminal'),('gallery','Галерея','gwenview'),
      ('notes','Заметки','kate'),('settings','Настройки',None)]
def available_pins():
    return [idx for idx in (0,1,3,5,6,4,7,8)
            if idx==8 or not apps[idx][2] or shutil.which(apps[idx][2])]


def exception(t,v,tb):
    traceback.print_exception(t,v,tb)

class Desktop:
    def __init__(self):
        self.kwin_owner=None
        self.external=set()
        self.foreground=None
        self.media_refresh=None
        self.dock_buttons={}
        self.windows={}
        from activity import Players
        self.players=Players(self.activity_changed)
        QApplication.instance().focusWindowChanged.connect(self.activity_changed)
        self.popup=None
        self.view=''
        self.last=Path('/run/drift-view').read_text() if DEV and Path('/run/drift-view').exists() else ''
        self.toast=None
        self.toast_timer=QTimer()
        self.toast_timer.setSingleShot(True)
        self.toast_timer.timeout.connect(self.hide_toast)
        self.inbox=system.Inbox(self.notify)
        self.panels=[]
        self.layout()
        self.timer=QTimer()
        self.timer.timeout.connect(self.tick)
        self.timer.setSingleShot(True)
        # React to virtual desktop changes instead of polling KWin every five seconds.
        self.space_events=self.inbox.conn.signal_subscribe(
            'org.kde.KWin',None,None,'/VirtualDesktopManager',None,
            system.Gio.DBusSignalFlags.NONE,lambda *_:self.refresh_spaces())
        self.tick()
        self.watched_screens={QApplication.primaryScreen()}
        QApplication.primaryScreen().geometryChanged.connect(self.layout)
        QApplication.instance().primaryScreenChanged.connect(self.screen_changed)
        if DEV:
            QTimer.singleShot(7500,self.refresh_spaces)
            system.plasma("panels().forEach(function(p){p.hiding='autohide';});")
        if not pref.value('wall-v1',False,type=bool) and shutil.which('plasma-apply-wallpaperimage'):
            spawn('plasma-apply-wallpaperimage',str(WALL))
            pref.setValue('wall-v1',True)
        print('Shell ready',self.area)
    def screen_changed(self,screen):
        if screen:
            if screen not in self.watched_screens:
                screen.geometryChanged.connect(self.layout)
                self.watched_screens.add(screen)
            self.layout()

    def layout(self,*args):
        self.hide_toast()
        self.dismiss()
        for p in self.panels:
            p.close()
            p.deleteLater()
        self.panels=[]
        self.area=s=QApplication.primaryScreen().geometry()
        self.left=Surface('Driftlark',22,True)
        top=box(self.left,True,(8,3,10,3),6)
        brand=btn(' DriftLark',lambda:self.toggle('launcher'),'Приложения',QIcon('/usr/share/pixmaps/driftlark.png'),31)
        brand.setStyleSheet('font-size:16px;font-weight:bold;padding:2px 6px')
        top.addWidget(brand)
        separator=QFrame()
        separator.setFixedSize(1,16)
        separator.setStyleSheet('background:rgba(137,164,199,105)')
        top.addWidget(separator)
        self.spacebox=box(h=True,g=2)
        top.addLayout(self.spacebox)
        self.space_ids=None
        self.refresh_spaces()
        self.right=Surface('Статус',22,True)
        tray=box(self.right,True,(9,3,9,3),2)
        control=btn('',lambda:self.toggle('controls'),'Центр управления','network-wireless')
        tray.addWidget(control)
        tray.addWidget(btn('',lambda:self.toggle('controls'),'Звук и устройства','audio-volume-high'))
        tray.addWidget(btn('',lambda:self.show('settings'),'Настройки','configure'))
        self.clock=btn('00:00',lambda:self.toggle('notices'),'Уведомления')
        tray.addWidget(self.clock)
        self.dock=Surface('Панель приложений',26,True)
        self.bottom=pref.value('dockBottom',False,type=bool)
        d=box(self.dock,self.bottom,(10,6,10,6) if self.bottom else (6,10,6,10),4)
        self.dock_buttons={}
        self.pins=available_pins()
        side=max(32,min(52,((s.width() if self.bottom else s.height())-165)//len(self.pins)))
        for idx in self.pins:
            key,text,_=apps[idx] if idx!=8 else ('trash','Корзина',None)
            b=DockButton(icon(key),text,side,lambda i=idx:self.start(i))
            self.dock_buttons[key]=b
            d.addWidget(b)
            if idx==7:
                line=QWidget()
                if self.bottom:
                    line.setFixedWidth(1)
                else:
                    line.setFixedHeight(1)
                line.setStyleSheet('background:rgba(170,200,255,80)')
                d.addWidget(line)
        length=(side+4)*len(self.pins)+21
        self.activity_changed()
        if self.bottom:
            self.dock.setGeometry(s.center().x()-length//2,s.bottom()-side-30,length,side+12)
        else:
            self.dock.setGeometry(s.x()+14,s.center().y()-length//2,side+12,length)
        self.update_clock()
        self.panels=[self.left,self.right,self.dock]
        for window in self.windows.values():
            if not window.isMaximized():
                window.fit()
        for p in self.panels:
            p.setWindowFlag(flag.WindowDoesNotAcceptFocus)
            if hasattr(Qt.WidgetAttribute,'WA_X11NetWmWindowTypeDock'):
                p.setAttribute(Qt.WidgetAttribute.WA_X11NetWmWindowTypeDock)
            p.show()
    def window_state(self,payload):
        import json
        from activity import match
        windows,active=json.loads(payload)
        self.external={match(names) for names in windows}
        self.foreground=match(active)
        self.activity_changed()

    def activity_changed(self,*args):
        if not self.dock_buttons:
            return
        session=self.players.current
        for key,button in self.dock_buttons.items():
            window=self.windows.get(key)
            running=key in self.external
            active=key==self.foreground
            if window is not None:
                running=window.isVisible() or window.isMinimized()
                active=running and window.isActiveWindow()
            associated=bool(session and session[4]==key)
            button.indicate(running or associated,active,associated and session[1],self.bottom)
        if self.media_refresh and self.popup and self.popup.isVisible():
            self.media_refresh()

    def refresh_spaces(self):
        ids,active=system.workspaces()
        if (ids,active)==self.space_ids:
            return
        self.space_ids=(ids,active)
        clear(self.spacebox)
        buttons=[]
        if len(ids)<2:
            buttons.append(btn('',lambda:self.show('settings','spaces'),'Рабочие столы','workspaces',20))
        else:
            visible=list(ids[:4])
            if active in ids and active not in visible:
                visible[-1]=active
            for uid in visible:
                current=uid==active
                button=btn('',lambda value=uid:system.set_space(value),
                           'Рабочий стол '+str(ids.index(uid)+1),
                           'workspace-active' if current else 'workspace',18)
                button.setCheckable(True)
                button.setChecked(current)
                button.clicked.connect(lambda checked,widget=button,state=current:widget.setChecked(state))
                buttons.append(button)
        for button in buttons:
            button.setFixedSize(32,32)
            button.setStyleSheet('padding:0')
            self.spacebox.addWidget(button)
        self.left.setGeometry(self.area.x()+16,self.area.y()+12,self.left.sizeHint().width(),44)
        print('Workspaces',len(ids))
    def start(self,index):
        self.dismiss()
        if index==8:
            self.show('files')
            self.windows['files'].show_trash()
            return
        key,_,command=apps[index]
        if not command:
            self.show(key)
        elif command=='mailto:':
            QDesktopServices.openUrl(QUrl(command))
        else:
            if shutil.which('systemd-run') and shutil.which(command):
                spawn('systemd-run','--user','--scope','--quiet','--',command)
            else:
                spawn(command)
    def show(self,key,section=None):
        self.dismiss()
        if key not in self.windows:
            self.windows[key]={'files':Files,'settings':lambda:Settings(self)}[key]()
        w=self.windows[key]
        if section:
            w.open_section(section)
        if w.isMinimized():
            w.showNormal()
        w.present()
        self.activity_changed()
        print('View',key,w.geometry())
    def dismiss(self):
        self.media_refresh=None
        if self.popup:
            self.popup.close()
            self.popup.deleteLater()
        self.popup=None
        self.view=''
    def toggle(self,key):
        if self.view==key and self.popup and self.popup.isVisible():
            self.dismiss()
        else:
            self.fly(key)
    def fly(self,key):
        self.dismiss()
        self.hide_toast()
        if key=='notices':
            self.inbox.unread.clear()
            self.update_clock()
        s=self.area
        w=self.popup=Surface('Driftlark',24,True)
        self.view=key
        w.setWindowFlag(flag.Popup)
        QShortcut(QKeySequence('Escape'),w,activated=self.dismiss)
        col=box(w,m=19,g=10)
        if key=='launcher':
            width=min(435,s.width()-100)
            height=min(396,s.height()-85)
            if self.bottom:
                height=min(height,self.dock.y()-s.y()-74)
                w.setGeometry(s.center().x()-width//2,self.dock.y()-height-9,width,height)
            else:
                w.setGeometry(self.dock.geometry().right()+9,s.center().y()-height//2,width,height)
            self.launcher(col)
        else:
            from center import controls,notices
            height=min(500 if key=='controls' else 470,s.height()-88)
            if self.bottom:
                height=min(height,self.dock.y()-s.y()-76)
            w.setGeometry(s.right()-442,s.y()+68,426,height)
            (controls if key=='controls' else notices)(self,col)
        w.present()
        if key=='launcher':
            self.search.setFocus()
        if not pref.value('reduced',False,type=bool):
            w.animation=QPropertyAnimation(w,b'windowOpacity',w)
            w.animation.setDuration(145)
            w.animation.setStartValue(.48)
            w.animation.setEndValue(1.)
            w.animation.start()
        print('View',key,w.geometry())
    def launcher(self,col):
        self.search=search=QLineEdit()
        search.setPlaceholderText('Поиск приложений')
        search.setClearButtonEnabled(True)
        col.addWidget(search)
        head=box(h=True)
        title=label('Избранное',17,True)
        head.addWidget(title,1)
        more=btn('Все приложения ›',lambda:populate(search.text()))
        more.setCheckable(True)
        head.addWidget(more)
        col.addLayout(head)
        body=QWidget()
        grid=QGridLayout(body)
        grid.setContentsMargins(0,0,0,0)
        grid.setAlignment(align.AlignTop)
        col.addWidget(scroll(body),1)
        def populate(q):
            clear(grid)
            more.setVisible(not q)
            all_apps=bool(q) or more.isChecked()
            title.setText('Приложения' if all_apps else 'Избранное')
            more.setText('Избранное' if all_apps else 'Все приложения ›')
            items=[(x[1],icon(x[0]),lambda i=i:self.start(i)) for i,x in enumerate(apps) if (i in self.pins or (i==2 and system.Gio.AppInfo.get_default_for_uri_scheme('mailto'))) and q.casefold() in x[1].casefold()]
            if all_apps:
                if not hasattr(self,'installed'):
                    self.installed=system.applications()
                for a in self.installed:
                    if a.get_id() in ('org.driftlark.Files.desktop','org.driftlark.Settings.desktop',
                                      'org.kde.dolphin.desktop','systemsettings.desktop',
                                      'org.kde.systemsettings.desktop','systemsettings5.desktop'):
                        continue
                    name=a.get_display_name()
                    if q.casefold() not in name.casefold():
                        continue
                    ai=a.get_icon()
                    image=icon(ai.get_names()[0] if hasattr(ai,'get_names') else 'application-x-executable')
                    items.append((name,image,lambda app=a:(self.dismiss(),system.launch(app))))
            for i,(name,img,fn) in enumerate(items):
                b=QToolButton()
                b.setText(b.fontMetrics().elidedText(name,Qt.TextElideMode.ElideRight,84))
                b.setToolTip(name)
                b.setAccessibleName(name)
                b.setIcon(img)
                b.setIconSize(QSize(61,61))
                b.setFixedSize(89,103)
                b.setStyleSheet('padding:1px;font-size:13px')
                b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
                b.clicked.connect(lambda checked,f=fn:f())
                grid.addWidget(b,i//4,i%4)
            if not items:
                grid.addWidget(label('Ничего не найдено'),0,0)
        populate('')
        search.textChanged.connect(populate)
        search.returnPressed.connect(lambda:grid.itemAt(0).widget().click() if isinstance(grid.itemAt(0).widget(),QToolButton) else None)
        foot=box(h=True)
        foot.addWidget(label(pwd.getpwuid(os.getuid()).pw_gecos.split(',')[0] or Path.home().name,15,True),1)
        foot.addWidget(btn('',lambda:(self.dismiss(),system.power()),'Завершение сеанса','system-shutdown',24))
        col.addLayout(foot)
    def hide_toast(self):
        self.toast_timer.stop()
        if self.toast:
            self.toast.close()
            self.toast.deleteLater()
            self.toast=None

    def preview(self,row):
        self.hide_toast()
        w=self.toast=Surface('Уведомление',18,True)
        w.notice_id=row[0]
        w.setWindowFlag(flag.WindowDoesNotAcceptFocus)
        w.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        w.setFixedWidth(min(self.area.width()-32,370))
        col=box(w,m=14,g=5)
        line=box(h=True)
        title=label('',15,True)
        title.setText(title.fontMetrics().elidedText(row[1],Qt.TextElideMode.ElideRight,w.width()-85))
        line.addWidget(title,1)
        line.addWidget(btn('',self.hide_toast,'Скрыть баннер','close',16))
        col.addLayout(line)
        if row[2] and pref.value('previewBody',True,type=bool):
            body=label(row[2][:140])
            body.setWordWrap(True)
            body.setMaximumHeight(62)
            col.addWidget(body)
        col.addWidget(btn('Открыть уведомления',lambda:self.fly('notices')))
        w.adjustSize()
        w.move(self.area.right()-w.width()-16,self.area.y()+68)
        w.show()
        if self.inbox.duration!=0:
            self.toast_timer.start(self.inbox.duration if self.inbox.duration>0 else 5500)

    def update_clock(self):
        quiet=pref.value('focus',False,type=bool)
        count=len(self.inbox.unread)
        import art,style
        indicator='weather-clear-night' if quiet else 'preferences-desktop-notification' if count else ''
        self.clock.setProperty('symbol',indicator)
        self.clock.setIcon(art.symbol(indicator,style.light) if indicator else QIcon())
        self.clock.setIconSize(QSize(16,16))
        self.clock.setText(time.strftime('%H:%M'))
        width=self.right.sizeHint().width()
        self.right.setGeometry(self.area.right()-width-15,self.area.y()+12,width,44)
        self.clock.setToolTip(time.strftime('%d.%m.%Y')+f'  ·  Непрочитанных: {count}')

    def notify(self,new):
        opened=self.popup and self.popup.isVisible()
        quiet=pref.value('focus',False,type=bool)
        from PyQt6 import sip
        switch=getattr(self.windows.get('settings'),'focus_switch',None)
        if switch is not None and not sip.isdeleted(switch):
            switch.blockSignals(True)
            switch.setChecked(quiet)
            switch.blockSignals(False)
        if self.toast and (quiet or not any(r[0]==self.toast.notice_id for r in self.inbox.rows)):
            self.hide_toast()
        if self.view=='notices' and opened and not getattr(self,'refreshing',False):
            self.refreshing=True
            QTimer.singleShot(0,self.redraw_notices)
        elif new and not opened and not quiet and self.inbox.rows[0][0]>0 and pref.value('banners',True,type=bool):
            self.preview(self.inbox.rows[0])
        self.update_clock()
    def redraw_notices(self):
        self.refreshing=False
        if self.view=='notices' and self.popup and self.popup.isVisible():
            self.fly('notices')
    def tick(self):
        self.timer.start(700 if DEV else 60050-int(time.time()*1000)%60000)
        self.activity_changed()
        if self.pins!=available_pins():
            self.layout()
        self.update_clock()
        self.refresh_spaces()  # recover if KWin restarted
        if DEV:
            f=Path('/run/drift-view')
            if f.exists() and (data:=f.read_text())!=self.last:
                self.last=data
                key=data.split()[0]
                if key in ('files','settings'):
                    self.show(key)
                elif key in ('notices','controls','launcher'):
                    self.fly(key)
                elif key=='home':
                    self.dismiss()
                    for w in self.windows.values():
                        w.hide()
                    system.call('org.kde.KWin','/KWin','org.kde.KWin','showDesktop',True)
                elif key in ('light','dark'):
                    pref.setValue('theme',key)
                    update_style()
                elif key=='test':
                    self.inbox.test_delivery()
                elif key in ('small','medium','large','normal'):
                    for w in self.windows.values():
                        if w.isVisible():
                            w.resize(*{'small':(640,480),'medium':(820,555),'large':(1150,700),'normal':(1000,640)}[key])

if __name__=='__main__':
    sys.excepthook=exception
    app=QApplication(sys.argv)
    app.setStyle('Fusion')
    app.setQuitOnLastWindowClosed(False)
    lock=QLockFile(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.RuntimeLocation)+'/driftlark-glass.lock')
    if not lock.tryLock(100):
        sys.exit(0)
    if DEV:
        try:
            system.dev_wm()
        except Exception:
            traceback.print_exc()
    update_style()
    desktop=Desktop()
    from integration import register
    try:
        desktop.services=register(desktop)
        from activity import watch_kwin
        desktop.kwin_watch=watch_kwin(desktop)
    except system.GLib.Error:
        traceback.print_exc()
    sys.exit(app.exec())
