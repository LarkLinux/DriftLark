import os, time, json, base64, hashlib, subprocess, pwd
from pathlib import Path
user=pwd.getpwnam('driftdev')
cfg=Path(user.pw_dir)/'.config'
cfg.mkdir(exist_ok=True)
os.chown(cfg,user.pw_uid,user.pw_gid)
lock=cfg/'kscreenlockerrc'
lock.write_text('[Daemon]\nAutolock=false\nLockOnResume=false\n')
os.chown(lock,user.pw_uid,user.pw_gid)
lib=Path('/usr/local/lib/driftdev')
if not (lib/'usr/lib/python3/dist-packages/PyQt6').is_dir():
    for dep in ('qt','sip'):
        subprocess.run(['dpkg-deb','-x',str(lib/(dep+'.deb')),str(lib)],check=True)
port=Path('/dev/virtio-ports/org.driftlark.sync')
while not port.exists():
    time.sleep(.5)
print('Sync port ready')
stream=port.open('r+b',buffering=0)
def report(msg):
    stream.write((msg+'\n').encode())
    print(msg)
import io, threading, shutil
mirror=Path('/opt/driftlark')
mirror.mkdir(exist_ok=True)
state=Path('/var/lib/driftdev-files.json')
managed=set(json.loads(state.read_text())) if state.exists() else set()
wall='/usr/share/wallpapers/Driftlark/contents/images/1672x941.png'
targets={
    'artwork/wing.png':wall,
    'artwork/driftlark.png':'/usr/share/pixmaps/driftlark.png',
    'artwork/icon.png':'/usr/share/icons/hicolor/64x64/apps/driftlark.png',
    'installer/branding.desc':'/usr/share/calamares/branding/driftlark/branding.desc',
    'installer/settings.conf':'/usr/share/driftlark-installer/calamares/settings.conf',
    'installer/driftlark-install.desktop':'/usr/share/applications/driftlark-install.desktop',
    'apps/welcome/welcome.py':'/usr/bin/driftlark-welcome',
}
def target(name):
    if name in targets:
        return targets[name]
    if name.startswith(('desktop/defaults/usr/share/','desktop/defaults/etc/xdg/')):
        return '/'+name[len('desktop/defaults/'):]
    if name.startswith('installer/modules/'):
        return ('/usr/share/driftlark-installer/calamares/' + name[10:] if name.endswith('.conf')
                else '/usr/lib/calamares/'+name[10:])
    if name in ('system/diagnostics.py','system/updates.py','system/kernel-guard.py'):
        return '/usr/lib/driftlark/'+Path(name).stem

def replace(path,data,mode=0o644):
    if path.is_file() and path.read_bytes()==data:
        return False
    path.parent.mkdir(exist_ok=True,parents=True)
    tmp=path.with_name('.'+path.name+'.sync')
    tmp.write_bytes(data)
    tmp.chmod(mode)
    tmp.replace(path)
    return True

glass=Path('/usr/share/driftlark/glass')
pending=threading.Event()
process=None
def pump(proc):
    for line in proc.stdout:
        report('Glass '+line[:240].strip())
    report('Glass exited '+str(proc.wait()))

def refresh():
    global process
    global wallpaper
    while True:
        time.sleep(3)
        for p in Path('/proc').glob('[0-9]*/comm'):
            try:
                if p.stat().st_uid!=user.pw_uid or p.read_text().strip()!='plasmashell':
                    continue
                env=dict(x.split('=',1) for x in p.with_name('environ').read_bytes().decode(errors='replace').split('\0') if '=' in x)
                if not getattr(refresh,'logged',False):
                    report('Desktop: plasmashell '+env.get('DISPLAY',''))
                    refresh.logged=True
                if pending.is_set() and (glass/'main.py').exists():
                    pending.clear()
                    if process and process.poll() is None:
                        process.terminate()
                        process.wait(8)
                    # Run the shell in the desktop user's session, never as root.
                    env.update(HOME=user.pw_dir,USER=user.pw_name,PYTHONPATH=str(lib/'usr/lib/python3/dist-packages'),DRIFT_DEV='1')
                    process=subprocess.Popen(['/usr/bin/python3','-Bu',str(glass/'main.py')],user=user.pw_uid,group=user.pw_gid,extra_groups=[],env=env,cwd=user.pw_dir,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors='replace')
                    threading.Thread(target=pump,args=(process,),daemon=True).start()
                if wallpaper:
                    path=wallpaper
                    cmd=['runuser','-u','driftdev','--','env']+[k+'='+env[k] for k in ('DISPLAY','XAUTHORITY','DBUS_SESSION_BUS_ADDRESS','XDG_RUNTIME_DIR') if k in env]
                    result=subprocess.run(cmd+['plasma-apply-wallpaperimage',path],timeout=15)
                    if not result.returncode:
                        report('Wallpaper applied')
                        if path==wallpaper:
                            wallpaper=None
                break
            except (OSError,subprocess.TimeoutExpired):
                continue
wallpaper=None
threading.Thread(target=refresh,daemon=True).start()
token=next(x.split('=',1)[1] for x in Path('/proc/cmdline').read_text().split() if x.startswith('driftdev.token='))
stream.write((token+'\n').encode())
report('READY')
dirty=False
for line in io.BufferedReader(stream,65536):
    try:
        msg=json.loads(line)
        if msg['action']=='view':
            if msg['name'] in ('files','settings','home','notices','controls','launcher','test','light','dark','small','medium','large','normal'):
                replace(Path('/run/drift-view'),(msg['name']+' '+str(time.time())).encode())
            continue
        if msg['action']=='resume':
            stream.write((token+'\n').encode())
            refresh.logged=False
            report('READY')
            continue
        if msg['action']=='flush':
            os.sync()
            report('FLUSHED')
            continue
        if msg['action']=='stop':
            subprocess.run(['systemctl','poweroff'])
            break
        if msg['action']=='commit':
            names=set(msg['paths'])
            if dirty or process is None:
                pending.set()
                dirty=False
            for old in managed-names:
                (mirror/old).unlink(missing_ok=True)
                dest=target(old)
                if dest:
                    original=Path('/run/devmode/base'+dest)
                    if original.is_file():
                        replace(Path(dest),original.read_bytes(),original.stat().st_mode & 0o777)
                    else:
                        Path(dest).unlink(missing_ok=True)
                report('Removed '+old)
            managed &= names
            replace(state,json.dumps(sorted(managed)).encode())
            report('Synced '+str(len(managed))+' files' if managed==names else 'Incomplete sync')
            continue
        name=msg['path']
        if name.startswith('/') or '..' in Path(name).parts:
            raise ValueError('path')
        body=base64.b64decode(msg['data'],validate=True)
        if hashlib.sha256(body).hexdigest()!=msg['sha']:
            raise ValueError('checksum')
        updated=replace(mirror/name,body)
        dest=target(name)
        if dest:
            mode=0o755 if dest.startswith(('/usr/bin/','/usr/lib/driftlark/')) else 0o644
            if replace(Path(dest),body,mode) and dest==wall:
                new='/usr/local/share/dev-wall-'+msg['sha'][:12]+'.png'
                replace(Path(new),body)
                wallpaper=new
        managed.add(name)
        if updated and name.startswith('desktop/defaults/usr/share/driftlark/glass/'):
            dirty=True
        if updated:
            report('OK '+name+' '+msg['sha'][:12])
    except Exception as e:
        report('ERROR '+str(e)[:180])
