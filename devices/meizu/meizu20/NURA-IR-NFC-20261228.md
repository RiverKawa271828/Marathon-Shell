# Nura → Marathon · 魅族 20 红外和 NFC（2026-12-28）

手机在 Nura r200 #201。红外与 NFC 一起交接，Marathon 尚未集成或实测。终版前请继续跟进 5E9 景深，见 HANDOFF.md 的 Bayer 排列记录。

## 红外发射

1. 共享 fork 5d8c9f2b，pmaports meizu20 39d2b42a 的 device/downstream/linux-meizu-meizu20/0016-meizu20-gp2-ir.patch 接在 0015 后。将 RC_CORE、LIRC、RC_DEVICES、IR_MEIZU_TX 四项设为 y，更新补丁、配置校验和及包修订号。主启动项带新 DTB，保留救援树。使用 Marathon 自己的内核包、根 UUID 和 ESP。
2. 原厂 GPIO87 在 gcc_gp2 和 GPIO 下拉间切换。驱动提供 36/38 kHz，单个脉冲不超过 9 ms。复制设备包的 60-meizu20-ir.rules，确认登录用户可写 /dev/meizu-ir，ir-ctl -d /dev/meizu-ir -f 支持 raw TX 和载波设置。检查 Marathon 活动会话 ACL。
3. meizu20-tools 7ec2fe9 包含 NFC 和红外后端。编译带上 gui/morse.h。纯 QtQuick 页面参照 gui/InfraredPage.qml，绑定 infrared.preview(text)、send(text)、stop() 及 sending/status/progress。页面隐藏和退出时停止。支持 64 字符以内英文、数字或直接输入点划。Plasma 页面无需移入 Marathon。
4. Nura 以普通用户发送 SOS，用户确认三短三长三短。点 100 ms、划 300 ms，每 20 ms 发 4 ms 的 38 kHz 载波。复验编辑、停止、退出和时钟关闭，另看 NFC 是否仍枚举。

## 保留Marathon 的开关和屏幕策略

- 现有 `crates/marathon-shell-native/src/nfc.rs` 已负责 neard、电源、亮屏轮询、通知和 Deckard 交接。保留它作为唯一控制方。Marathon 设备包已有 neard 和 neard-systemd，marathon-phone 提供启动规则及配置。无需引入 KDE NearDevil、Kirigami 或第二套扫描服务。Deckard 持有控制器时应提示占用，避免抢占。
- 工具仓 `0321cfe` 提供共享 `gui/main.cpp`、`gui/nfcreader.h` 和 `tests/nfcreader.cpp`。目标为内置 nfc0，普通用户只读监听 Linux NFC 事件，按 tag 编号匹配 neard Record。Marathon 包仍钉 r53 / c970c25，升级时更新来源与校验值，编译依赖补 linux-headers。使用包含两个后端的同一份源码。
- 页面尚仅有 Plasma 版。Marathon 在 `gui/marathon/Main.qml` 增加二级页，按自有样式展示，APKBUILD 显式安装新 QML。参照 `gui/NfcPage.qml`，页面可见时调用 `nfcctl.observe(true)`，离开时传 false。读取 card、records、failed，复制 UID 仅在用户点击时调用 copyUid()。记录按纯文本展示，不自动打开网址，不保存 UID 和业务数据。

## 验收边界

Nura r199 #200 四个在盘模块与本地 APK 一致。新目标 tag3、tag4 均识别为 Classic 1K 兼容卡，ATQA 0004、SAK 08、UID 长 4。neard 报读取失败，不能据此判断卡为空。NDEF 文本、网址和名片仅通过测试数据。Marathon 的 CUID 实卡写回恢复记录见 HANDOFF 12-26，属于 AF_NFC 诊断，无需再写卡。

有普通 Type 2 标签时，核对系统通知与工具箱显示，再看移卡重贴、换卡及灭屏恢复。GET_TARGET 可能保留旧目标，仅有缓存不能证明重新发现。保留 0014 及其后续修复，禁止混装四件和带电解绑。旧版带卡下电曾死锁。
