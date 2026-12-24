# X88 Pro 13 / RK3528 fnOS 自定义构建（最小化 fork）

只在 `chenyimaio` 自己的 fork 里操作，不向上游提交，也不上传大体积内核源码或镜像。

## 仓库分工（两级流水线）

| 仓库 | 我们修改的文件 | 作用 |
|---|---|---|
| `chenyimaio/kernel` | `.github/workflows/build-x88pro13-kernel.yml`、`custom/x88pro13-fnos-defconfig.fragment`、`custom/patch-dtb.sh`、`custom/boot.cmd` | 从上游 `rockchip-linux/kernel develop-6.1`（6.1.172）编译内核 + 模块，打 DTB 补丁，发布到 Release `x88pro13-kernel` |
| `chenyimaio/fnnas` | `.github/workflows/build-x88pro13-img.yml`、`custom/apply-userspace.sh` | 拉取 `chenyimaio/kernel` 最新 Release 的 `Image_v61`/`kmods-6.1.172.tar.gz`/`rk3528-x88pro13-gpu2.dtb`/`boot.scr`，基于官方基础镜像组装 TF 卡 img，并应用用户态补丁，发布到 Release `x88pro13-fnos-img` |

`mpp`、`libmali` 保持干净上游 fork，不上传任何文件。

## 用户态补丁（`custom/apply-userspace.sh`，每次构建自动应用）

1. **GPU 图标**：`fnos-gpu-status.service` 从 `/sys/class/devfreq/ff700000.gpu` + `/sys/kernel/debug/mali/gpu_memory` 采集 Mali-450 状态写入 `/run/fnos-gpu-status.json`；nginx 通过 `zz-fnos-gpu.conf` 提供 `/assets/gpu_status.json` 和打过补丁的 `ResourceMonitor-*.js`（替换 `resmoGpu` RPC 为 fetch，并加 `vendor` 回退），**不改动 `/usr/trim/www` 监视源文件**，避免 nginx reload 死循环。
2. **关闭检查更新红点**：打补丁的主 `index-CuNthXIm.js` 禁用登录后自动触发 `CheckUpdateAfterSystemInit`，并让 `liveupdate.check` 结果不产生新版本提示（自编译 6.1.172 内核不能用官方更新）。若日后需要自建更新接口，可在此脚本中把 `liveupdate.check` 替换为我们的 GitHub Release 清单。
3. **数据库/服务兼容**：`fnos-firstboot-fixes.service` 首次启动幂等修补 `pg_hba.conf` / `pgbouncer/pg_hba.conf` 的 `ai_manager` trust、`CREATE ROLE ai_manager`、`OfficialAppUsers` 组，并重载 PostgreSQL/pgbouncer、重启 `ai_manager`。新安装和旧版升级都会执行（幂等）。
4. **内核模块**：`/lib/modules/6.1.172` + `depmod`。

## 发布产物

- 内核 Release：https://github.com/chenyimaio/kernel/releases/tag/x88pro13-kernel
  - `Image_v61`（42.4 MB，6.1.172）
  - `kmods-6.1.172.tar.gz`（5.7 MB）
  - `rk3528-x88pro13-gpu2.dtb`（100845 B，25 MHz TF + Mali-450 GPU 修复）
  - `boot.scr`、`SHA256SUMS`
- 镜像 Release：https://github.com/chenyimaio/fnnas/releases/tag/x88pro13-fnos-img
  - `fnnas_rockchip_x88pro13_k6.1.172_x88pro13-custom.img.gz`（1.86 GB，可直接刷 TF 卡）
  - `.sha256`

## 触发与更新

- 修改 `chenyimaio/kernel` 的 `custom/**` 或工作流 → 自动重编内核并更新 Release `x88pro13-kernel`。
- 手动触发 `chenyimaio/fnnas` 的 `Build X88 Pro 13 fnOS img`（或每周一 03:17 UTC 定时）→ 拉取最新内核 Release 重打 img + 应用用户态补丁。

## 刷机步骤

1. 下载 `fnnas_rockchip_x88pro13_k6.1.172_x88pro13-custom.img.gz`。
2. Rufus 直接选 `.img.gz` 写入 TF 卡（或 `gunzip -c ... | sudo dd of=/dev/sdX bs=4M status=progress`）。
3. TF 卡插回 X88 Pro 13，断电重上电；**不要执行 `fnnas-install`**（会写 eMMC 安卓）。
4. 从路由器找 IP，浏览器访问 `http://<IP>:5666` 初始化 fnOS；SSH `chenyi/123`。

## 已验证特性（2026-12-23 实机）

- HDMI 1920x1080i60（`/dev/fb0`、`/dev/dri/card0`）
- Mali-450 GPU `/dev/mali` + devfreq 300 MHz + Web GPU 图标
- `ffmpeg h264_rkmpp`/`hevc_rkmpp` 1080p 解码/编码、4K H.264 解码
- `end0` 192.168.2.5，Web UI 5666 HTTP 200
- `/proc/1/io` 正常（fnOS 进程管理可用）
