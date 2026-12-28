"""Control center and the notification drawer."""
import re,shutil
from PyQt6.QtCore import QProcess
from style import *
from appearance import Switch
import session as system

def focus(value):
    pref.setValue('focus',value)
    pref.sync()

def notices(shell,col):
    inbox=shell.inbox
    head=box(h=True)
    head.addWidget(label('Уведомления',20,True),1)
    def reset():
        for r in list(inbox.rows):
            inbox.close(r[0])
    clear_all=btn('Очистить',reset)
    clear_all.setEnabled(bool(inbox.rows))
    head.addWidget(clear_all)
    col.addLayout(head)
    inner=QWidget()
    feed=box(inner,g=14)
    col.addWidget(scroll(inner),1)
    if not inbox.rows:
        feed.addStretch()
        empty=label('Новых уведомлений нет',15)
        empty.setAlignment(align.AlignCenter)
        feed.addWidget(empty)
    for r in inbox.rows:
        card=QFrame()
        card.setObjectName('notice')
        group=box(card,m=12,g=6)
        feed.addWidget(card)
        line=box(h=True)
        item=QLabel()
        ic=QIcon.fromTheme(r[3]) if '/' not in r[3] else QIcon()
        if ic.isNull():
            ic=QIcon.fromTheme('dialog-information')
        item.setPixmap(ic.pixmap(36,36))
        line.addWidget(item)
        name=label(r[1],15,True)
        name.setWordWrap(True)
        line.addWidget(name,1)
        line.addWidget(label(r[4],12))
        line.addWidget(btn('×',lambda ident=r[0]:inbox.close(ident),'Убрать'))
        group.addLayout(line)
        detail=label(r[2])
        detail.setWordWrap(True)
        group.addWidget(detail)
        for key,text in r[5][:3]:
            group.addWidget(btn(text or 'Открыть',lambda row=r,k=key:inbox.act(row,k)))
    feed.addStretch()
    foot=box(h=True)
    foot.addWidget(label('Не беспокоить',15),1)
    foot.addWidget(Switch('Не беспокоить',pref.value('focus',False,type=bool),inbox.focus))
    col.addLayout(foot)

def run(panel,command,fn):
    proc=QProcess(QApplication.instance())
    timeout=QTimer(proc)
    timeout.setSingleShot(True)
    timeout.timeout.connect(proc.kill)
    timeout.start(5000)
    from PyQt6 import sip
    panel.destroyed.connect(proc.kill)
    proc.errorOccurred.connect(lambda error:proc.deleteLater() if error==QProcess.ProcessError.FailedToStart else None)
    proc.finished.connect(proc.deleteLater)
    proc.finished.connect(lambda code,status:fn(bytes(proc.readAllStandardOutput()).decode(errors='replace').strip()) if not code and not sip.isdeleted(panel) and panel.isVisible() else None)
    proc.start(command[0],command[1:])

