"""Control center and the notification drawer."""
from larklocale import tr_text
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
    head.addWidget(label(tr_text('Notifications'),20,True),1)
    clear_all=btn(tr_text('Clear'),inbox.clear_all)
    clear_all.setEnabled(bool(inbox.rows))
    head.addWidget(clear_all)
    head.addWidget(btn('',lambda:shell.show('settings','notifications'),tr_text('Notification settings'),'configure'))
    col.addLayout(head)
    inner=QWidget()
    feed=box(inner,g=14)
    col.addWidget(scroll(inner),1)
    search=QLineEdit()
    search.setPlaceholderText(tr_text('Search notifications'))
    search.setClearButtonEnabled(True)
    col.insertWidget(1,search)
    cards=[]
    missing=label(tr_text('No results'))
    feed.addWidget(missing)
    contents=box(g=14)
    feed.addLayout(contents)
    feed.addStretch()

    def narrow(text):
        query=text.strip().casefold()
        changed=False
        for card,content in cards:
            visible=query in content
            if card.isHidden()==visible:
                card.setVisible(visible)
                changed=True
        missing.setVisible(all(card.isHidden() for card,_ in cards))
        if changed:
            motion.reveal(inner)

    def refresh():
        clear(contents)
        cards.clear()
        clear_all.setEnabled(bool(inbox.rows))
        search.setVisible(len(inbox.rows)>1 or bool(search.text()))
        missing.setText(tr_text('No results') if inbox.rows else tr_text('No new notifications'))
        for r in inbox.rows:
            card=QFrame()
            card.setObjectName('notice')
            group=box(card,m=12,g=6)
            cards.append((card,(r[1]+' '+r[2]).casefold()))
            contents.addWidget(card)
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
            line.addWidget(btn('',lambda ident=r[0]:inbox.close(ident),tr_text('Dismiss'),'close',16))
            group.addLayout(line)
            detail=label(r[2])
            detail.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            detail.setWordWrap(True)
            group.addWidget(detail)
            for key,text in r[5][:3]:
                group.addWidget(btn(text or tr_text('Open'),lambda row=r,k=key:inbox.act(row,k)))
        narrow(search.text())
        if inner.isVisible():
            motion.reveal(inner)

    search.textChanged.connect(narrow)
    shell.popup.refresh_notices=refresh
    refresh()
    foot=box(h=True)
    foot.addWidget(label(tr_text('Do not disturb'),15),1)
    foot.addWidget(Switch(tr_text('Do not disturb'),pref.value('focus',False,type=bool),inbox.focus))
    col.addLayout(foot)

def run(panel,command,fn,fail=None):
    from devices import command as execute
    execute(panel,command,fn,fail or (lambda message:None),5000)

