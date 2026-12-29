"""Run inside the graphical session with the LarkTerminal package installed."""
import os
from pathlib import Path
import sys
import tempfile
import time

sys.path.insert(0,'/usr/share/driftlark/glass')
from terminal import Gtk, Terminal, GLib


def wait(condition):
    deadline=time.monotonic()+8
    while not condition():
        if time.monotonic()>deadline:
            raise TimeoutError('VTE did not reach expected state')
        GLib.MainContext.default().iteration(False)
        time.sleep(.01)


with tempfile.TemporaryDirectory(prefix='terminal test ') as folder:
    path=Path(folder)
    command=['/usr/bin/python3','-c',
        'import sys,os;assert sys.stdin.isatty();open("value","w").write(sys.argv[1])',
        'literal $HOME; & тест']
    window=Terminal(folder,command,True)
    wait(lambda:(path/'value').is_file() and window.current().pid==0)
    assert (path/'value').read_text() == command[-1]
    window.new(folder)
    wait(lambda:window.current().pid>0)
    current=window.current()
    label=window.tabs.get_tab_label(current).get_children()[0]
    wait(lambda:window.current().term.get_pty() is not None)
    current.term.feed(b'\x1b]0;Glass tab\x07')
    wait(lambda:label.get_text()=='Glass tab')
    pid=window.current().pid
    assert os.readlink(f'/proc/{pid}/cwd')==folder
    window.new()
    wait(lambda:window.current().pid not in (0,pid))
    assert len(window.tabs)==3
    assert os.readlink(f'/proc/{window.current().pid}/cwd')==folder
    window.current().term.feed_child(b'exit\n')
    wait(lambda:len(window.tabs)==2)
    assert window.current().pid==pid
    window.current().term.feed_child(b'exit\n')
    wait(lambda:len(window.tabs)==1)
    GLib.idle_add(window.destroy)
    Gtk.main()
    print('PASS: PTY, literal argv, hold, working directory, tabs, exit')
