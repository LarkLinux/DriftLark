"""Native settings pages. Commands are argv arrays and run off the GUI thread."""
from pathlib import Path
import json
import re
import shutil
from PyQt6 import sip
from PyQt6.QtCore import QProcess, QProcessEnvironment, QStorageInfo, QTimeZone
from PyQt6.QtWidgets import QComboBox
from style import *
import style


def command(panel,args,callback,fail,timeout=12000):
    proc=QProcess(QApplication.instance())
    env=QProcessEnvironment.systemEnvironment()
    env.insert('LC_ALL','C.UTF-8')
    proc.setProcessEnvironment(env)
    deadline=QTimer(proc)
    deadline.setSingleShot(True)
    deadline.timeout.connect(proc.kill)
    deadline.start(timeout)
    panel.destroyed.connect(proc.kill)
    def finish(ok):
        deadline.stop()
        msg=bytes(proc.readAllStandardOutput() if ok else proc.readAllStandardError()).decode(errors='replace').strip()
        proc.deleteLater()
        if sip.isdeleted(panel):
            return
        if not ok:
            fail(msg[:300] or 'Команда недоступна или истекло время ожидания')
            return
        try:
            callback(msg)
        except (ValueError,KeyError,IndexError,TypeError):
            fail('Служба вернула неожиданные данные')
    proc.finished.connect(lambda code,status:finish(code==0 and status==QProcess.ExitStatus.NormalExit))
    proc.errorOccurred.connect(lambda e:finish(False) if e==QProcess.ProcessError.FailedToStart else None)
    proc.start(args[0],args[1:])
    proc.closeWriteChannel()


def parse_volume(text):
    match=re.search(r'(\d+)%',text)
    if not match:
        raise ValueError('volume')
    return min(100,int(match[1]))


def backlight_available():
    # Without a class filter brightnessctl may pick a keyboard LED.
    return bool(shutil.which('brightnessctl') and any(Path('/sys/class/backlight').glob('*')))


