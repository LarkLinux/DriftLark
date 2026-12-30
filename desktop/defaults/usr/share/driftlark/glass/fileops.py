"""LarkFiles worker operations. Never merge folders or overwrite a destination."""
from larklocale import tr_text
import os
from pathlib import Path
import shutil
import stat

from PyQt6.QtCore import QThread, pyqtSignal


def search(folder,text,hidden=False):
    # Do not descend into symlink loops, mounted volumes or virtual filesystems.
    matches=[]
    for base,dirs,files in os.walk(folder,followlinks=False):
        root=Path(base)
        dirs[:]=[d for d in dirs if (hidden or not d.startswith('.')) and not (root/d).is_mount()]
        for name in dirs+files:
            if (hidden or not name.startswith('.')) and text in name.casefold():
                matches.append(root/name)
                if len(matches)==500:
                    return matches
    return matches


def destination(source, folder):
    target = folder / source.name
    if not source.name or not folder.is_dir():
        raise ValueError(str(source))
    if os.path.lexists(target):
        raise FileExistsError((tr_text('Already exists: ') + f'{target}'))
    if not source.is_symlink() and source.is_dir() and folder.resolve().is_relative_to(source.resolve()):
        raise ValueError(tr_text('Cannot place a folder inside itself'))
    return target


def exclusive_copy(source, target, progress=None):
    target = Path(target)
    if not stat.S_ISREG(os.lstat(source).st_mode):
        raise ValueError((tr_text('Unsupported file type: ') + f'{source}'))
    with open(source,'rb') as src, open(target,'xb') as dst:
        try:
            while block := src.read(1024*1024):
                dst.write(block)
                if progress:
                    progress(len(block))
            dst.flush()
        except OSError:
            if os.name=='posix' and os.path.samestat(os.fstat(dst.fileno()),target.lstat()):
                target.unlink()
            raise
    shutil.copystat(source,target)
    if os.name=='posix':
        target.chmod(target.stat().st_mode & 0o777)
    return target


def transfer(sources, folder, move=False):
    pairs = [(s,destination(s,folder)) for s in sources]
    if len({t for _,t in pairs}) != len(pairs):
        raise ValueError(tr_text('Duplicate names'))
    worker=QThread.currentThread()
    report=None
    if not move and isinstance(worker,Job):
        stats=[s.lstat() for s,_ in pairs]
        total=sum(s.st_size for s in stats)
        if total and all(stat.S_ISREG(s.st_mode) for s in stats):
            copied=last=0
            def report(count):
                nonlocal copied,last
                copied+=count
                level=min(1000,1000*copied//total)
                if level>last:
                    last=level
                    worker.progress.emit(level)
    for source,target in pairs:
        if move:
            from gi.repository import Gio
            src = Gio.File.new_for_path(str(source))
            dst = Gio.File.new_for_path(str(target))
            src.move(dst,Gio.FileCopyFlags.NOFOLLOW_SYMLINKS,None,None)
        elif source.is_symlink():
            target.symlink_to(os.readlink(source))
        elif source.is_dir():
            shutil.copytree(source,target,symlinks=True,copy_function=exclusive_copy)
        else:
            exclusive_copy(source,target,report)


def local_trash():
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home()/".local/share")/"Trash"


def local_entry(name):
    from urllib.parse import unquote_to_bytes
    root=local_trash()
    if not name or name in ('.','..') or '/' in name:
        raise ValueError('Invalid trash entry')
    source=root/'files'/name
    meta=root/'info'/(name+'.trashinfo')
    if not os.path.lexists(source) or meta.is_symlink() or not meta.is_file():
        raise ValueError('Missing trash entry')
    with meta.open('rb') as stream:
        lines=stream.read(65536).splitlines()
    if not lines or lines[0]!=b'[Trash Info]':
        raise ValueError('Invalid trash metadata')
    path=next((line[5:] for line in lines if line.startswith(b'Path=')),b'')
    original=os.fsdecode(unquote_to_bytes(path))
    if not os.path.isabs(original) or chr(0) in original or '..' in Path(original).parts:
        raise ValueError('Invalid original path')
    return source,meta,original


def include_local(rows):
    """GVfs may miss a newly trashed file when the previous name was reused."""
    from collections import Counter
    known=Counter(row[2] for row in rows)
    folder=local_trash()/'files'
    if folder.is_dir():
        for source in folder.iterdir():
            try:
                _,_,path=local_entry(source.name)
            except (OSError,ValueError):
                continue
            if known[path]:
                known[path]-=1
            else:
                rows.append((Path(path).name,'local-trash:'+source.name,path))
    return rows


def trash_entries():
    from gi.repository import Gio
    directory=Gio.File.new_for_uri("trash:///")
    listing=directory.enumerate_children("standard::name,standard::display-name,trash::orig-path",
                                         Gio.FileQueryInfoFlags.NOFOLLOW_SYMLINKS,None)
    rows=[]
    try:
        while True:
            info=listing.next_file(None)
            if not info:
                return include_local(rows)
            original=info.get_attribute_byte_string("trash::orig-path")
            rows.append((info.get_display_name(),listing.get_child(info).get_uri(),
                         os.fsdecode(original) if original else ""))
    finally:
        listing.close(None)


def restore(entries):
    from gi.repository import Gio
    for _,uri,original in entries:
        if uri.startswith('local-trash:'):
            source,meta,path=local_entry(uri.removeprefix('local-trash:'))
            if path!=original or os.path.lexists(original):
                raise ValueError((tr_text('Restoring would overwrite: ') + f'{original}'))
            Gio.File.new_for_path(str(source)).move(Gio.File.new_for_path(original),
                Gio.FileCopyFlags.NOFOLLOW_SYMLINKS,None,None)
            meta.unlink()
            continue
        item=Gio.File.new_for_uri(uri)
        if not uri.startswith("trash:///") or not os.path.isabs(original):
            raise ValueError(tr_text('Original folder unknown'))
        info=item.query_info("trash::orig-path",Gio.FileQueryInfoFlags.NOFOLLOW_SYMLINKS,None)
        path=info.get_attribute_byte_string("trash::orig-path")
        if not path or os.fsdecode(path)!=original or os.path.lexists(original):
            raise ValueError((tr_text('Restoring would overwrite: ') + f'{original}'))
        item.move(Gio.File.new_for_path(original),Gio.FileCopyFlags.NOFOLLOW_SYMLINKS,None,None)


def discard(paths):
    from gi.repository import Gio
    for path in paths:
        Gio.File.new_for_path(str(path)).trash(None)


class Job(QThread):
    progress=pyqtSignal(int)
    done=pyqtSignal(object,str)

    def __init__(self,parent,task):
        super().__init__(parent)
        self.task=task

    def run(self):
        try:
            result=self.task()
        except Exception as error:
            self.done.emit(None,str(error))
        else:
            self.done.emit(result,"")
