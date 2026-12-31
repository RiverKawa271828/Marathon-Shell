# 魅族 20 移植缺口盘点（立项）

## 首版前的启动服务清理计划（2026-12-31）

暂停发布。实机底包 26123101，已试装 r49 音频配置和 r617 触感修改。用户已确认扬声器、一次 IMS 通话和连续按键。r50、r51 尚未做完整镜像升级验证。已通知 Nura 暂停，等本批完成再同步。

| 顺序 | 处理范围与进度 | 通过条件 |
| --- | --- | --- |
| 1 | 已在测试机停用 devshell，r50 移除单元和预设，增加镜像检查 | 新 SSH 会话正常，TCP 23 无监听，实机已通过。新装与升级后还需复查 |
| 2 | r50 显式依赖 qbootctl-systemd，撤掉重复的槽标记，迁移原厂启用链接 | 新装、升级各确认只有 qbootctl.service 成功一次，日志中的槽与当前槽一致。禁止手工重复写 GPT |
| 3 | r51 移除 SoundWire 解绑和 988000 重绑。WoWLAN 保留 magic-packet，去掉每次开机解除睡眠屏蔽的操作 | 两次启动均无忙错误、异常中断或启动失败。验证触摸、相机、USB、双扬声器和 Wi-Fi 休眠恢复 |
| 4 | 已移除全局探测开关写入和强制绑定，见[实机记录](#geni-r224) | 仅允许板级设备树声明的 7 条总线，禁止探测 880000.i2c。继续验收相机、NFC 实际功能 |
| 5 | r53 已按分组创建事件设置 uclamp，移除开机重试。SSC 已改为事件驱动，登录前等待已移除 | 早建和晚建的会话均读回预期值，桌面首帧、旋转、接近感应与休眠功耗无回退 |
| 6 | 分开核验声卡绑定、UCM 初始化和通话路由。保留校验，定位仍需补绑的驱动依赖 | 两种启动顺序均在校验前读到双路 DSP 源 3，SPK 9599、RCV 8626，状态均为 0。复测听筒、免提与录音 |
| 7 | 启动 1ea55b17 中 cell-mm-rescue 从 21.89 秒运行到 62.10 秒。单独观测 cell-keeper 和 cell-mm-rescue 实际触发原因，逐个验证能否退出。保留热插拔事件监听与联网策略 | 带卡、无卡、热插拔、飞行模式恢复、IMS 通话和短信逐项记录。无数据套餐不发起流量测试 |
| 8 | 检查 GNSS 的 QRTR 等待、辅助数据更新和失败重试 | 冷启动、离线、联网恢复分别验证，缺少辅助数据不得阻塞桌面 |

每轮只试一组改动。本批按用户要求先本地构建上机，全部修完再推送。实机验证前记录当前槽、服务状态和回退点。出现回归即停在该项，恢复该组先前配置，保留调试入口关闭状态。最后用同一候选镜像复验新装与升级，单独确认是否发布。

r50 本地检查包括 `tests/packaging/test-meizu-boot-services.sh` 的迁移与模拟绑定、音频路由测试、功耗规则检查和包校验和。模拟测试不写设备节点，镜像检查须等云构建执行。

<a id="geni-r224"></a>
## GENI 自动探测实机记录（2026-12-31）

- **根因**　旧设备树误将 TFA9875 挂到 I2C8。内核仓库的 `c89f7172afbf` 已移除该节点，实际 CS35L45 在 I2C10。r223 实机设备树已禁用 880000 和 SWR2，但旧黑名单仍阻断全部 GENI 自动加载。脚本关闭全局探测后逐个绑定，可能错过同时出现的 PM8008 子设备和音频组件，还漏掉 990000。没有对危险控制器做通电复现。
- **修改**　内核 r224 内建 GENI，板级 DT 明确禁用 I2C8，驱动在访问寄存器前拒绝旧版魅族 20 DT 中的 880000。基础包 r2 移除 GENI 黑名单。覆盖包 r51 去掉 5 个脚本、6 个单元及启用项。镜像检查核对实际 DTB、内建驱动和退役文件。旧系统共用的 /etc 可能还留黑名单或失效链接，回退验证前不清理共用目录。
- **第一轮**　独立 sysa、本地 #225，启动 e325b154。触摸和振动经用户试用正常。21.61 秒双路 DSP 校验通过，22.62 秒旧声卡服务确认卡已存在并直接退出。旧 SoundWire 服务仍向不存在的驱动写入。
- **第二轮**　同一 sysa，启动 2ca17a76。移除声卡补绑、SoundWire 解绑。系统 running，失败服务 0。七条 GENI 总线均自动绑定，880000 不存在。Goodix、AW8697、NFC、NB7VPQ904M、两个 PM8008 稳压器、四摄、对焦和双功放均有驱动。21.16 秒 DSP 读回 SPK 9599、RCV 8626，双路 DSP_TX1。随后增加输出设备就绪检查，单独重启校验服务通过。
- **边界与回退**　实机使用 26123101 的本地文件覆盖，APK 数据库保持原值。没有整包安装 r51。菜单保留 trial r223 和 rescue r206。设备绑定不代表拍摄、刷卡、通话等场景已验收。压感另行移植，本轮不改驱动。下一轮整镜像仍需验证冷启动、升级和休眠恢复。

## 传感器晚于桌面上线（2026-12-31）

在同一 sysa、本地内核 #225 上对比两次启动。时间来自 `journalctl -b -o short-monotonic`，单位为开机后的秒数。登录会话时间不等同于桌面首帧时间。

| 启动 | 代理 | greetd 会话 |
| --- | --- | --- |
| 2ca17a76，旧流程 | 4.96 秒未找到传感器退出，脚本重新启动后 28.13 秒取得总线名称 | 29.49 秒 |
| c8c6f894，代理 r11 候选 | 5.46 秒开始监听，16.43 秒收到 SSC 上线通知，16.48 秒取得总线名称，无重启 | 5.91 秒 |

FastRPC 节点出现时，传感器进程还在加载注册表。保留 udev 启动的 `meizu-sensorspd` 和设备方向矩阵。移除 `meizu-sensors-ready`、`meizu-sensors-barrier` 及 multi-user 对代理的直接依赖。代理订阅 QRTR 服务 400 的现有实例和新增通知，完成识别后才公布 D-Bus 名称。这样桌面可先登录，再用现有的服务上线监听接入传感器。设备包 r52 需配套代理 r11 主包、systemd 和 udev 子包。

实机 D-Bus 证实桌面进程随后申请光感与加速度计。加速度、光感、接近和指南针属性均可用，用户确认桌面先进入，随后出现旋转图标，横竖屏切换正常。接近感应通话场景和指南针精度未测。代理和单元按文件试装，保留原 APK 数据库和 sysa 专用回退备份。整包升级仍待验收。

独立问题：本次 sensorspd 仍记录 980 次对 temp.json 的拒写。Nura 的历史记录显示仅放开写权限曾触发解码失败和反复重启。本轮未更改写权限、FastRPC 解码器或标定数据。

## 电源策略按设备和分组生效（2026-12-31）

设备包 r53 与工具箱 r72，sysa 本地文件试装，内核 #225，启动 1ea55b17。原脚本在 greetd 后启动，6 次尝试后退出。background.slice 按需创建，旧脚本退出后才创建的分组会漏掉限制。该等待没有阻塞桌面。

| 策略 | 生效方式 | 实机读回 |
| --- | --- | --- |
| 会话与后台 CPU | systemd 263 不识别直接设置 uclamp 的 slice 选项。分组启动时拉起对应的一次性用户服务，写入委托给该用户的 cgroup | 会话下限 15%。开机 48 秒后首次创建后台任务，上限 50%，小核 0–2，权重 30 |
| USB、UFS、IPA | udev 只在正常启动项按设备和原始值匹配，救援项不调整 | USB auto，6 个 UFS 逻辑单元 750 ms，IPA 200 ms 且唤醒保留 |
| 休眠和大页 | systemd-tmpfiles 开机写入，空闲调度器由内核按优先级选择 | s2idle、madvise、menu |
| Wi-Fi | 板载 PHY 注册时运行一次 iw。自检直接读取无线配置 | phy0 在 5.41 秒完成，magic-packet 已启用，自检通过 |

登录会话 5.28 秒启动，双路 DSP 校验和传感器上线正常。系统及用户失败单元为零。未主动休眠，尚未测量长时功耗、休眠恢复或无线固件重注册。未变更启动分区、共用 /etc 或 APK 数据库。整包升级仍待复验。

## 历史待机基线

2026-12-30。蓝牙关闭时，WLAN 主控是采样窗口中唯一观察到的 CX 64 活跃设备请求。AOSD/CXSD 未增长，移除该请求后的收益仍需实测。r213 已因写入 idle_release 静默复位而拒收。r214 单项候选和 r215 综合候选的检查步骤见[待机记录](IDLE-INVESTIGATION.md)。

实测基线（2026-12-30，26122903 / 内核 #213 / 设备 r42 / Shell r614，详见 [IDLE-INVESTIGATION.md](IDLE-INVESTIGATION.md)）：

| 场景 | 功率 | 判断 |
| --- | --- | --- |
| 亮屏待机（42% 背光） | 0.677 W | 正常 |
| 灭屏 Doze | 0.232 W | 本机短窗口基线 |
| 灭屏 AOSD / CXSD | 0 次 / 0 次 | 本次采样内未进入 |

## P0 待机功耗线（进行中）

| # | 事项 | 现状 | 下一步 |
| --- | --- | --- | --- |
| 0.1 | WLAN PCIe 主控 runtime PM 自动化 | r213 拒收。r214/#215 修正 IRQ、寄存器访问时序和恢复路径，r215/#216 实测未复位，但 C 后提前恢复，伴随 AER 和 UFS 错误，未取得 R1 | r216/#217 在 C-start 后非正常复位，无 R1。PMIC 确认 PS_HOLD 硬复位。原厂 UFS QREF 的 L1E 依赖在运行内核缺失，拔线灭屏后三次快照只剩 PCIe 投票。r217/#218 已补 L1E 依赖，等待 UFS 单独验收。暂停 C 和合库，通过隔离检查后再评估：释放后 CX 是否掉 64、AOSD/CXSD 是否首次进入、灭屏功耗降多少。验证成立后做自动化路径：ath12k/MHI 协同（DMA 静止判定、到包唤醒时序、AER/WoW 保留），按 IDLE-INVESTIGATION 的风险协议逐步放行 |
| 0.2 | USB3 QMP combo PHY / GDSC | 待实测：`0023`（aux-bridge runtime PM）+ 设备包 r43 udev 规则（PHY control=auto） | 随镜像验收；另查 `port-1 HS-PHY not in L2` 警告是否绊住 dwc3 挂起 |
| 0.3 | AOSD/CXSD 仍为零时的固件侧 | 尚未观察（本轮只到 CX 层） | 若 0.1 释放后 CX 恢复但 AOSD/CXSD 仍零：RPMh 睡眠请求、RSC busy、solver 模式诊断（IDLE-INVESTIGATION「SoC 和 DDR」节） |
| 0.4 | 蓝牙 UART PM | 未动。BT 开机时 `898000.serial` usage=1 + 时钟常开 = CX 第二持有者（IBS 时钟回调是空实现，GENI/serdev 持引用） | 先验证 RX 专用唤醒 IRQ（GPIO79→PDC 140）可靠收 IBS 唤醒，再做 serdev/串口/HCI 引用平衡；验收含扫描、BLE 唤醒、长音频、并发（IDLE-INVESTIGATION 第 2 节完整协议） |
| 0.5 | DDR 低功耗档 | `ddr_stats` 仅 d0 时间增长 | 与 CX 释放联动复测，预期 d4/d3 随整机深睡进入 |

红线：不得以切断无线、强制移除驱动或禁用深层 cpuidle 作为修复；每步改动需计数与功耗同步改善且唤醒可靠。

## P1 功能线（见 [M2381-PORT-PLAN.md](M2381-PORT-PLAN.md)）

r215 的实现、开关、验收与回退见[五项移植计划](M2381-PORT-PLAN.md)。下列对照项目仅作为外部经验。

1. 蜂窝唤醒恢复与自检（sim-watch 式互斥/冷却；挂睡后 qcom-soc 不回枚举问题已在 r37 记录）。typarcx 侧参考实现补充：`sim-watch.service` 事件驱动（D-Bus StateChanged/Sim 信号）+ `modem-bringup`/`modem-data` 幂等 + 60s 冷却 + flock 防重入 + `sim-recover.timer` 兜底（`WakeSystem=false`，RTC 20s 复测不唤醒）+ 冷启动修复（remoteproc 仅 running 才 stop）——细节完整可抄。
2. M68 压感与 mBack 适配。参考实现 `5d8d7812f`：32 字节突发块读（offset 22 LE s16=压力值），按键状态由压力阈值 60 驱动而非 IRQ GPIO 电平。
3. 四摄按硬件路径选择 + selection 补丁独立撤销；GN5/GD2 增益调校（5E9 景深偏淡待修）。GD2 vendor 四寄存器增益（0x020e/0210/0212/0214）已被 typarcx 验证单调。
4. **长时间 s2idle 与唤醒，外部项目于 2026-12-22 报告的现象**：s2idle 下 CPU 进 `cpuidle/state1`（PSCI power-collapse/cluster 下电）后，SPMI/PMIC 域唤醒事件（RTC 闹钟/pwrkey）无法送达 GIC，40–60s 后硬复位；对策=suspend 前临时 disable 全部 CPU `state1+`（保持 WFI）、resume 恢复原值。真机 RTC 50s/92s `success=2 fail=0` 无复位。已排除项可引用：Gunyah vWdog（`vWdog-CTL=0`）、`/dev/watchdog`。本机尚未复现。长睡只保留手动对照，不默认改 cpuidle 或 IPCC，也不作为 0024 验收前提。
5. 质量项：PipeWire 直连录制 Resource busy（r37 起未复现解决）、H.265 往返尾帧缺失、升级预检异常重启取证（r64 那次 47 秒日志空洞，PS_HOLD 硬复位来源未定）。

typarcx 侧与我们无关或已有等价物的：qbootctl/slot-mark（Mu 引导链不走标准 A/B 重试计数）、SOFT_WATCHDOG+喂狗（我们走 watchdog relax/no-watchdog 路线）、cpufreq-governor oneshot（meizu-power-config 已覆盖）、IPA IMEM（我们已有自己的 IPA 修复）、Goodix 灭屏双击（0019 已含 gt9916 手势）。

## P2 屏下指纹线（另案推进）

26122501 镜像实测四症状未结：OOBE 录入零反应 / Settings 第一枚很难触发但录上 / 第二枚零反应 / 锁屏解锁零反应。诊断计划与先验在 qfs4008-linux 仓交接记录。

## P3 工程债

1. r214 实验分支已包含 r212、r213。r215 候选分支为 `codex/meizu20-handoff-r215`，包含上游至 406d2ae9a 的 9 个提交。实际三方合并有 4 个文件冲突。保留 Meizu 的软件 ISP 拍照拷贝、指纹虚拟驱动和 Qt r102 语言服务器本地重建，整合上游连拍与镜头校正、IMX134、Goodix 修复和亮屏 Wi-Fi 省电。libcamera r28，libfprint r112。
2. `meizu20-port` 保留在 deb46c574。候选分支是其后代。通过验收后先重新取远端并核对祖先关系、工作区改动和文档，再合入。USB3 与 PCIe 要分别验收，实机不通过时继续在实验分支迭代。
3. 工具箱 r71 将各操作的最近阶段原子写入 `/var/lib/meizu20-local-update/last-action.json`，含启动 ID、动作、时间和阶段。命令行 `python3 -IB /usr/libexec/meizu20-update.pyz kernel-upgrade 目录 --dry-run` 只读取 ZIP 目录、成员、大小和空闲空间，不展开根镜像。正式升级仍需完整预检。

## 可借鉴清单（liuqin-fedora，2026-12-30 调研）

调研对象 [liuqin-fedora](https://github.com/psych2090707/liuqin-fedora)（小米平板 6 Pro SM8475 Fedora Remix，同代高通平台）。文本材料已存 `temp/liuqin-study/`（update.py、standby-dt.py、ipcc.patch 等，下会话可复用，用完即删）。

**功耗线（最大收获）**
1. **IPCC 摘 `IRQF_NO_SUSPEND`**：其 SM8550 家族实测"深睡每几分钟自醒"= ADSP 充电固件 BATTMGR_NOTIFICATION→pmic_glink→IPCC 中断（NO_SUSPEND 不被掩蔽）。与我们同款 battmgr/pmic_glink 架构（我们 wakeup_sources 里 `qcom-battmgr-*` 活跃与之一致）。来源 ROCKNIX #3115。归入长睡 s2idle 线（P1.4 / 0.3）：不影响日常 Doze，挂睡验证时一并测。
2. **待机 DT 五修对照（已逐项核对）**：crypto@1dfa000 已 disabled ✓；camcc 无 interconnects ✓；面板轨无 always-on ✓；ABL sink 系 liuqin 专有 N/A；**命中一项：`pmu@24091000`（llcc-bwmon）+ `pmu@240b6400`（cpu-bwmon）无 status 默认启用、`CONFIG_QCOM_ICC_BWMON=m`、挂 ACTIVE_ONLY ICC 投票** → 候选实验（挂睡+Doze 双测，liuqin 实测受益项）。
3. audio-pm 四补丁（WCD tx/rx/va/lpi pm-clock）：通话后挂睡功耗观察项。
4. suspend-log 工具组（early-wake 解码）：长睡逐级放行（30s/90s/10min/过夜）时的诊断装备，可借。
5. 挂睡关无线钩子（radio-off）：与我们"Doze 不关无线"设计相悖，仅作长睡参考，不照搬。

**更新工具线（对照 meizu20-tools 0.2.0）**

| liuqin update.py 机制 | 我们现状 | 结论 |
| --- | --- | --- |
| 非破坏性承诺（GPT/userdata//home 永不碰） | flash 白名单硬编码 + 事务快照回退 241 项 | 已覆盖 |
| bundle manifest + 全量 sha256 | SHA256SUMS 两层校验链 | 已覆盖 |
| boot ↔ kernel_modules 配对校验 | build-meizu20-image.sh 两腿 kernel.release 校验 | 已覆盖 |
| RAM 维护环境 + boot_id 会话 guard | 离线启动 + 启动 ID 核对 | 已覆盖 |
| fallback slot 默认不动 | Mu/boot_b 永不刷 | 已覆盖 |
| **机器可读 JSON 分阶段 report**（check/backup/apply/flash/complete 落盘） | r71 已加最近操作 JSON 和阶段同步 | 待实机验证异常中断后读回 |
| **轻量 --dry-run**（只读检查 + 完整步骤打印） | r71 已加只读目录检查和步骤输出 | 完整校验沿用 check / trial-check |
| 双系统（固定原生触控 Recovery 切 HyperOS/Fedora） | 无 | 远期候选（Flyme↔Marathon 切换），立项不承诺 |
| dnf versionlock 保护补丁包 | apk provides/replaces + audit-image-closure.py | 已覆盖；可加设备端 fork 漂移自检（低优先级） |

## 验收总口径

- 每项改动：功能验收 + 灭屏 120 秒双快照功耗对照 + 唤醒可靠性（RTC/按键/来电/WiFi 推送），三项同时成立才算关闭。
- 恢复与回退：每项独立可撤销，不动无线策略与 Doze 设计。
- 构建：全部走云端 CI（AGENTS.md），本地只做源码编辑与静态检查。
