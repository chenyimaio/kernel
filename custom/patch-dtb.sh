#!/bin/bash
# Patch official rk3528-x88pro13.dtb for X88 Pro 13 TF-card boot with vendor 6.1.172 + Mali-450 GPU.
# Result matches the on-box verified working-gpu2.dtb (100713 bytes) property-for-property.
set -euo pipefail

SRC="${1:?usage: patch-dtb.sh <input.dtb> <output.dtb>}"
DST="${2:?usage: patch-dtb.sh <input.dtb> <output.dtb>}"

cp -f "${SRC}" "${DST}"

# 1) TF card (/mmc@ffc30000): remove UHS modes, limit to 25 MHz (0x017d7840)
MMC=/mmc@ffc30000
for prop in sd-uhs-sdr104 sd-uhs-sdr50 sd-uhs-sdr25 sd-uhs-sdr12 cap-sd-highspeed; do
    fdtput -r "${DST}" "${MMC}" "${prop}" 2>/dev/null || true
done
fdtput -t x "${DST}" "${MMC}" max-frequency 0x017d7840

# 2) GPU (/gpu@ff700000): enable Mali-450, align interrupt-names and clocks with RK Mali driver
GPU=/gpu@ff700000
fdtput -t s "${DST}" "${GPU}" status okay
fdtput -t s "${DST}" "${GPU}" interrupt-names \
    "Mali_GP_IRQ" "Mali_GP_MMU_IRQ" "IRQPP" \
    "Mali_PP0_IRQ" "Mali_PP0_MMU_IRQ" \
    "Mali_PP1_IRQ" "Mali_PP1_MMU_IRQ"
fdtput -t x "${DST}" "${GPU}" clocks \
    0x00000007 0x00000016 0x00000002 0x00000113 0x00000002 0x0000010e
fdtput -t s "${DST}" "${GPU}" clock-names \
    "clk_mali" "aclk_gpu_mali" "pclk_gpu"

echo "Patched DTB: ${DST} ($(stat -c%s "${DST}") bytes)"
