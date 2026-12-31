# 魅族 20 待机排查记录

2026-12-30，26122902、Linux 7.4-r211、设备包 r42。目标是在保留蓝牙、Wi-Fi、蜂窝和唤醒的情况下，让灭屏空闲时不再持有无用的电源请求。五项功能移植另见[适配计划](M2381-PORT-PLAN.md)。

## 早期 Deckard 对照方案（结果见 05:33）

四组无线对照均约 154–157 次/秒 arch_timer 中断，集群 S1 和 APSS 增量为零。现有数据没有按 Deckard 服务或 Android 容器归因。先确认 Deckard 的容器、会话及桥接服务哪些实际在运行，记录初始状态、Android 前台应用及相关 cgroup 的活动。

1. 保持同一次启动、蓝牙和 Wi-Fi 双开、同一接入点及蜂窝设置，做 Deckard 运行 → 临时停止 → 恢复运行三组对照。逐组等状态稳定，拔线灭屏采样至少 120 秒。结束或中断时恢复本次改动的服务状态，核对 Android 应用可重新打开。
2. 每组记录 arch_timer、集群 S1、APSS、AOSD/CXSD 及 Deckard cgroup 的 CPU 活动或线程上下文切换增量。设置恢复后复测一次，用于排除偶发后台负载。
3. 若停用后中断下降且 S1/APSS 恢复，重新启用后复现，继续定位容器内任务或桥接服务。若 S1/APSS 恢复但 AOSD/CXSD 仍为零，继续隔离 PCIe 的持续 CX 和互连请求。若三组无明显差异，转查其它唤醒来源。

## 先区分三层状态

