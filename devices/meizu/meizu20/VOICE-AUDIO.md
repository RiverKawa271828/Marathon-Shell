# 魅族 20 VoLTE 通话音频候选

> **2026-12-27 晚**：[Nura 实拨验收与 Marathon 同步清单](NURA-VOICE-20261227.md)。Marathon 内核 r200、设备包 r35 工作区已接入 VCPM TX 校准和功放时钟释放，两路 VA_DEC 均为 90。私有构建前将交接指定的 voice-tx.cal 放入设备包目录（Git 忽略），镜像与实拨待验。下文保留 r34 原始试验记录。

## 2026-12-27 · 设备包 r34 工作区候选

设备包 r30 真机已确认免提出声，对端仍听不到本机。挂断后 Mic1 能测到
9 次节奏脉冲，两声道电平接近，尚未分别确认两颗物理麦。TX3 离线测试中，
听筒和免提的麦克风入口均随静音清零。编码器前没有数据更新，无法判断
通话时该处的电平。详见[测量记录与复测条件](voice-meter/README.md)。

r34 将两路通话 VA_DEC 音量从 90（+6 dB）调至 102（+18 dB）试测。
服务通过 `pactl list short sources` 查找当前可见的 Mic1、Mic2，通话时
挂起对应媒体输入，结束后恢复。枚举失败时逐个尝试两路。通话中静音状态
变化后，服务日志会记录路由和 `voice_mute` 值。

复测时先分别选择 Mic1、Mic2，记录物理麦位置和电平。双机接通后按
听筒 → 免提 → 静音 → 解除静音 → 听筒切换，逐段对照服务日志与对端听感。
挂断后复查原媒体输入能否录音。r34 的上行效果仍待真机确认。

## 初始版本与固件安装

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
# 仅在需要从旧备份恢复时执行下一行
# sudo tar -xzf meizu20-call-firmware.tar.gz -C /lib/firmware
sudo systemctl start 81voltd.service
sudo systemctl start meizu-call-audio.service
journalctl -f -u 81voltd.service -u meizu-call-audio.service
```

用另一台手机拨入和接听，验证听筒和对端收到的麦克风音频。通话中切换免提，
再切回听筒并验证静音。挂断后播放一段音频并录音，确认媒体路径恢复。
如果建立语音图失败，同时保存 `journalctl -k -b` 和服务日志。

## 2026-12-26 · r29 工作区候选

免提图的两个输出转换器均为 48 kHz、24 bit、左右双声道，听筒保留单声道。
VA DMIC MUX0 和 MUX1 分别选择 1 和 2。真机已有这两项配置。固件格式
和内核端点一致，仍须通过对端听测确认实际音量、回声和双麦上行。

新的 `meizu-call-audio` 只在通话期间监听用户总线的音频属性变化。
信号仅用于唤醒，静音和免提状态从音频服务重新读取。正常通话每 2 秒
复核一次，监听不可用时每 0.5 秒轮询。切换语音图后，解除静音前再次
确认通话与音频设置。音频服务失联时保留当前输出并静音。无法确认通话
状态时先静音，持续约 2 秒仍未恢复则释放路由并继续重试。

在仓库根目录运行 `python3 tests/packaging/test_meizu_call_audio.py`。
测试用模拟的总线和设备节点覆盖挂断、快速反切、静音和故障恢复，另会
直接检查包内两份固件的输出格式。真机隔离总线已验证两种属性的信号唤醒。
本轮未替换手机上的系统服务，也未拨号。部署后仍需按上面的双机流程验收。

### 免提断路与功放冷启动

1. 仓库旧版 9440 字节的免提图移除了 0x4044，也断开了它的输入和输出。
   DSP 接受 OPEN 并不能证明会出声。工作区与真机已有的 9456 字节版
   将 0x4023 端口 1 接到 0x418e 端口 2，恢复了从 0x41b1 到 0x43b1
   的数据路径。新测试还会删除这条边，验证旧故障能被检出。
2. 真机本次启动的六轮功放校准均失败，留下 /run/nura-audio/dsp-path-failed。
   旧脚本使用 /run/user/10000 和 meizu-spk，实机用户为 1000，内置端点为
   alsa_output.platform-sound.HiFi__Speaker__sink。新脚本在用户会话中取
   UID，经 PipeWire 向该端点送 3 秒全零 PCM，不再挂起其他输出。
   通话期间跳过校准，播放失败时延迟重试，避免因会话缺失反复重启保护 DSP。
3. 用户身份运行实际播放和读回函数，通电时 SPK 和 RCV 的 CAL_R_SELECTED
   分别为 9599 和 8626，CSPL_STATE 和 CSPL_ERRORNO 均为 0。连续三轮全零播放、双功放读回与端点挂起均通过。挂起后
   读取可能返回 EPERM，故在播放期间验证。未以 root 运行完整开机流程，
   旧系统的失败标志仍在，尚待换包后冷启动验收。

### 上行排查

内核的 VA 驱动根据 AIF 混音开关维护 active_ch_mask。hw_params 只读取
采样率，未填 channels 不能直接解释静音。当前两份图均可从 0x43af
到达 0x41b0。原厂 kalama_mtp 的 speaker-dmic-endfire 对调了听筒的
两路麦序。候选服务按 VA DMIC0/1 对应关系在新图仍静音时切换，并在
挂断后恢复进入通话前的值。实际方向性与对端音量待测。

本地对照试验保存在 temp/voice-review-r29，均未安装或加入镜像：

- stereo-tx 仅把首次 SET_CFG 的 TX 声道数从 1 改为 2，消除与内核后续
  双声道覆写的差异。现有内核本来就会覆写，不能认定初值是故障根因。
- speaker-tx 另用原厂免提双麦键 0xa3000001、0xad000009 替换听筒上行，
  按现有内核约定把 DMA 实例 0x43ad 映射为 0x43af。该图的参考输入
  指向 0x4072，当前免提输出图中没有这个实例。尚无证据证明回声消除
  可用，上行效果仍待对端验证。原厂数据和试验固件仅留本地。

自动检查另见 `sh tests/packaging/test-meizu-audio-route.sh` 与
`python3 tests/packaging/test_meizu_voice_graph.py`，后者可用
`MEIZU_VOICE_DIR` 指向待测固件目录。图检查验证声明和有向数据连接，
不执行 DSP 算法。实机验收应先在不播放媒体的冷启动状态检查校准日志，
再以同一对端分别比较听筒、免提、静音及恢复，最后确认媒体可以重新打开。
