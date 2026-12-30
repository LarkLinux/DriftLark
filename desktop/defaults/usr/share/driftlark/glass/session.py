"""Session integration. Read and update real desktop state over the user's D-Bus."""
from larklocale import tr_text
import time
from gi.repository import Gio,GLib
from style import *
from PyQt6.QtDBus import QDBusConnection,QDBusMessage

bus=QDBusConnection.sessionBus()
def call(service,path,interface,method,*args,read=False):
    m=QDBusMessage.createMethodCall(service,path,interface,method)
    if args:
        m.setArguments(list(args))
    if read:
        reply=bus.call(m,timeout=1300)
        return reply.arguments()[0] if reply.type()!=QDBusMessage.MessageType.ErrorMessage and reply.arguments() else None
    bus.asyncCall(m)

def property_value(service,path,iface,name):
    return call(service,path,'org.freedesktop.DBus.Properties','Get',iface,name,read=True)

def plasma(js):
    call('org.kde.plasmashell','/PlasmaShell','org.kde.PlasmaShell','evaluateScript',js)

def workspace(number):
    call('org.kde.KWin','/KWin','org.kde.KWin','setCurrentDesktop',number)

def lock_screen():
    call('org.freedesktop.ScreenSaver','/ScreenSaver','org.freedesktop.ScreenSaver','Lock')

def power():
    call('org.kde.LogoutPrompt','/LogoutPrompt','org.kde.LogoutPrompt','promptAll')

def applications():
    return sorted([a for a in Gio.AppInfo.get_all() if a.should_show()],key=lambda a:a.get_display_name().casefold())

def launch(app):
    try:
        app.launch([],None)
    except GLib.Error as e:
        QMessageBox.warning(None,tr_text('Applications'),str(e))

def players():
    return [s for s in bus.interface().registeredServiceNames().value() if s.startswith('org.mpris.MediaPlayer2.')]

class Inbox:
    """Freedesktop notification server when the desktop has no existing owner."""
    service='org.freedesktop.Notifications'
    path='/org/freedesktop/Notifications'
    def __init__(self,on_change):
        self.changed=on_change
        self.rows=[]
        self.last=0
        self.unread=set()
        self.timers={}
        self.duration=-1
        self.conn=Gio.bus_get_sync(Gio.BusType.SESSION,None)
        self.owner=False
        self.cookie=None
        self.node=Gio.DBusNodeInfo.new_for_xml('''<node><interface name="org.freedesktop.Notifications">
        <method name="GetCapabilities"><arg type="as" direction="out"/></method>
        <method name="GetServerInformation"><arg type="s" direction="out"/><arg type="s" direction="out"/><arg type="s" direction="out"/><arg type="s" direction="out"/></method>
        <method name="CloseNotification"><arg type="u" direction="in"/></method>
        <method name="Notify"><arg type="s" direction="in"/><arg type="u" direction="in"/><arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="as" direction="in"/><arg type="a{sv}" direction="in"/><arg type="i" direction="in"/><arg type="u" direction="out"/></method>
        <signal name="NotificationClosed"><arg type="u"/><arg type="u"/></signal>
        <signal name="ActionInvoked"><arg type="u"/><arg type="s"/></signal>
        </interface></node>''')
        self.conn.register_object(self.path,self.node.interfaces[0],self.message,None,None)
        self.handle=Gio.bus_own_name_on_connection(self.conn,self.service,Gio.BusNameOwnerFlags.NONE,self.acquired,self.lost)
        self.mounts=Gio.VolumeMonitor.get()
        self.mounts.connect('mount-added',lambda _,m:self.add(tr_text('Drive connected'),m.get_name(),'drive-removable-media'))
        watch=self.node_xml()
        self.watcher=Gio.DBusNodeInfo.new_for_xml(watch)
        self.conn.register_object('/NotificationWatcher',self.watcher.interfaces[0],self.mirrored,None,None)
    def node_xml(self):
        return """<node><interface name="org.kde.NotificationWatcher"><method name="Notify">
        <arg type="u"/><arg type="s"/><arg type="u"/><arg type="s"/><arg type="s"/><arg type="s"/>
        <arg type="as"/><arg type="a{sv}"/><arg type="i"/></method>
        <method name="CloseNotification"><arg type="u"/></method></interface></node>"""
    def mirrored(self,conn,sender,path,iface,method,params,inv):
        if method=='Notify':
            ident,name,repl,ico,title,body,actions,_,_=params.unpack()
            self.add(title or name,body,ico,-ident,actions)
        elif method=='CloseNotification':
            self.close(-params.unpack()[0],3)
        inv.return_value(None)
    def acquired(self,*args):
        self.owner=True
        print('Notification service ready')
    def lost(self,*args):
        self.owner=False
        self.conn.call(self.service,self.path,'org.kde.NotificationManager','RegisterWatcher',None,None,Gio.DBusCallFlags.NONE,5000,None,None)
        print('Using Plasma notification watcher')
        if pref.value('focus',False,type=bool):
            self.focus(True)
    def focus(self,enabled):
        pref.setValue('focus',enabled)
        pref.sync()
        self.changed(False)
        if self.owner:
            return
        try:
            if enabled and self.cookie is None:
                args=GLib.Variant('(ssa{sv})',('driftlark-glass',tr_text('Focus'),{}))
                result=self.conn.call_sync(self.service,self.path,self.service,'Inhibit',args,None,Gio.DBusCallFlags.NONE,1500,None)
                self.cookie=result.unpack()[0]
            elif not enabled and self.cookie is not None:
                self.conn.call(self.service,self.path,self.service,'UnInhibit',GLib.Variant('(u)',(self.cookie,)),None,Gio.DBusCallFlags.NONE,1500,None,None)
                self.cookie=None
        except GLib.Error:
            print('Plasma focus unavailable')
    def test_delivery(self):
        args=GLib.Variant('(susssasa{sv}i)',('Driftlark Dev',0,'folder',tr_text('Test notification'),tr_text('Desktop notifications are working.'),[],{},3000))
        self.conn.call(self.service,self.path,self.service,'Notify',args,None,Gio.DBusCallFlags.NONE,3000,None,None)

    def message(self,conn,sender,path,iface,method,params,inv):
        if method=='GetCapabilities':
            inv.return_value(GLib.Variant('(as)',(['body','actions'],)))
        elif method=='GetServerInformation':
            inv.return_value(GLib.Variant('(ssss)',('Driftlark','Driftlark','1.0','1.2')))
        elif method=='CloseNotification':
            ident=params.unpack()[0]
            if any(r[0]==ident and r[6]==sender for r in self.rows):
                self.close(ident,3)
            inv.return_value(None)
        else:
            name,repl,ico,title,body,actions,hints,timeout=params.unpack()
            ident=self.add(title or name,body,ico,repl,actions,sender,timeout)
            if hints.get('transient') and timeout!=0:
                timer=self.timers[ident]=QTimer()
                timer.setSingleShot(True)
                timer.timeout.connect(lambda:self.close(ident,1))
                timer.start(timeout if timeout>0 else 6000)
            inv.return_value(GLib.Variant('(u)',(ident,)))
    def add(self,title,text,ico='',repl=0,actions=(),sender=None,timeout=-1):
        self.duration=timeout
        if repl>=0 and not any(r[0]==repl and sender==r[6] for r in self.rows):
            self.last+=1
            repl=self.last
        self.cancel_timer(repl)
        self.unread.add(repl)
        self.rows=[r for r in self.rows if r[0]!=repl]
        self.rows.insert(0,(repl,title[:100],text[:400],ico,time.strftime('%H:%M'),list(zip(actions[::2],actions[1::2])),sender))
        if len(self.rows)>60:
            self.close(self.rows[-1][0],1,False)
        self.changed(True)
        return repl
    def cancel_timer(self,ident):
        timer=self.timers.pop(ident,None)
        if timer:
            timer.stop()
            timer.deleteLater()

    def clear_all(self):
        for row in list(self.rows):
            self.close(row[0],2,False)
        self.changed(False)

    def close(self,ident,reason=2,refresh=True):
        self.cancel_timer(ident)
        self.unread.discard(ident)
        for r in self.rows:
            if r[0]==ident and r[6]:
                self.conn.emit_signal(r[6],self.path,self.service,'NotificationClosed',GLib.Variant('(uu)',(ident,reason)))
        self.rows=[r for r in self.rows if r[0]!=ident]
        if refresh:
            self.changed(False)
    def act(self,r,key):
        if r[0]<0:
            self.conn.call(self.service,self.path,'org.kde.NotificationManager','InvokeAction',GLib.Variant('(us)',(-r[0],key)),None,Gio.DBusCallFlags.NONE,3000,None,None)
        else:
            self.conn.emit_signal(r[6],self.path,self.service,'ActionInvoked',GLib.Variant('(us)',(r[0],key)))
        self.close(r[0])


