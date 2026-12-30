"""Event-driven KWin window status and MPRIS transport state."""
from pathlib import Path
from gi.repository import Gio,GLib
from urllib.parse import unquote

PLAYER='org.mpris.MediaPlayer2.Player'
PREFIX='org.mpris.MediaPlayer2.'
PATH='/org/mpris/MediaPlayer2'
ALIASES={
    'org.driftlark.terminal':'terminal','larkterminal':'terminal',
    'firefox':'web','firefox-esr':'web','org.mozilla.firefox':'web',
    'kate':'notes','org.kde.kate':'notes',
    'gwenview':'gallery','org.kde.gwenview':'gallery','vlc':'music','org.videolan.vlc':'music',
}


def match(names):
    for name in names:
        key=ALIASES.get(name.lower().removesuffix('.desktop'))
        if key:
            return key


def track_title(meta,player):
    title=str(meta.get('xesam:title') or '').strip()
    if title:
        return title
    url=str(meta.get('xesam:url') or '')
    if url.startswith('file:///'):
        stem=Path(unquote(url.split('?',1)[0].split('#',1)[0])).stem
        if stem:
            return stem
    return 'VLC' if player=='vlc' else player


def watch_kwin(shell):
    conn=Gio.bus_get_sync(Gio.BusType.SESSION,None)
    def ready(bus,name,owner):
        shell.kwin_owner=owner
        from PyQt6.QtWidgets import QApplication
        if QApplication.platformName()=='xcb':
            from panels import request_all_desktops
            for panel in shell.panels:
                request_all_desktops(int(panel.winId()))
        def run(path,method,args=None):
            iface='org.kde.kwin.Scripting' if path=='/Scripting' else 'org.kde.kwin.Script'
            return conn.call_sync(owner,path,iface,method,args,None,Gio.DBusCallFlags.NONE,1500,None)
        try:
            key='driftlark-dock'
            run('/Scripting','unloadScript',GLib.Variant('(s)',(key,)))
            script=str(Path(__file__).with_name('dock.js'))
            ident=run('/Scripting','loadScript',GLib.Variant('(ss)',(script,key))).unpack()[0]
            if ident>=0:
                conn.call(owner,'/Scripting/Script'+str(ident),'org.kde.kwin.Script',
                          'run',None,None,Gio.DBusCallFlags.NONE,3000,None,None)
        except GLib.Error as error:
            print('KWin dock integration:',error)
    def gone(*args):
        shell.kwin_owner=None
        shell.pending_actions.clear()
        shell.window_state('[[],[]]')
    return Gio.bus_watch_name_on_connection(conn,'org.kde.KWin',Gio.BusNameWatcherFlags.NONE,ready,gone)


class Players:
    def __init__(self,changed):
        self.changed=changed
        self.proxies={}
        self.current=None
        self.bus=Gio.bus_get_sync(Gio.BusType.SESSION,None)
        self.watch=self.bus.signal_subscribe('org.freedesktop.DBus','org.freedesktop.DBus',
            'NameOwnerChanged','/org/freedesktop/DBus',None,Gio.DBusSignalFlags.NONE,self.owner)
        names=self.bus.call_sync('org.freedesktop.DBus','/org/freedesktop/DBus',
            'org.freedesktop.DBus','ListNames',None,None,Gio.DBusCallFlags.NONE,1500,None).unpack()[0]
        for name in names:
            if name.startswith(PREFIX):
                self.attach(name)

    def owner(self,bus,sender,path,interface,signal,params):
        name,old,new=params.unpack()
        if name.startswith(PREFIX):
            self.proxies.pop(name,None)
            if new:
                self.attach(name)
            self.refresh()

    def attach(self,name):
        token=object()
        self.proxies[name]=token
        def ready(source,result):
            try:
                proxy=Gio.DBusProxy.new_finish(result)
            except GLib.Error:
                return
            if self.proxies.get(name) is token:
                self.proxies[name]=proxy
                proxy.connect('g-properties-changed',self.refresh)
                self.refresh()
        Gio.DBusProxy.new(self.bus,Gio.DBusProxyFlags.DO_NOT_AUTO_START |
            Gio.DBusProxyFlags.GET_INVALIDATED_PROPERTIES,None,name,PATH,PLAYER,None,ready)

    def refresh(self,*args):
        sessions=[]
        for name,proxy in self.proxies.items():
            if not isinstance(proxy,Gio.DBusProxy):
                continue
            def get(key,default=None):
                value=proxy.get_cached_property(key)
                return value.unpack() if value is not None else default
            status=get('PlaybackStatus')
            if status not in ('Playing','Paused'):
                continue
            meta=get('Metadata') or {}
            player=name[len(PREFIX):].split('.')[0]
            title=track_title(meta,player)
            playing=status=='Playing'
            flags=tuple(bool(get('CanControl',True) and get(prop,False)) for prop in
                        ('CanGoPrevious','CanPause' if playing else 'CanPlay','CanGoNext'))
            sessions.append((name,playing,title,flags,match([player])))
        current=next((s for s in sessions if s[1]),sessions[0] if sessions else None)
        if current!=self.current:
            self.current=current
            self.changed()

    def invoke(self,method):
        if self.current:
            proxy=self.proxies.get(self.current[0])
            if isinstance(proxy,Gio.DBusProxy):
                proxy.call(method,None,Gio.DBusCallFlags.NO_AUTO_START,2000,None,None)
