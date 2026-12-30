#!/usr/bin/python3
"""Incremental DriftLark builds. The plan command never runs build tools."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
ART = 'artwork/install-grub.sh artwork/theme.txt artwork/bird.png artwork/wing.png artwork/wing18.pf2 artwork/wing26.pf2 artwork/font-license.txt'
SYSTEM = {
    'base': 'packaging/base.preinst packaging/base.postrm system/root/etc',
    'base-files': 'system/root/usr/lib/driftlark/os-release system/root/usr/share/driftlark',
    'release': 'release/apt',
    'branding': ART + ' BRAND.md artwork/driftlark.png artwork/icon.png',
    'defaults': 'system/root/etc/kernel/preinst.d/driftlark-boot-space',
    'security': 'system/root/etc/driftlark/firewall.nft system/bootcheck.py system/larkramfs.py system/larkramfs-init-bottom system/repository.py system/larkpkg.py system/larkkernel.py system/larkresources.py system/larkdev.py system/larkagent.py system/larkcheckpoints.py release/apt/driftlark.pref.example system/maintenance.py system/updates.py system/kernel-guard.py system/root/usr/lib/systemd/system system/root/usr/lib/systemd/user packaging/security.postinst packaging/security.prerm packaging/security.postrm',
    'firmware': 'packaging/firmware.depends',
    'core': 'packaging/base.depends',
    'utils': 'system/larkadmin.py system/diagnostics.py',
}
ALL = {
    **SYSTEM,
    'fastfetch': 'packaging/fastfetch',
    'projects': 'apps/projects CMakeLists.txt qa/installer-ui.cpp installer/ui/LanguageForm.h installer/ui/Shell.h',
    'desktop': 'packaging/glass-assets.py desktop/defaults desktop/genie apps/welcome/welcome.py packaging/desktop.depends',
    'live': 'installer/disks.py build/0999-driftlark-name build/live-session.sh build/check-initramfs.sh build/live-session.desktop build/live-automount.conf',
    'installer': 'installer/profile installer/disks.py installer/larkinstall installer/larkinstall.sh installer/larkinstall.desktop installer/settings.conf installer/branding.desc installer/modules installer/launch.sh installer/finalize-target.sh installer/grub-install.sh installer/driftlark-install.desktop',
}
CALA = 'installer/build-calamares.sh installer/patch-calamares.py installer/DriftlarkDisks.h installer/ui'
MEDIA = 'build/grub.cfg build/media-id build/media-info build/live-profile.conf'
LIVE = 'build/build-iso.sh build/desktop-optional.list build/live-root-cache.sh build/refresh-live-packages.hook.chroot build/locale.hook.chroot build/branding.hook.chroot build/installer.hook.chroot'
INIT = 'system/bootcheck.py system/larkramfs.py system/larkramfs-init-bottom build/cache-initramfs.sh build/initramfs.hook.chroot build/check-initramfs.sh build/branding.hook.chroot artwork/driftlark.png'
KERNEL = 'build/larkkernel.sh kernel/config.fragment kernel/check-config.py kernel/patches/6.12'


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def key(*values):
    return hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()


def sources(paths, root=ROOT, exclude=()):
    items = []
    for rel in paths.split():
        top = root / rel
        if not top.exists():
            raise FileNotFoundError(top)
        for path in sorted([top, *top.rglob('*')]):
            name = path.relative_to(root).as_posix()
            if name in exclude or '__pycache__' in path.parts or path.suffix == '.pyc':
                continue
            if path.is_symlink():
                value = ['link', os.readlink(path)]
                if path.is_file():
                    value.append(digest(path))
            else:
                value = 'dir' if path.is_dir() else digest(path)
            items.append((name, path.stat(follow_symlinks=False).st_mode, value))
    return key(items)


def fingerprints(names, tools=None):
    tools = tools or {}
    script = (ROOT / 'packaging/build-debs.sh').read_text()
    common, recipes = script.split('case "$3" in\n')
    version = os.getenv('DRIFTLARK_VERSION') or re.search(r'DRIFTLARK_VERSION:-([^}]+)', common)[1]
    epoch = os.getenv('SOURCE_DATE_EPOCH', '')
    snapshot = digest(ROOT / 'build/snapshot.txt')
    result = {}
    for name in names:
        if name == 'calamares':
            result[name] = key(sources(CALA), snapshot, epoch, tools.get('native'))
            continue
        recipe = recipes.split('    ' + name + ')\n', 1)[1].split('\n        ;;', 1)[0]
        omit = (SYSTEM['defaults'], 'system/root/etc/driftlark/firewall.nft') if name == 'base' else ()
        result[name] = key(common, recipe, version, epoch, snapshot,
                           sources('packaging/copyright ' + ALL[name], exclude=omit),
                           tools.get('deb'), tools.get('native') if name in ('projects','fastfetch','desktop') else None)
    return result


def plan(tools=None):
    result = fingerprints([*ALL, 'calamares'], tools)
    result['kernel'] = sources(KERNEL)
    result['initramfs'] = key(sources(INIT + ' build/snapshot.txt packaging/base.depends packaging/firmware.depends'),
                              (tools or {}).get('live'))
    result['rootfs'] = key(result, sources(LIVE))
    result['grub'] = sources('build/grub.cfg ' + ART)
    result['iso'] = key(result, sources(MEDIA + ' build/verify-iso.sh build/remaster-media.sh'))
    return result


def tool_versions(native=False, live=False):
    def query(*packages):
        return subprocess.check_output(['dpkg-query', '-W', '-f=' + r'${binary:Package}=${Version}\n',
                                        *packages], text=True)
    result = {'deb': query('dpkg', 'xz-utils')}
    result['deb'] += repr([(k, os.getenv(k)) for k in
                           ('DPKG_DEB_COMPRESSOR_TYPE', 'DPKG_DEB_COMPRESSOR_LEVEL')])
    if native:
        result['native'] = query('g++', 'gcc', 'cmake', 'binutils', 'dpkg-dev', '*-dev')
    if live:
        result['live'] = query('debootstrap', 'live-build', 'xorriso', 'squashfs-tools',
                               'debian-archive-keyring', 'grub-common')
    return result


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        f.write(json.dumps(data, sort_keys=True, indent=2).encode())
    tmp.replace(path)


def read(path):
    try:
        data = json.loads(path.read_bytes())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def cache():
    path = Path(os.getenv('LARKBUILD_CACHE') or ROOT / 'out' / ('.larkbuild-' + str(os.getuid())))
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.is_symlink() or path.stat().st_uid != os.getuid() or path.stat().st_mode & 0o022:
        raise PermissionError(f'Use a private build cache: {path}')
    return path.resolve()


def lock(directory):
    import fcntl
    handle = (directory / 'lock').open('a')
    fcntl.flock(handle, fcntl.LOCK_EX)
    return handle


def run(*args):
    print('+', *args, flush=True)
    subprocess.run(args, check=True)


def valid(entry, fingerprint):
    meta = read(entry / 'state.json')
    name = meta.get('file')
    if meta.get('key') != fingerprint or not isinstance(name, str) or not re.fullmatch(r'[\w.+~%-]+\.deb', name):
        return None
    path = entry / name
    if path.is_file() and not path.is_symlink() and digest(path) == meta.get('sha256'):
        return path
    return None


def materialize(entry, fingerprint, output, build):
    entry.mkdir(parents=True, exist_ok=True)
    path = valid(entry, fingerprint)
    if not path:
        print('BUILD', entry.name, flush=True)
        with tempfile.TemporaryDirectory(dir=entry) as tmp:
            debs = Path(tmp) / 'debs'
            debs.mkdir()
            build(debs)
            artifact, = debs.glob('*.deb')
            if artifact.is_symlink() or not artifact.stat().st_size:
                raise ValueError(artifact)
            state = {'file': artifact.name, 'key': fingerprint, 'sha256': digest(artifact)}
            path = entry / artifact.name
            artifact.replace(path)
            atomic(entry / 'state.json', state)
    else:
        print('REUSE', entry.name, flush=True)
    output.mkdir(parents=True, exist_ok=True)
    dest = output / path.name
    if dest.is_symlink():
        raise ValueError(dest)
    if not dest.is_file() or digest(dest) != digest(path):
        with tempfile.TemporaryDirectory(dir=output) as tmp:
            copy = Path(tmp) / path.name
            shutil.copy(path, copy)
            copy.replace(dest)
    return dest


def packages(out, profile, previous=''):
    names = {'system': SYSTEM, 'all': ALL, 'calamares': ['calamares']}[profile]
    tools = tool_versions(profile != 'system')
    keys = fingerprints(names, tools)
    store = cache() / 'packages'
    store.mkdir(exist_ok=True)
    with lock(store):
        for name, fingerprint in keys.items():
            def build(debs):
                if name == 'calamares':
                    run('bash', ROOT / 'installer/build-calamares.sh', debs, previous)
                    source = debs.parent / 'calamares-source'
                    if source.exists() and not (out.parent / 'calamares-source').exists():
                        shutil.copytree(source, out.parent / 'calamares-source')
                else:
                    run('bash', ROOT / 'packaging/build-debs.sh', debs, profile, name)
                if fingerprints([name], tools)[name] != fingerprint:
                    raise RuntimeError(f'Inputs changed during build: {name}')
            materialize(store / name, fingerprint, out, build)


def render(template, old_template, old_config):
    tokens = ('@KERNEL_LIVE@', '@APPEND_LIVE@', '@INITRD_LIVE@', '@KERNEL_BACKUP@', '@INITRD_BACKUP@')
    old = old_template.splitlines()
    current = old_config.splitlines()
    if len(old) != len(current):
        raise ValueError('Live loader template changed shape')
    values = {}
    for before, after in zip(old, current):
        pattern = re.escape(before)
        found = []
        for token in sorted(tokens, key=before.find):
            if token in before:
                pattern = pattern.replace(re.escape(token), r'(.+?)')
                found.append(token)
        match = re.fullmatch(pattern, after)
        if not match or len(found) != len(match.groups()):
            raise ValueError('Cannot recover live-build substitutions')
        for name, value in zip(found, match.groups()):
            if values.setdefault(name, value) != value:
                raise ValueError('Inconsistent live-build substitution')
    for token in tokens:
        template = template.replace(token, values[token])
    return template


def tree_digest(root):
    """Include ownership, links, modes, ACLs and xattrs without storing another rootfs."""
    if root.is_symlink() or not (root / 'var/lib/dpkg/status').is_file():
        return None
    with subprocess.Popen(['tar', '--format=posix', '--sort=name', '--one-file-system', '--numeric-owner',
                           '--acls', '--xattrs', '--xattrs-include=*',
                           '--pax-option=delete=atime,delete=ctime,exthdr.name=%d/PaxHeaders/%f',
                           '-C', root, '-cf', '-', '.'], stdout=subprocess.PIPE) as proc:
        with proc.stdout as stream:
            value = hashlib.file_digest(stream, 'sha256').hexdigest()
        if proc.wait():
            raise RuntimeError('Cannot verify rootfs')
        return value


def image_keys(work):
    keys = plan(tool_versions(True, True))
    files = {p.name: digest(p) for p in (work / 'debs').glob('*.deb')}
    return key(keys['rootfs'], files), key(keys['iso'], files)


def rootfs(work, publish):
    previous = work.parent / '.larkbuild-last-rootfs.json'
    fingerprint, _ = image_keys(work)
    if publish:
        if read(work / 'inputs.json').get('root') != fingerprint:
            raise RuntimeError('Rootfs inputs changed during build')
        checksum = tree_digest(work / 'chroot')
        if not checksum:
            raise RuntimeError('Missing rootfs')
        atomic(previous, dict(root=fingerprint, work=work.name, sha256=checksum))
        return
    atomic(work / 'inputs.json', dict(root=fingerprint))
    state = read(previous)
    if (state.get('root') == fingerprint and re.fullmatch(r'build\.\w+', state.get('work', ''))
            and state.get('sha256')):
        path = work.parent / state['work'] / 'chroot'
        if tree_digest(path) == state['sha256']:
            (work / 'reuse-path').write_text(str(path) + '\n')


def media(work, publish):
    previous = work.parent / '.larkbuild-last-iso.json'
    state = read(previous)
    root_key, full_key = image_keys(work)
    if publish:
        image, = work.glob('*.iso')
        if read(work / 'inputs.json') != dict(root=root_key, full=full_key):
            raise RuntimeError('Image inputs changed during build')
        atomic(previous, dict(root=root_key, full=full_key, work=work.name,
                              image=image.name, sha256=digest(image),
                              template=(ROOT / 'build/grub.cfg').read_text()))
        return
    atomic(work / 'inputs.json', dict(root=root_key, full=full_key))
    if (state.get('root') != root_key or not re.fullmatch(r'build\.\w+', state.get('work', ''))
            or not re.fullmatch(r'[\w.-]+\.iso', state.get('image', ''))):
        return
    old = work.parent / state['work'] / state['image']
    if not old.is_file() or digest(old) != state.get('sha256'):
        return
    if full_key == state.get('full'):
        (work / 'reuse-path').write_text(str(old.parent) + '\n')
        return
    if not state.get('template'):
        return
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        stage = Path(tmp)
        (stage / 'previous.cfg').write_text(state['template'])
        try:
            run('bash', ROOT / 'build/remaster-media.sh', old, stage)
        except subprocess.CalledProcessError:
            print('Media update failed, falling back to live-build.', flush=True)
            return
        (stage / old.name).replace(work / old.name)
    (work / 'media-ready').touch()


def kernel(args):
    version, revision, config, keyring, dest = args
    dest = Path(dest).resolve()
    if os.getuid() == 0:
        raise PermissionError('Run the kernel build as an unprivileged user')
    def signature():
        return key(sources(KERNEL), version, revision, digest(Path(config)), digest(Path(keyring)),
                   subprocess.check_output(['dpkg-query', '-W', 'gcc', 'binutils', 'make', 'dpkg-dev', '*-dev', 'pahole'], text=True), os.getenv('SOURCE_DATE_EPOCH', ''))
    stamp = signature()
    directory = cache() / 'kernel'
    directory.mkdir(exist_ok=True)
    with lock(directory):
        record = directory / (stamp + '.json')
        state = read(record)
        if state.get('path'):
            prior = Path(state['path'])
            sums = prior / 'SHA256SUMS'
            if sums.is_file() and digest(sums) == state.get('sha256') and subprocess.run(
                    ['sha256sum', '--strict', '--quiet', '-c', 'SHA256SUMS'], cwd=prior).returncode == 0:
                # A previously recorded checksum does not replace upstream authentication.
                archive = prior / f'linux-{version}.tar.xz'
                run('bash', '-o', 'pipefail', '-c',
                    'xz -dc -- "$1" | gpgv --keyring "$2" "$3" -',
                    'verify-source', archive, Path(keyring).resolve(), archive.with_suffix('.sign'))
                if prior != dest:
                    if dest.exists():
                        raise FileExistsError(dest)
                    dest.parent.mkdir(exist_ok=True, parents=True)
                    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
                        copy = Path(tmp) / 'artifacts'
                        run('cp', '-a', '--reflink=auto', prior, copy)
                        copy.rename(dest)
                print('REUSE', dest)
                return
        run('bash', ROOT / 'build/larkkernel.sh', *args, '--uncached', stamp)
        if stamp != signature():
            raise RuntimeError('Kernel inputs changed during build')
        atomic(record, dict(path=str(dest), sha256=digest(dest / 'SHA256SUMS')))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('plan')
    p.add_argument('--baseline', type=Path, default=ROOT / 'out/larkbuild-plan.json')
    p.add_argument('--save', action='store_true')
    p = sub.add_parser('packages')
    p.add_argument('out', type=Path)
    p.add_argument('profile', choices=('all', 'system', 'calamares'))
    p.add_argument('previous', nargs='?', default='')
    p = sub.add_parser('kernel')
    p.add_argument('args', nargs=5)
    for stage in ('media', 'rootfs'):
        p = sub.add_parser(stage)
        p.add_argument('work', type=Path)
        p.add_argument('--publish', action='store_true')
    p = sub.add_parser('render')
    p.add_argument('stage', type=Path)
    args = parser.parse_args()
    if args.command == 'plan':
        old = read(args.baseline)
        current = plan()
        for name, stamp in current.items():
            print('SAME   ' if old.get(name) == stamp else 'CHANGED' if name in old else 'NEW    ', name)
        if args.save:
            atomic(args.baseline, current)
    elif args.command == 'packages':
        packages(args.out.resolve(), args.profile, args.previous)
    elif args.command == 'kernel':
        kernel(args.args)
    elif args.command == 'rootfs':
        rootfs(args.work.resolve(), args.publish)
    elif args.command == 'media':
        media(args.work.resolve(), args.publish)
    else:
        stage = args.stage
        (stage / 'grub.cfg').write_text(render((ROOT / 'build/grub.cfg').read_text(),
                                              (stage / 'previous.cfg').read_text(),
                                              (stage / 'installed.cfg').read_text()))


if __name__ == '__main__':
    main()
