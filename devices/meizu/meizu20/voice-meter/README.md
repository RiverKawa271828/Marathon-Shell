# 魅族 20 离线通话上行测量

测试时间为 2026-12-26。真机 Linux 7.4.0-tx3，使用音频 TX3、DEC1/2、VA 麦时钟和按需供电。未拨号，未播放测试音。只读汇总统计，测试结束后关闭路由并清空临时 DSP 缓冲区。

## 实测

[真机日志](tx3-results.txt) 每行两个约 200 ms 的窗口。统计按 16 位字计算，包含 DSP 写指针快照、采样字数、绝对峰值、均方值和观测到的位置更新次数。写指针快照不能当作单调递增的总帧数。不同测点格式可能不同，不能用峰值直接比较增益。

| 路由 | 麦克风入口 0x4167，解除静音 | 同点静音 | 编码器 0x41ae 前 |
| --- | --- | --- | --- |
| 听筒 | 每窗 40 次更新，峰值 10、14 | 每窗 40 次更新，峰值 0、0 | 两种状态均无更新 |
| 免提 | 每窗 40 次更新，峰值 12、9 | 每窗 40 次更新，峰值 0、0 | 两种状态均无更新 |

没有数据不能算作采集到了数字静音。未接通基带时，下行参考点 0x4614 也没有更新。另做过将输入直接送至后段容器的对照，同样未更新。通话容器是否得到有效调度、该容器是否支持此测量端点仍待区分。现有证据不能确定真实通话的上行断点，不能证明编码后或网络对端收到了信号。

## 复测条件

1. 仅用于测试内核。将 [tx-level.patch](tx-level.patch) 应用到已经合入板级通话补丁的 TX3 内核源码，通过云端构建并匹配加载 `snd-q6apm`。普通路由使用原图。测试接口需要管理员权限，30 秒自动关闭。不要把诊断图打进正常固件包。
2. 在仓库根目录运行 `python3 devices/meizu/meizu20/voice-meter/build_graphs.py /tmp/tx-meter`。输出分为 `input` 和 `post`，逐组用 `MEIZU_VOICE_DIR=/tmp/tx-meter/input python3 tests/packaging/test_meizu_voice_graph.py` 核对，另一组同理。生成器拒绝模块或连接变化不符合预期的图。
3. 仅在无通话、路由为 `off` 时把同组两份文件置于手机 `/lib/firmware/qcom/sm8550/meizu/meter/`。确认手机使用 TX3 版 `meizu-call-audio`。在手机以 root 执行 `python3 check_level.py earpiece` 或 `python3 check_level.py speaker`。保持无来电和无媒体占用，脚本会检查通话状态、切换静音并恢复混音器。每组结束检查 `voice_route=off`。
4. 出现图打开失败时停止试验。曾有额外容器被拒后返回 0x18，普通通话图也无法打开，重启恢复。此版未修改默认系统镜像。下一次重启默认进入原版。

## 单向上行无声：对照公开接口（2026-12-26）

真实来电中，魅族听到对端，对端听不到魅族。该次使用正常通话图，未加载测量端点。
ModemManager 报告通话进入 active。接听后约 0.4 秒
通话路由为 earpiece，供电计数为 1，DEC1/2 路径寄存器均为 0x24。
这是对主机双路静音位的检查，不能代替对端电平。

- [AudioReach VCPM 接口](https://github.com/AudioReach/audioreach-graphservices/blob/fd23d3f6eb060943ba637c819735cfc4f8d47934/spf/api/vcpm/vcpm_api.h)
  规定先设 VSID，再在 PREPARE 之前报告 TX 处理通道数。板级驱动满足此顺序。
  两份 MZV 的三个 VCPM 设置记录均为 0x08001162。解析其中的标签并检查有向路径，
  两份都经过 TX Smart Sync 0x4449、编码器 0x41ae、TX Mailbox 0x41b0。
  这只证明连接和标签匹配。VCPM 对各子图的活动校准键另有只读查询
  0x080011c1；测量版还没有实现这项查询。
- [Smart Sync 接口](https://github.com/AudioReach/audioreach-graphservices/blob/fd23d3f6eb060943ba637c819735cfc4f8d47934/spf/api/modules/smart_sync_api.h)
  说明处理起点、最少样本时间和 VFR 周期由 VCPM 传入。基带给 VCPM 的时序
  不能用离线启动结果替代，避免手填固定时序。
- [SessionAlsaVoice](https://github.com/LineageOS/android_vendor_qcom_opensource_arpal-lx/blob/da1ece555f557475f19588cafe82fcbc7ff05b7b/session/src/SessionAlsaVoice.cpp)
  和 [PayloadBuilder](https://github.com/LineageOS/android_vendor_qcom_opensource_arpal-lx/blob/da1ece555f557475f19588cafe82fcbc7ff05b7b/session/src/PayloadBuilder.cpp)
  区分设备和流级静音。当前 voice_mute 只调用声卡驱动的采集静音。
  不能由此推定 Flyme 每次都发送解静音标签，也不能直接向未知模块写入标签。

下轮应在明确授权的真实来电中先确认 modem active，再采集编码器前的更新次数、
采样字数和峰值；若没有更新，先验证仪表在语音容器里的可用性和调度信息。
严禁把零更新解读为零电平。本目录的离线脚本在通话中会拒绝运行。
