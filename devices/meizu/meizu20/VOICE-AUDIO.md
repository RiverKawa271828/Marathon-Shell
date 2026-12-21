# 魅族 20 VoLTE 通话音频候选

内核 r186 新增 AudioReach 通话图及板级时钟、功放和 VA 双麦控制。设备包 r16
包含 `81voltd 1.2.0` 和 `meizu-call-audio.service`。通话服务跟随
ModemManager 的外呼、回铃和接通状态，从 Marathon 音频服务读取免提和静音。
切换输出时会重建语音图，切换中会有短暂的音频中断。

测试需要一对为魅族 20 生成的 `voice-earpiece.mzv` 和
`voice-speaker.mzv`。2026-12-22 起两份固件随
`device-meizu-meizu20-marathon` 包安装到
`/lib/firmware/qcom/sm8550/meizu/`（用户拍板：镜像开箱即可通话；Flyme
ACDB 载荷不对外分发）。旧流程（本地 `meizu20-call-firmware.tar.gz` 手动
解压）仅作重刷前的应急备份。

2026-12-22 起的 speaker 图已不是 ACDB 原样：`build-firmware.sh` 会在
`0xb0000002` 组剥除 Flyme VCPM 私有模块 `0x4044`（类型 `0x10027053`，裸
APM 建图时 DSP 拒绝整图 OPEN）及其 6 条标定记录，并把该组容器栈请求钳到
`0x1000`。earpiece 图保持 ACDB 原样。重建后先在空闲态写 `speaker` 确认
启停干净（`rc=0`、无 `voice DSP rejected`），再进通话验证。

```sh
sudo tar -xzf meizu20-call-firmware.tar.gz -C /lib/firmware
sudo systemctl start 81voltd.service
sudo systemctl start meizu-call-audio.service
journalctl -f -u 81voltd.service -u meizu-call-audio.service
```

用另一台手机拨入和接听，验证听筒和对端收到的麦克风音频。通话中切换免提，
再切回听筒并验证静音。挂断后播放一段音频并录音，确认媒体路径恢复。
如果建立语音图失败，同时保存 `journalctl -k -b` 和服务日志。
