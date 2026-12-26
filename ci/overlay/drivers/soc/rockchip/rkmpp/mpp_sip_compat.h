/* SPDX-License-Identifier: GPL-2.0 */
#ifndef __MPP_SIP_COMPAT_H
#define __MPP_SIP_COMPAT_H
#include <linux/arm-smccc.h>
struct arm_smccc_res sip_smc_vpu_reset(u32 arg0, u32 arg1, u32 arg2);
#endif
