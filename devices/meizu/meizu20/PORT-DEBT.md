# 魅族 20 移植缺口盘点（立项）

## 2027-01-01 · 单卡 r8 运行时验收

26123101，sysa #225，启动 ID 8e609a32。中国移动 46000 槽 1，槽 2 空。旧 r7 的 cmnet IPv4 和 IMS IPv6 均报 1500，qmapmux 实际 1496，125 秒内 qrtr0 出现 4 次 MTU 设置失败，间隔 30 秒。经用户同意仅在本地交叉编译 r8 守护进程，沿用机内 libmm-glib，未构建 APK 或镜像。新进程 SHA-256 为 67791fe735064fcdacd71ac9f45ab5f1da5858c876b83d8693592efced98041f。通过 /run/systemd/system/ModemManager.service.d/80-r8.conf 将 /run/meizu20-mm-r8/ModemManager 只读绑定到服务内。磁盘原件和 APK 数据库仍是 r7。重启手机即回 r7，勿将当前验收视为持久安装。

00:01:20 新建 cmnet 并激活，父接口 rmnet_ipa0 1500，cmnet qmapmux0.1 IPv4 与 IMS qmapmux0.0 IPv6 均为 1496，两条承载均报告 connected。聚合状态一度保持 registered，未测试 IMS 通话。Wi-Fi metric 600，蜂窝 700。绑定 qmapmux0.1 请求 NetworkManager 默认检查页，HTTP 200，正文 24 字节，接口增加 RX 606、TX 365 字节。至 00:03:26 无 MTU 重试或掉线，ModemManager PID 5112，NRestarts=0。未据此推断待机收益。

槽 1 热插拔复验通过。同一启动，00:13:28 原连接断开，00:14:09 报 sim-missing。插回后 00:14:47 meizu-sim-watch 补建槽 1 主会话，00:14:49 请求一次重探，ModemManager 与 81voltd 自动重启。00:15:21 移动 5G 注册、附着，00:15:23 NetworkManager 激活 cmnet，距重探约 34 秒。槽 2 空。重建后的 qmapmux0.0（IMS IPv6）和 qmapmux0.1（cmnet IPv4）接口及承载均为 1496，父接口仍为 1500。绑定 qmapmux0.1 请求默认检查页，HTTP 200，正文 24 字节，接口增加 RX 606、TX 433 字节。至 00:17:29 约 126 秒无 MTU 重试或断线，PID 6157 未变，系统 running，零失败单元。IMS 仅确认承载连接，未拨号或发短信。保留本次启动的 r8 试装。

## 2027-01-01 · 26123101 到 r64 的跨槽预检与回退演练

设备包 APK 库为 r48，文件已分批试装至 r63，工具箱仍为 r71。r64 的广电 APN 迁移误把 mktemp 文件当作目录，已修复。测试覆盖旧 cbnet 配置、重复执行、0600 权限、保留 cmnet 和清理临时文件。修正后的 APN 段与手机原维护脚本相同。

实机 /etc 已启用 qbootctl.service，待退役服务的旧启用链接与 nm-initrd-generator.sh 均不存在。旧模块覆盖的五项黑名单与当前厂商规则去掉 IPA、PAS 后一致。r73 候选只在 r48 → r64 两份脚本的新旧摘要、其他维护脚本和共享配置均符合条件时沿用原 /etc，不执行镜像脚本。未迁移的配置仍会拦截，需另做迁移和回退，不能扩大放行范围。用实机 96 条非工具箱维护脚本记录只替换设备包两项，配合当前厂商规则与 qbootctl 文件做隔离回放通过。尚未验证新镜像实际脚本集合。

使用 261229 预检保存的 recovery_a 副本和 df197c5 ESP，test_rotation.py 五轮 sysa、sysb、trial、sysa、sysb 通过。第一轮实际在临时普通文件执行 kernel-resume 和 trial-revert，逐字节恢复原始 FAT。另测服务链接安装与撤回、中断清理、取消后复用和缓存校验。未写手机启动区，未验新镜像、自升级或实机跨槽回退。

## 内核与 Shell 清理待办

2027-01-01，内核 r226、Shell r621 源码清理完成，待同批构建和实机验证。

- 0024 正式补丁保留控制器复位互斥和挂起期间的寄存器访问检查。正常链路恢复、全局 IRQ、OPP 刷新、PME 防错和重扫 ASPM 保留。手动断电以及只为断电而存在的 IRQ 屏蔽、配置隔离、恢复代码与 0038 的 CX_AO 分组实验一并移到 [实验目录](experiments/README.md)。手动断电曾导致硬复位。
- 0013 直接提供最终指纹驱动，仅 GPIO40 双边沿通知，GPIO41 保持输入。删除 0020 和中间二进制覆盖层，0037 仅保留静态供电和 GPIO 描述。0035 去掉可写 IBS 开关，保留只读计数和双向空闲 100 ms 后的 TX 门控。0036 固定适用站点的 50 ms 上限，保留命令失败后按原值重试。
- 核验指定 v7.4-r193 源码包和 43 份补丁的 SHA-512，按 APKBUILD 顺序无模糊匹配应用。标准设备树未变。将两项实验补回临时源码后，PCIe 驱动和实验设备树与清理前逐字节相同。功耗检查、驻留采集、蜂窝策略和启动服务测试通过。
- Shell 统一机型判断，保留 PMIC 唤醒区分、指纹释放、双闪光灯晚探测和 SIM/APN 防误拨。交互振动不再支持旧内核的部分效果集，见 [触感说明](HAPTICS.md)。未修改 M68、导航手势和相机驱动调校。
- 下次核对 Wi-Fi 首包与重连、蓝牙唤醒、指纹 HAL 重启次数和实际解锁，逐项验证触感与提示振动。旧槽应运行其配套 Shell 和内核。

## 蜂窝 MTU 修复候选（2026-12-31）

