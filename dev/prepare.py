from pathlib import Path
import sys, hashlib, os
root=Path(__file__).resolve().parents[1]
out=root/'out/dev'
out.mkdir(exist_ok=True)
sys.path.insert(0,str(root/'out/iso-builder/pycdlib'))
import pycdlib
if not (out/'base.sqfs').exists():
    image=root/'Driftlark-Linux-amd64-nightly6.iso'
    with image.open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest()!='4b8bbd42af81f809d7ef7205e4ea428cd2a4bd48bcde357ffc2d80db483f8c14':
            raise SystemExit('Unexpected nightly6 checksum')
    iso=pycdlib.PyCdlib()
    iso.open(str(image))
    for src,dest in [('vmlinuz-6.12.121+deb13-amd64','kernel'),('initrd.img-6.12.121+deb13-amd64','initrd'),('filesystem.squashfs','base.sqfs')]:
        print('Extracting',src,flush=True)
        tmp=out/(dest+'.part')
        iso.get_file_from_iso(local_path=str(tmp),rr_path='/live/'+src)
        os.replace(tmp,out/dest)
    iso.close()
print('Base ready',flush=True)
# Exact trixie binaries for the offline nightly6 VM. No host install required.
import subprocess
packages={
 'python3-pyqt6':('p/pyqt6/python3-pyqt6_6.9.0-2_amd64.deb','ae0c689bf08f2f67faddcf36d922b42bedf7143b3532da5bf7ef34859567d9c1'),
 'python3-pyqt6.sip':('p/pyqt6-sip/python3-pyqt6.sip_13.10.0-1+b1_amd64.deb','a98bc8e860918bb758e0a727fd263cd190f958a672a485ece20db83cb49f5940'),
 'kwin-x11':('k/kwin/kwin-x11_6.3.6-1+deb13u1_amd64.deb','cf11f86e90ad8478461268b2475aff7ae8301cad47de2bb3fb96a0cca0f3bda3'),
 'rfkill':('u/util-linux/rfkill_2.41.5-0+deb13u1_amd64.deb','a3aa5a05997bed2b306168b0281226300fc816486537fa240861494058adbaad'),
 'brightnessctl':('b/brightnessctl/brightnessctl_0.5.1-3.1_amd64.deb','69a8d5621acf61c3276f9750d2db07daccd9027d8c70b1893def7f765ab41838'),
}
(out/'deps').mkdir(exist_ok=True)
for name,(url,digest) in packages.items():
    target=out/'deps'/(name+'.deb')
    if not target.exists():
        data=subprocess.check_output(['curl.exe','-fsSL','--retry','2','https://deb.debian.org/debian/pool/main/'+url])
        if hashlib.sha256(data).hexdigest()!=digest:
            raise SystemExit('Bad download: '+name)
        target.write_bytes(data)
    if hashlib.sha256(target.read_bytes()).hexdigest()!=digest:
        raise SystemExit('Bad cached dependency: '+name)
