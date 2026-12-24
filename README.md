# X88 Pro 13 / RK3528 fnOS custom build

只在 `chenyimaio` 自己的 fork 操作；不向上游仓库提交。

## 我们修改/新增的文件（最小化）

| 仓库 | 路径 | 用途 |
|---|---|---|
| `chenyimaio/kernel` | `.github/workflows/build-x88pro13-fnos.yml` | 编译 6.1.172 内核 + 模块 + DTB 调整 + 组装可刷 TF 卡 fnOS img |
| `chenyimaio/kernel` | `custom/x88pro13-fnos-defconfig.fragment` | 基于 `rockchip_linux_defconfig` 的增量配置（HDMI/VOP2/Mali450/VPU/Btrfs/proc-io） |
| `chenyimaio/kernel` | `custom/boot.cmd` | U-Boot 启动脚本源码，生成 `boot.scr` |
| `chenyimaio/kernel` | `custom/patch-dtb.sh` | 对 `rk3528-x88pro13.dtb` 做 25MHz TF 限速 + GPU 中断/时钟修复 |

直接改动/新增的源码文件只有上述 4 个；其余全部由 GitHub Actions 在 CI 中从上游拉取并编译，不上传大体积内核源码或镜像。

## 工作流产物（Release `x88pro13-fnos`）

- `Image_v61` — 6.1.172 内核镜像（约 30-37MB）
- `kmods-6.1.172.tar.gz` — `/lib/modules/6.1.172` 模块包
- `rk3528-x88pro13-gpu2.dtb` — 已打补丁的 DTB
- `boot.scr` — U-Boot 脚本
- `fnnas_rockchip_x88pro13_k6.1.172_x88pro13-custom.img.gz` — 可直接用 Rufus/dd 写入 TF 卡、免串口的完整 fnOS 镜像

## 刷机方式

1. 下载 `fnnas_rockchip_x88pro13_k6.1.172_x88pro13-custom.img.gz`。
2. Rufus 选择该 `.img.gz` 直接写入 TF 卡（或 `gunzip -c ... | sudo dd of=/dev/sdX bs=4M status=progress`）。
3. TF 卡插回 X88 Pro 13，断电重上电；**不要执行 `fnnas-install`**（会写 eMMC 安卓）。
4. 从路由器找 IP，浏览器访问 `http://<IP>:5666` 初始化 fnOS；SSH `chenyi/123`。

## 已验证的硬件状态（2026-12-23）

- HDMI 1920x1080i60 (`/dev/fb0`, `/dev/dri/card0`)
- Mali-450 GPU `/dev/mali` + devfreq 300MHz
- `ffmpeg h264_rkmpp`/`hevc_rkmpp` 1080p 解码/编码、4K H.264 解码
- `end0` 192.168.2.5，Web UI 5666 HTTP 200
- `/proc/1/io` 正常（fnOS 进程管理可用）
