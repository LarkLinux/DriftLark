#!/bin/bash
set -euo pipefail
export LC_ALL=C
umask 022
repo=$(cd -- "$(dirname -- "$0")/.." && pwd)
profile=${2:-all}
case "$profile" in
    all|system) ;;
    *) echo 'Expected package profile all or system.' >&2; exit 2 ;;
esac
out=$(realpath -m -- "${1:-$repo/out/debs}")
snapshot=$(cat "$repo/build/snapshot.txt")
version="${DRIFTLARK_VERSION:-0.1.0~nightly9}"
if [[ $# -lt 3 ]]; then
    export DRIFTLARK_VERSION="$version"
    exec python3 -B "$repo/build/larkbuild.py" packages "$out" "$profile"
fi
dpkg --validate-version "$version"
dpkg --compare-versions "$version" ge '0.1.0~nightly9' || {
    echo 'LarkBoot requires a package version of at least 0.1.0~nightly9.' >&2
    exit 1
}
test "$(dpkg --print-architecture)" = amd64
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
export SOURCE_DATE_EPOCH="${SOURCE_DATE_EPOCH:-$(date -u -d "${snapshot:0:8} ${snapshot:9:2}:${snapshot:11:2}:${snapshot:13:2}" +%s)}"
mkdir -p -- "$out"

package() {
    local name=$1 arch=$2 depends=$3 description=$4
    local replaces_base=${5:-false}
    local root="$work/$name"
    mkdir -p -- "$root/DEBIAN"
    local doc="$root/usr/share/doc/$name"
    install -Dm644 "$repo/packaging/copyright" "$doc/copyright"
    if [[ $name == driftlark-branding ]]; then
        install -m644 "$repo/BRAND.md" "$doc/BRAND.md"
        printf '\nBundled GRUB font notices follow.\n\n' >> "$doc/copyright"
        cat "$repo/artwork/font-license.txt" >> "$doc/copyright"
    fi
    {
        printf 'Package: %s\nVersion: %s\nArchitecture: %s\n' "$name" "$version" "$arch"
        printf 'Maintainer: Driftlark Linux <maintainers@driftlark.invalid>\nSection: misc\nPriority: optional\n'
        test -z "$depends" || printf 'Depends: %s\n' "$depends"
        if [[ "$replaces_base" == true ]]; then
            printf 'Breaks: driftlark-base (<< %s)\nReplaces: driftlark-base (<< %s)\n' "$version" "$version"
        fi
        printf 'Description: %s\n' "$description"
    } > "$root/DEBIAN/control"
    if [[ "$arch" == amd64 && "$name" != driftlark-desktop ]]; then
        local binary=driftlark-projects
        if [[ $name == driftlark-fastfetch ]]; then
            binary=fastfetch
            printf 'Provides: fastfetch\nConflicts: fastfetch\nReplaces: fastfetch\n' >> "$root/DEBIAN/control"
        fi
        dpkg-shlibdeps -O "$root/usr/bin/$binary" |
            sed -n 's/^shlibs:Depends=/Depends: /p' >> "$root/DEBIAN/control"
        grep -q '^Depends: ' "$root/DEBIAN/control"
    fi
    dpkg-deb --root-owner-group --build "$root" "$out"
}

deps() {
    sed '/^$/d' "$repo/packaging/$1.depends" | paste -sd, -
}

root_files="$repo/system/root"
case "$3" in
    fastfetch)
        mkdir -p "$work/debian"
        printf 'Source: driftlark\n\nPackage: driftlark-fastfetch\nArchitecture: amd64\n' > "$work/debian/control"
        (cd "$work"
         bash "$repo/packaging/fastfetch/build.sh" "$work/driftlark-fastfetch"
         package driftlark-fastfetch amd64 '' 'Fastfetch with native DriftLark logo detection')
        ;;
    projects)
        cmake -S "$repo" -B "$work/cmake" -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/usr
        cmake --build "$work/cmake" --parallel "${CMAKE_BUILD_PARALLEL_LEVEL:-$(nproc)}"
        ctest --test-dir "$work/cmake" --output-on-failure

        mkdir -p "$work/debian"
        printf 'Source: driftlark\n\nPackage: driftlark-projects\nArchitecture: amd64\n' > "$work/debian/control"
        DESTDIR="$work/driftlark-projects" cmake --install "$work/cmake"
        (cd "$work" && package driftlark-projects amd64 '' 'Local project profiles and application launcher')
        ;;
    base)
        # The base package retains the established dpkg diversion across upgrades.
        base="$work/driftlark-base"
        install -d "$base/etc" "$base/usr/lib"
        ln -s driftlark/os-release "$base/usr/lib/os-release"
        ln -s ../usr/lib/driftlark/os-release "$base/etc/os-release"
        for script in preinst postrm; do
            install -Dm755 "$repo/packaging/base.$script" "$base/DEBIAN/$script"
        done

        cp -a "$root_files/etc/." "$base/etc/"
        rm -- "$base/etc/kernel/preinst.d/driftlark-boot-space" "$base/etc/driftlark/firewall.nft"
        find "$base/etc" -type f -printf '/etc/%P\n' | sort > "$base/DEBIAN/conffiles"

        package driftlark-base all \
            "driftlark-core (= $version), driftlark-release (= $version), driftlark-defaults (= $version), driftlark-branding (= $version), driftlark-utils (= $version)" \
            'Driftlark system entry point and legacy configuration owner'
        ;;
    base-files)
        install -Dm644 "$root_files/usr/lib/driftlark/os-release" \
            "$work/driftlark-base-files/usr/lib/driftlark/os-release"
        for file in issue issue.net motd; do
            install -Dm644 "$root_files/usr/share/driftlark/$file" \
                "$work/driftlark-base-files/usr/share/driftlark/$file"
        done
        package driftlark-base-files all '' 'Driftlark operating system identity' true
        ;;
    release)
        release="$work/driftlark-release"
        install -d "$release/usr/share/driftlark"
        printf 'package_version=%s\ndebian_suite=trixie\ndebian_snapshot=%s\n' "$version" "$snapshot" \
            > "$release/usr/share/driftlark/release-info"
        install -Dm644 "$repo/release/apt/driftlark.sources.example" \
            "$release/usr/share/doc/driftlark-release/driftlark.sources.example"
        install -Dm644 "$repo/release/apt/driftlark.pref.example" \
            "$release/usr/share/doc/driftlark-release/driftlark.pref.example"
        package driftlark-release all "driftlark-base-files (= $version)" 'Driftlark release and archive configuration'
        ;;
    branding)
        branding="$work/driftlark-branding"
        install -Dm644 "$repo/artwork/driftlark.png" "$branding/usr/share/pixmaps/driftlark.png"
        install -Dm644 "$repo/artwork/icon.png" "$branding/usr/share/icons/hicolor/64x64/apps/driftlark.png"
        sh "$repo/artwork/install-grub.sh" "$branding"
        package driftlark-branding all '' 'Driftlark boot and distribution artwork' true
        ;;
    defaults)
        # Keep existing administrator configurations in base during the transition.
        # Defaults owns the pre-install hook, which works with both kernel packages.
        defaults="$work/driftlark-defaults"
        install -Dm755 "$root_files/etc/kernel/preinst.d/driftlark-boot-space" \
            "$defaults/etc/kernel/preinst.d/driftlark-boot-space"
        package driftlark-defaults all "driftlark-security (= $version)" 'Driftlark kernel installation policy' true
        ;;
    security)
        security="$work/driftlark-security"
        install -Dm644 "$root_files/etc/driftlark/firewall.nft" "$security/etc/driftlark/firewall.nft"
        install -d "$security/DEBIAN"
        printf '%s\n' /etc/driftlark/firewall.nft > "$security/DEBIAN/conffiles"
        for program in updates kernel-guard; do
            install -Dm755 "$repo/system/$program.py" "$security/usr/lib/driftlark/$program"
        done
        install -Dm755 "$repo/system/larkramfs-init-bottom" "$security/usr/share/initramfs-tools/scripts/init-bottom/larkramfs"
        install -Dm644 "$repo/system/larkramfs.py" "$security/usr/lib/driftlark/larkramfs.py"
        install -Dm644 "$repo/system/bootcheck.py" "$security/usr/lib/driftlark/bootcheck.py"
        install -Dm644 "$repo/system/maintenance.py" "$security/usr/lib/driftlark/maintenance.py"
        for module in larkkernel larkresources larkdev larkagent larkcheckpoints; do
            install -Dm644 "$repo/system/$module.py" "$security/usr/lib/driftlark/$module.py"
        done
        install -Dm644 "$repo/system/larkpkg.py" "$security/usr/lib/driftlark/larkpkg.py"
        install -d "$security/usr/bin"
        ln -s ../lib/driftlark/updates "$security/usr/bin/lark"
        ln -s ../lib/driftlark/updates "$security/usr/bin/larkpkg"
        install -Dm644 "$repo/system/repository.py" "$security/usr/lib/driftlark/repository.py"
        install -Dm644 "$repo/release/apt/driftlark.pref.example" "$security/usr/share/driftlark/driftlark.pref.example"
        ln -s ../lib/driftlark/updates "$security/usr/bin/larkrepo"
        ln -s ../lib/driftlark/updates "$security/usr/bin/driftlark-updates"
        install -Dm644 "$root_files/usr/lib/systemd/user/driftlark.slice" "$security/usr/lib/systemd/user/driftlark.slice"
        install -d "$security/usr/lib/systemd/system"
        install -m644 "$root_files"/usr/lib/systemd/system/driftlark-* "$security/usr/lib/systemd/system/"
        for script in postinst prerm postrm; do
            install -Dm755 "$repo/packaging/security.$script" "$security/DEBIAN/$script"
        done
        package driftlark-security all 'python3, apt, ca-certificates, initramfs-tools, network-manager, nftables, apparmor, init-system-helpers, systemd' \
            'Driftlark firewall and update safeguards' true
        ;;
    firmware)
        firmware="$work/driftlark-firmware"
        install -d "$firmware"
        package driftlark-firmware all "$(deps firmware)" 'Firmware and microcode for supported amd64 hardware'
        ;;
    core)
        core="$work/driftlark-core"
        install -d "$core"
        package driftlark-core all "$(deps base), driftlark-firmware (= $version), driftlark-security (= $version)" \
            'Driftlark amd64 system platform'
        ;;
    utils)
        utils="$work/driftlark-utils"
        install -d "$utils/usr/bin"
        install -Dm755 "$repo/system/diagnostics.py" "$utils/usr/lib/driftlark/diagnostics"
        ln -s ../lib/driftlark/diagnostics "$utils/usr/bin/driftlark-diagnostics"
        ln -s driftlark-diagnostics "$utils/usr/bin/larkdoctor"
        install -Dm755 "$repo/system/larkadmin.py" "$utils/usr/lib/driftlark/larkadmin"
        for name in larkconfig larkinit larkrecovery larkboot larkramfs; do
            ln -s ../lib/driftlark/larkadmin "$utils/usr/bin/$name"
        done
        ln -s driftlark-updates "$utils/usr/bin/larkupdate"
        package driftlark-utils all "driftlark-security (= $version), driftlark-base-files (= $version), python3, grub2-common, util-linux, systemd, mokutil, sbsigntool, openssl, git, bubblewrap, kmod" \
            'Driftlark console tools' true
        ;;
    desktop)
        cp -a "$repo/desktop/defaults/." "$work/driftlark-desktop/"
        python3 -B "$repo/packaging/glass-assets.py" "$work/driftlark-desktop"
        chmod 0755 "$work/driftlark-desktop/usr/bin/larkfiles" "$work/driftlark-desktop/usr/bin/larksettings" "$work/driftlark-desktop/usr/bin/larkterminal"
        install -Dm644 "$repo/desktop/defaults/usr/share/driftlark/glass/wing.png" "$work/driftlark-desktop/usr/share/wallpapers/Driftlark/contents/images/1672x941.png"
        install -Dm755 "$repo/apps/welcome/welcome.py" "$work/driftlark-desktop/usr/bin/driftlark-welcome"
        bash "$repo/desktop/genie/build.sh" "$work/driftlark-desktop/usr/lib/x86_64-linux-gnu/qt6/plugins/kwin/effects/plugins/larkgenie.so"
        package driftlark-desktop amd64 "$(deps desktop)" 'Driftlark Wayland integration and desktop applications'
        ;;
    live)
        install -Dm755 "$repo/installer/disks.py" "$work/driftlark-live/usr/bin/driftlark-installer-disks"
        install -Dm755 "$repo/build/0999-driftlark-name" "$work/driftlark-live/usr/lib/live/config/0999-driftlark-name"
        install -Dm755 "$repo/build/live-session.sh" "$work/driftlark-live/usr/lib/driftlark/live-session"
        install -Dm755 "$repo/build/check-initramfs.sh" "$work/driftlark-live/usr/lib/driftlark/check-live-initramfs"
        install -Dm644 "$repo/build/live-session.desktop" "$work/driftlark-live/etc/xdg/autostart/driftlark-live.desktop"
        install -Dm644 "$repo/build/live-automount.conf" "$work/driftlark-live/etc/xdg/kded_device_automounterrc"
        package driftlark-live all 'driftlark-desktop, xdg-user-dirs, live-boot, live-boot-initramfs-tools, live-config, live-config-systemd' 'Driftlark live boot integration'
        ;;
    installer)
        installer="$work/driftlark-installer"
        extra=
        case "$(cat "$repo/installer/profile")" in
        native)
            install -Dm755 "$repo/installer/larkinstall.sh" "$installer/usr/bin/driftlark-install"
            ;;
        fallback)
            extra=', calamares (= 3.3.14-1+driftlark2), x11-xserver-utils'
            configuration="$installer/usr/share/driftlark-installer/calamares"
            install -Dm644 "$repo/installer/settings.conf" "$configuration/settings.conf"
            branding="$installer/usr/share/calamares/branding/driftlark"
            install -Dm644 "$repo/installer/branding.desc" "$branding/branding.desc"
            ln -s /usr/share/pixmaps/driftlark.png "$branding/driftlark.png"
            for module in "$repo"/installer/modules/*.conf; do
                install -Dm644 "$module" "$configuration/modules/$(basename "$module")"
            done
            for job in driftlarkguard driftlarklayout driftlarktrace; do
                for file in module.desc main.py; do
                    install -Dm644 "$repo/installer/modules/$job/$file" \
                        "$installer/usr/lib/calamares/modules/$job/$file"
                done
            done
            install -Dm755 "$repo/installer/launch.sh" "$installer/usr/bin/driftlark-install"
            install -Dm644 "$repo/installer/driftlark-install.desktop" "$installer/usr/share/applications/driftlark-install.desktop"
            ;;
        *) echo 'Invalid installer profile' >&2; exit 1 ;;
        esac
        for module in main plan preferences pages target worker deployment; do
            install -Dm644 "$repo/installer/larkinstall/$module.py" "$installer/usr/share/driftlark/larkinstall/$module.py"
        done
        install -Dm644 "$repo/installer/disks.py" "$installer/usr/share/driftlark/larkinstall/disks.py"
        install -Dm755 "$repo/installer/larkinstall/apply" "$installer/usr/lib/driftlark/larkinstall-apply"
        install -Dm755 "$repo/installer/larkinstall.sh" "$installer/usr/bin/larkinstall"
        install -Dm644 "$repo/installer/larkinstall.desktop" "$installer/usr/share/applications/larkinstall.desktop"
        install -Dm755 "$repo/installer/finalize-target.sh" "$installer/usr/lib/driftlark/finalize-target"
        install -Dm755 "$repo/installer/grub-install.sh" "$installer/usr/lib/driftlark/grub-install"
        package driftlark-installer all \
            "driftlark-live, tzdata, xkb-data, rsync, fdisk, e2fsprogs, dosfstools, cryptsetup, cryptsetup-initramfs, util-linux, keyutils, pkexec$extra" \
            'Driftlark offline installer and disk policy'
        ;;
    *) exit 2 ;;
esac