`modemmanager-meizu20` r8 的 0005 补丁在 QMI 发布 IPv4/IPv6 配置前，仅对 rmnet_ipa0 的复用链路取 min(承载 MTU, 1496)。保留更小值和未指定的 0。上限依据当前父接口 1500 减 MAP 头 4 字节，若驱动或父接口改变需复核。未修改用户 APN。已核对上游源包和全部 SHA-512，0002 至 0005 顺序应用通过。待云构建上机后用槽 1 cmnet 新建承载，核对 mmcli 与 qmapmux 均为 1496、数据可用，NetworkManager 连续至少 120 秒无 qrtr0 MTU 重试，复测 SIM 热插拔恢复。

## 首版遗留复查 · 设备包 r64 与工具箱 r73 候选（2026-12-31）

8e609a32 只读复查，系统 running，零失败单元，/etc/systemd/system 未发现悬空链接。以下修复仅在源码及隔离目录验证。未安装新包，未改手机配置。

- **旧工具箱预检。** 用手机 26123101 自带的 r71 planner 在内存里对照设备包依赖。即使模拟要安装的工具箱为 r73，遇到 meizu20-tools>=0.2.0-r72 也拒绝，改用普通依赖后此项通过。r64 保留必装依赖，由 Image 工作流逐包核对工具箱与 APKBUILD 的版本和构建身份。旧工具箱应先更新再检查系统，单独安装设备包不会强制更新旧自检界面。
- **服务启用链接。** r73 允许 usr/lib/systemd/system 下 target.wants 中指向上一层同名已打包服务的链接。原有 APK 摘要验证不变。模拟 systemd-growfs-root.service 启用、回退和非法目标拒绝通过。该修复只覆盖文件差异路径。跨槽更新仍检查维护脚本，对共享 /etc 的迁移与回退不能跳过校验。
- **模块加载策略。** 实机 no-firmware.conf 的提供者为 postmarketos-duranium-initramfs。设备包安装或升级时从其文件派生 rootfs 覆盖，放行 IPA 和 PAS，保留其余规则。仅迁移摘要匹配的旧模板或未修改的自动生成文件，保留本地替换及符号链接。实机文件副本回放后五条有效黑名单不变。单独升级提供者后仍需复核。发布检查增加 rmtfs 配置比对与旧 IPA 等待脚本检查。
- **蜂窝 MTU 待处理。** 同一启动的 cmnet 承载上报 1500，rmnet_ipa0 为 1500，qmapmux0.1 为 1496，使用 MAP 校验和 v5。内核 rmnet_vnd_change_mtu 为 MAP 头预留 4 字节，拒绝 1500。NetworkManager 每 30 秒重试。现有连接来自 /etc 覆盖，不能仅靠修改镜像内的默认 APN 解决。后续验证不超过父接口限制、同时保留运营商更低 MTU 的处理。未更改联网策略，未认定该警告导致周期功耗峰值。

尚待同一候选镜像验证新装、工具箱自升级、跨槽切换、共享 /etc 迁移和回退。固定 FallbackDNS、实验性内核开关与 Shell 兼容分支仍需独立评估。cell-keeper、SIM 热插拔、网络待机及 PAS 加载有实机依据，继续保留。

## 取出副卡后单卡自动恢复（2026-12-31）

8e609a32，26123101、sysa #225，r63 IPA 文件试装。保持槽 1 原卡，取出槽 2 副卡，未重启、未手动切卡或重启服务。下列时间为启动后单调时钟秒数。

| 时间 | 事件 |
| ---: | --- |
| 124.949 | NetworkManager 记录原 qrtr0 设备移除。 |
| 141.004–155.03 | 主会话索引缺失，ModemManager 报 sim-missing。槽 1 在位但应用仅 detected，两路 GW 会话为空。 |
| 160.474 | meizu-sim-watch 的热插拔路径补建槽 1 主 UIM。 |
| 162.633 | SIM 已就绪，旧 modem 仍报缺卡。监听器请求重探，ModemManager 与 81voltd 按策略重启一次。 |
| 194.337–194.872 | 槽 1 重新注册、附着，ModemManager 报 connected。 |
| 196.451 | NetworkManager 确认 qrtr0 激活成功。距设备移除 71.50 秒，含卡托离机时间，距请求重探 33.82 秒。 |

槽 1 应用 ready，槽 2 无 SIM 对象、无副会话。IMS 和 cmnet 均报告承载已连接，qmapmux0.1 已 UP，IPv4 默认路由 metric 700，Wi-Fi 仍优先。监听器持续运行，系统无失败单元。重探期间 SUPL 和辅助数据类型查询超时。NetworkManager 设置 MTU 1500 的警告在拔卡前后均存在，接口读回 1496。本轮仅验收自动恢复，未主动测试蜂窝外网、通话和短信。

## 双卡热插拔与开机对照（2026-12-31）

26123101，sysa #225，r63 IPA 文件试装。未手动切主卡，未主动产生蜂窝测试流量。时间为各次开机后的秒数。UIM 的 ready 指应用就绪，不能推断双卡双待、两路 IMS 注册或副卡通话能力。

**747d3858 单卡开机后热插双卡。** 177.617 秒原连接开始退出。meizu-sim-watch 调用 cell-keeper.sh hotplug，218.478 秒补建槽 1 主会话。219.006 秒 ModemManager 仍报 sim-missing，220.841 秒监听器请求重探，ModemManager 和 81voltd 随后重新启动。226.86 秒采样两路 GW 会话分别指向槽 1、2，应用均 ready。252.282 秒主卡注册并附着，252.721 秒连接，距离请求重探约 31.88 秒。ModemManager 列出两个 SIM 对象，主槽 1，IMS 与 cmnet 承载均报告 connected。系统无失败单元。