class DevicePage:
    def __init__(self,panel,layout,info,action):
        self.panel,self.layout,self.info,self.action=panel,layout,info,action

    def build(self,key):
        method=getattr(self,'page_'+key,None)
        if method:
            self.status=self.info('')
            self.status.hide()
            method()

    def message(self,text):
        self.status.setText(text)
        self.status.show()

    def read(self,args,callback):
        command(self.panel,args,callback,self.message)

    def apply(self,args,after=None):
        self.message('Применение…')
        def done(msg):
            self.message(msg[:200] or 'Готово')
            if after:
                after()
        command(self.panel,args,done,self.message,45000)

    def choice(self,title,choices,activate,current=None):
        self.info(title)
        boxview=QComboBox()
        boxview.setAccessibleName(title)
        boxview.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed)
        boxview.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        boxview.setMinimumContentsLength(10)
        boxview.setMaxVisibleItems(10)
        colors='background:#f2f8ff;color:#112640;' if style.light else 'background:#12223d;color:#eff7ff;'
        boxview.setStyleSheet('QComboBox {padding:9px 14px;border:1px solid #637d9a;border-radius:12px;' + colors + '}'
                              'QComboBox::drop-down{border:none;width:32px;}'
                              'QComboBox QAbstractItemView {' + colors + 'selection-background-color:#275b93;selection-color:white}')
        boxview.addItem('Выберите…',None)
        for value,name in choices:
            boxview.addItem(name,value)
        if current is not None:
            boxview.setCurrentIndex(max(0,boxview.findData(current)))
        if activate:
            boxview.activated.connect(lambda i:activate(boxview.itemData(i)) if i else None)
        self.layout.addWidget(boxview)
        return boxview

    def level(self,name,getter,parse,setter,minimum=0):
        line=box(h=True)
        self.layout.addLayout(line)
        line.addWidget(label(name))
        bar=QSlider(Qt.Orientation.Horizontal)
        bar.setAccessibleName(name)
        bar.setRange(minimum,100)
        bar.setEnabled(False)
        line.addWidget(bar,1)
        value=label('—')
        value.setFixedWidth(58)
        line.addWidget(value)
        timer=QTimer(bar)
        timer.setSingleShot(True)
        timer.timeout.connect(lambda:self.apply(setter(bar.value())))
        def load(data):
            bar.setValue(parse(data))
            value.setText(str(bar.value())+' %')
            bar.setEnabled(True)
            bar.valueChanged.connect(lambda x:(value.setText(str(x)+' %'),timer.start(250)))
        self.read(getter,load)

    def page_audio(self):
        for kind,title in [('sink','Громкость'),('source','Микрофон')]:
            target='@DEFAULT_'+kind.upper()+'@'
            self.level(title,['pactl','get-'+kind+'-volume',target],parse_volume,
                       lambda n,k=kind,t=target:['pactl','set-'+k+'-volume',t,str(n)+'%'])
            self.action('Вкл. / выкл. · '+title,lambda k=kind,t=target:self.apply(['pactl','set-'+k+'-mute',t,'toggle']))
            def devices(data,k=kind):
                values=[(row['name'],row['description']) for row in json.loads(data) if not row['name'].endswith('.monitor')]
                if values:
                    self.choice('Вывод' if k=='sink' else 'Ввод',values,
                                lambda name:self.apply(['pactl','set-default-'+k,name]))
            self.read(['pactl','--format=json','list',kind+'s'],devices)

    def page_network(self):
        state=self.info('Проверка подключений…')
        def refresh():
            self.read(['nmcli','-t','-f','NAME,DEVICE','connection','show','--active'],
                      lambda text:state.setText(text or 'Нет активных подключений'))
        refresh()
        for mode,title in [('on','Включить Wi-Fi'),('off','Отключить Wi-Fi')]:
            self.action(title,lambda m=mode:self.apply(['nmcli','radio','wifi',m],refresh))
        def networks(data):
            rows=sorted(set(line for line in data.splitlines() if line))
            if rows:
                self.choice('Сети Wi-Fi',[(ssid,ssid) for ssid in rows],
                            lambda ssid:self.apply(['nmcli','device','wifi','connect',ssid],refresh))
            else:
                self.message('Доступных сетей нет')
        self.read(['nmcli','-t','-e','no','-f','SSID','device','wifi','list','--rescan','auto'],networks)
        def profiles(data):
            items=[tuple(row.split(':',1)) for row in data.splitlines() if ':' in row]
            if items:
                self.choice('Сохранённые подключения и VPN',items,
                            lambda uid:self.apply(['nmcli','connection','up','uuid',uid],refresh))
        self.read(['nmcli','-t','-e','no','-f','UUID,NAME','connection','show'],profiles)

    def page_bluetooth(self):
        if not any(Path('/sys/class/bluetooth').glob('hci*')):
            self.info('Адаптер Bluetooth не найден')
            return
        for mode,title in [('on','Включить Bluetooth'),('off','Отключить Bluetooth')]:
            self.action(title,lambda m=mode:self.apply(['bluetoothctl','power',m]))
        def devices(data):
            rows=[(r[1],r[2]) for r in (line.split(' ',2) for line in data.splitlines())
                  if len(r)==3 and re.fullmatch(r'[0-9A-Fa-f:]{17}',r[1])]
            if rows:
                for name,op in [('Подключить','connect'),('Отключить','disconnect'),('Сопряжение','pair')]:
                    self.choice(name,rows,lambda addr,c=op:self.apply(['bluetoothctl',c,addr]))
            else:
                self.message('Устройства не найдены')
        self.read(['bluetoothctl','devices'],devices)
        self.action('Поиск устройств · 8 секунд',lambda:self.apply(['bluetoothctl','--timeout','8','scan','on'],
                    lambda:self.read(['bluetoothctl','devices'],devices)))

    def page_display(self):
        if backlight_available():
            self.level('Яркость',['brightnessctl','-c','backlight','-m'],parse_volume,
                       lambda x:['brightnessctl','-c','backlight','set',str(x)+'%'],1)
        def outputs(data):
            for screen in json.loads(data)['outputs']:
                if not screen.get('enabled'):
                    continue
                name=screen['name']
                modes=[(str(m['id']),f"{m['size']['width']} × {m['size']['height']}   {m['refreshRate']:.2f} Гц")
                       for m in screen['modes']]
                old=str(screen['currentModeId'])
                if old in dict(modes):
                    combo=self.choice(name,modes,None,old)
                    combo.setProperty('accepted',old)
                    combo.activated.connect(lambda idx,n=name,c=combo:self.display_mode(n,c))
        self.read(['kscreen-doctor','-j'],outputs)

    def display_mode(self,name,combo):
        old=combo.property('accepted')
        new=combo.currentData()
        combo.setCurrentIndex(combo.findData(old))
        if not new or old==new:
            return
        window=self.panel.window()
        def unlock():
            window.setEnabled(True)
        def failed(text):
            unlock()
            self.message(text)
        def confirm(msg):
            unlock()
            box=QMessageBox(QMessageBox.Icon.Question,'Экран','Сохранить режим? Возврат через 15 секунд.',
                            QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,self.panel)
            box.setDefaultButton(QMessageBox.StandardButton.No)
            timer=QTimer(box)
            timer.setSingleShot(True)
            timer.timeout.connect(box.reject)
            timer.start(15000)
            answer=box.exec()
            timer.stop()
            if answer==QMessageBox.StandardButton.Yes:
                combo.setProperty('accepted',new)
                combo.setCurrentIndex(combo.findData(new))
            else:
                window.setEnabled(False)
                command(self.panel,['kscreen-doctor',f'output.{name}.mode.{old}'],lambda _:unlock(),failed)
        window.setEnabled(False)
        command(self.panel,['kscreen-doctor',f'output.{name}.mode.{new}'],confirm,failed)

    def page_lock(self):
        import session
        self.action('Заблокировать сейчас',session.lock_screen)
        def timeout(text):
            self.choice('Автоблокировка при бездействии',[(str(m),f'{m} мин') for m in (1,3,5,10,15,30)],
                        lambda m:self.apply(['kwriteconfig6','--file','kscreenlockerrc','--group','Daemon',
                                             '--key','Timeout','--notify',m]),text)
        self.read(['kreadconfig6','--file','kscreenlockerrc','--group','Daemon','--key','Timeout','--default','10'],timeout)

    def page_pointer(self):
        from gi.repository import Gio,GLib
        from appearance import Switch
        interface='org.kde.KWin.InputDevice'
        root='/org/kde/KWin/InputDevice'
        def devices(xml):
            from xml.etree.ElementTree import fromstring,ParseError
            try:
                names=[n.get('name','') for n in fromstring(xml).findall('node')]
            except ParseError:
                self.message('Не удалось прочитать список устройств')
                return
            count=0
            for name in names:
                if not re.fullmatch(r'event[0-9]+',name):
                    continue
                try:
                    proxy=Gio.DBusProxy.new_for_bus_sync(Gio.BusType.SESSION,Gio.DBusProxyFlags.DO_NOT_AUTO_START,
                                                         None,'org.kde.KWin',root+'/'+name,interface,None)
                except GLib.Error:
                    continue
                def value(prop,default=False):
                    data=proxy.get_cached_property(prop)
                    return default if data is None else data.unpack()
                if not (value('pointer') or value('touchpad')):
                    continue
                count+=1
                self.info(value('name',name))
                for support,prop,title in [('supportsLeftHanded','leftHanded','Левая рука'),
                                           ('supportsNaturalScroll','naturalScroll','Обратная прокрутка'),
                                           ('supportsDisableWhileTyping','disableWhileTyping','Блокировать при наборе текста'),
                                           ('supportsTapToClick','tapToClick','Касание для щелчка')]:
                    if not value(support) or value(prop,None) is None:
                        continue
                    row=box(h=True)
                    row.addWidget(label(title),1)
                    switch=Switch(title,value(prop),lambda _:None)
                    switch.toggled.connect(lambda on,p=proxy,k=prop,w=switch:change(p,k,w,on))
                    row.addWidget(switch)
                    self.layout.addLayout(row)
            if not count:
                self.info('Нет доступных устройств ввода')
        def change(proxy,prop,widget,on):
            widget.setEnabled(False)
            def done(bus,result,*_):
                try:
                    bus.call_finish(result)
                except GLib.Error as error:
                    if not sip.isdeleted(widget):
                        widget.blockSignals(True)
                        widget.setChecked(not on)
                        widget.blockSignals(False)
                        self.message(error.message)
                if not sip.isdeleted(widget):
                    widget.setEnabled(True)
            proxy.call('org.freedesktop.DBus.Properties.Set',GLib.Variant('(ssv)',(interface,prop,GLib.Variant('b',on))),
                       Gio.DBusCallFlags.NONE,3000,None,done)
        def unavailable(reason):
            self.message('В этом сеансе нельзя настроить мышь и тачпад.')
            self.status.setToolTip(reason)
        command(self.panel,['gdbus','introspect','--session','--dest','org.kde.KWin',
                            '--object-path',root,'--xml'],devices,unavailable)

    def page_keyboard(self):
        self.info('Основная раскладка после следующего входа')
        def change(value):
            self.apply(['kwriteconfig6','--file','kxkbrc','--group','Layout','--key','LayoutList',value],
                       lambda:self.apply(['kwriteconfig6','--file','kxkbrc','--group','Layout','--key','Use','true']))
        self.choice('Раскладки',[('us','English US'),('ua,us','Українська + US'),('ru,us','Русский + US'),
                               ('de,us','Deutsch + US'),('pl,us','Polski + US'),('fr,us','Français + US')],change)
        sample=QLineEdit()
        sample.setPlaceholderText('Проверьте ввод')
        self.layout.addWidget(sample)

    def page_time(self):
        current=self.info('Часовой пояс')
        self.read(['timedatectl','show','--property=Timezone','--value'],current.setText)
        items=[bytes(z).decode() for z in QTimeZone.availableTimeZoneIds()]
        self.choice('Изменить часовой пояс',[(z,z) for z in items],lambda z:self.apply(['timedatectl','set-timezone',z],lambda:current.setText(z)))
        self.action('Синхронизировать время',lambda:self.apply(['timedatectl','set-ntp','true']))
        self.action('Отключить синхронизацию',lambda:self.apply(['timedatectl','set-ntp','false']))

    def page_storage(self):
        for vol in QStorageInfo.mountedVolumes():
            name=vol.rootPath()
            if vol.isReady() and vol.bytesTotal()>0 and (name=='/' or name.startswith(('/media/','/mnt/','/home','/run/media/'))):
                self.info(f'{name}   ·   свободно {vol.bytesAvailable()/2**30:.1f} из {vol.bytesTotal()/2**30:.1f} ГБ')
                self.action('Открыть в LarkFiles',lambda d=name:spawn('larkfiles','--',d))

    def page_power(self):
        for battery in Path('/sys/class/power_supply').glob('BAT*/capacity'):
            self.info('Заряд · '+battery.read_text().strip()+' %')
        if shutil.which('powerprofilesctl'):
            self.read(['powerprofilesctl','get'],lambda value:self.choice('Профиль питания',
                [('power-saver','Экономия'),('balanced','Сбалансированный'),('performance','Производительность')],
                lambda profile:self.apply(['powerprofilesctl','set',profile]),value))

    def page_users(self):
        self.info(Path.home().name+'   ·   '+str(Path.home()))
        self.read(['id','-Gn'],lambda groups:self.info('Группы · '+groups))
        self.action('Изменить пароль в терминале',lambda:spawn('larkterminal','--hold','-e','passwd'))

    def page_updates(self):
        state=self.info('Проверка локальных индексов…')
        self.read(['larkupdate','plan'],lambda text:state.setText(text[:2500] or 'Обновления не найдены'))
        self.action('История обновлений',lambda:spawn('larkterminal','--hold','-e','larkupdate','history'))
        self.action('Открыть план в терминале',lambda:spawn('larkterminal','--hold','-e','larkupdate','plan'))

    def page_defaults(self):
        for title,mime in [('Папки','inode/directory'),('Браузер','x-scheme-handler/https'),
                           ('Текст','text/plain'),('Изображения','image/png'),('PDF','application/pdf')]:
            if mime=='inode/directory':
                self.action('Открывать папки в LarkFiles',lambda:self.apply(['xdg-mime','default','org.driftlark.Files.desktop','inode/directory']))
                continue
            from gi.repository import Gio
            apps=sorted((a.get_id(),a.get_display_name()) for a in Gio.AppInfo.get_all_for_type(mime) if a.get_id())
            if apps:
                current=Gio.AppInfo.get_default_for_type(mime,False)
                targets={'x-scheme-handler/https':['x-scheme-handler/https','x-scheme-handler/http','text/html'],
                         'image/png':['image/png','image/jpeg','image/webp']}.get(mime,[mime])
                self.choice(title,apps,lambda app,types=targets:self.apply(['xdg-mime','default',app,*types]),
                            current.get_id() if current else None)
