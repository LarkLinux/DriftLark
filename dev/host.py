import socket, secrets, sys, os, subprocess, shutil, threading, time, json, base64, hashlib, msvcrt
from pathlib import Path

dev=Path(__file__).resolve().parent
root=dev.parent
out=root/'out/dev'
os.chdir(out)
lock=open('running.lock','a+b')
try:
    msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
except OSError:
    raise SystemExit('Driftlark Dev is already running')
marker=Path('glass-resume.json')
resume=marker.exists()
started=time.monotonic()
print(time.strftime('%H:%M:%S'),'Resume' if resume else 'Cold boot',flush=True)

if not resume or not Path('glass-boot.img').is_file():
    # Extra initramfs archive. The original kernel, initrd and squashfs stay read-only.
    archive=bytearray()
    for i,(name,src) in enumerate([('dev-init','init.sh'),('dev-agent','agent.py'),
                                   ('dev-service','sync.service'),('dev-qt','../out/dev/deps/python3-pyqt6.deb'),('dev-sip','../out/dev/deps/python3-pyqt6.sip.deb'),('dev-kwin','../out/dev/deps/kwin-x11.deb'),('dev-radio','../out/dev/deps/rfkill.deb'),('dev-light','../out/dev/deps/brightnessctl.deb'),('TRAILER!!!',None)],1):
        body=(dev/src).read_bytes() if src else b''
        if src and not src.endswith('.deb'):
            body=body.replace(b'\r\n',b'\n')
        archive.extend(b'070701')
        for value in (i,0o100755 if name=='dev-init' else 0o100644,0,0,1,0,len(body),0,0,0,0,len(name)+1,0):
            archive.extend(f'{value:08x}'.encode())
        for data in (name.encode()+b'\0',body):
            archive.extend(data)
            archive.extend(bytes(-len(archive)%4))
    with open('glass-boot.img','wb') as f,open('initrd','rb') as source:
        shutil.copyfileobj(source,f)
        f.write(bytes(-f.tell()%4))
        f.write(archive)
if not Path('changes.raw').exists():
    if Path('glass.qcow2').exists() or resume:
        raise SystemExit('Missing backing disk changes.raw')
    with open('new.tmp','wb') as f:
        f.write(b'DRIFTLARK-NEW-01')
        f.truncate(4<<30)
    os.rename('new.tmp','changes.raw')
for flag in ('stop','save','capture','force-quit'):
    Path(flag).unlink(missing_ok=True)
listener=socket.socket()
listener.bind(('127.0.0.1',0))
listener.listen()
listener.settimeout(1)
monitor=socket.socket()
monitor.bind(('127.0.0.1',0))
monitor.listen(1)
monitor.settimeout(1)
token=json.loads(marker.read_text())['token'] if resume else secrets.token_hex(24)
disk=Path('glass.qcow2')
if not disk.exists():
    if resume:
        raise RuntimeError('Missing glass.qcow2')
    subprocess.run([str(root/'out/iso-builder/qemu/qemu-img.exe'),'create','-f','qcow2',
                    '-F','qcow2' if Path('desktop.qcow2').exists() else 'raw','-b','desktop.qcow2' if Path('desktop.qcow2').exists() else 'changes.raw','desktop.tmp'],check=True)
    os.rename('desktop.tmp',disk)

cores=int(json.loads(marker.read_text())['cores']) if resume else int(os.getenv('DRIFT_CORES','1'))
print('CPU',cores,flush=True)
args=[str(root/'out/iso-builder/qemu/qemu-system-x86_64.exe'),
      '-name','Driftlark Dev','-machine','q35','-accel','tcg,thread='+('multi' if cores>1 else 'single')+',tb-size=512',
      '-cpu','max','-m','6144','-smp',str(cores),'-nic','none','-display','sdl',
      '-vga','std','-device','qemu-xhci','-device','usb-tablet',
      '-kernel','kernel','-initrd','glass-boot.img','-no-reboot',
      '-append','rdinit=/dev-init console=tty0 console=ttyS0,115200 panic=0 loglevel=3 driftdev.token='+token,
      '-drive','file=base.sqfs,format=raw,if=none,id=base,readonly=on',
      '-device','virtio-blk-pci,drive=base,serial=DRIFTBASE',
      '-drive','file=glass.qcow2,cache=writeback,format=qcow2,if=none,id=data',
      '-device','virtio-blk-pci,drive=data,serial=DRIFTDEV',
      '-serial','file:serial.log','-monitor','none',
      '-device','virtio-serial-pci','-chardev',f'socket,id=sync,host=127.0.0.1,port={listener.getsockname()[1]},server=off,reconnect-ms=1000',
      '-device','virtserialport,chardev=sync,name=org.driftlark.sync']
if resume:
    args+=['-loadvm','desktop','-S']
args+=['-chardev',f'socket,id=control,host=127.0.0.1,port={monitor.getsockname()[1]},server=off',
       '-object','monitor-qmp,id=devmon,chardev=control']
