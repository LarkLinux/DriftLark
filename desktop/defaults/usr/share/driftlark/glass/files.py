"""Home and directory browser using actual XDG paths and native file operations."""
import shutil
import fileops
from PyQt6.QtWidgets import QAbstractItemView, QTabBar
from PyQt6.QtCore import QMimeDatabase
from PyQt6.QtWidgets import QListWidget,QListWidgetItem,QListView
from PyQt6.QtCore import QFileSystemWatcher,QStandardPaths,QMimeData
from PyQt6.QtWidgets import QFileIconProvider
from PyQt6.QtCore import QFileInfo
from PyQt6.QtGui import QImageReader
import xml.etree.ElementTree as ET
from style import *
from art import icon

home=Path.home()
dirs={}
for key,caption in [('Documents','Документы'),('Download','Загрузки'),('Pictures','Изображения'),('Music','Музыка'),('Movies','Видео'),('Desktop','Рабочий стол'),('PublicShare','Общедоступные'),('Templates','Шаблоны')]:
    if not hasattr(QStandardPaths.StandardLocation,key+'Location'):
        continue
    dest=QStandardPaths.writableLocation(getattr(QStandardPaths.StandardLocation,key+'Location'))
    if dest and Path(dest)!=home:
        dirs[Path(dest)]=caption

class DirectoryList(QListWidget):
    """Export file URLs and accept copies. Never delete an external drag source."""
    def __init__(self,view):
        super().__init__()
        self.view=view
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDefaultDropAction(Qt.DropAction.CopyAction)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)

    def startDrag(self,actions):
        if self.view.in_trash:
            return
        from PyQt6.QtGui import QDrag
        data=QMimeData()
        data.setUrls([QUrl.fromLocalFile(i.toolTip()) for i in self.view.selected()])
        drag=QDrag(self)
        drag.setMimeData(data)
        drag.exec(Qt.DropAction.CopyAction)
        drag.deleteLater()

    def dragEnterEvent(self,event):
        if (not self.view.in_trash and not self.view.recent_mode and event.mimeData().hasUrls()
                and event.possibleActions() & Qt.DropAction.CopyAction
                and all(u.isLocalFile() for u in event.mimeData().urls())):
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
        else:
            event.ignore()

    def dragMoveEvent(self,event):
        self.dragEnterEvent(event)

    def dropEvent(self,event):
        self.dragEnterEvent(event)
        if not event.isAccepted():
            return
        target=self.itemAt(event.position().toPoint())
        folder=Path(target.toolTip()) if target else self.view.folder
        if not folder.is_dir():
            folder=self.view.folder
        sources=[Path(url.toLocalFile()) for url in event.mimeData().urls()]
        self.view.run_job(lambda:fileops.transfer(sources,folder))