def controls(shell,col):
    panel=shell.popup
    top=box(h=True)
    top.addWidget(label(tr_text('Control Center'),21,True),1)
    top.addWidget(btn('',lambda:shell.show('settings'),tr_text('Settings'),'configure'))
    col.addLayout(top)
    body=QWidget()
    col.addWidget(scroll(body),1)
    col=box(body,g=10)
    col.setAlignment(align.AlignTop)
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
        wifi.setText((current[:12] if current else 'Wi-Fi')+'\n'+(tr_text('Connected') if current else tr_text('Set up')))
    if any(Path('/sys/class/net').glob('*/wireless')):
        run(panel,['nmcli','-t','-f','ACTIVE,SSID','dev','wifi','list','--rescan','no'],ssid)
    else:
        wifi.setText(tr_text('Network\nSet up'))
    if shutil.which('bluetoothctl') and any(Path('/sys/class/bluetooth').glob('hci*')):
        run(panel,['bluetoothctl','show'],lambda s:bt.setChecked('Powered: yes' in s))
    else:
        bt.setText(tr_text('Bluetooth\nNo adapter'))
        bt.setEnabled(False)
    f=tile(2,tr_text('Focus'),'weather-clear-night',lambda:shell.inbox.focus(f.isChecked()),pref.value('focus',False,type=bool))
    def failed(button,message):
        button.setChecked(False)
        button.setEnabled(False)
        button.setToolTip(message)
    def flight():
        plane.setEnabled(False)
        run(panel,['rfkill','block' if plane.isChecked() else 'unblock','all'],
            lambda _:refresh_plane(),lambda error:failed(plane,error))
    plane=tile(3,tr_text('Airplane mode'),'airplane',flight)
    def refresh_plane():
        def read(value):
            if not value:
                failed(plane,tr_text('No wireless devices'))
                return
            plane.setChecked(all(x=='blocked' for x in value.splitlines()))
            plane.setEnabled(True)
        run(panel,['rfkill','-rn','-o','SOFT'],read,lambda error:failed(plane,error))
    plane.setEnabled(False)
    if shutil.which('rfkill'):
        refresh_plane()
    else:
        plane.setToolTip(tr_text('Wireless controls unavailable'))
    def slider(title,ico,fn):
        r=box(h=True)
        col.addLayout(r)
        glyph=QLabel()
        from art import symbol
        import style
        glyph.setPixmap(symbol(ico,style.light).pixmap(25,25))
        r.addWidget(glyph)
        bar=motion.LevelSlider()
        bar.setFixedHeight(32)
        bar.setAccessibleName(title)
        bar.setRange(1 if ico=='brightness-high' else 0,100)
        bar.setEnabled(False)
        bar.setToolTip(title+tr_text(' · Unavailable'))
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
        bar.valueChanged.connect(lambda x:timer.start(120) if not bar.isSliderDown() else None)
        def set_value(x):
            if timer.isActive() or bar.isSliderDown():
                return
            bar.sync_level(x)
            val.setText(str(x)+' %')
            bar.setEnabled(True)
            bar.setToolTip(title)
        return set_value
    if backlight_available():
        light=slider(tr_text('Brightness'),'brightness-high',lambda x:spawn('brightnessctl','-c','backlight','set',str(x)+'%'))
        run(panel,['brightnessctl','-c','backlight','-m'],lambda s:light(parse_volume(s)))
    audio=slider(tr_text('Volume'),'audio-volume-high',lambda x:spawn('pactl','set-sink-volume','@DEFAULT_SINK@',str(x)+'%'))
    run(panel,['pactl','get-sink-volume','@DEFAULT_SINK@'],lambda s:audio(parse_volume(s)))
    from devices import watch_audio
    listeners=[lambda:run(panel,['pactl','get-sink-volume','@DEFAULT_SINK@'],lambda s:audio(parse_volume(s)))]
    watch_audio(panel,lambda:[fn() for fn in listeners])
    mute_row=box(h=True)
    col.addLayout(mute_row)
    for kind,caption,ico in [('sink',tr_text('Sound'),'audio-volume-muted'),('source',tr_text('Microphone'),'microphone-sensitivity-muted')]:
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
                button.setText(caption+(tr_text(' off') if muted else tr_text(' on')))
                button.setChecked(muted)
                button.setEnabled(True)
            def toggle():
                button.setEnabled(False)
                run(panel,['pactl','set-'+kind+'-mute',target,'toggle'],sync,lambda msg:failed(button,msg))
            button=btn(caption,toggle,caption,ico)
            button.setEnabled(False)
            button.setCheckable(True)
            mute_row.addWidget(button,1)
            listeners.append(sync)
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
    for action,tip,glyph in [('Previous',tr_text('Previous'),'media-skip-backward'),
                             ('PlayPause',tr_text('Pause'),'media-playback-pause'),
                             ('Next',tr_text('Next'),'media-skip-forward')]:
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
        buttons[1].setToolTip(tr_text('Pause') if playing else tr_text('Resume'))
        buttons[1].setAccessibleName(buttons[1].toolTip())
    shell.media_refresh=refresh
    refresh()
    foot=box(h=True)
    col.addLayout(foot)
    battery=next(Path('/sys/class/power_supply').glob('BAT*/capacity'),None)
    foot.addWidget(label(battery.read_text().strip()+' %' if battery else tr_text('Plugged in')),1)
    for tip,ico,fn in [(tr_text('Sound'),'audio-volume-high',lambda:module('audio')),(tr_text('Lock'),'system-lock-screen',system.lock_screen),(tr_text('Power'),'system-shutdown',system.power)]:
        if tip==tr_text('Lock') and os.getenv('DRIFT_DEV'):
            continue
        foot.addWidget(btn('',lambda cb=fn:(shell.dismiss(),cb()),tip,ico,24))
