#!/bin/sh
# boot.cmd for X88 Pro 13 (RK3528) TF-card fnOS with vendor 6.1.172 kernel
# Installed as /boot.scr on mmcblk0p1 (BOOT) via `mkimage -C none -A arm64 -O linux -T script -d boot.cmd boot.scr`
setenv bootargs "root=/dev/mmcblk0p2 rootwait rootfstype=btrfs console=tty1 console=ttyS0,1500000 loglevel=4 rw"
load mmc 1:1 0x00280000 /Image_v61
load mmc 1:1 0x08300000 /dtb/rockchip/rk3528-x88pro13-gpu2.dtb
booti 0x00280000 - 0x08300000
