#!/bin/bash
set -euo pipefail
if [[ $# != 4 ]]; then
    echo "Usage: $0 LIVE_ISO OVMF_CODE OVMF_VARS NEW_TEST_DIRECTORY" >&2
    exit 2
fi
iso=$(realpath -- "$1")
code=$(realpath -- "$2")
vars=$(realpath -- "$3")
work=$(realpath -m -- "$4")
mkdir -- "$work"
cp -- "$vars" "$work/UEFI_VARS.fd"
qemu-img create -f qcow2 "$work/install.qcow2" 64G
qemu-img create -f qcow2 "$work/untouched.qcow2" 64G
# Write a sentinel into the disposable second virtual disk.
qemu-io -f qcow2 -c 'write -P 0x59 1M 4M' "$work/untouched.qcow2"
(cd "$work" && sha256sum untouched.qcow2 > untouched.sha256)
exec qemu-system-x86_64 -machine q35,accel=kvm -cpu host -smp 2 -m 4096 \
    -drive "if=pflash,format=raw,unit=0,readonly=on,file=$code" \
    -drive "if=pflash,format=raw,unit=1,file=$work/UEFI_VARS.fd" \
    -drive "if=virtio,format=qcow2,file=$work/install.qcow2" \
    -drive "if=virtio,format=qcow2,file=$work/untouched.qcow2" \
    -device qemu-xhci -drive "if=none,id=media,format=raw,readonly=on,file=$iso" -device usb-storage,drive=media \
    -nic none -no-reboot
