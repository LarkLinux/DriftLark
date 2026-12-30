#!/usr/bin/python3
"""LarkTerminal — GTK/VTE frontend for the DriftLark desktop."""
from larklocale import tr_text
import argparse
import configparser
import os
from pathlib import Path
import pwd
import sys
import gi

gi.require_version('Gdk','3.0')
gi.require_version('Gtk','3.0')
gi.require_version('Vte','2.91')
from gi.repository import Gdk,GLib,Gtk,Pango,Vte

CSS=b"""
window.lark, notebook, notebook stack {background:#091329; color:#e7f2ff;}
headerbar {background:linear-gradient(110deg,#152440,#223c5b);color:#eef8ff;
    border-bottom:1px solid #42597a;min-height:44px;box-shadow:none;}
headerbar button, tab button {background:transparent;color:#ddedff;
    border:none;box-shadow:none;min-width:24px;min-height:24px;padding:3px;}
headerbar button:hover,tab button:hover {background:rgba(153,207,255,.17);}
button:focus {outline:1px solid #65dfff;}
#traffic {padding:0;min-width:24px;min-height:28px;}
#traffic label {font-size:17px;}
notebook header {background:#11203a;border:0;}
tab {color:#a1b5d3;min-height:32px;padding:0 12px;}
tab:checked {background:#203858;color:#fafcff;box-shadow:inset 0 -2px #55deff;}
vte-terminal {padding:12px;}
scrollbar {background:#091329;}
scrollbar slider {background:#516683;}
"""


def terminal_css():
    config=configparser.ConfigParser(interpolation=None)
    try:
        config.read(Path(GLib.get_user_config_dir())/"Driftlark"/"Glass.conf")
        prefs=config["General"] if config.has_section("General") else {}
        enabled=(Gtk.Settings.get_default().get_property("gtk-enable-animations")
                 and prefs.get("animations","true")!="false"
                 and prefs.get("reduced")!="true" and prefs.get("profile")!="Performance")
        speed=max(50,min(200,int(prefs.get("speed","100"))))
    except (configparser.Error,ValueError,OSError):
        enabled=False
    duration=round(12000/speed) if enabled else 0
    return CSS+("""
headerbar button, tab, tab button, scrollbar slider {
    transition: background-color %dms ease-out, color %dms ease-out, box-shadow %dms ease-out;
}
headerbar button:active, tab button:active {background-color:rgba(90,211,255,.3);}
tab:hover:not(:checked) {background-color:#182f4e;color:#daeefe;}
scrollbar slider:hover {background-color:#719fc9;}
""" % (duration,duration,duration)).encode()


def color(value):
    result=Gdk.RGBA()
    result.parse(value)
    return result


