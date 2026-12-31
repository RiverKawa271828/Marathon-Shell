# 魅族 20 五项移植计划

2026-12-30，r215 候选已实现首轮功能，实机待验。用户负责升级。先按[待机记录](IDLE-INVESTIGATION.md)复测同一份 0024。下文验收项均需在实际硬件上确认。

| 项目 | 候选入口与边界 |
| --- | --- |
| 蜂窝 | 设备 r45 在 sleep.target 前记录状态，返回后异步检查。工具箱 r71 展示 QRTR NAS、ModemManager、SIM、注册、IMS 和数据。接口没有提供 IMS 时显示未知。可单独运行 `/usr/lib/meizu20/meizu-cell-health status`。默认仅观察。唤醒后以 root 查看 /run/meizu-cell-health/latest，IMS 由 QMI IMSA 补充。 |
| 可选蜂窝恢复 | 管理员在 `/etc/meizu20/` 创建 `allow-cell-rescan` 才允许重扫，`enable-sim-watch` 控制下次启动的 SIM 事件监听。恢复需原有注册、SIM 在位、无线启用、无通话、QRTR 恢复、开机救援空闲且持续缺失对象。60 秒内限一次。停用时删除标记并停止 meizu-sim-watch.service。 |
| 压感 | 0027 使用 hub 4、地址 0x72、GPIO97 和 BOB1。GPIO89 不申请 IRQ。亮屏时读 `/sys/bus/i2c/drivers/meizu-cs-m68/*-0072/pressure`，等待 160 ms 后取四次采样峰值。确认读数后才在 `/etc/meizu20/mback-threshold` 写入正整数并重启 Shell。60 仅为对照阈值。普通应用底部中央轻触返回、重按回桌面。过短、读失败或滑动沿用原手势。删除阈值并重启 Shell 即停用。 |
| 四摄 | 0025 仅给 ACTIVE 增加 CROP_DEFAULT。Shell r615 按 CCI 路径选择 GN5 主摄、3P9 超广角、5E9 景深，GD2 走前摄。核对缺摄、顺序变化及上次选择。 |
| 增益 | 0026 为 s5kgn5sp 和 s5kgd2sp03 各加只读模块参数 `digital_gain`。默认关闭。一次只给一个模块配置 `digital_gain=1` 并重新加载或重启。保持 1024 为 1×，组写 0x020e 至 0x0214，撤销参数并重启回到模拟路径。 |
| 长睡 | 仅手动执行 `/usr/lib/meizu20/meizu-sleep-probe 30`。只接受已选 s2idle、未占用 RTC，参数依次为 30、90、600、28800 秒。输出位于独立 `/var/tmp/meizu-sleep-*`，核对启动 ID、成功计数、唤醒 IRQ 与电量。只有复现异常才额外指定 `--wfi-only` 做单次对照，核对 restore_errors。 |

## 共同验收与回退

- 独立提交、独立试验，保留来源和许可信息。内核补丁放入 linux-meizu-meizu20，更新包版本和校验和。仅用 GitHub Actions 的 Image 工作流选择 meizu-meizu20。回退内核时同步恢复同一构建的 DTB、内核和模块，保留已确认的启动项及救援入口。
- 用 [现有采样器](../../../scripts/power/meizu20-idle.py) 在非满电、拔线、相近温度、电量、信号和网络业务下交替测原版和候选版。每项至少三对，每窗至少 30 分钟，记录电量差、均值、APSS/AOSD/CXSD、设备挂起率和 IRQ。Doze 与真实 s2idle 分开测，后者只取睡前睡后计数。计量粒度不足或结果分歧就延长复测。
- 先重复原版确定自然波动。候选版不得新增周期唤醒、持续持锁或功能失败。功耗出现可重复上升即回退，结果落在噪声内且无法排除明显回退时保持试验状态。最后合并复测通话、IMS、数据、蓝牙、Wi-Fi、指纹、触控、相机和闹钟。

## 1. 蜂窝唤醒恢复与自检

