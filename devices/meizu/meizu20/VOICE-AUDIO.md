# 魅族 20 VoLTE 通话音频候选

内核 r186 新增 AudioReach 通话图及板级时钟、功放和 VA 双麦控制。设备包 r16
包含 `81voltd 1.2.0` 和 `meizu-call-audio.service`。通话服务跟随
ModemManager 的外呼、回铃和接通状态，从 Marathon 音频服务读取免提和静音。
切换输出时会重建语音图，切换中会有短暂的音频中断。

测试需要一对为魅族 20 生成的 `voice-earpiece.mzv` 和
`voice-speaker.mzv`。本地从 Flyme ACDB 提取的通话图及校准可单独安装。
将本地 `meizu20-call-firmware.tar.gz` 复制到手机，与同一轮构建的 ESP 和
rootfs 一起使用。

```sh
sudo tar -xzf meizu20-call-firmware.tar.gz -C /lib/firmware
sudo systemctl start 81voltd.service
sudo systemctl start meizu-call-audio.service
journalctl -f -u 81voltd.service -u meizu-call-audio.service
```

用另一台手机拨入和接听，验证听筒和对端收到的麦克风音频。通话中切换免提，
再切回听筒并验证静音。挂断后播放一段音频并录音，确认媒体路径恢复。
如果建立语音图失败，同时保存 `journalctl -k -b` 和服务日志。