1. Doze 下 CPU 和集群可自行空闲。集群 S1 和 APSS 有驻留，不保证整机进入 AOSD、CXSD。
2. AOSD、CXSD 取自固件统计。同步核对 DDR 低功耗记录、CX/MX、互连带宽和各外设引用。缺少统计文件、计数重置和真实零次分开处理。
3. 系统挂睡固定为 s2idle。不要写 deep。对方的 [powerkey-policy](https://github.com/typarcx/meizu-m2381-build/blob/e89103815f2dcb377776f98fa038cedb53ec00a7/source/userdata/powerkey/powerkey-policy.c) 在挂睡前临时限制 CPU 空闲深度，针对的是长睡唤不醒，不能用于增加 Doze 下深层驻留。

## 实机证据

[交接记录](HANDOFF.md) 中两轮拔线灭屏 300 秒，APSS 90.0% 和 89.6%，AOSD/CXSD 为零。满电计量差为零，255 mW 只作采样背景。

本轮先在 USB 连接时读取开机约 30 分钟的累计计数。集群 S1 使用 29258 次、拒绝 3137 次，APSS 27429 次。AOSD、CXSD 的 Count、进入时间、退出时间、累计时间全零。DDR d4、d3、11 计数为零，d0 为 1。RPMh 电源域控制器 state_synced=1。集群已在进入 S1。上述计数不能说明具体哪个设备阻塞，也不能将接线时的 CX 电平外推到拔线状态。

## 定位顺序

### 1. SoC 和 DDR

- 先用下方双快照测常用状态。对照同一开机的蓝牙开关、Wi-Fi 已关联与未关联，再测两者均关闭。每次只改一个条件，恢复原状态。保留蜂窝和 IMS，记录信号、推送、屏幕及温度。无线关闭只用于定位，不作为交付方案。
- 若 S1 使用和 APSS 时间持续增加而 AOSD/CXSD 为零，核对 CX 的活跃设备、DDR、RPMh 和互连。内核 [rpmhpd.c](https://github.com/RiverKawa271828/linux-mobile-ports/blob/30810e1efcec/drivers/pmdomain/qcom/rpmhpd.c) 会区分普通域与 active-only 域。普通 CX 的性能请求可能延续到睡眠。互连 tag 7 含 SLEEP，tag 3 只含 AMC 和 WAKE。带宽是请求值，并非实测流量。
- 若关闭某项后相应请求没有下降，不能据此排除该设备。若请求下降但深睡仍为零，同时查其它消费者。必要时用诊断内核统计 RPMh 的睡眠请求、RSC busy 和 flush 失败，先确认硬件 solver 模式。不能凭 Linux 端 active 直接断定固件拒绝原因。不要批量将 ALWAYS 改成 ACTIVE_ONLY，休眠期间仍可能有 DMA。
- 若 S1 本身不再进入，另查中断速率、定时器、PM QoS 和集群拒绝增量。仅在计数与功耗同步改善且唤醒可靠后接受改动。

### 2. WCN7850 蓝牙串口

实机蓝牙开启、未扫描。IBS 的 TX/RX vote 均 N，收发睡眠计数非零。898000.serial 为 auto、active、usage=1、active_kids=1，GCC_QUPV3_WRAP2_S6_CLK 准备和使能均为 1，CX 请求 64。调试口 a9c000.serial 为 suspended、usage=0，保持现状。

- [QCA HCI](https://github.com/RiverKawa271828/linux-mobile-ports/blob/30810e1efcec/drivers/bluetooth/hci_qca.c) 的串口时钟开关是空实现。[GENI](https://github.com/RiverKawa271828/linux-mobile-ports/blob/30810e1efcec/drivers/tty/serial/qcom_geni_serial.c) 在 startup 获取 PM 引用，shutdown 释放。serdev 控制器也在打开期间持有引用。仅设置 auto 或缩短延时无法平衡这些引用。对方 [post_init 复位](https://github.com/typarcx/m2381-linux/commit/bd612a0a) 用于扫描错误，不处理这条链。
- 实机 UART14 的 interrupts 长度 16 字节，与一个 GIC 中断一致。SM8550 源码中 RX 候选为 GPIO79，PDC 表映射至 140。先对照原厂引脚及唤醒极性，验证 RX 专用唤醒 IRQ 能可靠接收控制器发起的 IBS 唤醒。未验证前不能断 RX 时钟。
- 若蓝牙关闭后引用和时钟释放，后续按设备限定试验。先接好唤醒，再协调 serdev、串口和 HCI 的 PM 所有权。双向 IBS 空闲、发送排空才放引用，发送前同步恢复，接收唤醒时验证首包。可睡眠操作放在工作队列，处理并发收发、固件下载、关闭及失败回滚。禁止在 IBS 自旋锁内睡眠、直接关共享电源或跨层强减引用。
- 验收含扫描、BLE 外设主动唤醒、重连、长音频、通话、Wi-Fi 并发及 s2idle。丢首包、HCI 超时或异常唤醒即回到原来的开口保时钟行为。

### 3. Wi-Fi PCIe

实机 5 GHz，PS on，16 个 MSI 向量，端点 L1、L1.1、L1.2 ASPM 均为 1。开机累计 L1.1 为 27423 次、L1.2 为 15853 次。只能证明进过，不能证明关联期间的驻留。旧系统已关联时 L1.2 增量为零的短测不能代替 r211 复测。

- [高通主控](https://github.com/RiverKawa271828/linux-mobile-ports/blob/30810e1efcec/drivers/pci/controller/dwc/pcie-qcom.c) 探测成功后保留 PM 引用。两边 ath12k 的 [MHI runtime_get/put](https://github.com/typarcx/m2381-linux/blob/7545ff17088adf52cacb5b3707e7daa304afd10d/drivers/net/wireless/ath/ath12k/mhi.c) 均无实际 PM 动作。不能把主控挂起率当作链路省电率。保留本机 0006 的低有效 WAKE#、0017 的 STA PS 和 WoW 恢复修复。
- 先测关联期间 L1.2 增量、CE2 中断、收发包和功耗。若 L1.2 不进入，先查 0017 的 WMI PS 模式、信标过滤和 MHI 活动。若已经进入，检查 pcie-mem 的 OPP 带宽及 PCIE_0_GDSC 对 CX 的请求，判断是否存在空闲仍保持的带宽下限。
- 后续仅在能可靠阻止新 DMA、排空传输并验证自主唤醒后，试验匹配 MHI 状态的带宽释放与恢复。保留活动峰值，首笔传输前恢复。不能直接删 probe 引用、强写 ASPM 或在联网时断 PHY。测试来包唤醒、吞吐、漫游、热点、WoW、反复挂睡及蓝牙并发。出现 AER、掉卡、超时或丢推送立即撤销该补丁。

## 复测方法

在手机上以 root 单独运行 [meizu20-residency.py](../../../scripts/power/meizu20-residency.py)，参数为 `--delay 240 --seconds 120`。需在会话断开后仍可运行的临时任务中启动。最长等待 240 秒拔线灭屏，稳定 15 秒后取首尾快照。两次之间不轮询，无法识别中途亮屏又熄屏，存在操作的样本作废。时间差使用 BOOTTIME，等待使用普通 sleep，只适合 Doze。qcom_stats 的累计时间差除以 19200000 和窗口秒数得到驻留比例。单次快照的调用本身会唤醒 CPU，不能把瞬时状态当作整窗驻留。长测另用 [原采样器](../../../scripts/power/meizu20-idle.py)，两者不要同时运行。

## 04:56 拔线复核结果与下一步

同一开机，120.094 秒。首尾均放电、灭屏，USB 和调试串口累计挂起约 120.05 秒。Wi-Fi 接线前后均为 5180 MHz，NetworkManager 在测试期间未记录 wlp1s0 断连或状态切换。没有主动发起系统挂睡，没有改动无线策略。

| 指标 | 窗口增量或首尾值 | 解释 |
| --- | --- | --- |
| 集群 S1 | 使用 +1782，拒绝 +309，107607 ms，约 89.6% | 集群确实能进入深层空闲 |
| APSS | +1722 次，1976737422 ticks，约 85.7% | 应用处理器有驻留 |
| AOSD、CXSD | 次数与时长增量均为 0 | 未达到整机目标 |
| CX、MX、MMCX | CX 空闲 0 ms，首尾 on、64。MX 和 MMCX 空闲各约 120 秒 | 优先查 CX 的持续请求 |
| 蓝牙 | IBS 两侧首尾 N，票数和唤醒增量为 0。UART 运行挂起 0 ms，时钟使能首尾 1 | 控制器没有新的 IBS 活动，主机仍保留引用 |
| Wi-Fi | L1.1 +1032，L1.2 +1182，CE2 +152，接口收 2 发 13 包 | 当前关联时能进 L1.2，次数不代表停留时长 |
| 互连 | 898000.serial tag 7 平均和峰值均 25000 kB/s，1c00000.pcie tag 7 平均 0、峰值 1000000 kB/s | 首尾请求一致。tag 7 包含睡眠，峰值不是流量 |
| 电池 | 首尾均 4050000 µAh | 满电短窗不判断节电幅度 |

首尾非零性能请求的活跃设备只有 898000.serial 和 1c00000.pcie，均为 64。UART 直接使用 CX，PCIe 通过自身 GDSC 关联 CX。两条路径是优先验证对象，不能据此断定它们是全部阻塞源。该轮使用最初的双快照版本，DDR LPM 差分和 runtime_active_kids 是之后新增的字段，需下轮采集。

下一轮在无通话、无蓝牙外设依赖且允许暂时断网时，保持同一启动，按下表逐步切换并恢复。每组稳定后取相同窗口，复测时倒序，避免单次背景活动误判。

| 蓝牙 | Wi-Fi | 首要判断 |
| --- | --- | --- |
| 开 | 已关联 | 重现上述基准 |
| 关 | 已关联 | UART 引用、时钟、tag 7 与 64 是否消失，CX 是否仍由 PCIe 保持 |
| 关 | 关 | 若 PCIe 仍为 64 且保留 tag 7，则关闭无线未释放主控，不能当作排除 PCIe 的对照 |
| 开 | 关 | 分离 UART 的独立影响，核对共享 WCN7850 电源状态 |
| 开 | 已关联 | 核实网络、蓝牙、推送及功耗回到原状态 |

只在证据支持后分别开发驱动改动。先验证蓝牙 RX 唤醒与引用平衡，再验证 PCIe 的 DMA 空闲和带宽恢复。两个都释放后仍为零则继续追踪固件睡眠请求和其余子系统。不得以切断无线、强制移除驱动或禁用深层 cpuidle 作为修复。

## 05:05 四组无线开关对照

2026-12-30，沿用 r211 同一启动。拔线灭屏，蜂窝不动，BlueZ Powered 和 NetworkManager WirelessEnabled 每次只切一项。各组稳定 20 秒再采样 120 秒。四组首尾放电、屏幕关闭和无线状态检查均通过。Wi-Fi 开启时核对原连接配置。蓝牙无连接外设，测试前后无通话。

| 蓝牙 | Wi-Fi | UART 挂起 ms | PCIe L1.2 次数 | CE2 次数 | arch_timer 每秒 | AOSD / CXSD 次数 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 开 | 开 | 0 | 1187 | 274 | 156.2 | 0 / 0 |
| 关 | 开 | 120033 | 1146 | 214 | 156.7 | 0 / 0 |
| 关 | 关 | 120037 | 581 | 0 | 154.0 | 0 / 0 |
| 开 | 关 | 0 | 547 | 0 | 153.9 | 0 / 0 |

- 关闭蓝牙后 UART usage、active_kids 和时钟使能降至 0，tag 7 请求消失。重新开启后恢复。单独关闭蓝牙不足以触发整机深睡。
- Wi-Fi 关闭的两组接口收发均为零，PCIe 主控四组运行挂起均为 0 ms，首尾 usage=1、active_kids=1、性能请求 64、tag 7 峰值 1000000 kB/s。无线开关不能替代释放主控请求的实验。CX 四组空闲均 0 ms，DDR 仅 d0 时间增长。
- 这轮四组集群 S0、S1 和 APSS 增量全部为零。上一轮双开时 arch_timer 约 23.3 次/秒，本轮约 154–157 次/秒。接回后八核 state1 均未被禁用。当前样本不能证明 PCIe 是唯一阻塞源。下一步先在拔线状态同步记录各进程/线程上下文切换、各核 idle usage/rejected、定时器与延迟约束，复现有 S1 驻留的双开基准后再隔离 PCIe。接线后的进程速率不能反推拔线期间的唤醒源。
- 所有窗口电量计均为 4047000 µAh，不据此比较耗电。自动恢复后复核同一启动、原 Wi-Fi 配置和接入点、5180 MHz、PS on，蓝牙开启、可配对、不可发现、未扫描，rfkill 状态与测前相同。临时单元已正常退出。

## 05:33 Deckard 运行、暂停、恢复对照

2026-12-30，内核 7.4-r211、设备包 r42、Shell r614。同一开机和同一次拔线熄屏，蓝牙保持开启，Wi-Fi 保持关联原 5 GHz 接入点（5180 MHz），蜂窝设置未调整。每组稳定 20 秒后做 120 秒首尾采样，窗口中不轮询设备。三组首尾均为放电、显示控制器 inactive，USB 控制器累计挂起各约 120 秒。NetworkManager 日志中无 Wi-Fi 状态切换。

开测前 Android 容器、容器守护进程、会话、应用桥接、摄像头和传感器桥接均在运行，Marathon 前台为原生设置。暂停组冻结 Android payload、LXC monitor、容器守护进程和四个用户服务的独立 cgroup，恢复组解冻原有进程。Deckard CPU 时间为这七个 cgroup 的合计。

| Deckard | 窗口 | arch_timer 次数（次/秒） | Deckard CPU 时间 | 集群 S1 / APSS / AOSD / CXSD |
| --- | ---: | ---: | ---: | --- |
| 运行 | 120.000 秒 | 18899（157.49） | 468.0 ms | 次数和驻留时间增量均为 0 |
| 暂停 | 120.001 秒 | 17523（146.02） | 0 ms | 次数和驻留时间增量均为 0 |
| 恢复 | 120.001 秒 | 18721（156.01） | 316.7 ms | 次数和驻留时间增量均为 0 |

暂停后中断减少约 11 次/秒（约 7%），解冻后接近运行基准。三组集群 S0 也都未增加驻留，CX 空闲时间增量为 0，DDR 低功耗统计仅 d0 时间增加。暂停组 Wi-Fi CE2 为 188 次，前后为 214 和 279 次。这轮对照确认冻结整个 Deckard 仍未恢复深睡。各组后台活动有差别，单轮数据不足以将中断差值完全归因到 Deckard。交接记录中仍需追踪的线索是拔线熄屏后持续运行的 Shell 动画定时器。

结束后七个 cgroup 均已解冻，容器及四个用户服务保持运行。Android 引导状态为完成，实机通过 Activity Manager 启动 Android 文件管理器，返回 `Status: ok`，确认 `FilesActivity` 已进入 resumed 状态。

## Shell 周期唤醒与上游修复核查

2026-12-30，核查 Marathon 上游 `main` 至 [9d5ecd5d2](https://github.com/patrickjquinn/Marathon-Shell/commit/9d5ecd5d2a63108b1d47b20eb42b4d2f7a2c65ad)，比较本地分支与上游的熄屏路径并搜索公开 PR，未发现针对拔线熄屏后约 125 Hz 唤醒的已合并修复。上游 [#762](https://github.com/patrickjquinn/Marathon-Shell/pull/762) 处理 Qt 包构建，[#758](https://github.com/patrickjquinn/Marathon-Shell/pull/758) 让亮屏时也保持 Wi-Fi 省电，[#578](https://github.com/patrickjquinn/Marathon-Shell/pull/578) 从锁屏移除 USB 状态文字。

实机 Qt Quick 为 6.12.1，使用 threaded render loop 和 eglfs。Shell 熄屏时先隐藏主窗、调用 `releaseResources()`，再关闭显示管线。[Qt 6.12.1 的 Animator 代理](https://github.com/qt/qtdeclarative/blob/v6.12.1/src/quick/util/qquickanimatorjob.cpp#L45-L76) 会在渲染动画存续时让 GUI 动画驱动继续打点，核查时 Qt 开发分支仍保留这一路径。旧追踪中的两个代理还未定位到具体 QML 对象，也未判定遗留状态发生在 Shell 还是 Qt。当前 Deckard 三组只同步采集了其 cgroup CPU 时间，Shell 采集器的进程名条件漏掉了实机 `comm` 为 `marathon-shell-` 的主线程。

实机设备树集群 S0/S1 的最短驻留分别为 9.144 和 10.150 ms，持续约 8 ms 的 Shell 唤醒可以压缩集群进入深层空闲的机会。同一次启动另取接线熄屏 15.002 秒的只读对照，Shell 主线程主动切换 2 次，`arch_timer` 248 次（16.5 次/秒），S1 驻留 13.779 秒（91.8%），APSS 驻留 88.6%，AOSD/CXSD 仍为零。04:56 的拔线双开样本也已有 S1 89.6%、APSS 85.7%，同时 CX 空闲、AOSD 和 CXSD 均为零。因此应同步复测拔线时的 Shell 唤醒与 S1/APSS，并继续跟踪 CX 上的 UART、PCIe 和互连请求。接线短测只作参照。

## 05:57 双开拔线复现与 CX 请求来源

2026-12-30，26122902、Linux 7.4-r211，沿用 Deckard 对照的同一次开机。亮屏时拔线，稍后按电源键熄屏，稳定 20 秒后取两组首尾快照。蓝牙与 Wi-Fi 保持开启，Wi-Fi 关联原 5180 MHz 接入点，蜂窝不变。首尾放电、CRTC inactive，USB 控制器累计挂起各约 120 秒，无系统挂睡。两组均复现 S1 与 APSS 驻留。

| 开始时间 | 窗口 | 集群 S1 次数 / 驻留 | APSS 次数 / 驻留 | arch_timer 次/秒 | Shell 主线程主动切换 | PCIe L1.2 次数 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 05:57:11 | 120.003 秒 | 1765 / 90.38% | 1672 / 86.53% | 20.41 | 30 | 1120 |
| 05:59:21 | 120.002 秒 | 1819 / 90.52% | 1755 / 86.52% | 21.54 | 23 | 1136 |

两组 AOSD/CXSD 的次数与时长均未增长，DDR 低功耗统计仅 d0 时间增长。CX 空闲均为 0 ms，首尾均 on、64（LOW_SVS）。`898000.serial` 和 `1c00000.pcie` 是首尾仅有的非零 genpd 性能请求设备，均为 64。两者均为 `control=auto`、`active`、`usage=1`、`active_kids=1`，运行时挂起增量均为 0 ms。

- **蓝牙 UART。** 两组 IBS 的 TX/RX 均为 asleep，票均为 N，睡眠及唤醒计数未增，UART 时钟 prepare/enable 仍为 1/1。`qca` 的 IBS 时钟开关回调是空实现。GENI 在端口 startup 获取父设备运行时 PM 引用，shutdown 释放。serdev 在 open/close 管理其控制器引用。UART14 直接挂普通 CX，配置速率时通过 QUP OPP 形成 LOW_SVS 请求。3.2 Mbaud 配置的 ICC 请求与实测一致，`qup-core` tag 7 平均及峰值 25000 kB/s，`qup-config` tag 3 平均及峰值 3200 kB/s。实机 UART14 只有一个 GIC 中断，pinctrl 只有 default。后续需要先验证可独立唤醒的 RX 线路，才能将双向 IBS 空闲纳入串口运行时 PM。[QCA IBS](https://github.com/RiverKawa271828/linux-mobile-ports/blob/30810e1efcec/drivers/bluetooth/hci_qca.c#L305-L322) · [GENI startup](https://github.com/RiverKawa271828/linux-mobile-ports/blob/30810e1efcec/drivers/tty/serial/qcom_geni_serial.c#L1391-L1420) · [UART14 设备树](https://github.com/RiverKawa271828/linux-mobile-ports/blob/30810e1efcec/arch/arm64/boot/dts/qcom/sm8550.dtsi#L1563-L1578)
- **Wi-Fi PCIe。** WCN7850 端点首尾为 D0、`control=on`、`usage=2`，根端口为 D0、`active_kids=1`。L1.2 进入计数增长时，主控、`pcie_0_gdsc` 和 PCIe 时钟仍保持打开。主控 probe 持有 PM 引用，链路 OPP 在 probe 与系统恢复时更新，降低或撤销 OPP 的路径在系统挂睡回调。ath12k 没有运行时挂起回调，MHI runtime get/put 为空。主控通过挂在普通 CX 下的 `pcie_0_gdsc` 维持 64。`pcie-mem` tag 7 平均 0、峰值 1000000 kB/s，`cpu-pcie` tag 3 峰值 1 kB/s，首尾一致。[PCIe probe 与 OPP](https://github.com/RiverKawa271828/linux-mobile-ports/blob/30810e1efcec/drivers/pci/controller/dwc/pcie-qcom.c#L2246) · [ath12k PM](https://github.com/RiverKawa271828/linux-mobile-ports/blob/30810e1efcec/drivers/net/wireless/ath/ath12k/pci.c#L1828-L1833)
- **PCIe 带宽请求与当前链路不符。** 本次开机日志为 Gen2 x2 link up，接回 USB 后根端口和端点均报告 5.0 GT/s x1，同时仍为 1000000 kB/s。实机 DT 的 Gen2 x2 OPP 峰值为 1000000 kB/s，Gen2 x1 为 500000 kB/s，两档均为 LOW_SVS。结果支持启动时设置的 x2 投票在链路变窄后仍被保留。链路何时变窄尚未捕获。重新匹配 x1 可减少互连峰值请求，但仍保留 CX 档位 64，应单独判断效果。[PCIe OPP 表](https://github.com/RiverKawa271828/linux-mobile-ports/blob/30810e1efcec/arch/arm64/boot/dts/qcom/sm8550.dtsi#L2402-L2463)

设备树上两条 tag 7 请求均包含 SLEEP，普通 CX 在 RPMh 域驱动里也参与 sleep corner 聚合。本轮验证的是 Linux 端请求和固件驻留的共存，尚未观察固件拒绝 AOSD/CXSD 的原因。下一步可先记录 PCIe 协商宽度变化与 OPP 更新，再在保持唤醒能力的条件下验证各路径的睡眠请求能否释放。实验不改 Shell、无线配置或设备 PM 策略。

## 06:08 在线抓取 Wi-Fi PCIe 链路与互连事件

本次开机的内核单调时间 4.092154 秒，主控打印 `PCIe Gen.2 x2 link up`。4.232 秒 ath12k 端点开始初始化，4.807 秒打印固件版本，5.051 秒接口改名为 wlp1s0。现有启动日志没有 x2→x1 的时间戳。

同一开机、USB 连接，蓝牙和 Wi-Fi 保持开启。独立 tracefs 实例开启 [PCIe 链路事件](https://docs.kernel.org/trace/events-pci.html)、`icc_set_bw`/回执、RPMh sleep/wake TCS 与 MHI 状态跟踪。手机到同一局域网电脑上下行各 96 MiB，完成后静置 24 秒，总窗口 48.37 秒，抽查根端口与端点宽度 190 次。全程读到 5.0 GT/s x1，无 PCIe 链路事件或来自主控的 ICC 变更，首尾均保留 `pcie-mem` tag 7 峰值 1000000 kB/s 与 GDSC 64。L1.2 计数增加 357 次。该内核拒绝挂载 `qcom_pcie_icc_opp_update` 的可选 kprobe，OPP 的实机观察依据是其 ICC 输出和快照，不能声称捕捉到了每次函数调用。

RPMh 跟踪捕获 sleep/wake TCS 写入，命令库确认 `cx.lvl` 地址为 `0x30000`，窗口内没有该地址的 sleep/wake 写入。已缓存的 RPMh 请求可以跨多个空闲周期复用，因此这不能用于判断 CX 睡眠请求为零。通过早期内核命令行开启 `pci:pcie_link_event`、`interconnect:icc_set_bw` 及有针对性的 RPMh 地址过滤记录启动过程。若链路变化无通知，还需在启动早期采集根端口的 Link Status，或在 Qualcomm 主控加入仅用于诊断的状态记录。

实机根端口与端点 `power/wakeup` 均为 enabled，已注册 GPIO96 的低有效 WAKE#（IRQ 231），WLAN WoWLAN 配置有 magic packet，根端口 PME 与 AER/BWCTRL 共享 IRQ 233。本次在线跟踪没有触发 WAKE#，这些是唤醒配置证据。专用 WAKE# 由 PM 核心在系统挂睡或运行时挂起时布防，普通 Doze 下端点仍在 D0，可能继续发起 DMA。只改 `pcie-mem` 为 active-only 会移除互连 SLEEP 请求，却仍保留普通 CX 上的 OPP 和电源域请求，并可能让到包先遇到已掉电的数据路径。实际降档要在保持关联的条件下先验证固件 WoW/MHI 的 DMA 静止与唤醒时序，保留恢复所需的 WAKE 请求，再逐项验证到包、首包、重连及 AER。即使 PCIe 的 SLEEP 请求释放，蓝牙 UART 的普通 CX 64 请求仍独立存在。[PCI WAKE# 配置](https://github.com/RiverKawa271828/linux-mobile-ports/blob/30810e1efcec/drivers/pci/of.c#L592-L632) · [RPMh 角位聚合](https://github.com/RiverKawa271828/linux-mobile-ports/blob/30810e1efcec/drivers/pmdomain/qcom/rpmhpd.c#L980-L1044)

## 06:15 诊断重启抓到 Gen2 x2→x1

2026-12-30，26122902、Linux 7.4-r211，一次诊断重启。在临时 Mu 菜单中给当前系统附加早期 ftrace 参数，启动服务同时轮询根端口和 WCN7850 端点的 Link Status。下表使用开机单调时间。

| 开机后 | 记录 |
| ---: | --- |
| 3.759 秒 | 采样器启动，PCIe 端口尚未出现在 sysfs |
| 4.194 秒 | `pcie-mem` 投票峰值为 1969000 kB/s，对应探测时的最高 OPP |
| 4.620 秒 | 内核报告 Gen2 x2 link up。其后的 retrain 和 BWCTRL enable 事件仍显示 x2 |
| 4.643 秒 | `pcie-mem` 峰值更新为 1000000 kB/s，对应 Gen2 x2，ICC 回执为成功 |
| 4.651 秒 | 第一次读取根端口和端点均为 Gen2 x2 |
| 4.727 秒 | ath12k 已分配 16 个 MSI 向量 |
| 5.301 秒 | 第一次读到两端均为 Gen2 x1 |
| 5.306 秒 | ath12k 打印 WCN7850 固件版本 |
| 5.524 秒 | 无线接口改名为 wlp1s0 |
| 68.896 秒 | 采样结束，两端仍是 Gen2 x1 |

x2→x1 发生在 4.651 到 5.301 秒之间，处于 Wi-Fi 驱动和固件初始化阶段，早于 wlp1s0 接口改名。捕获的 42491 条 ftrace 记录数量与写入条数一致，4.633 秒后没有根端口链路事件，也未解码到 MHI 的 BW_REQ 事件，具体变窄触发方仍未知。4.643 秒后没有 PCIe 主控的 ICC 更新，结束时 `pcie-mem` tag 7 峰值仍为 1000000 kB/s，确认链路变窄没有带动对应的 OPP 带宽投票更新。Gen2 x1 档应为 500000 kB/s，两档的 CX 请求同为 LOW_SVS。

重启后蓝牙已开启，Wi-Fi 重新关联原 5180 MHz 接入点。测试未更改 CX 请求。跟踪结束后恢复原始启动区并核对完整 SHA-256，删除临时服务与采样文件。

## 2026-12-30 实测定案与 0023/0024

26122903（内核 #213、设备 r42、Shell r614）同一次开机，拔线电池放电采样。亮屏待机（42% 背光）40 秒窗口 **0.677 W**；灭屏 Doze 三个独立窗口 **0.232 / 0.233 / 0.241 W**，CPU 全核 0% 占用。AOSD/CXSD 与集群计数增量仍为零，CX 恒 on、64。

genpd 逐设备审计（灭屏 B1/B2 快照）：`cx`@64 的活跃请求持有者只有 `1c00000.pcie`（qcom-pcie probe 持 `pm_runtime_get_sync` 永不释放，usage=1）经 `pcie_0_gdsc` 形成的请求；蓝牙 UART 因本机 BT 关机已 suspended；`88e8000.phy`（QMP USB3-DP）runtime PM 被上游驱动 `pm_runtime_forbid`，且其域内 `aux_bridge.aux_bridge.0` 的 disable_depth=1 使 `usb3_phy_gdsc` 无法门控。已排除：灭屏后 Shell Qt 刷新（marathon-shell 全线程 15 秒零上下文切换，旧镜像的 ~125 Hz 现象在 r614 不存在）、遗留监控脚本（无 transient 单元、/home/user 无脚本、cron 为原厂 run-parts）。

**修复**：分支 `codex/meizu20-idle-pm`（ca47568d2，基线 = codex/meizu20-pcie-opp def768e，即设备现跑镜像的构建源）。`0023`：aux-bridge probe 启用 runtime PM 并立即 idle，解除 usb3_phy_gdsc 钉住。`0024`：pcie-qcom 新增 `idle_release` sysfs 旋钮，写 1 = put_sync → runtime_suspend（stop link + host_deinit + PARF 中断掩码清零 + OPP/ICC 摘除），写 0 = get_sync → runtime_resume（max OPP、ICC、dw_pcie_resume_noirq 全量重建、链接 OPP 刷新）。设备包 r43 附 `75-meizu20-idle-pm.rules`（PHY control=auto 持久化）。CI run 52665020808 出内核 r213（uname #214）。

## r212 实机验收

从递增版本号的 [Image 构建](https://github.com/RiverKawa271828/Marathon-Shell/actions/runs/52632674718) 升至 26122903。实机 APK 数据库为 linux-meizu-meizu20 7.4-r212，运行内核构建号 #213，当前从 sysb 启动。开机日志为 Gen2 x2，运行时根端口和 WCN7850 都为 Gen2 x1，`pcie-mem` tag 7 峰值已降至 500000 kB/s。PCIe 与蓝牙 UART 的 genpd 性能请求仍为 LOW_SVS（64），验收中未改动 CX 配置。

Wi-Fi 持续关联原 5180 MHz 接入点，省电和 WoWLAN 配置均有效。到路由器 5 包、复测 3 包均通过。蓝牙发现成功并观察到 9 个设备，结束后蓝牙仍开启，发现已停止。应用户要求在挂睡测试前收尾，实际唤醒和后续功耗验收由用户的另一轮测试继续。

## 2026-12-30 11:24 · r213 验收失败

26123001 / 7.4-r213 / #214 / 设备 r43。两次独立执行均在写入 `idle_release=1` 时静默复位。第二次逐步同步 journal，卸载 ath12k 和移除 0000:01:00.0 均返回 0，11:24:25 留下 `exp2r-C-start`，未见 `exp2r-C-done`。内核末尾没有 panic 或 oops，pstore 空。重启丢失 tmpfs 中的采样，无法报告 R1 功耗或深睡结果。

源码确认 r213 在 host_deinit 关时钟之后写 PARF，且 global IRQ 线程可能读写相同的寄存器。现有记录只能把复位定位到 C 步，无法区分具体事务或证实 NoC 故障。EP 从 PCI 树移除后物理链路仍可能在线，D0 根端口会影响 DesignWare 的 D3cold 判定。

## r214 与 r215 验收入口（历史，已停测）

| 用途 | 云构建 | 核对 |
| --- | --- | --- |
| 复测 0024 | [bea7d038b](https://github.com/RiverKawa271828/Marathon-Shell/actions/runs/52673067663) | 26123002，7.4-r214，#215，设备 r43，Shell r614 |
| 综合候选 | [39bc78166](https://github.com/RiverKawa271828/Marathon-Shell/actions/runs/52677381955) | 26123004，7.4-r215，#216，设备 r45，Shell r615，工具箱 r71 |

两版共用 0024。排空 global IRQ 后取得重扫锁，核对下游总线为空，保存根端口配置并阻断迟到的配置访问。只在此次空总线操作临时请求 DesignWare 完整掉电。确认已挂起后释放 OPP，SM8550 的 OPP 表同时管理 pcie-mem 和 cpu-pcie。恢复时先升 OPP，再重建主控，成功后恢复桥配置、PARF 掩码、IRQ 和协商链路投票。若系统睡眠与运行时挂起重叠，noirq 回调跳过已挂起主控。

1. 用户用升级工具安装后，以 `uname -v`、`stat /sys/bus/platform/devices/1c00000.pcie/idle_release`、`stat /usr/lib/udev/rules.d/75-meizu20-idle-pm.rules` 核对。只写节点用 stat。记录蓝牙、蜂窝、网络和电量，原始 0.232 W 样本的蓝牙关闭。
2. 从主工作区将 `temp/idle-20261230/pcie-exp2.sh` 放在设备上，以 root 用 `systemd-run --unit=meizu-pcie-exp2 --collect /bin/sh /实际路径/pcie-exp2.sh` 启动，180 秒内拔线灭屏。脚本会使 Wi-Fi 暂时断开。现行脚本只允许 r216 / #217，旧内核请勿执行。
3. 从 `journalctl -u meizu-pcie-exp2` 找到独立结果目录。若复位，查 `journalctl -b -1 -g exp2r-` 和 pstore，保留现场并停止重复测试。把结果取回后用 `python3 temp/idle-20261230/analyze_exp2.py 结果目录` 分析。核对采样与校验后清理本次设备临时文件。
4. A/B/C 均有完成标记后，核对 45 秒 W0 和 60 秒 R1 的放电样本、主控 suspended、pcie_0_gdsc、CX、USB3、ICC、AOSD/CXSD 计数与累计时长。R1 对照同次 W0 和历史 0.232 W。Wi-Fi 已断开，差值包括无线业务，不能用来估算联网节省量。
5. 核对写 0、rescan、ath12k_wifi7、wlp1s0 地址和网关连通，复查 AER、唤醒和再关联。长测还需联网 120 秒双快照、来电与推送。仅在实机验收通过后推进 meizu20-port。详见[移植盘点](PORT-DEBT.md)。

## 2026-12-30 20:46 · 26123004 / #216 复测未通过

实机确认内核 r215、设备 r45、Shell r615、工具箱 r71，独立启动项 2。蓝牙 Powered=false、串口 suspended、Wi-Fi 联网，USB 拔出。手机原始记录在 `/var/tmp/idle-exp.8lhCJ7`，同一启动可查 `journalctl -b -t root -g exp2r-` 及 20:46:30–20:47:12 的内核日志。

- W0 灭屏放电共 45 个有效点，均值 0.245538 W。接近满电，历史 0.232 W 只作参考。USB3 PHY 和主域关闭，88e8000.phy suspended。pcie_0_gdsc 和 CX 均 on / 64。AOSD、CXSD 计数与累计时长均为零，APSS 19665 → 20238。
- 20:46:31 A、B 完成，20:46:37 C 返回成功，未重启。按原始 dmesg 时间，1120.280243 秒 L2 等待超时，LTSSM 0x11。1120.281487 秒起出现来源 ff:1f.7 的可纠正和致命 AER，随后 UFS UIC 错误处理，1120.603303 秒 PCIe Gen2 x2 已重新建链，根端口报告 D3hot → D0 不可访问。20:46:52 检查为 active，触发 C-active，未采集 R1。不得推算释放后的功耗或深睡收益。
- 20:47:11 restore-done，重扫、驱动加载和原 IPv4 地址恢复，网关 2/2 成功。启动 ID 未变，根分区 rw，ext4 errors_count=0，SCSI host running，恢复后未见新增 UFS、AER 或文件系统报错。保留原始证据，不重复触发。
- 根端口共享 MSI（本次 IRQ 214，PME/aerdrv/bwctrl）W0 前后为 0，恢复后为 1。global IRQ 215 保持 1。0024 只排空 global IRQ，阻断配置访问后 aer_irq 未检查读返回值，全 1 数据符合 ff:1f.7 现象。尚未证明唤醒调用链或 UFS 错误原因。下一轮先审查根端口服务 IRQ、配置访问和运行时 PM 的同步，结合 UFS 共享资源检查，再考虑带定向跟踪的构建。暂不合库。

## 2026-12-30 20:56 · r216 候选与复测（已拒收，勿重跑）

[Image 52754098108](https://github.com/RiverKawa271828/Marathon-Shell/actions/runs/52754098108)，分支 `codex/meizu20-idle-r216`，提交 `6fce0a494`，基于 39bc781。云构建成功，镜像 26123005，产物后缀 6fce0a4，三件套和 SHA256SUMS 已上传。仅调整 linux-meizu-meizu20 r216 / #217 的 0024。设备 r45，Shell r615，工具箱 r71。21:22 实机拒收，不合库。

### 为什么 r215 提前恢复

- 根端口除了 global IRQ 和服务 MSI，还有 GPIO96 的独立低电平 WAKE#。W0 结束至恢复后，IRQ 212 从 0 增为 1，214 从 0 增为 1，215 保持 1。根端口 wakeup_sources 记录一次事件。号码仅对应这次启动。drivers/pci/of.c 的 pci_configure_wake_irq 注册专用中断，drivers/base/power/wakeirq.c 的 handle_threaded_wake_irq 在运行时调用 pm_runtime_resume。原始中断计数跨越释放与恢复，不能据此证明首个唤醒请求来自哪条路径。
- 0024 屏蔽配置访问后，共用 MSI 的 aer_irq 仍读 Root Status 和 Error Source，未处理失败返回值。全 1 可同时解释两类 AER 及 ff:1f.7。恢复时 dw_pcie_resume_noirq 内部的 host_post_init 已经遍历根端口并访问 PMCSR，r215 直到该调用返回才恢复配置访问。
- r216 在空总线下校验独立 WAKE# 和唯一 MSI，排空这两路与 global IRQ。先拉低 PERST#，确认 DLLLA 清除再走 DesignWare 停链流程。失败则回退。恢复时在 ASPM 遍历前打开根端口配置，重新建立投票后再恢复 IRQ。非显式恢复会记录调用栈。端点在位时不执行此实验。

### UFS 错误与验证边界

- 以原始 dmesg 为准，首个 UIC 错误在 1120.282066 秒。saved_err 0x4 为 UIC，saved_uic_err 0x2 → 0x6 → 0x46 依次增加 NAC、重放超时和 PA generic。PA 0x80000003 / 0x80000010，DL 0x80004001 / 0x80008002。1120.855034 秒错误处理回到 operational。主机未复位，无任务中止记录。不能将 UFS 错误当成 PCI 配置全 1 的误报。
- 设备树中两个 PHY 的 PLL 同用 vreg_l3e_1p2，各自 PHY 模拟电源与 TCSR 参考时钟分开。事后电源快照不能证明瞬时掉压。20:56 单独执行 journal 同步后，UFS 首次读取 active，约 1 秒后 suspended。r216 在释放入口核查 UFS runtime PM 状态，未挂起即返回 EBUSY。检查不锁住存储，后续仍可能有并发 I/O。没有更改 UFS 错误恢复、禁用保护或强制断电。
- 仅在用户完成升级后核对 #217，再沿用上面的 systemd-run 方法。先确认 Wi-Fi 可达网关、蓝牙关闭，拔线灭屏。脚本先同步 C 标记，连续四次观察 UFS 已挂起再写 1，拒绝时退出并恢复，不循环尝试。恢复前也等待 UFS，若等待超时优先恢复网络并留下标记。
- 原始结果保存在手机 /var/tmp/idle-exp.*。trace.release 和 trace.resume 用独立 tracefs 实例记录切换时的 IRQ、runtime PM、UFS 时钟和 Hibern8，采样窗不启用跟踪。核对 irq.c、irq.restored、faults.c、faults.restored、dmesg、ext4 errors_count、runtime_suspended_time 和网关。新增 UIC、AER、I/O 错误、意外唤醒、网关失败或不完整采样均拒收。只有通过后才比较 45 点 W0 和 60 点 R1。

## 2026-12-30 21:22 · r216 / #217 非正常复位，暂停 C

26123005，测试前 Wi-Fi 联网、蓝牙 Powered=false，电量 100%。原始结果在手机 `/var/tmp/idle-exp.7SgOZP`。可按启动 ID 用 `journalctl -b bbd1ad867d714280ae0b838045c108ce -t root -g exp2r- -o short-monotonic` 复核，本轮重启后 ID 为 bc278edead284bf5a0afff91b3a65298。

- W0 两端均灭屏、放电，45 个有效点，均值 0.345852 W。USB3 PHY 和主域关闭，PCIe 主域与 CX 均 on / 64。AOSD、CXSD 均为 0。采样靠近开机且满电，不能从单次 W0 推算升级影响。
- A、B 在启动后 154.378588、154.438286 秒完成。21:22:03（159.535601 秒）记录 C-start，159.555091 秒后未见更多日志。无 C-done、恢复标记、trace.release 或 R1。C-start 在等待 UFS 空闲之前，C-done 在写 1 返回、等待 1 秒、导出 trace 和记录 IRQ 之后。故无法证明写入已执行、是否返回或哪条硬件路径引起复位。
- 上一启动末尾未检出 panic、oops、UFS UIC 或 AER 错误记录。pstore 和 systemd 归档为空。新启动根分区经历日志恢复，随后 rw，ext4 errors_count=0，SCSI host running。Wi-Fi 随重启重连，网关 2/2，蓝牙已恢复到关闭。不能记为脚本恢复通过。
- 不再对 #217 执行 C。后续需先隔离等待与跟踪步骤，设计能在复位后保留的阶段证据，再决定下一版的供电测试范围。

## 2026-12-30 21:31 · r216 复位取证与 UFS QREF 缺项

未重跑 A/B/C，未改电源策略。复查时启动 ID 仍为 bc278edead284bf5a0afff91b3a65298。

### 复位类型

只读 SID0 SDAM 0x7400、0x7500，FIFO 块 0，指针 0x5d。按[高通 PON 驱动](https://github.com/OnePlusOSS/android_kernel_oneplus_sm8550/blob/oneplus/sm8550_v_15.0.0_oneplus11/drivers/soc/qcom/pmic-pon-log.c)解码，最近一次序列为 `04060084 04070007 05030078 050504ff 05010085 010d0000 010504ff 010f70b2 01080000 030e0000`。PS_HOLD 触发 HARD_RESET，之前一次为 WARM_RESET。xbl_sc_logs 也包含对应类型。没有直接证据说明哪段软件或固件拉低 PS_HOLD。不能据此排除电源、总线异常或看门狗间接触发。

### 隔离与供电

1. USB 接入且保留 Wi-Fi 和端点时单独执行 3 轮 tracefs、journal 同步、wait_ufs、等待一秒和导出。约 1.64–1.67 秒达到连续四次空闲。三轮 UFS resume/suspend 均 err 0，未新增存储错误。仅能说明该条件下前置步骤可正常运行。
2. 魅族原厂 old 与 latest 的 dtbo/overlay.0.dts 中 fragment@17 指向 ufsphy_mem。vdda-phy 为 L1D，vdda-pll 为 L3E，vdda-qref 为 pm_v6e_l1，最大负载 0x7530 即 30000 µA。vendor_boot/meizu20.dts 的 phandle 0x2f 也正是 PCIe0 的 vreg-0p9。参见[同平台下游 PHY 上下电顺序](https://github.com/OnePlusOSS/android_kernel_oneplus_sm8550/blob/oneplus/sm8550_v_15.0.0_oneplus11/drivers/phy/qualcomm/phy-qcom-ufs.c#L761-L851)和[另一款 SM8550 设备的 L1D/L1E 区分](https://lore-kernel.gnuweeb.org/b4-sent/20261225-gts9wifi-ufs-phy-supply-v1-1-cd395795714e%40dxdmail.cc/T/)。
3. 本机运行时 DT 的 1d80000.phy 及固定源码 sm8550_ufsphy_vreg_l 只有 L1D 和 L3E。接线灭屏同步日志使 UFS active 后，L1D 和 L3E 的 UFS 消费者计数均为 1，L1E 的两个引用来自 USB2、PCIe，仍无 UFS 请求。拔线灭屏三次只读快照均为 Discharging、Off、UFS suspended。L1E 与 L3E 使用计数分别为 1、1，唯一引用均来自 PCIe PHY 1c06000。显示及 USB 消费者均为 0。原始样本保存在主工作区 temp/idle-20261230/results/r216-20261230-2131-rails.txt，SHA256 d4c51e755517c55bb604d2b298c2ad6a1b1c55fc276fb14dca42682009c05a21。
4. 最高优先级假设是移除 PCIe PHY 最后一个 L1E 引用后，UFS 在活跃时失去 QREF，或从 Hibern8 返回时仅恢复 L1D/L3E。r215 的链路错误及重新建链后恢复、r216 的硬复位均与此相容。软件引用计数不能替代轨电压波形，未证明复位的直接原因。

### 修复与放行顺序

保留 L1D、L3E。为板级 UFS PHY 补 vdda-qref-supply 指向 vreg_l1e_0p88，并在 QMP UFS 驱动中按属性可选获取、申请 30000 µA，先于 PHY 时钟开启，最后释放，覆盖失败回退。单改 DT 不会使当前驱动消费该电源。先验证 UFS 独立投票和恢复、日志同步、文件读写、无 UIC/文件系统错误。完整 C 继续暂停。先做带独立保电和可持久化阶段记录的隔离验证，避免直接切断存储所依赖的供电。

## r217 · UFS QREF 独立供电

候选分支 `codex/meizu20-ufs-r217`，提交 `a0ddd3373`，基于 r216，仅调整 linux-meizu-meizu20。云构建成功，镜像 26123006，产物后缀 a0ddd33，内核 r217 / #218，设备 r45、Shell r615、工具箱 r71。三件套和 SHA256SUMS 已上传。[Image 52761124457](https://github.com/RiverKawa271828/Marathon-Shell/actions/runs/52761124457)。升级由用户操作。实机未验收，暂停 C 和合库。

- 0028 在 QMP UFS 绑定中声明 SM8550 的可选 vdda-qref-supply。0029 在出现该属性时要求解析成功，申请 30000 µA 负载。使能顺序为 QREF、PHY 和 PLL、电路时钟。关闭顺序相反，电源组或时钟使能失败会回退。QREF 关闭失败保留引用状态并记错，避免下一轮重复使能。旧 DT 不申请该电源。
- 0030 只在 M2381 的 UFS PHY 上连接 L1E。L1D、L3E 和 PCIe 0024 保持不变。负载参数用于电源模式选择，不代表持续消耗 30 mA。未给 L1E 增加 always-on。
- 在实际包基线 5d8c9f2b9a2f 顺序验证 34 个补丁，在已含前四个补丁的 30810e1efcec 验证余下 30 个。均无模糊匹配。检查新补丁风格、SHA512、绑定 YAML、供电映射、上电与失败回退次序。
- 升级后先核对 #218、根分区 rw、UFS 与 ext4 无新增错误。保留 USB 和正常 Wi-Fi 端点，从主工作区取 `temp/idle-20261230/ufs-qref-check.py`，用 root 运行。仅在 /var/tmp 创建独立临时目录，做三轮 4 KiB 写入、fsync、丢弃文件页缓存提示、读回比对和挂起观察。检查 1d80000.phy-vdda-qref 在 vreg_l1e_0p88 下，活跃时计数 1、30mA，挂起时 0、30mA*。未得到稳定快照时不能推定硬件失败，需先检查后台 I/O。
- 上述自检不操作 PCIe、射频、供电策略或挂起模式。自检通过只说明 UFS 消费者状态符合预期，不能据此认定硬复位已修复。下一步先做拔线灭屏供电计数对照，继续保留 PCIe 端点。不要直接改旧夹具的版本限制去执行 C。

## 2026-12-30 22:05 · r217 实机 UFS QREF 验证

- 实机 26123006，linux-meizu-meizu20 7.4-r217，#218，启动 ID `017cc60f-25b2-4e2a-88a0-de6db15ee7f3`。根分区 /dev/sda22 为 ext4、rw，host0 running。启动日志提示未指定 freq-table-hz、未找到 vccq2-supply 并按已启用处理，未见 QREF 申请失败。
- USB 接入、Wi-Fi 端点保留。journalctl --sync 后运行 ufs-qref-check.py，三轮各写 4 KiB、fsync、提示丢弃文件页缓存并读回，内容均一致。每轮挂起 → 活跃 → 挂起时，L1E 下的 1d80000.phy-vdda-qref 均为 0 (30mA*) → 1 (30mA) → 0 (30mA*)。根分区 errors_count=0，未见新增 UIC、I/O、ext4 或 AER 错误。Wi-Fi 网关 2/2。
- 首次拔线时电脑无法经 Wi-Fi 直连，改由手机瞬时服务 `r217-qref-s29f` 自动采样。检测到 Discharging、DSI Off、Wi-Fi carrier=1、PCIe 端点存在后等待 5 秒并复核，每个快照也复核上述条件。相同读写自检又通过 3 轮。9 个快照中，L1D/L1E/L3E 总引用从挂起的 0/1/1 变为活跃的 1/2/2，再回到 0/1/1。PCIe PHY 持续持有 L1E、L3E 各 1，USB 和显示 PHY 均为 0。UFS 三路同步 0→1→0，QREF 负载标记符合预期。手机到 Wi-Fi 网关 2/2。重接 USB 后启动 ID 未变，host0 running、根分区 rw、errors_count=0，无新增相关报错，临时目录已清理。
- r217 独立申请和释放 QREF 的软件行为通过。PCIe 仍持有共享供电，未验证最后一个引用释放后的电压或恢复，不能判定 r216 复位已解决。继续暂停完整 C，下一步做独立保电、带持久阶段记录的隔离验证。

## 2026-12-30 22:11 · r217 接线保电隔离，主控短测拒收

- 沿用启动 017cc60f-25b2-4e2a-88a0-de6db15ee7f3。USB configured，DSI Off，阻止系统睡眠，a600000.usb、88e8000.phy 的 power/control 临时从 auto 改为 on。蓝牙原先已开启且无连接，测试中临时 rfkill block。每次进入前检查 USB2 对 L1E/L3E 及 USB3 对 L3E 的引用、PCIe PHY 两路引用、主控 active/usage=1。此方法只验证软件引用，未测瞬态电压。
- 先卸载 WLAN 模块并移除端点，主控保持 active。4 KiB 写入、fsync、文件缓存丢弃提示和读回通过，L1E/L3E 总引用在 UFS 挂起时 2/3、活跃时 3/4。重新枚举、驱动加载、Wi-Fi 重连、网关 3/3、蓝牙和 USB 策略恢复通过。第二轮在同样条件下复核后只尝试一次主控短测。
- 手机阶段文件逐条 fsync，创建时同步目录。主控短测在 armed 落盘后等 UFS 连续四次挂起，电脑同步保存 READY 并确认，手机再次核对再写入。电脑记录为单调时钟 507.192345 READY、507.303074 enter，写 1 返回 EBUSY。内核时间 507.385746 报 link did not quiesce，508.450908 链路等待失败 PRE_DETECT_QUIET，随后 Link Down 恢复、D3hot → D0 不可访问，508.879725 报 Gen2 x2，508.880021 AER recovery successful。随后实读根端口及端点均为 5 GT/s x1，最大 x2，未采集试前宽度，不能判定是否降级。根端口 AER 错误计数为 0。主控 runtime_suspended_time 前后均为 0。未获得主控挂起快照，未重试。
- 异常清理完成重扫、加载驱动、解除蓝牙阻断和恢复两个 auto。首次探测跨越 Wi-Fi 重连，仅 1/3，原 IPv4 恢复后 5/5、3/3。蓝牙上电时出现一次 unexpected event for opcode 0xfc48，随后 UART setup 完成，Powered=yes，未测外设。启动 ID 不变，根分区 rw、errors_count=0、host0 running，无新增 UIC、I/O 或 ext4 错误，事后 UFS QREF 自检 3/3。
- 原始记录 `temp/idle-20261230/results/r217-20261230-2211-isolation.txt`，SHA256 `0fb347b3bc8d5aa63d04e41063fa8a18a7f642c777a8a2c70a6cf2eb93faa421`。前 3 位为 USB2 L1E、USB2 L3E、USB3 L3E，随后 PCIe L1E/L3E、UFS L1E/L3E、L1E/L3E 总引用。两份手机阶段记录已按 SHA256 核对。
- 暂停主控释放和完整 C。0024 的共用失败分支未区分 link_up 轮询超时、dw_pcie_suspend_noirq 返回错误或未设置 suspended。下一步拆分取证，检查 PERST#、LTSSM、失败回退期间配置访问恢复和 Link Down IRQ 时序。不能据此次结果判定 r216 复位成因或 QREF 修复效果。

## 2026-12-30 22:22 · r218 本地候选内核

- 用户指定本轮只在本地编译内核。分支 `codex/meizu20-pcie-r218`，提交 `c7b4b205d`，7.4-r218 / #219。未推送、未出系统镜像、未写实机。
- 0024 在空端口停链前拒绝已有链路故障。先请求 Link Disable，等 DLLLA 和 Link Training 清零，若有 FLUSH_MODE 则复用根端口复位的排空流程。通过后拉低 PERST#，恢复原 Link Control 并复核，再进入 DesignWare 挂起。失败后恢复端口配置并检查重训结果，保留未恢复链路的 Link Down 事件。未修改 UFS 电源、设备树及系统睡眠策略。
- 两套基线补丁无模糊匹配，checkpatch 0 错误、0 警告。按 5d8c9f2b9a2f 和完整 34 补丁构建，Clang 24、Rust 1.95.0。ARM64 Image、EFI、DTB 和 381 个模块解包校验通过。交付包 `temp/meizu20-kernel-7.4-r218-c7b4b205d/meizu20-kernel-7.4-r218-c7b4b205d.tar.zst`，SHA256 `db6839ee5ad25d82a53297c815404642827b581295c551c38c2a68d5680df0cb`。与 r217 共用 7.4.0 模块目录名，不能原地覆盖或混用。实机效果待验证，保留 USB 保电和双端阶段记录，暂停完整 C。

## 2026-12-30 · r218 实机接线短测通过

- USB 直连，核对本地 c7b4b205d 内核包，沿用 26123006 用户空间和设备上的滚动菜单，将同次构建的 EFI、Image、配置、System.map 和 381 个模块装入 sysa。DTB 哈希一致，替换 initramfs 内 9 个模块、重建索引，核验候选清单和 FAT。recovery_a 回读 31b6293f3085a436436f3277dbbb721c81229cab7a028fd933a91fa385369a28。未改 Mu 或用户数据分区布局。属于本地内核替换，APK 库仍登记 r217，识别本次内核以 uname #219 和 sysa 的 local-kernel.txt 为准。
- 重启至 sysa / #219，启动 ID adefb586-71b4-4773-974f-3b1dcf2dc8f6。系统 running，工具箱 trial-active，388 项校验通过。UFS 接线自检前后各 3/3。USB 保电、熄屏、临时关闭蓝牙，先单独卸载 WLAN 驱动、移除端点、读写并恢复通过，随后仅一次主控短测。
- 单调时钟 103.121425 enter，103.129582 returned，103.247607 采到主控 suspended、UFS suspended，引用 111000012（沿用 r217 字段顺序），103.670391 resumed。主控累计挂起 0→118 ms，恢复引用 111110023。重训 Gen2 x2，Wi-Fi 固件启动后 x1，与测前一致。未见 EBUSY、D3hot 异常、根端口恢复、UIC、I/O、ext4 报错或意外重启。三类 AER 计数均 0，网关复核 5/5，蓝牙 Powered=yes，USB 策略恢复 auto。
- 原始记录 temp/idle-20261230/results/r218-adefb586-usb-pulse.txt，SHA256 8a3ef7da20ff8dee7a1681c96a7fd0ca3500f6f180311816240a5fe15d604fa2。本轮始终有 USB 持有 L1E/L3E，未测拔线最后引用释放、长时间挂起或功耗。用户要求以后保留迭代编译缓存，全部修完再清理。r218 编译目录在收到要求前已清理，本轮仅上机。

## 2026-12-30 22:35 · r218 拔线灭屏，UFS 读回通过，PCIe 提前恢复

- #219，启动 ID adefb586-71b4-4773-974f-3b1dcf2dc8f6 全程未变。手机侧 systemd-inhibit 阻止整机睡眠，自动检测放电、USB offline、DSI Off，临时关闭蓝牙，保留蜂窝。Wi-Fi 在线基线 W0 共 45 点、45.007 秒，93.49 mA / 408.35 mW，UFS 挂起 97.94%，APSS 累计时间未增加。仅作本轮基线。
- 移除 WLAN 端点后先写入并同步 4 KiB，提示丢弃文件页缓存，读回通过。UFS 空闲后仅释放一次主控。根据 C.done 记录，首次快照 PCIe 和 UFS 均 suspended，USB、PCIe、UFS 消费者和 L1E/L3E 总引用均为 0；重新提示丢弃缓存并读回一致，UFS active，QREF、PLL 和 L1E/L3E 各 1，PCIe 仍 suspended。引用计数不能证明物理电压波形。
- 317.856617 秒记录 C.done。318.050644 秒内核报告 unexpected runtime resume by kworker/u32:0[13]，pm_runtime_work 经三层 rpm_resume 到 qcom_pcie_runtime_resume。318.478661 秒 Gen2 x2 建链。累计挂起时间 118→462 ms，本轮仅 344 ms。再次等待 UFS 空闲后的全零引用检查未通过，脚本执行恢复，未进入 R1。不能计算节电收益。下一步应跟踪 runtime PM 恢复请求入队时的设备和发起栈，核对根端口、PCI 服务和其他子设备，现有调用栈不能确定请求源。未重试。
- 恢复后 PCIe active、usage=1，USB 策略 auto，蓝牙 Powered=yes，Wi-Fi 原 IPv4 恢复、网关 5/5。系统 running，根分区 rw，host0 running，ext4 errors_count=0，三类 AER 计数均为 0。无新增 UIC、I/O、D3hot 或根端口复位，接线 UFS 复测 3/3。原始记录 temp/idle-20261230/results/r218-adefb586-unplugged.txt，SHA256 b74ffd575bf1026d924a64d1267d48cef5734c0995a0c7ca5158598c1c7ef762。

## 2026-12-30 · r219 定位 PME 轮询误唤醒，接线验证通过

- r218 / #219 USB 保电，首次准备 tracefs 后因空闲条件不稳定退出，未写主控。复核并等到稳定后，636.825172 秒主控挂起完成，637.214309 秒根端口 0000:00:00.0 收到 flags-1 异步恢复请求。请求栈为 pci_pme_list_scan → __pm_runtime_resume → rpm_resume。随后工作队列从根端口经 pci0000:00 唤醒 1c00000.pcie，早于脚本恢复。原始记录 temp/idle-20261230/results/r218-adefb586-pme-source.txt，SHA256 daf5d53b8894eb1e9ed82fb2de034aff26582e9571efa9d66261c811c40a169f。
- 0024 在主控关闭时隔离配置访问，map_bus 返回 NULL，PCI 读取报告失败并填入全 1。pci_check_pme_status 未检查返回值，把错误响应同时解释为 PME_Status 和 PME_En。0031 检查读取返回值及 PCI_POSSIBLE_ERROR，再处理有效的 PME。不改变轮询频率、中断、UFS 或正常唤醒策略。实际函数的模拟读取穷举 131072 组和缺失能力项通过。
- 本地分支 codex/meizu20-pcie-r219，cf00f2364。保留 ~/.cache/marathon-build/meizu20-pcie-7.4 下 src、out、构建脚本及输入校验清单。7.4-r219 / #220，381 个模块，启动归档更新 9 个，未改 DTB。沿用 26123006 用户空间和 APK 数据库（仍登记 r217）。sysb 启动，recovery_a 回读 645fed3e0a4d6b261fbdfc502a1f6e5bd7f3847a5c69d5f4263d66c01a6aa7d1。启动 ID 3af9f208-f609-4c95-8122-3fda21fb1740，388 项清单通过，UFS 3/3。
- 接线 USB 保电，主控累计挂起 11244 ms，59.093210 秒发起挂起，70.347323 秒测试脚本主动恢复。跟踪窗口共 14 次 pci_pme_list_scan，挂起期间 11 次，均无异步唤醒，Wi-Fi、蓝牙恢复，AER 三类为零。原始记录 temp/idle-20261230/results/r219-3af9f208-usb.txt，SHA256 ae89560cbf4911cf3fbecc02fc0108e72359c2610bfde02509aaebcf12706fbf。
- 拔线等待约 4 分钟超时，仍为 USB configured、Full、DSI Off，未进入 W0 或 R1。改做接线持续挂起。382.097980 秒发起挂起，446.782946 秒脚本主动恢复，期间 63 次 PME 轮询未触发恢复，主控累计挂起从 11244 到 76128 ms。期间一次 4 KiB 写入、fsync、提示丢弃文件页缓存、读回和 UFS 引用复核通过。恢复后网关 5/5，蓝牙 Powered=yes，两个 USB 控制均 auto，主控 active，UFS 复测 3/3，ext4 与 AER 计数为零，启动 ID 未变。EFI 与 Image 和本地哈希一致。原始记录 temp/idle-20261230/results/r219-3af9f208-usb-long.txt，SHA256 0b39c213dd41a4859e62b984d4f3eed779e7d874af3d40dbffda14346d61a46d。接线测试仅覆盖移除 WLAN 端点后的主控，不能据此推算联网待机收益。后续拔线需重新启动采样。

## 2026-12-30 23:03 · r219 拔线灭屏功耗对照通过

#220，启动 ID 3af9f208-f609-4c95-8122-3fda21fb1740。拔线、放电、DSI Off，保留蜂窝，测量期间蓝牙关闭，systemd-inhibit 阻止整机睡眠。电池起始 100%，每秒读取一次电流和电压，逐点计算功率后取均值。四段共 195 点，间隔 0.982–1.016 秒。各段间有等待及切换，未计入窗口。

| 条件 | 秒 | 平均 mA | 平均 mW | 中位 mW | UFS 挂起 | modem 驻留 |
|---|---:|---:|---:|---:|---:|---:|
| W0 Wi-Fi 联网 | 45 | 93.22 | 407.63 | 389.20 | 93.66% | 97.11% |
| E0 端点移除、主控开启 | 45 | 139.29 | 606.92 | 515.07 | 93.26% | 77.74% |
| R1 端点移除、主控挂起 | 60 | 64.02 | 280.14 | 280.13 | 97.22% | 97.10% |
| E1 主控恢复、端点仍移除 | 45 | 143.40 | 624.73 | 623.05 | 97.94% | 97.24% |

- R1 的 60.005 秒内主控挂起计数增加 60004 ms，含切换前后等待共增加 72775 ms。未发生意外恢复。空闲 L1E/L3E 引用为 0/0，主控仍挂起时 UFS 读回 4 KiB 内容一致，两路引用为 1/1，随后复归 0/0。四段 AOSD、CXSD 均无增量。
- R1 比 W0 低 127.49 mW（31.28%），包含断开 Wi-Fi 和移除端点的影响。与 E0/E1 均值相比低 335.69 mW（54.51%）。E0 末 15 秒平均 180.4 mA，峰值 268 mA，modem 驻留下降。E1 无同样尖峰，R1 比 E1 低 344.59 mW。单轮整机差值不能等同于 PCIe 自身功耗、联网待机收益或续航提升。
- 恢复后主控 active、usage=1，USB 策略 auto，网关 5/5，蓝牙 Powered=yes，系统 running，启动 ID 未变，根分区 rw、host0 running、ext4 与 AER 计数为零。未见新增 UIC、I/O、D3hot 或根端口复位，UFS 复测 3/3。
- 原始记录 temp/idle-20261230/results/r219-3af9f208-unplugged-power.txt，SHA256 986231b1e557d0098036f30a48822abda3bea2d7f7c698897c368dab2d588476。

## 2026-12-30 23:09–23:24 · r219 正常联网灭屏 900 秒

26123006 sysb，#220，沿用 3af9f208-f609-4c95-8122-3fda21fb1740。此前同次启动做过端点移除与重新枚举。保持原配置，蓝牙开启，5G 已注册，Wi-Fi 5180 MHz、PS on。测前负载 0.11 / 0.10 / 0.09。拔线灭屏稳定至少 15 秒后手机独立采样，无 SSH 轮询。首尾快照间隔 900.121 秒，181 点间隔 4.997–5.003 秒，各点均放电、显示 inactive、Wi-Fi carrier=1。系统挂睡成功计数 0→0。

| 窗口 | 采样 mA / mW | APSS | modem | UFS 挂起 | IPA 挂起 |
| --- | ---: | ---: | ---: | ---: | ---: |
| r211 首轮 300 秒 | 56.0 / 246.2 | 90.0% | 92.2% | 97.1% | 99.7% |
| r211 次轮 300 秒 | 60.1 / 263.8 | 89.6% | 78.1% | 96.6% | 99.6% |
| r219 900 秒 | 80.74 / 352.43 | 90.37% | 93.91% | 96.60% | 99.76% |

- 电流中位 79 mA，范围 68–211 mA。按每段 60 点分三段，均值 80.02、80.60、81.52 mA，整窗另计末点。电池 20→19 °C，显示 100% 不变，3981→3963 mAh，折算 72.0 mA。两种估计均高于目标。r211 满电计量差为零，版本、时长、链路历史和无线环境不完全匹配，不能据此认定内核回退。
- S1 进入 11225 次，拒绝 1208 次。APSS 进入 10759 次，AOSD、CXSD 次数和时长均无增长，CX 空闲增量 0 ms。USB、显示、调试串口全窗挂起，蓝牙 UART 和 PCIe 主控挂起 0 ms。PCIe L0s +56511、L1 +14994、L1.1/L1.2 均为 0。接线后 Gen2 x1，default 策略，端点 L0s、L1 开，L1.1、L1.2 关。启动及三次重枚举日志均只报告默认 L0s、L1。r211 联网曾有 L1.2 增量。先在未重枚举的正常启动核对端点和根端口 L1SS、时钟配置与链路计数，再决定是否做单变量对照。保持现有启动项及策略，不强开 L1.2。
- Wi-Fi 收/发 76/55 包（7773/5463 字节），qmapmux0.0 收/发 20/20 包（2676/1539 字节）。采集到的 IRQ 中 arch_timer +12689、glink-smem 合计 +2584、CE2 +1170、ufshcd +611。wakeup_sources 仅 RTC event_count +1，无 wakeup_count 增量。IRQ 次数不能等同于系统唤醒次数。
- 第 25/30、325/330、625/630 秒出现 179–211 mA 峰值。每组首点前约 0.37 秒 NetworkManager 均报告 qrtr0 设置 MTU 失败。时间相关性待验证。去掉这六点其余均值仍为 76.90 mA，仅作敏感性分析。后续同步查 300 秒周期任务和蜂窝活动。
- 接回后同一启动、系统 running，/usr 为 sysb 可写，host0 running，ext4 错误计数为零，USB auto。测前后 Wi-Fi −37→−40 dBm，5G 信号质量 48→50%，无 Wi-Fi 状态切换，网关 3/3，蓝牙开启，指纹 HAL 与 fprintd 均 active。未见新增 AER、UIC error、I/O error 或 D3hot 日志。
- 唯一实测原始记录保留在 temp/idle-20261230/results/r219-3af9f208-net15.txt，SHA256 7a924eb7afbde27dc62d4bfa0d592e71d13042d7c17e101c049292757f3fcaaf。

## 2026-12-30 23:28–23:42 · r219 正常重启与平衡模式复测

正常重启到 sysb #220，启动 ID 0168eed6-0371-4993-8e20-5bec64fe2f4c。未移除端点、未写 ASPM。启动 4.832 秒日志仍只列默认 L0s L1，但 9.05 秒端点 L1.1、L1.2 的 ASPM 和 PCI-PM 位均开启，L1.2 计数 23，60.98 秒已到 897。联网拔线窗口 L1.1 +4948、L1.2 +6650，接回仍开启，Gen2 x1。默认状态日志不能代替运行时读数。上次端点重枚举后丢失 L1SS 的原因仍需单独验证。

- 用户已选平衡模式。满电接线亮屏时 Shell 临时持有 performance，拔线熄屏后首尾 D-Bus 均为 balanced。661 个点的 policy0/3/7 全部为 schedutil，Wi-Fi carrier 全为 1。上次启动 1419.666 秒请求省电模式时三个策略均不支持 powersave，之前刚应用平衡模式。服务仅写 CPU governor，失败仍可报告省电模式。未发现该开关直接写 PCIe 的路径。后续应处理不支持的策略、失败反馈与性能模式退出，另测频率和体验。
- 手机单调时间 138.854–798.857 秒，逐秒采集，电池 19 °C、100%，3967→3957 mAh，折算 54.55 mA。采样均值 54.54 mA / 238.12 mW，中位 47 mA。APSS 87.41%，modem 94.20%，UFS 挂起 96.35%，IPA 99.82%，AOSD/CXSD 仍为零。与上轮相比，重启、端点历史、模式和采样频率都改变了，不能将差值全归于 L1.2 或省电开关。
- 344.856、644.855 秒首次观察到 qmapmux0.0 发包，随后一秒内每轮累计收发各 5 包，占全窗蜂窝接口全部流量。电流在 345.856–354.856 和 645.854–655.857 秒达到 120 mA 以上，峰值 179 和 183 mA。两组附近 modem 驻留约 30% 和 34%。独立跟踪实例未记录 cfg80211/mac80211 扫描事件。去掉 21 个高点后均值 51.08 mA，与全窗差约 3.46 mA，仅表示峰值量级。
- 更正上节推测。两次启动的 qrtr0 MTU 警告都每 30 秒出现。本轮 349 和 649 秒警告晚于电流上升约 3 秒，无法解释 300 秒周期。
- 原始记录在 temp/idle-20261230/results/r219-0168eed6-balanced-{result,scans}.txt，SHA256 依次为 56fd013cd9bc53599e77ae621b204728627eab20433e39bb4259fedaf2f36344 和 f94ca6af0299c8976743d225ce5450e145e0e93091842ff74659455e19879be8。
- **周期来源。** 实机 NetworkManager 生效配置与 [20-marathon-connectivity.conf](../../../packaging/packages/marathon-base-config/20-marathon-connectivity.conf) 相同，每 300 秒做 HTTP 联网检查。接线后 944.833 秒再次观察到蜂窝发包。临时 CONCHECK 日志未给出请求明细，已恢复。下一周期用独立 tracefs 实例仅匹配 NetworkManager 主进程的 TCP 80 SYN_SENT，按源地址区分接口。1244.820592 秒该进程经 qmapmux0.0 发起连接，1244.874–1245.384 秒蜂窝收发各 5 包，与拔线时两轮相位和包数一致。同期也有独立 Wi-Fi 检查。蜂窝联网检查是目前最有证据的触发源。接线跟踪未同时测放电，仍需单变量对照量化收益。
- 后续优先在 Wi-Fi 已验证可用时减少备用蜂窝链路周期探测，保留网络变化、Wi-Fi 断开和门户检测，先验证回切和 IMS。未关闭全局联网检查，未改持久配置。跟踪实例、临时脚本和手机端副本已清理。

## 2026-12-31 00:10 · r219 联网检查与重复探测

同一启动 0168eed6，拔线灭屏、平衡模式，两窗各 321 点，每秒一次。先保持 300 秒，再用 /run 临时配置将全局间隔延长至 900 秒，重载后等 25 秒。结束自动还原。

| 间隔 | 单调时间窗口 s | 平均 mA / mW | 蜂窝收/发包 | Wi-Fi 收/发包 | modem 驻留 | arch_timer 每秒 | L1.2 增量 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 300 s | 1511.460–1831.460 | 71.44 / 311.61 | 8/8 | 309/223 | 90.36% | 150.58 | 3158 |
| 900 s | 1856.637–2176.638 | 81.65 / 355.52 | 25/25 | 60/64 | 80.60% | 151.22 | 2401 |

第一段有商店刷新，第二段有天气定位和重载后的密集收发，不能把差值归因于间隔。电量计两段分别减 0、11 mAh。两段 S1、APSS、AOSD、CXSD 增量均零，DDR 仅 d0 时间增长。首尾 CX on/64，UART 和 PCIe 均持有 64，tag 7 峰值分别为 25000 和 500000 kB/s。接线熄屏另测 5 秒，arch_timer +83，Shell 1623 主动切换 +1，S1 与 APSS 均 +77。下轮用补齐 Shell PID、启动时间和蜂窝字节计数的 meizu20-residency.py 拔线复测，区分 8 ms 周期唤醒和 CX 请求。
原始数据 temp/idle-20261230/results/r219-0168eed6-nm-pair.txt，SHA256 b0fe2de886eb9a409a65669121d4fe743ec5e29b59b17ec006eaa4d8f2277d10。

### 按设备检查

NetworkManager 1.58.0 同时列出托管的 qrtr0 和未托管的 qmapmux0.0，两者 IpInterface 均为 qmapmux0.0。接线时通过临时 [device] 配置和 D-Bus CheckConnectivity 验证。只关 qrtr0 仍有 5/5 包，蜂窝路由 metric 从 700 增至 20700。两者都关闭时该次为 0/0 包，但仍有路由惩罚，不采用。只关未托管的 qmapmux0.0，Wi-Fi 和托管蜂窝 IPv4 连通性均为 FULL，路由保持 600/700。配对手动检查原版收发 12/12 包、1566/860 字节，候选 5/5 包、651/359 字节。仅说明该窗口的接口流量，不代表运营商计费、周期探测的节电幅度或完全停止蜂窝流量。

r219 工作树设备包 r46 仅关闭未托管接口的 check-connectivity。现场测试后配置已撤销。上线前仍需验证日常周期、Wi-Fi 断网回切、门户、漫游、IMS 和移动数据开关。全局保持 300 秒。

## 2026-12-31 · r219 日常灭屏与商店安装

同次启动 0168eed6，#220。接回 USB 后只读回看 UPower history-rate-MEIZU 和显示、systemd 用户服务日志。单调时钟加 1798644506.5 秒换算北京时间，按灭屏区间向内取整，筛选 discharging。采样不等间隔（最长缺口 211 秒），仅列样本算术均值和中位数。

| 北京时间 | 商店任务 | 点数 | 均值 mW | 中位 mW |
| --- | --- | ---: | ---: | ---: |
| 00:24:03–01:38:52 | 安装前，含一次商店刷新 | 124 | 240.4 | 205 |
| 01:49:22–02:11:59 | KOReader 和 Pure Maps | 45 | 575.3 | 527 |
| 02:12:16–02:28:20 | KOReader 和 Pure Maps | 33 | 631.2 | 584 |
| 02:28:32–02:44:57 | Pure Maps | 34 | 625.4 | 598.5 |
| 02:45:09–02:50:35 | 两项结束后 | 10 | 232.8 | 202 |

两任务分别在开机后 8059.91–10795.77、8098.11–11796.23 秒运行，累计 CPU 时间 38.413、76.355 秒。已排除闹钟及两次通知亮屏。最后一次安装结束附近功率回落，不能分离网络、解压、写盘和其他后台活动。接回后系统和 host0 running，ext4 和根端口三类 AER 错误计数均为零。系统挂睡成功、AOSD、CXSD 累计次数仍为零。缺少各段起始快照，不能倒推各窗 S1/APSS 或 Shell 唤醒频率。

本轮 Shell 源码将 MMotion.gate 和启动页脉冲绑定到 Display.screenOn，尚未部署。上表来自原系统。meizu20-residency.py 增加 Shell 和常见包管理进程的 CPU 毫秒数。只对首尾都存在且启动时间相同的进程计算差值，窗口内短任务仍需结合 systemd 日志。下一轮在没有安装任务的情况下拔线灭屏，同步对照主线程主动切换、arch_timer、S1/APSS 和 CX 请求，查 8 ms 周期是否复现。

## 2026-12-31 03:01 · r219 熄屏拔线复现 125 Hz，Hub 删除行误选中

同次启动 0168eed6，手机运行原版 Shell，按电源键熄屏后先接线再拔线。两窗首尾 Wi-Fi carrier=1，policy0 schedutil，蓝牙开启。手机独立取首尾快照，窗口内无 SSH 轮询。按 CLOCK_BOOTTIME 差值折算，含快照开销。

| 条件 | 开机秒 | Shell 1623 主动切换 | arch_timer 每秒 | S1 | APSS | modem | L1.2 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 接线 | 12574.034–12594.135 | 13 | 23.1 | 90.90% | 86.99% | 94.93% | +299 |
| 拔线 | 12630.487–12750.590 | 15012 | 152.2 | 0 | 0 | 72.22% | +941 |

拔线 Shell 进程 CPU 时间 +2120 ms，主线程主动切换约 125 次/秒。蜂窝收发各 11 包，USB 挂起 +120098 ms。两窗 AOSD/CXSD 均零，蓝牙 UART 和 PCIe 主控未挂起。不能从首尾瞬时电流或不变的电量计推算平均功率。接回系统 running，启动 ID 未变，Wi-Fi、蜂窝路由与蓝牙正常，ext4 和 AER 计数为零。
原始记录 temp/idle-20261230/results/r219-0168eed6-hub-pair.txt，SHA256 3b02beb280924e20ff32ee3eb65b3e487f7c2c8ac263714c1c8b3f5cdb3662a6。

MarathonShell 在 USB host 消失时移除常驻通知。MarathonPageView 与 MarathonPeek 各有一份 MarathonHub。ListView 删除行时 index 变为 -1，原判断和未选中的 hub.selected 相等，使 MHubRow 的 MPressHighlight 启动 OpacityAnimator。补上 index >= 0。实机 Qt qmlscene 离屏软件渲染、threaded 模式，双列表、reuseItems、相同 RoleSorter 排序，隐藏窗口后移除 USB 模拟行。保留按压动画，简化主题和时长依赖。旧版触发 2 次高亮，3 秒主线程主动切换 +188，修正后 0 次、+0。直接 ListModel 对照也为 +188 和 +0。离屏约 63 Hz，不能直接当作实机合成器 125 Hz 的修复后数据。

本轮同时暂停普通熄屏时的分钟时钟、通话时长和快捷设置忙碌闪动。保留 Nightshade 和电子纸息屏时钟，唤醒补齐时间。未替换手机 Shell。后续在 r219 对应源码上优先单独验证 Hub 修复，保持接线熄屏后再拔线这个顺序。对照亮屏拔线再熄屏，复核通知消失、触控板选择、S1/APSS 及功耗。采样脚本支持 --usb 接线对照，默认仍要求拔线放电。

## 2026-12-31 03:49 · r221 无线回归和联网静置

26123006 本地 #222，trial，保留 sysb #220。启动菜单写后回读 SHA256 8106d0f120580b07341a070a6fbb99b0a7bdaec931e0d9c8c9c71f3bd5d31e40。9 个早期模块与本地包完全相同，重新注入槽位和校验。未替换 Shell。

三次 BLE 扫描，停钟开关 N/Y/Y，计数 3→3→8→10，结束时主机 wake 与 ack 9/9，控制器 31/31。未测耳机和 GPIO 唤醒。5 GHz、100 TU、DTIM 2，临时跟踪 WMI 参数 3，0/50 两档提交 102/50 ms 均返回 0。两档网关均 5/5。保持 50 和 PS on。未重扫端点。

拔线熄屏 900.1 秒，5 秒采样，61.5 mA / 268.2 mW，电量计下降 16 mAh。APSS 71.4%，cluster idle 75.4%，modem 90.0%，AOSD/CXSD 为零。L1.2 +9433，蓝牙 IBS 无新流量。UART 和 PCIe 主控均未挂起，两端快照 CX 64 和 tag 7 仍在。Shell 主线程主动切换 +185，架构定时器 77.0 次/秒，r219 上轮 20.8 次/秒。UFS 挂起 90.4%，r219 约 96%。样本时长和后台活动不同，需同启动对照。恢复后系统 running，蓝牙、蜂窝、Wi-Fi、指纹服务 active，AER 和 ext4 错误为零。

原始记录 temp/idle-20261230/results/r221-45d9fe2a-wireless.txt，SHA256 30402a7f6e8caa1fcebec9fd40f794cb07621d574bab26858935a69300286aeb。

## 2026-12-31 · r221 的架构定时器中断增量与 QFS4008 供电

在 45d9fe2a 启动的 900 秒样本内，marathon-fp-hal 有 241 次计划重启，约每 3.7 秒一次。fprintd 为 active，HAL 启动几百毫秒后 core 退出。日志中的 RPMB 重复注册 EBUSY 是服务忽略的重试。内核报告 qfs4008-trial 等待 fp rail，平台设备未绑定，GPIO40 未注册。r219 DTB 的 0x6f 是 vreg_bob2，r221 运行树的同一编号变成 endpoint，BOB2 为 0x71。0032 新增两个 pinctrl 引用，0013 的旧覆盖层写死了外部 phandle。指纹供电引用由此失效。

| 接线熄屏 20 秒 | arch_timer IRQ | 中断命中 idle 线程 | 中断命中 QFS 线程 | HAL |
| --- | ---: | ---: | ---: | --- |
| 原始 | 1926 | 1283 | 216 | 循环拉起 |
| 临时停止 | 570 | 347 | 0 | 停止 |
| 按运行树修正引用 | 493 | 356 | 0 | 待命 |

三次 ftrace 无丢失，依次为 46434、12738、11219 条事件。首轮观察到六组 QFS 进程，间隔约 3.75 秒。IRQ 计数包含 CPU 忙时的 tick，不能直接等同深睡唤醒次数。采集期间的 SSH 和日志读取也能产生中断。临时模块查找 BOB2、TLMM 的实时编号，L4B 恢复 1.8 V 后传感器绑定，GPIO40 IRQ 288，HAL armed，控制套接字恢复，NRestarts 回到 0。旧覆盖层移除时出现 regulator.41.bdev 缺少 release 的一次内核警告，临时外部模块也带来 O 标志，不在生产上重复热卸载。

r222 的 0037 直接使用板级 DTS 标签，去除覆盖层。0038 的 CX 实验设备树只切换性能请求的接收域，保留原有互连投票和 DMA。标准版原样保留两路 CX 路径，防止把指纹修复的收益计入无线实验。4 个 DTB 通过 check-meizu20-cx.py，故意写回 0x6f 的错误副本被拒绝。两套源码分别应用 42 和 38 项补丁，撤回最后两项后与 r221 一致。

同次 r221 启动热修复后，再拔线熄屏 300.1 秒，指纹 HAL 重启 0，主线程主动切换 0。Shell 1719 主动切换 37536 次，125.08 次/秒，复现此前的 Hub 删除行异常特征。arch_timer 150.29 次/秒，S1/APSS 均无驻留。电流采样 65.6 mA / 285.7 mW，满电附近电量计仅减少 2 mAh，折算 24 mA，与采样差距过大，不作收益估计。此窗口有独立的 Shell 干扰，不能把它当作修复前后相同负载的比较。原始结果 temp/idle-20261230/results/r221-45d9fe2a-qfs-fixed.txt，SHA256 f5f32a3fedc16feb628f54f4aa5ad5b3e876ae271b85d74c210237f771546545。

## 2026-12-31 04:04 · r222 标准版上机

本地提交 546b55adf，7.4.0 #223，启动 ID 24c70727-d3b9-4985-82c2-d24647594c6d。标准 DTB SHA256 aac5ad61cc00c796d60af573109e06f7cf07192ab8d85c394cb127dc31826ead。recovery_a 发布后回读 SHA256 fee4c935adb6a5bed7e27b718a3c36518a89a4e91b8565d4fb337c30fdb4579c。开机菜单 2 为 sysa r222，0 为 sysb r219，1 为救援 r206。上一事务基线是 trial r221，工具箱事务撤销与从菜单手选 r219 不同。原 sysa 存在升级目录 history-pre-r222-546b55adf。APK 记录未改，9 个早期模块与当前 initramfs 内容相同，重新生成启动槽校验。指纹原生节点成功绑定，GPIO40 IRQ 252，L4B 1.8 V，HAL armed，控制套接字就绪。UART14 和 PCIe0 的性能请求均保持 64，cx_ao 关闭，三份实验 DTB 未安装。未更新 Shell。

## 2026-12-31 · r222 的 Hub 单项复测与 CX 设备树

手机 r615 使用内嵌 QML。按 0c8b0819a 单独构建 ARM64 Qt 资源插件，选中条件为 `index >= 0 && index === hub.selected`。资源内三处 JS 引用改为绝对 qrc 路径，增加完成日志。sysa 的 /usr/bin/marathon-shell-session 给 Shell 增加 `-plugin marathonhubfix`，由 /usr/lib/qt6/plugins/generic/libmarathonhubfix.so 注册 +hubfix 资源。没有替换 Shell 二进制或 APK 包。两个实例各输出一次 HubFix active。只用于当前版本，新版完整 Shell 已含修复时应移除。回退时先核对启动脚本仅多了该参数，恢复 /var/lib/hubfix-r615/marathon-shell-session，再移除插件并重启图形会话。

标准版 24c70727，接线熄屏后拔线，稳定 15 秒再测 120.1 秒。Shell 3382 主线程主动切换 23 次，0.19 次/秒，进程 CPU 80 ms。arch_timer 18.90 次/秒，S1 1509 次，APSS 88.7%，modem 81.9%，USB 挂起 99.9%。此前 r221 热修复样本分别为 125.08 和 150.29 次/秒。两次内核版本和时长不同。AOSD、CXSD 均零。满电附近采样 72.8 mA，317.3 mW，电量计变化为零，不能估算续航。

三次试启动都保留 sysa 的内核、initramfs、模块与启动参数中的系统槽，只改变默认项的 DTB 路径和标题。用空闲目录项暂存 CXCHECK.DTB 和菜单，fsck.fat -n 后分阶段发布。每次启动后立即按原 confirmed.img 恢复并回读校验，r219 和救援入口全程保留。

- UART 单项 cff1cc07，898000.serial 的 64 转到 cx_ao，PCIe GDSC 仍为 64。再次 LE 扫描，主机唤醒及对端 ACK 均增加 2，对端唤醒及主机 ACK 均增加 10，收发投票恢复 N。网关 5/5。
- PCIe 单项 a24eeeec，原 GDSC 保留，genpd:1:1c00000.pcie 在 cx_ao 请求 64，UART 保持普通 CX 64。Wi-Fi 5180 MHz，省电开启，网关两轮 5/5，L1.2 从 295 到 754，AER 计数未见错误。
- 组合 fc2b34bb，熄屏拔线稳定 15 秒后，普通 cx 为 on 0，cx_ao 为 on 64，PCIe GDSC 为 on 0。UART 与 PCIe 的 tag 7 平均/峰值分别为 25000/25000 和 0/500000。普通域性能档位归零仍不足以让 CX 下电，不能据此断定 ICC 是唯一阻塞者。下一步先追踪 RPMh 睡眠投票与 ICC 的来源，保留接收和 DMA 唤醒能力。
- 同样 120.1 秒，Shell 1624 主动切换 26 次，0.22 次/秒，CPU 100 ms，arch_timer 20.14 次/秒，S1 1677 次，APSS 87.6%，USB 挂起 99.9%，AOSD 和 CXSD 仍零。采样 56.4 mA，246.3 mW。modem 驻留 96.2% 对 81.9%，Wi-Fi 收发包合计 50 对 20，两窗电量计均无变化。不能把差值归因于 CX。接回后网关 5/5，LE 扫描收发唤醒与 ACK 匹配，无 AER 计数或指纹 HAL 重启。未覆盖外设主动首包、连续音频和长时稳定性。

## 2026-12-31 · r222 的 RPMh 与 ICC 睡眠请求

在本地重建 r222 标准和 cx-both 设备树，SHA256 分别以 aac5ad61 和 f4eafe14 开头，完整校验与前次相同。组合版启动 fedbb90b，标准版复测 5fd2e595。USB 保留供电，只通过 UDC soft_connect 临时断数据，熄屏，确认 a600000.usb 已 suspended、UDC not attached、USB GDSC off。最终各取约 22 秒的内存采样，充电条件只用于查投票，不比较功率。

1. 指令与缓存分开看。cmd-db 中 cx.lvl 为 0x30000，前三个档位为 0、16、64。drivers/pmdomain/qcom/rpmhpd.c 的 rpmhpd_update_level_mapping 跳过 retention 16，正常域启用时 enable_corner 下限为索引 2。即使组合版 cx on 0、cx_ao on 64，rpmh_write_async 对睡眠、唤醒、活动仍均提交 2。drivers/soc/qcom/rpmh.c 中 is_req_valid 跳过相同睡眠和唤醒值，所以只看 rpmh_send_msg 会漏判。组合版稳定窗 343 次 rpmh_flush 返回均为 0。普通 CX 保持启用，单移性能请求不能解除下限。
2. ICC 的 tag 7 包含睡眠，tag 3 只有活动和唤醒。USB 与 UFS 挂起时只有两条非零睡眠路径。898000.serial 的 qup-core 为 25000/25000。1c00000.pcie 的 pcie-mem 为 0/500000，经过 qnm_pcie、qns_llcc、llcc_mc 到 ebi。按 SM8550 bcm-voter 和 cmd-db 解码，MC0、SH0 睡眠命令 0x600001dc 对应有效位 1、X=0、Y=476。UFS 活跃时另有 0/255591，ufs_phy_gdsc 会把普通 CX 暂时推到 64。快照与命令须按时序对应。
3. 组合版蓝牙开、关两窗内，MC0 与 SH0 各有 24、14 次上述睡眠写入。关闭蓝牙后 UART 挂起，QUP2 睡眠命令 0x40000000 无有效带宽，唤醒值 0x60004001。CXSD、AOSD 仍为零，DDR 低功耗 0xd4、0xd3、0x11 均无增量。蓝牙不是唯一阻塞者。没有在联网 DMA 工作时强撤 PCIe 带宽。
4. 100000.clock-controller 通过 sm8550.dtsi 直接挂在普通 CX，gcc-sm8550.c 启用了 use_rpm。clk_prepare 在首次准备期间取得提供者的运行时引用，最后一次 unprepare 才释放。除 GCC 本身，PCIe0、PCIe PHY、UFS PHY、UFS MEM PHY 四个子域也显示 on 0。UFS 主控 suspended 不代表这些子域都已关闭，软件域状态也不能直接当成硬件电流。不能为释放 CX 而全局改挂 GCC、跳过 enable_corner 或强制关闭工作中的子域。

复测脚本为 scripts/power/meizu20-rpmh.sh。在手机 root 会话中通过 systemd-run 调用 sh 脚本，参数为 /run 下新的目录、预等待和采样秒数。脚本仅跟踪，不代为断 USB 或切换外设。先确认 a/b 两端屏幕、USB 和 UFS 状态。trace 中 vote 是 rpmh_write_async 首条命令，state 0/1/2 依次表示睡眠、唤醒、活动。rpmh_send_msg 表示写入 TCS，不代表硬件已完成下电。采样区间按 tracing_mark_write 的 a/b 切分，必要时回看预等待内最后一组值。clocks 列为名字、prepare 和 enable 次数。脚本退出时移除自己的跟踪实例与动态探针，拒绝把环形缓冲区覆盖后的数据当成完整记录。

标准版补测关闭蓝牙后，扩大缓冲区复跑，12672/12672 条完整。两端 GCC runtime_usage 均为 17，同时有 17 个 gcc_* 时钟 prepare 非零。12 个 PCIe 相关时钟仍启用，另有两个 GPLL 时钟启用。gcc_gpu_gpll0_clk_src、gcc_gpu_memnoc_gfx_clk、gcc_gpu_snoc_dvm_gfx_clk 均为 prepare 1 / enable 0。后两者是 3da0000.iommu 的 bus、iface，arm-smmu.c 的运行时挂起执行 clk_bulk_disable，系统睡眠另行 unprepare。不能把准备引用等同于时钟在跑，也不能据计数相同就认定每项一一对应。下轮先用时钟消费者与 PM 回调核对 GPU SMMU、PCIe 控制器和 PHY 各自保持引用的时机，再评估能否在保留唤醒和 DMA 的条件下安全按需释放。

## 2026-12-31 · PCIe 与 GPU 时钟的生命周期

r222 标准版 #223，启动 ID 5fd2e595，USB 直连，屏幕关闭。只测引用变化，未用接线样本估算电池功耗。原始快照中时钟数字依次为 prepare、enable。clk_summary 仅用于独立核对消费者。正式窗口使用每个时钟的原始计数、clk 跟踪点和 rpm_status。完整记录位于本机 temp/idle-20261230/results/clk-5fd2e595。

### GPU

本地交叉编译 ARM64 EGL/GLES2 离屏负载。Mesa freedreno FD740，512×512 pbuffer，每轮 60 帧交替清屏，每帧读回一个像素校验。三轮 GPU 负载和 Wi-Fi 收发共 871/871 条。三次均看到 arm_smmu_runtime_resume → clk_bulk_enable，挂起时 arm_smmu_runtime_suspend → clk_bulk_disable。对应 3da0000.iommu 从 suspended 0 变为 active 2 再回到 suspended 0。

| GCC 时钟 | 空闲 | 渲染 | 再空闲 |
|---|---|---|---|
| gpu_memnoc_gfx_clk | 1/0 | 2/2 | 1/0 |
| gpu_snoc_dvm_gfx_clk | 1/0 | 1/1 | 1/0 |
| gpu_gpll0_clk_src | 1/0 | 1/1 | 1/0 |

前两路是 SMMU 的 bus 和 iface。MEMNOC 还被 GMU 共用。第三路经 gpu_cc_hub_clk_src 供给 gpu_cc_ahb_clk，后者也是 SMMU 输入。三轮各有一次启用和关闭，无 GCC GPU 时钟的首次 prepare 或最后一次 unprepare。GMU 独占的 PLL1 等时钟有完整释放。与 drivers/iommu/arm/arm-smmu/arm-smmu.c 一致，运行时只 disable，系统睡眠另行 unprepare。三路残余 prepare 会保留 GCC 运行时引用，enable 已归零。即使释放这三路，在线 PCIe 和其他用户仍可持有 GCC。暂不改通用 SMMU 快速路径。若做板级原型，需一起验证系统睡眠与卸载配对、时钟准备锁、映射与失效路径的上下文以及恢复失败回滚。

### Wi-Fi PCIe

网关收发 20/20，L1.2 计数 3784 → 3951，随后静置至 3980。没有 PCIe 时钟转换。独立的空端口对照在 USB 保持连接、蓝牙暂关时完成，跟踪 74/74 条。卸载 ath12k_wifi7 与 ath12k，再移除端点，等 UFS 挂起后使用既有 idle_release。只适用于空端口维护，不作为联网省电策略。

| 阶段 | 非零 GCC PCIe 时钟数 | prepare / enable 合计 | 主控 | tag 7 峰值 |
|---|---:|---|---|---:|
| 联网、驱动卸载后、端点移除后三次快照 | 12 | 14/14 | active | 500000 |
| 空端口主控挂起 | 0 | 0/0 | suspended | 0 |
| 恢复并重扫 | 12 | 14/14 | active | 500000 |

AUX 和 CFG_AHB 均为主控与 QMP PHY 共用。SM8550 对应 ops_1_9_0，主控 qcom_pcie_init_2_7_0 批量启用，qcom_pcie_deinit_2_7_0 批量释放。QMP 还管理 pipe、rchng 和 ref。上电与下电过程分别记录 12 次 GCC prepare、enable 和 12 次 disable、unprepare。主控 RPM_SUSPENDING 到 SUSPENDED 约 9.4 ms，RESUMING 到 ACTIVE 约 433 ms，不含重扫与重新联网。pcie_0_gdsc 进入 off，pcie_0_phy_gdsc 仍为 on 0，1c06000.phy 的 runtime_status 为 unsupported。该 QMP 驱动未启用运行时 PM，phy-core.c 仅在提供者启用时为 PHY 子设备启用。软件域状态不能证明模拟电路实际耗电。

ath12k_pci_pm_ops 只有系统睡眠回调。主控标记 broken_l1ss_resume，CLKREQ# 发起退出时无法保证 PHY/REFCLK 按时恢复。在线不直接关 PIPE/AUX/AXI，也不以 L1.2 事件作为撤电许可。恢复后重新关联 5180 MHz，网关 5/5，蓝牙 LE 扫描与 IBS 唤醒应答正常，启动 ID 不变。

复用脚本 scripts/power/meizu20-clock-trace.sh 在手机以 root 执行，参数为 /run 下的新目录和秒数（1 至 120）。负载另起进程。只采样，不操作驱动、网络或电源策略。12 秒实测 288/288 条，捕获到一对 SMMU 启停栈，首尾时钟一致，私有跟踪实例已清除。

## 2026-12-31 · r222 真实联网待机与无线单项对照

5fd2e595，sysa r222 标准 #223，Hub 插件两实例加载。沿用本地部署的内核和 DTB，APK 数据库仍为 r217。拔线约 100 分钟，七窗共 90 分钟，另留稳定、恢复时间。每 5 秒采样电流和电压，逐点相乘后取平均，1080 点完整，最大间隔 5.04 秒。每点核对 USB、放电与熄屏，窗口首尾和每 120 秒核对无线状态。全程未通过 Wi-Fi 轮询。原始记录和校验和在本机 temp/idle-20261230/results/radio-r222-wf7OrScWX5。

| 条件 | 分钟 | mA | mW | 中位 mW | APSS 驻留 | modem 驻留 | Wi-Fi / 蜂窝包数 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 全开基线 | 30 | 54.33 | 236.89 | 205.48 | 89.74% | 89.43% | 216 / 94 |
| 关蓝牙 | 15 | 52.07 | 226.62 | 204.69 | 89.54% | 91.46% | 122 / 32 |
| 恢复全开 | 5 | 57.28 | 248.80 | 204.52 | 90.08% | 89.93% | 66 / 10 |
| 关 Wi-Fi | 15 | 51.76 | 224.78 | 204.26 | 90.43% | 92.75% | 0 / 34 |
| 恢复全开 | 5 | 54.25 | 235.32 | 204.12 | 89.29% | 90.48% | 66 / 22 |
| 关蜂窝 | 15 | 45.55 | 197.76 | 186.75 | 90.99% | 100.00% | 86 / 0 |
| 恢复全开 | 5 | 52.45 | 227.36 | 203.89 | 90.18% | 93.87% | 27 / 10 |

以全开半小时为参照，关蓝牙、Wi-Fi、蜂窝分别低 10.27、12.11、39.13 mW。取各单项紧邻的前后各 5 分钟全开均值作参照，分别低 11.86、17.28、33.58 mW。基线 5 分钟分段范围 228.18 至 262.2 mW，前段 LTE，后 15 分钟 5G 均值 231.90 mW。关蓝牙时 UART 挂起，关 Wi-Fi 时数据转走蜂窝。关蜂窝时暂冻 cell-keeper，DMS low-power、分组 detached，三个 5 分钟均值 197.7、196.3、199.3 mW，包含蜂窝守护与路由变化的影响。三项差值不可相加，单轮无法区分蓝牙和 Wi-Fi 的小差别。

基线电量计减少 23 mAh，折算 46 mA，最初 5 分钟没有变化。整组首尾 3945 → 3864 mAh，电量 100% → 98%，温度 19 → 16 ℃，不据此推算全天。基线 arch_timer 15.12 次/秒、Shell 1341 主线程 0.19 次/秒，未再现 125 Hz；各窗 CXSD、AOSD 仍为零。接线后 5G 已注册、分组附着且数据路由恢复，cell-keeper 已解冻，Wi-Fi 5180 MHz 网关 5/5，蓝牙 LE 扫描及 IBS 应答正常，指纹 HAL 未重启。未实拨电话或收发短信。

## 2026-12-31 · r222 蜂窝注册与联网检查归因

启动 5fd2e595，保持 5G 优先、Wi-Fi 与蜂窝双在线。上一个拔线半小时基线每 120 秒读一次接入制式，第 600 秒 LTE，第 720 秒 5G，后续采样仍为 5G。窗口内 ModemManager 没有报告丢失注册。基线前 04:39:03 有一次 home → searching 和 attached → detached，约 6.8 秒恢复注册，约 51.9 秒恢复分组附着。未记录当时的实时制式，不能归为 5G 掉线。另两次 disabling 均为测试主动关闭。两条 cs-domain-not-available 日志标记为 LTE。Shell 读取的 SignalQuality 有时 recent=no，不宜直接比较 LTE 与 NR 的百分比。

- cell-keeper.sh 声称正常搜网不干预，实际对 registered 以外的结果都会进入恢复分支。12 月 30 日至 31 日的保留日志中，有 25 条 not-registered-searching 触发低功耗再上线的记录。23 条在 MPSS 启动后 1 秒内，另外两条发生在蜂窝对照恢复期间。04:39 的异常与这些触发时间不符。BusyBox 隔离回放确认正常搜网、空查询和主动低功耗会被误干预。候选差异仅供本地复核，未改安装包或实机。应区分正常搜网与会话确实丢失，并验证长时搜网、无卡、飞行模式和 IMS 恢复。
- 本机路由为 default via … dev qmapmux0.0，守卫的 default dev qmapmux0.0 条件不匹配。不能把蜂窝周期发包直接归给其 45 秒 ping。NetworkManager 全局检查间隔 300 秒。用上轮 qrtr0 的 ip-check 日志时刻加 300 秒整数倍，取预测时刻前后各 20 秒。Wi-Fi 与蜂窝在线的 12 对窗口，均为之后功耗较高，均值 204.1 → 416.4 mW。仅取原始半小时的 6 对，差值乘 20/300 折合约 11.4 mW。属于对齐估计，并非关探测实测收益，不能与单关蜂窝的差值叠加。
- systemd-resolved 将 wlp1s0 和 qmapmux0.0 都列为 DNS 默认路由，IPv4 主路由 metric 600/700 并不能避免并发解析。接线条件下两轮交替查询同一系统联网检查域名，禁用缓存。两次默认查询都在两张网卡发包，蜂窝各发 1 收 1，约 20 秒窗口内基带休眠占比 30.8%、47.1%。限定 Wi-Fi 后均无蜂窝包，休眠 97.2%、97.1%。此处仅度量基带驻留，USB 仍在供电，未全程确认熄屏，不换算整机功率。没有修改默认 DNS、APN、频段或联网检查策略。
- 同次启动接线观察 640 秒，33 次 QMI 采样均为 n41，注册 home、数据 attached。RSRP −100 至 −87 dBm，中位 −95，SNR 7 至 26 dB，中位 19，RSRQ −12 至 −11 dB。未复现持续掉网。net_dev_queue 35/35 条，NetworkManager 在单调时间 7220.952、7520.992、7820.923 秒从 qmapmux0.0 发包，间隔 300.04 和 299.93 秒。首尾两次各收发 5 包，modem 累计休眠计数连续 17、18 秒不增长；中间一次与 systemd-resolved 流量重叠。下一轮宜分别测试 Wi-Fi 可用时的 DNS 默认出口与备用链路检查，保留移动数据回切及门户检查，避免把两项收益重复计算。原始统计、回放结果与未部署的脚本差异保存在 temp/idle-20261230/results/air-r222-63clkpCLkP。
## 2026-12-31 · r222 双卡与联网待机

本地交叉编译 ModemManager 1.25.95，叠加现有 GNSS 补丁和 r7 的 0004。设备包 r46 仅打包移动网络部分。按文件部署到 sysa，未修改 APK 数据库和 sysb。原文件、清单和恢复脚本放在手机 /var/lib/meizu20-mobile-r222-B6prZo，恢复会重新启用旧的断卡守卫。

- 旧版遍历两个 active 槽，最后一个覆盖主槽。即使槽 2 空也会选 2。双卡时 SIM 身份不一致导致 ModemManager 循环销毁对象。qcom-soc 改为读取 Primary GW 的应用索引，按逻辑槽匹配物理槽。没有新增切卡接口。两个 UIM 会话 ready 不能证明双卡双待或两路 IMS。
- rmtfs -s 持有 remoteproc 状态文件并负责启动。qcom,gsi-loader=self 下驱动核心在 probe 成功后才创建 IPA 的 version 属性，ExecStartPre 最多等 5 秒。验证开机 IPA setup 4.482 秒，rmtfs 5.308 秒，基带上电 5.338 秒、运行 6.665 秒。只启动一次。旧守卫改为开机有界检查，在主会话有效且缺副会话时补齐副会话。双卡在位且两个会话均明确为空持续 10 秒，才尝试一次槽 1 初始化，随后重读状态，不再每 45 秒查注册、关卡、重置或探测数据。开机短时 shutting-down 也自行恢复到 online。
- 广电作为主卡时，IMS 为 qmapmux0.0，cbnet 为 qmapmux0.1。重扫可改变两个编号。根据 NM 的 qrtr0.IpInterface 选择数据链路。Wi-Fi FULL 时关闭该链路的默认 DNS 和主动连通性检查。强制 DNS/联网检查前后数据收发各 7 包。关闭 Wi-Fi 后广电路由 metric 700、DNS 可用、连通性 FULL，回到 Wi-Fi 后收发各 20 包，再次检查没有增加。备用路由在主动检查后可降到 metric 20700。未做拔线耗电对照。
- 固件重启默认选槽 1。广电配置的 sim-operator-id=46015 在启动早期未能阻止移动卡用 cbnet 建链。已断开，测试期间关闭通用自动拨号和广电自动拨号。禁止根据 APN 名称或卡槽序号判断计费运营商。只在确认当前 SIM 和网络后做广电数据测试。
- 物理互换后广电在槽 1、移动在槽 2。热插未自动重建会话，首次重启两个会话仍为空，手动初始化后才恢复。补上有界开机初始化后再重启，18 秒两会话仍为空，22.7 秒脚本退出，29 秒两应用 ready，MM 正确列出两个对象，主槽 1，广电 46015 注册 5G。手机上的 cbnet 配置已绑定广电 SIM 标识并恢复自动连接，通用配置保留 autoconnect=false。标识仅在手机上保存。IMS 和 cbnet 分别已连接，未测副卡独立注册、来电、短信或热插自动恢复。
- 最近六次启动中五次出现 QRTR 报错组合。net/qrtr/ns.c 的 announce_servers 在 HELLO 时发送服务列表失败可返回到控制报文处理，0:-2 是节点 0 与控制端口 0xfffffffe，不是 errno。日志未给出具体失败服务或返回值。当前系统和用户 systemd failed 均为 0，boot.log 中没有 failed。另有六次 Adreno a740_sqe.fw 早期加载失败后重试成功。未确认屏幕原文。

## 2026-12-31 · QRTR 启动两条 failed 已定位

r222 #223，广电槽 1。两轮均在 rmtfs 启动前临时启用独立 tracefs 实例。未改内核，临时配置和探针已移除。

- 无报错 4ba2e083。节点 0 在首次通告前已完成本地 HELLO，两轮服务表通告均成功。39.20 秒注册、41.51 秒数据连接完成。
- 有报错 f3081c3d。6.598619 秒节点 0 的 NEW_SERVER 进入时 hello_sent=0、hello_rcvd=1。服务 14（远程文件系统）6.598631 秒返回 -EAGAIN。完成本地 HELLO 后 6.598674 秒同一服务返回 20（字节数），服务 64、49、4096 随后全部发送成功。节点 7 的服务 64 同样在约 3.71 毫秒后成功。用原始 dmesg 和 trace 时间对齐，不按 journal 两条日志间距推算恢复时间。
- net/qrtr/af_qrtr.c 的 qrtr_node_enqueue 在本端 HELLO 完成前拒绝其他消息。qrtr_hello_work 看到对端已发来 HELLO 后向本地再次投递 HELLO。net/qrtr/ns.c 的 announce_servers 和 qrtr_ns_worker 对同一错误分别打印一次。0:-2 是节点和控制端口。
- 报错轮 38.23 秒注册，40.61 秒数据建链，广电 5G、IMS 和 cbnet 承载、Wi-Fi、两个 UIM 均正常。greetd 启动较晚的关键路径为 meizu-sensors-barrier。没有做通话短信或功耗对照。暂不改内核，如出现反复失败、无补发或缺服务再查。

## 2026-12-31 · r47 单卡换卡恢复

当前为移动槽 1，槽 2 空。两个普通蜂窝配置均关闭自动连接，Wi-Fi 为唯一上网默认路由。热插后 UIM 报 present、USIM detected，但 Primary GW 为空。MM 因 GW primary session index unknown 进入 failed/sim-missing。原先只在双卡开机时处理，单卡缺会话被跳过。

本地部署 r47 相关四个文件至 r222 sysa，原件保存在手机 /var/lib/meizu20-sim-r222-th9Jfd。开机和热插都可初始化唯一在位的卡，已存在的主会话不切换。meizu-sim-watch 用 QMI 插拔通知触发有界重查，稳定缺会话 10 秒后尝试一次。仅在 USIM 已 ready、WWAN 开启、MM 仍报 sim-missing 时重探。真实拔插恢复成功，502.71 秒补建主会话，510.93 秒请求重探，543.07 秒移动 5G 注册，用户确认显示恢复。IMS 初次重探未跟上，单独重启 81voltd 后仅 ims 承载连接。最终版将 81voltd 加入同一 try-restart 事务，通过 28 项本地测试，尚未对最终版再次实插或冷启动。未打电话、未发短信，未测待机增量。
