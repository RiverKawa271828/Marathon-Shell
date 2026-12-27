# 魅族 20 通话修复交接 · Nura → Marathon · 2026-12-27

请在 Marathon 下一版同时同步 **VCPM 上行校准注册** 和 **挂断时释放功放时钟**。Nura 同机实拨已确认对端能听见，挂断后扬声器实测出声。Marathon 仍需在自己的镜像上验收。本文取代此前先把通话增益从 90 提到 102 的排查顺序。

## 1. 同步清单

对照 Marathon 本地 HEAD `74970969d` 加未提交的 r34 工作区。Nura 实机是 7.4.0 r199 #200、设备包 r119 加现场覆盖。r200、r120 是 Nura 候选配方，尚未做完整镜像验收。以下路径以 Marathon-Shell 仓根为起点。

| 位置 | 下一版操作 |
| --- | --- |
| `packaging/packages/linux-meizu-meizu20/` | 现有 r199 的 `0003-meizu20-audioreach-voice.patch` 与 Nura 逐字节相同。在现有补丁之后加 `0015-meizu20-voice-calibration-and-clock.patch`，更新 APKBUILD 的 source、校验和与 pkgrel。重建该内核配套的 `snd-q6apm` 和 `snd-soc-sc8280xp`。 |
| `packaging/packages/device-meizu-meizu20-marathon/` | 将已核验的机型级 `voice-tx.cal` 纳入设备包源码，随两份 MZV 安装到 `/lib/firmware/qcom/sm8550/meizu/`。更新包修订号、校验和及构建输入清单。2026-12-28 已获准将这份 32264 字节的 TX 表入仓。 |
| 同目录的 `voice-earpiece.mzv`、`voice-speaker.mzv` | 本次核对的工作区文件已与成功版同哈希。保留这两处工作区改动。重新生成时检查首次 SET_CFG 的 TX 端点 `0x43af`，格式参数 `0x08001017` 应为 48000 Hz、16 bit、2 声道、定点。 |
| `meizu-call-audio` 和 `tests/packaging/test_meizu_call_audio.py` | 两路 VA_DEC 用 90（+6 dB）建立同条件基线，测试第 55、56 行的 102 也改为 90。保留 r34 的媒体输入挂起、恢复和静音日志。保留 Marathon 会话账户与音频总线。 |

### 取件与核对

同宿主 pmaports 本地提交 `15838cf6` 包含内核补丁、Nura 服务和 callaudiod 配方。仅取内核增量，避免将 Plasma 服务搬进 Marathon。校准表由本机工作树单独提供，Git 提交不含该文件。以下命令仅检查输入，执行目录为 Marathon-Shell 根。

```sh
ports=../pmos_linux/pmos/pmaports
board="$ports/device/downstream"
kernel=packaging/packages/linux-meizu-meizu20
device=packaging/packages/device-meizu-meizu20-marathon
patchname=0015-meizu20-voice-calibration-and-clock.patch
git -C "$ports" show "15838cf6:device/downstream/linux-meizu-meizu20/$patchname" | sha256sum
cmp "$kernel/0003-meizu20-audioreach-voice.patch" "$board/linux-meizu-meizu20/0003-meizu20-audioreach-voice.patch"
sha256sum "$board/device-meizu-meizu20/voice-tx.cal" "$device"/voice-*.mzv
```

| 输入 | SHA-256 |
| --- | --- |
| 0015 补丁 | `f1f4a6ccf21cdf18dc7660cda87f93ba0fdaa7c5fadeee20de95e7afd3772300` |
| voice-tx.cal，32264 字节 | `868001e5b0c5f0e949eaae797e988b9daf3108bd876b87efb149ae1d21cc82dc` |
| voice-earpiece.mzv | `33b23276346e06d607fc4c6b19f98e12ba2975bd249b7edf75fb4e0b25beb970` |
| voice-speaker.mzv | `506e728b78c9fe875cae3b9993939c0441671daaf6f30dd04a20597362d25809` |

## 2. 对端听不到本机

原版实拨接通后双路 VA PATH_CTL 为 `0x34`。手动取消静音后两路均变为 `0x24`，两个 AIF 开关已开，媒体采集 PCM 关闭，对端仍无声。普通录音能收音。此前 TX3 测量版的离线编码器前测点没有更新，不能据此判定样本全零。Nura 此次使用 VA 宏和 TX0 DMA，机型驱动的 BE 名仍为 TX_CODEC_DMA_TX_3。勿混入临时 TX3 内核、DTB 和测量图。

### 原厂表和生命周期

Flyme 记录里 RX/TX 分别有三次和两次 REGISTER_CFG。原有 `temp/meizu20-voice-audio/acdb-graph.c` 的校准导出只查询 NONPERSIST。此次从 kalama_mtp 的 `MTP_acdb_cal.acdb` 额外取出 TX 的两张常驻表。Nura 只增加 TX 注册，延用已经能出声的 RX 图。

