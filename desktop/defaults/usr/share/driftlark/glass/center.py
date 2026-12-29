"""Control center and the notification drawer."""
import shutil
from devices import backlight_available,parse_volume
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
    clear_all=btn('Очистить',inbox.clear_all)
    clear_all.setEnabled(bool(inbox.rows))
    head.addWidget(clear_all)
    head.addWidget(btn('',lambda:shell.show('settings','notifications'),'Параметры уведомлений','configure'))
    col.addLayout(head)
    inner=QWidget()
    feed=box(inner,g=14)
    col.addWidget(scroll(inner),1)
    if not inbox.rows:
        feed.addStretch()
        empty=label('Новых уведомлений нет',15)
        empty.setAlignment(align.AlignCenter)
        feed.addWidget(empty)
    cards=[]
    if len(inbox.rows)>1:
        search=QLineEdit()
        search.setPlaceholderText('Поиск в уведомлениях')
        search.setClearButtonEnabled(True)
        col.insertWidget(1,search)
        missing=label('Ничего не найдено')
        missing.hide()
        feed.addWidget(missing)
        def narrow(text):
            for card,content in cards:
                card.setVisible(text.strip().casefold() in content)
            missing.setVisible(all(card.isHidden() for card,_ in cards))
        search.textChanged.connect(narrow)
    for r in inbox.rows:
        card=QFrame()
        card.setObjectName('notice')
        group=box(card,m=12,g=6)
        cards.append((card,(r[1]+' '+r[2]).casefold()))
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
        line.addWidget(btn('',lambda ident=r[0]:inbox.close(ident),'Убрать','close',16))
        group.addLayout(line)
        detail=label(r[2])
        detail.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        detail.setWordWrap(True)
        group.addWidget(detail)
        for key,text in r[5][:3]:
            group.addWidget(btn(text or 'Открыть',lambda row=r,k=key:inbox.act(row,k)))
    feed.addStretch()
    foot=box(h=True)
    foot.addWidget(label('Не беспокоить',15),1)
    foot.addWidget(Switch('Не беспокоить',pref.value('focus',False,type=bool),inbox.focus))
    col.addLayout(foot)

