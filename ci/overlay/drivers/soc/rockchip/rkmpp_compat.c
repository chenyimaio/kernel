// SPDX-License-Identifier: GPL-2.0
/*
 * Compatibility glue for the out-of-tree Rockchip MPP driver on mainline
 * Linux 6.18.
 *
 * The vendor MPP driver expects a handful of symbols exported by Rockchip
 * vendor SoC drivers (SIP firmware calls, power-domain idle requests and
 * QoS save/restore).  Provide minimal implementations here so that the
 * driver links; the real power-domain and DVFS handling is done by the
 * mainline generic power domain / OPP frameworks.
 */
#include <linux/arm-smccc.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/types.h>
#include <linux/errno.h>
#include <linux/kernel.h>

#include <soc/rockchip/pm_domains.h>

#include "rkmpp/mpp_sip_compat.h"

#define PSCI_SIP_VPU_RESET	0x8200000c

struct arm_smccc_res sip_smc_vpu_reset(u32 arg0, u32 arg1, u32 arg2)
{
	struct arm_smccc_res res;

	arm_smccc_smc(PSCI_SIP_VPU_RESET, arg0, arg1, arg2, 0, 0, 0, 0, &res);
	return res;
}
EXPORT_SYMBOL_GPL(sip_smc_vpu_reset);

/*
 * Power-domain helpers used by the vendor MPP driver.  On mainline the
 * devices are attached to generic power domains through DT and runtime PM,
 * so these are reduced to bookkeeping no-ops.
 */
int rockchip_pmu_pd_on(struct device *dev)
{
	return 0;
}
EXPORT_SYMBOL_GPL(rockchip_pmu_pd_on);

int rockchip_pmu_pd_off(struct device *dev)
{
	return 0;
}
EXPORT_SYMBOL_GPL(rockchip_pmu_pd_off);

bool rockchip_pmu_pd_is_on(struct device *dev)
{
	return true;
}
EXPORT_SYMBOL_GPL(rockchip_pmu_pd_is_on);

int rockchip_pmu_idle_request(struct device *dev, bool idle)
{
	return 0;
}
EXPORT_SYMBOL_GPL(rockchip_pmu_idle_request);

int rockchip_save_qos(struct device *dev)
{
	return 0;
}
EXPORT_SYMBOL_GPL(rockchip_save_qos);

int rockchip_restore_qos(struct device *dev)
{
	return 0;
}
EXPORT_SYMBOL_GPL(rockchip_restore_qos);

void rockchip_dump_pmu(void)
{
}
EXPORT_SYMBOL_GPL(rockchip_dump_pmu);