**适配**　借鉴 [sim-watch](https://github.com/typarcx/meizu-m2381-build/blob/e89103815f2dcb377776f98fa038cedb53ec00a7/source/userdata/modem/sim-watch) 的互斥和冷却机制。保留 cell-mm-rescue 的开机路径、cell-keeper 和 NetworkManager 自动连接。唤醒或换卡事件后有界等待，逐层检查 QRTR、Modem 对象、注册、IMS 和数据状态。工具箱分别报告，不以服务 active 判成功。先只记录。确认原先有卡在线、QRTR 已恢复、对象持续缺失且无通话或初始化冲突后才允许单次重扫，当前不自动重启 ModemManager。状态不明、无卡、飞行模式和手动禁用时不操作，不重启 MPSS。

**验收**　覆盖无卡、热插拔、通话中、正常唤醒与对象丢失，验证来去电、短信、IMS、移动数据开关和 GNSS。正常路径零重启、零常驻轮询，重复信号只触发一次，测恢复耗时与回到空闲的耗电。

**回退**　停用新增事件入口，取消待处理任务，恢复原设备包及工具箱，保留启动救援与用户网络配置。

## 2. M68 压感与 mBack

**适配**　参考 [M68 驱动](https://github.com/typarcx/m2381-linux/blob/7545ff17088adf52cacb5b3707e7daa304afd10d/drivers/input/misc/meizu-cs-m68.c)。先核对原厂板型、供电、IRQ、I²C 地址和现有触屏、指纹资源。验证 32 字节块读、偏移 22 的有符号小端压力。先仅采样，按实测校准阈值、迟滞和抬起判定。功能默认关闭，仅在启用、亮屏、导航区域触摸时短时采样。锁屏、指纹录入和认证优先，不重复注入导航键。

**验收**　轻触、重按、滑动、长按、取消、多点触控和反复灭亮屏均无误触。对照亮屏静止、连续按压和 Doze，灭屏无采样、无额外 IRQ，释放本驱动电源引用且不影响共享电源。

**回退**　先关闭 Shell 手势并取消采样，再撤销驱动和 DT 节点，确认原触控、震动、指纹与导航完整。

## 3. 四摄默认裁剪查询

**适配**　参考 [1e1cb189](https://github.com/typarcx/m2381-linux/commit/1e1cb189)。GN5、GD2、3P9、5E9 逐模式核实有效像素区、裁剪边界与默认矩形，仅在语义一致时复用现有返回值。保留 TRY/ACTIVE、非法 pad 和错误处理，不写传感器寄存器。

**验收**　四摄枚举、切换、预览、拍照及已支持的录像路径与原版对照，检查视场、方向和分辨率。查询不唤醒已挂起传感器，关闭相机后供电和空闲功耗恢复。

**回退**　独立撤销 selection 补丁，不联动增益或调校文件。

## 4. GN5 与 GD2 增益

**适配**　参考 [GN5](https://github.com/typarcx/m2381-linux/commit/7545ff17) 和 [GD2](https://github.com/typarcx/m2381-linux/commit/5d8d7812)。分传感器固定照明、曝光和帧率，先测模拟增益曲线。保留 libcamera 0073/0074 的 1024 对应 1× 语义。仅在确认有效范围后试独立数字增益，核对四通道、组写、掉电重置与 SoftISP，避免双重放大。

**验收**　比较 RAW 均值、噪声、饱和、偏色、自动曝光收敛、帧率及重复开流。相同亮度和帧率下对照预览功耗、温升和停流后的挂起时间。仅变亮不算画质提升。

**回退**　逐传感器关闭试验路径，恢复对应驱动、helper 和调校，断流再开确认 1× 默认值。

## 5. 长时间 s2idle 与唤醒

**适配**　保留日常 Doze 和 meizu20-power.conf 的 s2idle。仅当复现长睡唤醒失败时，才隔离试验 [对方的临时 cpuidle 限制](https://github.com/typarcx/meizu-m2381-build/blob/e89103815f2dcb377776f98fa038cedb53ec00a7/source/userdata/powerkey/powerkey-policy.c)。按状态名称确认含义，逐核保存原值，限单次睡眠，成功、取消、超时和失败均恢复。禁止把禁用深层状态作为默认省电措施。

**验收**　分别测 30 秒、90 秒、10 分钟和过夜，逐步放行。覆盖 RTC、按键、双击、来电及唤醒后的指纹、背光、蓝牙、Wi-Fi、蜂窝。检查启动 ID、挂睡成功计数、唤醒源、电量差及 cpuidle 原值。异常复位立即停止并保留日志。

**回退**　停用试验钩子，恢复本次修改的状态并逐项核对。保留原 s2idle，禁止切到已知会复位的 deep。