class Terminal(Gtk.Window):
    def __init__(self,folder,argv,hold):
        super().__init__(title='LarkTerminal')
        screen=Gdk.Display.get_default().get_monitor(0).get_workarea()
        self.set_default_size(min(890,max(360,screen.width-100)),min(550,max(220,screen.height-180)))
        self.set_icon_name('utilities-terminal')
        self.get_style_context().add_class('lark')
        css=Gtk.CssProvider()
        css.load_from_data(terminal_css())
        Gtk.StyleContext.add_provider_for_screen(self.get_screen(),css,600)
        self.tabs=Gtk.Notebook(scrollable=True,show_border=False)
        self.tabs.connect('switch-page',lambda _,page,i:GLib.idle_add(self.focus_tab))
        self.add(self.tabs)
        bar=Gtk.HeaderBar(title='LarkTerminal',show_close_button=False)
        self.set_titlebar(bar)
        lights=Gtk.Box()
        bar.pack_start(lights)
        for tip,ink,action in [(tr_text('Close'),'#ff7471',self.close),(tr_text('Minimize'),'#ffcb58',self.iconify),
                               (tr_text('Maximize'), '#50da99',self.toggle_size)]:
            b=Gtk.Button()
            b.set_name('traffic')
            dot=Gtk.Label()
            dot.set_markup('<span foreground="'+ink+'">●</span>')
            b.add(dot)
            b.set_tooltip_text(tip)
            b.get_accessible().set_name(tip)
            b.connect('clicked',lambda _,fn=action:fn())
            lights.add(b)
        for icon,tip,fn in [('list-add-symbolic',tr_text('New tab  Ctrl+Shift+T'),self.new),
                            ('edit-paste-symbolic',tr_text('Paste  Ctrl+Shift+V'),self.paste),
                            ('edit-copy-symbolic',tr_text('Copy  Ctrl+Shift+C'),self.copy)]:
            bar.pack_end(self.button(icon,tip,fn))
        self.connect('key-press-event',self.key)
        self.connect('delete-event',lambda *_:not self.confirm(list(self.tabs)))
        self.connect('destroy',lambda *_:Gtk.main_quit())
        self.new(folder,argv,hold)
        self.show_all()

    def button(self,icon,tip,fn):
        b=Gtk.Button.new_from_icon_name(icon,Gtk.IconSize.MENU)
        b.set_tooltip_text(tip)
        b.get_accessible().set_name(tip)
        b.connect('clicked',lambda _:fn())
        return b

    def toggle_size(self):
        self.unmaximize() if self.is_maximized() else self.maximize()

    def current(self):
        return self.tabs.get_nth_page(self.tabs.get_current_page())

    def focus_tab(self):
        if self.current():
            self.current().term.grab_focus()
        return False

    def copy(self):
        self.current().term.copy_clipboard_format(Vte.Format.TEXT)

    def paste(self):
        self.current().term.paste_clipboard()

    def key(self,_,event):
        mask=Gtk.accelerator_get_default_mod_mask()
        mods=event.state & mask
        ctrl=Gdk.ModifierType.CONTROL_MASK
        shift=Gdk.ModifierType.SHIFT_MASK
        key=(Gdk.keyval_name(event.keyval) or '').lower()
        if mods==ctrl|shift:
            action={'t':self.new,'w':lambda:self.close_tab(self.current()),
                    'c':self.copy,'v':self.paste}.get(key)
            if action:
                action()
                return True
        if mods==ctrl and key in ('page_up','page_down'):
            self.tabs.set_current_page((self.tabs.get_current_page()+(1 if key=='page_down' else -1))%len(self.tabs))
            return True
        if mods in (ctrl,ctrl|shift) and key in ('equal','plus','minus','0'):
            term=self.current().term
            scale=term.get_font_scale()+(-.1 if key=='minus' else .1)
            term.set_font_scale(1.0 if key=='0' else min(2.5,max(.65,scale)))
            return True
        return False

    def new(self,folder=None,argv=None,hold=False):
        if not folder and self.current():
            try:
                folder=os.readlink('/proc/%d/cwd'%self.current().pid)
            except OSError:
                pass
        if not folder or not os.path.isdir(folder):
            folder=str(Path.home())
        page=Gtk.Box()
        page.pid=0
        page.custom=bool(argv)
        term=page.term=Vte.Terminal()
        term.set_font(Pango.FontDescription('Noto Sans Mono 11'))
        term.set_scrollback_lines(5000)
        palette=['#202e45','#ff8589','#70e1a1','#ffd486','#79b6ff','#d89cfb','#59d8e7','#d9e6fa',
                 '#8197b5','#ffa09b','#9df2b9','#ffe59e','#9ccaff','#ecb9ff','#87edff','#ffffff']
        term.set_colors(color('#e0edff'),color('#091329'),[color(ink) for ink in palette])
        term.set_color_cursor(color('#52defa'))
        term.set_scroll_on_keystroke(True)
        term.set_scroll_on_output(False)
        page.pack_start(term,True,True,0)
        page.add(Gtk.Scrollbar(orientation=Gtk.Orientation.VERTICAL,adjustment=term.get_vadjustment()))
        tab=Gtk.Box(spacing=6)
        title=Gtk.Label(label=Path(folder).name or '/',ellipsize=Pango.EllipsizeMode.END,width_chars=16,max_width_chars=24)
        tab.add(title)
        tab.add(self.button('window-close-symbolic',tr_text('Close tab'),lambda:self.close_tab(page)))
        tab.show_all()
        page.show_all()
        self.tabs.append_page(page,tab)
        self.tabs.set_tab_reorderable(page,True)
        self.tabs.set_current_page(-1)
        self.tabs.set_show_tabs(len(self.tabs)>1)
        def rename(widget,*_):
            text=widget.get_termprop_string(Vte.TERMPROP_XTERM_TITLE)
            if isinstance(text,tuple):
                text=text[0]
            if text:
                title.set_text(text[:120])
                title.set_tooltip_text(text[:300])
        term.connect('termprop-changed::'+Vte.TERMPROP_XTERM_TITLE,rename)
        def spawned(widget,pid,error,*_):
            if widget is None or self.tabs.page_num(page)<0:
                return
            if error:
                title.set_text(tr_text('Launch failed'))
                term.feed((tr_text('Could not start the process.\n\n')).encode())
                print(error,file=sys.stderr)
            else:
                page.pid=pid
        def exited(widget,status):
            page.pid=0
            if hold:
                code=os.waitstatus_to_exitcode(status)
                widget.feed((tr_text('\n\nProcess exited with code ') + f'{code}' + '\r\n').encode())
                widget.set_input_enabled(False)
            else:
                self.close_tab(page)
        term.connect('child-exited',exited)
        shell=pwd.getpwuid(os.getuid()).pw_shell or '/bin/sh'
        term.spawn_async(Vte.PtyFlags.DEFAULT,folder,argv or [shell],None,
                         GLib.SpawnFlags.SEARCH_PATH,None,None,-1,None,spawned,None)

    def confirm(self,pages):
        for page in pages:
            if not page.pid:
                continue
            try:
                if not page.custom and os.tcgetpgrp(page.term.get_pty().get_fd())==page.pid:
                    continue
            except (OSError,AttributeError):
                pass
            dlg=Gtk.MessageDialog(transient_for=self,modal=True,message_type=Gtk.MessageType.WARNING,
                text=tr_text('Close the terminal and stop the running process?'))
            dlg.add_buttons(tr_text('Cancel'),Gtk.ResponseType.CANCEL,tr_text('Close'),Gtk.ResponseType.OK)
            dlg.set_default_response(Gtk.ResponseType.CANCEL)
            answer=dlg.run()
            dlg.destroy()
            return answer==Gtk.ResponseType.OK
        return True

    def close_tab(self,page):
        idx=self.tabs.page_num(page)
        if idx<0 or not self.confirm([page]):
            return
        self.tabs.remove_page(idx)
        page.destroy()
        if not len(self.tabs):
            self.destroy()
        else:
            self.tabs.set_show_tabs(len(self.tabs)>1)


if __name__=='__main__':
    parser=argparse.ArgumentParser(prog='larkterminal')
    parser.add_argument('--workdir',default=os.getcwd())
    parser.add_argument('--hold',action='store_true')
    parser.add_argument('-e','--execute',nargs=argparse.REMAINDER)
    args=parser.parse_args()
    if args.execute==[] or not os.path.isdir(args.workdir):
        parser.error('Provide a valid directory and command')
    GLib.set_prgname('org.driftlark.Terminal')
    GLib.set_application_name('LarkTerminal')
    window=Terminal(os.path.abspath(args.workdir),args.execute,args.hold)
    Gtk.main()