1. 复用 `check-graphs.sh` 中 Dual mic TX 的四对键值，依次为 `b1000000/b1000007`、`b3000000/b3000001`、`a3000000/a3000004`、`ad000000/ad000009`（十六进制）。GET_GRAPH 返回的全部 TX 子图 ID 放入 `AcdbSgIdCalKeyVector`，其余字段清零。
2. 调 `ACDB_CMD_GET_SUBGRAPH_CALIBRATION_DATA_PERSIST` 两遍，先取 `AcdbSgIdPersistCalData.cal_data_size`，再分配并填充 `cal_data`。按原顺序写出该缓冲区，保留每条的 8 字节子图 ID 和长度头。两条分别是 `0xb000003f` 的 3976 字节和 `0xb00000b1` 的 28272 字节，加两份头共 32264 字节。内部记录为 VCPM 实例 4、参数 `0x08001163`。重新导出后按上表核对。
3. `q6apm-meizu-voice.c` 在 GRAPH_OPEN 和设置 VSID 后、普通 SET_CFG 和 PREPARE 前调用 `voice_register_tx()`。检查子图归属和有效长度，跳过各条 8 字节外层头，以 `APM_CMD_REGISTER_CFG (0x01001008)` 逐条发给 APM。总 DMA 区 64 KiB，前 16 KiB 供命令复用，表另放在 64 字节对齐的区域，注册期间保持内容及映射有效。
4. STOP 后按成功注册的数量逆序发 `APM_CMD_DEREGISTER_CFG (0x01001009)`，再 CLOSE、解除映射。覆盖中途失败、挂断和听筒/免提重建。旧固件缺表时驱动会兼容返回成功，所以必须检查最终安装文件及本次启动的 `voice TX calibration registered (2 tables)`。这行用 dev_info_once，每次启动首次成功时打印。

Nura 同轮还修正了首次 TX 声道数和初始静音。用户实拨确认组合有效，未逐项做消融。两路媒体采集高度相关，不能据此断言通话降噪抵消了人声。增益 102 未用于成功通话。

### Marathon 的静音逻辑

保留 `org.marathonos.Audio`、`/org/marathonos/Audio`、`org.marathonos.Audio1`，用 `Speakerphone` 选路、`InputMuted` 驱动静音。切图先静音，开图后复读通话状态及用户设置，状态未知时保持静音。确认初次接通也读取当前值，不能只等按钮变化。切换麦序在新图静音期间完成。挂断恢复进入通话前的控件和媒体端点。

Nura 另修了 Plasma 特有的两级缓存。callaudiod 开机缓存 OFF，PipeWire 已恢复为未静音，随后拨号器还缓存 mute=true。修法为空闲时同步实际输入，属性发布后合并调用 DialerUtils.fetchMute。Marathon 只需验证自身 UI、InputMuted 和硬件三者一致。VA 通话中两路 `0x24` 表示时钟开且解除静音，`0x34` 表示静音，空闲可见 `0x14`。

## 3. 挂断后提示音和录音均无声

故障时媒体 PCM 已 RUNNING，指针在走，两个功放及 CSPL 校准正常，麦克风收不到扬声器测试音。重启 PipeWire 也无效。两颗 CS35L45 在媒体播放期间的 REFCLK_INPUT（寄存器 `0x2c04`）均为 `0x430`，仍使用通话 3.072 MHz。冷启动曾见 qcom-apm 查询超时，随后已返回 ready，不能解释这次切换后的持续失声。

`sc8280xp.c` 的通话路由显式调用 `snd_soc_dai_set_sysclk(amp, 0, MEIZU_VOICE_BCLK, SND_SOC_CLOCK_IN)`。CS35L45 因此置 `sysclk_set=true`。旧的 `meizu_voice_board_off()` 只清 TDM 时隙和 CPU 时钟，后续媒体 hw_params 看到该标记就跳过 PLL 重算。0015 在清时隙后、功放 runtime PM 引用释放前加这一行：

```c
snd_soc_dai_set_sysclk(amp, 0, 0, SND_SOC_CLOCK_IN);
```

零频率让 CS35L45 清除显式时钟标记。下次 48 kHz 双声道 16 bit 媒体播放时，两颗功放均回到 `0x370`（1.536 MHz）。切听筒和免提都会走清理路径。全程保持 CSPL、DACPCM=DSP_TX1、SPK 409/3、RCV 375/3，禁止直驱功放。

## 4. Marathon 验收

```sh
python3 tests/packaging/test_meizu_call_audio.py
python3 tests/packaging/test_meizu_voice_graph.py
sh tests/packaging/test-meizu-audio-route.sh
```

- 构建后从最终 APK 和镜像核对三件固件哈希、模块版本及实际加载路径。Nura 真机用 r199 的 updates/nura-voice 覆盖，Marathon 应使用自身内核构建产物。现场旧覆盖可能优先于新模块，检查 `modinfo -n snd_q6apm` 和 `modinfo -n snd_soc_sc8280xp`。
- 冷启动后确认功放保护校准 SPK 9599、RCV 8626。首次通话查看 `journalctl -b -k` 的表注册结果和 `journalctl -b -u meizu-call-audio` 的切换时间。对齐 ModemManager active，回铃期静音允许。Nura 实拨接通后约 39 ms 解静音，仅供对照。
- 同一通电话按听筒、免提、静音、解除静音、听筒依次对照。记录对端能否听清、静音是否生效、切换是否恢复。排障优先采状态和时间，避免反复要求用户盲听。真实拨号或接听由用户操作。
- 挂断确认 `voice_route=off`、原媒体输入和音量恢复。播放提示音并核对两颗功放时钟，复测录音回放。Nura 在真实挂断后用低音量 930 Hz、1470 Hz 顺序测试音，麦克风均检出对应频率。只保留汇总数值。再做一次通话确认校准注销、重注册和端点释放正常。

相关记录见 Nura 仓 `docs/handoff-nura-20261227.md` 和 `docs/AUDIO-METHOD.md`，本地提交 `e688602`。Marathon 原始测量边界见 工作区的 `voice-meter/README.md`。