**5c43e95a 双卡跳过开机检查。** 4.807 秒条件不满足，cell-keeper 主进程启动时间戳为 0。9.44 秒槽 1 ready、槽 2 detected，副 GW 会话为空。21.092 秒热插拔监听启动。主卡 53.466 秒注册、54.002 秒连接，ModemManager 列出两张 SIM，但 64.45 秒副会话仍不存在。

**8e609a32 同卡位恢复开机检查。** 已校验并撤销试装条件，cell-keeper 在 5.028–9.342 秒运行。8.76 秒副会话仍为空，10.84 秒两路 GW 已分别指向槽 1 和 2，两个应用均 ready。监听器 22.460 秒启动。保留现有开机兜底和独立热插拔监听。按用户决定首版优先单卡，暂停双卡功能扩展，待上游支持变化再复查。本次对照未定位 ModemManager 上游缺陷。

## cell-keeper 开机调用对照（2026-12-31）

**结论：保留有界开机检查与独立热插拔监听。** 当前单卡在一次重启中能自行初始化。此前[双卡互换实测](IDLE-INVESTIGATION.md#L532)中，重启后两个会话仍为空，手动初始化才恢复。加入开机补建后，另一次启动到 18 秒仍为空，29 秒两路应用就绪。meizu-sim-watch 只在收到新插拔通知后处理，无法保证补到开机前已插入且未产生新通知的卡。双卡补副会话成功也可静默退出，不能从没有日志推断从未生效。

- e5830dfa 基线，26123101、sysa #225、r63 IPA 试装。槽 1 单卡。cell-keeper 在 5.137–11.412 秒运行，38.052 秒启动监听。服务为 Type=simple，运行时长不能直接算作可节省的启动时间。
- 747d3858 只给 cell-keeper.service 添加临时启动条件，未修改共享 /etc、脚本或监听服务。4.869 秒条件不满足，主进程启动时间戳为 0。只读采样（时间取查询前的 uptime）显示，6.66 秒 UIM 尚未就绪，9.47 秒两槽均报 absent，12.14 秒槽 1 主会话和应用已 ready。ModemManager 与 meizu-sim-watch 分别在 25.725、25.900 秒启动。56.467 秒注册并附着，57.017 秒连接。两服务未重启，系统无失败单元，确认 qmicli 正在监听槽位事件。
- 已校验手机 `/var/lib/meizu20-keeper-trial-e5830dfa` 中的备份并移除 90-trial.conf。原单元 enabled，未在当前会话补跑，热插拔监听持续 active。
- 本轮未实插拔、换卡、测飞行模式或双卡。保留原有 10 秒稳定观察与单次补建策略。新增模拟测试覆盖主会话在第六次读取时自行就绪，以及开机服务 inactive 时热插拔调用、无卡、读取失败和无线关闭。若将来合并到监听进程，应先订阅再核对初始状态，并验证双卡初始化、切卡后重启和事件并发。

## IPA 前置等待试装（2026-12-31）

26123101，sysa，内核 #225，设备包 r62 文件试装。仅从 rmtfs 的 10-unlimited-retry.conf 移除 ExecStartPre，保留 StartLimitIntervalSec=0、Restart=always 和 RestartSec=1。表中为开机后秒数，rmtfs 取 ExecMainStartTimestampMonotonic，rmnet_ipa0 取 udev USEC_INITIALIZED，不能据此推断数据已连通。

| 启动 | 配置 | IPA 就绪 | rmtfs 主进程 | 基带上电 | 基带运行 | rmnet_ipa0 | DMS | LOC | 注册 | 附着 | 连接 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 3afc5739 | r62 基线 | 3.937 | 4.839 | 4.844 | 6.261 | 6.693 | 7.460 | 21.197 | 43.340 | 43.344 | 43.760 |
| 9c7e2cec | 去等待，重启 | 4.408 | 5.218 | 5.236 | 6.601 | 7.039 | 7.799 | 37.874 | 70.444 | 70.444 | 71.020 |
| e5830dfa | 去等待，断电冷启动 | 4.331 | 5.133 | 5.140 | 6.577 | 7.028 | 7.748 | 37.862 | 59.710 | 59.709 | 60.255 |

9c7e2cec 未见 IPA 握手错误，rmnet_ipa0 为 UP、LOWER_UP，ModemManager 为 home、attached、connected。系统 running，无失败单元，rmtfs 和 ModemManager 均无重启。未主动产生蜂窝测试流量。承载 0 为 IPv6，IPv4 CallFailed 在前五次启动也出现，不能据此判定所有承载失败或已验证端到端联网。

本轮 LOC 比基线晚 16.68 秒。ModemManager 创建 modem 到完成 SUPL 查询由约 6 秒增至约 17 秒，随后辅助数据类型查询仍超时。保留 IPA 等待的 0bef2ac1 同样在约 37.49 秒收到 LOC、58.01 秒 SUPL 超时、69.99 秒连接。GeoClue 本轮在 33.20 秒等待 ModemManager 超时，68 秒因空闲退出。后续 ModemManager 列出 GPS RAW 和 NMEA，XTRA 完成 54/54 块（48292 字节），第 141 秒通过 D-Bus 再次激活 GeoClue，AvailableAccuracyLevel 从 0 变为 8，未请求坐标或验证实际定位。暂不把本轮延迟归因于 IPA，也不据此认定有启动提速。

e5830dfa 冷启动时 IPA 早于 rmtfs 主进程 0.803 秒，未见内核握手错误。rmnet_ipa0 为 UP、LOWER_UP，蜂窝 home、attached、connected，承载 0 为 IPv6，仍有 IPv4 CallFailed。系统 running，无失败单元，rmtfs 和 ModemManager 均未重启。LOC 等待 34.089 秒，GeoClue 在 32.766 秒等待 ModemManager 超时，空闲退出后于 68.77 秒通过 D-Bus 再次激活，可用精度级别由 0 变为 8。辅助数据类型查询超时，独立 XTRA 任务在 96.34 秒完成 54/54 块（48292 字节）。未验证真实定位、通话或蜂窝端到端流量。

r63 源码移除 meizu-wait-ipa 和安装项，rmtfs 覆盖文件与实机 SHA256 一致。启动回归测试约束无限重试配置及旧脚本退役。82 项源码 SHA512 校验通过，含由设备清单派生的配置。两次试装均未覆盖 IPA 慢于 rmtfs 的情形，若后续出现握手失败、接口缺失或通信回归，优先回退并复查探测顺序。

回退目录 `/var/lib/meizu20-ipa-trial-3afc5739`。仅在本版本 sysa 上以 root 进入目录，执行 `sha256sum -c SHA256SUMS` 和 `sh restore`，再重启。脚本仅在当前配置与 trial.conf 一致时覆盖。试装手机仍有未调用的原脚本，未更新 APK 数据库。此回退步骤不适用于已删脚本的完整 r63 安装。

## IPA 与 SIM 启动复查

2026-12-31，启动 3afc5739 收尾时只读检查。保留的 55 次启动中，31 次同时具备内核 IPA setup completed 和 systemd Starting Qualcomm remotefs 的单调时钟时间戳，均为 IPA 早 0.670–0.849 秒。其余 24 次缺少至少一个时间戳，未纳入结论。未见等待超时提示。rmtfs 的 ExecStartPre 在这些样本中很可能直接返回，不计为已节省 5 秒。

1. 下一次仅移除试装版本的 ExecStartPre，保留 rmtfs 的启动和重试设置，备份并对照重启与断电冷启动。记录 IPA setup、modem 上电、rmnet_ipa0、QRTR LOC、注册和附着时序。出现 IPA 握手错误、接口缺失或通信回归即回退。若慢探测仍需保护，再考虑按设备事件处理。
2. 最近 11 次均有 cell-keeper 退出记录并完成蜂窝注册，未见开机主 UIM 补建日志。静默退出不能证明所有卡型都能自行初始化，尤其双卡分支成功时也可无日志。r54 已验证热插拔需要补建会话。先保留 meizu-sim-watch 与热插拔入口，独立测试带卡、无卡、双卡和飞行模式恢复后再决定是否撤掉开机调用。
3. 暂不移除 PAS、IPA 黑名单例外、DMA heap、网络待机与看门狗策略。r58 后复查表是当时快照，失效链接、重复槽标记、GNSS 源码整合、声卡和 DSP 等待已按后文推进。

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

## 蜂窝启动救援 r54（文件试装通过）

启动 1ea55b17 中，ModemManager 在 25.86 秒创建对象，52.00 秒完成初始化，53.42 秒注册，53.43 秒分组附着。附近有两条 GNSS 辅助数据查询超时。救援脚本于 62.09 秒看到 connected 后退出，期间未重启 ModemManager。保留日志里的 47 条救援记录均未记录重启。

r54 取消 `cell-mm-rescue` 的开机启动。安装与升级钩子只清理指向旧包单元的链接，移除会在开机时重建链接的 tmpfiles 规则。手动救援继续使用 `systemctl start cell-mm-rescue.service`。本候选只验证这一项。

验收时检查挂载的系统版本及两个旧 target 链接，记录 ModemManager 启动至对象枚举、注册、附着、IMS 就绪的时间。分别覆盖带卡冷启动、无卡启动、SIM 热插拔、飞行模式恢复、通话及短信。遇到 modem failed 且无法自行恢复时，先保留状态和日志，再用手动救援对照。联网待机和 UIM 初始化分开验收。

### r54 实机验收

2026-12-31，镜像 26123101，内核 #225，sysa。仅试装 r54 的服务单元与预设，移除旧 tmpfiles 规则和 graphical.target 启用链接。未更新 APK 数据库。启动前的文件、校验和与恢复脚本保存在手机 `/var/lib/meizu20-r54-cellular-trial-1ea55b17`，上传用的临时文件已移除。

| 检查 | 结果 |
| --- | --- |
| 重启 | 新启动 ID 60106d61。25.86 秒创建 modem，43.33 秒自行注册并附着，43.75 秒数据连接就绪，ModemManager 无重启。用户选择先验收重启，本轮未单独确认完全断电冷启动。 |
| SIM 热插拔 | 拔卡后旧 modem 退出。插回后 meizu-sim-watch 初始化槽 1 UIM，识别旧 sim-missing 并请求 ModemManager 重探，129.29 秒重新注册，129.74 秒数据恢复。 |
| 飞行模式 | 开启后基带进入 low，数据 detached。关闭后约 1.21 秒重新注册并附着，约 1.57 秒数据连接恢复。 |
| 通话 | 用户确认双向语音正常。日志记录呼出接通、听筒和免提切换及正常挂断。 |
| 短信 | 用户确认普通短信发送和接收均正常。 |

验收结束时蜂窝 connected、home、attached。旧救援单元为 static/inactive，本次启动的执行时间戳仍为零。GNSS r55 未上机。整包升级与全新安装仍需复验。

### 蜂窝冷启动与 r57 救援退役

2026-12-31。保留 SIM，拔除外部供电，关机后再开机。上一启动日志到达 System Power Off，新启动 ID 为 3a1a26d6，仍为 26123101、内核 #225、sysa。26.60 秒创建调制解调器，44.42 秒自主注册并附着，44.87 秒连上数据并出现蜂窝默认路由。ModemManager 无重启，旧救援执行时间戳为零。

r57 从设备包移除旧救援服务、脚本和预设项，升级迁移继续清理旧启用链接。蜂窝自检移除对旧单元状态的查询，保留 SIM、注册、无线开关、QMI UIM、语音空闲及调制解调器缺失检查。发布镜像检查拒绝旧单元、脚本及会重建链接的 tmpfiles 规则。

同一冷启动会话中，r57 按文件试装。systemd 回报旧单元 not-found，旧脚本和旧 tmpfiles 规则均不在系统路径。新蜂窝自检返回 modem present、SIM present、registration home、data true。GNSS r56 的二进制、服务校验值不变，且冷启动后的 XTRA 定时任务确认了 54 块。回退资料保留在手机 `/var/lib/meizu20-cell-r57-trial-3a1a26d6`。未构建正式镜像。

## 网络待机对照（2026-12-31）

镜像 26123101、内核 #225、sysa、启动 3a1a26d6，NetworkManager 1.58.0。保留同一 Wi‑Fi、SIM 和已连接的蜂窝承载。两组各一次，计时从请求切换 Wi‑Fi 起算。DNS 使用禁用缓存的 IPv4 查询，记录实际答复所用链路。

| 配置 | 断开 Wi‑Fi 到蜂窝默认路由 | 蜂窝 DNS 默认路由 | Wi‑Fi 重连并恢复 DNS |
| --- | --- | --- | --- |
| 运行 meizu-net-standby | 0.33 秒 | 0.34 秒，查询走 qmapmux0.1 | 3.34 秒，查询走 wlp1s0 |
| 停止 meizu-net-standby，仅用 NetworkManager 与 systemd-resolved | 0.30 秒 | 0.32 秒，查询走 qmapmux0.1 | 3.03 秒，查询走 wlp1s0；蜂窝仍是 DNS 默认路由之一 |

首次原地址的纯原生门户对照没有命中重定向，复测改用同一局域网的 HTTP 302 夹具。停掉脚本后，NetworkManager 将 Wi‑Fi IPv4 标记为 PORTAL，蜂窝仍为 FULL，并将路由度量从 Wi‑Fi 600、蜂窝 700 改为 Wi‑Fi 20600、蜂窝 700。恢复原检测地址后 Wi‑Fi 回到 FULL，DNS 答复走 Wi‑Fi。脚本运行时也检测到了门户，并撤销蜂窝探测和 DNS 限制。未测试真实热点登录。

门户期间全局 Connectivity 仍是 FULL。Shell 当前用全局值触发登录提示，可能漏掉蜂窝在线时的 Wi‑Fi 门户，应单独验证按 Wi‑Fi 设备状态提示。掉线回切、DNS 恢复和门户判定可交给 NetworkManager 与 systemd-resolved。脚本的独立价值是只在 Wi‑Fi 已验证可用时减少备用蜂窝探测和 DNS 查询。原生对照在 Wi‑Fi 恢复后仍将蜂窝列为 DNS 默认路由之一，本轮未量化后台流量及功耗，保留脚本。

已恢复 Wi‑Fi、原连通性检测地址和待机服务，清除临时门户配置。蜂窝自检、GNSS 助手和服务校验一致。未构建正式镜像。

### 待机策略与门户进度

保留 `meizu-net-standby`。原生回切与门户识别已通过。此前两次蜂窝联网探测后，基带休眠计数分别停了 17、18 秒。禁用 DNS 缓存的两次默认查询均在蜂窝链路收发各一包，限定 Wi-Fi 后均为零。详见[待机记录](IDLE-INVESTIGATION.md)。本次只读核验时 Wi-Fi 是 DNS 默认出口，蜂窝有 DNS 服务器且默认出口关闭，运行时配置仅暂停 qrtr0 和相应数据接口的联网探测。尚缺同条件拔线灭屏功耗对照，不能据此给出整机节电幅度。

Shell 门户单独挂起。r618 已观察到蜂窝 FULL 时出现提示，直接打开测试登录页并登录后自动撤回。通知点击和探测域名选路修复在独立分支 `codex/meizu20-wifi-portal`，r620 待完整复测。实机已恢复原 Shell。

## r58 · 交回系统组件的启动配置（四项文件试装通过）

| 退役项 | 接管方式与证据 |
| --- | --- |
| `meizu-quiet.service` | systemd-sysctl 读取 `60-meizu20-console.conf`，保留实机的 `kernel.printk = 1 4 1 7` |
| `meizu-grow-rootfs.service` | 通过 multi-user.target 拉起 systemd 自带的 `systemd-growfs-root.service`。实机挂载的 ext4 根和 userdata 均指向 sda22。移除手工计算 4096 字节块数的逻辑 |
| `meizu20-uinput.conf` | 实机 BlueZ 的 `modules-load.d/bluez.conf` 已加载 uinput、uhid。保留设备访问权限规则 |
| `/etc/systemd/system-generators/nm-initrd-generator.sh` | 在实机临时目录运行 NetworkManager 自带生成器，正常返回并只屏蔽三项 initrd 服务。移除旧的空脚本覆盖 |

升级钩子只移除指向原厂单元的旧启用链接。新装和升级仍须确认实际扩容、重复启动、控制台级别、输入设备及联网。升级后检查共享 /etc 是否残留覆盖文件。

### r58 试装前基线（2026-12-31，未切换）

sysa #225，启动 3a1a26d6。四份旧文件的 SHA-256 与仓库旧版逐一相符。根是 /dev/sda22 的 ext4，userdata 指向同一分区，ext4 错误计数为 0。systemd-growfs-root.service 通过 systemd-analyze verify，尚未启动。控制台读回 1 4 1 7。BlueZ 声明 uinput、uhid，普通用户打开 /dev/uinput 取得协议版本 5。原生 NetworkManager 生成器在临时目录仅屏蔽三个 initrd 单元，Wi-Fi 网关 2/2。上述均为旧配置下的结果。

/usr 取自 sysa，旧生成器位于共享 /etc。包安装和升级钩子按旧版摘要清理空脚本，保留自定义内容和符号链接。单独切换 /usr 时仍要核查共享目录。试装后需重启核查四项，若文件系统已占满分区，只能验证无需扩容时的行为，实际增长另用小文件系统验证。

### r58 重启实测与回退

2026-12-31，26123101，sysa #225，启动 3a1a26d6 → 5c4be585。按文件试装，未更新 APK 数据库。重启后系统 running，失败单元 0。四个旧文件和两个旧启用链接均已退出。回退资料在手机 `/var/lib/meizu20-r58-3a1a26d6`，含 README、before.tar、restore 和 SHA256SUMS。只适用于本次 sysa 配置，替换系统版本后勿直接覆盖共享 /etc。脚本恢复配置，不缩小文件系统。

| 项目 | 本次验证 |
| --- | --- |
| 控制台 | systemd-sysctl 成功，启动后及联网后均读回 1 4 1 7。 |
| ext4 | 试装前按超级块和块设备容量核对，已占满分区。原生服务试装时及重启后均成功，根仍是 /dev/sda22，日志 463.6G，ext4 错误 0。另在手机独立挂载命名空间用临时 loop 验证同一 systemd-growfs，4096 字节块数 16384 → 32768 → 32768，数据标记两次均正确。已卸载并清理。 |
| 输入 | systemd-modules-load 正常，BlueZ 列出 uinput 和 uhid，两模块在运行。普通 user 可写打开 /dev/uinput，UI_GET_VERSION 返回 5，未注入输入事件。 |
| 网络 | /run/systemd/generator 中只有三项 NetworkManager 的 initrd 服务指向 /dev/null。主服务正常，USB SSH 恢复，wlp1s0 获得 DHCP 默认路由，网关 3/3。没有断开 Wi-Fi 做蜂窝流量测试。 |

双路 DSP 读回 9599 / 8626，DACPCM=DSP_TX1。GNSS 定时任务完成 54/54 块，48544 字节。未做全新安装、整包升级、长时间睡眠和功耗对照。

## r62 · GNSS 等待时间分解（2026-12-31）

26123101，sysa #225。时间均为启动后单调时钟秒数。基带运行取 remoteproc 日志，配置读取取 tqftpserv 打开 mbn_hw.dig，LOC 取节点 0 的 QRTR 服务 16 通知，蜂窝注册取 ModemManager 的 home。等待时长取 systemd 单元进程起止时间或此前记录。

| 启动 | 场景 | 基带运行 | 配置读取 | LOC | 等待时长 | 蜂窝注册 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 7b7f7558 | r59 | 6.55 | 17.04 | 22.17 | 18.61 | 54.58 |
| 788aba4f | r60 | 6.74 | 17.15 | 37.01 | 33.12 | 69.55 |
| 0bef2ac1 | r61 | 6.20 | 16.64 | 37.49 | 34.13 | 69.49 |
| 0a34dabc | r61 室内原位，原样重启 | 6.41 | 16.82 | 23.36 | 19.79 | 45.43 |
| db9889da | r61 室内，重启前 GPS RAW 36 秒未取得新坐标 | 6.24 | 16.69 | 26.29 | 23.01 | 47.59 |
| 53a1c756 | r61 窗边，重启前取得新定位 | 6.68 | 17.11 | 32.30 | 28.50 | 54.32 |
| 3afc5739 | r62 窗边，重启前取得新定位 | 6.26 | 16.73 | 21.20 | 17.83 | 43.34 |

7b7f7558 到 0bef2ac1 的基带运行与配置读取均略早，配置读取到 LOC 从 5.13 秒增至 20.84 秒。四次对照另用独立 QRTR 套接字订阅所有服务，LOC 分别在 23.355、26.275、32.294、21.180 秒出现，与等待服务日志相差均小于 20 毫秒。延迟发生在基带对外发布 LOC 前。原版室内同位置可恢复，窗边已定位后也会慢。无法据此确定固件内部原因，也不能将单次变快归功于 r62。历史慢启动没有独立监听器数据。

原版在 Python 进程启动时就开始消耗 35 秒预算，包含了基带尚不可用的时间。r62 先订阅 LOC，再订阅节点 0 的设备管理服务 DMS。若 LOC 先到则立即退出。只按首次 DMS 通知补偿启动耗时，最多补偿 10 秒。缺少 DMS 仍等 35 秒，上限 45 秒，systemd 保护限时 50 秒。只修复早期启动挤占等待预算的风险，不改变基带，也不能保证所有慢启动都能拿到 LOC。

3afc5739 在 7.460 秒收到 DMS，距订阅 4.007 秒。13.720 秒后收到 LOC。ModemManager 21.25 秒启动，43.76 秒连接，未重启。窗边约 9 秒读到新的 GPS UTC 与有效经纬度，未记录坐标。SUPL 返回 SessionOwnership，辅助数据类型查询仍超时，两者都在 LOC 之后。XTRA 定时任务另行完成 54/54 块注入，48292 字节。手机上使用已安装脚本与模拟时钟单独回放 5 组事件，验证第 4 秒 DMS、第 37 秒 LOC 仍成功，重复 DMS 不续期，缺失和极晚 DMS 分别在 35、45 秒退出。未人为阻断真实基带。回退目录 /var/lib/meizu20-gnss-r62-53a1c756，含 before.tar、README、restore 和 SHA256SUMS，仅在同版本 sysa 使用。后续若要定位固件内部等待，需要能与 QRTR 时间对齐的基带 GNSS 初始化日志。

## r61 · DSP 分区按设备事件挂载（2026-12-31）

单独替换 meizu-dsp-mount.sh 和同名单元，保持 r60 声卡触发方式。先用新脚本核对已经挂载的分区，再重启验证从未挂载状态启动。udevadm wait 等待 boot_a、boot_b 链接就绪，读取 GPT 槽后仅等待指定 DSP 标签。每组最长 10 秒。无可识别槽位、指定设备缺失、已有挂载来源错误或可写时退出失败，不因节点迟到切换到 b。移除跳过已有 adsp 目录的条件，统一核对挂载来源、ext4、只读和 adsp 子目录。脚本不写 GPT。

788aba4f → 0bef2ac1，26123101，sysa #225。内核命令行仍缺 slot_suffix，qbootctl 选出 GPT b，与原生槽标记一致。4.670 秒开始，4.722 秒验证 dsp_b 对应 /dev/sde41，4.730 秒完成。挂载为 ext4 ro，adsp 目录可见。声卡校验 4.969 秒启动，14.194 秒通过，两路 9599 / 8626，DACPCM=DSP_TX1。内置扬声器输出、meizu-sensorspd、iio-sensor-proxy、meizu-call-audio 正常，系统 running，系统和用户均无失败单元。没有切换物理槽、卸载在线 DSP 或刻意制造设备故障。A/B 选择、重复执行、错误来源、可写挂载及缺失事件均在模拟测试中覆盖。

两次重启后 XTRA 均确认 54/54 块，48544 字节。0bef2ac1 等待 LOC 34.13 秒，距当前 35 秒上限不足 1 秒。69.49 秒注册、69.99 秒连接，GPS 和 AGPS 能力齐全，ModemManager 无重启。未复测窗边实际定位。

手机回退目录 /var/lib/meizu20-dsp-r61-788aba4f，含 before.tar、README、restore 和 SHA256SUMS。只适用于同版本 sysa，回退两项时先恢复 r61，再恢复 r60，重启后核对声卡与 DSP。试装未更新 APK 数据库。

## r60 · 内置声卡触发校验（2026-12-31）

试装仅切换声卡校验，DSP 挂载仍为旧版。7b7f7558 → 788aba4f，26123101，sysa #225。移除 multi-user.target 的旧启用链接和预设，由内置 MEIZU20 的 controlC* 设备添加事件触发静态服务。去掉原来最多 150 次、每次 3 秒的声卡目录检查。保留 PipeWire 输出就绪重试、通话保护与有源校验。手机回退目录 /var/lib/meizu20-audio-r60-7b7f7558，使用同版本 sysa 的 restore，恢复后重启。

实机静态服务于 5.50 秒启动，14.72 秒校验成功，SPK 9599、RCV 8626，DACPCM=DSP_TX1，无失败标记。用户会话列出内置 HiFi Speaker，系统 running，失败单元 0。udevadm verify 和本地模拟校验通过。本轮为静音读回，未做听感和通话测试。此次 QRTR LOC 等待 33.116 秒，接近 35 秒上限，最终 GPS 能力和蜂窝注册正常。慢启动边界仍需留意。

## GNSS r56 整合到 r59

从 meizu20-gnss-xtra 工作树逐字节引入 meizu-gnss-xtra.c、meizu-gnss-xtra.service 和对应 SHA-512，保留 r59 的 QRTR 事件等待与其余设备包改动。82 项源文件校验及 3 项 QRTR 测试通过。7b7f7558 上 XTRA 单元、QRTR 助手和单元与源码一致，XTRA 助手为此前 r56 试装的二进制（SHA-256 f95512aaa24b45c34cd42f47c58364f39c911c3c08dfc46482e55074e0849870）。本轮没有重编译。开机定时任务确认 54/54 块，48544 字节。后续用完整镜像复验打包和安装。

## r59 · GNSS 启动顺序对照（2026-12-31）

同一部魅族 20，26123101，sysa #225。以下为启动后秒数，每组一次重启。蜂窝注册取 ModemManager 的 home，连接取 connected。未使用蜂窝流量测速。

| 启动 ID | LOC 策略 | ModemManager 开始 | 创建 modem | 注册 | 连接 | 定位能力 |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| 2f059a49 | 原轮询 | 21.78 | 25.84 | 53.45 | 53.94 | 基站、GPS、AGPS |
| 0e871df1 | 去掉等待 | 5.50 | 11.38 | 73.46 | 74.00 | 仅基站 |
| 7b7f7558 | QRTR 通知 | 22.20 | 26.30 | 54.58 | 55.13 | 基站、GPS、AGPS |

撤掉等待后，22 秒时 QRTR 尚无 LOC，26.67 秒已经可见，但进程没有补出 GPS 能力。modem 创建至初始化完成用了约 60.6 秒，与设备 ModemManager 补丁的 12 次、每次 5 秒能力重试相符。直接撤掉等待的方案已拒收。后续若要提前蜂窝注册，应先让 ModemManager 在 LOC 晚到时分配客户端并刷新能力，避免把重试留在蜂窝初始化路径上。

r59 用一个 AF_QIPCRTR 套接字订阅服务 16，要求本地控制端口发出节点 0 的有效 NEW_SERVER。空列表结束包继续等待。以单调时钟限制 35 秒，systemd 上限 40 秒，超时或套接字出错放行蜂窝，慢启动超过该窗口仍有丢失 GPS 能力的风险。原脚本最多轮询 90 次。单元测试覆盖无关包、迟到、超时。未做无 LOC 的实机故障注入。

7b7f7558 于 22.170 秒收到通知，等待单元耗时 18.613 秒，CPU 时间约 34 毫秒。当前收益是取消周期轮询，没有测得启动加速。SUPL 和辅助数据类型查询仍分别在 43.01 和 53.01 秒报超时。定时 XTRA 成功注入 54/54 块，48544 字节。该二进制为此前 r56 试装。

**窗边卫星定位通过。** 启动 7b7f7558 前两轮约 72 秒和 90 秒未取得新定位。2026-12-31 移至窗边后，用户确认出现定位。只读检查正在运行的 GPS RAW 和 NMEA 会话，ModemManager 的 GPS RAW 在北京时间 22:22:44、22:22:46 均返回有效经纬度，UTC 持续更新。未保存坐标，未改变该会话。没有测量冷启动首次定位耗时、定位精度或弱信号稳定性。未实测 IMS 通话及短信。

旧配置备份在手机 /var/lib/meizu20-gnss-nowait-2f059a49。回退仅限同版本 sysa。先核验 SHA256SUMS 以及新助手和单元的摘要，移走本次新增助手和替换单元、对应启用链接后再运行该目录的 restore（使用 tar -k，拒绝覆盖），重启复核。不要手动重启正在通话的 ModemManager。

## 2026-12-31 · 共享目录清理与单次槽标记验收

26123101，sysa #225，5c4be585 → 2f059a49。逐个核对下表所列 11 条旧链接的路径、目标和悬空状态。旧 qbootctl-meizu.service 的 SHA-256 与 f25c8215d 前的原版一致。备份后移除这 11 条、旧槽标记链接和旧单元文件，保留原生 qbootctl.service 及启用链接。手机 /var/lib/meizu20-links-5c4be585 含 before.tar、README、restore 和 SHA256SUMS，涉及共享 /etc，只适用于本次版本。

重启后 /etc/systemd/system/*wants 中悬空链接为 0，旧服务 not-found，multi-user.target 仅拉入原生服务。之前进程 732 和 734 各执行一次，现只有 720，退出码 0。内核命令行缺 slot_suffix，qbootctl 仍回退到 GPT _b，报告已成功。Mu sysa 与 GPT 槽分开记录，未手动执行标记命令。系统 running，失败单元 0。普通包迁移测试已覆盖全部 11 条及两个标记同时启用的情形。尚未验证跨槽升级和回退。

## 2026-12-31 · r58 后的遗留项复查

范围为 5c4be585 的启动日志、启用链接、模块、实际配置，以及 meizu20-port 的设备包、升级器、内核补丁清单、设备专用依赖和 Shell。以下按处理次序排列。以下为 5c4be585 的盘点快照，后续实测见上方记录。

### 先处理部署差异

1. **共享 /etc 的 11 条悬空链接**。graphical.target 下有 meizu-power-config、meizu-sensors-barrier，sysinit.target 下有 meizu-noswr，multi-user.target 下有 meizu-amps、meizu-bind-nfc-haptics、meizu-memsleep、meizu-retimer、meizu-sensors-ready、meizu-sndcard-bind、meizu-touch、meizu-wowlan。包钩子已有对应名单。回退槽可能还依赖它们，应在升级事务中记录和恢复原目标，只迁移原厂链接，保留本机自定义项。
2. **重复槽标记仍在运行**。qbootctl-meizu.service 和 qbootctl.service 均执行 qbootctl -m，进程 732 和 734 均报告 GPT _b 已成功。Mu 的 sysa 是另一套槽名。保留原生服务，迁移旧链接后下次启动只读核对一次执行，禁止手动补写 GPT。
3. **升级路径**。meizu20-tools/planner.py 的文件差异路径仅接受 usr/，且新符号链接的 Fast link dest 正则不接受 ../。旧 /etc 生成器和 r58 的 ../systemd-growfs-root.service 都需要专门验证。测试覆盖普通包升级、整槽切换和回退，不能假定切换 /usr 会自动运行 APK 钩子。
4. **GNSS 源码分叉**。r56 的 C 文件、服务和校验和仍在 meizu20-gnss-xtra 工作树，r58 工作树仍是旧版。组装镜像前合入已验证的两份文件和对应摘要，保留设备包新版本，检查冷启动 54 块确认与失败不发布缓存。

### 单独对照后决定是否交还

| 优先项 | 证据和下一步 |
| --- | --- |
| GNSS 与 ModemManager | meizu-gnss-qrtr-wait 占 18.404 秒，21.909 秒退出，21.934 秒 ModemManager 才开始。该时长不能等同于桌面延迟。优先验证 ModemManager 能否在 LOC 晚到时补建客户端，或使用 QRTR 事件通知替代每秒轮询。覆盖无 LOC、冷启动、定位、IMS、短信。 |
| 音频 | meizu-audio-route.sh 仍可轮询声卡 150 次、每次 3 秒。可由声卡就绪事件启动校验，保留用户会话就绪、双路标定读回和失败提示。验证声卡先到、后到、免提和录音。 |
| DSP 挂载 | 当前 /dev/sde41 只读挂载。meizu-dsp-mount.sh 在目标节点未出现时会先改选 b。考虑用选槽结果生成 mnt-dsp.mount，由 systemd 等待正确的设备。验证节点晚到、缺失和错误槽，不能固定为 b。 |
| IPA、UIM 与 SIM | meizu-wait-ipa 等待 version 最长 5 秒。cell-keeper 本次约 6 秒退出，meizu-sim-watch 仍处理热插拔。分别观察驱动就绪事件、两卡槽 UIM 激活与 ModemManager 自行恢复，未证明等价前保留。mm-dial 已禁用，仅供手动诊断。 |
| 模块和 DNS | 根目录的 no-firmware.conf 覆盖仍需放行 ipa 与 qcom_q6v5_pas。可改为从包文件派生并保护管理员修改。单独验证 PAS 和 fastrpc 自动加载。FallbackDNS 含固定运营商地址，先验证不同 SIM、无 Wi-Fi 和 DNS 故障。meizu-net-standby 另有防止蜂窝探测的用途。 |
| 内核与 Shell | 设备内核目录有 45 份补丁。先分离 0024 的 idle_release 实验入口和 0038 的可选 CX 实验，保留已验证的恢复修复。Shell 的旧振动波形回退需确认最低兼容内核，电源键唤醒、手电筒和数据配置分支需先有等效通用接口。Pilot 的线程和 I8MM 退出条件见 PILOT.md。 |

### 目前保留

- system_heap、cma_heap 仍编译为模块，实机使用 /dev/dma_heap。四摄、QFS4008、AW8697、NFC、DSP 音频图和 SSC 依赖板级驱动或固件，不能仅因启动成功撤销。
- 保留 s2idle、看门狗例外、WoWLAN 和 IPA/UFS 运行时策略。需长睡、来电与按键唤醒、联网和功耗对照后逐项评估。
- 保留 ModemManager、hexagonrpcd、iio-sensor-proxy 的设备补丁。逐组对照上游的定位、静态 PD、传感器重连及旋转能力后再缩减，不以服务启动代替功能验收。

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
