#!/bin/sh
set -eu
mkdir -p /dev /sys /proc /run
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
echo 'Driftlark Dev: boot'
mount -t tmpfs tmpfs /run
mkdir -p /run/devmode/base /run/devmode/data /root
for m in virtio_pci virtio_blk squashfs overlay ext4; do modprobe "$m" || :; done
for n in 1 2 3 4 5; do test -b /dev/vdb && break; sleep 1; done
test "$(cat /sys/block/vda/serial)" = DRIFTBASE
test "$(cat /sys/block/vdb/serial)" = DRIFTDEV
base=/run/devmode/base
data=/run/devmode/data
mount -t squashfs -o ro /dev/vda "$base"
echo 'Driftlark Dev: base mounted'
if [ "$(dd if=/dev/vdb bs=1 count=16 2>/dev/null)" = DRIFTLARK-NEW-01 ]; then
    mount --bind /dev "$base/dev"
    busybox chroot "$base" /usr/sbin/mkfs.ext4 -F -q -L DRIFTDEV /dev/vdb
    umount "$base/dev"
    dd if=/dev/zero of=/dev/vdb bs=16 count=1
fi
mount -t ext4 /dev/vdb "$data"
mkdir -p "$data/upper" "$data/work"
mount -t overlay -o lowerdir="$base",upperdir="$data/upper",workdir="$data/work" overlay /root
echo 'Driftlark Dev: overlay mounted'
mkdir -p /root/usr/local/lib/driftdev /root/etc/systemd/system/multi-user.target.wants
cp /dev-qt /root/usr/local/lib/driftdev/qt.deb
cp /dev-sip /root/usr/local/lib/driftdev/sip.deb
cp /dev-agent /root/usr/local/lib/driftdev/agent.py

cp /dev-service /root/etc/systemd/system/driftdev.service
ln -sf ../driftdev.service /root/etc/systemd/system/multi-user.target.wants/driftdev.service
echo 'devmode' >/root/etc/hostname
echo '127.0.0.1 localhost devmode' >/root/etc/hosts
echo 'tmpfs /tmp tmpfs nosuid,nodev 0 0' >/root/etc/fstab
mkdir -p /root/etc/sddm.conf.d
printf '[Autologin]\nUser=driftdev\nSession=plasmax11.desktop\nRelogin=false\n' >/root/etc/sddm.conf
ln -sf /lib/systemd/system/graphical.target /root/etc/systemd/system/default.target
printf 'QT_QUICK_BACKEND=software\nLIBGL_ALWAYS_SOFTWARE=1\n' >/root/etc/environment
for d in run proc sys dev; do mount --move /$d /root/$d; done
for pkg in kwin radio light; do
    cp "/dev-$pkg" /root/run/driftdev.deb
    busybox chroot /root /usr/bin/dpkg-deb -x /run/driftdev.deb / || echo "Cannot unpack $pkg"
done
exec run-init /root /sbin/init </root/dev/console >/root/dev/console 2>&1