proc=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                      stderr=open('qemu.log','wb'),creationflags=subprocess.CREATE_NO_WINDOW)
print('QEMU',proc.pid,flush=True)
while proc.poll() is None:
    try:
        control,_=monitor.accept()
        break
    except socket.timeout:
        continue
else:
    raise SystemExit(proc.returncode)
monitor.close()
control.settimeout(360)
qfile=control.makefile('rb')
def qmp(command,**kwargs):
    control.sendall(json.dumps({'execute':command,'arguments':kwargs}).encode()+b'\n')
    while True:
        line=qfile.readline()
        if not line:
            raise RuntimeError('QEMU monitor closed')
        obj=json.loads(line)
        if 'error' in obj:
            raise RuntimeError(obj['error'])
        if 'return' in obj:
            return obj['return']

def hmp(cmd):
    return qmp('human-monitor-command',**{'command-line':cmd}).strip()

assert 'QMP' in json.loads(qfile.readline())
qmp('qmp_capabilities')
if resume:
    qmp('cont')
    marker.unlink()
    print('Restored desktop in %.1f s' % (time.monotonic()-started),flush=True)
def suspend():
    print('Saving desktop...',flush=True)
    qmp('stop')
    try:
        listing=hmp('info snapshots')
        if any('desktop' in line.split() for line in listing.splitlines()):
            err=hmp('delvm desktop')
            if err:
                raise RuntimeError(err)
        err=hmp('savevm desktop')
        if err or not any('desktop' in line.split() for line in hmp('info snapshots').splitlines()):
            raise RuntimeError(err or 'snapshot not found')
        tmp=Path('resume.tmp')
        tmp.write_text(json.dumps({'token':token,'cores':cores}))
        tmp.replace(marker)
    except Exception as e:
        print('Save failed:',e,flush=True)
        qmp('cont')
        return False
    print('Saved desktop',flush=True)
    qmp('quit')
    return True

while proc.poll() is None:
    try:
        channel,_=listener.accept()
        channel.settimeout(360)
        reader=channel.makefile('rb')
        if resume:
            channel.sendall(b'{"action":"resume"}\n')
        if reader.readline(256).strip()==token.encode():
            break
        reader.close()
        channel.close()
    except (ConnectionError,socket.timeout):
        if Path('force-quit').exists():
            proc.terminate()
            sys.exit()
else:
    raise SystemExit(proc.returncode)
listener.close()
channel.settimeout(None)
def receive():
    try:
        listen()
    except ConnectionError:
        pass
def listen():
    for line in reader:
        print(time.strftime('%H:%M:%S'),line.decode(errors='replace').strip()[:300],flush=True)
        if line.strip()==b'FLUSHED':
            flushed.set()
        if line.strip()==b'READY':
            ready.set()
ready=threading.Event()
flushed=threading.Event()
threading.Thread(target=receive,daemon=True).start()
def snapshot():
    paths=[root/'CMakeLists.txt']
    for folder in ('artwork','apps','desktop/defaults','installer','system','packaging'):
        paths.extend((root/folder).rglob('*'))
    result={}
    for path in paths:
        rel=path.relative_to(root)
        if any(s in ('concepts','__pycache__','node_modules','.git') or s.startswith('.env') for s in rel.parts):
            continue
        if path.suffix.lower() not in ('.png','.svg','.pf2','.txt','.cpp','.h','.qml','.sh','.py','.desktop','.conf','.desc','.js','.json','.user','.service','.timer','.nft',''):
            continue
        if path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(root):
            stat=path.stat()
            if stat.st_size<=16*1024*1024:
                result[rel.as_posix()]=(stat.st_mtime_ns,stat.st_size)
    return result

def send(message):
    channel.sendall(json.dumps(message,separators=(',',':')).encode()+b'\n')


previous={}
active=False
while proc.poll() is None:
    if Path('force-quit').exists():
        proc.terminate()
        break
    if ready.is_set():
        ready.clear()
        previous={}
        active=True
    if active:
        try:
            if Path('view').exists():
                view=Path('view').read_text().strip()
                Path('view').unlink()
                send({'action':'view','name':view})
            if Path('capture').exists():
                Path('capture').unlink()
                qmp('screendump',filename='screen.png',format='png')
            if Path('save').exists():
                Path('save').unlink()
                send({'action':'flush'})
                if flushed.wait(30):
                    flushed.clear()
                    if suspend():
                        break
                else:
                    print('Guest did not acknowledge flush',flush=True)
            if Path('stop').exists():
                send({'action':'stop'})
                break
            files=snapshot()
            if previous!=files:
                for name,stamp in files.items():
                    if previous.get(name)==stamp:
                        continue
                    data=(root/name).read_bytes()
                    send({'action':'write','path':name,'sha':hashlib.sha256(data).hexdigest(),
                          'data':base64.b64encode(data).decode()})
                send({'action':'commit','paths':sorted(files)})
                previous=files
        except ConnectionError:
            break
        except OSError as e:
            print(e,flush=True)
    time.sleep(.8)
proc.wait()
print('QEMU exited',proc.returncode,flush=True)
