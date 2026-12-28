"""Home and directory browser using actual XDG paths and native file operations."""
import shutil
from PyQt6.QtWidgets import QListWidget,QListWidgetItem,QListView,QInputDialog
from PyQt6.QtCore import QFileSystemWatcher,QStandardPaths,QFile,QMimeData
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

class Files(Window):
    def __init__(self):
        super().__init__('Файлы',icon('files'))
        self.folder=home
        self.history=[]
        self.index=-1
        self.grid=True
        self.hidden=False
        self.provider=QFileIconProvider()
        self.links={}
        for path,text,sym in [(home,'Домашняя','user-home'),*[(p,dirs[p],'folder') for p in dirs if p.exists() and p.name not in ('Public','Templates')]]:
            self.links[path]=self.link(text,sym,lambda p=path:self.open(p))
            self.links[path].setCheckable(True)
        self.link('Недавние','document-open-recent',self.recent)
        self.link('Корзина','user-trash',lambda:spawn('dolphin','trash:/'))
        self.nav.addStretch()
        self.drive=self.link('Диск','drive-harddisk',lambda:self.open(Path('/')))
        self.back=btn('‹',lambda:self.go(-1),'Назад')
        self.forward=btn('›',lambda:self.go(1),'Вперёд')
        self.address=QLineEdit()
        self.address.setAccessibleName('Путь к папке')
        self.address.returnPressed.connect(self.navigate)
        for b in [self.back,self.forward,btn('↑',lambda:self.open(self.folder.parent),'На уровень выше'),self.address,btn('☷',self.switch,'Список или плитки')]:
            self.tools.addWidget(b)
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
        sub.addWidget(self.query)
        sub.addWidget(btn('+  Папка',self.mkdir,'Новая папка'))
        self.heading.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        sub.setStretch(0,3)
        self.body.addLayout(sub)
        self.items=QListWidget()
        self.items.setStyleSheet('QListWidget{border:0;outline:0} QListWidget::item{padding:4px;border-radius:10px} QListWidget::item:selected{background:rgba(66,169,255,80)} QListWidget::item:hover{background:rgba(102,171,239,50)}')
        self.items.setResizeMode(QListView.ResizeMode.Adjust)
        self.items.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.items.setWordWrap(False)
        self.items.itemActivated.connect(lambda i:self.open(Path(i.toolTip())))
        self.items.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.items.customContextMenuRequested.connect(self.context)
        self.body.addWidget(self.items,1)
        self.empty=label('',16)
        self.empty.setAlignment(align.AlignCenter)
        self.body.addWidget(self.empty,1)
        self.status=label('',12)
        self.body.addWidget(self.status)
        self.watch=QFileSystemWatcher(self)
        self.watch.directoryChanged.connect(self.changed)
        for key,fn in [('Ctrl+L',lambda:(self.address.setFocus(),self.address.selectAll())),('Alt+Right',lambda:self.go(1)),('Alt+Up',lambda:self.open(self.folder.parent)),('Ctrl+F',self.query.setFocus),('Alt+Left',lambda:self.go(-1)),('Ctrl+H',self.dotfiles),('Ctrl+Shift+N',self.mkdir),('F5',self.reload),('F2',self.rename),('Ctrl+C',self.copy),('Ctrl+V',self.paste)]:
            QShortcut(QKeySequence(key),self,activated=fn)
        self.open(home)
        self.layout_items()
    def navigate(self):
        value=self.address.text().strip()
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
        self.layout_items()
    def layout_items(self):
        self.items.setViewMode(QListView.ViewMode.IconMode if self.grid else QListView.ViewMode.ListMode)
        self.items.setMovement(QListView.Movement.Static)
        self.items.setIconSize(QSize(86,86) if self.grid else QSize(24,24))
        self.items.setGridSize(QSize(164,128) if self.grid else QSize())
    def dotfiles(self):
        self.hidden=not self.hidden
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
        self.folder=path.absolute()
        self.recent_mode=False
        if record:
            self.history=self.history[:self.index+1]+[self.folder]
            self.index+=1
        self.back.setEnabled(self.index>0)
        self.forward.setEnabled(self.index+1<len(self.history))
        if self.watch.directories():
            self.watch.removePaths(self.watch.directories())
        self.watch.addPath(str(self.folder))
        self.query.clear()
        self.reload()
    def recent(self):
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
    def copy(self):
        if self.address.hasFocus() or self.query.hasFocus():
            return
        current=self.items.currentItem()
        if current:
            data=QMimeData()
            data.setUrls([QUrl.fromLocalFile(current.toolTip())])
            QApplication.clipboard().setMimeData(data)
    def paste(self):
        data=QApplication.clipboard().mimeData()
        if self.recent_mode or not data or not data.hasUrls():
            return
        for url in data.urls()[:16]:
            if url.isLocalFile() and Path(url.toLocalFile()).is_file():
                target=self.folder/Path(url.toLocalFile()).name
                if not QFile.copy(url.toLocalFile(),str(target)):
                    self.status.setText('Не удалось скопировать файл. Проверьте имя и права доступа.')
                    return
        self.reload()
    def entry_icon(self,p):
        if p.is_dir():
            if p not in dirs:
                return icon('files')
            pm=icon('files').pixmap(96,96)
            symbol={'Документы':'▤','Загрузки':'↓','Изображения':'▧','Видео':'▷','Музыка':'♫','Рабочий стол':'▣'}.get(dirs[p],'')
            painter=QPainter(pm)
            painter.setPen(QColor('white'))
            font=painter.font()
            font.setPixelSize(31)
            painter.setFont(font)
            painter.drawText(pm.rect().adjusted(0,19,0,0),align.AlignCenter,symbol)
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
        self.address.setText(str(self.folder))
        self.heading.setText('Домашняя' if self.folder==home else dirs.get(self.folder,self.folder.name or '/'))
        for p,b in self.links.items():
            b.setChecked(p==self.folder)
        self.items.clear()
        try:
            paths=sorted((p for p in self.folder.iterdir() if self.hidden or not p.name.startswith('.')),key=lambda p:(not p.is_dir(),p.name.casefold()))
            if self.recent_mode:
                paths=self.recent_paths()
                self.heading.setText('Недавние файлы')
                self.address.clear()
            for p in paths:
                ic=self.entry_icon(p)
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
    def filter(self,text):
        matches=0
        for i in range(self.items.count()):
            it=self.items.item(i)
            it.setHidden(text.casefold() not in (it.text()+' '+Path(it.toolTip()).name).casefold())
            matches+=int(not it.isHidden())
        self.items.setVisible(bool(matches))
        self.empty.setText('Ничего не найдено' if text else 'Здесь пока пусто')
        self.empty.setVisible(not matches)
    def context(self,pos):
        menu=QMenu(self)
        it=self.items.itemAt(pos)
        if it:
            self.items.setCurrentItem(it)
            menu.addAction('Открыть',lambda:self.open(Path(it.toolTip())))
            menu.addAction('Переименовать',self.rename)
            menu.addAction('Копировать',self.copy)
            menu.addAction('Копировать путь',lambda:QApplication.clipboard().setText(it.toolTip()))
            menu.addAction('В корзину',lambda:self.trash(it.toolTip()))
        menu.addAction('Вставить',self.paste)
        menu.addAction('Новая папка',self.mkdir)
        menu.addAction('Открыть в Dolphin',lambda:spawn('dolphin',str(self.folder)))
        menu.exec(self.items.mapToGlobal(pos))
    def trash(self,path):
        if QMessageBox.question(self,'Корзина','Переместить в корзину?\n'+path)==QMessageBox.StandardButton.Yes:
            if not QFile.moveToTrash(path)[0]:
                self.status.setText('Не удалось переместить в корзину')
    def mkdir(self):
        if self.recent_mode:
            self.open(home)
        self.edit(None)
    def rename(self):
        it=self.items.currentItem()
        if it:
            self.edit(Path(it.toolTip()))
    def edit(self,old):
        name,ok=QInputDialog.getText(self,'Переименовать' if old else 'Новая папка','Имя',text=old.name if old else '')
        if not ok or not name or '/' in name or name in ('.','..'):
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