def dev_wm():
    # Support an already running nightly6 preview booted before kwin-x11 was staged.
    import shutil
    if 'org.kde.KWin' in bus.interface().registeredServiceNames().value():
        return
    exe=Path(shutil.which('kwin_x11') or Path.home()/'.local/share/driftlark/dev-kwin/usr/bin/kwin_x11')
    if exe.is_file():
        subprocess.Popen([str(exe)],env=dict(os.environ,KWIN_COMPOSE='N'),start_new_session=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)

def workspaces():
    conn=Gio.bus_get_sync(Gio.BusType.SESSION,None)
    args=GLib.Variant('(s)',('org.kde.KWin.VirtualDesktopManager',))
    try:
        data=conn.call_sync('org.kde.KWin','/VirtualDesktopManager','org.freedesktop.DBus.Properties','GetAll',args,None,Gio.DBusCallFlags.NONE,1200,None).unpack()[0]
        return [item[1] for item in data['desktops']],data['current']
    except (GLib.Error,KeyError,IndexError):
        return [],None

def add_space(position):
    args=GLib.Variant('(us)',(position,tr_text('Desktop ')+str(position+1)))
    Gio.bus_get_sync(Gio.BusType.SESSION,None).call(
        'org.kde.KWin','/VirtualDesktopManager','org.kde.KWin.VirtualDesktopManager',
        'createDesktop',args,None,Gio.DBusCallFlags.NONE,1200,None,None)

def set_space(uid):
    args=GLib.Variant('(ssv)',('org.kde.KWin.VirtualDesktopManager','current',GLib.Variant('s',uid)))
    Gio.bus_get_sync(Gio.BusType.SESSION,None).call('org.kde.KWin','/VirtualDesktopManager','org.freedesktop.DBus.Properties','Set',args,None,Gio.DBusCallFlags.NONE,1200,None,None)

def remove_space(uid):
    ids,_=workspaces()
    if uid in ids and len(ids)>1:
        Gio.bus_get_sync(Gio.BusType.SESSION,None).call(
            'org.kde.KWin','/VirtualDesktopManager','org.kde.KWin.VirtualDesktopManager',
            'removeDesktop',GLib.Variant('(s)',(uid,)),None,Gio.DBusCallFlags.NONE,1200,None,None)
