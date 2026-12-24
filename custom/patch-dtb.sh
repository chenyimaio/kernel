#!/bin/bash
# Patch rk3528-x88pro13.dtb for X88 Pro 13 TF-card boot with vendor 6.1.172 + Mali-450 GPU.
# Input DTB comes from ophub/fnnas x88pro13 base image BOOT partition (100757 bytes).
set -euo pipefail

SRC="${1:?usage: patch-dtb.sh <input.dtb> <output.dtb>}"
DST="${2:?usage: patch-dtb.sh <input.dtb> <output.dtb>}"

cp -f "${SRC}" "${DST}"

# 1) TF card (mmc@ffc30000): remove UHS modes, limit to 25MHz for stability
MMC=/soc/mmc@ffc30000
for prop in sd-uhs-sdr104 sd-uhs-sdr50 sd-uhs-sdr25 sd-uhs-sdr12 cap-sd-highspeed; do
    fdtput -r "${DST}" "${MMC}" "${prop}" 2>/dev/null || true
done
# 0x17d7840 = 25 MHz
fdtput -t x "${DST}" "${MMC}" max-frequency 0x17d7840

# 2) GPU: enable Mali-450, align interrupt-names and clocks with Android/RK Mali driver
GPU=/soc/gpu@ff700000
fdtput -t s "${DST}" "${GPU}" status okay
# interrupt-names in Android format (fixes "First PP core not specified")
fdtput -t s "${DST}" "${GPU}" interrupt-names \
    "Mali_GP_IRQ" "Mali_GP_MMU_IRQ" "IRQPP" \
    "Mali_PP0_IRQ" "Mali_PP0_MMU_IRQ" \
    "Mali_PP1_IRQ" "Mali_PP1_MMU_IRQ"
# clocks: clk_mali, aclk_gpu_mali, pclk_gpu (fixes -14 EPROBE_DEFER)
fdtput -t x "${DST}" "${GPU}" clocks 0x07 0x16 0x02 0x113 0x02 0x10e
fdtput -t s "${DST}" "${GPU}" clock-names "clk_mali" "aclk_gpu_mali" "pclk_gpu"

echo "Patched DTB: ${DST} ($(stat -c%s "${DST}") bytes)"
