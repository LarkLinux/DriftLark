#!/bin/bash
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
for file in release/sign-kernel.sh system/larkramfs-init-bottom build/vbox.sh release/verify-release.sh qa/check-archive-signatures.sh build/cache-initramfs.sh build/remaster-media.sh build/build-iso.sh build/larkkernel.sh build/larktest.sh release/keyring.sh release/publish.sh release/promote.sh build/live-session.sh build/0999-driftlark-name build/branding.hook.chroot build/locale.hook.chroot \
    build/live-root-cache.sh build/refresh-live-packages.hook.chroot \
    build/verify-iso.sh build/check-initramfs.sh build/initramfs.hook.chroot \
    packaging/build-debs.sh packaging/base.preinst packaging/base.postrm \
    packaging/security.postinst packaging/security.prerm packaging/security.postrm \
    build/installer.hook.chroot installer/build-calamares.sh installer/finalize-target.sh \
    installer/grub-install.sh installer/launch.sh qa/boot-live.sh release/archive.sh release/sign-iso.sh; do
    bash -n "$file"
done
bash qa/identity.sh
python3 -B -m unittest discover -s qa -v
cmake -S . -B out/check -DCMAKE_BUILD_TYPE=Debug
cmake --build out/check --parallel
ctest --test-dir out/check --output-on-failure
