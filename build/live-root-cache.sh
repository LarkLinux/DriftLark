#!/bin/bash
# Sourced by build-iso.sh after live-build has generated its configuration.

live_root_cache_key() (
    cd -- "$1" || exit 1
    local legacy_repo=${2:-} file directory package profile replacement
    if [[ -n "$legacy_repo" ]]; then
        profile=$(awk -F '\t' '
            $1 == "live-build" || $1 == "debootstrap" { print }
            END { if (NR == 0) exit 1 }
        ' build-info.txt | sort) || exit 1
        [[ "$profile" == debootstrap$'\t'*$'\n'live-build$'\t'* ]] || exit 1
    else
        profile=$(dpkg-query -W -f='${binary:Package}\t${Version}\n' debootstrap live-build | sort) || exit 1
    fi
    for file in config/common config/bootstrap config/chroot; do
        [[ -r "$file" ]] || exit 1
    done
    {
        printf '%s\n' 'driftlark-live-root-v1'
        printf '%s\n' "$profile"
        for file in config/common config/bootstrap config/chroot; do
            printf '%s\n' "$file"
            awk '/^LB_/ && !/^LB_CACHE/ && !/^LB_CHROOT_SQUASHFS/ { print }' "$file"
        done
        for directory in config/package-lists config/archives config/preseed config/hooks \
            config/includes.bootstrap config/includes.chroot_before_packages config/includes.chroot; do
            if [[ -d "$directory" ]]; then
                find "$directory" \( -type f -o -type l \) -print0 | sort -z |
                    while IFS= read -r -d '' file; do
                        if [[ -n "$legacy_repo" ]]; then
                            # Older builds applied these files inside live-build.
                            case "$file" in
                                config/hooks/live/0900-driftlark-locales.hook.chroot)
                                    replacement=build/locale.hook.chroot ;;
                                config/hooks/live/0910-driftlark-installer.hook.chroot)
                                    replacement=build/installer.hook.chroot ;;
                                config/hooks/live/0990-driftlark-initramfs.hook.chroot)
                                    replacement=build/initramfs.hook.chroot ;;
                                config/includes.chroot/usr/lib/driftlark/finalize-target)
                                    replacement=installer/finalize-target.sh ;;
                                *) replacement= ;;
                            esac
                            if [[ -n "$replacement" ]] && cmp -s "$file" "$legacy_repo/$replacement"; then
                                continue
                            fi
                        fi
                        printf '%s ' "$(stat -c '%f:%u:%g' -- "$file")"
                        if [[ -L "$file" ]]; then
                            printf '%s -> %s\n' "$file" "$(readlink -- "$file")"
                        else
                            sha256sum -- "$file" || exit 1
                        fi
                    done || exit 1
            fi
        done
        for package in debs/*.deb; do
            dpkg-deb --showformat='${Package}\t${Architecture}\t${Depends}\t${Pre-Depends}\t${Recommends}\t${Suggests}\t${Conflicts}\t${Breaks}\t${Provides}\t${Replaces}\t${Multi-Arch}\t${Essential}\t${Priority}\n' \
                --show "$package" || exit 1
        done | sort
    } | sha256sum | cut -d ' ' -f1
)

live_root_package_manifest() (
    cd -- "$1/debs"
    for package in *.deb; do
        identity=$(dpkg-deb --showformat='${Package}\t${Version}' --show "$package") || exit 1
        digest=$(sha256sum "$package" | cut -d ' ' -f1) || exit 1
        printf '%s\t%s\t%s\n' "$identity" "$digest" "$package"
    done | sort
)

live_root_restore() {
    local root
    [[ -f "$cache_entry/root.tar.zst" && -s "$cache_entry/packages.tsv" ]] || return 1
    if [[ -L "$cache_entry" || -L "$cache_entry/root.tar.zst" || -L "$cache_entry/packages.tsv" ||
          ! -f "$cache_entry/SHA256SUMS" || -L "$cache_entry/SHA256SUMS" ]] ||
        ! (cd "$cache_entry" && sha256sum root.tar.zst packages.tsv | cmp -s - SHA256SUMS); then
        echo "Unverified Live cache, preserving it separately." >&2
        mv -T -- "$cache_entry" "$cache_entry.unverified.$(date +%s).$$" || return 1
        return 1
    fi
    root=$(mktemp -d -- "$work/.live-root.XXXXXXXX") || return 1
    if ! zstd -dc -- "$cache_entry/root.tar.zst" |
        tar -xpf - --numeric-owner --acls --xattrs --xattrs-include='*' -C "$root"; then
        rm -rf -- "$root"
        return 1
    fi
    if [[ ! -s "$root/var/lib/dpkg/status" || ! -x "$root/usr/bin/dpkg" ]]; then
        rm -rf -- "$root"
        return 1
    fi
    mv -T -- "$root" "$work/chroot" || { rm -rf -- "$root"; return 1; }
}

live_root_seed_from_iso() {
    local previous_key iso seed
    [[ -n "$previous" && -s "$previous/SHA256SUMS" ]] || return 1
    previous_key=$(live_root_cache_key "$previous" "$repo") || return 1
    [[ "$previous_key" == "$cache_key" ]] || return 1
    iso=$(awk '
        $2 ~ /^(\.\/)?[[:alnum:]][[:alnum:]._-]*\.iso$/ { print $2; count++ }
        END { exit count != 1 }
    ' "$previous/SHA256SUMS") || return 1
    (cd "$previous"; awk -v image="$iso" '$2 == image' SHA256SUMS | sha256sum --check --strict -) || return 1
    seed=$(mktemp -d -- "$work/.iso-seed.XXXXXXXX") || return 1
    if ! xorriso -osirrox on -indev "$previous/$iso" \
            -extract /live/filesystem.squashfs "$seed/root.squashfs" ||
        ! unsquashfs -no-progress -processors 2 -d "$seed/root" "$seed/root.squashfs"; then
        rm -rf -- "$seed"
        return 1
    fi
    if [[ ! -s "$seed/root/var/lib/dpkg/status" || ! -x "$seed/root/usr/bin/dpkg" ]]; then
        rm -rf -- "$seed"
        return 1
    fi
    mv -T -- "$seed/root" "$work/chroot" || { rm -rf -- "$seed"; return 1; }
    rm -rf -- "$seed"
}

live_root_queue_refresh() {
    local cached_manifest=$1
    awk -F '\t' '
        FILENAME == ARGV[1] { oldVersion[$1]=$2; oldHash[$1]=$3; next }
        !($1 in oldHash) || oldHash[$1] != $3 { print $1 "\t" oldVersion[$1] "\t" $2 "\t" $4 }
    ' "$cached_manifest" "$work/live-packages.tsv" > "$work/config/driftlark-refresh.tsv"
    if [[ -s "$work/config/driftlark-refresh.tsv" ]]; then
        install -m 0755 "$repo/build/refresh-live-packages.hook.chroot" \
            "$work/config/hooks/live/0001-driftlark-refresh.hook.chroot"
    fi
}

live_root_save() (
    umask 077
    local staging
    [[ ! -e "$cache_entry" ]] || return 0
    staging=$(mktemp -d -- "$cache_parent/.pending.XXXXXXXX") || exit 1
    trap 'rm -rf -- "$staging"' EXIT
    tar -C "$work/chroot" --one-file-system --numeric-owner --acls \
        --xattrs --xattrs-include='*' -cpf - . | zstd -q -T2 -3 -o "$staging/root.tar.zst" || exit 1
    install -m 0600 "$work/live-packages.tsv" "$staging/packages.tsv" || exit 1
    (cd "$staging" && sha256sum root.tar.zst packages.tsv > SHA256SUMS) || exit 1
    if ! mv -T -- "$staging" "$cache_entry"; then
        [[ -s "$cache_entry/root.tar.zst" && -s "$cache_entry/packages.tsv" ]]
    fi
)

apply_live_product_hooks() {
    unshare --mount --propagation private bash -euo pipefail -c '
        root=$1
        store=$2
        runner=$3
        init_hook=$4
        shift 4
        mount -t proc -o ro proc "$root/proc"
        mount -t sysfs -o ro sysfs "$root/sys"
        mount --bind /dev "$root/dev"
        for hook; do
            chroot "$root" /bin/sh -s < "$hook"
        done
        bash "$runner" "$root" "$store" "$init_hook"
    ' driftlark-hooks "$work/chroot" "$out/.initramfs-cache" "$repo/build/cache-initramfs.sh" \
        "$repo/build/initramfs.hook.chroot" "$repo/build/locale.hook.chroot" \
        "$repo/build/installer.hook.chroot" "$repo/build/branding.hook.chroot"
}
