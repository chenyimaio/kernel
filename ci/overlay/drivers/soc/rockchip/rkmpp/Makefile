# SPDX-License-Identifier: GPL-2.0
#
# Rockchip MPP (Media Process Platform) kernel service driver, out-of-tree
# source from Rockchip vendor kernels adapted for mainline 6.18.
#
obj-$(CONFIG_ROCKCHIP_MPP) := rk_mpp_ext.o

rk_mpp_ext-y := mpp_service.o mpp_common.o mpp_iommu.o \
	mpp_rkvdec2.o mpp_rkvdec2_link.o mpp_rkvenc2.o \
	mpp_vdpu2.o mpp_vdpu1.o mpp_iep2.o

ccflags-y += -I$(src) -I$(src)/include -I$(src)/include/uapi
ccflags-y += -DCONFIG_ROCKCHIP_MPP_SERVICE=1 -DCONFIG_ROCKCHIP_MPP_PROC_FS=1 \
	-DCONFIG_ROCKCHIP_MPP_RKVDEC2=1 -DCONFIG_ROCKCHIP_MPP_RKVENC2=1 \
	-DCONFIG_ROCKCHIP_MPP_VDPU2=1 -DCONFIG_ROCKCHIP_MPP_VDPU1=1 \
	-DCONFIG_ROCKCHIP_MPP_IEP2=1
ccflags-y += -DMPP_VERSION='"ext618-rk3528"'
