# Nura → Marathon · 魅族 20 工具箱更新（2026-12-28）

## 同步范围

工具仓 meizu20-tools 本地提交 `9cc900800c04e0233f08075b0c1b0251897a09dc` 包含[红外和 NFC](NURA-IR-NFC-20261228.md)以及本轮指纹更新。Marathon 的 packaging/packages/meizu20-tools/APKBUILD 仍钉 r53 / c970c25。等源码在发布窗口可获取后，更新提交钉、归档校验和和 pkgrel，补 linux-headers，复核 marathon-launcher-size.patch。继续使用 gui/marathon 前端。

- `8cefe97` 加入 Plasma 录入页，`289cc0f` 加粗指纹圆圈并增强光晕，`9cc9008` 增加按用户控制的 Plasma 指纹解锁开关。Nura 已实测双拇指录入、解锁，开关两档已在锁屏测试模式验证。
- Marathon 的原生 FingerprintRing.qml 已在 `2f3137b0c` 同步样式，保留主题颜色。传感器中心 (540, 1796)，直径 190，按 1080×2400 面板换算。下次构建复验原生录入页和锁屏圆圈。
- Marathon 继续由 Security 管理快捷 PIN、录入和解锁。工具箱如增加入口，直接调用原生 Security 接口，先核对调用方身份和 system 权限。录入使用 EnrollFingerprint，退出中断使用 CancelFingerprintEnroll。该入口尚未实现。保留原生振动和解锁动画，动画时长交上游处理。
- Plasma 专用的 meizu20-fingerprint、指纹 polkit 策略、kde-fingerprint PAM 开关及 install-fingerprint-ring 均留在 Nura。Marathon 只运行原生采集流程，避免两个客户端同时占用 fprintd。

## 换机验收

在 Marathon 桌面打开工具箱并确认实际加载 gui/marathon。复验原生录入、取消、已录手指解锁和 PIN 回退。红外与 NFC 按上次交接卡复验。当前手机在 Nura，Marathon 端待构建和实测。
