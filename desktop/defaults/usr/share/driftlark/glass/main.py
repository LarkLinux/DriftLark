#!/usr/bin/python3
"""Driftlark session panels and native application launcher."""
from larklocale import tr_text
import sys,time,pwd,traceback,shutil
from PyQt6.QtCore import QPropertyAnimation,QLockFile,QStandardPaths
from style import *
from art import icon
from appearance import Settings
from files import Files
import session as system

DEV=os.getenv('DRIFT_DEV')=='1'
apps=[('files',tr_text('Files'),None),('web',tr_text('Browser'),'firefox-esr'),('mail',tr_text('Mail'),'mailto:'),
      ('music',tr_text('Music'),'vlc'),('terminal',tr_text('Terminal'),'larkterminal'),('gallery',tr_text('Gallery'),'gwenview'),
      ('notes',tr_text('Notes'),'kate'),('settings',tr_text('Settings'),None)]
def available_pins():
    order=pref.value('pinOrder',[],type=list)
    keys=[item[0] for item in apps]
    indices=[keys.index(k) for k in order if k in keys and k!='mail']
    return [idx for idx in dict.fromkeys(indices+[0,1,3,5,6,4,7,8])
            if idx==8 or not apps[idx][2] or shutil.which(apps[idx][2])]


def exception(t,v,tb):
    traceback.print_exception(t,v,tb)

from PyQt6.QtCore import QObject,QEvent