def controls(shell,col):
    panel=shell.popup
    top=box(h=True)
    top.addWidget(label('Центр управления',21,True),1)
    top.addWidget(btn('',lambda:shell.show('settings'),'Настройки','configure'))
    col.addLayout(top)
    body=QWidget()
    col.addWidget(scroll(body),1)
    col=box(body,g=10)
    grid=QGridLayout()
    grid.setSpacing(9)
    col.addLayout(grid)
    def module(name):
        shell.dismiss()
        spawn('systemsettings',name)
    def tile(index,text,ico,fn,active=False):
        b=btn(text,fn,text,ico,28)
        b.setCheckable(True)
        b.setChecked(active)
        b.setProperty('chip',True)
        b.setMinimumHeight(74)
        grid.addWidget(b,index//2,index%2)
        return b
    wifi=tile(0,'Wi-Fi','network-wireless',lambda:module('kcm_networkmanagement'))
    bt=tile(1,'Bluetooth','preferences-system-bluetooth',lambda:module('kcm_bluetooth'))
    def ssid(value):
        current=next((a[4:] for a in value.splitlines() if a.startswith('yes:')),None)
        wifi.setChecked(bool(current))
        wifi.setText((current[:12] if current else 'Wi-Fi')+'\n'+('В сети' if current else 'Настроить'))
    run(panel,['nmcli','-t','-f','ACTIVE,SSID','dev','wifi','list','--rescan','no'],ssid)
    if shutil.which('bluetoothctl') and any(Path('/sys/class/bluetooth').glob('hci*')):
        run(panel,['bluetoothctl','show'],lambda s:bt.setChecked('Powered: yes' in s))
    f=tile(2,'Фокус','weather-clear-night',lambda:shell.inbox.focus(f.isChecked()),pref.value('focus',False,type=bool))
    def flight():
        if shutil.which('rfkill'):
            spawn('rfkill','block' if plane.isChecked() else 'unblock','all')
        else:
            module('kcm_networkmanagement')
    plane=tile(3,'Авиарежим','airplane',flight)
    if shutil.which('rfkill'):
        run(panel,['rfkill','-rn','-o','SOFT'],lambda v:plane.setChecked(bool(v) and all(x=='blocked' for x in v.splitlines())))
    def slider(title,ico,fn):
        r=box(h=True)
        col.addLayout(r)
        glyph=QLabel()
        from art import symbol
        import style
        glyph.setPixmap(symbol(ico,style.light).pixmap(25,25))
        r.addWidget(glyph)
        bar=QSlider(Qt.Orientation.Horizontal)
        bar.setFixedHeight(32)
        bar.setAccessibleName(title)
        bar.setRange(0,100)
        bar.setEnabled(False)
        bar.setToolTip(title+' · Нет данных')
        val=label('—')
        val.setMinimumWidth(51)
        r.addWidget(bar,1)
        r.addWidget(val)
        bar.valueChanged.connect(lambda x:val.setText(str(x)+' %'))
        timer=QTimer(panel)
        timer.setSingleShot(True)
        timer.timeout.connect(lambda:fn(bar.value()))
        def set_value(x):
            bar.setValue(x)
            val.setText(str(x)+' %')
            bar.setEnabled(True)
            bar.setToolTip(title)
            bar.valueChanged.connect(lambda x:timer.start(200))
        return set_value
    light=slider('Яркость','brightness-high',lambda x:spawn('brightnessctl','set',str(max(1,x))+'%'))
    if shutil.which('brightnessctl'):
        run(panel,['brightnessctl','-m'],lambda s:light(int(s.split(',')[3].rstrip('%'))) if '%' in s else None)
    audio=slider('Громкость','audio-volume-high',lambda x:spawn('pactl','set-sink-volume','@DEFAULT_SINK@',str(x)+'%'))
    run(panel,['pactl','get-sink-volume','@DEFAULT_SINK@'],lambda s:audio(int(re.search(r'(\d+)%',s)[1])) if '%' in s else None)
    player=next(iter(system.players()),None)
    media=box(h=True)
    col.addLayout(media)
    iface='org.mpris.MediaPlayer2.Player'
    path='/org/mpris/MediaPlayer2'
    info=system.property_value(player,path,iface,'Metadata') if player else None
    title=info.get('xesam:title') if isinstance(info,dict) else None
    from art import icon
    cover=QLabel()
    cover.setPixmap(icon('music').pixmap(49,49))
    media.addWidget(cover)
    media.addWidget(label(str(title or ('Плеер' if player else 'Музыка'))[:16],15,True),1)
    for cmd,glyph in [('Previous','media-skip-backward'),('PlayPause','media-playback-start'),('Next','media-skip-forward')]:
        b=btn('',lambda c=cmd:system.call(player,path,iface,c) if player else shell.start(3),cmd,glyph,23)
        b.setEnabled(bool(player) or cmd=='PlayPause')
        media.addWidget(b)
    foot=box(h=True)
    col.addLayout(foot)
    battery=next(Path('/sys/class/power_supply').glob('BAT*/capacity'),None)
    foot.addWidget(label(battery.read_text().strip()+' %' if battery else 'Питание от сети'),1)
    for tip,ico,fn in [('Звук','audio-volume-high',lambda:module('kcm_pulseaudio')),('Заблокировать','system-lock-screen',system.lock_screen),('Питание','system-shutdown',system.power)]:
        if tip=='Заблокировать' and os.getenv('DRIFT_DEV'):
            continue
        foot.addWidget(btn('',lambda cb=fn:(shell.dismiss(),cb()),tip,ico,24))