def run(panel,command,fn,fail=None):
    from devices import command as execute
    execute(panel,command,fn,fail or (lambda message:None),5000)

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
        shell.show('settings',name)
    def tile(index,text,ico,fn,active=False):
        b=btn(text,fn,text,ico,28)
        b.setCheckable(True)
        b.setChecked(active)
        b.setProperty('chip',True)
        b.setMinimumHeight(74)
        grid.addWidget(b,index//2,index%2)
        return b
    wifi=tile(0,'Wi-Fi','network-wireless',lambda:module('network'))
    bt=tile(1,'Bluetooth','preferences-system-bluetooth',lambda:module('bluetooth'))
    def ssid(value):
        current=next((a[4:] for a in value.splitlines() if a.startswith('yes:')),None)
        wifi.setChecked(bool(current))
        wifi.setText((current[:12] if current else 'Wi-Fi')+'\n'+('В сети' if current else 'Настроить'))
    if any(Path('/sys/class/net').glob('*/wireless')):
        run(panel,['nmcli','-t','-f','ACTIVE,SSID','dev','wifi','list','--rescan','no'],ssid)
    else:
        wifi.setText('Сеть\nНастроить')
    if shutil.which('bluetoothctl') and any(Path('/sys/class/bluetooth').glob('hci*')):
        run(panel,['bluetoothctl','show'],lambda s:bt.setChecked('Powered: yes' in s))
    else:
        bt.setText('Bluetooth\nНет адаптера')
        bt.setEnabled(False)
    f=tile(2,'Фокус','weather-clear-night',lambda:shell.inbox.focus(f.isChecked()),pref.value('focus',False,type=bool))
    def failed(button,message):
        button.setChecked(False)
        button.setEnabled(False)
        button.setToolTip(message)
    def flight():
        plane.setEnabled(False)
        run(panel,['rfkill','block' if plane.isChecked() else 'unblock','all'],
            lambda _:refresh_plane(),lambda error:failed(plane,error))
    plane=tile(3,'Авиарежим','airplane',flight)
    def refresh_plane():
        def read(value):
            if not value:
                failed(plane,'Нет радиоустройств')
                return
            plane.setChecked(all(x=='blocked' for x in value.splitlines()))
            plane.setEnabled(True)
        run(panel,['rfkill','-rn','-o','SOFT'],read,lambda error:failed(plane,error))
    plane.setEnabled(False)
    if shutil.which('rfkill'):
        refresh_plane()
    else:
        plane.setToolTip('Радиомодуль недоступен')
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
        bar.setRange(1 if ico=='brightness-high' else 0,100)
        bar.setEnabled(False)
        bar.setToolTip(title+' · Нет данных')
        val=label('—')
        val.setMinimumWidth(51)
        r.addWidget(bar,1)
        r.addWidget(val)
        bar.valueChanged.connect(lambda x:val.setText(str(x)+' %'))
        timer=QTimer(panel)
        timer.setSingleShot(True)
        def commit():
            timer.stop()
            fn(bar.value())
        timer.timeout.connect(commit)
        bar.sliderReleased.connect(commit)
        def set_value(x):
            bar.setValue(x)
            val.setText(str(x)+' %')
            bar.setEnabled(True)
            bar.setToolTip(title)
            bar.valueChanged.connect(lambda x:timer.start(120) if not bar.isSliderDown() else None)
        return set_value
    if backlight_available():
        light=slider('Яркость','brightness-high',lambda x:spawn('brightnessctl','-c','backlight','set',str(x)+'%'))
        run(panel,['brightnessctl','-c','backlight','-m'],lambda s:light(parse_volume(s)))
    audio=slider('Громкость','audio-volume-high',lambda x:spawn('pactl','set-sink-volume','@DEFAULT_SINK@',str(x)+'%'))
    run(panel,['pactl','get-sink-volume','@DEFAULT_SINK@'],lambda s:audio(parse_volume(s)))
    mute_row=box(h=True)
    col.addLayout(mute_row)
    for kind,caption,ico in [('sink','Звук','audio-volume-muted'),('source','Микрофон','microphone-sensitivity-muted')]:
        def add_mute(kind,caption,ico):
            target='@DEFAULT_'+kind.upper()+'@'
            def sync(_=None):
                run(panel,['pactl','get-'+kind+'-mute',target],loaded,lambda msg:failed(button,msg))
            def loaded(value):
                muted=value.endswith('yes')
                import art,style
                name=ico if muted else ('audio-volume-high' if kind=='sink' else 'audio-input-microphone')
                button.setProperty('symbol',name)
                button.setIcon(art.symbol(name,style.light))
                button.setText(caption+(' выкл.' if muted else ' вкл.'))
                button.setChecked(muted)
                button.setEnabled(True)
            def toggle():
                button.setEnabled(False)
                run(panel,['pactl','set-'+kind+'-mute',target,'toggle'],sync,lambda msg:failed(button,msg))
            button=btn(caption,toggle,caption,ico)
            button.setEnabled(False)
            button.setCheckable(True)
            mute_row.addWidget(button,1)
            sync()
        add_mute(kind,caption,ico)
    media=QWidget()
    row=box(media,h=True,g=5)
    col.addWidget(media)
    from art import icon,symbol
    import style
    cover=QLabel()
    row.addWidget(cover)
    track=label('',14,True)
    track.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
    row.addWidget(track,1)
    buttons=[]
    for action,tip,glyph in [('Previous','Предыдущий','media-skip-backward'),
                             ('PlayPause','Пауза','media-playback-pause'),
                             ('Next','Следующий','media-skip-forward')]:
        b=btn('',lambda cmd=action:shell.players.invoke(cmd),tip,glyph,21)
        row.addWidget(b)
        buttons.append(b)
    def refresh():
        session=shell.players.current
        media.setVisible(session is not None)
        if not session:
            return
        _,playing,title,enabled,key=session
        cover.setPixmap(icon(key or 'music').pixmap(42,42))
        track.setText(track.fontMetrics().elidedText(title,Qt.TextElideMode.ElideRight,156))
        track.setToolTip(title)
        for button,allowed in zip(buttons,enabled):
            button.setEnabled(allowed)
        glyph='media-playback-pause' if playing else 'media-playback-start'
        buttons[1].setProperty('symbol',glyph)
        buttons[1].setIcon(symbol(glyph,style.light))
        buttons[1].setToolTip('Пауза' if playing else 'Продолжить')
        buttons[1].setAccessibleName(buttons[1].toolTip())
    shell.media_refresh=refresh
    refresh()
    foot=box(h=True)
    col.addLayout(foot)
    battery=next(Path('/sys/class/power_supply').glob('BAT*/capacity'),None)
    foot.addWidget(label(battery.read_text().strip()+' %' if battery else 'Питание от сети'),1)
    for tip,ico,fn in [('Звук','audio-volume-high',lambda:module('audio')),('Заблокировать','system-lock-screen',system.lock_screen),('Питание','system-shutdown',system.power)]:
        if tip=='Заблокировать' and os.getenv('DRIFT_DEV'):
            continue
        foot.addWidget(btn('',lambda cb=fn:(shell.dismiss(),cb()),tip,ico,24))