class Files(Window):
    def __init__(self):
        super().__init__('Файлы',icon('files'))
        self.setAcceptDrops(True)
        self.folder=home
        self.history=[]
        self.index=-1
        self.job=None
        self.order=pref.value('files/order','name')
        self.in_trash=False
        self.recent_mode=False
        self.cut_urls=[]
        self.tabs=QTabBar()
        self.tabs.setExpanding(False)
        self.tabs.setUsesScrollButtons(True)
        self.tabs.setElideMode(Qt.TextElideMode.ElideMiddle)
        self.tabs.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed)
        self.tabs.setTabsClosable(True)
        self.tabs.setDocumentMode(True)
        self.tabs.setStyleSheet("QTabBar::tab{padding:6px 12px;border-radius:9px} QTabBar::tab:selected{background:rgba(97,172,235,68)}")
        self.tabs.currentChanged.connect(self.activate_tab)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.hide()
        self.grid=pref.value('files/grid',True,type=bool)
        self.hidden=pref.value('files/hidden',False,type=bool)
        self.provider=QFileIconProvider()
        self.links={}
        for path,text,sym in [(home,'Домашняя','user-home'),*[(p,dirs[p],'folder') for p in dirs if p.exists() and p.name not in ('Public','Templates')]]:
            self.links[path]=self.link(text,sym,lambda p=path:self.open(p))
            self.links[path].setCheckable(True)
        self.link('Недавние','document-open-recent',self.recent)
        self.link('Корзина','user-trash',self.show_trash)
        self.nav.addStretch()
        self.drive=self.link('Накопители','drive-harddisk',self.volumes)
        self.back=btn('',lambda:self.go(-1),'Назад','back',18)
        self.forward=btn('',lambda:self.go(1),'Вперёд','forward',18)
        self.address=QLineEdit()
        self.address.setAccessibleName('Путь к папке')
        self.address.returnPressed.connect(self.navigate)
        self.mode=btn('',self.switch,'Список или плитки','list',18)
        for b in [self.back,self.forward,btn('',lambda:self.open(self.folder.parent),'На уровень выше','up',18),self.address,self.mode]:
            self.tools.addWidget(b)
        self.tools.addWidget(btn('',lambda:self.new_tab(self.folder),'Новая вкладка','new-tab',18))
        self.tools.addWidget(btn('',self.actions,'Действия','more',18))
        self.body.addWidget(self.tabs)
        sub=box(h=True)
        self.heading=label('',19,True)
        self.heading.setMaximumWidth(210)
        sub.addWidget(self.heading)
        sub.addStretch()
        self.query=QLineEdit()
        self.query.setPlaceholderText('Поиск в папке')
        self.query.setMaximumWidth(185)
        self.query.setClearButtonEnabled(True)
        self.query.textChanged.connect(self.filter)
        self.query.setToolTip('Enter — искать также во вложенных папках')
        self.query.returnPressed.connect(self.search_tree)
        self.searching=False
        sub.addWidget(self.query)
        sub.addWidget(btn('Папка',self.mkdir,'Новая папка','folder-add',18))
        self.heading.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        sub.setStretch(0,3)
        self.body.addLayout(sub)
        self.items=DirectoryList(self)
        self.items.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.items.setStyleSheet('QListWidget{border:0;outline:0} QListWidget::item{padding:4px;border-radius:10px} QListWidget::item:selected{background:rgba(66,169,255,80)} QListWidget::item:hover{background:rgba(102,171,239,50)}')
        self.items.setResizeMode(QListView.ResizeMode.Adjust)
        self.items.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.items.setWordWrap(False)
        self.items.itemActivated.connect(self.activate)
        self.items.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.items.customContextMenuRequested.connect(self.context)
        self.body.addWidget(self.items,1)
        self.empty=label('',16)
        self.empty.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.empty.customContextMenuRequested.connect(lambda pos:self.actions())
        self.empty.setAlignment(align.AlignCenter)
        self.body.addWidget(self.empty,1)
        self.status=label('',12)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.heading.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        self.status.setMaximumHeight(44)
        self.status.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        self.body.addWidget(self.status)
        self.watch=QFileSystemWatcher(self)
        self.watch.directoryChanged.connect(self.changed)
        for key,fn in [('Ctrl+L',lambda:(self.address.setFocus(),self.address.selectAll())),('Alt+Right',lambda:self.go(1)),('Alt+Up',lambda:self.open(self.folder.parent)),('Ctrl+F',self.query.setFocus),('Alt+Left',lambda:self.go(-1)),('Ctrl+H',self.dotfiles),('Ctrl+Shift+N',self.mkdir),('Ctrl+N',self.new_file),('F5',self.reload),('F2',self.rename),('Ctrl+C',self.copy),('Ctrl+X',lambda:self.copy(True)),('Ctrl+V',self.paste),
                       ('Delete',self.trash_selection),('Alt+Return',self.properties),
                       ('Ctrl+T',lambda:self.new_tab(self.folder)),('Ctrl+Shift+W',lambda:self.close_tab(self.tabs.currentIndex())),
                       ('Ctrl+Tab',lambda:self.tabs.setCurrentIndex((self.tabs.currentIndex()+1)%self.tabs.count()))]:
            QShortcut(QKeySequence(key),self,activated=fn)
        for shortcut in self.findChildren(QShortcut):
            if shortcut.key()==QKeySequence('Ctrl+W'):
                shortcut.activated.disconnect()
                shortcut.activated.connect(lambda:self.close_tab(self.tabs.currentIndex()) if self.tabs.count()>1 else self.close())
        self.new_tab(home)
        self.layout_items()
    def navigate(self):
        value=self.address.text().strip()
        if value in ('trash:/','trash:///'):
            self.show_trash()
            return
        if not value:
            self.address.setText(str(self.folder))
            return
        try:
            path=Path(value).expanduser()
            self.open(self.folder/path)
        except (RuntimeError,OSError,ValueError):
            self.status.setText('Проверьте путь к папке')
    def changed(self,path):
        if self.isVisible() and path==str(self.folder):
            self.reload()
    def showEvent(self,event):
        self.reload()
        super().showEvent(event)
    def switch(self):
        self.grid=not self.grid
        pref.setValue('files/grid',self.grid)
        self.layout_items()
    def layout_items(self):
        import art,style
        name='list' if self.grid else 'grid'
        self.mode.setProperty('symbol',name)
        self.mode.setIcon(art.symbol(name,style.light))
        self.items.setViewMode(QListView.ViewMode.IconMode if self.grid else QListView.ViewMode.ListMode)
        self.items.setMovement(QListView.Movement.Static)
        self.items.setDragEnabled(True)
        self.items.setAcceptDrops(True)
        self.items.setIconSize(QSize(86,86) if self.grid else QSize(24,24))
        self.items.setGridSize(QSize(164,128) if self.grid else QSize())
    def dotfiles(self):
        self.hidden=not self.hidden
        pref.setValue('files/hidden',self.hidden)
        self.reload()
    def go(self,step):
        if 0<=self.index+step<len(self.history):
            self.index+=step
            self.open(self.history[self.index],False)
    def open(self,path,record=True):
        if path.is_file():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
            return
        if not path.is_dir():
            self.status.setText('Папка недоступна')
            return
        self.in_trash=False
        self.folder=path.absolute()
        self.recent_mode=False
        self.searching=False
        if record:
            self.history=self.history[:self.index+1]+[self.folder]
            self.index+=1
        tab=self.tabs.currentIndex()
        self.tabs.setTabText(tab,self.folder.name.replace('&','&&') or '/')
        self.tabs.setTabData(tab,(self.history,self.index))
        self.tabs.setTabToolTip(tab,str(self.folder))
        self.back.setEnabled(self.index>0)
        self.forward.setEnabled(self.index+1<len(self.history))
        if self.watch.directories():
            self.watch.removePaths(self.watch.directories())
        self.watch.addPath(str(self.folder))
        self.query.clear()
        self.reload()
    def new_tab(self,path):
        self.tabs.blockSignals(True)
        idx=self.tabs.addTab('')
        self.tabs.setCurrentIndex(idx)
        self.tabs.blockSignals(False)
        self.tabs.setVisible(self.tabs.count()>1)
        self.index=-1
        self.history=[]
        self.open(path if path.is_dir() else home)

    def activate_tab(self,index):
        if index>=0 and self.tabs.tabData(index):
            self.history,self.index=self.tabs.tabData(index)
            self.open(self.history[self.index],False)

    def close_tab(self,index):
        if self.tabs.count()>1:
            self.tabs.removeTab(index)
            self.tabs.setVisible(self.tabs.count()>1)

    def recent(self):
        self.in_trash=False
        self.query.clear()
        self.recent_mode=True
        self.reload()
    def recent_paths(self):
        db=home/'.local/share/recently-used.xbel'
        if not db.is_file() or db.stat().st_size>8*1024*1024:
            return []
        try:
            records=ET.parse(db).findall('bookmark')
        except ET.ParseError:
            return []
        paths=[]
        for r in sorted(records,key=lambda item:item.get('modified',''),reverse=True):
            url=QUrl(r.get('href',''))
            if url.isLocalFile() and Path(url.toLocalFile()).is_file():
                paths.append(Path(url.toLocalFile()))
            if len(paths)>=60:
                break
        return paths
    def selected(self):
        return [i for i in self.items.selectedItems() if not i.isHidden()]

    def run_job(self,task,callback=None):
        if self.job:
            self.status.setText('Дождитесь окончания операции')
            return
        self.status.setText('Выполняется…')
        job=self.job=fileops.Job(self,task)
        def complete(result,error):
            self.job=None
            if error:
                self.status.setText(error)
                self.status.setToolTip(error)
            elif callback:
                callback(result)
            else:
                self.reload()
        job.done.connect(complete)
        job.finished.connect(job.deleteLater)
        job.start()

    def copy(self,cut=False):
        if self.in_trash or self.address.hasFocus() or self.query.hasFocus():
            return
        urls=[QUrl.fromLocalFile(i.toolTip()) for i in self.selected()]
        if urls:
            data=QMimeData()
            data.setUrls(urls)
            data.setData('application/x-kde-cutselection',b'1' if cut else b'0')
            self.cut_urls=urls if cut else []
            QApplication.clipboard().setMimeData(data)
            self.status.setText(f'Выбрано: {len(urls)}')

    def paste(self):
        data=QApplication.clipboard().mimeData()
        if self.recent_mode or self.in_trash or not data or not data.hasUrls():
            return
        urls=data.urls()
        if not all(u.isLocalFile() for u in urls):
            self.status.setText('Сначала подключите сетевую папку')
            return
        sources=[Path(u.toLocalFile()) for u in urls]
        move=urls==self.cut_urls and bytes(data.data('application/x-kde-cutselection'))==b'1'
        folder=self.folder
        def finish(_):
            if move and self.cut_urls==urls:
                self.cut_urls=[]
            self.reload()
        self.run_job(lambda:fileops.transfer(sources,folder,move),finish)

    def activate(self,item):
        if self.in_trash:
            self.restore_selection()
        else:
            self.open(Path(item.toolTip()))

    def show_trash(self):
        if self.job:
            self.status.setText('Дождитесь окончания операции')
            return
        self.searching=False
        self.in_trash=True
        self.recent_mode=False
        self.items.clear()
        self.address.setText('trash:///')
        self.heading.setText('Корзина')
        self.query.clear()
        for b in self.links.values():
            b.setChecked(False)
        def populate(rows):
            if not self.in_trash:
                self.reload()
                return
            for row in rows:
                item=QListWidgetItem(icon('trash'),row[0])
                item.setData(Qt.ItemDataRole.UserRole,row)
                item.setToolTip(row[2])
                self.items.addItem(item)
            self.filter(self.query.text())
            self.status.setText(f'Объектов: {len(rows)}')
        self.run_job(fileops.trash_entries,populate)

    def restore_selection(self):
        entries=[i.data(Qt.ItemDataRole.UserRole) for i in self.selected()]
        if entries and self.in_trash:
            self.run_job(lambda:fileops.restore(entries))

    def trash_selection(self):
        if self.in_trash or self.address.hasFocus() or self.query.hasFocus():
            return
        paths=[i.toolTip() for i in self.selected()]
        if paths and Sheet.confirm_trash(self,paths[0] if len(paths)==1 else f'Объектов: {len(paths)}'):
            self.run_job(lambda:fileops.discard(paths))

    def properties(self):
        if self.in_trash or not self.selected():
            return
        path=Path(self.selected()[0].toolTip())
        try:
            st=path.lstat()
            details=[str(path),QMimeDatabase().mimeTypeForFile(str(path)).name(),
                     f'{st.st_size:,} байт', oct(st.st_mode & 0o7777)]
            if path.is_symlink():
                details.append(os.readlink(path))
            dialog=QMessageBox(self)
            dialog.setWindowTitle('Свойства')
            dialog.setTextFormat(Qt.TextFormat.PlainText)
            dialog.setText(chr(10).join(details))
            dialog.exec()
            dialog.deleteLater()
        except OSError as error:
            self.status.setText(str(error))

    def volumes(self):
        from gi.repository import Gio,GLib
        monitor=Gio.VolumeMonitor.get()
        menu=QMenu(self)
        menu.addAction('Файловая система',lambda:self.open(Path('/')))
        def complete(device,result,*_):
            try:
                device.mount_finish(result)
                mount=device.get_mount()
                if mount and mount.get_root().get_path():
                    self.open(Path(mount.get_root().get_path()))
                else:
                    self.status.setText('Нет локального пути для тома')
            except GLib.Error as error:
                self.status.setText(error.message)
        def unmounted(mount,result,*_):
            try:
                mount.unmount_with_operation_finish(result)
                self.status.setText('Том отключён')
            except GLib.Error as error:
                self.status.setText(error.message)
        def detach(mount,folder):
            if self.job:
                self.status.setText('Дождитесь окончания операции')
                return
            if self.folder.is_relative_to(folder):
                self.open(home)
            mount.unmount_with_operation(Gio.MountUnmountFlags.NONE,None,None,unmounted)
        for mount in monitor.get_mounts():
            path=mount.get_root().get_path()
            if path and not mount.is_shadowed():
                name=mount.get_name().replace('&','&&')
                menu.addAction(name,lambda checked=False,d=Path(path):self.open(d))
                if mount.can_unmount():
                    menu.addAction('Отключить · '+name,lambda checked=False,m=mount,d=Path(path):detach(m,d))
        for volume in monitor.get_volumes():
            if not volume.get_mount() and volume.can_mount():
                menu.addAction('Подключить · '+volume.get_name().replace('&','&&'),
                               lambda checked=False,v=volume:v.mount(Gio.MountMountFlags.NONE,None,None,complete))
        menu.exec(self.drive.mapToGlobal(self.drive.rect().bottomLeft()))
        menu.deleteLater()

    def bookmarks(self,menu):
        places=menu.addMenu('Избранное')
        saved=pref.value('fileBookmarks',[],type=list)
        folder=str(self.folder)
        if folder in saved:
            places.addAction('Убрать из избранного',lambda:pref.setValue('fileBookmarks',[p for p in saved if p!=folder]))
        elif not self.in_trash and not self.recent_mode:
            places.addAction('Добавить текущую папку',lambda:pref.setValue('fileBookmarks',saved+[folder]))
        for path in saved:
            places.addAction(path.replace('&','&&'),lambda checked=False,d=path:self.open(Path(d)))

    def sort_by(self,key):
        self.order=key
        pref.setValue('files/order',key)
        self.reload()

    def permissions(self,path):
        import stat
        try:
            before=path.lstat()
            if not (stat.S_ISREG(before.st_mode) or stat.S_ISDIR(before.st_mode)) or before.st_uid!=os.getuid():
                self.status.setText('Можно менять права только для своих файлов и папок')
                return
            dialog=QDialog(self)
            dialog.setWindowTitle('Права доступа')
            dialog.setStyleSheet('QDialog {background:#162443;color:#eef7ff} QCheckBox {color:#eef7ff}')
            layout=box(dialog,m=18,g=14)
            title=label(path.name,16,True)
            title.setTextFormat(Qt.TextFormat.PlainText)
            title.setWordWrap(True)
            layout.addWidget(title)
            grid=QGridLayout()
            layout.addLayout(grid)
            controls=[]
            for row,who in enumerate(('Владелец','Группа','Остальные')):
                grid.addWidget(label(who),row,0)
                for col,name in enumerate(('Чтение','Запись','Вход' if path.is_dir() else 'Запуск')):
                    mask=1 << (8-3*row-col)
                    check=QCheckBox(name)
                    check.setChecked(bool(before.st_mode & mask))
                    controls.append((check,mask))
                    grid.addWidget(check,row,col+1)
            buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel)
            buttons.accepted.connect(dialog.accept)
            buttons.rejected.connect(dialog.reject)
            layout.addWidget(buttons)
            accepted=dialog.exec()
            dialog.deleteLater()
            if accepted:
                fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
                try:
                    if not os.path.samestat(before,os.fstat(fd)):
                        raise ValueError('Файл изменился')
                    os.fchmod(fd,(before.st_mode & 0o1000) | sum(m for c,m in controls if c.isChecked()))
                finally:
                    os.close(fd)
                self.reload()
        except (OSError,ValueError) as error:
            self.status.setText(str(error))

    def open_with(self,menu,path):
        from gi.repository import Gio,GLib
        mime=QMimeDatabase().mimeTypeForFile(str(path)).name()
        def launch(app):
            try:
                app.launch([Gio.File.new_for_path(str(path))],None)
            except GLib.Error as error:
                self.status.setText(error.message)
        apps=Gio.AppInfo.get_all_for_type(mime)
        if apps:
            submenu=menu.addMenu('Открыть с помощью')
            for app in apps:
                submenu.addAction(app.get_display_name().replace('&','&&'),lambda checked=False,a=app:launch(a))

    def actions(self):
        menu=QMenu(self)
        if not self.in_trash and not self.recent_mode:
            menu.addAction('Новый файл',self.new_file)
        menu.addAction('Новая вкладка',lambda:self.new_tab(self.folder))
        menu.addAction('Скрытые файлы',self.dotfiles).setCheckable(True)
        menu.actions()[-1].setChecked(self.hidden)
        menu.addAction('Обновить',self.reload)
        self.bookmarks(menu)
        if not self.in_trash and not self.recent_mode:
            sorting=menu.addMenu('Сортировка')
            for key,title in [('name','Имя'),('mtime','Сначала новые'),('size','Сначала крупные'),('type','Тип')]:
                act=sorting.addAction(title,lambda checked=False,k=key:self.sort_by(k))
                act.setCheckable(True)
                act.setChecked(self.order==key)
        if self.in_trash:
            menu.addAction('Восстановить',self.restore_selection)
        else:
            menu.addAction('Вставить',self.paste)
            menu.addAction('Открыть терминал',lambda:spawn('larkterminal','--workdir',str(self.folder)))
        menu.exec(self.address.mapToGlobal(self.address.rect().bottomRight()))
        menu.deleteLater()

    def entry_icon(self,p):
        if p.is_dir():
            if p not in dirs:
                return icon('files')
            pm=icon('files').pixmap(96,96)
            from art import symbol
            mark={'Документы':'documents','Загрузки':'downloads','Изображения':'pictures',
                  'Видео':'videos','Музыка':'music-note','Рабочий стол':'computer'}.get(dirs[p])
            if not mark:
                return icon('files')
            painter=QPainter(pm)
            painter.drawPixmap(29,35,symbol(mark,False).pixmap(38,38))
            painter.end()
            return QIcon(pm)
        if p.suffix.lower() in ('.png','.jpg','.jpeg','.webp') and p.stat().st_size<8*1024*1024:
            reader=QImageReader(str(p))
            size=reader.size()
            if size.isValid() and size.width()*size.height()<20000000:
                reader.setScaledSize(size.scaled(118,86,Qt.AspectRatioMode.KeepAspectRatio))
                return QIcon(QPixmap.fromImage(reader.read()))
        return self.provider.icon(QFileInfo(str(p)))
    def reload(self):
        self.searching=False
        if self.in_trash:
            if not self.job:
                self.show_trash()
            return
        if not self.recent_mode and not self.folder.exists() and home.is_dir() and self.folder!=home:
            self.open(home)
            return
        self.address.setText(str(self.folder))
        self.heading.setText('Домашняя' if self.folder==home else dirs.get(self.folder,self.folder.name or '/'))
        for p,b in self.links.items():
            b.setChecked(p==self.folder)
        self.items.clear()
        try:
            def sort_key(p):
                key=p.name.casefold()
                try:
                    if self.order=='mtime':
                        key=-p.lstat().st_mtime_ns
                    elif self.order=='size':
                        key=-p.lstat().st_size
                    elif self.order=='type':
                        key=p.suffix.casefold()
                except OSError:
                    key=0 if self.order in ('mtime','size') else ''
                return not p.is_dir(),key,p.name.casefold()
            paths=[] if self.recent_mode else sorted((p for p in self.folder.iterdir()
                    if self.hidden or not p.name.startswith('.')),key=sort_key)
            if self.recent_mode:
                paths=self.recent_paths()
                self.heading.setText('Недавние файлы')
                self.address.clear()
            for p in paths:
                try:
                    ic=self.entry_icon(p)
                except OSError:
                    ic=icon("text-x-generic")
                if ic.isNull():
                    ic=icon('text-x-generic')
                it=QListWidgetItem(ic,dirs.get(p,p.name))
                it.setToolTip(str(p))
                self.items.addItem(it)
            self.status.setText(f'Объектов: {len(paths)}     ·     Свободно {shutil.disk_usage(self.folder).free/2**30:.1f} ГБ')
            self.filter(self.query.text())
        except OSError as e:
            self.items.hide()
            self.empty.setText('Не удалось открыть папку')
            self.empty.show()
            self.status.setText(str(e))
    def search_tree(self):
        text=self.query.text().casefold()
        if not text or self.in_trash or self.recent_mode or self.job:
            return
        folder,hidden=self.folder,self.hidden
        def results(paths):
            if self.in_trash or self.folder!=folder or self.query.text().casefold()!=text:
                self.reload()
                return
            self.items.clear()
            self.searching=True
            self.result_query=text
            for path in paths:
                item=QListWidgetItem(icon('files' if path.is_dir() else 'text-x-generic'),str(path.relative_to(folder)))
                item.setToolTip(str(path))
                self.items.addItem(item)
            self.filter(text)
            self.status.setText('Первые 500 результатов' if len(paths)==500 else f'Найдено: {len(paths)}')
        self.run_job(lambda:fileops.search(folder,text,hidden),results)

    def filter(self,text):
        if self.searching and text.casefold()!=self.result_query:
            self.searching=False
            self.reload()
            return
        matches=0
        for i in range(self.items.count()):
            it=self.items.item(i)
            it.setHidden(text.casefold() not in (it.text()+' '+Path(it.toolTip()).name).casefold())
            if it.isHidden():
                it.setSelected(False)
            matches+=int(not it.isHidden())
        self.items.setVisible(bool(matches))
        self.empty.setText('Ничего не найдено' if text else 'Здесь пока пусто')
        self.empty.setVisible(not matches)
    def context(self,pos):
        menu=QMenu(self)
        it=self.items.itemAt(pos)
        if self.in_trash:
            if it and not it.isSelected():
                self.items.setCurrentItem(it)
            menu.addAction('Восстановить',self.restore_selection)
        else:
            if it:
                if not it.isSelected():
                    self.items.setCurrentItem(it)
                path=Path(it.toolTip())
                menu.addAction('Открыть',lambda:self.open(path))
                if path.is_dir():
                    menu.addAction('В новой вкладке',lambda:self.new_tab(path))
                elif path.is_file():
                    self.open_with(menu,path)
                menu.addAction('Переименовать',self.rename)
                menu.addAction('Копировать',self.copy)
                menu.addAction('Вырезать',lambda:self.copy(True))
                menu.addAction('Копировать путь',lambda:QApplication.clipboard().setText(str(path)))
                menu.addAction('Свойства',self.properties)
                if os.name=='posix' and not path.is_symlink():
                    menu.addAction('Права доступа',lambda:self.permissions(path))
                menu.addAction('В корзину',self.trash_selection)
            menu.addAction('Вставить',self.paste)
            menu.addAction('Новая папка',self.mkdir)
            if not self.recent_mode:
                menu.addAction('Новый файл',self.new_file)
        menu.exec(self.items.viewport().mapToGlobal(pos))
        menu.deleteLater()

    def dragEnterEvent(self,event):
        self.items.dragEnterEvent(event)

    def dropEvent(self,event):
        self.items.dragEnterEvent(event)
        if event.isAccepted():
            folder=self.folder
            sources=[Path(url.toLocalFile()) for url in event.mimeData().urls()]
            self.run_job(lambda:fileops.transfer(sources,folder))

    def closeEvent(self,event):
        if self.job:
            event.ignore()
            return
        super().closeEvent(event)

    def new_file(self):
        if self.in_trash or self.recent_mode:
            return
        name=Sheet.file_name(self,None,create_file=True)
        if not name or '/' in name or name in ('.','..'):
            return
        path=self.folder/name
        try:
            path.touch(exist_ok=False)
        except FileExistsError:
            self.status.setText('Такое имя уже занято')
            return
        except OSError as error:
            self.status.setText(str(error))
            return
        self.query.clear()
        self.reload()
        for index in range(self.items.count()):
            item=self.items.item(index)
            if item.toolTip()==str(path):
                self.items.setCurrentItem(item)
                self.items.scrollToItem(item)
                break

    def mkdir(self):
        if self.in_trash or self.recent_mode:
            self.open(home)
        self.edit(None)
    def rename(self):
        if self.in_trash or len(self.selected())!=1:
            return
        it=self.selected()[0]
        if it:
            self.edit(Path(it.toolTip()))
    def edit(self,old):
        name=Sheet.file_name(self,old)
        if not name or '/' in name or name in ('.','..'):
            return
        new=(old.parent if old else self.folder)/name
        try:
            if old:
                if os.path.lexists(new):
                    self.status.setText('Такое имя уже занято')
                    return
                old.rename(new)
            else:
                new.mkdir()
            self.reload()
        except OSError as e:
            self.status.setText(str(e))