class Desktop(QObject):
    def eventFilter(self,obj,event):
        if self.dragging and event.type()==QEvent.Type.KeyPress and event.key()==Qt.Key.Key_Escape:
            self.end_drag(self.drag_button,False)
            return True
        if isinstance(obj,DockButton) and hasattr(obj,'pin'):
            if event.type()==QEvent.Type.MouseButtonPress and event.button()==Qt.MouseButton.LeftButton:
                self.drag_button=obj
                self.drag_origin=event.globalPosition().toPoint()
                self.drag_order=self.pins.copy()
            elif event.type()==QEvent.Type.MouseMove and event.buttons() & Qt.MouseButton.LeftButton and getattr(self,"drag_button",None) is obj:
                point=event.globalPosition().toPoint()
                if not self.dragging and (point-self.drag_origin).manhattanLength()<QApplication.startDragDistance():
                    return False
                self.dragging=True
                obj.raise_()
                self.move_pin(obj,self.dock.mapFromGlobal(point))
                return True
            elif event.type()==QEvent.Type.MouseButtonRelease and self.dragging:
                self.end_drag(self.drag_button,self.dock.rect().adjusted(-20,-20,20,20).contains(
                    self.dock.mapFromGlobal(event.globalPosition().toPoint())))
                return True
            elif event.type()==QEvent.Type.MouseButtonRelease:
                self.drag_button=None
        if (obj is getattr(self,"dock",None) or isinstance(obj,DockButton)) and event.type()==QEvent.Type.Wheel and (not event.pixelDelta().isNull() or event.phase() in (Qt.ScrollPhase.ScrollBegin,Qt.ScrollPhase.ScrollEnd)):
            return self.dock_gesture(event)
        if obj is self.edge and event.type()==QEvent.Type.Enter:
            self.dock_visibility(True)
        elif obj is getattr(self,'dock',None) and event.type()==QEvent.Type.Leave:
            if not self.dragging and not QApplication.activePopupWidget():
                self.dock_visibility(False)
        w=self.popup
        if w and w.isVisible():
            if event.type()==QEvent.Type.MouseButtonPress and not w.geometry().contains(event.globalPosition().toPoint()):
                # The owner's clicked signal toggles its own flyout on release.
                if (event.button()==Qt.MouseButton.LeftButton and isinstance(obj,QPushButton)
                        and obj.property('flyout')==self.view):
                    return False
                if not QApplication.activePopupWidget():
                    self.dismiss()
            elif obj is w and event.type()==QEvent.Type.WindowDeactivate:
                QTimer.singleShot(0,lambda:self.dismiss_inactive(w))
        return False

    def dismiss_inactive(self,w):
        if self.popup is w and not w.isActiveWindow() and not QApplication.activePopupWidget():
            self.dismiss()

    def __init__(self):
        super().__init__()
        self.kwin_owner=None
        self.external=set()
        self.dragging=False
        self.pending_actions=[]
        self.ids={}
        self.overlay=False
        self.retiring=None
        self.edge=None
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
        QApplication.instance().installEventFilter(self)
        QApplication.instance().aboutToQuit.connect(self.shutdown)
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
            spawn('plasma-apply-wallpaperimage',pref.value('wallpaper',str(WALL),type=str))
            pref.setValue('wall-v1',True)
        print('Shell ready',self.area)
    def dock_gesture(self,event):
        # Qt pixel deltas already follow the user's natural scrolling setting.
        phase=event.phase()
        if phase==Qt.ScrollPhase.NoScrollPhase:
            return False
        if phase==Qt.ScrollPhase.ScrollMomentum:
            return True
        if phase==Qt.ScrollPhase.ScrollBegin or not hasattr(self,"swipe"):
            self.swipe=0
            self.gesture_panel=self.popup
            self.gesture_open=self.popup is None
        delta=event.pixelDelta()
        distance=-delta.y() if self.bottom else delta.x()
        self.swipe=max(-170,min(170,self.swipe+distance))
        progress=max(0.,min(1.,(self.swipe if self.gesture_open else -self.swipe)/170.))
        if self.gesture_open and not self.gesture_panel and progress>.08 and not self.popup:
            self.fly("launcher")
            self.gesture_panel=self.popup
        w=self.gesture_panel
        if w and w is self.popup:
            track=getattr(w,"_tracks",{}).pop("flyout",None)
            if track:
                track.stop()
                track.deleteLater()
            if motion.duration("panel"):
                self.position_panel(w,progress if self.gesture_open else 1.-progress)
            if phase==Qt.ScrollPhase.ScrollEnd:
                if self.gesture_open==(progress>=.5):
                    self.fade_panel(w,True)
                else:
                    self.dismiss()
        if phase==Qt.ScrollPhase.ScrollEnd:
            self.gesture_panel=None
            del self.swipe
        return True

    def move_pin(self,button,point):
        step=button.width()+4
        pos=point.x() if self.bottom else point.y()
        slot=max(0,min(len(self.pins)-2,(pos-8)//step))
        current=self.pins.index(button.pin)
        if slot!=current:
            self.pins.insert(slot,self.pins.pop(current))
            for n,idx in enumerate(self.pins[:-1]):
                b=self.dock_buttons[apps[idx][0]]
                if b is not button:
                    end=QPoint(10+n*step,6) if self.bottom else QPoint(6,10+n*step)
                    motion.tween(b,"sort",b.pos(),end,b.move,"toggle")
        axis=max(8,min(pos-button.width()//2,10+(len(self.pins)-2)*step))
        button.move(QPoint(axis,6) if self.bottom else QPoint(6,axis))

    def end_drag(self,button,save):
        self.dragging=False
        self.drag_button=None
        del self.drag_origin
        button.setDown(False)
        button.bounce(False)
        if save:
            pref.setValue("pinOrder",[apps[i][0] for i in self.pins[:-1]])
            pref.sync()
        else:
            self.pins=self.drag_order
        layout=self.dock.layout()
        for n,idx in enumerate(self.pins[:-1]):
            item=self.dock_buttons[apps[idx][0]]
            track=getattr(item,"_tracks",{}).pop("sort",None)
            if track:
                track.stop()
                track.deleteLater()
            layout.removeWidget(item)
            layout.insertWidget(n,item)
        layout.activate()
        self.publish_targets()
        if not self.dock.underMouse():
            self.dock_visibility(False)

    def publish_targets(self):
        import json
        if not hasattr(self,"dock_home"):
            return
        targets={}
        for key,button in self.dock_buttons.items():
            point=self.dock_home+button.pos()
            for uid in self.ids.get(key,[]):
                targets[uid]=[point.x(),point.y(),button.width(),button.height()]
        data=json.dumps(dict(windows=targets,bottom=self.bottom,duration=round(34000/max(50,pref.value("speed",100,type=int)))))
        if getattr(self,"services",None):
            self.services[0].emit_signal(None,"/org/driftlark/Desktop","org.driftlark.Desktop",
                                        "Targets",system.GLib.Variant("(s)",(data,)))
        if QApplication.platformName()=="xcb":
            from panels import icon_target
            for key,w in self.windows.items():
                if key in self.dock_buttons:
                    icon_target(w,self.dock_buttons[key],self.dock_home)

    def preview_group(self,key,index):
        ids=self.ids.get(key,[])
        if ids:
            self.choose_window(key,index,ids,self.request_window)
        elif key in self.windows:
            self.show(key)
        else:
            self.panel_menu(self.dock_buttons[key].mapToGlobal(QPoint()))

    def request_window(self,uid):
        self.pending_actions.append(uid)
        self.pending_actions=self.pending_actions[-16:]
        system.call("org.kde.kglobalaccel","/component/kwin","org.kde.kglobalaccel.Component",
                    "invokeShortcut","DriftLark Dock Action")

    def shutdown(self):
        app=QApplication.instance()
        app.removeEventFilter(self)
        self.timer.stop()
        self.toast_timer.stop()
        for window in app.topLevelWidgets():
            window.hide()

    def screen_changed(self,screen):
        if screen:
            if screen not in self.watched_screens:
                screen.geometryChanged.connect(self.layout)
                self.watched_screens.add(screen)
            self.layout()

    def layout(self,*args):
        previous=None
        if self.panels and self.dock.isVisible() and not self.dock.property("hiddenTarget"):
            previous=(self.bottom,self.area,self.dock.geometry())
        self.dragging=False
        self.drag_button=None
        self.gesture_panel=None
        self.hide_toast()
        self.dismiss()
        if self.retiring:
            self.retiring.hide()
            self.retiring.deleteLater()
            self.retiring=None
        if self.edge:
            self.edge.hide()
            self.edge.deleteLater()
            self.edge=None
        for p in self.panels:
            p.hide()
            p.close()
            p.deleteLater()
        self.panels=[]
        screen=QApplication.primaryScreen()
        if not screen:
            return
        self.area=s=screen.geometry()
        self.bar=Surface('Driftlark',1,True)
        strip=box(self.bar,True,0,0)
        self.left=QWidget()
        strip.addWidget(self.left)
        strip.addStretch()
        self.bar.setGeometry(s.x(),s.y(),s.width(),34)
        top=box(self.left,True,(8,1,0,1),4)
        brand=btn(' DriftLark',lambda:self.toggle('launcher'),tr_text('Applications'),QIcon('/usr/share/pixmaps/driftlark.png'),24)
        if s.width()<470:
            brand.setText('')
        brand.setStyleSheet('font-size:14px;font-weight:bold;padding:0 4px')
        brand.setProperty('flyout','launcher')
        top.addWidget(brand)
        separator=QFrame()
        separator.setFixedSize(1,16)
        separator.setStyleSheet('background:rgba(137,164,199,105)')
        top.addWidget(separator)
        self.spacebox=box(h=True,g=2)
        top.addLayout(self.spacebox)
        top.addStretch()
        self.space_ids=None
        self.pending_space=None
        self.refresh_spaces()
        self.right=QWidget()
        self.right.setAccessibleName(tr_text('Status'))
        strip.addWidget(self.right)
        tray=box(self.right,True,(0,1,8,1),2)
        tray.addStretch()
        control=btn('',lambda:self.toggle('controls'),tr_text('Control Center'),'network-wireless')
        control.setProperty('flyout','controls')
        tray.addWidget(control)
        sound=btn('',lambda:self.toggle('controls'),tr_text('Sound and devices'),'audio-volume-high')
        sound.setProperty('flyout','controls')
        tray.addWidget(sound)
        tray.addWidget(btn('',lambda:self.show('settings'),tr_text('Settings'),'configure'))
        self.clock=btn('00:00',lambda:self.toggle('notices'),tr_text('Notifications'))
        self.clock.setProperty('flyout','notices')
        tray.addWidget(self.clock)
        for button in self.right.findChildren(QPushButton):
            button.setFixedHeight(30)
            button.setStyleSheet('padding:0 5px')
        self.dock=Surface(tr_text('Dock'),20,True)
        self.bottom=pref.value('dockBottom',True,type=bool)
        d=box(self.dock,self.bottom,(10,6,10,6) if self.bottom else (6,10,6,10),4)
        self.dock_buttons={}
        self.pins=available_pins()
        side=max(28,min(pref.value('dockSize',40,type=int),((s.width() if self.bottom else s.height()-68)-65)//len(self.pins)))
        for idx in self.pins:
            key,text,_=apps[idx] if idx!=8 else ('trash',tr_text('Trash'),None)
            b=DockButton(icon(key),text,side,lambda i=idx:self.start(i))
            self.dock_buttons[key]=b
            d.addWidget(b)
            if idx!=8:
                b.pin=idx
                b.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                b.customContextMenuRequested.connect(lambda point,k=key,i=idx:self.preview_group(k,i))
            if idx==self.pins[-2]:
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
            self.dock.setGeometry(s.x()+(s.width()-length)//2,s.bottom()-side-18,length,side+12)
        else:
            self.dock.setGeometry(s.x()+6,s.center().y()-length//2+17,side+12,length)
        self.dock_home=self.dock.pos()
        self.update_clock()
        self.panels=[self.bar,self.dock]
        for panel in self.panels:
            panel.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            panel.customContextMenuRequested.connect(lambda pos,p=panel:self.panel_menu(p.mapToGlobal(pos)))
        for window in self.windows.values():
            if not window.isMaximized():
                window.fit()
        from panels import show_panel
        for panel,edge in zip(self.panels,("top","bottom" if self.bottom else "left")):
            try:
                show_panel(panel,edge)
            except Exception:
                traceback.print_exc()
                panel.show()

        for panel in self.panels:
            motion.tween(panel,'entry',.45,1.,panel.setWindowOpacity)
        self.edge=QWidget(None,flag.Tool|flag.FramelessWindowHint|flag.WindowStaysOnTopHint|flag.WindowDoesNotAcceptFocus)
        self.edge.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.edge.setWindowOpacity(.01)
        if self.bottom:
            self.edge.setGeometry(self.dock.x(),s.bottom()-2,length,3)
        else:
            self.edge.setGeometry(s.left(),self.dock.y(),3,length)
        self.dock_visibility(False)
        self.publish_targets()
        if previous and previous[:2]==(self.bottom,s) and not self.dock.property("hiddenTarget"):
            # Reserve and publish final bounds once. Intermediate frames are visual only.
            motion.tween(self.dock,"resize",previous[2],self.dock.geometry(),
                         self.dock.setGeometry,"resize",curve=QEasingCurve.Type.InOutCubic)

    def dock_visibility(self,reveal):
        if not self.edge:
            return
        floating=self.overlay or pref.value('autoDock',False,type=bool)
        hide=floating and not reveal
        dock=self.dock
        changed=bool(dock.property("floating"))!=floating
        dock.setProperty("floating",floating)
        home=self.dock_home
        off=QPoint(home.x(),self.area.bottom()+1) if self.bottom else QPoint(self.area.left()-dock.width(),home.y())
        if dock.property("hiddenTarget")==hide and not changed:
            return
        if "resize" in getattr(dock,"_tracks",{}):
            final=dock._tracks["resize"].endValue()
            motion.cancel(dock,"resize")
            dock.setGeometry(final)
        dock.setProperty("hiddenTarget",hide)
        self.edge.setVisible(hide)
        dock.show()
        if changed or reveal:
            from panels import reserve_dock
            QApplication.sync()
            reserve_dock(dock,self.area,self.bottom,floating)
        motion.tween(dock,'position',dock.pos(),off if hide else home,dock.move,'dock',
                     dock.hide if hide else None,QEasingCurve.Type.InOutCubic)

    def panel_menu(self,point):
        self.dismiss()
        menu=QMenu()
        from art import symbol
        import style
        for key,name,ico in [('appearance','Appearance','applications-graphics'),
                             ('display','Display','computer'),('notifications','Notifications','preferences-desktop-notification')]:
            menu.addAction(symbol(ico,style.light),tr_text(name),lambda checked=False,k=key:self.show('settings',k))
        menu.addAction(symbol('workspaces',style.light),tr_text('Desktops'),lambda:self.fly('spaces'))
        menu.addSeparator()
        menu.addAction(tr_text('Lock'),system.lock_screen)
        menu.addAction(tr_text('Power and session'),system.power)
        menu.exec(point)

    def window_state(self,payload):
        import json
        from activity import match
        windows,active,*extra=json.loads(payload)
        self.ids={}
        if extra:
            for names,uid in zip(windows,extra[1]):
                self.ids.setdefault(match(names),[]).append(uid)
        overlay=bool(extra and extra[0])
        if self.overlay!=overlay:
            self.overlay=overlay
            self.dock_visibility(False)
        previous=self.external
        self.external={match(names) for names in windows}
        for key in previous-self.external:
            if key in self.dock_buttons:
                self.dock_buttons[key].set_progress(None)
        self.foreground=match(active)
        self.publish_targets()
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
        if self.space_ids and self.space_ids[1]!=active:
            self.dismiss()
        self.space_ids=(ids,active)
        if self.pending_space is not None:
            added=[uid for uid in ids if uid not in self.pending_space]
            if added:
                self.pending_space=None
                system.set_space(added[-1])
        clear(self.spacebox)
        title=tr_text('Desktops')
        current=str(ids.index(active)+1) if active in ids else ''
        button=btn(current,lambda:self.toggle('spaces'),title,'workspaces',18)
        self.space_button=button
        button.setProperty('flyout','spaces')
        button.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        button.customContextMenuRequested.connect(lambda pos:self.space_context(button.mapToGlobal(pos)))
        button.setFixedSize(49,30)
        button.setStyleSheet('padding:0')
        self.spacebox.addWidget(button)
        if self.bar.isVisible():
            motion.reveal(button)
        settings=self.windows.get('settings')
        if settings and settings.current_page=='spaces':
            settings.open_section('spaces',False)
        if self.view=='spaces':
            self.fly('spaces')

    def space_context(self,point):
        self.dismiss()
        ids,active=system.workspaces()
        menu=QMenu(self.bar)
        menu.setAttribute(Qt.WidgetAttribute.WA_NoMouseReplay)
        menu.aboutToHide.connect(menu.deleteLater)
        create=menu.addAction(tr_text('Add desktop')+'\tWin+Ctrl+D',self.new_space)
        create.setEnabled(0<len(ids)<20)
        menu.addSeparator()
        for n,uid in enumerate(ids,1):
            action=menu.addAction(tr_text('Desktop ')+str(n))
            action.setCheckable(True)
            action.setChecked(uid==active)
            action.triggered.connect(lambda checked=False,target=uid:system.set_space(target))
        menu.addSeparator()
        close=menu.addAction(tr_text('Close desktop')+'\tWin+Ctrl+F4',self.close_space)
        close.setEnabled(len(ids)>1)
        menu.popup(point)

    def new_space(self):
        ids,_=self.space_ids
        if ids and len(ids)<20:
            self.pending_space=set(ids)
            self.dismiss()
            system.add_space(len(ids))

    def close_space(self):
        ids,active=system.workspaces()
        if len(ids)>1:
            self.dismiss()
            system.remove_space(active)

    def spaces_menu(self,col):
        ids,active=self.space_ids
        col.addWidget(label(tr_text('Desktops'),18,True))
        content=QWidget()
        rows=box(content,g=5)
        rows.setAlignment(align.AlignTop)
        for number,uid in enumerate(ids,1):
            row=box(h=True)
            rows.addLayout(row)
            choice=btn(tr_text('Desktop ')+str(number),lambda u=uid:(self.dismiss(),system.set_space(u)),
                       ico='workspace-active' if uid==active else 'workspace')
            choice.setCheckable(True)
            choice.setChecked(uid==active)
            row.addWidget(choice,1)
            if len(ids)>1:
                row.addWidget(btn('×',lambda u=uid:system.remove_space(u),tr_text('Close')+' '+str(number)))
        col.addWidget(scroll(content),1)
        add=btn('+  '+tr_text('Add desktop'),self.new_space)
        add.setEnabled(0<len(ids)<20)
        col.addWidget(add)

    def start(self,index):
        self.dismiss()
        if index==8:
            self.show('files')
            self.windows['files'].show_trash()
            return
        key,_,command=apps[index]
        if not command:
            w=self.windows.get(key)
            if w and w.isActiveWindow() and not w.isMinimized():
                w.showMinimized()
            else:
                self.show(key)
        elif self.ids.get(key):
            ids=self.ids[key]
            request=self.request_window
            if len(ids)==1:
                request(ids[0])
            else:
                self.choose_window(key,index,ids,request)

        elif command=='mailto:':
            QDesktopServices.openUrl(QUrl(command))
        else:
            if shutil.which('systemd-run') and shutil.which(command):
                spawn('systemd-run','--user','--scope','--quiet','--',command)
            else:
                spawn(command)

    def choose_window(self,key,index,ids,request):
        bus=system.Gio.bus_get_sync(system.Gio.BusType.SESSION,None)
        def complete(conn,result):
            try:
                conn.call_finish(result)
            except system.GLib.Error:
                if self.ids.get(key)!=ids or key not in self.dock_buttons:
                    return
                menu=QMenu(self.dock)
                menu.aboutToHide.connect(menu.deleteLater)
                for n,uid in enumerate(ids,1):
                    menu.addAction(apps[index][1]+" · "+str(n),lambda checked=False,u=uid:request(u))
                button=self.dock_buttons[key]
                menu.popup(button.mapToGlobal(QPoint(0,-menu.sizeHint().height())))
        bus.call("org.kde.KWin","/org/kde/KWin/Effect/WindowView1",
                 "org.kde.KWin.Effect.WindowView1","activate",system.GLib.Variant("(as)",(ids,)),
                 None,system.Gio.DBusCallFlags.NONE,1500,None,complete)

    def show(self,key,section=None):
        self.dismiss()
        if key not in self.windows:
            self.windows[key]={'files':Files,'settings':lambda:Settings(self)}[key]()
        w=self.windows[key]
        if section:
            w.open_section(section)
        if w.isMinimized():
            w.setWindowState(w.windowState() & ~Qt.WindowState.WindowMinimized)
        w.present()
        if key in self.dock_buttons and QApplication.platformName()=="xcb":
            from panels import icon_target
            icon_target(w,self.dock_buttons[key],self.dock_home)
        self.activity_changed()
        print('View',key,w.geometry())
    def position_panel(self,w,t):
        w.level=t
        w.setWindowOpacity(t)
        w.move(w.anchor-QPoint(0,round((1-t)*8)))

    def fade_panel(self,w,opening):
        def apply(t):
            self.position_panel(w,t)
        def finish():
            if not opening and self.retiring is w:
                self.retiring=None
                w.close()
                w.deleteLater()
        motion.tween(w,'flyout',w.level,1. if opening else 0.,apply,'panel',finish,
                     QEasingCurve.Type.OutCubic if opening else QEasingCurve.Type.InCubic)

    def dismiss(self):
        w,self.popup=self.popup,None
        if not w:
            return
        self.retiring=w
        w.key=self.view
        w.media_refresh=self.media_refresh
        self.media_refresh=None
        self.view=''
        w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents,True)
        self.fade_panel(w,False)

    def toggle(self,key):
        if self.view==key and self.popup:
            self.dismiss()
        elif self.retiring and self.retiring.key==key:
            w=self.popup=self.retiring
            self.retiring=None
            self.view=key
            self.media_refresh=w.media_refresh
            w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents,False)
            if key=="notices":
                self.inbox.unread.clear()
                w.refresh_notices()
                self.update_clock()
            w.present()
            self.fade_panel(w,True)
        else:
            self.fly(key)
    def fly(self,key):
        self.dismiss()
        if self.retiring:
            self.retiring.hide()
            self.retiring.deleteLater()
            self.retiring=None
        self.hide_toast()
        if key=='notices':
            self.inbox.unread.clear()
            self.update_clock()
        s=self.area
        w=self.popup=Surface('Driftlark',24,True)
        self.view=key
        w.setWindowFlags(flag.Tool|flag.WindowStaysOnTopHint|flag.FramelessWindowHint|flag.NoDropShadowWindowHint)
        # Anchor tools to the sticky bar, not to a settings window on another desktop.
        w.winId()
        w.windowHandle().setTransientParent(self.bar.windowHandle())
        w.setAttribute(Qt.WidgetAttribute.WA_NoMouseReplay)
        w.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        QShortcut(QKeySequence('Escape'),w,activated=self.dismiss)
        col=box(w,m=19,g=10)
        room=max(140,(self.dock.y()-s.y() if self.bottom else s.height())-52)
        if key in ('launcher','spaces'):
            left=s.x()+8 if self.bottom else self.dock.geometry().right()+8
            width=min(435 if key=='launcher' else 310,s.right()-left-7)
            height=min(435 if key=='launcher' else 164+min(len(self.space_ids[0]),6)*45,room)
            w.setGeometry(left,s.y()+41,width,height)
            (self.launcher if key=='launcher' else self.spaces_menu)(col)
        else:
            from center import controls,notices
            from devices import backlight_available
            needed=370+48*int(backlight_available())+60*int(self.players.current is not None)
            height=min(needed if key=='controls' else 470,s.height()-88)
            if self.bottom:
                height=min(height,room)
            width=min(426,s.width()-32)
            w.setGeometry(s.right()-width-15,s.y()+41,width,height)
            (controls if key=='controls' else notices)(self,col)
        w.level=0.
        w.anchor=w.pos()
        w.setWindowOpacity(0.)
        w.present()
        self.fade_panel(w,True)
        if key=='launcher':
            self.search.setFocus()
        print('View',key,w.geometry())
    def launcher(self,col):
        if hasattr(self,"installed"):
            del self.installed
        self.search=search=QLineEdit()
        search.setPlaceholderText(tr_text('Search applications'))
        search.setClearButtonEnabled(True)
        col.addWidget(search)
        head=box(h=True)
        title=label(tr_text('Favorites'),17,True)
        head.addWidget(title,1)
        more=btn(tr_text('All apps ›'),lambda:populate(search.text()))
        more.setCheckable(True)
        head.addWidget(more)
        col.addLayout(head)
        body=QWidget()
        grid=QGridLayout(body)
        grid.setContentsMargins(0,0,0,0)
        grid.setAlignment(align.AlignTop)
        col.addWidget(scroll(body),1)
        container=self.popup
        def populate(q):
            clear(grid)
            more.setVisible(not q)
            all_apps=bool(q) or more.isChecked()
            title.setText(tr_text('Applications') if all_apps else tr_text('Favorites'))
            more.setText(tr_text('Favorites') if all_apps else tr_text('All apps ›'))
            items=[(x[1],icon(x[0]),lambda i=i:self.start(i)) for i,x in enumerate(apps) if (i in self.pins or (i==2 and system.Gio.AppInfo.get_default_for_uri_scheme('mailto'))) and q.casefold() in (x[1]+' '+x[0]+' '+(x[2] or '')).casefold()]
            if all_apps:
                if not hasattr(self,'installed'):
                    self.installed=system.applications()
                for a in self.installed:
                    if a.get_id() in ('org.driftlark.Files.desktop','org.driftlark.Settings.desktop',
                                      'org.kde.konsole.desktop','org.driftlark.Terminal.desktop',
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
                columns=max(1,min(4,(container.width()-48)//95))
                grid.addWidget(b,i//columns,i%columns)
            if not items:
                grid.addWidget(label(tr_text('No results')),0,0)
            if body.isVisible():
                motion.reveal(body)
        populate('')
        search.textChanged.connect(populate)
        search.returnPressed.connect(lambda:grid.itemAt(0).widget().click() if isinstance(grid.itemAt(0).widget(),QToolButton) else None)
        foot=box(h=True)
        foot.addWidget(label(pwd.getpwuid(os.getuid()).pw_gecos.split(',')[0] or Path.home().name,15,True),1)
        foot.addWidget(btn('',lambda:(self.dismiss(),system.power()),tr_text('Power and session'),'system-shutdown',24))
        col.addLayout(foot)
    def hide_toast(self):
        self.toast_timer.stop()
        if self.toast:
            w,self.toast=self.toast,None
            w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            w.setEnabled(False)
            def finish():
                w.close()
                w.deleteLater()
            motion.tween(w,'toast',w.windowOpacity(),0.,w.setWindowOpacity,'menu',finish,
                         QEasingCurve.Type.InCubic)

    def preview(self,row):
        self.hide_toast()
        w=self.toast=Surface(tr_text('Notification'),18,True)
        w.notice_id=row[0]
        w.setWindowFlag(flag.WindowDoesNotAcceptFocus)
        w.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        w.setFixedWidth(min(self.area.width()-32,370))
        col=box(w,m=14,g=5)
        line=box(h=True)
        title=label('',15,True)
        title.setText(title.fontMetrics().elidedText(row[1],Qt.TextElideMode.ElideRight,w.width()-85))
        line.addWidget(title,1)
        line.addWidget(btn('',self.hide_toast,tr_text('Hide banner'),'close',16))
        col.addLayout(line)
        if row[2] and pref.value('previewBody',True,type=bool):
            body=label(row[2][:140])
            body.setWordWrap(True)
            body.setMaximumHeight(62)
            col.addWidget(body)
        col.addWidget(btn(tr_text('Open notifications'),lambda:self.fly('notices')))
        w.adjustSize()
        w.move(self.area.right()-w.width()-16,self.area.y()+68)
        w.show()
        motion.tween(w,'toast',.3,1.,w.setWindowOpacity)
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
        clock_format='%H:%M' if pref.value('clock24',True,type=bool) else '%I:%M %p'
        self.clock.setText(time.strftime(clock_format))
        self.clock.setToolTip(time.strftime('%d.%m.%Y')+(tr_text('  ·  Unread: ') + f'{count}'))

    def notify(self,new):
        opened=self.popup and self.popup.isVisible()
        quiet=pref.value('focus',False,type=bool)
        from PyQt6 import sip
        switch=getattr(self.windows.get('settings'),'focus_switch',None)
        if switch is not None and not sip.isdeleted(switch):
            switch.blockSignals(True)
            switch.setChecked(quiet)
            switch.blockSignals(False)
            motion.tween(switch,"toggle",switch.position,float(quiet),switch.slide,"toggle")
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
            self.inbox.unread.clear()
            self.popup.refresh_notices()
            self.update_clock()
    def tick(self):
        self.timer.start(700 if DEV else 60050-int(time.time()*1000)%60000)
        self.activity_changed()
        if not self.dragging and self.pins!=available_pins():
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
                    motion.change_palette(Surface,update_style)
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
    QIcon.setThemeName('DriftLark')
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
