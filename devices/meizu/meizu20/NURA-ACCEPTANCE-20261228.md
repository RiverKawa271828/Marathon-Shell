# 魅族 20 · Nura → Marathon 验收交接 · 2026-12-28

手机仍在 Nura Plasma Mobile。以下记录本轮不同版本的实测，供 Marathon 换机时逐项复验。右栏全部留待 Marathon 验收，不能直接勾选。此次只交接资料，不含切机、刷写、推送或发布授权。两边独立构建，禁止互装 APK 或混用 ESP。

## 换机清单

| 项目 | Nura 结果与范围 | Marathon 验收动作 |
|---|---|---|
| 启动与桌面 | r200 / device r122 全新装机，向导、信号、桌面触控通过。r201 面板恢复改为完整断电复位后一次目视无启动色块。r203 原地升级 | 核对 Mu、根 UUID、外置 DTB、EFI、initramfs 和模块。看桌面接管前有无色块，首启后查失败单元 |
| 连网与蜂窝 | Wi-Fi、蓝牙、短信收发通过。r203 挂睡后 Wi-Fi 回连、IMS 承载已连接。两条普通数据配置均未开自动连接 | 分开查 SIM 注册、数据出网和 IMS。手动切换数据及 APN，确认界面刷新不重复激活 |
| 通话与保护 | r120 恢复 IMS 后双向有声，r122 新装后用户确认通话正常。贴耳未熄屏，仅保留原生支持。r124 未重新拨号 | 按[通话交接](NURA-VOICE-20261227.md)双机核对听筒、免提、对端上行、静音恢复及挂断后媒体。保留 CSPL 保护，右主喇叭损伤，勿据此评音质 |
| 指纹与 PIN | 双拇指录入和普通解锁通过，r123 超时后首次亮屏可重启验证。r124 同源现场修复通过挂睡解锁 | 用[原生 Security](NURA-TOOLBOX-20261228.md)复测录入、取消、已录手指、PIN、锁屏超过 40 秒再亮屏及下方挂睡场景 |
| 传感器与应用 | 自动亮度、旋转、定位、Waydroid 通过。距离传感器可见不能证明通话熄屏 | 查亮度、旋转、贴耳行为及[定位](NURA-GNSS-20261227.md)。按 Marathon 自带应用验收，开阔地定位对照另记 |
| 相机和视频 | Plasma Camera 四摄及对焦通过，libcamera / IPA r26 已装。Iris 四解两编通过最高 4K60 合成短片 | 按硬件路径逐镜拍照，单发间隔至少 10 秒。复核 5E9 白色与红蓝色样、GN5 对焦速度、AE/AWB、持续录像和播放 |
| 灯效、红外、NFC | 用户确认灯光秀、红外、NFC 可用，SOS 出光。NDEF 实卡读写和重贴未单独关闭 | 按[灯效](NURA-RINGLIGHT-20261227.md)和[红外 / NFC](NURA-IR-NFC-20261228.md)在原生前端复验，记录实卡重贴结果，禁止带电解绑 |
| 挂睡 | RTC、短按电源键唤醒、亮屏、指纹和 Wi-Fi 回连有分项实测，详见下文 | 保持 USB 连接，先确定系统已锁定，再分开测 RTC 与按键。分别记录内核退出、点亮、认证和回连 |

双卡和工具箱刷新率调节由用户暂缓。睡中拔线复位另案处理，勿用拔线测试。未更改自动挂睡。Nura 本轮仅验 Plasma，未测 Phosh。

## 挂睡修复与移植边界

1. **核对成品 DTB。** Nura 内核源 `515d2a7d9feb`，pmaports `e8bfde3f` 的 linux-meizu-meizu20 补丁 0006 把 pcie0_port0 的 GPIO96 WAKE# 改为 GPIO_ACTIVE_LOW，保留 GPIO94 reset-gpios 和 WoWLAN。Marathon 工作树内核 r200 的 0006 只改了 reset-gpios。先核对本方最终树，按自己的补丁序列合入。旧配置约 1.52、2.16 秒提前醒，修后默认根端口 wakeup=enabled，RTC1 定时 30 秒，进入至退出 31.96 秒。按 IRQ 对应的 actions 判源，编号随启动改变。
2. **一次按键应亮屏。** logind 收到 pmic_pwrkey 时 KWin 尚未重新接入按键。Nura 在 systemd-suspend 恢复后仅对 pmic_pwrkey 请求当前 Plasma 会话点亮，未模拟按键。Marathon 应查自身合成器恢复顺序，避免把 RTC 或网络唤醒变成亮屏。只关显示不能代替锁定会话。
3. **验证必须重建。** 单修亮屏后仍无指纹。睡前 fprintd 取消验证，PAM 释放时报忙，恢复后没有 VerifyStart。Nura pmaports `42eda281` 在已锁定的 Plasma 会话挂睡前停止在运行的 fprintd，保留 HAL，恢复时由 D-Bus 按需拉起。Marathon 先查原生 Security 的取消、释放和重新申请，勿复制 Plasma 的 QML、PAM 或 kscreen-doctor 脚本。
4. **通过依据。** 现场同源脚本测试中挂睡 18.67 秒，电源键唤醒后约 0.28 秒请求亮屏、1.62 秒出现 VerifyStart、2.87 秒交付，用户确认一次短按亮屏并指纹解锁。睡前报忙仍出现。正式 device r124 已安装，脚本内容核对一致，临时覆盖已撤，候选审计 30/30。安装后未再次手测。

## 来源

本地 nura-meizu-m2381 的 MANIFEST.md、docs/handoff-nura-20261228.md、script/device-audit.sh --candidate。实机 Linux 7.4-r203 #204 / ESP v143 / device r124，Mu 前缀 1ad82a74。固件 r5、工具箱 r54（9cc9008）、MM r6、81voltd r2、callaudiod r2、libfprint r111、NearDevil 与 Iris。审计包含包版本、运行文件、服务、传感器、音频保护与相机权限，不能替代右栏实测。

另建的 r124 全新 Plasma 根镜像配本地 v147，主项和救援项静态核验通过。镜像内挂睡脚本、服务配置、向导与锁屏哈希符合预期。未刷入手机，不能拿 v147 替换在机 v143。
