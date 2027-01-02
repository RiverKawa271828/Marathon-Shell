<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/brand/assets/png/marathon-lockup-horizontal-1200.png">
    <img src="docs/brand/assets/png/marathon-lockup-horizontal-ink-1200.png" alt="Marathon" width="340">
  </picture>
</p>

# Marathon OS for 魅族 20

**简体中文** · [English](README.en.md)

[下载首个社区预览版 · 27010103](https://github.com/RiverKawa271828/Marathon-Shell/releases/tag/meizu-meizu20-27010103) · [全部版本](https://github.com/RiverKawa271828/Marathon-Shell/releases) · [安装与救援](docs/install/MEIZU20.md) · [保数据升级与回退](scripts/meizu20-update/README.md)

这是 [Marathon OS](https://github.com/patrickjquinn/Marathon-Shell) 在**魅族 20 标准版（m2381，骁龙 8 Gen 2）**上的社区移植。系统基于 postmarketOS，使用 Mu-UEFI 引导 Linux，桌面采用 Qt 6 和 Wayland，可通过 Deckard 运行 Android 应用。

> [!WARNING]
> 仅适用于魅族 20 标准版，不支持 20 Pro 或 20 INFINITY。全量刷写会清空 `userdata`，包括照片、应用和个人文件。请先备份到电脑，并准备可用的救援环境和官方线刷包。建议使用备用机体验。

## 当前适配情况

魅族 20 的日常功能已基本跑通。下表汇总多个版本的 [m2381 实机测试](devices/meizu/meizu20/HANDOFF.md)，主要还在优化相机画质、对焦和联网待机功耗。

| 功能 | 状态 | 实测范围与限制 |
| --- | --- | --- |
| 显示与触控 | ✅ 可用 | 1080 × 2400、120 Hz，自动亮度、点按和滑动正常 |
| GPU · OpenGL ES | ✅ 可用 | Adreno 740 使用 Freedreno，支持 OpenGL ES 3.2。快捷设置开合 6 轮平均约 115.8 FPS |
| GPU · Vulkan | ✅ 驱动可用 | Turnip 支持 Vulkan 1.4.363，vkmark 离屏 1080p 得分 2429。连续负载 15 分钟未见 GPU 挂起或重置 |
| 屏下指纹 | ✅ 可用 | 录入、锁屏解锁通过，重启后两根已录入的手指均可解锁 |
| 触感与灯效 | ✅ 可用 | 振动、触感反馈和环形灯效通过实测 |
| 通话、短信与音频 | ✅ 可用 | 实拨、通话距离感应、短信收发、麦克风与播放正常 |
| 移动数据 | ✅ 可用 | 5G 注册、运营商 DNS 解析和蜂窝 HTTPS 联网通过 |
| 双卡 | 🟡 部分可用 | 可识别两张 SIM，热插拔后主卡能恢复联网。双卡双待和副卡通话未确认 |
| Wi-Fi、蓝牙 | ✅ 可用 | 无线联网和蓝牙连接正常 |
| GPS / GNSS | ✅ 可用 | 窗边实测取得有效卫星定位，冷启动时定位服务偶有延迟 |
| NFC 与红外 | ✅ 可用 | NFC 实测 CUID 测试卡读写和数据恢复，红外发射通过初测 |
| 相机 | ✅ 可拍照 | 主摄、广角和前摄均能拍照，画质和对焦仍在优化 |
| USB 与快充 | ✅ 可用 | USB 网络、SSH 和 PD / PPS 快充正常，手机输入端实测峰值约 36.9 W |
| Android 应用 | ✅ 可用 | 已通过 Deckard 运行和操作 Android 应用，兼容性因应用而异 |
| 保数据升级 | ✅ 可用 | 工具箱自更新、系统离线升级和备份校验通过，整机回退待实测 |
| 联网待机 | 🟡 优化中 | 蜂窝、Wi-Fi、蓝牙同时开启，熄屏 30 分钟平均约 [237 mW](devices/meizu/meizu20/IDLE-INVESTIGATION.md) |

**快充实测**　两轮墙充测试分别记录了不同位置的功率。首轮电池净充入短时最高 **38.4 W**。第二轮手机 USB 输入端最高 **18.489 V × 1.997 A ≈ 36.9 W**，56 秒内电量从 43% 升到 45%。峰值会随电量、温度和充电器变化。[查看采样记录](https://github.com/RiverKawa271828/Marathon-Shell/blob/1f1bb5b1b3edfdebad943cd8aaa4862b80ed94ee/devices/meizu/meizu20/HANDOFF.md#L3010-L3021)

## 安装与升级

**版本差异**　首个社区预览版 `27010103` 自带工具箱 r76，未内置 Turnip。上表的 Vulkan 成绩来自实机临时加载驱动。下一版将预装 Turnip 和工具箱 r77，驱动自动加载待实机验证。

**实测 Flyme 基线为 12.6.0.0A**，Bootloader 已解锁，OTA 安装在 b 槽且 b 槽处于活动状态。其他底包和分区布局未经验证，请勿强行切槽。

从[本仓库 Releases](https://github.com/RiverKawa271828/Marathon-Shell/releases) 下载同一版本的 `.mu.img.zip`、`.esp.img.zip`、`.root.ext4.zst.zip` 和 `SHA256SUMS`，放入空目录。保留原文件名，勿混用同名候选包。在 Linux 上运行 `sha256sum -c SHA256SUMS`，确认三个 ZIP 全部通过。

### 已安装 Marathon OS

将三个原始 ZIP 放入手机同一目录，不要解压。备份后接通电源，电量至少 60%，下载完成后建议再预留 12 GiB。打开 **工具箱 → 系统升级与自检 → 选择升级包并检查**。如提示更新工具箱，先更新工具箱，重新打开后再检查同一组三个 ZIP。核对目标版本和摘要后确认安装。[升级与回退指南](scripts/meizu20-update/README.md)

### 首次安装或全量重刷

Flyme 和 Nura 不能通过 Marathon 更新器保数据切换。首次从 Flyme 准备 Mu 引导环境，请先阅读 [Nura 底包与引导说明](https://github.com/RiverKawa271828/nura-meizu-m2381/blob/1d3cf15dee93c701b3e7b950b4b5aad08fce0913/docs/FLASHING.md)和 [Marathon 启动与救援说明](docs/install/MEIZU20.md)。确认已有兼容的 Mu、100 MiB 的 `recovery_a` 和原始启动分区备份后再继续。

1. Linux 电脑安装 `fastboot`、`unzip`、`zstd` 和 `img2simg`。手机进入 fastboot，电脑只连接这一台设备。
2. 运行 `fastboot devices` 和 `fastboot getvar current-slot`。确认设备正确且当前槽为 `b`，否则停止。
3. 在校验通过的下载目录中逐条执行下列命令。已有兼容 Mu 时保留 `boot_b`。任一步失败立即停止。

```bash
# 仅适用于首个社区预览版 27010103
base=meizu20-duranium-20270101-1f1bb5b
unzip "$base.esp.img.zip"
unzip "$base.root.ext4.zst.zip"
zstd -d "$base.root.ext4.zst"
img2simg "$base.root.ext4" root.sparse.img
fastboot flash recovery_a "$base.esp.img"
# 下一步会清空手机上的全部用户数据
fastboot flash userdata root.sparse.img
fastboot reboot
```

## 项目说明与开发资料

这是一个探索在魅族 20 上运行 Linux 的实验性项目。仓库中的适配记录、测试数据和刷机方法仅供参考。实际表现可能因设备、底包和系统版本而异，不建议在主力机上使用。

- [设备适配记录](devices/meizu/meizu20/HANDOFF.md) · [相机](devices/meizu/meizu20/CAMERA-ISP.md) · [触感](devices/meizu/meizu20/HAPTICS.md) · [待机功耗](devices/meizu/meizu20/IDLE-INVESTIGATION.md)
- 镜像通过 [GitHub Actions · Image](https://github.com/RiverKawa271828/Marathon-Shell/actions/workflows/image.yml) 构建。选择分支 `meizu20-port` 和设备 `meizu-meizu20`。

感谢 [Marathon Shell](https://github.com/patrickjquinn/Marathon-Shell)、[Nura m2381](https://github.com/RiverKawa271828/nura-meizu-m2381) 和 postmarketOS 社区。

## 许可

项目采用 [Apache License 2.0](LICENSE)。[地图](apps/maps/LICENSE.GPL-3.0-or-later)和[相机部分 QML](apps/camera/LICENSE.BSD-3-Clause)分别适用各自许可。仓库中的 [Jolla CONNSYS 固件](packaging/packages/jp2601-connsys-firmware/LICENSE.firmware)为专有固件。
