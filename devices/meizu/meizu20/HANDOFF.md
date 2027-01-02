# Meizu 20 (m2381) Marathon port — handoff (2026-12-07)

## 2027-01-02 · 27010202 更新后 Deckard 三项验收通过

[Image 53306715289](https://github.com/RiverKawa271828/Marathon-Shell/actions/runs/53306715289) 成功，提交 8b6192de6。用户自行更新后实机启动 7fd19076，entry=2、sysb，内核 r228、设备包 r68、Deckard r84、Android 镜像 23.2.20270102。全程只读，没有补标签或重启服务。

- 开机约 11.6 秒会话自启，11.9 秒容器启动，17.6 秒 Android enable_screen，18.6 秒前 system、bridge、IME 均连接。sys.boot_completed=1，会话和桥接重启次数为 0。SELinux Enforcing，DRM uevent 为 sysfs_gpu，七个套接字均为 deckard_data_file。未见此前的 uevent、密度或套接字拒绝，采样时 Android crash 缓冲为空。
- Android 1080×2210、450 DPI、display_scale=2.5，FD740，面板和 Android 均为 120 Hz。用户反馈滑动正常。酷安两次采样之间新增 243 帧、2 帧超时，未直接测量触摸到显示的端到端延迟。此次验证的是 r84 与 r68 组合，未单独验证去掉设备兼容处理的行为。

## 2027-01-02 · Deckard r83 冷启动后通信异常与跟手感

- fd0f7c8e 启动时宿主桥接、相机、传感器约 8.46 秒启动，策略约 12.03 秒加载。/data/deckard 下的 bridge、system、ime、camera、sensors、vibrator 六个套接字均为 unlabeled，内核反复拒绝写入。触摸 FIFO 标签正常，酷安与面板均为 120 Hz，应用持有 renderD128。
- 21:50:34 只对六个套接字应用上游 file_contexts 指定的 deckard_data_file，3 秒内 IME、bridge、system 重连，用户反馈跟手恢复。后续未见 sock_file AVC。没有触控端到端延迟对照，不能据此确定具体延迟环节。另见 mediaserver 在 MediaBuffer::set_range 崩溃和 deckard_snapshots/*.raw 读取被拒，未处理，尚未确认与滑动有关。
- 候选分支跟随 [Deckard #83](https://github.com/patrickjquinn/Marathon-Deckard/pull/83)（r84）提前标注目录。设备包 r68 和当前 sysa 启动脚本仅对已标注目录中仍为 unlabeled 的上述套接字补标。已在手机隔离临时套接字验证重复执行，未对 r68 重新冷启动。升级 r84 后先验证原生行为，再判断是否可撤掉兼容处理。未修改上游 SELinux 权限或刷新率。

## 2027-01-02 · 修复后整机冷启动通过

用户手动冷重启至 fd0f7c8e，仍为 27010201、Deckard r83 和下述两项现场修复。全程只读观察，未手动启动会话、补标签或重启容器。开机 11.8 秒启动容器，12.0 秒加载策略，首个 SurfaceFlinger（PID 268）即为 FD740，约 31 秒 Android enable_screen，随后 sys.boot_completed=1。容器内 uevent 为 sysfs_gpu，Enforcing，1080×2210、450 DPI、display_scale=2.5。未见 SurfaceFlinger 访问 uevent 被拒、密度写入失败或 audit_lost，Android crash 缓冲为空。仍有其他 AVC。候选源码含 r84 和设备包 r67，未构建或刷入该组合。

## 2027-01-02 · 27010201 冷启动复现与设备包 r67

- 用户冷重启到 8be7e831，原有 450 DPI 保留，Deckard 自启后仍报 uevent AVC、softpipe、SurfaceFlinger 纹理创建失败。手动修正容器标签后用户确认启动和缩放正常。无需修改更新器或降低 SELinux 强制模式。
- r67 仅给魅族 20 的 deckard-container.service 增加私有 PATH。在 Deckard 已加载上游策略、LXC 尚未挂载 sysfs 时，启动脚本核对 renderD128 的实际路径，只将 SM8550 显示控制器 uevent 的通用 sysfs 标签改为现有 sysfs_gpu，再原样执行 /usr/bin/lxc-start。上游为该节点提供专用标签时跳过。后续上游 genfscon 覆盖后可去掉该脚本与 51-meizu20-deckard-gpu.conf。
- 实机仍是 r65 + Deckard r83，手动补入 r67 的两个 GPU 文件到 sysa 的 /usr，密度保存在 /var。恢复通用标签并确认独立 sysfs 为 sysfs 后重启容器服务，21:45:19 首次渲染 FD740，Android 启动完成、450 DPI、Enforcing，未见新的 SurfaceFlinger uevent AVC，崩溃缓冲为空。此测试未使用新构建镜像。切槽后要重新确认设备包版本与修复文件。

## 2027-01-02 · 27010201 实机验收，Deckard 密度已恢复，冷启动待验

- [Image 53299684935](https://github.com/RiverKawa271828/Marathon-Shell/actions/runs/53299684935) 成功，gate PASS，三个原始 ZIP 及其内容的 SHA-256 均匹配。更新器升级后实机 entry=2、sysa、内核 r228、工具箱 r77、Deckard r83、Android 23.2.20270102。宿主未指定 ICD 时枚举到 Turnip Adreno 740。
- 容器 RUNNING 时仍可能每约 5 秒重启 SurfaceFlinger。实机 AVC 指向 renderD128/device/uevent，实际 sysfs 路径为 `/devices/platform/soc@0/ae00000.display-subsystem/ae01000.display-controller/uevent`。Mesa 打不开 DRM，回落 softpipe，随后 32×32 format 5 纹理创建失败。宿主和容器的 sysfs 挂载不同，仅改宿主未恢复。实机在容器网络命名空间对应的 sysfs 将该节点临时标为 `u:object_r:sysfs_gpu:s0` 后恢复 FD740、sys.boot_completed=1、Enforcing。仍有其他 AVC，本轮内核日志未见 audit_lost。容器重启通过，未重启手机。整机冷启动可能丢标签，需上游 genfscon 覆盖该路径。按用户要求跟随上游，未修改策略。候选分支已合入上游 r84（共享目录修复），实机仍为 r83。
- 合成器写 ro.sf.lcd_density=450 被 SELinux 拒绝，容器重启后仍为 213 DPI。实机在 /var/lib/deckard 下的 deckard.cfg 的 [properties] 和 deckard_base.prop 补入 450，重启会话后 1080×2210、450 DPI、display_scale=2.5，文件管理器进入前台，用户确认正常。设备包 r66 为首次初始化及保留 /var 的升级补默认密度。下次整机冷启动应先核对 GPU 标签、boot_completed、wm density 和文件管理器，未验证前不算冷启动通过。

## 2027-01-01 · 内核 r226、Shell r621 清理候选

已从正式内核分离 PCIe 手动断电和 CX_AO 实验，去掉 GPIO41 诊断 IRQ、蓝牙和 Wi-Fi 调参开关，保留 GPIO40、无线节电及 PCIe 正常恢复。魅族 20 短触感只使用完整的原厂 RAM 效果集，不再兼容旧内核的部分效果。缺失、超时长限制或播放失败时静默，定时提醒独立。详见 [清理记录](PORT-DEBT.md#内核与-shell-清理待办) 和 [触感说明](HAPTICS.md)。已静态核验，未编译、未推送、未上机。当前手机仍以本页下一节为准。后续在同批镜像验证无线、指纹、触感和升级回退。

## 2027-01-01 · 单卡 MTU 与热插拔通过，回退已做隔离演练

手机 26123101、sysa #225、8e609a32，槽 1 移动单卡。用户仅授权本地构建并试装 r8 和少量测试流量。r8 通过运行时服务挂载生效，重启回 r7。两条承载 1496，蜂窝 HTTP 200，126 秒无 MTU 重试。槽 1 拔插后自动补建主会话并重探，约 34 秒后蜂窝激活，两条承载恢复 1496，蜂窝 HTTP 200，再观察 126 秒无重试或掉线。未验通话和短信。设备包 r64 的 APN 迁移已修正。工具箱 r73 对已满足迁移条件的 r48 增加限定预检，保留共享 /etc。使用既有 FAT 副本演练五次轮换和一次回退通过。详见 [验收记录](PORT-DEBT.md)。r64、r73 仍未构建。实机跨槽需新测试镜像，推送、正式镜像和发布仍暂停。未动启动区、内核、导航或 M68。

## 2026-12-31 · 下会话从单卡 MTU 验收与升级回退继续

手机仍为 26123101、sysa #225、槽 1 单卡。设备包 r64、工具箱 r73、modemmanager-meizu20 r8 均为未构建候选。r8 已限制 IPA 多路复用承载的 MTU，源码校验及补丁应用通过，尚未上机。下次云构建安装后核对承载与接口，连续观察至少 120 秒，再验共享 `/etc` 迁移与回退、FallbackDNS 和长时待机。

[内核实验开关与 Shell 兼容代码待办](PORT-DEBT.md#内核与-shell-清理待办)已列出。本轮未改这些路径。保留 SIM 热插拔，双卡等上游，M68 暂停，不接桌面、不改导航。正式镜像、推送和发布仍暂停。

## 2026-12-31 · 首版清理回到升级与网络

设备包 r64、工具箱 r73 未构建、未上机。修正旧工具箱版本预检冲突、同名 systemd 启用链接解析、模块黑名单覆盖。手机仍为 26123101、sysa #225、槽 1 单卡。下一步验证共享 /etc 迁移与回退、蜂窝 MTU，见 [遗留复查](PORT-DEBT.md#首版遗留复查--设备包-r64-与工具箱-r73-候选2026-12-31)。压感暂停，正式镜像、推送和发布仍暂停。

## 2026-12-31 · M68 传感器诊断完成，暂不接入桌面

仍为 #225（内核包 r224）。[M68 对照记录](M2381-PORT-PLAN.md#2-m68-压感与-mback)确认提前供电可读压力，按住后才使能的四帧峰值与静置重叠。r225 为未编译的驱动源码候选，未替换手机模块。原驱动与供电状态已恢复，不设置 mback-threshold，不变更 Shell 和导航。

## 2026-12-31 · 已恢复槽 1 单卡

同一启动 8e609a32 取出副卡后，监听器自动补建主会话并请求一次重探。槽 1 注册、附着、IMS 和 cmnet 承载恢复。Wi-Fi 仍优先，未主动产生蜂窝测试流量。保留开机检查与热插拔处理。详见 [单卡恢复记录](PORT-DEBT.md#取出副卡后单卡自动恢复2026-12-31)。

## 2026-12-31 · 首版聚焦单卡

当前 8e609a32，sysa #225，r63 IPA 试装保留。双卡热插拔恢复。相同卡位重启，跳过 cell-keeper 时 64.45 秒副会话仍为空，恢复后 10.84 秒两路应用 ready，主卡 44.75 秒连接。临时配置已撤销。保留原开机检查与热插拔监听，暂停双卡扩展，后续验收以单卡开机、插拔、飞行模式恢复、通话与短信为主。详见 [双卡对照](PORT-DEBT.md#双卡热插拔与开机对照2026-12-31)。

## 2026-12-31 · 单卡跳过 cell-keeper 通过，双卡仍保留开机兜底

当前 747d3858，sysa #225，IPA 试装保留。单卡在监听启动前自行就绪，57.017 秒连接。此前双卡互换后有重启仍缺两个会话的记录，保留开机检查和 meizu-sim-watch。试验条件已撤销，原服务下次开机生效，本轮未改设备包。详见 [开机对照](PORT-DEBT.md#cell-keeper-开机调用对照2026-12-31)。

## 2026-12-31 · IPA 普通重启和断电冷启动通过，r63 源码已清理

当前 e5830dfa，26123101、sysa #225，r62 文件试装移除 rmtfs 的 IPA 前置等待。普通重启与冷启动时 IPA 分别早于 rmtfs 0.810、0.803 秒。冷启动蜂窝 60.26 秒连接，XTRA 54/54，系统无失败单元。GeoClue 两次在 LOC 晚到时等待 ModemManager 超时，重新激活后可用精度级别恢复，尚未实测定位。见 [IPA 试装与回退](PORT-DEBT.md#ipa-前置等待试装2026-12-31)。

r63 设备包源码已删除等待脚本，保留无限重试。未构建、推送或更新手机 APK 数据库。cell-keeper 评估见上方记录。GNSS、音频和电源策略本轮未改。

## 2026-12-31 · 本轮收尾，下一项为 IPA 启动等待

继续使用 `meizu20-port`，工作树在 `/home/ri/ubuntu/.codex/worktrees/meizu20-haptics-r617/Marathon-Shell`。主工作区 `codex/meizu20-idle-pm` 仍有独立修改。当前实机为 26123101、sysa、内核 #225、文件试装至设备包 r62，启动 3afc5739。收尾时系统 running，无失败单元，蜂窝 home、attached、connected，ModemManager 未重启。r56 XTRA 已整合，当前启动确认 54/54 块，窗边实测取得新定位。r62 修正等待预算，基带内部迟发 LOC 的原因未定。

- 下一轮先单独验证 rmtfs 的 IPA 前置等待。55 次启动有 31 次时序完整，详见 [主线复查](PORT-DEBT.md#ipa-与-sim-启动复查)。保持 GNSS、SIM、音频和电源策略不变。分开评估 cell-keeper 的开机调用与热插拔路径。
- 手机保留 r58、links、gnss-nowait、audio-r60、dsp-r61、gnss-r62 的回退目录。按对应版本核验 SHA256SUMS，旧目录涉及共享 /etc，不能直接跨版本覆盖。具体路径见 PORT-DEBT.md。USB SSH 登录 user，需提权时沿用 Konsole 交互 sudo，输入前告知是否会重启。
- 本轮未发布、未推送、未更新手机 APK 数据库。整镜像使用 GitHub Actions 的 Image / meizu-meizu20。仍待验证新装、跨槽升级与回退、共享 /etc 迁移、听筒和免提、录音、四摄、NFC、长时待机和唤醒。发布与同步 Nura 仍暂停。

## 2026-12-31 · r62 GNSS 分阶段计时已试装

当前 sysa #225，启动 3afc5739。独立监听确认等待波动位于基带发布 LOC 前，仍无固件内部原因的证据。r62 只补偿首次 DMS 前的启动时间，未改变基带。单次等待 17.83 秒，蜂窝注册、连接和窗边卫星定位通过。不要由此推断慢启动已消失。见 [启动对照与回退](PORT-DEBT.md)。本次为文件试装，未变更 APK 数据库。

## 2026-12-31 · GNSS 已整合，声卡与 DSP 已分轮上机

meizu20-port 已将 r56 的 XTRA 源码、单元与校验和整合到 r59。r60 改用内置声卡 controlC* 事件启动功放校验，r61 改用 udevadm wait 等待 GPT 指定的 DSP 分区。两轮均按文件试装，当前 sysa #225，启动 0bef2ac1，dsp_b 只读，双功放校验通过。详情及回退目录见 [验收记录](PORT-DEBT.md)。本轮未编译、推送或更新手机 APK 数据库。待整镜像验证新装、共享 /etc 链接迁移与回退，补听感、通话和录音测试。

## 2026-12-31 · 启动链接已清理，r59 按 QRTR 通知启动 ModemManager

当前 26123101，sysa #225，启动 7b7f7558。11 条悬空启用链接已移除，只有 qbootctl.service 标记 GPT _b。2f059a49、0e871df1 和 7b7f7558 各只记录一次成功。备份和对照数据见 [PORT-DEBT.md](PORT-DEBT.md)。

直接撤掉 GNSS 等待的 0e871df1 只有基站定位，注册慢约 20 秒。不要沿用该方案。当前按文件试装 r59，收到 LOC 通知后启动 ModemManager，蜂窝已注册并附着，GPS 和 AGPS 能力恢复，XTRA 54 块确认。窗边复测通过，GPS RAW 连续两次返回有效坐标，UTC 间隔 2 秒。未升级 APK 数据库。实机 XTRA 仍是另一个工作树试装的 r56。本轮未构建发布镜像。

## 2026-12-31 · r58 四项文件试装通过

当前 sysa #225，启动 5c4be585，系统 running，无失败单元。控制台、原生扩容、BlueZ 输入与 NetworkManager 已验证，实际增长用手机独立临时 ext4 完成。见 [r58 验收及遗留清单](PORT-DEBT.md#r58-重启实测与回退)。r57 蜂窝救援已退役，GNSS r56 试装仍生效，源码在独立工作树。下次优先处理共享 /etc 的 11 条失效链接和重复 qbootctl，再对照 18.4 秒的 GNSS 等待。保留回退槽，不手动写 GPT。尚未整镜像验收。

## 2026-12-31 · 本轮收尾，下次从 SIM 与蜂窝开始

继续使用 `meizu20-port` 分支，工作树在 `/home/ri/ubuntu/.codex/worktrees/meizu20-haptics-r617/Marathon-Shell`。原工作区其他分支的未提交改动保持原样。用户要求本批先本地验证，全部修完再推送。显式授权的本地构建用 `scripts/watch-local-build.sh` 前台等待，不轮询。首版保留草稿，不发布。已通知 Nura 暂停，等本批完成后再同步。压感以后移植。

- 本地提交依次为 `f25c8215d`（关闭 devshell、合并槽标记）、`bb1cf74f6`（内核和设备树自动探测）、`5bc02ae6d`（传感器晚于桌面上线）、`965ce382f`（按设备与分组应用电源配置）。详细数据见 [PORT-DEBT.md](PORT-DEBT.md)。
- 实机最后启动 `1ea55b17`，26123101，sysa 本地内核 r224 #225。系统 running，无失败单元。会话 5.28 秒启动，双路 DSP 14.26 秒通过，传感器 15.93 秒上线。用户确认触摸、振动、旋转图标和横竖切换正常。此前已实测一次 IMS 通话，新一轮仍须回归。
- 设备包 r53、传感器代理 r11、工具箱 r72、Shell r617 为候选版本。实机是文件试装，APK 数据库保持底包版本。devshell 已停用，整包迁移及重复槽标记清理尚未验证。整镜像升级、长时功耗、休眠恢复、四摄拍摄和 NFC 刷卡待验收。
- 菜单保留 trial r223 与 rescue r206。sysa 和 trial 位于同一 userdata 分区的不同目录，回退不还原共享 /etc。手机上的传感器、电源回退备份分别在 `/var/lib/meizu20-sensors-PCLAV2PN`、`/var/lib/meizu20-power-iRMXZ2lG`，按各自 README 和 SHA256SUMS 核验，仅适用于当前 sysa。旧 sysa 已归档在升级目录 `history-pre-autoprobe-r224-sysa`。
- 下次先只读对比多次启动的 `cell-mm-rescue`、`cell-keeper`、ModemManager、QRTR 与 SIM 状态。最近一次救援服务在 21.89–62.10 秒运行，时长本身不能证明发生过重启。区分等待、实际补救和热插拔事件。保留 IMS、通话、短信和热插拔，不使用无流量套餐的移动数据。随后排查 GNSS。传感器 temp.json 拒写另案处理，勿直接恢复曾引发重启的写权限补丁。

## 2026-12-31 · 26123101 实机验收与 r49 / r617 候选

26123101 正式版 r223 #224、r48、r616 可进桌面。用户确认外放有声。历史 33 次有结论的启动中，27 次读回两路正确标定，6 次失败，旧内核 #223 也会发生。失败样本 b1b4cdec 的两路 DSP 在第 26.07 和 27.31 秒采用默认值 8392，音频服务第 27.35 秒才开始写缓存。六次重试后静音播放仍读回两个 8392。

r49 把标定、DSP_TX1、增益和麦克风选择交给 ALSA UCM。声卡绑定仍由 meizu-sndcard-bind 负责。meizu-audio-route 仅通过内置扬声器静音流核对 CSPL_STATE、CAL_R_SELECTED 和 DACPCM，不写混音器。标定沿用本机原值，其他设备上线前仍须核对各自的出厂数据。

- 中间版本 d91ffd0a 正常启动通过。eb36eb8e 临时延后脚本 40 秒，两路 DSP 第 25.08 和 26.34 秒已采用 9599、8626，早于脚本第 45.16 秒首次写入。此时发现早期输出仍为 ASP_RX1，且旧脚本会把 Mic1 的一路改为 Mic2。
- 最终配置 a6ff818b 已撤销延时。两路首次启动采用预期标定，第 34.85 秒保护校验通过。DACPCM 均为 DSP_TX1，数字音量 409 / 375，Mic1 的两路选择均为 1。用户实拨成功，报告 IMS 正常。自检 63 项通过，仅 IMS 状态未知，不能以此判定通话失败。
- r617 本地交叉构建了原生 Shell 和电话、计算器、终端模块，未改 APK 数据库。触感清单见 [HAPTICS.md](HAPTICS.md)。下一版完整镜像须复验启动、双向通话、麦克风切换与触感。不要把本机标定验证外推到其他扬声器。

## 2026-12-31 正式镜像合并

本轮基于 r222 的整机测试合入内核 r223、设备包 r48、固件 r6、Shell r616、libcamera r29、ModemManager r7 和更新器 r71。以前的测试记录仅作为历史参考。正式 Shell 走原生反馈接口，禁止把 NAV MENU 试验插件、QML 选择器、会话启动脚本和应用权限覆盖复制到新镜像。

移动数据按 NetworkManager 可用连接和当前 SIM 筛选。46002 使用实机验证的 cmnet，保留广电 cbnet 和通用配置。移动卡没有流量套餐，测试结束后关闭移动数据。Wi-Fi 关联后的四次握手超时仍需独立排查。

## 2026-12-31 · 以联网整机待机为基线

暂停 PCIe PHY、GPU 改动。r222 标准版全开半小时 236.89 mW，APSS 89.74%。各单关 15 分钟，按前后全开窗口校正，蜂窝低 33.58 mW，Wi-Fi 低 17.28 mW，蓝牙低 11.86 mW。优先复测蜂窝常驻与周期探测，区分制式、信号和后台流量，保持来电与短信可用。已恢复三路无线，详见 [实测记录](IDLE-INVESTIGATION.md)。

## 2026-12-31 · r222 时钟引用实测

同次启动 5fd2e595，保留 Hub 修复与 r219 回退，未改内核。GPU SMMU 三轮均正常停钟，三路 GCC prepare 跨运行时挂起保留。PCIe 联网进 L1.2 不会释放 12 路时钟。空端口主控挂起后全部释放，恢复后 Wi-Fi 和蓝牙正常。PHY 电源域仍显示 on 0。优先在离线条件核对 PHY 供电域与运行时 PM，联网时保留 CLKREQ# 和 DMA 所需时钟。见 [实测记录](IDLE-INVESTIGATION.md) 和 [时钟跟踪脚本](../../../scripts/power/meizu20-clock-trace.sh)。

## 2026-12-31 · r222 睡眠投票已核对

现为标准版 sysa #223，启动 ID 5fd2e595，recovery_a 校验与 confirmed.img 一致，r219 和救援项保留。Hub 插件仍生效，蓝牙已恢复，Wi-Fi 网关 5/5，指纹 HAL 无重启。

cx-both 仅改变 genpd 性能请求。普通 CX 在 on 0 时仍为 RPMh 睡眠档 2（64）。蓝牙关闭后 UART 挂起、QUP2 睡眠请求归零，PCIe 仍保留 MC0/SH0 带宽。检查 GCC 的运行时引用及子域，优先区分 PCIe 活动时钟与 GPU SMMU 的准备引用。见 [实测记录](IDLE-INVESTIGATION.md) 和 [采样脚本](../../../scripts/power/meizu20-rpmh.sh)。不要将单独的性能档位变化作为节电结论。

## 2026-12-31 · Hub 修复已生效，CX 试验后回到 r222 标准版

当前 sysa #223，启动 ID f22ac491，启动分区已逐字节恢复并核对，菜单保留 sysb r219 和救援项。r615 通过本地 Qt 插件单独加载 0c8b0819a，原启动脚本及校验和留在手机 /var/lib/hubfix-r615。完整 Shell 升级时检查并清除临时覆盖。插线熄屏再拔线，两轮各 120 秒，Shell 主线程主动切换 0.19 和 0.22 次/秒，未再复现 125 Hz。

三份实验 DTB 均已单独启动并清理。组合版普通 cx 在熄屏时为 on 0，cx_ao 为 on 64，CXSD 与 AOSD 驻留仍为零。暂不默认启用。后续核对 RPMh 睡眠投票和 ICC tag 7，再做非满电长测。数据与恢复方法见 [待机排查记录](IDLE-INVESTIGATION.md)。

## 2026-12-31 04:05 · r222 标准版已上机，保留 r219

手机 26123006，sysa #223，启动 ID 24c70727。引导菜单 0 可直达 sysb r219，工具箱上一事务为 r221。r221 计时器增量的主要来源为指纹覆盖层失效，15 分钟重启 241 次。修正后接线熄屏 20 秒 arch_timer 96.3 → 24.65 次/秒。r222 已用静态 DTS 修复，指纹 HAL 开机后 NRestarts 0，GPIO40 计到 2 次边沿。系统 running。没有验证实际识别。r222 短采样中途亮屏，不能用作待机估计。

r221 热修复后拔线 300 秒复现 Shell 125 Hz，下一步优先单独验证 0c8b0819a，未部署此 Shell 变更。codex/meizu20-pcie-r219 分支 546b55adf 已本地构建，三份 CX 实验 DTB 暂存 ~/.cache/marathon-build/meizu20-r222-546b55adf/experiments，只与该版配套。未启用。见 IDLE-INVESTIGATION.md 和候选分支 WIRELESS-IDLE.md。

## 2026-12-31 03:49 · r221 上机与 900 秒联网待机

本地内核 #222 已部署至 system-trial，默认 r221，回退入口 sysb r219 和救援 r206。启动 ID 45d9fe2a-3c0c-4fc1-a987-37e66ac647c9。原空闲槽留在手机升级目录 history-pre-r221-6bb07366f，APK 库未改。系统 running，采样已结束。实测 61.5 mA，电量计 64.0 mA，AOSD/CXSD 为零。详见 IDLE-INVESTIGATION.md 末节。本地临时内核包已清理，保留 r219 增量缓存。

## 2026-12-31 · r221 蓝牙与联网省电，继续等待合批

本地 codex/meizu20-pcie-r219 分支 6bb07366f 叠加在 r220 上。0035 双向 IBS 空闲后尝试关闭 GENI 发送序列器时钟，保留 RX、父时钟和 ICC。0036 把本机 WCN7850 普通已关联 STA 的信标派生等待上限设为 50 ms。具体适用条件和对照步骤见候选分支 WIRELESS-IDLE.md。主工作区采样脚本增加 idle_tx_enabled、idle_tx_gates、meizu20_sta_idle_ms，6 项测试通过。两套基线分别应用 40 和 36 项补丁，新增两项反向撤回后 4 个源文件与 r220 一致。按用户要求本地增量构建 #222 通过，核对 EFI、DTB、蓝牙符号、ath12k 参数及 381 个模块。临时待测包 ~/.cache/marathon-build/meizu20-r221-6bb07366f.tar.zst 不含 initramfs，部署时须同步更新。r219 原缓存已恢复，未推送、未刷机。首包、实际省电状态及电流收益均待实测。

## 2026-12-31 · r220 无线待机候选，等待合批

本地 codex/meizu20-pcie-r219 分支 934630bb7 包含三份独立补丁，前一提交 0c8b0819a 为 Hub 修复。未推送、未构建、未刷机，手机仍按 r219 记录。该分支 devices/meizu/meizu20/WIRELESS-IDLE.md 记录了验证和回退步骤。主工作区的 meizu20-residency.py 已补充 IBS 等待时间、唤醒应答、UART 唤醒计数和 PCI 核心缓存的链路策略。

0032 增加 UART14 GPIO79 接收唤醒候选，下降沿与上拉需验证，未释放已打开串口的 PM 引用。0033 在本机 WCN7850 合适的初始化路径将主机 IBS 发送空闲等待从 2 秒缩到 1 秒。0034 仅补齐重扫端点后缺失的默认链路省电请求。暂不推断整机收益。两套内核基线分别应用 38/34 个补丁无模糊匹配，新增三项逆向撤回后与 r219 四个对应源文件逐字节一致。保留此前缓存和其他未提交改动。

## 2026-12-31 03:05 · 熄屏拔线复现，下一步验证 Hub 修复

r219 原版接线熄屏后拔线，Shell 120.1 秒主动切换 15012 次，S1/APSS 均零。主工作区 MarathonHub.qml 已修复删除行 index=-1 误选中。手机 Qt 离屏最小复现通过，未部署到运行中的 Shell。先在 r219 对应源码验证此单项，避免用当前 r214 工作区直接覆盖。详见[待机调查](IDLE-INVESTIGATION.md#2026-12-31-0301--r219-熄屏拔线复现-125-hzhub-删除行误选中)。手机临时采样和离屏测试均已清理。

## 2026-12-31 · 会话收尾，下轮先查拔线灭屏周期唤醒

用户决定继续功耗主线，Luma 暂缓。手机最后一次检查为 r219 / #220、sysb、平衡模式，临时采样和网络配置已撤销，无待执行任务。本轮没有把电源模式修复或设备包 r46 装入手机。

1. 先核对当前启动 ID、联网及电源模式。用主工作区的 [meizu20-residency.py](../../../scripts/power/meizu20-residency.py)（已加入 Shell PID、进程启动时间和蜂窝字节）分别取接线与拔线灭屏快照。先在手机端布置好采样，再通知用户拔线。测量期间不通过 SSH 轮询。
2. 同步核对 Shell 主线程主动切换率、arch_timer、集群 S1、APSS 和网络活动。此前两段拔线约 151 次中断/秒，尚未同步确认 Shell 是否每 8 ms 唤醒。若复现，先定位高频线程与定时器来源。若 S1/APSS 正常而 AOSD/CXSD 仍零，再查 CX、DDR 与 RPMh 睡眠请求。不要据单个中断计数直接归因。
3. 保留现有联网基线，设备包 r46 去重与电源模式修复分开验证。r219 已合入上游至 406d2ae9a。电源修复独立提交 49f9a3465，主工作区也留有相同改动，避免重复应用。

按用户要求暂留内核缓存 ~/.cache/marathon-build/meizu20-pcie-7.4（2.9 GiB）和本轮本地验证目录 /tmp/mz-next.KwwzRZOS（5.3 GiB，tmpfs，主机重启可能丢失）。原始测量数据与校验和见[待机调查末节](IDLE-INVESTIGATION.md)。

## 2026-12-31 00:10 · 电源模式修复与联网检查

- 手机仍为 r219 / sysb，0168eed6，运行正常，平衡模式。所有临时联网配置均已撤销。全局延长间隔受后台活动和重载影响，无可靠收益。r219 工作树的设备包 r46 本地候选只去掉 qmapmux0.0 重复检查，保留 qrtr0。单次检查蜂窝收发合计 2426→1010 字节，路由不变，待实测回切与长期功耗。[详细记录](IDLE-INVESTIGATION.md)末节。
- 独立分支 codex/meizu20-power-profiles（49f9a3465，基于 r214）已推送，仅含 CPU 策略回退、确认后更新界面、临时性能模式恢复和测试。用户指定本轮本地构建。x86_64 服务 4 项及 Shell 电源 16 项通过，全量 Shell 330 项通过，另两项 bus_proxy 与 gate 在未修改基线同样失败。尚未装入手机，r218/r219 未推送。
- 下一轮优先同步观察拔线时的 Shell 主动切换和 arch_timer。两窗约 151 次/秒，S1 和 APSS 均零，接线熄屏恢复。需要先区分周期唤醒和深睡阻塞，再判断 AOSD/CXSD。

## 2026-12-30 23:49 · r219 正常重启及 300 秒峰值定位

- sysb #220，启动 ID 0168eed6-0371-4993-8e20-5bec64fe2f4c。重启后 L1.2 恢复，平衡模式 660 秒 +6650 次，54.54 mA / 238.12 mW，计量差 10 mAh。AOSD、CXSD 仍为零。系统 running，平衡模式已保存，未改无线或内核策略。
- 两轮峰值对应蜂窝各收发 5 包。后续跟踪确认 NetworkManager 在同一周期经蜂窝发起 HTTP 连接。qrtr0 MTU 警告实际每 30 秒一次。详见[实测记录末节](IDLE-INVESTIGATION.md)。下一步单独验证备用蜂窝联网检查的耗电影响。省电档缺少 powersave governor，需要另行处理回退和实际状态反馈。

## 2026-12-30 23:26 · r219 联网待机已测完

- 900 秒平均 80.74 mA / 352.43 mW，计量差 18 mAh，APSS 90.37%，AOSD/CXSD 均零。接线恢复检查通过，采样已退出。详见[待机记录末节](IDLE-INVESTIGATION.md)。
- 下一步优先核对正常启动、未移除端点时的 PCIe L1.2。本轮重枚举后 L1.2 关闭，另有每 300 秒一次的电流峰值，与 qrtr0 MTU 警告同时出现。两者均待验证。继续保留联网，不自动重启、刷机或发布。

## 2026-12-30 · r219 测前交接
## 2026-12-30 · r219 收尾，下次先测 15 分钟正常联网待机

- 实机 26123006，sysb，内核 7.4-r219 / #220，启动 ID `3af9f208-f609-4c95-8122-3fda21fb1740`。本地内核替换，APK 库仍登记 r217，核对 uname、/proc/cmdline 和 /usr 挂载来源。最后系统 running，Wi-Fi、蓝牙已恢复，USB 策略 auto。没有待执行的采样。
- 本地分支 `codex/meizu20-pcie-r219`，提交 `cf00f2364`，工作树 `/home/ri/ubuntu/.codex/worktrees/meizu20-handoff-r215/Marathon-Shell`。r218、r219 未推送、未合并、未出云端三件套。主工作区仍为 codex/meizu20-idle-pm。用户要求保留 `/home/ri/ubuntu/.cache/marathon-build/meizu20-pcie-7.4` 的源码和增量编译缓存（约 2.9 GiB），全部修完再清理。
- r217 补 UFS QREF，r218 修停链与回退，r219 过滤 PME 状态读取失败及全 1 响应。接线持续挂起约 65 秒，63 次轮询未提前恢复。拔线灭屏、蓝牙关闭、蜂窝保留，W0 联网 45 秒 93.22 mA / 407.63 mW，R1 移除 WLAN 端点并挂起主控 60 秒 64.02 mA / 280.14 mW。R1 不能代表联网待机。完整四段数据及原始记录索引见主工作区 `/home/ri/work/Marathon-Shell/devices/meizu/meizu20/IDLE-INVESTIGATION.md` 第 307 行起。

### 原定测量步骤（已完成）
### 下次会话

1. 保持 r219 不变。先确认 Wi-Fi、蜂窝、蓝牙、指纹服务正常，记录电量、温度、信号、后台活动和启动 ID。手机端自动采样就绪后再通知用户拔线熄屏。稳定后连续测 900 秒，每 5 秒采样，期间不经 SSH 轮询，不卸载 WLAN、不写 idle_release、不切 deep。结束后通知接线并校验恢复。
2. 统计整机电流、功率、计量差、APSS、AOSD、CXSD、modem、UFS、IPA、网络流量和主要唤醒源。对照 r211 两轮 300 秒的 56.0 / 60.1 mA，注明条件差异，不能据不同短样本断言回退。30–40 mA 是讨论中的优化目标。
3. 依据结果决定是否排查 AOSD/CXSD 零驻留、Wi-Fi 联网省电或后台唤醒。暂收 UFS 和空端口断电实验。下一步先测量，不自动刷机或发布。

## 2026-12-30 · 历史交接，r217 升级前

- 最新[云构建 52761124457](https://github.com/RiverKawa271828/Marathon-Shell/actions/runs/52761124457)已成功，三件套后缀 `a0ddd33`，镜像 26123006，内核 r217 / #218，设备 r45、Shell r615、工具箱 r71。用户自行升级。最后实测仍为 26123005 / r216 / #217，尚未确认 r217 启动。
- 代码已推送至 fork 的 `codex/meizu20-ufs-r217`，提交 `a0ddd3373`。工作树为 `/home/ri/ubuntu/.codex/worktrees/meizu20-handoff-r215/Marathon-Shell`，目录沿用旧名。主工作区仍在 `codex/meizu20-idle-pm`，保留未提交改动。验收前不合入 `meizu20-port`，不发布。
- r215 出现提前唤醒、AER 和 UFS UIC 错误。r216 在 C-start 后 PS_HOLD 硬复位，不能确定写入是否返回。原厂 UFS QREF 依赖 L1E，灭屏拔线时三次快照都只剩 PCIe 持有 L1E。r217 的 0028–0030 补齐了 UFS 供电申请，硬复位根因仍待验证。
- 下一步先确认用户已升级、USB 连接、Wi-Fi 在网。核对版本、根分区读写、UFS 和 ext4 错误，再以 root 在手机运行主工作区的 `temp/idle-20261230/ufs-qref-check.py`。检查三轮 4 KiB 读写和 L1E 引用变化。通过后先做保留 PCIe 端点的拔线灭屏对照。**暂停 A/B/C 掉电实验，不要绕过旧夹具版本检查。**
- [待机调查与验收细节](IDLE-INVESTIGATION.md)及[移植盘点](PORT-DEBT.md)仍在本地。原始电源快照保留于主工作区 `temp/idle-20261230/results/r216-20261230-2131-rails.txt`。另有 M68 的 990000.i2c 未绑定、工具箱独立系统升级提示误导、相机及蜂窝实机回归待办。长睡仅按需诊断。

## 魅族 20 Marathon 首发准备 · 2026-12-29 收尾

本轮停在 26122802 + 工具箱 r65。待上游继续积累更新后再合并，与新版工具箱一起构建首个公开三件套。本轮没有发布。最后检查的上游 main 为 8eb5ebb6b，相对已合入的 96305a551 有 11 个提交。下次重新获取上游并检查冲突。

1. 保持真机 r65。工具箱后续改动递增 pkgrel，确认新镜像包含 r66 或更高版。复核 Mu、ESP 和 root 三份原版 ZIP 来自同一构建，记录各自 SHA-256。
2. 从“系统升级与自检”选取新目录，跟踪内核日志。先验证工具箱自更新、重开与继续预检，此时系统版本应不变。再单独确认保数据升级，核验系统版本、用户数据、通话、网络、音频和整机自检。
3. 发布说明需注明兼容范围、备份与回退限制。此前一次预检异常重启尚未确定原因。跨内核试启动仅做过隔离演练和真机预检，不能按实机验证通过宣传。

## 2026-12-29 · r65 工具箱已单独安装，待下次新三件套验证

手机 26122802，工具箱 0.2.0-r65，APK SHA-256 fac8ea6c21672a9a594bd2e9f21b032dcadac45170c17527859f4ad44c919a87。仅更新此包，已重载并打开，58 项通过。启动 ID 和 recovery_a、boot_b 摘要未变。本次引导安装将旧事务原样保存在 /var/lib/meizu20-local-update/history-r64-4nq4lq62/transaction。现用事务的两个快照仅同步工具箱包管理信息，新旧各 241 项校验通过，未执行回退。

入口改为“系统升级与自检”。[升级说明](../../../scripts/meizu20-update/README.md)包含镜像工具箱自更新规则。下次增加功能或调整布局需将工具箱版本递增到 r66 或更高，在比 26122802 新的系统中打包。保留手机 r65，用三件套先测自更新，再由用户决定是否安排系统升级。隔离环境已验证从测试镜像提取、同版本不重复更新及新 helper 继续预检。真机尚未验证新版 GUI 自动重开。后续内置自更新会归档原系统回退事务。

## 2026-12-29 · 工具箱 r64 常规升级实机通过

跟踪内核日志复跑 check 通过。用户随后从整机自检执行 26122801 → 26122802。06:49:11 已排队，06:51:21 正常关机，离线启动 f5b06236 内 meizu20-local-update.service 成功（1.742 秒），06:52:03 USB SSH 重连 c0f25d9e。状态 installed，无 /system-update。校验新版和原始备份清单各 241 项均匹配，未涉及 /home，下载目录三件套还在。未逐项验证用户数据。工具箱保持 r64，recovery_a、boot_b 摘要未变。此次为同内核常规升级，未试启动或回退。此前预检异常重启未复现，根因仍未知。本机证据位于 temp/r64-gui.1RvwaU，断线期间的离线启动日志通过 journal 补取。

## 2026-12-29 · r64 已安装，常规预检期间异常重启，暂停实机升级

单升 meizu20-tools 至 0.2.0-r64，包 SHA-256 8d2f0616848500c28bd42f755fa1c33d4147351af458c7238b9553f971c9b0ea。见[工具箱升级说明](../../../scripts/meizu20-update/README.md)。虚拟机试用、确认、恢复及数据探针通过。手机 Downloads/Marathon-26122802 三件套已核对，两版内核相同，试启动预检通过，未暂存、未启用菜单。

本机 26122801 在常规 check 输出工具箱依赖兼容后断联，启动 ID 从 1f73116a 变为 183d809f。用户未手动重启，未发出重启命令。上次日志提前中断、无 pstore，原因未定。已清理此次临时镜像，复核工具箱文件、recovery_a 和 boot_b 摘要不变，status idle。重启前自检 58/58，重启后 cspl 暂无记录。复测前需先解决异常重启取证问题，勿直接启用试用菜单。

### 06:19 异常重启取证（北京时间，未复跑）

- 主机内核日志记录 USB 5-1 于 06:19:14 断开，06:19:24 重新枚举。上次手机 journal 末条为 06:18:27，缺失约 47 秒。当前启动早期时钟有跳变，以主机 USB 时间为准。根文件系统清理孤儿 inode，journal 非正常关闭。
- 原厂 m2381 overlay.0.dts 中 pmic-pon-log 指向 SID0 的 0x7400 和 0x7500。只读两块 SDAM 日志，按[高通驱动](https://github.com/OnePlusOSS/android_kernel_oneplus_sm8550/blob/oneplus/sm8550_v_15.0.0_oneplus11/drivers/soc/qcom/pmic-pon-log.c)解码。指针 0xaf、块号 0，最新序列为 `04060084 04070007 05030078 050504ff 05010085 010d0000 010504ff 010f70b2 01080000 030e0000`。复位触发 PS_HOLD，类型 HARD_RESET，冷启动成功。xbl_sc_logs 同样记录 Reset by PSHOLD 和 Hard Reset。该信号没有标明是哪个软件或固件触发。未见按键、PMIC 看门狗或供电故障触发码。
- pstore 及归档都为空。rstinfo 的四条 panic 均关联 5.15.119-android13，rawdump 头部同属 Android，当前内核 7.4.0。systemd RuntimeWatchdogUSec=0，panic_on_oops=1，panic=10。无法排除内核异常、固件复位或其他强制重启。
- r64 的 check 分支在 inspect_or_prepare(...,False) 后直接返回。终端输出已到 planner.toolbox_compatibility 通过，未收到最终 CHECKED。没有安排更新，状态 idle。下次经允许复现前，先在电脑端持续接收内核与服务日志并记录预检阶段时间，优先使用独立串口，避免 USB 断开丢尾。只复现检查，保持启动区不变。

## 2026-12-29 · 跨内核升级仅在副本实验

[r198 → r206 模块隔离和试启动](../../../research/meizu20-update/nura-lab/trial/README.md)完成 FAT 双启动布局和 12 次 KVM 启动测试。真实启动材料，模拟根及 PID 1，未启动 ARM 内核。保留 r63 的启动链变化拦截。下一步先验证独立救援及候选用户数据隔离，实机分区写入和重启另等用户安排。

## 2026-12-29 · 工具箱 r63 已单独安装，系统仍为 26122801

[整机自检中的保数据升级](../../../scripts/meizu20-update/README.md)直接分析原版三个 ZIP，在本机生成变更清单，无需逐版差分包。兼容时保留本机工具箱。启动环境变化、脚本或配置需要特殊迁移时停止。离线校验不能证明发布者身份。r62 的固定清单方案未上机。

USB SSH 通过临时 APK 工具离线单升 r61 → r63。包 SHA-256 d9c250424cd4db2e262b29612966a9b4a879557841a9f74f52c775c350b9ebb2。未执行包脚本，已重载系统与用户单元、重启原有 ringlight-sensor 并通过 Shell 重新打开工具箱。32 份文件哈希匹配，运行文件与安装文件一致，world 未变，提权自检 58/58 含 IIO。无单独 IIO 入口。临时安装文件已清理。未在手机准备或安排升级，未重启、刷写。

隔离测试使用真实 26122801 → 26122802 和后续模拟构建验证连续升级、回退和用户文件保留。虚拟机使用真实镜像和 ARM64 工具手动调度离线服务验证升级及回退，未测试真机启动链。

## 2026-12-28 · 26122801 首轮验收与恢复问题

[云端镜像 52216662526](https://github.com/RiverKawa271828/Marathon-Shell/actions/runs/52216662526) 对应 9b49c0796，内核 7.4 r206、设备包 r37、Shell r612、工具箱 r60、libcamera r26。三个 ZIP 的摘要、根与 ESP 配对、文件系统和 sparse 往返校验通过。安装时沿用了支持外置 DTB 的 Mu。刷写后曾遇到 USB 枚举错误 -71，后续 USB SSH 已恢复。

**手动挂睡后蜂窝未自动恢复。** RTC 唤醒约 32 秒的 s2idle 后，Wi-Fi 自动恢复。ModemManager 仍在运行，整机自检 58/58，但 qcom-soc 没有匹配的插件，`mmcli -L` 找不到设备，QRTR 服务仍可见。仅重启 ModemManager 后约 11 秒恢复蜂窝注册，IMSA 确认语音可用。未复拨。下次应核对 QRTR 端口探测、插件匹配、调制解调器枚举和 IMS 注册，不能仅凭进程状态判断恢复成功。日常 Doze 策略未改。

- 触控、通话、短信、Wi-Fi、NFC、触感、指纹、灯效、GPS、红外和主摄、广角、前摄拍照通过初测。未逐路验证通话和挂睡后指纹解锁。蓝牙仅验证扫描，未配对。Deckard 启动完成，未验证应用交互。
- 5E9 通过 libcamera 直接预览和拍照，640×480 视频经 Iris H.264 分段编解码通过。PipeWire 两次报 Resource busy，直连录制超时，仍需查占用。H.265 不限速往返存在尾帧缺失，实时输入三轮均为 60/60。
- 内核补丁覆盖 GT9916、ramoops、WoW 挂睡和 MHI 恢复错误返回。尚未验证 panic 留存。工具箱离线升级方案与试验边界见[升级研究](../../../research/meizu20-update/README.md)。

## 2026-12-28 · Marathon 对齐 Nura r203，待云构建产物验收

首轮云构建解压 iio-sensor-proxy 失败。dcecdc28e 切换到 SHA-512 一致的 Alpine v3.24 镜像。验收依据见 [Nura 验收清单](NURA-ACCEPTANCE-20261228.md)，两套系统的结果须分开记录。

- Marathon 内核包 r203 保留既有源码归档，先补共用树 0de406b26aa6 和 515d2a7d9feb，再用 0006 修正 GPIO96 低有效并加入 0016 红外。两边补丁涉及文件和最终配置已在宿主对拍。换机前核验实际 DTB、EFI、模块、根 UUID 和 Mu，勿混装 Nura 产物。
- 设备包 r37、Shell r612、工具箱 r54（9cc9008）、ModemManager r6、libcamera/IPA r26 和 gst-iris-meizu20。优先测开机色块、CSPL、双向通话和挂断恢复。机型级 voice-tx.cal 已随设备包入仓，CI 校验 SHA-256。再验 5E9 白纸和红蓝、GN5 对焦、Iris VP9/AV1 首帧、NFC 重贴、红外停止、灯效和 GNSS 同帧计数。
- 工具箱只接入红外和只读 NFC，不启动 Plasma 指纹客户端。首启、设置和锁屏继续共用原生指纹圈。保持 USB 连接，在锁定后分开验 RTC、Wi-Fi 和电源键唤醒。确认后台唤醒不误亮，正常闹钟仍亮，短按一次可亮屏，超时及挂睡后能重建指纹验证，PIN 可回退。若 IRQ 不可读，记录权限与原有后台标记判断。不要在挂睡时拔线。

> **2026-12-28 · [Nura 验收清单与实测结果](NURA-ACCEPTANCE-20261228.md)**。含 GPIO96、单按亮屏和指纹恢复，Marathon 待独立复验。

> **2026-12-28 · [Nura 工具箱更新](NURA-TOOLBOX-20261228.md)**。工具仓 9cc9008 已含 NFC、红外和 Plasma 指纹，Marathon 原生圆圈已同步，下一轮核对包源和原生指纹入口。

## 2026-12-28 · 5E9 调色收尾

Nura 在 r25 上现场覆盖 5E9 YAML，保留九个白点和原厂单位矩阵，取 Flyme sm8550_lce_S5K5E9YX04_rear_main 的 gamma15_ipe_v2（0x47，无闪光、DRC 1、lux index 220–340、5350 K），三通道相同，257 点压到 18 点，归一化最大插值误差 0.00685 以内。实际 Flyme 场景选档未确认。Marathon 可参考 Nura 的 s5k5e9yx04.yaml，SHA256 前缀 6820743190bf。Nura r26 配方待构建，手机仍为 r25 加覆盖。

红蓝包装按 RGB 极差中位数记录，主摄 153/143，景深手调第二版 154/118，原厂室内曲线 122/81。红区蓝通道为零占比从 27% 降到 0.4%。分次拍摄，景深偏淡可接受，手调矩阵撤回。本轮到此结束。

## 2026-12-28 · Nura 四摄实拍回执，5E9 GBRG 通过

Nura 实机 libcamera 与 libcamera-ipa 从 r23 升到 r25，现场更新配置，普通用户加载 5E9 独立 YAML。按硬件路径选镜，每路取第 20 帧，间隔超过 10 秒。5E9 日志 Input 2592x1944-GBRG-10-CSI2P stride 3248。同场 GN5 和 5E9 上蓝下红一致，白纸近中性，景深偏紫消失，饱和度低于主摄。3P9 红蓝正常，GD2 前摄室内成像正常。Marathon 可沿用 GBRG 配方，彼端整包待验。下方待拍描述为历史。

> **2026-12-28 · [Nura 红外和 NFC 交接](NURA-IR-NFC-20261228.md)**。SOS 已确认出光。终版前待 Marathon 修复 5E9 景深。

> **2026-12-27 · 灯效**：[七项灯效交接](NURA-RINGLIGHT-20261227.md) 可随 GNSS 合并升级工具箱。呼吸灯组内已同步，峰值和台阶感仍待改善。

> **2026-12-27 · GNSS**：Nura 已实测北斗参与定位、卫星去重及分星座显示。Marathon 移植与验收见 [GNSS 交接](NURA-GNSS-20261227.md)。

> **2026-12-27 晚 · 通话同步请求**：Nura 同机实拨已确认上行有声，挂断后媒体恢复。请优先看[通话修复交接](NURA-VOICE-20261227.md)，同步 0015 和两张 TX 校准表。文末此前“上行待查”的记录是修复前基线。5E9 另行跟进。

State after the repo-side pipeline round. Everything below is committed on
branch `meizu20-port`, pushed to the fork
`RiverKawa271828/Marathon-Shell` (`origin` = patrickjquinn upstream,
read-only for us). Strategy summary: **Path B** — Marathon rootfs on
nura's boot chain; see [BRINGUP.md](BRINGUP.md) for the full plan this
implements and [NURA-NOTES.md](NURA-NOTES.md) for the nura facts behind it.

## What exists (commits, oldest → newest)

| Commit | Piece |
|---|---|
| `3c0a1ec58` | the port docs themselves (BRINGUP/BOOT-CHAINS/NURA-NOTES/…) |
| `df42734b2` | `packaging/packages/linux-meizu-meizu20` — kernel apk; nura fork tarball fetched from a GitHub release asset, config byte-identical to nura r181 |
| `a672b24c6` | `packaging/packages/firmware-meizu-meizu20` — nura fw r5 mirror (GPU/ADSP/modem/ath12k/BT/CS35L45/mcfg + CSPL spk/rcv params); blobs are committed (repo practice, cf. q25-connsys-firmware) |
| `ae8929824` | four device-scoped forks: `modemmanager-meizu20` (AFW GNSS patch — stock MM cannot drive this modem's GPS), `iio-sensor-proxy-meizu20` (SSC + rotation-vote), `hexagonrpcd-meizu20` (audiopd/SSC static PDs), `tqftpserv-meizu20` (serves the modem mcfg tree) |
| `2e532d982` | `device-meizu-meizu20` (deviceinfo + lethal-i2c blacklist), `device-meizu-meizu20-marathon` (session/profile/hardware services carried from nura r107), manifests `device.toml` + `socs/sm8550.toml` enabled |
| `e97ebbffb` | pipeline patch `0066` (`MARATHON_IMAGE_LAYOUT=root-only`), `scripts/build-meizu20-image.sh`, `scripts/flash/flash-meizu20.sh` |
| `b2d182cdb` | CI device groups + release-gate branch, power-guard meizu section, `docs/install/MEIZU20.md`, DEVICE_SUPPORT/README rows |

## Verified / not verified

- ✅ `tools/devices/devices.py check` — 10 devices valid (includes the
  generated `device-profile.conf` sha pin).
- ✅ `scripts/ci/check-power-regressions.py` — passes with the meizu
  section (baseline options + WoWLAN/memsleep units asserted by name).
- ✅ 0066 generated against a clean duranium tree with the full series applied.
- ❌ **The apk/image build has never run end-to-end on this machine.**
  The "stale OnePlus-6 duranium tree" named below was a misdiagnosis:
  the blocker was the wrapper's own free-space check pre-creating the
  `duranium/` skeleton, which bootstrap's guard then rejected (fixed in
  09caad986). The deeper blocker this machine cannot fix locally: it is
  **x86_64** and the podman apk builders are native-arch — the first
  compiled package fails with "not available for the target
  architecture". Working local recipes are in the "Local build" section
  below; the kernel apk and the 26-package remainder were moved to a
  pmbootstrap cross queue instead. `--packages-only` works on any arm64
  host or CI as-is.

## The boot contract (do not break)

- `boot_b` = nura's Mu-Silicium **and is never flashed by anything
  here**. Mu reads `\nura\boot.conf` from the ESP (`recovery_a`, 100 MiB
  FAT32), passes the cmdline as LoadOptions and the initramfs via
  EFI_LOAD_FILE2; the DTB is baked into Mu's firmware FV (same kernel
  tree ⇒ same DTB).
- ESP layout: `\EFI\BOOT\BOOTAA64.EFI` (the kernel apk's
  `boot/vmlinuz-efi` — MsBootPolicy only tries the standard path),
  `\nura\boot.conf` (main entry `root=UUID=<root>` + `initrd=\nura\
  \initramfs.img`, rescue entry with no initrd/cmdline → the kernel's
  built-in `root=/dev/sda22`), `\nura\initramfs.img` (the root's
  mkinitfs output). Assembly recipe = nura's
  `nura-meizu-m2381/tools/make-esp-recovery.sh` geometry (mformat `-h 16
  -s 63 -F`), mirrored in `build-meizu20-image.sh`.
- **Two-legs rule**: ESP kernel and rootfs `/usr/lib/modules` must be the
  same kernel apk build; the wrapper compares `kernel.release` from both
  and refuses on mismatch. Flash ESP ⇒ flash the matching root.
- Red lines: write only `recovery_a` + `userdata` (sda22). Never
  `boot_b`/`xbl`/`abl`/`tz`/`modem`/`dtbo_b`/`super`/`modemst*`/`persist`.
  `flash-meizu20.sh` whitelist-enforces this.
- Reverting to nura = re-flash its public r131 ESP + rootfs artifacts.
  No backup is kept by design (owner's choice).

## Device-side bring-up (the human's part)

The owner flashes and tests personally, no backup. Order per
[BRINGUP.md](BRINGUP.md): Phase 0 sanity (phone boots nura) → flash →
Phase 1-2 acceptance (lock screen at 1080×2400, touch, 30 min no
compositor restart, no msm/DSI errors) → Phase 3 GPU/MSAA measurement →
Phase 4 audio (PipeWire round — the SWR chain unit from nura is
deliberately not shipped; amps/sndcard/route units are) → Phase 5
network/modem/GNSS/sensors → Phase 6 suspend → Phase 7 camera → Phase 8
decide on Path C (systemd-boot/UKI, OTA).

Gotchas that will bite: ADSP firmware takes up to ~75 s (audio/sensors/
modem settle after it; greetd holds on the accel barrier); ath12k must
keep WoWLAN (never `rmmod` at runtime); sleep is s2idle only and skips
syscore, hence the watchdog exemptions (base-config's 15 s hw watchdog
is overridden by `60-meizu20-watchdog.conf`); zram runs lz4 fine (CRYPTO
_LZ4=y — nura's lzo-rle quirk does not apply); the two gsm profiles live
in `/usr/lib/NetworkManager/system-connections` so the release gate sees
no baked connections.

## Sourcing rules for future rounds

- Kernel bump: regenerate the tarball
  (`git archive` of `linux-mobile-ports@meizu20-t4b`), attach as a new
  release asset on that repo, update the APKBUILD URL + sha512, bump
  pkgrel. The repo is 6.4 GB — GitHub archive URLs do NOT work for it.
- New patched packages follow the `modemmanager-mtk-ccci` shape:
  device-scoped name, `provides`/`replaces` the stock names, only the
  overlay depends on them. `build-image.sh`'s generic fork builder picks
  up every aport in the overlay's `depends=` — **no per-device block is
  needed**; the base `device-meizu-meizu20` reaches the build via the
  pipeline's device-aport sync.
- CI: `scripts/ci/packages.py` is device-parameterised (default
  jolla-jp2601); `image.yml` branches the gate/artifacts per device in
  exactly two places. `check-release-image.sh` itself is generic.
- Reference trees: `/home/ri/work/pmos_linux/pmos/pmaports` (branch
  `meizu20`; device r107 / kernel r181 / firmware r5),
  `/home/ri/work/linux-mobile-ports` (branch `meizu20-t4b`),
  `/home/ri/work/nura-meizu-m2381` (`script/build-esp.sh` is the ESP
  contract's ground truth), `/home/ri/work/meizu20/` (vendor harvest).

## Why the repo is full of Jolla

Nothing to do with this phone. Marathon revives Sailfish lineage
components — `keel-silica` is "Marathon Silica: Sailfish Silica QML for
Qt 6" (and runs Sailfish apps' QML), `pacific` is the Sailfish-named
browser — and upstream's flagship release device is the **Jolla Phone
JP2601** (MT6858, The Other Half connector → `marathon-tohd`). The whole
release pipeline (`image.yml`, the ci-packages store, the gate, the
carrier userdata layout) was built around it; this port reuses that
pipeline, which is why `packages.py`/`image.yml` were jolla-only until
they were parameterised (default stays jolla).

## Local build on this host (2026-12-07 round 2)

The build host is x86_64 (Fedora kernel) with the ZCode session inside an
Ubuntu-24.04 podman container. Facts that cost hours and must not be
re-derived:

- **Channel**: everything build-ish runs on the HOST through a systemd
  `--user` service unit (`systemd-run --user -p Environment=... -p
  StandardOutput=file:/tmp/x.log`). The agent's shell is the container:
  sudo is fake root there, rootless podman cannot create userns mappings
  at all, and poking podman from inside can kill the session (ZCode
  itself lives in the `ubuntu_lastest` distrobox container). Pin
  `MARATHON_BUILD_DIR=/home/ri/ubuntu/.cache/marathon-build` on the unit
  — both container and host agree on `$HOME`.
- **Kernel apk** (77 MB, `linux-meizu-meizu20-7.3.0_rc6-r0`): built via
  nura's pmbootstrap cross machinery in ~35 min of compile. Recipe:
  git-worktree the nura pmaports (`--detach` — the main checkout owns
  the `meizu20` branch), replace
  `device/downstream/linux-meizu-meizu20/` with this repo's APKBUILD +
  config, seed the locally generated source tarball
  (`git archive --prefix=linux-meizu-meizu20-fork-v$pkgver/` from
  `linux-mobile-ports@75dfc65739a7` — no 270 MB download) into
  `.pmbootstrap/cache_distfiles`, then `pmbootstrap-meizu.sh -p <worktree>
  checksum <pkg> && ... build <pkg> --force` (serial rule: one pmbootstrap
  at a time, host only). pmbootstrap's cross = native clang crossdirect +
  aarch64 buildroot under binfmt; do NOT try to replicate it in podman.
- **26-package queue** (wpewebkit qt6-qtbase mesa libcamera … overlay):
  same worktree trick with all aports staged under `device/downstream/`
  (overwrite stock locations, e.g. `temp/libcamera`), plus a seeded
  `Marathon-Shell-main.tar.gz` (`git archive --prefix=Marathon-Shell-main/`)
  so the tree-sourced aports build OUR commit, not upstream main — the
  container pipeline's fetch would have pulled upstream main and silently
  built the wrong tree. Queue script shape:
  checksum + `build --force` per package, copy every newer-than-T0 apk
  (subpackage apks like `libmm-glib` ride along) into
  `duranium/mkosi.packages/`.
- **The arch trap**: pmbootstrap's arch deduction prefers the NATIVE arch
  for standalone builds of multi-arch aports (`arch="all"`,
  wpewebkit/qt6/mesa all qualify) and produces useless x86_64 apks. The
  queue cfg sets `build_default_device_arch = true`. The podman builders
  have the same trap (native containers); on non-arm64 hosts the wrapper
  exports `MARATHON_PODMAN_ARCH_ARGS` (platform + qemu-static bind) for
  emulation — fine for noarch/small packages, useless for the heavy ones
  (kernel class: use the pmbootstrap path).
- **Mirrors**: apk.static runs under `sudo env -i`; env-var proxies never
  reach it. Current state: user runs TUN global proxy, official dl-cdn
  works. Fallback without TUN: NJU mirror
  (`alpine_custom = https://mirror.nju.edu.cn/alpine/` in the queue cfg;
  ~360 KB/s direct, TUNA/aliyun 403).
- **Reuse**: nura's `.pmbootstrap/packages/edge/aarch64/` gave exactly
  one package (firmware-meizu-meizu20-1-r5, version-identical). Their
  modemmanager/hexagonrpcd/iio-sensor-proxy/tqftpserv builds are the
  stock ones; the Marathon `-meizu20` forks carry the deltas and must
  build. Their cache_distfiles gave hexagonrpcd/iio-sensor-proxy/
  modemmanager source tarballs (version-matched), not libcamera (ours is
  a git snapshot, theirs a release).
- **New repo fixes this round** (all committed on this branch): the
  space-check self-block, gate modes, ESP tool pre-check,
  `MARATHON_PODMAN_ARCH_ARGS`, kernel boot/config (wrapper reads the
  aport config file; APKBUILD now installs it), wpewebkit
  xdg-dbus-proxy makedepends.
- **Open items**: (1) the 26-package queue was still running at handoff
  (`systemctl --user status pmb-marathon-queue`, log
  /tmp/pmb-queue8.log) — verify `mkosi.packages/` has the full set with
  aarch64 apks only (x86_64 ones are poison). (2) The **mkosi bake**
  (stage 4) has never run on x86_64 — mkosi must produce an aarch64
  rootfs, which needs binfmt/qemu-user for the package manager inside
  its build container, and the device config may pin architecture; not
  yet verified. If the bake fights back, the arm64 CI (image.yml,
  workflow_dispatch, device=meizu-meizu20) is the designed fast path.
  (3) Full bake + two-legs check + SHA256SUMS, then BRINGUP.md Phase 0.

## Local build rounds 3-8 (2026-12-07 afternoon, sess 56a7…)

Seven supplemental queues after the first full one. Net result:
**19/26 packages in `mkosi.packages/` (54 apks, aarch64-clean, zero
x86_64 poison)**; the x86_64 support builds of keel-silica and
marathon-shell also landed (repo-only, never copied). Remaining 7,
root-caused with fixes committed, none verified by a green build yet:
**mesa marathon-shell pacific deckard marathon-shipwright-apps
device-meizu-meizu20-marathon postmarketos-ui-marathon**. Queue7 was
stopped 30 s into mesa attempt 1 at the owner's request; rerun with
`scripts/meizu20-pmb-queue.sh` (committed; also staged at
/tmp/pmb-queue15.sh until reboot — same as queue14 plus `--lax`:
buildroot and the native chroot with its 719-pkg mega-install payload
stay warm; caches are hot; mesa ordered first as the longest cold
compile).

Commits this round: `15ee02e52` (hash-comment in quoted list, mesa
rust) → `494a8ffb5` (lib64 pins, cargo target-dir normalize,
bash-completion-dev… wait, bash-completion-dev is round 5; this one:
lib64 + normalize + names) → `e0552d99f` (parser-safe APKBUILD
structure, version-pin relaxation) → `43bdfe75f` (x86_64 mega-install
resolvability: keel-silica arch=all, marathon-shell aarch64 x86_64) →
`19e47778b` (drop dead clang entries — see trap 3) → `f1903b5e8`
(CC=gcc exports, reef CARGO_TARGET_DIR, mesa spirv) → `5aa2b1189`
(mesa clang-dev, marathon-shell dead clang-dev removal).

The pmbootstrap-trap catalog (each cost hours; do not re-derive):
1. **Comments in quoted dep lists** — a `#` line inside
   `makedepends="…"` becomes a literal dependency (`dependency not
   found: #`). Bites abuild. bit us FOUR times, incl. twice by the
   agent.
2. **Indented comments directly above `makedepends="`** — pmbootstrap's
   APKBUILD parser then reads the list as EMPTY (abuild runs with only
   build-base; `cmake: not found`). Keep `makedepends=` column-0 and
   notes in the file header. Verify with `pmbootstrap apkbuild_parse`.
3. **clang/clang-dev in makedepends selects the clang toolchain
   branch** — `init_compiler`'s if/elif then never installs
   gcc-aarch64/g++-aarch64, and the gcc/cc crossdirect shims (ccache
   layer resolves the triplet-named compiler) die. Nothing in our tree
   actually invokes clang. `gcc`/`clang` in makedepends must be dead
   weight unless the package truly links clang libs — mesa 26's clc
   genuinely does (clang-cpp/clangBasic).
4. **Local pmbootstrap patch (UNCOMMITTED, in
   /home/ri/work/pmos_linux/pmos/pmbootstrap)** — pmb/build/init.py
   clang branch now also installs gcc-<arch>/g++-<arch> so clang-lib
   packages keep working gcc shims. Disclose upstream / decide whether
   to keep when pmbootstrap updates. git diff in that checkout shows it.
5. **Versioned deps on tree-local aports crash the build-order walker**
   (`keel-silica>=0.1.0-r21` reaches get_apkbuild unstripped →
   RuntimeError). All relaxed to bare names; version coupling is
   enforced by one tree snapshot → one mkosi.packages set.
6. **cargo/rust in makedepends → init_compiler installs ALL build deps
   into the NATIVE chroot too** (Rust build-script macros). Aarch64-only
   forks must exist as x86_64 apks or every cargo-using dependent's env
   prep dies (apk exit 2). Hence keel-silica arch=all,
   marathon-shell aarch64 x86_64, both pre-built for x86_64.
7. **sccache installs into the buildchroot only on FIRST init** — the
   native chroot is never fresh, so x86_64 (native) cargo builds get a
   dangling RUSTC wrapper. Run those with `--no-ccache`.
8. **Cross cmake/cc-rs pick `cc`, whose shim dies in ccache triplet
   resolution**; the gcc shim execs the real compiler directly and
   works. `export CC=gcc CXX=g++` in build() for cmake/cargo packages
   (marathon-shell, pacific, deckard, shipwright-reef, shoal-pilotd).
9. **Cargo walks up to the workspace root** — pin `CARGO_TARGET_DIR` in
   build() or the binaries land outside package()'s path
   (keel-mcp normalizes; pacific/deckard/reef pin explicitly).
10. **abuild -d (pmbootstrap) doesn't install depends= into the
    buildroot** — soname tracing of deliberately-deleted libs (our
    modemmanager libmm-glib) needs the provider in makedepends.
11. **Alpine's iio-sensor-proxy trigger fails intermittently** inside
    the x86_64 mega-install (`1 error` after 719 pkgs) — flaky, retries
    pass. 3 attempts per package.
12. **mesa 26.2.8 configure chain, in order**: rustc (unconditional!)
    → bindgen → libclc → LLVMSPIRVLib (spirv-llvm-translator-dev) →
    clangBasic/clang-cpp (clang-dev) → …? Each fixed one revealed the
    next; a full configure pass has NOT succeeded yet — expect one more
    round.

Speed vs nura (owner's question): compile throughput is comparable
(qt6-qtbase 34 min, wpewebkit 44 min crossdirect — same recipe), the
wall-clock blowup was failure retries × strict-zap buildroot rebuilds ×
cold ccache × the 4.5-min/719-pkg native mega-install tax paid before
every marathon-shell attempt. Next session levers: `--lax` (skip the
per-package buildroot zap; deps accumulate warm), caches are now hot
for everything already built, and only 7 packages remain.

Next session plan: rerun the 7-package queue (3 attempts each; watch
mesa for one more configure ring), verify mkosi.packages completeness
vs the manifest, then the untested mkosi bake on x86_64 (fallback:
arm64 CI image.yml workflow_dispatch device=meizu-meizu20), two-legs
check + SHA256SUMS, then BRINGUP.md Phase 0 (owner flashes personally).

## Local build rounds 9-12 (2026-12-08 overnight, sess 1a01…)

Rounds 9-12 = queue16/17/18/19+20 relaunches. Net result:
**mesa GREEN — 21 apks in `mkosi.packages/` (75 total, zero x86_64
poison), including mesa-rusticl and mesa-vulkan-nouveau**, i.e. the
whole meson+rust cross chain finally compiles aarch64. Trap 12 is
closed: the full configure pass succeeded. marathon-shell reached the
VERY LAST packaging install (whole cargo workspace + all cmake phases
green, bindgen passed for real) and died only on the touchctl path
(trap 17, fix committed). The other 5 packages died in minutes on a
poisoned buildroot (see infra traps below), not on their own aports.
All fixes are committed; **what remains is ONE clean v4 rerun of 6
packages on the fresh buildroot** (worktree had to be re-staged, see
below).

Commits this round: `0a7bf557e` (queue script exec bit) → `b9ea18f5c`
(mesa cross-file rust — SUPERSEDED, does not work, see trap 13) →
`2f1029812` (mesa rustc PATH wrapper) → `463421516` (queue v2
classify) → `6c5b00447` (linker rewrite + queue v3) → `e5353bafc`
(cargo [env] libclang) → `0a1eb9341` (rustc.sh order in chroot, drop
LD_LIBRARY_PATH) → `36e9fb89f` (proc-macro subtree whitelist) →
`6ab88cdad` (exact-token anchoring + queue v4) → `3a42a6575`
(touchctl arch-tolerant path). Commit count ≠ progress here; several
were dead ends kept for the record — do NOT re-derive from the diffs
alone, read the trap list.

New traps (each cost hours; 13-17 are rust/crossdirect, then infra):

13. **crossdirect presents the aarch64 buildroot to abuild as a NATIVE
    aarch64 build** — no CBUILD, no machine file, meson runs with a
    purely native worldview while compilers are shimmed out. Machine
    files/cross files are structurally unavailable here (commit
    b9ea18f5c is the dead end).
14. **meson invokes rustc directly (never cargo)** — crossdirect's
    rustc.sh contract ("no --target ⇒ compile for the NATIVE arch")
    then silently builds the whole rust subtree as x86_64; it explodes
    far away, at the C++ link (`Relocations in generic ELF (EM: 62)`).
    Fix: PATH wrapper around rustc in build() (mesa): everything gets
    `--target` EXCEPT the proc-macro subtree, which must stay native
    because the x86_64 rustc that executes macros has to load them:
    `--crate-type proc-macro` AND (by exact `" --crate-name X "`
    token!) syn/quote/proc_macro2/unicode_ident/paste/compiler_proc/
    nak_ir_proc. Unanchored patterns false-positive on `--extern X=`
    refs elsewhere in the same command line (bit nil/staticlib).
    Replays of dispatch rules MUST use real captured command lines
    from log.txt, not invented shapes.
15. **crossdirect rustc.sh ORDER patch (chroot-local, session state)**:
    the target branch put its `-Clinker=rust-qemu-linker` BEFORE
    `"$@"`, so meson's later `-C linker=cc` won and cc died under qemu
    relocating /native libs (mesa "Unknown compiler", liblzma spam).
    Reordered to `--sysroot=/usr "$@" -Clinker=...` in chroot_native.
    Re-apply after any chroot_native recreation: `sudo -n bash
    scripts/meizu20-chroot-patches.sh` (also covers 16).
16. **bindgen build scripts dlopen libclang from the wrong arch**: the
    script binary is x86_64 (native branch), libclang resolves from
    the buildroot (aarch64) → `unsupported relocation type 1026`.
    Two-part fix: (a) marathon-shell/pacific build() write a
    `.cargo/config.toml` `[env] LIBCLANG_PATH=/native/usr/lib/llvm23/lib`
    — cargo [env] is the ONLY safe scope; NEVER LD_LIBRARY_PATH there
    (it also reaches aarch64 binaries under qemu → liblzma reloc
    spam). (b) libclang RUNPATH in chroot_native patched from absolute
    `/usr/lib/llvm23/lib` (resolves aarch64 libLLVM in buildroot view)
    to `$ORIGIN:/native/usr/lib:/usr/lib` — re-apply via the same
    script. Probes must replicate the REAL execution shape: a
    bindgen-CLI probe passed while the cargo-build-script shape failed
    (false positive cost a full round).
17. **crossdirect cargo shim appends `--target=$CHOST` to bare cargo
    calls** and its flatten-to-target/release tail runs AFTER an
    `exec` — dead code. Artifacts land in
    `crates/target/$CHOST/release/`; package() must fall back to that
    path (marathon-shell touchctl did exactly this and died 1 install
    before the apk).

Infra traps (cost the overnight):

- **systemd `StandardOutput=file:` does NOT truncate on unit restart —
  it reopens WITHOUT truncation**, so new output overwrites the head of
  the old log in place: stale tails remain, line order scrambles, and
  every line-number or count baseline built on that file goes blind
  (three silent watchers). Queue v4 writes its markers to an
  append-only `~/.cache/marathon-build/queue-markers.log`; watch that.
- **zsh watcher bug**: `$(grep -ac pat f || echo 0)` yields TWO lines
  when there are no matches (grep prints 0, exits 1, echo fires) —
  zsh `[` rejects `"0\n0"` as an integer and the loop spins forever,
  deaf. Use `$(grep -ac pat f 2>/dev/null || true)` and validate the
  expression in the foreground before arming.
- **Stopping a queue unit mid-apk-install leaves root-owned orphan
  apk processes holding the buildroot db lock** (`Unable to lock
  database: Resource temporarily unavailable`, exit 99). `sudo pkill`
  the orphans before relaunch. Worse, the killed transaction can leave
  the buildroot half-upgraded (Qt6 6.11 lib + 6.12 scanner →
  `QtPrivate_6_12_0 symbol not found` at the qml import scan) and apk
  will NOT self-heal — the deterministic fix is to delete
  `chroot_buildroot_aarch64` entirely (umount its binds first —
  `mount | grep chroot_buildroot | sort -r` — else rm hits
  `Device or resource busy`) and let the next run bootstrap fresh.
- The watcher never fires if you forget it watches for markers the
  script only prints on state changes; check `queue-markers.log`
  directly when in doubt.

State after this round: worktree re-staged (30 aports under
device/downstream/, verified byte-identical for marathon-shell/mesa/
pacific incl. today's fixes), buildroot deleted (next checksum
bootstraps it fresh, ~10-15 min), chroot_native INTACT with both
patches (rustc.sh order + libclang RUNPATH) — verify with
`scripts/meizu20-chroot-patches.sh` if unsure, it is idempotent.
mkosi.packages: 75 apks, aarch64-clean. Remaining: marathon-shell
(touchctl fix unvalidated), pacific, deckard, marathon-shipwright-apps,
device-meizu-meizu20-marathon, postmarketos-ui-marathon — all fast
failures last round (1-2 min each) purely from the poisoned chroot.

Next session plan: superseded — see "Local build round 21" below.

## Local build round 21 (2026-12-08 morning)

Rounds-9-12's plan was executed and the environment audits bit back.
Net: **worktree/chroot repaired, queue4 hardened, queue22 running
(marathon-shell since 07:06)**. The 04:07 six-package checksum wipe was
NOT poison recurrence — checksum raced the 04:09 worktree re-staging
(`pmaports.cfg` absent mid-copy). But auditing around it surfaced five
real problems, all fixed:

1. **"chroot_native INTACT" (rounds 9-12) was stale** — the chroot was
   a husk (no /usr; mtime 04:06, before the handoff was written).
   Rebuilt via an init unit: `pmbootstrap chroot --add
   "clang,crossdirect,clang23-libclang" -- true` then
   `meizu20-chroot-patches.sh` — both patches re-applied on the fresh
   chroot (traps 15/16 re-validated from zero).
2. **Fresh-chroot gaps**: libclang.so lives in a SEPARATE package now
   (`clang23-libclang`, not `clang23`); host patchelf doesn't exist
   (rpm) and `sudo` secure_path hides `~/.local/bin` — installed to
   `/usr/local/bin` (x86_64 copy from the container; survives reboot
   unlike the previous /tmp copy).
3. **pmbootstrap 3.11 pmaports rules**: aport dir name MUST equal
   pkgname (the tqftpserv-meizu20 fork sat in `tqftpserv/` — repo
   renamed `1f142b699`), and dirs must be globally unique — the 04:09
   re-staging restored stock `temp/libcamera` + `temp/tqftpserv`
   alongside the overlays; pmbootstrap reports only the FIRST duplicate
   per run, so fix-and-rerun until the parse is clean (both deleted;
   `git checkout -- temp/<pkg>` restores if ever needed).
4. **Fork-as-stock staging is load-bearing and was LOST**: marathon-
   shell / postmarketos-ui-marathon depend on GENERIC `modemmanager` /
   `iio-sensor-proxy`; pmbootstrap resolves deps by exact pkgname and
   the stock temp/ aports carry the same pkgver, so the unpatched stock
   aport builds and the meizu forks never do (device-meizu-meizu20-
   marathon depends on the four fork NAMES, so both must exist).
   `queue4` now re-stages idempotently EVERY run
   (`stage_fork_as_stock`): fork content into the stock dir, pkgname
   =stock, pkgrel above stock's (modemmanager 3 > 2,
   iio-sensor-proxy 9 > 8), provides/replaces lines dropped.
5. **Tree-sourced renames keep biting**: keel-mcp is a THIRD
   `$pkgname-$pkgver.tar.gz` rename of the Marathon-Shell main archive
   (pacific's is `pacific-0.1.0.tar.gz` — 0.1.0, not 1.0.0). queue4 now
   seeds from EVERY overlay APKBUILD referencing the archive.

Also fixed: device-meizu-meizu20-marathon's APKBUILD listed
`device-profile.conf` which NEVER existed in git (checksum died:
"sha512sum: can't open"). Added with BRINGUP.md values —
`GPU_STACK=mesa-freedreno`, `GLES_LEVEL=3.2`, MSAA 0 until measured.
`device-zinwa-q25-marathon` and `device-hackberrypi-cm5-marathon` have
the same missing-file bug (not in this queue; fix before building them).

New traps (18-22):

18. pmbootstrap 3.11: dir name == pkgname enforced; duplicate dir
    names error one-per-run.
19. `pmbootstrap chroot --add` takes ONE comma-separated string —
    `--add a b` runs `b` as the in-chroot command (exit 127 mystery).
20. libclang split out of `clang23` into `clang23-libclang`; a fresh
    native chroot needs it explicitly before the trap-16 RUNPATH patch.
21. Host /tmp evaporates on reboot (seed tarball, patchelf copy);
    durable homes: `$HOME/.cache/marathon-build/` + `/usr/local/bin`.
22. DNS-outage windows kill fetches wholesale ("bad address" en
    masse); TUN proxy remains user-managed — github/f-droid (deckard's
    pinned sources + microg/f-droid apks) stay unreachable without it,
    dl-cdn/NJU/deb.debian.org recover on their own.

Commits: `1f142b699` (tqftpserv dir rename) → `a1c199caa` (seed all
three names) → `100c5a37a` (fork-as-stock staging + universal seed +
meizu device profile).

queue21 verdict (07:06 context): marathon-shell/pacific/deckard/
device-marathon died on the DNS window or the staging/seed gaps above;
shipwright on x86_64 qt6-qtbase fetch (same window); postmarketos-ui on
keel-mcp fetch (same window, keel-mcp being tree-sourced — now seeded).
queue22 relaunched 07:06 with fixes; contract unchanged (one attempt
per package, rerun whole list on flakes). deckard is expected to stay
red until the TUN proxy is back (github/f-droid fetches). Next: on
QUEUE DONE → verify mkosi.packages vs manifest → mkosi bake on x86_64
(never run; fallback arm64 CI image.yml workflow_dispatch
device=meizu-meizu20) → two-legs check + SHA256SUMS → BRINGUP.md
Phase 0 (owner flashes personally).

## Local build round 22 → pivot to arm64 CI (2026-12-08 midday)

queue22 ran with the round-21 fixes and still went 0/6 (deckard as
expected without TUN; marathon-shell on a gdbm DNS flake; pacific +
shipwright on a real x86_64 qt6-qtbase packaging bug — fixed
`8283e95cc`: qt's user_facing_tool_links.txt carries ABSOLUTE names in
native builds, join → "$pkgdir/usr//usr/bin"; device-marathon's
checksum now passes). Then the storm's full damage surfaced and the
local route was abandoned mid-repair:

**Storm damage, complete inventory (supersedes round 21's list):**
- local repo `.pmbootstrap/packages/edge/aarch64/` wiped to 11 apks —
  the round 2-12 builds (kernel 77 MB, qt6 stack, mesa 21, wpewebkit…)
  are gone from it. `mkosi.packages/` (75 apks) was the only copy.
- kernel source seed gone from `cache_distfiles`; round 2's kernel apk
  gone from the repo → device-marathon's dep chain re-downloaded the
  pinned GitHub Release asset (correct content, wasteful).
- **the round-2 pmbootstrap signing key (pmos@local-6aaed2ab) is
  permanently lost** (lived in config_abuild, regenerated 6b172ec8 at
  the 06:10 buildroot bootstrap). apk-tools 3 (3.0.11) rejects every
  harvest apk: "UNTRUSTED signature".
- Repair attempts, all dead ends (don't re-derive): re-signing
  (abuild-sign appends a second .SIGN member; apk3 fails a package if
  ANY signature member is untrustworthy), stripping the stale member
  with python tarfile (PAX re-serialization breaks apk3's strict
  container: "file format is invalid or inconsistent"), strip+resign
  orders — same. `--allow-untrusted` is NOT plumbed through
  pmbootstrap's index_repo. **The 75 harvest apks are unrepairable;
  worse, my strip pass damaged the mkosi.packages copies in place with
  no pristine backup (74 files, my mistake — never mutate deliverables
  without a backup).**

**The pivot (owner's call: "本地应该是很难跑通，转云端构建"):**
- Upstream Marathon-Shell was 47 commits ahead: deckard r62→r65
  RELEASED on main (release-key images, deckard-images r2), **Qt
  6.12.1** (Alpine edge moved), qt6-qtdeclarative AOT fix, keyboard/
  switcher/compositor/notification fixes, pacific WebKit UA. Merged
  into meizu20-port: ONE conflict (deckard APKBUILD pkgrel/commit —
  took upstream r65), our fixes all survived (touchctl fallback,
  usr//usr strip fix, device-profile.conf, queue scripts).
  Merge commit `809fd21ed`, pushed to the fork.
- pmbootstrap upstream (3.13.0, 17 commits) = Nura rebranding + type
  cleanups, NO apk3 signature/index fixes — deliberately NOT synced.
  pmaports stock is 501 commits behind — deliberately NOT synced
  (version drift would force rebuilding everything the harvest used to
  cover; sync at the next milestone, deliberately).
- **image.yml workflow_dispatch device=meizu-meizu20 dispatched on the
  fork (run 47953166435)** — ubuntu-24.04-arm hosted runners, full
  package fan-out (store cache hit first). This is the designed route;
  the local x86_64 cross-build state stays poisoned and is NOT to be
  revived for image production. Future local cross-builds need a fresh
  bootstrap + rebuild, or harvested CI artifacts.
- gh on the host is authenticated as RiverKawa271828; the container
  shares `$HOME=/home/ri` only up to `/home/ri/ubuntu` (container
  $HOME differs!) — use `GH_CONFIG_DIR=/home/ri/.config/gh` for gh
  from the container.

Next: on CI green → download the image artifact → two-legs check +
SHA256SUMS → BRINGUP.md Phase 0 (owner flashes personally). If CI red:
read the failing job log (`gh run view 47953166435 --log-failed`),
fix on meizu20-port, re-dispatch — that loop is now the mainline.

### Round 22 addendum — CI first-run diagnosis (fix next session)

Run 47953166435: three meizu-only jobs (linux-meizu-meizu20,
meizu-forks, meizu-small) failed in ~120 ms at the composite action's
"Look up the store" step (`__self.store`); all upstream groups
including qt6-qtdeclarative/wpewebkit are building fine. Root cause
found, fix not yet applied:

`packages.py key` requires `key <group> <device>` (device defaults to
jolla-jp2601), but `.github/actions/build-package/action.yml`'s store
step calls `packages.py key "$GROUP"` with NO device — jolla groups
resolve, meizu groups sys.exit("no CI groups for ..."). The meizu
groups have never run on CI (empty store assets confirm first run).
Workflow-level `env: DEVICE` (image.yml line 29) should propagate into
composite steps — the fix is one line in the action:
`packages.py key "$GROUP" "${DEVICE:-jolla-jp2601}"`; verify DEVICE is
visible inside the composite step when applying (the matrix step sets
it per-step, suggesting the author didn't trust workflow env).

Also note: the run was left to finish — every SUCCESSFUL group uploads
its store asset, warming the cache so next session's re-dispatch is
cheap. Next session agenda: apply the one-liner → re-dispatch
image.yml device=meizu-meizu20 → loop on any further failures
(`gh api repos/.../actions/jobs/<id>/logs` works mid-run for completed
jobs) → green ⇒ artifact = image, then BRINGUP.md Phase 0.

### Round 22 final — run 47953166435 completed (conclusion: failure, as diagnosed)

16/19 package jobs GREEN including marathon-shell, pacific, shipwright-
reef, deckard, qt6-qtbase 6.12.1, qt6-qtdeclarative, keel-silica,
libcamera, modemmanager, wpewebkit-era stack — the ci-packages store
grew 7 → 18 assets, so next session's re-dispatch (after the one-line
action fix) only rebuilds the three meizu groups plus the image job.

## First flash (2026-12-09, round 23) — image meizu20-duranium-20261209-f043aec

Run 48203286174 (f043aecd7) was fully green (19 jobs, release gate all
PASS). The owner flashed `esp.img` → recovery_a + `root.ext4` →
userdata (boot_b/Mu untouched). The first boot stopped in the pmOS
initramfs **debug shell** — reachable on USB NCM as telnet
`172.16.42.1:23` (dropbear not running there; :22 refused; the serial
bridge on that port is slow, ~1 KB/s — keep probes small). Fixes from
that boot, committed this round:

1. **fstab / mkinitfs 3.x empty-fstab guard (root cause of the debug
   shell).** The mkosi rootfs ships `/etc/fstab` as template comments
   only; mkinitfs 3.12.9 mounts root, reads fstab, and on "no
   non-comment content" assumes an old-style separate-/boot install:
   30 s polling for a `pmOS_boot`-labeled partition (the black-screen
   window), then `fail_halt_boot()` → debug shell, forever. This
   layout has no boot partition, so it fired on every boot. Fix:
   `build-meizu20-image.sh` writes the root line into `ROOT_RAW` via
   debugfs before finalization — **rm + write** (debugfs write refuses
   to replace an existing file, tested e2fsprogs 1.47) — and gates on
   a cat-back grep of the content; the post-move `e2fsck -fn` covers
   fs integrity. The same line is needed by any mkosi + mkinitfs 3.x
   single-partition image on a Mu/ESP no-boot-partition chain.
   Live-verified on device by nura (fstab written from the initramfs
   shell, boot advanced to systemd); that device-side write regresses
   on reflash, hence the build-side fix.
2. **Sensor stack never started.** The image had the
   iio-sensor-proxy daemon but NOT its unit (fork's `-systemd` split)
   or sensor udev tags (`-udev` split) — violating the fork's own r15
   deploy rule "main+systemd+udev always together". The unit carries
   no `[Install]` section and upstream ships no D-Bus activation file
   either (verified against `data/meson.build` 3.9): static
   enablement IS the activation path. Without the unit,
   sensors-ready's `systemctl restart iio-sensor-proxy` no-ops, the
   accel barrier eats its 300 s timeout before every greetd start.
   Fix: overlay `depends` on the two subpackages and links the unit
   into `multi-user.target.wants` directly (pkgrel 4).

**Still open — problem 2 of the first boot:** with the initramfs past,
multi-user never completes (devshell After=multi-user never listens on
:23; screen stalls around hexagonrpcd; greetd/graphics never appear;
ping fine). nura's static audit of the image cleared firmware,
unit shapes, users, udev rules, journald console forwarding and
default.target; the wedge is runtime. Evidence route: the image
journal is persistent (`/var/log/journal`); boot with `pmos.debug-shell`
appended to the ESP boot.conf cmdline, then from the initramfs shell
`mount /dev/sda22 /sysroot && journalctl -D /sysroot/var/log/journal
-b -1 --no-pager | tail -100`. Prime suspect (nura's): the cam-rpmh-hang
family — early udev coldplug of the camera chain wedges RPMH/icc and
freezes UFS, leaving an unkillable D-state oneshot (grow-rootfs,
dsp-mount) in the multi-user transaction. **Image dispatch is held**
until that root cause lands: a new image today would still wedge. Note
the `scripts/` edit busts the marathon-shell group's cache key (that
group rebuilds, ~40 min, on the next dispatch).

Commits this round: fstab fix, sensor-stack fix, this handoff section.

### Problem 2 resolution (2026-12-09, journal evidence via nura)

The screen stall ("stuck at hexagonrpcd") was `meizu-sensorspd`
crash-looping every 3 s on the missing `/dev/fastrpc-adsp` — a symptom,
not a cause. The journal gave two independent root causes, both on the
Marathon side:

1. **systemd ordering cycle → multi-user.target never completed.**
   `marathon-shell-oom.service` (WantedBy=multi-user, After+Wants=
   greetd) × `meizu-touch.service` (After=multi-user.target, Before=
   greetd.service, the nura-designed barrier shape) = cycle:
   multi-user → oom → greetd → touch → multi-user. The journal showed
   "Unable to break cycle starting with multi-user.target/start" 12+
   times and `Reached target Multi-User System` **zero** times — every
   job in the loop (greetd, touch, oom) was dropped, so graphics never
   started and devshell (After=multi-user) never listened on :23.
   Fix: the oom sidecar is a 5 s poller and needs no ordering — both
   edges removed from `marathon-shell-oom.service` (the unit's own
   comment said "not strict"; the cycle is the reason why).

2. **of-modalias platform modules never modprobed → ADSP never up.**
   Journal: zero remoteproc/pas/fastrpc kernel lines (ath12k, PCI, did
   load — 8 min in, on the wedged timeline). The image is healthy
   statically: `modules.alias` has the sm8550-adsp-pas entries,
   `modules.dep`/`fastrpc.ko` (drivers/misc) present, ADSP firmware
   complete, modprobe.d blacklists are the r69 shape (i2c_qcom_geni +
   qcom_hv_haptics only, pas NOT blacklisted). nura manually
   `modprobe`d qcom_q6v5_pas in the debug shell: ADSP up in 0.5 s,
   `/dev/fastrpc-adsp` created — kernel/DT/firmware/modules all fine.
   nura's own boots load PAS through udev coldplug before any service
   (r69 note); ours does not, and the difference is runtime userspace.
   Ruled out statically: blacklists, alias/dep indexes, module
   presence. Remaining suspects for the live round: udev-trigger/kmod
   behaviour in the mkosi image (compare `udevadm monitor` + `lsmod`
   against nura's line). The oom fix above is what makes the system
   bootable for that comparison (devshell opens at multi-user).

3. **curl was missing** — `meizu-gnss-xtra.service`'s ExecStart shells
   out to `curl` and failed every 30 s. Fix: `curl` added to the
   overlay depends (pkgrel 5).

Also noted (non-fatal, same early-firmware-request family nura knows):
`msm_dpu: a740_sqe.fw failed -2`.

### On-device round 2 (2026-12-09 afternoon) — desktop reached, both
### remaining defects root-caused and fixed live + in repo

With the cycle fix live-patched into the flashed rootfs (the esp-debug
ESP + initramfs telnet flow: flash an ESP whose boot.conf main-entry
cmdline carries `pmos.debug-shell`, telnet 172.16.42.1:23 in the
initramfs, `mount /dev/sda22 /sysroot`, patch, `umount`, then
`pmos_continue_boot` — a ~30-line python telnet driver against the
mkinitfs debug shell does all of it; beware two telnetd quirks: a
closed socket kills the shell and any un-executed pasted input, and
session slots accumulate until reboot),
the phone reached **multi-user → devshell → greetd → desktop** in one
session. The journal + live probes closed the ADSP question and found
one more boot blocker:

- **ADSP autoload root cause (defect ② closed):** mkinitfs 3.12.9
  ships `/usr/lib/modprobe.d/no-firmware.conf` into the ROOTFS, and its
  list now includes `blacklist qcom_q6v5_pas`. udev coldplug loads by
  alias and silently skips blacklisted modules, so ADSP/mpss/cdsp never
  started; PCI (ath12k) loads fine — exactly the observed asymmetry.
  Manual `modprobe qcom_q6v5_pas` (by name — blacklist does not apply)
  brought ADSP+modem+cdsp up in seconds with `/dev/fastrpc-adsp`
  appearing and sensorspd leaving its crash loop. Fix
  (`meizu20-remoteproc.conf`, modules-load.d): name-based load at
  sysinit, earlier than every device service — nura's r69 posture.
  nura's own bakes predate this mkinitfs list, hence the divergence.
- **greetd crash loop → "greeter exited without creating a session":**
  the shell died pre-first-frame with `Could not open display` — the
  string lives in `libqeglfs-x11-integration.so`: without a pinned
  integration, Qt's eglfs auto-detection picked the X11 one under
  greetd's environment (manual runs picked KMS and rendered fine —
  QML/QML splash confirmed the whole GPU/KMS chain healthy as root AND
  as user). Fix: `QT_QPA_EGLFS_INTEGRATION=eglfs_kms` in
  `meizu20-shell-session` — every other device session script in the
  repo already pins it; ours was the only one missing it.
- **Result:** desktop on screen (owner-confirmed). The suspected kernel
  panic/"reboot loop" during the session was actually the USB gadget
  switching away from NCM when the session started (marathon-usb-mode's
  MTP handover) — the devshell/NCM debug channel is unavailable while a
  session is up. No `Oops/panic` lines in the journal.
- **Live fixes now on the device rootfs** (regress on reflash; all
  landed in-repo as well): fstab (nura's earlier), oom ordering sed,
  meizu20-remoteproc.conf, session integration pin, xtra timer mask.
  The ESP is still the debug variant: **cold boots stop in the
  initramfs shell** until the original esp.img is flashed back or the
  next image replaces it; pmos_continue_boot releases such a boot.
  The initramfs busybox telnetd also accumulates sessions — a flaky
  :23 after many probes clears on reboot.

Next image dispatch (cd10d71ca or later) carries every fix; expected
first-boot residual is only the accel barrier's 300 s wait (proxy unit
rides with the image) and the DSI early-firmware-request noise.

### Session outcome + deferred items (owner direction, 2026-12-09 evening)

**Owner direction: development is Marathon-side from here; nura's side
is not being pushed further — pull reference material from nura's trees
instead (pmaports `meizu20` branch, linux-mobile-ports `meizu20-t4b`,
nura-meizu-m2381). The desktop boot path is the priority; peripheral
porting polish comes later.** Dispatched run 48306465516 (b4f36f04e)
carries every boot fix; on completion, flash its esp.img + root.ext4 and
the cold boot should reach the desktop cleanly (no debug shell — the
image's ESP carries no pmos.debug-shell, no live-patch dependency).

Live-proven on the flashed rootfs before the dispatch: accel + proximity
registers came up after tagging fastrpc devices `ssc-accel ssc-proximity`
(90-meizu20-fastrpc-sensor-types.rules, from nura main's
postmarketos-base-ui, absent from the duranium base-ui snapshot).

**Next session agenda (owner-set): #1 WiFi adaptation. DONE 2026-12-10**
— root cause confirmed live and fixed in-tree; see the WiFi entry below.
Still to verify once the image with the fix is flashed: scan/connect from
the shell UI and s2idle sleep survival (nura r55-r57: sleep survives
association only with `meizu-wowlan.service` enabled — carried and
enabled in the overlay preset already; the unit's device dependency was
renamed wlan0→wlp1s0 for Marathon's predictable naming). Then torch
mirror, then the rest of the deferred list.

Deferred (verified root causes, fixes NOT yet built — reference this
when picked up):
- **WiFi (FIXED 2026-12-10, live-verified)**: the image shipped
  NetworkManager without any supplicant — NM logged "Failed to D-Bus
  activate wpa_supplicant service" every 10 s and the radio stayed
  unusable in the UI (upstream marathon-image gap, jolla carries it
  too). Fix landed: marathon-base-config depends now carries
  `wpa_supplicant wpa_supplicant-systemd` (+ explicit
  `networkmanager-wifi wireless-regdb` so the NM Wi-Fi device plugin
  can't silently drop out of an install_if reflow). Live verification
  on the flashed b4f36f0 rootfs (sideloaded Alpine edge apks, manual
  tar extraction — the duranium image ships NO apk runtime):
  D-Bus activation spawned `/sbin/wpa_supplicant -u`, NM took wlp1s0
  managed (`supplicant interface state: internal-starting ->
  disconnected`, P2P device created), `iw scan` = 30 BSS, wowlan
  magic-packet armed. Residual UI-side verification: connect + DHCP +
  sleep survival.
- **Boot slowness root-caused AND fixed (2026-12-10)**: 10min43s boot
  (graphical @7min35s) = mkinitfs 3.12.9's no-firmware.conf lands in
  the ROOTFS /usr/lib/modprobe.d and deny-lists `qcom_q6v5_pas`. Both
  loaders honor it: udev coldplug skips blacklisted alias-loads
  silently AND systemd-modules-load (257+) refuses modules-load.d
  entries that are kmod-deny-listed ("Module 'qcom_q6v5_pas' is
  deny-listed (by kmod)" in the journal — the cd10d71ca modules-load.d
  fix was ineffective as shipped). Result: zero remoteprocs → ADSP
  dead → sensorspd crash-loop, meizu-sndcard-bind burned its full
  180×2s budget gating graphical.target, meizu-gnss-qrtr-wait timed out
  gating multi-user, modem never booted (manual `echo start` brought it
  up). Fix: the overlay post-install now writes an EMPTY
  /etc/modprobe.d/no-firmware.conf shadow — kmod merges modprobe.d dirs
  in /etc > /usr/lib order and deduplicates by basename (verified live
  with `modprobe -c`), so the package-owned file is nullified without
  deletion and survives mkinitfs reinstalls; nura posture restored (PAS
  probes at coldplug before every service). meizu20-remoteproc.conf
  stays as the deterministic early load (now actually effective).
  Live-verified with the shadow applied: modprobe brings
  adsp+cdsp to running, fastrpc nodes appear, sensorspd recovers,
  card MEIZU20 binds, modem boots. Full-boot timing post-fix still to
  be captured on the next clean boot.
- **ABL slot-state vigilance (opened 2026-12-10)**: after a
  `systemctl reboot` the device dropped into an unresponsive/black
  state; host `lsusb` showed `18d1:d001` (fastboot) — the classic ABL
  trial-counter-exhausted fallback, but the owner force-cycled before
  that was confirmed and could not verify the mode. qbootctl-meizu.service
  (`qbootctl -m`, marks successful in the boot_x GPT attrs) IS carried
  and enabled in the overlay, so if this recurs, first check on device:
  `systemctl status qbootctl-meizu`, run `qbootctl -m` by hand (exit
  code), and compare `qbootctl` slot-attr dumps — the marking may be
  failing silently on the Marathon rootfs. Recovery from fastboot: host
  `fastboot reboot`.
- **Torch**: the shell's `find_led` (crates/marathon-shell-native/src/
  flashlight.rs) matches names containing "flash" and picks the first
  sorted match — `white:flash`, which on this device is the pm8550
  PHYSICALLY DEAD channel (the lamps are fed by the SY7808 boost, see
  nura's meizu-torch-mirror.sh notes). Real LEDs = `white:flash_1/_2`,
  brightness 17 = 300 mA stock clamp; live-tested writing them directly:
  torch lights. Fix = port nura's torch-mirror poll service (sans the
  ringlight-boot interlock, which is nura-boot-animation-specific) into
  the overlay.
- **NCM/debug channel during a live session**: marathon-usb-mode hands
  the gadget to MTP once the session starts — the devshell/NCM channel
  exists only pre-session (or in the initramfs). WiFi (once supplicant
  lands) restores an in-session path; sshd is enabled from Marathon's
  developer settings (owner set password, login = `user@172.16.42.1`).

### Recovery takeover (2026-12-11)

Device inspection over USB Telnet confirmed the b4f36f0 root UUID,
mkinitfs 3.12.9 and an intentional `pmos.debug-shell` stop from the
debug ESP. The root fstab is already populated, and the live root still
has the sideloaded supplicant. The live `/etc/modprobe.d/no-firmware.conf`
is empty, so it is still running the broad unblacklist experiment.
Recovery test: keep the debug ESP and the existing root, back up the
empty file, and derive a shadow from the installed vendor file by
removing only the PAS blacklist entry. Continue into systemd and
measure target times, remoteproc states, shell startup, and Wi-Fi.

- The PAS-only trial was applied on the phone and read back. Continuing
  from the debug shell did not produce a visible desktop or a reachable
  runtime shell before the owner forced a restart. The persistent journal
  had no new boot entry, and pstore was empty. This does not identify the
  point at which initramfs or userspace stopped.
- For the desktop baseline, the PAS-only shadow was moved to
  `/etc/modprobe.d/no-firmware.conf.pas-only`; the empty trial backup
  remains beside it. The stock `/usr/lib/modprobe.d/no-firmware.conf` is
  effective again, including the PAS blacklist. The supplicant sideload
  was kept so this changes only module policy.
- Fedora enumerates `18d1:d001` as Meizu's postmarketOS CDC-NCM gadget,
  despite the USB ID database describing it as Fastboot. Host
  `fastboot devices` was empty. After releasing the debug shell, the
  host saw NCM transmit watchdog timeouts. A host-side USB reset then
  failed with enumeration error -71. Check `ip route get 172.16.42.1`
  before trusting probe results: when the gadget is gone, FlClash can
  accept TCP connects that never reached the phone.

A fresh debug-shell session narrowed the common failure to the real
rootfs. `e2fsck -n` on userdata returned 0. The stock b4f36f0 image
has `/sbin -> usr/bin` and `/usr/sbin -> bin`, but the phone's `/sbin`
was a directory with exactly four supplicant executables, matching
the December 10 manual APK sideload. `/usr/sbin/init` still reached
systemd 263~rc2, while `/sbin/init` was absent. The shipped mkinitfs
3.12.9 `init_2nd.sh` passes `/sbin/init` to `switch_root` regardless of
the kernel's `init=` argument. That explains why neither blacklist
variant produced a new persistent journal entry.

The phone's merged /usr path has been restored. The four binaries
were copied and byte-compared under `/usr/bin`, the old directory was
saved as `/sbin.before-usrmerge-repair`, and `/sbin -> usr/bin` was
recreated. A chroot invocation of `/sbin/init --version` returned
systemd 263~rc2. The next `pmos_continue_boot` brought up the NCM
IPv4 link and an SSH server, confirming that the device entered
userspace. The release gate now checks both init paths. For live
sideloads, extract to a staging directory, then copy individual
files from the staged `sbin/` to the target's `usr/bin/` while
preserving the top-level symlink. The image recipe already stages
the supplicant as a package dependency.

Once userspace was reachable, the ESP's `nura/boot.conf` was backed up
to `boot.conf.before-desktop-trial`. Its SHA-256 matched the local
debug ESP before editing. The normal b4f36f0 entry is now the default,
the original rescue entry remains, and the Mu boot menu also offers
`Marathon USB debug shell` (hold Volume Up on startup). The updated
file was verified after unmount and remount. Linux exposes
`recovery_a` as 4096-byte logical sectors but the FAT geometry uses
512-byte sectors; a temporary `losetup --sector-size 512` mapping made
it mountable without changing either format or partition.

The repaired debug-ESP boot reached multi-user and opened the Marathon
greetd session. The journal recorded DRM master, DSI enabled with
brightness 1184, and a successful PIN unlock. Boot ID
`89e31588-c8dd-47a8-a77e-3143547b10dd` reached switch_root at kernel
uptime 98.4s (including the manual debug-shell wait), multi-user at
191.0s and greetd at 383.1s. The accel barrier ran from 101.1s to
383.1s and released the session at timeout. The full-stock blacklist
deliberately remains the active baseline during normal-entry
verification. `qbootctl-meizu` exited 0 and the journal confirms it
marked slot B successful.

Normal-entry reboot passed on the same userdata (boot ID
`d536074d-002a-42f0-ab44-d9e2eea3935f`). `/proc/cmdline` selected
`marathon.entry=0` without `pmos.debug-shell`, multi-user was active
at kernel uptime 94.9s, the shell acquired DRM at 287.1s, and the
owner's PIN unlock was recorded at 294.2s. The device was left in
the Marathon session. The sensor wait accounts for about 282s of
this boot, and the sound-card bind was still running when the
desktop appeared. The next isolated adaptation test is PAS-only
with the repaired merged /usr in place, comparing accel and audio
readiness against this known-good desktop baseline. The current
supplicant is retained. On the normal boot, wlp1s0 reported an
association and both IPv4 and IPv6 addresses, with NetworkManager
and wpa_supplicant active. Suspend survival remains unverified.
Nura and the kernel source trees were used read-only.

### PAS-only boot comparison (2026-12-11)

Test the same boot entry, kernel, rootfs and user session. Enable only
the existing PAS-only rootfs shadow and keep all other firmware
blacklists effective. Measure ADSP start, actual SSC accelerometer
readiness, ALSA MEIZU20 card registration, greetd/DRM and graphical
target against the full-blacklist boot. The USB debug entry remains
available to remove the shadow if this boot regresses.

PAS-only reboot `a9912ff2-84fb-49fa-adb8-c93678a3c818` passed through
the normal ESP entry. ADSP was up at 3.43s, the IIO proxy re-announced
at 29.15s following an SSC accelerometer sample, and the accel barrier
passed at 30.83s. Greetd acquired DRM at 95.88s and the MEIZU20 card
attached at 97.09s on bind round 1. With the full blacklist, ADSP and
the sound card were absent and the sensor barrier timed out before
DRM acquisition at 287.12s. Nura r69 is the comparable early-PAS
posture, but Nura's published ~27s graphical time is from its own
image and services.

The PAS-only trace exposed a second wait. The flashed b4f36f0
`meizu-wowlan.service` still wanted Nura's `wlan0.device` and waited
until 93.06s for that nonexistent interface. The actual Marathon
interface was `wlp1s0`. For the second test, install the repo's
WoWLAN unit with the correct device name and keep the PAS policy,
kernel, initramfs, and other units fixed. The original WoWLAN unit
is retained on the phone as `meizu-wowlan.service.before-ifname`.

Final normal-entry reboot `aa1c3761-f2f7-42a3-b7b5-5f74c1205148`
passed. The running command line had no `pmos.debug-shell`. Times
below are kernel monotonic times from the same phone and image.

| Event | Full blacklist | PAS only | PAS + correct WoWLAN netdev |
| --- | ---: | ---: | ---: |
| ADSP up | absent | 3.43s | 3.72s |
| SSC accel barrier passed | timed out at 286.26s | 30.83s | 30.91s |
| MEIZU20 ALSA card attached | absent while desktop started | 97.09s | 28.94s |
| multi-user.target active | 94.94s | 93.92s | 25.71s |
| Marathon acquired DRM | 287.12s | 95.88s | 32.22s |
| graphical.target active | later than first frame | later than first frame | 61.01s |

The final test reported `HasAccelerometer=true`, a `MEIZU20` ALSA
card, active greetd with a Marathon process and enabled DSI/backlight.
The `wlp1s0` WoWLAN unit enabled the magic-packet trigger, and Wi-Fi
associated with both IPv4 and IPv6. The roughly 30s between desktop
and graphical.target was spent in `meizu-power-config.service`'s
uclamp setup, after greetd had started. Nura's pmaports and kernel
were read-only references. The Marathon overlay revision was bumped
to r8 to distinguish the PAS-only source from the earlier r7 broad
shadow. Both fixes were validated on the existing image with live
files, not a newly built APK.

## 与 Nura 的对齐盘点（2026-12-11）

Marathon 在机为 b4f36f0 镜像加真机修复，使用 7.3.0 内核和现有
Mu/ESP。Nura 参照其 2026-12-10 的 r184 / device r113 记录。
以下状态按功能实测填写，内核修订和发行包仍各自独立。

| 子系统 | Marathon 已有证据 | 距 Nura 验收还差什么 |
| --- | --- | --- |
| 启动链、存储、调试 | 复用 Mu、ESP、UUID 根分区、USB NCM，正常入口已重复进桌面。slot B 标记成功，Mu 菜单保留 USB 调试入口。 | 用新烤制镜像复现，验证出厂状态和恢复路径。 |
| 显示、触控、GPU | DSI-1、背光和 DRM 正常，Marathon 图形会话与 PIN 解锁实测，Goodix 定向绑定成功，renderD128 可用。 | 多档刷新、自动亮度、熄屏唤醒、长跑帧时间和 UBWC 实测。 |
| PAS、ADSP、SSC | PAS 从 sysinit 启动，ADSP/CDSP/MPSS 起来，FastRPC 和 SSC 加速度计实测，加速度计通过后再启动图形会话。 | 旋转、光感和距离传感的 UI 联动，陀螺仪和罗盘逐项验收。 |
| 声卡 | 沿用 Nura 的绑定和 UCM，MEIZU20 ALSA 卡重启后在首轮绑定出现。 | 通过 Marathon 的 PipeWire 分别验扬声器、听筒及两路麦克风。 |
| Wi-Fi、WoWLAN | ath12k 关联并有 IPv4/IPv6，WoWLAN magic-packet 已配置，正确使用 wlp1s0。 | s2idle 前后保关联和地址、RTC/按键唤醒与背光恢复。 |
| 蜂窝和 GNSS | modem remoteproc 已运行，QRTR LOC 等待通过，已带入 MM AFW 补丁和 mcfg。 | 5G 注册、强制走蜂窝的数据、SMS、双卡切换、GNSS 首定位。 |
| 功耗 | 带入 memsleep、watchdog 和运行时功耗配置，开机时序已取证。 | Nura r184 的早期功耗参数和静默功耗测量须逐项对照。 |
| 手电筒 | 已确认真实的 SY7808 两路 LED 可点亮，Marathon 快捷开关仍挑到空通道。 | 接入正确双路，验快捷开关、亮度上限和熄灭。 |
| 其余外设 | 蓝牙控制器、震动驱动已有枚举或加载证据，相机、USB OTG 等沿用底座素材。 | 蓝牙音频/HID、震动反馈、四摄取流和 USB OTG 等尚需在 Marathon 测。 |

### 固化回执

Marathon 设备包 `1.0.0-r8` 已在 Fedora 宿主的 arm64 Alpine
容器构建成功。验包确认架构、post-install、PAS 模块列表、
WoWLAN 服务以及 manifest 生成的 profile 均匹配源码。
本地构建产物是 `temp/verified-r8/device-meizu-meizu20-marathon-1.0.0-r8.apk`，
SHA-256 为
`9518be1e6bac836afa3950d4a7ce0a8cd583a0043a193773a56e0610ec261ac0`。
现机仍是已验证的 b4f36f0 加真机修复。完整镜像等主要适配项
完成后再集中走云端构建。

### 下会话入口

先用现有的 **约 32 秒进桌面** 基线推进适配。下一会话先验 Wi-Fi
s2idle 恢复，记录唤醒后的关联、地址、触控和背光。再单独接入
SY7808 快捷开关，以及验证 PipeWire 的实际出声和录音。逐项在
现机验证，把证据和回退方式留在 Marathon；Nura 和主线源码
供只读对照。

主要适配项完成后，攒一轮 Marathon 提交，走
`.github/workflows/image.yml` 的 `meizu-meizu20` 云端构建。发布门
核对设备包版本、`/sbin/init`、PAS 黑名单、`wlp1s0` WoWLAN，
以及配套 ESP 和 rootfs 的哈希。设备 profile 由 manifest 生成。
落实 userdata 的保留或回退方式后，再验证干净镜像的两次正常
启动及一次 Wi-Fi s2idle 恢复，并对比现机启动时序。

当前一轮的发布门用四组 ext4 样例覆盖正确配置、空黑名单、旧
wlan0 和缺 `/sbin/init`。

### 2026-12-11 Deckard 启动授权

离线通过。以 `01631fa28` 为基线，设备包 `1.0.0-r9` 加入与
Jolla 相同的 Polkit 规则，只允许 `user` 对 `deckard-container.service`
发出 `start`。本机 Fedora 宿主构建用时 3 分 22 秒。与同机重建的
r8 逐项验包，新增内容为规则文件及其父目录。构建产物在
`~/.cache/marathon-build/meizu20-deckard-r9.cL0EVv/`，SHA-256 为
`58213a35cb096e6615c8edf8c0ab2ba0da6979c94be97c86a1ba7f6ff2472e0d`。

真机已确认两个启动故障。USB SSH 密码登录后用 `journalctl` 看到
`deckard-session.service` 反复因 systemd 要求交互认证而退出。04:09:21
单独把规则装入 `/etc/polkit-1/rules.d/50-marathon-deckard.rules`，04:09:24
系统服务开始初始化 Android，LXC 进入 `RUNNING`。宿主引导未重启。

Android 此时未完成引导。Deckard 从设备树生成 `androidboot.hardware=sm8550`，
而镜像里的模块是 `gatekeeper.deckard.so` 和 `memtrack.deckard.so`。
`logcat` 记录 Gatekeeper 反复 SIGABRT (`Unable to open GateKeeper HAL`)，
Memtrack 报 `hw_get_module memtrack failed: -2`。停止 Deckard 会话和容器后，
在 `/var/lib/deckard/deckard_base.prop` 加入 `ro.hardware.gatekeeper=deckard`
与 `ro.hardware.memtrack=deckard`，再启动会话。04:12:09 的一轮启动得到
`sys.boot_completed=1` 和 `sys.user.0.ce_available=true`。04:12:37 通过
Marathon 的 Navigation D-Bus 接口打开 Android 文件管理器，`GetForegroundApp`
返回 `deckard.com.android.documentsui`。

状态为真机启动通过，联网待验。现机保留规则和两个属性用于复测，
属性原件为 `/var/lib/deckard/meizu20-hal-probe.efb3Pq/deckard_base.prop`。
r9 只包含授权规则，两个属性仍待固化进设备包的 Deckard 初始化配置。

### Deckard 触控与下轮入口

真机点按和滑动均能进入 Android 的输入队列。文件管理器对照中，Marathon
触点 `(280, 671)` 到达 Android 时为 `(278.7, 553.7)`，与顶部状态栏
的偏移吻合。`dumpsys input` 显示 `Embedded{Caption of Task=12}`
的触控区域覆盖整个显示，并抢占了应用窗口的触点。直接向 Android
注入同一位置的点按可以打开目标文件夹。临时资源覆盖在 Deckard 重启
后未生效。按用户决定，触控修复等上游更新。

下轮先对齐 Marathon Shell 和本地相关组件的上游源码。核对 `meizu20-port`
里的设备改动和在途工作树修改，检查 Deckard 等组件的构建引用是否需要
同步，并用本地构建做快速验证。更新报告记录各仓库同步前后的版本、
魅族 20 改动的合并情况、构建和实测结果，以及仍待上游处理的触控问题。

## 2026-12-11 上游同步报告

### 源码和设备适配

| 组件 | 同步前 | 同步后 |
| --- | --- | --- |
| Marathon Shell | `01631fa28`，上轮上游 `f027c294d` | `meizu20-port` 合并提交 `656f05b11`，纳入 `origin/main` 的 `2108ba8a9` 和其前面的 29 个新提交。Shell 包 r598 → r600。 |
| Marathon Deckard | `a9b9b53b`，0.1.0-r65 | APKBUILD 和独立检出均为上游 `056525de`，0.1.0-r67。 |
| Deckard Android 镜像 | 23.2.20261101-r2 | 23.2.20261208-r0。沿用 11 月 1 日的 release-key `system.img`，换成 12 月 8 日的 `vendor.img`。 |
| Pacific | 0.1.0-r19 | 0.1.0-r20，新增 `pacific-webview` 子包。邮件和地图通过该子包使用 WPE 视图。 |
| Marathon 基础配置 | 1.0.0-r73 | 1.0.0-r77，纳入上游 r76 并保留魅族分支添加的 `wpa_supplicant` 及 systemd 支持。 |
| Qt、Keel Silica、libcamera、WPE WebKit | Qt 6.12.1-r100，Keel r24，libcamera r14，WPE 2.54.4-r0 | 与本轮上游的包版本一致。 |

保留了魅族 20 的 SM8550 r184 内核引用、启动链、Goodix 加载、PAS
黑名单、`wlp1s0` WoWLAN 和打包工作。设备包 r9、Polkit 规则及本地
chroot 脚本继续保存在工作树。解决了六处合并冲突，把魅族的构建分组、
rootfs 和 ESP 工件、发布检查接入新版 CI，并保留上游 Q25 构建。旧
`main` 分支本轮未切换。镜像链沿用仓库锁定的 Duranium 和 mkosi 版本。
pmbootstrap 和 pmaports 是此前交叉构建用的工作树，保留其魅族补丁和已有修改。
提交保存在本地。

### 本地构建验证

在 Fedora 宿主通过 Podman 构建 ARM64 APK。已重建并验包的工件位于
`/home/ri/ubuntu/.cache/marathon-build/upstream-20261211/apks-arm64/`。

| APK | 验证 | SHA-256 |
| --- | --- | --- |
| `device-meizu-meizu20-marathon-1.0.0-r9` | aarch64，包内的 Deckard Polkit 规则与工作树逐字节一致。 | `e5d2b11b83f046dac1331c745f24a0385e4c3a937c7a5d002250feffdd23391b` |
| `marathon-base-config-1.0.0-r77` | aarch64，包元数据同时依赖 `wpa_supplicant` 和 `wpa_supplicant-systemd`。 | `c7067c1f5a18cd7f777fc77dba028ef97ba10fdef5bce67b049fbfb2ccf33b69` |
| `deckard-images-23.2.20261208-r0` | aarch64，两个上游压缩镜像均通过 APKBUILD 的 SHA-512 校验，包内 `images.cfg` 包含不同的 system 与 vendor 时间戳。 | `51d2e3cec029e2c8192e1328b0831e990aa4edf5c8e412c14ef9bf2f9fb6f19b` |

三机型 CI 矩阵的分组、依赖、缓存键及 YAML 和内嵌 Bash 语法检查通过。
电源回归、APK identity 三项测试和镜像配置种子四项测试通过。
截至本次汇报，Deckard r67 在编译，Shell r600 与 Pacific r20 仍在安装
构建依赖。日志在同一缓存目录的 `*-resume.log`。整机镜像和真机触控待验，
本轮未刷机。下次先确认这三项本地构建的结果，再用新包验证 Android
文件管理器的实际点按与滑动。
已有的 APK、镜像和依赖包可复用。新临时容器仍会重新下载没有持久缓存的
Alpine 依赖。本轮 Shell 和 Pacific 已从本地缓存复用部分 ARM64 依赖。

### Android 触控

本轮未发现处理 `Embedded{Caption of Task=…}` 全屏抢占应用触点的
Marathon Shell 或 Deckard 上游修复。Deckard #29 修的是 composer 的
触点坐标缩放、取整顺序，r65 源码已经包含。`a9b9b53b..056525de`
的三个新提交改的是硬解码、链接分发和充电时编译。Shell #406 修的是
Android 进程重启后的窗口绑定。新发布只替换了 Android `vendor.img`，
搭配的 `system.img` 未更新。AOSP 的 `WindowDecoration` 源码确认该输入
窗口属于 Android WMShell 的任务装饰层。
[Deckard #29](https://github.com/patrickjquinn/Marathon-Deckard/pull/29) ·
[Shell #406](https://github.com/patrickjquinn/Marathon-Shell/pull/406) ·
[Shell #411](https://github.com/patrickjquinn/Marathon-Shell/pull/411) ·
[Shell #420](https://github.com/patrickjquinn/Marathon-Shell/pull/420) ·
[AOSP WindowDecoration](https://android.googlesource.com/platform/frameworks/base/+/65d5dbd71ddc3aadb2e0d65fa3c3893ce51fa7ea/libs/WindowManager/Shell/src/com/android/wm/shell/windowdecor/WindowDecoration.java)

### Android 显示缩放

独立检查了本轮合并前的 `b4f36f0` rootfs。镜像里的 Deckard
构建清单是 `a9b9b53b`（r65），且 `hwcomposer.deckard.so` 的
SHA-256 与 r65、r67、r68 仓库中的二进制均为
`47872506d36b655effebd8666ab45b8dc0ef584edcca3d77771eed6880f1407f`。
因此原镜像已携带 #29 的触点取整修复。真机文件管理器的旧记录显示，
触点已到 Android，但任务标题栏的触控区域随后抢占了输入。这是独立的
Android 窗口分发问题。

| 配置 | Shell 原生客户端缩放 | Deckard 按设备预设 |
| --- | --- | --- |
| 魅族 20 | 402 DPI，默认界面倍率 1.0，按 0.25 取整为 2.5× | 设备包和此次检查的 rootfs 均无 `deckard.cfg` 预设。 |
| Jolla JP2601 | 2.75× | 375 × 771 逻辑像素，440 Android DPI，按照实际应用区换算。 |
| Zinwa Q25 | 1.5× | 480 × 422 逻辑像素，240 Android DPI，按照实际应用区换算。 |

Shell 和 Deckard 的缩放代码已随本轮同步，魅族设备配置仍缺少按实际
应用区换算的 Android 尺寸和 DPI。按上游 Jolla 的口径，魅族默认倍率下
的密度候选为 `160 × 2.5 = 400` DPI。若运行时既没有宿主密度也没有
配置覆盖，Deckard composer 回退到 `180 × 2.5 = 450` DPI，
同一像素尺寸下的 Android 界面元素会比 400 DPI 大约大 12.5%。
USB SSH 回应了公钥与密码认证要求，现有公钥未获授权，本轮未读取真机的
`wm size`、`wm density` 和 `deckard.display_scale`。450 DPI 是源码
推导，实际值与应用区高度待测。仍需区分 Android 密度偏高与应用画面裁切，
并检查 `wm density` 是否有运行时覆盖值。
[Jolla 的 Deckard 尺寸校准](https://github.com/patrickjquinn/Marathon-Shell/commit/9429daec7)

### 已合入的上游修复与优化

这 30 个提交覆盖从 `f027c294d` 到 `2108ba8a9` 的区间。本地设备
分支合并点为 `656f05b11`。
[上游完整差异](https://github.com/patrickjquinn/Marathon-Shell/compare/f027c294d...2108ba8a9)

| 范围 | 用户可感知的变更及工程改动 |
| --- | --- |
| Android 应用 | #406 修复应用进程死亡后重新打开卡启动页、窗口被旧监视器关掉的情况。#420 把 Android 链接交给能处理它的应用，没有匹配时交给 Marathon 浏览器，并把 Android 应用优化编译限制为熄屏且充电时。 |
| Android 视频 | #405 让容器每次启动都使用当前 V4L2 设备节点。#411 发布包含 H.264／HEVC 硬解更新的 vendor；已验证的硬解路径来自 Jolla 的 MT6858，魅族 20 的 SM8550 尚待实测。#409、#410 让流水线能把重编的文件打进现有 vendor 镜像并校验 SELinux 文件标签。 |
| 浏览器、邮件和地图 | #403 移除旧 QtWebEngine 浏览器，#408 让镜像带上 Pacific 的 WPE 视图子包，#401、#402 分别将邮件 HTML 和地图迁到这个视图。#421 修复重按已聚焦网页输入框时键盘不再弹出，也处理网页脚本先失焦再聚焦的情况。 |
| 锁屏、指纹和键盘 | #416 修复通知亮屏时口袋误触让锁屏一直亮到普通超时。#417 通话贴耳熄屏时暂停指纹轮询；#418 改进 Jolla 指纹采样。#395 修复重复的更新横幅和含撇号单词的自动更正。 |
| 网络 | #419 启用链路掉线后立即避开失效路由的系统配置。蜂窝数据连通性探测的路由补救针对 MediaTek 无网关承载。 |
| Pilot 本地模型 | #415 改为第一次输入或语音提问时才加载，空闲十分钟释放。#422 保存并恢复提示词缓存，优先用大核；上游 Q25 同一问题实测恢复缓存后约 10–11 秒回答，旧基线约 52 秒。魅族未跑同一基准。 |
| Jolla 启动和电源 | #399 将 ramoops 移出 LK 的 pstore 区域；#400 改用仓库构建的安静 U-Boot 并随系统更新；#414 给构建失败补日志及 PR 构建。#423 按库仑计计算电量；#425 停止拔线后继续轮询充电器。 |
| 崩溃记录与发布 | #396 增加跨启动的 pstore 归档，Q25 补上 ramoops；#398 对相同崩溃记录去重；#397 加入 Q25 发布镜像 CI；#393 按 APK 身份及版本检查镜像里的包。#394 拒绝在 USB 或可移动盘上构建。 |
| 构建效率和依赖 | #412 给 Shell CI 缓存编译器输出。#413 移除 QtWebEngine 后显式装入 PipeWire 开发依赖。 |

### 汇报时新到的上游

复查时 Shell 上游已到 `c1c2e5c28`，比本地构建的基线再多 15 个提交。
Deckard 上游 `1447eee` 对应 r68，新增 Android NFC 随 Marathon 的屏幕
及锁定状态联动（#442），其 composer 二进制哈希与 r65/r67 相同。这批
新提交还修复了 Pacific 标签页的导航栈（#440）、相机网格读取（#439）、
锁屏未解锁时的灭屏及默认 30 秒息屏（#441）、更新检查卡死（#427）、
Q25 引导同步的挂载隔离（#426），以及 Pilot 本地日期、时间和应答语言
（#424、#438）。余下七项修正 Shell、设置和应用的 QML 组件或属性绑定。
本地合并与在建工件仍基于 `2108ba8a9` 和 Deckard r67。
[Shell 新增提交](https://github.com/patrickjquinn/Marathon-Shell/compare/2108ba8a9...c1c2e5c28) ·
[Deckard NFC #56](https://github.com/patrickjquinn/Marathon-Deckard/pull/56)

### 2026-12-11 USB SSH、Pilot 和自动亮度

通过 USB 调试口核对为 Meizu 20（m2381）。现机 `/etc/shadow` 在可写
ext4 根分区上，`user` 的 SHA-512 密码哈希仍已设置，SSH 密码配置从
04:07 保留至排查时，`sshd` 已启用并运行。旧根镜像和现机均屏蔽
`systemd-confext` 与更新通知，未见 Jolla 那类覆盖 shadow 的故障。
Developer Tools 重开页面原本只展示空的改密框，Shell r601 说明原密码
仍可用。没有读取或修改密码哈希，也没有关闭主机密钥检查。

这次电脑的旧主机指纹与手机不同，用户目录也没有授权公钥。已在
现机添加只接受 USB 宿主地址的调试公钥，并反复以 `user` 成功登录。
本地连接命令为 `ssh -i ~/.ssh/marathon-meizu20-usb -o IdentitiesOnly=yes user@172.16.42.1`
（在当前 Ubuntu 工具箱内执行）。新刷整机镜像后应重新核对设备主机指纹。
两个 Pilot GGUF 已放入手机 `/home/user/.local/share/marathon-llm/`，
手机端 SHA-256 与 APK 的期望值一致，`run models` 返回两份正确文件。

现机 SensorProxy 的 `HasAmbientLight=true`、`LightLevelUnit=lux`，
USB 调试下实际收到约 80–87 lux。现行 Shell 只查找内核 IIO
`in_illuminance_raw`，魅族的 SSC 环境光却通过 SensorProxy 提供。
Shell r601 仅在没有直接 IIO 光传感器时使用已有的 SensorProxy，
继续调用 Marathon 原有的调光曲线和设置开关。延迟出现、启用时 claim、
停用时 release 已通过本地私有 D-Bus 测试。新 Shell 尚未上机验证。

GitHub run [48681166256](https://github.com/RiverKawa271828/Marathon-Shell/actions/runs/48681166256)
使用提交 `f43ebfc93`、设备 r9、Shell r601。发布检查另核对 rootfs 里的
Deckard Polkit 文件。仅复用 GitHub 已有的适用缓存，未继续搬运 Qt
Declarative 缓存。无额外本地整机编译。

## 下个会话 · 魅族 20 云端镜像实机验收

用户确认 [GitHub 构建 48681166256](https://github.com/RiverKawa271828/Marathon-Shell/actions/runs/48681166256)
已结束。本会话未复查结果，也未刷机。候选基线为 `f43ebfc93`，
预期设备包 `1.0.0-r9`、Shell `1.0.0-r601`、Deckard `0.1.0-r67`。

| 顺序 | 操作与通过标准 |
| --- | --- |
| 1. 核对工件和回退 | 取得同一次构建的 rootfs、ESP、`SHA256SUMS` 和发布检查记录。核对镜像校验值、候选提交、包版本及 Polkit 规则，再按[安装文档](../../../docs/install/MEIZU20.md)确认目标设备。整机 rootfs 会覆盖 userdata，先确认数据备份与现机恢复镜像可用。Pilot 源文件已留在电脑 `/home/ri/Downloads/marathon/`。 |
| 2. 冷启动和调试 | 对照约 32 秒进桌面的现机基线。新镜像连续两次正常冷启动均到桌面，原生触控和 PIN 解锁正常。核对 Mu 的 USB 恢复入口。通过 Developer Tools 启用 SSH 后，验证重开页面及重启后能重新登录。新主机密钥从设备本机核对。 |
| 3. 自动亮度 | 「设置 → 显示」出现开关。开启后用遮挡、照亮验证 SensorProxy 的 lux 和背光向同一方向变化。关闭后手动亮度保持，熄屏时停用光传感器。记下 lux、背光级和是否有抖动。 |
| 4. Deckard | 用 Marathon 启动 Android 文件管理器，核对 Polkit 授权及 Android 完成引导。若启动卡住，先看 Gatekeeper/Memtrack 日志，旧机上的两个 HAL 属性仍是现场改动。记录触控、`wm size`、`wm density` 和联网结果。 |
| 5. 待机与音频 | 做一次 Wi-Fi 连接下的 s2idle，核对唤醒后关联、地址、触控和背光。通过 Marathon 的 PipeWire 分别验证扬声器、听筒和两路麦克风。 |

第 1 步通过后才进入写入流程。若新镜像未进桌面，或 USB 恢复入口不可达，
优先保留日志并回退已验证的 ESP 和 rootfs。Android 触控与缩放只记录复测
结果。刷新率切换与 `meizu20-tools` 继续搁置。

## 2026-12-11 云端镜像真机验收结果

用户确认原生桌面验收通过。刷入 `f43ebfc93`（`IMAGE_VERSION=26121101`）
后首次启动约 **31 秒进桌面**，实测原生点按、滑动、PIN 解锁和自动亮度正常。
真机为 Meizu 20（m2381），内核 `7.3.0`，启动 ID
`0c0e5ae5-97f7-4852-ae48-ea31c3eb1f45`。内核起算约 30.9 秒时
`greetd.service` 进入 active。经用户确认，主机更新了直连 USB SSH 的旧密钥记录，
密码登录成功。

- **工件**　GitHub 原始校验清单与本地 ESP、压缩及解压后的 rootfs 全部匹配。
  发布门通过，核对了同一提交的 41 个 APK。ESP 与 rootfs 的根分区 UUID、
  EFI 内核均一致。上一版的本地 ESP 和解压 rootfs 通过回退校验。
- **自动亮度**　遮挡时测到 `0 lux`、背光 `722/3515`，照亮时测到
  `4806.8 lux`，背光随后升至 `3194/3515`。撤开光源后回到约
  `132 lux`、`974/3515`。面板冷启动日志有一次 DSI 重试并成功恢复，
  Adreno 固件随后加载成功。
- **Deckard**　r67 的 Polkit 规则生效，宿主容器进入 `RUNNING`。Android
  的 `ro.hardware=sm8550`，Gatekeeper 和 Memtrack 选择属性均为空，
  日志复现 `Unable to open GateKeeper HAL`。系统引导未完成，文件管理器
  启动失败。运行时属性为 `deckard.display_scale=2.5`、`ro.sf.lcd_density=450`，
  `wm` 服务未起来。Android 触控、窗口尺寸和联网仍待测，现场未设置 HAL 覆盖。
- **Pilot 与 Wi-Fi**　已恢复并校验两个模型。临时关闭 Wi-Fi，确认 IPv4、IPv6
  均无默认路由后，Pilot 的本机生成端点正确回答，HTTP 200，约 2.53 秒。
  嵌入端点健康检查也返回 HTTP 200。该轮测的是模型服务，Pilot 界面仍待测。
  Wi-Fi 在测试结束后重新关联并取得地址，经 `wlp1s0` 到网关探测在断网前
  为 3/3，恢复后为 2/2。

原始输出保存在本机 `temp/acceptance-f43ebfc/`。本轮待测项为第二次冷启动及
SSH 重连、Mu USB 恢复入口、Wi-Fi s2idle 恢复、自动亮度关闭及熄屏行为、
两路播放和两路麦克风。设备保留当前桌面和正常 USB SSH。
Deckard 的下一步是把已验证的两个 HAL 选择属性固化进候选镜像，再从干净镜像复测。

### 第二次启动复验

再次通过直连 USB SSH 登录。真机启动 ID 为
`9d21d942-c628-491f-bfda-b728a7192ad3`，与首次不同。`greetd` 在内核起算
约 31.0 秒进入 active。用户确认振动和扬声器出声正常。
听筒和两路麦克风仍待验。

Deckard 容器在第二次启动后为 `RUNNING`，Android 报告
`sys.boot_completed=1` 和 `sys.user.0.ce_available=true`。本次运行使用
`ro.hardware.gatekeeper=deckard` 和 `ro.hardware.memtrack=deckard`，两项已在
设备的 `/var/lib/deckard/deckard_base.prop` 和生成的 `deckard.prop` 中确认。
验收期间未编辑这些配置。Android 显示为 `1080×2210`、`450 DPI`，
`deckard.display_scale=2.5`。Android 能访问网关、公网 IP 并解析域名，
系统将默认网络标记为 `VALIDATED`。

Aurora Store 已绘制并在前台，手指点按只出现按压动画。日志捕获到 Android
`InputDispatcher` 多次从 `com.aurora.store/.ComposeActivity` 抢走手势，
接收方是 `Embedded{Caption of Task=20}`。该窗口的触控区域覆盖完整的
`1080×2210` 应用区。现象与此前 Android 文件管理器一致，Deckard 启动通过，
Android 实际触控仍未通过。按原决定等待上游触控修复。
证据见 `temp/acceptance-f43ebfc/` 下的 `android-boot-2.txt`、`aurora-input.txt`
和 `android-network-2.txt`。

后续 Pilot 由用户自行验收。仅在用户明确提出时向设备推送模型。

### 定位 Android 标题栏抢触控

魅族 20 的设备包缺少 `deckard.cfg` 种子及对应的 tmpfiles 配置。Jolla 和
Q25 的设备包均设置 `persist.deckard.multi_windows = true`。魅族真机启动了
Aurora，但该属性为空，Android 的 `per_app_host_windows=0`。
Deckard 的 `readWindowMode()` 会把缺省的多窗口属性解释为单窗口全界面模式，
使 Android WMShell 保留任务装饰。Aurora 的标题栏在屏幕上为零尺寸，输入层
的触控区域仍覆盖整个应用窗口。真实手指点按时，该输入层会抢走应用的手势。

真机对照只临时修改 Android 的 `per_app_host_windows`。同一个 Aurora 任务
在 `0` 时存在覆盖 `1080×2210` 的 `Embedded{Caption of Task=24}`，切到
`1` 后该输入层消失，Aurora 仍在前台。恢复为 `0` 并切换任务后，同一
Aurora 任务的标题栏输入层重新出现。原设置已恢复。证据在
`temp/acceptance-f43ebfc/` 的 `caption-active-mode.txt`、
`caption-mode-ab.txt`、`caption-mode-restored.txt`。

下一步是在魅族设备包补多窗口属性，兼顾新装镜像和已有 `deckard.cfg` 的升级。
`C` 类型的 tmpfiles 规则只负责缺文件时播种。已有设备还需合并属性并让 Deckard
重新生成启动属性。应先只改多窗口模式，用 Aurora 和文件管理器复测点按与滑动，
显示密度和应用区尺寸另行校准。本轮完成根因对照，持久修复和触控复验待做。

### 多窗口修复上机

用户重启 Android 会话后，`deckard.prop` 已重新生成，但原设备包没有种子，
`deckard.cfg` 与 `deckard_base.prop` 均缺少多窗口属性，Aurora 仍被标题栏抢走手势。
随后在现机补上 `persist.deckard.multi_windows = true`，同步到 Deckard 的
基础属性并重启 Android 会话。LXC PID 从 `11812` 变为 `14906`，Android 引导
完成，属性读回 `true`，`per_app_host_windows=1`。Aurora 位于前台，标题栏输入
窗口为零，用户确认先前失效的同一控件现在点按正常。旧配置副本按用户要求删除。
原始输出见 `temp/acceptance-f43ebfc/caption-live-change.txt` 与
`caption-live-verified.txt`。

设备包 r10 沿用 Jolla 和 Q25 的 tmpfiles 播种方式，为新装镜像启用多窗口。
上述上机验证使用现机配置，r10 APK 与整机镜像待构建。Android 滑动和文件管理器
待复测。

### Android 快速滚动观感

用户报告 Android 应用快速滑动时有果冻感。Jolla 曾在 F-Droid 实测 Android
滚动抖动，Marathon Shell #186 调整了触控分发和呈现时间戳，Deckard #37
随后优化了 Android 垂直同步。两项都已纳入本机 `f43ebfc93` / Deckard r67
基线。当前魅族现象与 Jolla 旧问题的根因尚未对照验证。按用户决定暂缓本地
滚动调参，等上游有相关优化再以同一快速滑动场景复测。

### 设备差异优先放在魅族配置

为方便后续 rebase，上游公共源码尽量保持原样。魅族专有差异优先落在
`device.toml`、设备包或现有配置接口。缺少配置接口时，先核实是否是通用
缺陷，再决定是否需要改动上游源码。

状态栏遮挡改用设备配置 `display_cutout = "509,0,62,116"`。Flyme 的圆形
挖孔路径以屏幕中线为圆心，半径 30.73 px，顶部安全区为 116 px。上游
状态栏根据生成的 `DISPLAY_CUTOUT` 自动将时钟和指示图标移到两侧。设备
清单检查及 Qt 离屏布局检查已通过，真机部署待后续镜像。

### PipeWire 麦克风与回放验收

用户从另一台设备播放音乐，魅族分别用 Mic1（VA DMIC0）和 Mic2（VA DMIC1）
录制约 9 秒，48 kHz 单声道。原始录音的 RMS 分别为 −47.2 和 −47.5 dBFS，
峰值为 −26.8 和 −31.1 dBFS，未削波。Mic1 的安静对照为 −56.1 dBFS。

把同一段 Mic1 录音裁成 8 秒，仅对比样本增加 16.8 dB 数字增益，再用相同
的 PipeWire 流音量分别走 Earpiece 和 Speaker。用户确认两路都有声，听筒非常小，
扬声器音量也小。录音、路由和出声通过，音量仍需验证。测试结束后恢复原
`HiFi (Mic1, Speaker)` 配置。采集和回放证据在 `temp/acceptance-f43ebfc/`
的 `audio-recording-levels.txt`、`audio-earpiece-playback.txt` 和
`audio-speaker-playback.txt`。原始录音留在手机的临时目录。

后续音频对照保持 CS35L45 保护链。现机检查 SPK 和 RCV 都选用 `Protection`
固件，`DACPCM Source=DSP_TX1`，启动日志确认 CSPL 运行及校准值校验通过。
用外部音源固定音量和距离，在手机无播放时对照各麦克风的 ALSA 采集与
PipeWire 采集。保留 48 kHz 双通道原始样本，逐通道比较 RMS、峰值和削波，
再判断是否是声道混合或 UCM 采集增益问题。只有共用采集路径的修复经真机
验证后才考虑同步给 Nura。听筒另用已知电平的语音样本复测，保持功放的
保护、校准和硬件增益。

固定外放声源对照已完成。依次采集 Mic1/Mic2 的 48 kHz 双声道 PipeWire 和
`hw:MEIZU20,2` ALSA 原始录音。各段取 0.5–5.5 秒计算左声道 RMS。

| 麦克风 | ALSA | PipeWire |
| --- | ---: | ---: |
| Mic1 | −39.8 dBFS | −42.0 dBFS |
| Mic2 | −40.4 dBFS | −39.6 dBFS |

四段右声道全部为零，左声道均无削波。声源连续播放，四段依次录制，
电平差在音源自身起伏内。尚无 PipeWire 独有衰减的证据。后续优先验证用
有效左声道作为单声道源，防止客户端混入空右声道，再决定是否调设备采集增益。
Nura 尚未跑同场景。

听筒用参考语音复测，样本 RMS 约 −19.6 dBFS、峰值 −8.0 dBFS，播放流
音量设为 0.65。回放前读回 RCV `Protection` 和 `DSP_TX1`，PipeWire 连线
指向听筒。用户确认数字能听清，音量仍偏小。结束后恢复 `HiFi (Mic1, Speaker)`，
两颗功放仍走 `DSP_TX1`。录音电平和播放证据在 `temp/acceptance-f43ebfc/`
的 `audio-alsa-pipewire-levels.txt` 和 `audio-earpiece-reference.txt`。

### 2026-12-11 云端候选

已合入上游 Shell `fa97d029b`，候选提交 `3237ad457` 已推送到 fork 的
`meizu20-port`。设备包 r10 包含 Deckard 多窗口和两个 HAL 选择属性，
魅族挖孔使用 `509,0,62,116`。Shell 为 r602，Deckard 随上游到 r68。
设备清单、电源回归、CI 构建分组和配置播种检查通过。
云端构建 [48790644175](https://github.com/RiverKawa271828/Marathon-Shell/actions/runs/48790644175)
已开始，沿用适用缓存，从 `26121101` 递增镜像版本。候选镜像尚未刷机。
麦克风和听筒结果留作 Nura 的后续优化依据，本轮未改音频增益和功放保护。

### 2026-12-14 上游同步和设置向导

用户已刷回 Marathon，报告开机 32 秒。镜像 `26121102` 的真机日志有五次
`screen off by lock-screen idle timer (10000ms)`。向导盖住锁屏时，后台仍有
空闲计时器在跑。Shell r603 在首次设置完成前暂停普通空闲和锁屏熄屏，充电唤醒
也不另开自动息屏计时器。按电源键仍可手动熄屏和唤醒。离屏计时器回归覆盖向导
期间保持亮屏、结束后恢复锁屏与普通空闲息屏、超时设为「从不」时保持亮屏。
真机复验在下一镜像用全新用户设置走完整向导，中途按电源键熄屏再唤醒，确认超时
行为只在结束后恢复。取证记录见本地
`temp/acceptance-f43ebfc/20261214-oobe-idle.log`。

本地 `meizu20-port` 合并提交 `001e19654` 纳入 Shell 上游
`fa97d029b..6183adf64` 的 16 个提交。Shell r603 构建加入 ZXing-cpp。
基础包 r80 合并上游 r79 的 APN 和实时线程调频修改，并保留魅族 Wi-Fi 依赖。
Deckard r68 → r70，独立检出和构建钉子均为 `030a7999`。Android 基础镜像仍
使用上游的 `23.2.20261208-r0`。设备包 r11 同步 Nura r116 的 CSPL 校准值
比较格式修复，继续走原保护路径。

- Android 界面大小通过密度适配，避免比例调整后的裁切。缓存进程上限恢复到
  AOSP 的 32，减少推送触发应用反复冷启动及换页。具备 NCI 的设备上，Android NFC
  跟随 Marathon 屏幕与锁定状态。
- Shell 修正应用收到的键盘遮挡高度。空闲时释放应用服务的 CPU 频率下限，实时
  线程也不再默认把 CPU 簇拉至最高频。蜂窝数据在重新注册后恢复重试。
- 相机可扫 Wi-Fi 二维码并打开加入对话框。设置新增电压、电流、功率和温度，
  快捷键可启动 Android 应用。Pilot 直接用系统时钟回答日期和时间，只在用户
  开始输入后预热模型。

Deckard Bridge 和 Container 共 124 项测试通过，含私有 D-Bus 集成测试。
蜂窝重试、电源回归、10 台设备清单和三个构建目标的两阶段矩阵检查通过。
候选提交 `d942ab0c0` 已推送，[云端构建 49134163295](https://github.com/RiverKawa271828/Marathon-Shell/actions/runs/49134163295) 已取消。

**下轮入口。** 设备仍运行 `26121102`，用户报告的开机基线为 32 秒。
按[移植流程](BRINGUP.md#current-workflow)，先从 Nura 设备包 r115/r116 移植
Mic1/Mic2 双单声道和已验证的听筒保护链工作点，核对 WoWLAN 的设备依赖。
CSPL 校准哨兵修复已在设备包 r11。此前对照确认了 UCM 差异，移植改动
留待下轮提交。设备改动和 Marathon 新版用同一次候选构建。

用户刷机，验收首次设置自动息屏、手动熄屏与唤醒、32 秒开机基线、Android
缩放/触控/键盘，以及应用层两路录音和听筒。记录镜像版本、结果和剩余问题，
已通过的项目从活跃待办撤下。Nura 全新镜像的 RTC/电源键唤醒与整机审计
在 Nura 装机窗口完成。

### 2026-12-14 魅族设备包 r12 候选

提交 `889bf130a` 已推送。设备包 `1.0.0-r12` 复用 Nura `1717e13a`
的混音器设置。Mic1/Mic2 各自把所选 DMIC 送入两个采集声道，避免单声道下混
把空声道算进去。听筒沿用同一颗 RCV 在双扬声器模式下验证过的 `375/3`，继续
走 CSPL 保护链。WoWLAN 等待 `phy0`，服务启动限时 30 秒，去掉网卡设备单元依赖。

设备清单、电源回归、魅族 CI 两阶段分组、设备包源文件 SHA-512 和宿主 systemd
单元检查通过。回退镜像 `26121102` 的本地 ESP 和解压 rootfs 与 GitHub 原始校验
清单一致。设备保持原系统，未刷机。

本地构建已生成 `aarch64` APK，包内 UCM 和 WoWLAN 服务与提交一致。工件目录为
`/home/ri/ubuntu/.cache/marathon-build/meizu20-r12.AuolPS/`，APK 的 SHA-256 为
`a1609b28532582fa43306b35a3dc4f669c228827ad93452944d07e3a1a2877b4`。

[候选构建 49135153780](https://github.com/RiverKawa271828/Marathon-Shell/actions/runs/49135153780)
使用 Shell r603 和 Deckard r70。镜像 `26121301` 的三个校验和及 41 个 APK 身份通过，
发布检查因仍要求 WoWLAN 依赖 `wlp1s0` 而失败，工件未上传。
`64b480484` 更新发布检查，要求镜像内单元与设备包一致且没有网卡命名依赖。
本地 ext4 样本验证 r12 单元通过，旧单元和缺失单元均失败。

[复跑 49145492655](https://github.com/RiverKawa271828/Marathon-Shell/actions/runs/49145492655)
仍按旧规则重编 Shell。`59cdf2c4b` 将 `scripts/` 的缓存输入缩到 APK 构建用的脚本，
已核对过的 r603 APK 放入新键。为加快出镜像，提交了旧任务的取消请求并改用
[构建 49146436723](https://github.com/RiverKawa271828/Marathon-Shell/actions/runs/49146436723)，
同样从 `26121301` 递增版本。

### 2026-12-14 镜像 26121302 验收

构建 `49146436723` 使用提交 `59cdf2c4b`，发布检查通过，三个镜像文件的
SHA-256 与发布清单一致，41 个 APK 身份通过，WoWLAN 单元通过检查。
GitHub 已上传 ESP、压缩 rootfs 和校验清单。

用户确认新镜像已刷入，使用中未发现异常。本轮按用户报告通过日常使用验收。
32 秒仍是旧镜像 `26121102` 的开机实测基准。本轮收到的是总体反馈，逐项结果
留在[复测清单](BRINGUP.md#overlay-r12-acceptance)供后续回归对照。

### 2026-12-14 电源菜单熄屏与唤醒

拔线后，用户从电源菜单选择「睡眠」，约 70 秒后短按电源键。日志确认 Shell
锁屏并熄屏，随后由 `pmic_pwrkey` 点亮。用户确认屏幕、触控和 Wi-Fi 正常。
重连 USB 后，启动 ID、Wi-Fi 关联和 IPv4 与测试前一致，WoWLAN 仍启用。

内核休眠成功与失败计数前后均为零，期间没有 s2idle 进入或退出记录。电源菜单
的「睡眠」触发 Marathon Doze。用户接受 Doze 的日常行为，内核 s2idle 与音频
的专项验收后移。证据在
`temp/acceptance-26121302.NKrYPW/`。

### 2026-12-14 Android 应用验收和蜂窝基线

用户确认 `26121302` 上的 Android 应用验收通过。下一项是蜂窝数据和短信。

经 USB SSH 只读检查，现机的 modem remoteproc 和 ModemManager 均在运行。
ModemManager 识别到 QRTR/QMI，但日志显示缺少数据网口，未创建 modem 对象。
系统没有 `rmnet` 或 `wwan` 接口。内核已打包 `ipa.ko`，根系统的
`no-firmware.conf` 仍有 `blacklist ipa`，`3f40000.ipa` 未绑定驱动。
下一步对照 Nura 的 IPA 固件及启动顺序，验证根系统加载 IPA 后数据口和
ModemManager 对象能否出现。取证见
`temp/acceptance-26121302.NKrYPW/cellular-baseline.txt`。

**下轮入口。** 用户确认 Nura 的蜂窝功能正常，魅族 20 插的是中国移动 SIM。
先用 Nura 对照 IPA 固件、模块加载和 modem 启动顺序。Marathon 出现数据口并
完成注册后，只发少量明确走蜂窝接口的小请求验证联网。设备停在 `26121302`，
本会话未改蜂窝配置，也未消耗移动数据。

### 2026-12-14 IPA 与中国移动数据面验证

对照本地 Nura r184 和 Marathon `26121302` 根盘，`ipa_fws.mbn` 与
`b00`–`b04` 六个文件的 SHA-256 逐一相同。两边都使用带 IPA IMEM
恒等映射的内核谱系。Nura 根盘没有 `no-firmware.conf`，Marathon 根盘的
mkinitfs 黑名单覆盖仍有 `blacklist ipa`，udev 冷插拔因而跳过 IPA。

先在 USB 调试通道内暂停 NetworkManager 蜂窝自动拨号，显式加载 IPA。
判据是 `3f40000.ipa` 绑定且 `rmnet_ipa0` 出现，随后核对 ModemManager
注册状态。中国移动 `cmnet` 激活后只从蜂窝 bearer 接口发少量小包，
核对接口计数后断开测试连接。冷启动复验使用根系统配置修复后的镜像。

现机显式加载 IPA 后，`3f40000.ipa` 绑定，`rmnet_ipa0` 出现。
ModemManager 识别 `qrtr0` 与数据口，中国移动 `46000` 本网注册成功。
`cmnet` 通过 `qmapmux1.0` 发出两次 16 字节负载的 ICMP 请求和一次
HTTPS HEAD。两次 ICMP 均有回复，HEAD 收到 HTTP 400、响应正文 0 字节，
确认 TLS/HTTP 往返。接口计数增加 RX 4760 字节、TX 2859 字节，随后断开
测试 bearer。两次测试脚本预检失败和一次拨号后的 bearer 选择失败均未发送探测包。

现机仅修改根文件系统的黑名单覆盖，备份在手机
`/root/no-firmware.conf.pre-ipa.pf2xE5`。普通重启后 IPA 在 3.61 秒完成初始化，
modem 在 4.65 秒开始启动，ModemManager 在 26.51 秒识别两个端口并创建设备。
此轮保留现机镜像 `26121302` 并未刷写。证据见本地
`temp/acceptance-26121302.NKrYPW/cellular-{ipa-load,cmnet,after-reboot,radio-restored}.txt`。

测试将 NetworkManager WWAN 临时关闭。Marathon Shell 将 WWAN 关闭直接
显示为飞行模式，Wi-Fi 与蓝牙的 rfkill 在取证时均未阻断。现已恢复 WWAN；
NetworkManager 起初选中 `cbnet`，已显式切换并确认 `cmnet` 激活。
Wi-Fi 是当前主连接，IPv4 默认路由度量 Wi-Fi 为 600、蜂窝为 700。
恢复后未再主动发送探测请求。整机重启后的 APN 自动选取仍待后续复验。

设备包 r13 同步了根系统覆盖与升级钩子。aarch64 APK 已构建，安装和升级
脚本与源码逐字节核对通过。发布检查的 ext4 样本接受正确覆盖，并拒绝 IPA
或 PAS 被列回黑名单、其他厂商排除项被遗漏的情况。下一次例行制镜时用 r13
复验关机后上电，并检查中国移动 SIM 是否自动选中 `cmnet`。APK 在
`/home/ri/ubuntu/.cache/marathon-build/meizu20-r13.K4hTU5/`，SHA-256 为
`3b51ea71b1b26b6cf28cb92691eef87b7a4ed2d4b79aeb1fb50b4bd393e92855`。

### 2026-12-14 自动 APN 选择

现机 SIM 归属码为 `46002`，注册网络为 `46000`。两份旧设备配置都允许
所有 SIM 自动连接，且 NetworkManager 在 `/etc` 保存了一份同 UUID 的旧
`cbnet` 配置，会优先于设备包的配置。第一轮仅限定广电 SIM 并提高优先级，
重启后仍自动选了 `cbnet`。NetworkManager 1.58.0 在 SIM 归属码可用前
允许带 `sim-operator-id` 的配置参与自动连接。r14 最终将广电 SIM
`46015` 的 `cbnet` 改为手动连接。移动数据通用配置用
`gsm.auto-config=true`，现机运营商数据库给中国移动 `46000` 和 `46002`
返回互联网 APN `cmnet`。广电没有对应数据库记录，保留单独的 `cbnet` 配置。
升级脚本也会修正保存在 `/etc`、仍采用默认 APN 的广电配置。

验证判据为开机自动创建设备、NetworkManager 自动激活通用 APN 配置、
ModemManager 的 IPv4 bearer 实际报告 `cmnet`，同时 Wi-Fi 保持主连接。
蜂窝联网只发一份小 ICMP 探测。现机改动前的配置备份在
`/root/meizu20-apn-before.71e5RO`。发布检查的 ext4 样本通过，换回旧
`cbnet` 配置会被拒绝。升级迁移的样本验证覆盖改名、保留自定义设置及重复执行。

第二次普通重启通过。NetworkManager 在 43.01 秒自动激活
`meizu-mobile-data-auto`，日志没有自动激活广电配置的记录。ModemManager
确认中国移动 `46000` 本网已连，IPv4 bearer 为 `cmnet`，网口
`qmapmux0.0`。向公网 IP 发送一次绑定该网口的 16 字节负载 ICMP，38.3 ms
收到回包。接口计数 RX 44、TX 52 字节。Wi-Fi 仍是默认路由，移动网络开关
保持开启。现机仍为 `26121302`，直接应用了与 r14 相同的 APN 配置和迁移脚本。
证据见 `temp/acceptance-26121302.NKrYPW/apn-r14-final-boot.txt`。

最终 aarch64 r14 APK 已构建，内含 IPA 修复。安装钩子、升级钩子及两份
APN 配置与源码逐字节一致，keyfile 权限均为 0600。工件为
`/home/ri/ubuntu/.cache/marathon-build/meizu20-r14-final.wMw8HV/device-meizu-meizu20-marathon-1.0.0-r14.apk`，SHA-256 为
`88021cfcc94861035d259dd4ecc3b59ee0c1e7fd0ca1cebba76e533daa847234`。

## 魅族 20 屏下指纹解锁试验

先用独立的 Nura 内核试验配置验证 QFS4008，目标限于锁屏解锁。第一轮在
当前运行 Marathon `26121302` 的手机上用可卸载模块验证。Nura 源码与移植记录在
`/home/ri/work/nura-meizu-m2381`。

### 从哪开始

- Google Pixel `caimito` 构建包含同型号的
  [QFS4008 qbt_handler](https://android.googlesource.com/kernel/google-modules/fingerprint/qcom/qfs4008/+/b879542304e2fb327ff7a37f1a223049ab36aab1/qbt_handler.c)。
  魅族原厂头文件里已有的 QBT ioctl 编号与这份驱动一致。后者负责 GPIO
  中断和事件上报，魅族的供电及引脚以本机运行时设备树为准。
- 原厂取证根目录为 `/home/ri/work/meizu20/meizu20-m1`。
  `flyme-forensics-20261019/fdt/stock-fdt.dts` 的 `qcom,qbt-handler`
  节点记录 IPC GPIO 41、手指检测 GPIO 40 和 `fp_1v8-supply`。
  `m2381-gki-modules-src/include/vendor/uapi/linux/qbt_handler.h` 是魅族
  的接口定义。原厂启动镜像的基础 DTS 和运行时 DTS 的 IPC 引脚值有差异，
  用运行时取证的值。
- `flyme-forensics-20261205/getprop-all.txt` 确认芯片为 QFS4008。
  同目录的 `dmesg-fp.txt` 有 QBT 手指事件，`logcat-fp.txt` 有四次
  `onAuthenticationSucceeded`。原厂 `qfp-daemon` 保存在同目录的
  `fp/` 下，HAL 配置和 `fingerprint.mdt` 分段固件在
  `vendor-dig/vendor-root/`。这些记录来自 Flyme。

### 验收顺序

1. 在单独的 Nura 测试配置里验证驱动绑定，以及手指按下、抬起和 IPC
   中断。先保留原系统的回退入口。
2. 事件通了，再验证魅族原厂安全应用在主线 Linux 上能否完成一次新录入、
   识别已录手指、拒绝未录手指。QBT 事件本身只证明手指检测通过。
   当前 Marathon 内核配置没有启用 `CONFIG_QCOM_QSEECOM`，其传输层
   与魅族原厂 HAL 的兼容性仍待确认。如果半天内没跑通，记下最后通过的
   层和具体阻塞点。
3. 安全应用验证通过后，再对接 Marathon 已有的 `fprintd` 锁屏代码
   `crates/marathon-shell-native/src/security.rs`，校准屏上按压位置，
   保留 PIN 回退。指纹试验有独立的验收结论，再决定进哪一版镜像。

### 2026-12-14 第一轮真机结果

- 通过直连 USB SSH 和本机 USB 调试 shell 确认系统为 Marathon `26121302`、
  内核为 `7.3.0 #185`。独立 aarch64 试验模块的 vermagic 与现机一致，运行内核
  导出了模块使用的全部 16 个符号。试验用设备树覆盖层通过离线合并检查。
- Flyme 运行时 `fp_1v8-supply` 的引用解析到 PM8550 `ldob4`。本轮按该引用添加
  临时 regulator，内核报告供电已启用、设定值 1800 mV。试验驱动成功绑定，
  GPIO 40 的手指检测双边沿分配到 IRQ 284，GPIO 41 的 IPC 下降沿分配到 IRQ 285。
  原厂感应区坐标为 1080×2400 下的 `(540, 1796)`，宽 190 像素。用户亮屏按压并抬起
  五次，两条 IRQ 计数都保持为 0。本轮没有启动原厂指纹 TA，手指事件和 IPC 尚待验证。
- `/dev/tee0` 的 `TEE_IOC_VERSION` 成功，返回 `TEE_IMPL_ID_QTEE`，启动日志报告
  QTEE `5.2.0`。现机启用 `CONFIG_QCOMTEE=m`，`CONFIG_QCOM_QSEECOM` 关闭，且
  没有 `/dev/qseecom` 或 `/dev/smcinvoke`。原厂 `libqfp-service.so` 调用
  `libQSEEComAPI.so` 的应用加载和命令接口。下轮先核对主线 QTEE 对象接口是否能为
  魅族原厂协议加载并初始化签名的 `fingerprint` TA，再重复 IRQ 采样。录入、识别和
  拒绝未录手指均待验证。
- 采样后已卸载试验模块，核实覆盖层设备、临时 regulator 和手机端试验文件均已移除。
  未重启或刷写分区。载入树外模块给本次运行的内核留下 `O` 标记。源码、离线合并产物
  和实测日志保存在 `temp/meizu20-qfs4008.pV2A7S/`。

### 2026-12-14 第二轮真机结果

- 用 Qualcomm `quic-teec` 的常规凭据注册入口通到主线 `/dev/tee0`。标准加载器
  UID 3 和 Flyme `IQSEEComCompatAppLoader` UID 122 都返回可用对象。Flyme
  `fingerprint.b00` 至 `.b08` 按 ELF 程序头重组，校验重叠字节及 `.mdt` 中的头部和
  签名段。原厂镜像大小是 17,195,096 字节，SHA-256 为
  `1ceb79e85435c08aab0cb37911e71cf7a9491da679ac00935cccae02cd571f97`。
- 现核 QTEE 的内联缓冲上限为 4 MiB，现有共享内存分配走 buddy allocator。试验期间
  热替换 `qcomtee` 模块，大缓冲改用连续页分配，小缓冲沿用原逻辑。原厂签名镜像通过
  `loadFromRegion` 和 Flyme 下游使用的 `loadFromBuffer` 都能加载，随后能正常卸载。
  `loadFromBuffer` 返回分发名 `fingerprint`。
- 两种加载方式之后，`queryInitStatus` 的 ioctl 均成功，QTEE 却返回 `-90`
  (`QCOMTEE_ERROR_DEFUNCT`，对象引用不可访问)，没有有效的指纹协议响应。加载前、
  加载成功后、第一条调用后和卸载后的 `lookupTA("fingerprint")` 都返回 `2` 且无对象。
  最后一次试验同时绑定 GPIO 40/41 并启用 L4B，按 Flyme 默认容器和空配置调用
  `openFramework`，仍得到 `-90`，两路 IRQ 均无变化。下次需比对 Flyme 冷启动中
  `QSEECom_start_app` 到首条成功命令之间的凭据、共享缓冲和依赖服务。
- 原装 `qcomtee.ko.zst` 已恢复并重新通过加载器查询。试验 TA 已卸载，临时 GPIO、
  regulator、定时单元和手机端文件已清理。未刷机、重启、录入或删除指纹。
  脚本、试验补丁和日志保存在 `temp/meizu20-qfs4008.pV2A7S/tee-stage/`。

### 2026-12-14 Flyme 冷启动取证前置

- 2026-10-19 的 Flyme 启动内核日志显示，`qfp-daemon` 以 UID 1000 在开机后约
  4.32 秒打开两条 QBT 通道并启用 IPC，约 7.20 秒启用手指检测。2026-12-05 的
  指纹日志从开机约 16 分钟后开始，覆盖识别成功，缺少启动时的 TA 加载和框架初始化。
- 对照同版本 Flyme 用户态 `libQSEEComAPI.so`，`lookupTA` 的方法号为 2，参数还包含
  一个 4 字节 ELF class 输出缓冲。此前探针采用了下游内核头的两参数版本，所以它的
  `lookupTA` 返回码 2 无法用来判断 TA 是否在运行。探针已按 Flyme 用户态接口更正并
  重新编译，等待下一次 Marathon 真机验证。Flyme 库和 Qualcomm Linux 示例都用
  `IClientEnv` 方法 2，向安全侧提交调用者的真实 UID 和时间。第二轮 Marathon 试验
  在 USB 调试 shell 中以 UID 0 运行，用户态凭据仍需与 Flyme 对照。
- Flyme 冷启动后优先采集 `qfp-daemon`、`smcinvoke`、`qseecomd` 和 QBT 的启动记录。
  ADB 采集脚本为 `temp/meizu20-qfs4008.pV2A7S/tee-stage/capture-flyme-start.sh`，
  只读取系统状态和相关日志。

### 同机型 Android 移植的公开证据

- `meizu20-m2381` 的 [GKI 构建仓](https://github.com/meizu20-m2381/android_kernel_meizu_m2381-gki-build)
  配套模块仓已公开同机型的 [QBT 驱动实现](https://github.com/meizu20-m2381/android_kernel_meizu_m2381-modules/blob/b39fcae2854054d0b72d587037f8b34f8529585a/qcom/soc/soc_qcom/qbt_handler.c)。
  源码确认 1.8 V 供电、手指检测双边沿和 IPC 下降沿，可优先用它核对本机 GPIO 和中断逻辑。
- `meizu-m2381` 的 [AOSP 实机验收](https://github.com/meizu-m2381/android_manifest_meizu_m2381/blob/8e265796743ec46f087afbfb17189d94db86e619/docs/fingerprint-adaptation.md)
  记录了 QFS4008 录入及锁屏解锁通过。公开仓保留 `/dev/smcinvoke` 相关内核模块和 HAL
  配置，原始日志由维护者私下保存。其 [Flyme 12.7 vendor 仓](https://github.com/meizu-m2381/proprietary_vendor_meizu_m2381)
  的 `qfp-daemon`、`libQSEEComAPI.so`、`libminkdescriptor.so` 及全部指纹 TA 分段的
  SHA-256 与本地 Flyme 12.6 对应文件一致，`libqfp-service.so` 的原始文件不同。
  已从公开 LFS 下载 Flyme 12.7 的原始 `libqfp-service.so` 并按设备仓声明的 SHA-256
  校验，另存了同机型 QBT 源码。两份资料在
  `temp/meizu20-qfs4008.pV2A7S/tee-stage/flyme-12.7-public/`。静态比对了两版 HAL，
  `queryInitStatus` 函数机器码一致，`openFramework` 的命令号与请求、响应长度一致。
- 若可取得维护者的同机型冷启动日志，优先索取 `qfp-daemon` 从启动到首条成功命令的时间线，
  以及同一窗口的 `smcinvoke`、`qseecomd` 和 QBT 消息。两组公开仓缺这段原始日志；
  本机 Flyme 已补采冷启动和解锁，结果见下。

### 2026-12-14 Flyme 真机取证

- Flyme 12.6.0.0A，vendor build `1764128685`。开机后 69.65 秒采集
  `/home/ri/work/meizu20/meizu20-m1/flyme-coldboot-20261214-072809/`，已通过
  root 读取内核日志。用内核的开机相对时间排序，避免早期 Android 日志的时钟跳变。
- 4.016 秒 `qfp-daemon` 启动，4.076 秒系统以 UID 1000 识别其指纹 HAL，4.082 秒
  打开两个 QBT 通道并启用 IPC，7.063 秒启用手指检测。4.084 秒和 4.202 秒的
  init 记录分别确认 `qseecom-service` 和 `vendor.qseecomd` 已在运行。
- `qfp-runtime.txt` 确认 `qfp-daemon` 的 UID/GID 为 1000，SELinux 域为
  `vendor_qfp-daemon`，持有 `/dev/qbt_fd`、`/dev/qbt_ipc`、
  `/dev/dma_heap/qcom,qseecom` 和一个 DMA-BUF 文件描述符。采样只能确认运行时
  打开的描述符。日志未记录 TA 装载接口、缓冲区与首条命令的对应关系或首条命令返回值。
- 原厂内核 6.994 秒的 `-90` 来自 `process_tzcb_req` 的无效回调服务端，之后仍启用
  了 QBT 手指检测。Marathon 的 `-90` 出现在向 TA 对象发送首条命令时，需按调用点区分。
- 用户确认完成一次 PIN 解锁和两次指纹解锁。指纹日志及手机时钟与 uptime 采样见
  `/home/ri/work/meizu20/meizu20-m1/flyme-first-unlock-20261214-072823/`。
  `KeyguardUpdateMonitor` 在北京时间 07:31:04.298 和 07:31:08.247 两次记录指纹
  认证成功。两次均为先按下、再认证成功、后抬起。两次按下和抬起的内核时间分别为
  245.842/246.538 秒和 249.788/250.282 秒。第一轮抬起后、第二轮按下前，
  247.155 秒另记录一次 QBT IPC（事件 3）。第二轮窗口内未见新的 QBT IPC。
  两个取证目录均有已核验的 `SHA256SUMS`。
- 录音机基线见 `/home/ri/work/meizu20/meizu20-m1/flyme-mic-20261214-073441/`。
  44.1 kHz 双声道 MP3，外放段（4–19 秒）左右 RMS 为 −39.67/−34.92 dBFS，峰值
  −18.94/−14.90 dBFS，解码样本均未达到满刻度。解码有一条 MP3 警告。录音态启用
  TX 宏 DEC1/DEC2，对应 DMIC1/DMIC2，两个硬件增益均为 84（0 dB）。
  此数据用作应用层参考，比较时记录声源、摆位和编码。音频及手电静态基线另存
  `/home/ri/work/meizu20/meizu20-m1/flyme-audio-torch-baseline-20261214-073313/`。
- 本轮 Flyme 取证已收尾，以上四个归档的校验清单均通过。用户确认 Nura 已完成相机、
  视频和手电取证。后续先推进 Marathon，待有结论后由 Nura 按需吸收。

### 2026-12-14 第三轮真机结果与 GLM 接手入口

**从 `queryInitStatus` 的 `-90` 接手。** 手机当前运行 Marathon `26121303`、内核
`7.3.0 #185-meizu-meizu20`。主线 QTEE 能加载、查到和卸载原厂签名 `fingerprint` TA。
录入、识别和拒绝未录入手指均待验证，Marathon 锁屏尚未接入。

[构建 49178223886](https://github.com/RiverKawa271828/Marathon-Shell/actions/runs/49178223886?check_suite_focus=true)
已成功，提交为 `7d55ab5a8`，页面列出三项工件。本轮用 USB 直接核对运行镜像与内核，
云端三项工件的下载校验仍未完成。`greetd`、`meizu-wowlan` 和 `ModemManager` 均为
active，`greetd` 在开机约 30.75 秒建立用户会话。整机体验验收另行记录。

修正后的 `lookupTA` 参数是应用名输入、4 字节 ELF class 输出、对象输出。魅族下游
`IQSEEComCompatAppLoader.h` 将返回码 23 定义为 `APP_NOT_LOADED`。原装模块的空载
查询实际返回 23，第二轮两参数探针得到的 2 已由新结果取代。

| 检查点 | UID/GID 0 | UID/GID 1000 |
| --- | --- | --- |
| 正常注册客户端、打开 UID 122 兼容加载器 | 成功 | 成功 |
| 加载前 `lookupTA` | 23，无对象 | 23，无对象 |
| `loadFromBuffer` | 0，名称 `fingerprint` | 0，名称 `fingerprint` |
| 加载后 `lookupTA` | 0，有对象，`elf_class=2` | 0，有对象，`elf_class=2` |
| 用查到的对象发 `queryInitStatus` | ioctl 成功，QTEE `-90` | ioctl 成功，QTEE `-90` |
| 失败后再次查询 | 对象仍可查到 | 对象仍可查到 |
| 显式卸载并复查 | 卸载 0，查询 23 | 卸载 0，查询 23 |

两组对照使用同一签名镜像与大缓冲试验模块。UID/GID 1000 通过私有挂载命名空间访问
同一个字符设备，备用节点只在试验中可见，原 `/dev/tee0` 保持 `root:root 0600`。
这轮只改变进程 UID/GID，Flyme 的 SELinux 域、DMA 堆及 QSEECom 依赖服务仍是待查变量。
本轮未另行加载 QBT GPIO 试验模块。第二轮已有启用 GPIO/L4B 后调用 `openFramework`
仍返回 `-90` 的对照。

**设备收尾。** 原 `qcomtee.ko.zst` 已重新加载，文件 SHA-256 为
`38a76c3b504a074fbc86e4c56fff66bca9b925f8362c09b3aa41f71f05f348c4`，模块 taint 为空，
引用数为 0。两个临时 TA 均已显式卸载，回滚定时器已停，`/run` 和 `/dev` 未发现本轮
试验目录。全局内核仍带本次加载树外模块留下的 `O` 标记。本轮没有重启、刷机或修改指纹记录。

**本机材料。** 以下路径均相对 Marathon-Shell 仓库根目录。GLM 若接手同一工作区，可直接读这些
本机文件。`temp/` 内的诊断件和日志目前未跟踪，单独拉取 Git 仓库时需另外提供这些文件。

| 路径 | 用途 |
| --- | --- |
| [`live-26121303-stock-lookup.txt`](../../../temp/meizu20-qfs4008.pV2A7S/tee-stage/live-26121303-stock-lookup.txt) | 原装模块，修正后的空载查询。 |
| [`live-26121303-client-comparison.txt`](../../../temp/meizu20-qfs4008.pV2A7S/tee-stage/live-26121303-client-comparison.txt) | 两组 UID 的完整阶段结果、卸载与恢复记录。 |
| [`qfs4008-tee-probe.c`](../../../temp/meizu20-qfs4008.pV2A7S/tee-stage/qfs4008-tee-probe.c) 和 [`build-probe.sh`](../../../temp/meizu20-qfs4008.pV2A7S/tee-stage/build-probe.sh) | 当前探针及 aarch64 静态构建入口，依赖上一级的 `quic-teec/` 和 `QCBOR/`。 |
| [`compare-client.sh`](../../../temp/meizu20-qfs4008.pV2A7S/tee-stage/compare-client.sh) 和 [`SHA256SUMS`](../../../temp/meizu20-qfs4008.pV2A7S/tee-stage/SHA256SUMS) | 模块热替换、回滚及 UID 对照脚本与主机侧工件校验清单。脚本接收手机 `/run` 下已暂存的目录，其中包含 `qfs4008-tee-probe`、`fingerprint.elf`、`qcomtee.ko` 和空 `device/`。主机侧试验模块位于 `tee-stage/qcomtee/qcomtee.ko`。 |

**接手顺序。**

1. 优先静态比对 Flyme 12.6 `vendor-dig/vendor-root/lib64/libQSEEComAPI.so`
   中 `QSEECom_start_app` 到 `QSEECom_send_cmd` 的对象取得、共享内存与依赖服务，
   结合 Flyme 冷启动归档及 `qfp-runtime.txt`。重点核对应用加载使用的缓冲与 HAL 命令
   缓冲各自的分配、注册、生命周期，以及 `qseecom-service`、`vendor.qseecomd` 的作用。
   现有 Flyme 日志只证明这些服务与 DMA heap 在运行时存在，首条命令的缓冲对应关系尚未取得。
2. USB 直连可先用 `/home/ri/work/nura-meizu-m2381/tools/devsh.py` 读取手机基线，
   `--iface` 选宿主带 `172.16.42.2/24` 的 USB 网卡。若用 SSH，从这条直连调试链路
   读取设备的 `/etc/ssh/ssh_host_ed25519_key.pub` 核对当前主机密钥。
   新试验只改变一个已确认的变量。每次记录 ioctl 返回、QTEE 返回、TA 协议状态和卸载后查询。
3. 首条 TA 命令成功后，再结合 GPIO 40/41、L4B 和屏上坐标验证按下、抬起及 IPC，随后
   验证录入新手指、识别已录手指和拒绝未录手指。通过后接入 fprintd，真机验证按压位置、
   唤醒和 PIN 回退。日志采集排除指纹图像、模板、认证令牌和 `persist` 内容。

### 其余待办与合并构建

手电筒排在指纹试验之后。现机已应用 IPA/APN 修复，普通重启后
中国移动自动使用 `cmnet`。短信收发由用户实测通过，已有记录。

1. 从 `crates/marathon-shell-native/src/flashlight.rs` 入手。
   当前按 LED 名称排序后选第一项，魅族会选到不会点灯的
   `white:flash`。对照 Nura 的 `meizu-torch-mirror.sh` 和现机
   `/sys/class/leds`，核实能点亮的 SY7808 两路
   `white:flash_1`、`white:flash_2`，以及各自的亮度范围和熄灭行为。
2. 修复 Marathon 的手电筒选灯和开关，随后从活跃待办继续挑独立问题。
   逐项做必要的代码检查，记录每项改动和候选镜像的验收条件。
3. 累积多项修复后，与工作区已有的 IPA/APN 改动一起构建魅族 20
   候选镜像。跑设备清单、电源回归和发布检查，核对同批 ESP、
   rootfs 与校验和。定版后集中验收这批改动。

### 2026-12-14 指纹移植转入独立仓库

屏下指纹从本仓库拆出，作为独立项目推进：`/home/ri/work/qfs4008-linux`
（项目名按芯片定，机型无关——其他机型可复用探针与 ABI 笔记；Meizu 20
材料在其 `docs/meizu20/` 下。git 已初始化，GitHub 远端建好后同步）。
本节只记里程碑；过程细节、-90 排查状态与下一实验都在该仓库
`docs/meizu20/state.md`，ABI 取证在 `docs/tee-abi-notes.md`，Flyme 材料
地图在 `docs/meizu20/flyme-forensics.md`。

本轮完成（静态比对收口，无真机操作）：探针 10 参 sendRequest 与魅族
下游内核自带 `IQSEEComCompat.h` 的 ABI 完全一致（counts `0x424` =
`ObjectCounts_pack(4,2,4,0)`；Flyme lookupTA 变体 `0x1011`、
loadFromRegion `0x1101` 均对上）；反汇编 `libQSEEComAPI.so` 证实 Flyme
两条 send 路径的 smo1..4（args[6..9]）全为空对象——「漏传回调对象」
假设排除；`-90 = QCOMTEE_ERROR_DEFUNCT` 的两个产生点（QTEE 侧对象
失效 vs HLOS 回调分发器）已定位，判别实验（抓首条命令失败窗口的
`TEE_IOC_SUPPL_RECV`）已写入该仓库 docs/state.md。tee-stage 工具已
字节一致复制入新仓库并提交（`890265e`、`f970cb3`），temp/ 原件保留
作现场证据。

### 2026-12-14 指纹 -90 根因收窄（第 4-6 轮真机）

过程细节与证据链在 `/home/ri/work/qfs4008-linux/docs/meizu20/state.md`
（提交 `e652275`）。要点：插桩探针 + kprobe 双层观测证明失败窗口内
QTEE 零回调（H-B 排除，含内核代答变体）；同环境对照 TA
`secstoreapp64`/`mzifaa64` 加载+首条命令全绿（compat 通路无恙，
`-90` 为 fingerprint TA 特有）；延迟与重试均无效。根因模型：TA 初始
化依赖 HLOS 侧注册到 QTEE 的 QSEE 服务（ssgtzd 的 SFS 文件服务、
biometric 事件监听等，qseecomd 监听以 RPMB 就绪为前提），Marathon
无 smcinvoke、无这些守护进程，TA 起不来报 DEFUNCT。修复路线
R-a（CAF ssgd 公开源调研）/R-b（libqfp-service 初始化序列反汇编）/
R-c（主线 qcomtee 上实现 HLOS 服务端，需立项）见 state.md。
本会话设备收尾已核验：原装 qcomtee 模块恢复（taint 空、refcnt 0、
SHA-256 `38a76c3b…`），`/run` staging 与 kprobe 事件已清。

### 2026-12-16 Marathon 手电筒

Shell r604 对设备树 `meizu,meizu-20` 直接选择两个 SY7808 通道，快捷开关
与相机的 `Flashlight1` 共用这条路径。用同一份 Rust 选灯和写入代码在
真机以 Shell 用户执行，PM8550、SY7808 第一路、第二路的亮度读回依次为
`0/17/17` 和 `0/0/0`。现机仍运行 Shell r603，快捷开关与相机的整体验收
等待 r604 候选。PipeWire 现机可枚举四个 libcamera 输入，Shell 也已识别
震动马达。相机逐镜头取流、实际震感和麦克风/听筒电平继续按专项验收。

## 历史方案 · 魅族 20 主摄自动对焦

**下一轮相机会话优先做 S5KGN5 主摄自动对焦。** 现机镜像 `26121303` 已应用相机热修。
四路传感器均取得过 RAW 帧。主摄已验证拍照预览和 1080p 录像，前摄已用 GRBG
出帧且系统相机成功保存照片。现机 V4L2 子设备只列出四颗传感器，主摄镜头执行器
尚未枚举。相机应用已有连续对焦和点按对焦入口，会根据 libcamera 的 `AfMode`
决定是否启用。

1. Flyme 的 GN5 模组配置将 AF 写为 `gt9764ba_s5kgn5sp`（8 位地址 `0x18`），
   OIS 写为 `raa305315_s4h`。真机 `#185` 只有 GN5 传感器子设备
   `s5kgn5sp 3-003d`。内核包 r185 在 CCI0 master 1 的 `0x0c` 加入镜头，
   通过 GT9769 兼容项使用现成的 `dw9768` 模块，并以 `lens-focus` 关联 GN5。
   原厂 AF 电源是 PM8008J LDO6（2.8 V）。镜头 VIN 使用 GN5 的 1.8 V IO 电源。
2. libcamera 的 `s5kgn5sp.yaml` 沿用默认成像流程并启用软件 ISP 的 `Af` 算法。
   手机从 Mu 的 FdtBlob 取得设备树，测试时需要带同一份 DTB 的 Mu 和配套内核模块。
   先在 V4L2 验证一小段行程有可重复的镜头位移，再确认 libcamera 提供
   `LensPosition`、`AfMode` 与 `AfState`。
3. 用近处文字和远处目标验证连续对焦、点按对焦和拍照时保持焦位。切换镜头或退出重开
   后复测，确认主摄预览稳定。优先在手机上检查清晰度，只记录控制值、状态和结果。
   验证产生的照片、录像和原始帧用完即删，禁止上传或提交。

已从固定的 r184 源包用 LLVM 23 构建 r185 ARM64 内核及模块，并在封装后验证
`dw9768` 的 GT9769 模块别名。Mu RELEASE 镜像解出的 FdtBlob 与内核打包的 DTB
逐字节一致。libcamera 的 71 个补丁应用通过，GN5 配置安装路径和源文件校验通过。
本机构建工件和校验清单位于
`/home/ri/ubuntu/.cache/marathon-build/meizu20-gn5-r185.kJfo8Q/`。
真机仍为 `#185`，镜头位移和应用对焦等待配套镜像上机后验收。

完整候选镜像和三路镜头验收、相机补光、色彩调校与景深虚化继续待办。

## 2026-12-20 上游同步

本地合并 `9efc648a1` 纳入 Marathon 上游 `6183adf64..8a4e1e39a` 的
193 个提交。相机、手电筒和 GN5 自动对焦的工作区改动已恢复，留待下一轮魅族云端候选。

- 快捷设置增加连接、电池、闹钟和日程卡片，修复亮度和音量拖动后与系统状态不同步的问题。
- 合成器处理触屏热拔、隐藏窗口帧回调和卡住的 page flip。相机取景、视频播放和导航可通过 Wayland 请求保持亮屏。
- 应用重新启动和失败处理、安装与卸载的中断恢复、状态文件的原子写入都有更新。
- Hub 新增未读筛选，Calendar 与 Hub 可显示 CalDAV 日程，邮件通知可直达邮件。Deckard r71 将同一批 Android 通知合并提示。
- SIM 热插拔、分段短信和独立 APN 的 MMS 有上游修复。魅族仍用自己的 ModemManager、IPA 和 APN 配置。
- 上游 CI 改用分组缓存、设备层与系统层分离的构建流程。魅族保留显式构建目标和 Mu 的 ESP/rootfs 布局，集成共享的 phone 与 Android 层。

首次设置继续保持亮屏直到完成或手动熄屏。Wi-Fi 依赖保留在基础包 r84。设备层、
各目标的构建计划及缓存键、Duranium 补丁序列和电源回归已在本地核对。

## 下个会话 · 魅族 20 单轮云端候选

目标是用一轮云端构建带上已同步的上游、Marathon 工具箱、GN5 自动对焦、
三路相机修复和双路手电筒。当前基线是 `meizu20-port` 的 `9efc648a1`，
相机、手电筒、内核和打包改动仍在工作区。

1. 先处理工具箱源包。用户确认工具箱已重写并适配 Marathon，入口是本机
   `/home/ri/work/meizu20-tools` 的 r52 提交 `c970c25`。当前 APKBUILD 的
   r52 下载地址返回 HTTP 404。按该提交准备可下载的源包，核对 SHA-512，
   做一次单包编译并核查独立 QtQuick 前端和桌面启动入口。
2. 补齐工件配套检查。旧镜像与 r185 的 `kernel.release` 都是 `7.3.0`，
   核对 ESP 所用内核 APK 与 rootfs 内安装的包版本及内容。让 CI 导出该批
   DTB 的校验和，与配套 Mu 中的 FdtBlob 比对。已验证的本地 Mu 和 r185
   工件在上一节相机交接所列目录。
3. 收口相机和补光。检查拍照失败后预览恢复、换镜头和退出时补光熄灭，
   核对镜像包含 `dw9768`、GN5 对焦配置、设备相机默认值和工具箱入口。
   通过设备清单、电源回归与构建预检后，统一跑一次 `meizu-meizu20`
   云端候选，核对同批 ESP、rootfs、DTB 和校验清单。
4. 上机先做冷启动、首次设置、Deckard、`cmnet` 和短信回归，再验镜头位移、
   三路相机、手电筒与工具箱。最后单独记录真实 s2idle 的唤醒和 Wi-Fi
   恢复，以及音频、GNSS、蓝牙和震感。色彩调校和景深虚化根据三路相机的
   实测结果续排。

### 2026-12-20 工具箱单包上机

按用户安排，云端候选暂缓。工具箱 r52 已切换到提交 `c970c25` 的固定源码包，
SHA-512 通过，补齐了 abuild 所需的触发脚本。ARM64 APK 在本机构建完成，
SHA-256 为 `52e5bc8f6bdd72b33d7b0d6b170451d5fdc9d2381a76395325d38f76c96e442c`。

通过 USB 安装 `meizu20-tools-0.2.0-r52`。APK 签名和安装模拟均通过，实际安装
只添加这一个包。通过 Marathon 桌面入口启动，前台应用为 `meizu20-tools`，
`ringlight-gui` 运行中。热装后 preset 已启用 `ringlight-sensor.service`，但没有
立即启动。手动启动后，用户确认摇一摇生效，日志也记录了传感器触发和骰子灯效。
Shell 的应用列表已在现机触发重扫。工具箱图标沿用原图案，将外轮廓对齐到
Marathon 原生的 86 × 86 画布，并在现机更新桌面入口。GNSS 和指南针待验。

下一包 `r53` 已加入热装启动逻辑和图标尺寸补丁。Shell 源码也已加入系统应用目录
监听，使运行中的 Launcher 能发现通过 APK 安装的应用。用户确认重启后骰子灯效
生效。真机日志记录 `ringlight-boot.service` 播放并正常退出，摇一摇服务在新一轮
引导中处于运行状态。

这些改动已提交到 `bcd979243`，并进入
[魅族 20 云端候选 50547632852](https://github.com/RiverKawa271828/Marathon-Shell/actions/runs/50547632852)。

### 2026-12-20 中国移动 VoLTE

现机 `26121901` 已在中国移动 LTE 本网注册，`cmnet` 在线，ModemManager
通过 `qcom-soc` 提供 Voice 接口。未绑定 QMI 订阅时，IMS 查询返回
`InvalidOperation`。分别在 IMSA 和 IMS Settings 各自的 QRTR socket 上
绑定主订阅（值 0）再查询，确认 IMS 注册和语音已启用，初始注册状态为
`not registered`。WDS 配置已有 `ims` APN，未写入 modem 配置。

试跑 `81voltd 1.1.0` 后，基带向 QRTR 服务 770 请求数据连接，
ModemManager 创建并连接独立的 IPv6 `ims` bearer。IMSA 随后报告
`registered`，WWAN 上的 IMS 语音服务为 `available`。原 `cmnet` bearer
仍在线。USB SSH 会话调用 ModemManager Voice 被 PolicyKit 拒绝。用户从
电话应用试拨 10086，ModemManager 留下两条已结束的外呼记录，用户确认未打通。
重新启动临时服务时，基带拒绝重建 IPv6 `ims` bearer，返回
`call-already-present`，此时 IMS 未注册。已清理测试服务及其 bearer，
复核原 `cmnet` 仍连接。下轮从干净的基带会话重新注册，在 IMSA 同时报告
`registered`、语音 `available` 时试拨，并实时记录呼叫状态。

`81voltd` 已加入魅族 20 镜像打包，服务默认关闭。量产启用前还需完成
SM8550 AudioReach 通话音频链路。现机只枚举 `MultiMedia1 Playback`
和 `MultiMedia3 Capture` 两个 PCM。原厂 Flyme 的通话音频记录可用于对照
AudioReach 会话、听筒和麦克风的启停顺序。

### 2026-12-21 中国移动 VoLTE 外呼接通

02:02 两次试拨都在基带返回 QMI 48 `InvalidArgument` 后立即结束，当时
IMS 未注册。短暂关闭再开启蜂窝以及正常重启后，`81voltd 1.1.0` 仍收到
`call-already-present`。同一轮启动换用 `81voltd 1.2.0`，它把基带请求
中的 3GPP profile 2 传给 ModemManager，成功建立 IPv6 `ims` bearer，
随后 IMSA 报告已注册且 WWAN 语音可用。设备配方已更新到 1.2.0。

用户于 02:06 从电话应用拨打 10086，ModemManager 依次记录
`dialing → ringing-out → active`。用户确认听筒和免提均无声。接通期间
没有上报 audio port，现有媒体播放和录音 PCM 均为关闭状态。当前拓扑仅定义
MultiMedia1 到 Secondary MI2S 的播放链和 TX3 到 MultiMedia3 的采集链。
原厂通话日志另外记录了 PAL 启动 voice session、选择听筒并配置双麦。
后续需在 AudioReach 建立基带语音上下行，验证启停和两种输出切换。

试验结束后已清理临时 `81voltd` 和 profile 2 的 IMS bearer，确认
`cmnet` 在线。镜像服务仍默认关闭。Shell 已将 ModemManager `Start`
返回的错误转发给现有拨号失败提示，改动尚未上机。

### 2026-12-21 AudioReach 通话图离线核对

用上游 AudioReach Graph Services 的 ACDB 读取器
（`fd23d3f6eb060943ba637c819735cfc4f8d47934`）读取 Flyme 留存的
`kalama_mtp/MTP_acdb_cal.acdb`。听筒和双麦的查询键来自 Flyme 的
10086 通话日志。免提查询键来自同一套 `usecaseKvManager.xml`，
已验证 ACDB 存在对应图，尚无原厂免提切换的运行时对照。

| 路径 | 子图数 | 子图配置字节 | 跨子图连接配置字节 |
| --- | ---: | ---: | ---: |
| 听筒下行 | 5 | 4256 | 464 |
| 免提下行 | 5 | 3896 | 464 |
| 双麦上行 | 3 | 3968 | 296 |

三条路径的子图均由 ADSP（routing domain 2）处理。每条配置均含
APM control link（`0x08001061`）和送往 VCPM（实例 4）的
voice config（`0x08001162`）。Flyme 的通话日志还显示两组 hostless
PCM（106、108）分别打开，PAL 把 VSID `0x11c05000` 关联到语音会话，
再启动两路。主线 `audioreach_alloc_graph_pkt()` 目前只生成子图、
容器、模块和数据连接参数，现有魅族拓扑也只有媒体 PCM。

移植需要保留 ADSP 的语音配置和控制连接，补齐 VSID 与子图的
打开、准备、启动、停止和关闭，再接入目前可用的 Secondary MI2S
输出及 TX3 输入。上行板级输入需和现有拓扑核对，Flyme 使用的是物理
双麦配置。验收先核对 DSP 应答及挂断后媒体恢复，再分别试听筒、
通话中切免提、对端听麦克风。此次为离线阶段，尚未生成语音候选镜像。
复现工具和输出在本地 `temp/meizu20-voice-audio/`。

### 2026-12-21 内核语音会话原型

本地补丁 `temp/meizu20-voice-audio/0001-ASoC-q6apm-prototype-Meizu-20-voice-graphs.patch`
基于设备 APKBUILD 固定的 r184 内核源包。原型为魅族 20 提供
`off`、`earpiece`、`speaker` 三种语音路由。它用独立的 GPR port
和共享内存提交语音图，将 VSID `0x11c05000` 送给 VCPM，
并处理准备、启动、停止、关闭以及错误回收。媒体图占用端点时拒绝启动
语音图，语音图未关闭时保留端点占用。

已接入的 DSP 端点参数来自离线核对的模块实例：听筒 `0x4615` 与
免提 `0x43b1` 使用 Secondary MI2S，双麦上行 `0x43af` 选择 VA
codec-DMA TX0。这里完成的是 DSP 端口配置。机型驱动仍需在 hostless
通话时管理 MI2S 时钟、CS35L45 和 VA 宏的 DAPM 供电，以及挂断后的
恢复。还需准备经过确认的板级 `SET_CFG` 校准数据。

ARM64 内核语音对象已编译，`snd-q6apm.o` 已链接。固件打包器用三条
实际 ACDB 图和临时测试配置验证了听筒、免提两种容器与非法输入拒绝。
测试配置未作为真机固件保留，原型没有并入镜像配方。本轮没有构建或
刷写镜像。

### 历史计划 · r184 通话音频原型

从上节的 r184 内核原型继续。先在机型驱动里接入 hostless 通话的
Secondary MI2S 时钟和 CS35L45 输出供电，以及 VA 双麦采集供电。
免提切换时核对上行连续，挂断时核对媒体路径恢复。以现有受保护的
功放设置为起点，确认两种输出的板级校准和 VA 上行配置后，再生成
`voice-earpiece.mzv` 与 `voice-speaker.mzv`。

复现材料和构建产物均在本地 `temp/meizu20-voice-audio/`，包括内核补丁、
`pack-voice-graph.py`、ACDB 查询结果和 ARM64 `snd-q6apm.o`。这些材料
尚未提交。板级链路和校准齐备后，再把补丁与固件纳入同一候选镜像，
核对 ESP 与 rootfs 的内核工件配套。镜像构建完毕后由用户上机，
用另一台手机验证听筒、免提、麦克风和挂断后媒体恢复。

### 固定焦位画质对照的初始计划

用户反馈照片颜色不好看、白平衡偏、细节发软、画面发灰。先做 GN5 主摄，
稳定后按相同方法验 3P9 后摄和 GD2 前摄。保持 GN5 镜头执行器禁用，以固定的
镜头位置做画质对照。近摄失焦单独记录，清晰度基线选固定焦位下清楚的目标。

镜像 `26122001` 的真机日志确认 GN5 已加载 `s5kgn5sp.yaml`，但仍缺
libcamera sensor helper 和静态传感器属性。3P9 和 GD2 缺自己的调校文件，
回退到 `uncalibrated.yaml`。当前 GN5 文件只列算法，未提供机型专用的
白平衡、色彩矩阵或对比度标定。拍照会切换到 `StillCapture` 并保存第二帧，
实际选定的模式、成片尺寸，以及切流后白平衡和曝光是否稳定都要核对。
日志在 `temp/meizu20-26122001-live/camera.log`。

1. 用灰卡或中性灰、色卡、远处细字，在日光、暖光和弱光各做一组对照。
   固定场景、机位和照明，保存待比较的预览、RAW 和最终 JPEG，记录曝光、
   模拟增益、白平衡增益、色温（如有）、Bayer 排列、实际尺寸和裁切。
   用原始尺寸看细节，先定位差异出现在哪一步。
2. 先校曝光和白平衡。核对每个传感器的增益映射、黑电平与 RAW 位深，
   确认正在运行的 CPU 或 EGL 统计与 AWB 用的是同一量纲，并验证黑电平
   在白平衡前扣除。对照预览末帧和拍照第二帧的元数据，再决定是否需要
   保留 AWB 状态或等成片收敛。上游已有一例 [SoftISP 位深与 AWB 统计量纲问题](https://lists.libcamera.org/pipermail/libcamera-devel/2026-October/062453.html)，需在本机确认。
3. 白平衡稳定后，按镜头对照 Flyme 和色卡，调色彩校正矩阵、亮部过渡和对比度。
   原厂 `com.qti.tuned.*` 文件已在本机
   `/home/ri/work/meizu20/meizu20-m1/vendor-dig/vendor-root/lib64/camera/`，
   可提取对应传感器的参考参数，再按 SoftISP 的管线验证。
4. 对照 RAW、去马赛克后帧和 JPEG 的细节，排查错误裁切、放大、滤波、
   压缩、长曝光抖动和固定焦位的影响。确定细节丢失的位置后再调整降噪或锐化。
   验收看中性灰在日光和暖光下的偏色、亮暗部层次、原尺寸文字细节，
   以及预览和 JPEG 的一致性。测试原片留在本机，验收后清理。

### GN5 原厂调校候选

libcamera r16 的 `s5kgn5sp.yaml` 读取 Flyme 调校的 `refPtV1` 白点，取
R/G 和 B/G 的倒数作为白平衡增益。自动白平衡用这条曲线估计色温，色彩矩阵取
`cc13_ife_v2` 无闪光、DRC 增益 1、明亮区（lux index 1–190），按原始
色温范围保留矩阵平台。普通和 `_st` 两个原厂文件的上述数据一致。SoftISP
目前向 AWB 传固定 lux，因此使用平坦先验。黑电平候选是 10 位 64，AGC 按
内核驱动的寄存器码使用 1024 = 1×。弱光矩阵、色调曲线、降噪和锐化需等原片。
CPU 软件 ISP 和 EGL 去马赛克共用 CPU 统计。解包 RAW 的通道和在送入 IPA
前已归一到 8 位，AWB 在相同量纲扣黑电平。

26122001 上有一个单独的启动问题。USB 登录已恢复，GN5 传感器驱动绑定且
DW9768 已被黑名单禁用，但正在运行的 Mu 设备树仍有 GN5 的 `lens-focus`
引用。V4L2 异步枚举等待镜头，CAMSS 没有发布相机子设备，`cam -l` 为空。
本地与 `mu-fdtblob.sha256` 一致的候选 DTB 已移除此引用，镜像门禁也检查
内核包不含 DW9768 驱动。现机测试用的传感器模块在
`temp/meizu20-gn5-quality/`，仅跳过当前旧设备树的镜头等待，保留传感器
控制，模块只供临时加载。固定焦位下的成像验证以马达驱动始终未加载为前提。

真机验证已完成两种室内光。锁曝光后，原版 Flyme 候选在暖光下使白壳偏粉，
所以将 Bayesian AWB 向色温曲线的高 R/G、高 B/G 一侧的搜索范围放宽到
0.08。最终候选在较暖的一组仍偏暖，暂无色卡或已知色温光源完成绝对校准。
换白灯后使用 r16 同一套库对照原调校和候选，曝光均为 7996 µs、模拟增益
均为 1×。机位有小幅移动，在对应的两块未剪白白壳区域，原调校 RGB 中位数
为 (209, 206, 206) 和 (190, 188, 190)，候选为 (211, 205, 205) 和
(187, 185, 186)。候选保持接近中性，两组样片供本地复查。

GN5 同请求得到 4080×3060 GBRG RAW10（行距 5104）和 4072×3054
SoftISP RGBX。按应用的质量 92、4:2:0 对同一张 RGBX 编码后，键帽局部
亮度 RMS 差为 1.18/255，横向亮度梯度 RMS 从 2.75 降到 2.72/255。
RAW 的绿色采样中键帽细字已经发软，后续不宜先调 JPEG 质量或锐化。
系统相机用原调校实拍，预览为 1400×1050，StillCapture 为 4072×3060，
旋转和 MCU 对齐后 JPEG 为 3056×4064。光学固定焦位与曝光造成的软化
尚未单独分离，切往 StillCapture 后第二帧也尚未用候选做专项测量。

ARM64 r16 APK 位于 `temp/meizu20-gn5-quality/apks/`，已校验包内调校并
用拆包后的 cam、libcamera 和 IPA 在现机隔离运行。helper 将元数据中的
模拟增益从寄存器码 1024 正确表示为 1.0。测试期间 DW9768 保持未加载，
临时 GN5 传感器模块仍在运行，重启会恢复镜像里的原模块。系统相机仍用原调校，
没有系统级安装或刷机。原片和实验日志位于 `temp/meizu20-gn5-quality/`。

### 魅族 20 广角和前摄调校

libcamera r17 加入 3P9 广角 `s5k3p9sx.yaml` 和 GD2 前摄
`s5kgd2sp03.yaml`。两份调校分别取 Flyme `shinetech_s5k3p9sx04`
和 `shinetech_s5kgd2sp03` 的 `refPtV1`。3P9 色彩矩阵取
`cc13_ife_v2` 的明亮区（lux index 1–200）、无闪光、DRC 增益 1。
广角第一轮在暗部有紫偏。最终调校允许 AWB 沿原厂白点曲线的法向
再偏移，并用 55% 原厂 CCM 和 45% 单位矩阵，减轻暗部色偏的放大。
对比度 0.90，饱和度 0.88，保留自动曝光目标。GD2 原厂 IFE 和 BPS
的 `cc13` 都是单位矩阵，保留其白平衡调校，
无需额外 CCM。这两路保留 SoftISP 自适应黑电平。新 helper
将两路寄存器码 1024 均表示为 1×，曝光余量分别为 8、12 行。

前摄由用户翻转手机对准白色笔记本后采样。固定 5984 µs、1×，
同一片白壳的 RGB 中位数由原调校 `114/121/117` 变为 `125/122/125`。
硬件 RAW 为 3264×2448 CSI-2 RAW10，驱动标为 RGGB，SoftISP 使用
该机型已有的 GRBG 修正。对比在 r17 私有目录运行，系统相机仍使用
镜像自带的库和调校。原片、日志和 APK 都在
`temp/meizu20-gn5-quality/other-sensors/`。

广角最终对照固定 13996 µs、1×，白壳局部 RGB 中位数
`178/185/183 → 179/184/183`，暗部对应区域亮度中位数
`48.2 → 59.4/255`。自动曝光对照在约 28 ms、1× 时，候选将本组
靠近饱和的 RGB 样本比例从 3.05% 降到 2.59%，机位和画面有轻微变化。
暗角仍有残余紫偏，需要均匀灰场确认 lens shading。最终 r17 ARM64
包包含三路调校，已核对包内文件，真机从包材解出的库实测广角取流、
1× 增益及对比度和饱和度元数据。DW9768 仍关闭。

### 下个相机会话首项 · GN5 对焦

从 libcamera r17 和上述固定焦位样片继续。现机仍用旧 Mu 设备树，
其中的 `lens-focus` 在 DW9768 被禁用时会卡住 CAMSS 枚举。
临时 GN5 传感器模块跳过了镜头关联，只供本轮固定焦位测试，重启即失效。
当前候选镜像门禁要求 DW9768 关闭。对焦试验单独准备配套内核、Mu
FdtBlob 和 libcamera 配置，保留固定焦位配置作为回退基线。

1. 对照 Flyme 核实 GT9764 模组的供电、I²C 地址、寄存器行为和行程，
   确认拟用驱动的兼容性。核对内核模块、配套 DTB 和 Mu 内的 FdtBlob。
2. 启用测试配置后，先确认 V4L2 镜头子设备枚举。仅在已确认的行程内
   验证小步位移和重复性，再核对 libcamera 的 `LensPosition`、
   `AfMode` 和 `AfState`。
3. 在同一机位和照明下比较近处文字和远处目标，验收点按对焦、连续对焦、
   拍照切换到 StillCapture 时的焦位保持，以及切镜头和退出后的状态。
   与 r17 固定焦位 RAW 对照，确认对焦能改善多少清晰度。

### 2026-12-21 · GN5 对焦原位验证

现机 `26122001` 的 `#187` 内核仍由 Mu 提供含 `lens-focus` 的设备树，
镜头节点为 CCI0 master 1 的 `0x0c`，兼容项依次为 GT9764 和 GT9769。
为当前内核临时构建并加载 DW9768 模块，再加载镜像原有的 GN5 传感器模块，
V4L2 同时枚举 `s5kgn5sp 1-003d` 和 `dw9768 1-000c`。
GT9769 fallback 的依据见 [GT9764 设备树绑定讨论](https://lkml.iu.edu/2610.1/11464.html)。

用 r17 和临时 SoftISP AF 调校，在原机位以 29993 µs、1× 往返扫描
0–320 DAC。桌边线缆区域的亮度梯度平方均值从 113.3 升到 164.1
（去程 DAC 288），回到 DAC 0 后为 111.7。单次触发和连续模式均从
`Scanning` 进入 `Focused`，两次都停在试验上限 DAC 320。
这组结果确认镜头实际移动，当前上限和 `LensPosition` 映射仅用于试验，
尚不能用作距离标定。样片、扫描数据和日志见 `temp/meizu20-gn5-af.ilu2Cz/`。

原机位将试验范围扩大至 0–512 后完整重扫，线缆区域从 112.5 上升至
366.1（去程 DAC 480），回程峰值为 308.2（DAC 448），回到 DAC 0
为 111.7。前后扫描的峰值不同，需用已知距离的平面目标复核。

用设备上的 CameraController 离屏复测，点按路径进入 `FocusLocked`。
取景切到 4072×3060 StillCapture 时以 DAC 320 恢复焦位，切回取景时
仍为 DAC 320。JPEG 实际保存为 4064×3056。切至广角时
`focusSupported=false`，切回 GN5 时恢复为 true，并从单次切回连续对焦。
这次离屏运行从请求到取到静态帧约 11 秒。

结束时临时 DW9768 仍在运行，退出提权会话未卸载模块。普通 r17 配置
复查仍枚举四路相机。测试没有安装系统包或刷写 Mu；距离标定仍待换靶。

### 2026-12-21 · GN5 自动对焦镜像候选

在 `meizu20-port` 合并前几轮修复。内核 r190 恢复 GN5 镜头节点和
DW9768 模块，沿用 `Mu-m2381-gn5-r185.img` 的 FdtBlob 校验值，并保留
双路补光和 AW8697 RAM 触感驱动。libcamera r18 保留三路调校，
主摄加入实测过的 0–512 DAC 扫描范围。范围内的 `LensPosition`
映射仍是试验值。用户将在新镜像上检查近远对焦、点按和拍照焦位。

### 下个会话 · 验收已刷机的 `7b65619` 镜像

用户确认新镜像已刷完，真机验收留到下个会话。构建已通过对应的镜像门禁。
[GitHub Actions 构建 50811889287](https://github.com/RiverKawa271828/Marathon-Shell/actions/runs/50811889287)

1. 冷启动至桌面并确认 USB SSH 可用。核对现机的内核 r190、libcamera r18
   和 Shell r607，以及运行中的设备树有 GN5 `lens-focus`、V4L2 枚举出
   `dw9768` 和 GN5。配套 Mu 文件为 `temp/Mu-m2381-gn5-r185.img`，
   现机 Mu 配套关系待核对。
2. 从普通相机入口使用主摄，在同一机位对近处文字和远处目标测连续对焦与点按
   对焦。检查全分辨率照片是否保持焦位、切到广角和前摄再返回主摄是否正常。
   记下两个距离、锁焦结果和样片，留意焦位是否总落在扫描边界。
3. 回归三路相机拍照、双路补光和退出相机后的熄灯、快捷设置手电筒、键盘和
   滑块触感，以及冷启动后的传感器服务。

#### 点按对焦首轮验收

用户确认新镜像的主摄可点按合焦，每次点击都会先失焦再慢慢合焦。
`CameraSession::focusOn()` 每次发送 `AfTriggerStart`，libcamera 的
`AfAlgorithm::startScan()` 将镜头拨回扫描下限（GN5 为 DAC 0）再做粗扫和细扫。
刷机前用相同 0–512 DAC 范围采集的单次对焦日志中，`Scanning` 到 `Focused`
耗时约 3.50 秒，终点为 DAC 512。该记录仅作对比，现镜像的耗时和近远焦位待测。
功能项初步通过，重复点按失焦和合焦延迟作为体验问题保留。

用户授权连接后，通过 Meizu 20 的直连 USB 网卡登录 SSH。当前为 `26122101`，
安装内核包 `7.3.0_rc6-r190`，运行内核标记 `#191-meizu-meizu20`，
libcamera r18、Shell r607。运行设备树有 GN5 `lens-focus`，V4L2 枚举
`s5kgn5sp 3-003d` 和 `dw9768 3-000c`。传感器代理和 `meizu-sensorspd` 均 active。

在手机当前朝向用镜像自带的 `CameraController` 离屏测试。同一点两次触发，
分别在 3.521 和 3.610 秒后报告 `FocusLocked`。第二次锁在 DAC 512，切换到
全分辨率拍照时恢复该焦位，返回取景时仍为 DAC 512。JPEG 为 4064×3056，
本次从调用拍照到曝光帧约 11.18 秒，保存完成约 11.43 秒。当前场景距离未标定，
近远目标的焦位及成片清晰度仍待验收。

另一次离屏测试走完主摄→广角→前摄→主摄。广角及前摄均正常出取景帧，
对焦能力为 false，切回主摄恢复为 true。三次切换后等首帧各约 10.8–11.2 秒，
普通相机界面的拍照及切换耗时待测。测试日志为
`temp/meizu20-af-accept.ct4zzb/current-scene.log` 和 `switch.log`。

#### GN5 点按对焦提速候选

Flyme 12.6 的 `com.qti.sensormodule.shinetech_s5kgn5sp.bin` 把
`gt9764ba_s5kgn5sp` 的正反向阻尼等待都设为 7000 µs。按这个量级缩短
SoftISP 扫描前的等待，跳过两个有效统计帧。连续对焦判断场景变化仍用五帧。
GN5 粗扫改为 48 DAC 一步，细扫改为 12 DAC 一步，保留 0–512 DAC 的真机
试验范围。原厂初始码 40 缺少本机 EEPROM 的近远校准点，暂不写进距离映射。

libcamera r19 增加 GN5 的复按复核。在同一窗口或窗口内的小幅偏移上，
保持上次锁焦位置并比较两次新统计，亮度归一化后的对比度都在锁焦值的
8% 内即可确认。换窗口或对比度变化超过阈值时，做正常扫描。
在 r18 真机上单独测试新扫描步长和两帧等待，离屏同点的两次合焦为
2.468 秒和 2.547 秒。该轮未启用复按复核。

r19 的 aarch64 构建及 `ipa:af` 单元测试通过。在 `26122101` 上用临时库
和镜像自带的 `CameraController` 离屏复测，首次点按 2.461 秒，按在附近
（归一化横坐标 0.500→0.515）0.557 秒，“Confirmed existing focus”
明确记录镜头保持 DAC 512。移到另一个对焦窗口（0.230）后重新扫描并在
2.535 秒合焦。系统包仍为 r18。这组数据来自当前机位，距离标定和普通相机
界面复核仍待做。日志为 `temp/meizu20-gn5-af-opt.rSxzpS/qml-r19-retry.log`。

### 下个会话 · 魅族 20 VoLTE 通话无声

优先恢复蜂窝通话双向语音。此前中国移动外呼在 `81voltd 1.2.0` 建立 IMS
承载后已进入 `active`，当时听筒及免提均无声。现机 `26122101` 的 r190
内核和设备包已包含通话候选，接手入口见 [通话音频说明](VOICE-AUDIO.md)。
本地镜像核对到 `81voltd 1.2.0-r2` 和两个 systemd 单元；两份 `voice-*.mzv`
不在镜像中。本地测试固件包为 `temp/meizu20-voice-audio/meizu20-call-firmware.tar.gz`，
包含按 Flyme ACDB 生成的听筒与免提语音图，首次实机启动待验证。

1. 通过 USB SSH 确认当前内核、两个服务、`/sys/bus/aprbus/devices/*/voice_route`
   和手机上的语音固件。核对本地固件包与现有文件，缺失时按说明暂装测试固件，
   手动启动 IMS 和通话音频服务。先确认 IMS 已注册、WWAN 语音可用且 `cmnet` 仍在线。
2. 用电话应用和已约好的第二台手机测试外呼、来电接听及双向语音。同步记录
   ModemManager 状态、`meizu-call-audio` 日志和内核 APM/VCPM 回执。若接通无声，
   优先定位语音图启动、听筒和免提输出以及 VA 双麦上行在哪一步断开。
3. 验收通话中切换听筒和免提、对端静音与恢复，挂断后语音图释放、媒体播放和录音恢复。
   本轮保持服务按需启动，收尾复核蜂窝数据和媒体路径。相机 r19 候选的工作区改动和
   离屏日志已保存，当前手机仍运行 libcamera r18。

#### 2026-12-22 真机结果与 GLM 接手入口

- `26122101` 首次检查时，中国移动 LTE 注册正常，`cmnet` 已连接。两项服务均未启动，
  IMS 未注册，用户外呼从 `dialing` 直接结束。安装本地两份 `voice-*.mzv` 并手动
  启动 `81voltd.service` 与 `meizu-call-audio.service` 后，独立 IPv6 `ims` bearer
  连通，IMSA 确认注册，`cmnet` 保持在线。两个服务仍是按需启动。
- 首通外呼建立过 `earpiece` 路由，用户听到声音。日志在切免提时仍为 `ringing-out`，
  已听到的声音可能是网络回铃，接通后的听筒下行和双麦上行仍需实测。切免提时 DSP
  报 `voice graph cleanup failed: -121`，随后 `speaker`、`earpiece` 和 `off` 均返回
  `-EREMOTEIO`。下两次外呼都走到回铃，其中一次进入 `active`，音频路由一直是 `off`。
- 空闲时开启 `file q6apm-meizu-voice.c +p` 后重试 `off`，`dmesg` 记录 DSP 拒绝
  `APM_CMD_GRAPH_CLOSE`（`0x01001004`），状态为 `0x1`。同时媒体播放 PCM 仍因
  端点占用报 `-EBUSY`。`journald` 的 `MaxLevelStore=info` 会滤掉这条动态调试信息，
  下次请同时保存 `dmesg`。已在确认无通话后重启以清理 DSP 状态。
- 下一步在干净启动后，先确认听筒接通及正常挂断，再打开动态调试重现一次切换并抓到
  **第一个**被 DSP 拒绝的 opcode 和状态。此前只拿到了后续 CLOSE 回执。重点检查
  `0003-meizu20-audioreach-voice.patch` 的 `voice_start()` 和 `voice_close()`。
  驱动在 `GRAPH_OPEN` 得到回执前便登记全部子图，CLOSE 失败时继续占用媒体端点。
  需要核对 OPEN 拒绝或部分成功后的实际子图状态，随后再验证回退听筒和媒体恢复。

现场日志在 `temp/meizu20-voice-audio/live/`，主要看 `baseline.log`、
`call-session.log`、`call-states.log` 和 `kernel-call-session.log`。

#### 2026-12-22 GLM 轮：免提根因修复，通话切换全流程通过

动态调试抓到了**第一个**被拒 opcode：切免提时 DSP 拒绝
`APM_CMD_GRAPH_OPEN`（`0x01001000`）状态 `0x1`（`ADSP_EFAILED`），随后
清理 `GRAPH_CLOSE`（`0x01001004`）再被拒形成毒化。active 通话中与全新
启动后的空闲态都能复现，排除时序因素，确认 speaker 图载荷本身被拒。
本轮两个服务按需启动，`81voltd` 启动后 IMS 需要等基带重试（约 1 分钟）
才有 `ims` bearer；有一通外呼卡在 `dialing` 超过 20 秒，取消重拨后立即
回铃，属偶发。

根因在固件内容：Flyme ACDB 的 speaker 图在容器 `0xe0000002`（子图
`0xb0000002`）里带了一个模块 `iid 0x4044`、类型 `0x10027053`。该类型不在
上游 AudioReach 模块表里，应是 Flyme VCPM 私有管理的模块，裸 APM 建图时
DSP 无法实例化而拒绝整图。earpiece 图不含此模块，因此一直正常。逐容器
二分定位：`0xb0000002` 组去掉 `0x4044` 后 OPEN 立即通过，被拒点转移到
SET_CFG——`speaker.cfg` 里还有 6 条 instance 为 `0x4044` 的标定记录，剥掉
后全图空闲启动、释放全部干净。听筒侧的既有最小复测也证实 SET_CFG 阶段
失败本来就能自愈（CLOSE 正常、路由回 `off`），毒化只来自 OPEN 被拒路径。

修复已固化到 `temp/meizu20-voice-audio/build-firmware.sh`：speaker 图在
`0xb0000002` 组剥除 `0x4044`（CONN_LINKS/MODULE_LIST/MOD_PROP 三类记录）、
`speaker.cfg` 剥除 6 条标定、该组容器栈请求 `0x40000` 钳到 DSP 接受过的
`0x1000`。重建产物与真机验证版逐位一致（`b73dd6b0…`），
`meizu20-call-firmware.tar.gz` 已更新，手机上已是该版。

真机验证（`26122101` + r190 内核 + 修复固件）：外呼 10086，dialing 写
`earpiece`，回铃阶段写 `speaker` 返回 0 且 DSP 零拒绝，接通后保持 15 秒，
切回 `earpiece` 返回 0，挂断回 `off`；挂断后媒体播放与录音正常。本轮开机
dmesg 无任何 `voice DSP rejected` 与 `voice graph cleanup failed`。剩余
人工项：接通后免提外放和双麦上行要人耳确认（IVR 接听无法替代），以及与
第二台手机的双向对测。

驱动加固已写入仓库未刷机：`0003-meizu20-audioreach-voice.patch` 重新生成
（`temp/meizu20-voice-audio/kernel/…/q6apm-meizu-voice.c` 的 `graph.count`
登记移到 `GRAPH_OPEN` 成功之后，并在 unmap 成功时清除 `mapping_uncertain`），
`linux-meizu-meizu20` pkgrel 升到 191。这样未来任何坏图在 OPEN 被拒时只
失败一次，不再需要重启恢复。下轮镜像应包含 r191。

本轮辅助改动：调试公钥已装回手机 `authorized_keys`（限 `from="172.16.42.2"`，
刷机会丢），诊断脚本可直接 `ssh -i ~/.ssh/marathon-meizu20-usb` 免密；会话
期间临时安装的 `/etc/sudoers.d/99-voice-debug` NOPASSWD 门已删除，sudo 恢复
密码验证。本轮日志：`live/dmesg-call.log`、`live/journal-call.log`、
`live/call-states2.log`，二分过程与变体在 `temp/meizu20-voice-audio/bisect/`，
复测工具 `temp/meizu20-voice-audio/voice-bisect.sh` 与
`temp/meizu20-voice-audio/build-min-mzv.py`。

#### 2026-12-22 深夜轮：真实对测结果与遗留（免提冷启动无声、麦克风失效）

用户与第二台手机实测：听筒下行正常，**切免提后扬声器无声**，切回听筒恢复；
**麦克风上行失效**，对端听到完全无声（不是噪音）。诊断期间两服务已改为
`systemctl enable` 开机自启（用户日常要打电话，不能再靠手动拉服务），rootfs
里的 `/etc/sudoers.d/99-voice-debug` 临时门已删除。

免提无声的排查结论：DSP 层每次切换都干净成功（`GRAPH_OPEN`/`SET_CFG`/
`START` 零拒绝），CS35L45 SPK 功放寄存器在无声状态下也达到与正常工作的
RCV 功放**逐位一致的激活态**（`2014=1 / 2018=0x3723 / ASP 4800=0x30000`），
功放每次都正常唤醒。02:08 有一通例外 audible——那通呼叫前 8 秒放过一段
媒体音频（Front_Center.wav，经 Stereo pair sink 开过 Secondary MI2S）。
用户报告挂断瞬间有"声音增大"的 pop，说明 I2S 线上其实有数据，是 CS35L45
DSP 链（输入→输出）在语音会话里没有通。下一步方向：
(a) 复现"媒体预开→呼叫→免提有声"这一触发条件，确认媒体路径对 Secondary
    MI2S/功放留下的持久状态；
(b) 对照媒体路径与语音路径的差异——媒体 `snd_prepare` 会对每个 codec DAI
    调 `snd_soc_dai_set_sysclk(codec_dai, 0, bclk)` 配 PLL，语音路径只设了
    CPU dai 的 MCLK/BCLK，从未配过功放 PLL（`cs35l45_asp_set_sysclk`）；
(c) dump `7-0030/7-0031` 完整寄存器（含 `0x2c04 REFCLK_INPUT`、
    `0x2900 PWRMGT_CTL`、ASP_FRAME/DATA_CONTROL）做有声态逐位 diff。

麦克风失效的排查结论：VA 宏硬件侧与正常媒体录音**寄存器一致**
（`TX0/TX1 PATH_CTL=0x24`，解码器使能、PGA 未静音），媒体采集（parecord）
同链路正常；对端完全无声指向 DSP 图→VCPM→modem 的上行腿，Linux 侧已无法
进一步内省。已确认 `voice_mute` 走的是 va_macro PGA 静音且状态正确，服务端
`InputMuted=false` 读取正常，不是静音逻辑误触发。注意 `meizu_voice_board_route`
用合成 params（只有 rate/format，没有 channel 区间）调 `va_macro_hw_params`，
`active_ch_mask` 可能为 0，digital_mute 空转——不影响本次结论但值得复核。
VCPM 参数侧目前只设置了 `0x08001310`（TX channels）和 `0x080011bc`（VSID），
graphservices `vcpm_api.h` 里有 `VCPM_PARAM_ID_NUM_VOL_STEPS` 等音量类参数
未探查。

另一现象：拨号器把当晚多通 10086 测试呼叫合并/累计显示"通话总时长 11 分"，
ModemManager 侧全部干净 terminated，无残留呼叫，属 UI 记账假象。

诊断工具沉淀在 `temp/meizu20-voice-audio/`：`voice-bisect.sh`（固件二分），
`/tmp/voice-diag5.sh`（通话态功放寄存器采样，tee 型 sudo 密码注入；host 上
`/tmp`，手机重启后消失）。debugfs 需手动挂载；VA regmap 地址打印为短格式
（`400:`），CS35L45 为 7 位（`0002014`）。

#### 2026-12-22 收尾：通话音频固化进镜像包

用户拍板「镜像开箱即可通话」：两份真机验证过的 `voice-*.mzv`（speaker 为
修复版 `b73dd6b0…`，earpiece `17f66d61…`）已拷入 `device-meizu-meizu20-marathon`
并随包安装到 `/lib/firmware/qcom/sm8550/meizu/`（APKBUILD source+install+
sha512sums，pkgrel 19）；APKBUILD 注释标注 Flyme ACDB 载荷不对外分发。
preset 同步：`81voltd.service` 由 disable 转 enable（原注释"通话音频验证前
保持手动"作废），新增 `enable meizu-call-audio.service`——该 unit 本就带
两份 mzv 的 `ConditionPathExists` 门。**注意：voice-*.mzv 是新文件，须
commit+push 后 CI 才能编进镜像；当前手机上手动装的固件随刷机会丢，下轮
镜像刷完即自带。**下轮镜像同时带驱动加固 r191（毒化自愈）。

#### 同轮开机报错

重启后确认仍为 `26122101`，systemd 状态 `running`，无失败单元，已进入桌面。
两次启动均出现下列内核报错。最新一轮记录在 `post-reboot.log`。

- Adreno 早期请求 `qcom/a740_sqe.fw` 返回 `-ENOENT`，约 31 秒时从新位置成功加载。
- GN5 执行器 `dw9768 3-000c` 因 `vin` 供应未就绪推迟探测。桌面启动后已绑定
  `dw9768`，V4L2 同时枚举 GN5 与执行器。
- RPMh 找不到 `ldom1` 和 `ldon1`，SPMI `0-0c` / `0-0d` 探测返回 `-EIO`。
  这组供电报错持续存在，具体影响及其和用户看到的开机提示的对应关系尚未确认。

重启后语音路由为 `off`，两份测试固件仍在，两个 VoLTE 单元均处于 `inactive`。
`cmnet` 已恢复连接，PipeWire 枚举了播放和录音端点。未再次外呼或实测媒体声音。

### 待办 · 5E9 景深辅助摄像头

`s5k5e9yx04` 已验证能输出 2592×1944 RAW。Marathon 普通拍照的镜头
切换器不会显示设备配置中标为 0 的辅助镜头。人像模式接入时，先核实
Bayer 排列、曝光和增益，验证 GN5 与 5E9 能否同时稳定取流并记录帧时间戳。
再做内外参和畸变标定，验证两路对齐、景深遮罩、人物边缘和虚化稳定性。

### 2026-12-25 · 下个会话优先继续魅族 20 屏下指纹

用户已刷入 26122403（Marathon 0380a7772，7.4.0 #197，包 r196）。
开机到图形目标约 24.9 秒，传感器等待 13.2 秒，PMIC RTC 已接管校时。
用户确认开机彩块息屏再亮可恢复，暂缓排查。错误日志在本地
`temp/boot196.L2P0FR/log`。本次验收没有测试指纹。

1. 先到同级仓库 `../qfs4008-linux`（交接时 main 80e0713，工作区干净），
   读 `run/roundS/roundS-NOTES.md`、`docs/meizu20/codex-task-20261224.md`
   和 `docs/meizu20/codex-handoff.md`。本文件 12 月 14 日的 -90 记录是历史背景。
2. **上次指纹试验后已经重刷系统**。先通过 USB SSH 核对当前镜像、
   marathon-fp-hal 单元与日志、fprintd 枚举、设备配置和已部署版本。
   先确认旧会话故障是否仍存在，再决定是否需要恢复服务。保持 PIN 回退，
   persist 只读，不记录指纹图像、模板、令牌或凭据。
3. Marathon 工作区仍有 5 处未提交改动，涉及设备包和 marathon-shell 的
   APKBUILD、fingerprint-sensor.conf、tools/marathon-fingerprint/marathon-fingerprint
   及 tests/packaging/test-fingerprint.sh。先看 git diff，保留已有工作。
   配置因缺少可信录入授权提供方而设置 enrollment-disabled=true，
   不能据此假定设置页已支持录入。先核实可信授权路径，再验证设置页、
   取消后会话释放及锁屏验证。需要按手指时通知用户。
4. 本次运行 `sh tests/packaging/test-fingerprint.sh "$PWD/tools/marathon-fingerprint/marathon-fingerprint"`
   返回 PASS，覆盖模拟命令。录入与解锁仍待实机验收。

### 2026-12-25 · 重刷后屏下指纹复核

优先读同级仓库 [真机与可信授权交接](../../../../qfs4008-linux/docs/meizu20/handoff-20261225.md)。7.4.0 真机只有 fprintd 虚拟读头，缺少 marathon-fp-hal 单元。Deckard 注册了软件 Gatekeeper。新增的授权接口仅通过模拟测试，原厂服务连接、录入和解锁尚未验收。设置页与首次设置已在源码中读取录入禁用标志，真机尚未部署。保留两仓库未提交改动。

### 2026-12-25 · 屏下指纹日用收尾（工作树未提交，真机已部署）

接上一节「重刷后屏下指纹复核」。本轮把屏下指纹从「手工 arm + 临时模块」收成日用闭环，源码改动保留在两仓工作树（未提交，待用户确认推送/CI）：

- **自动布防**：`qfs4008-linux` HAL 新增 `watch.rs`，用 `gdbus monitor` 监听 fprintd `VerifyFingerSelected` + `finger-needed`，锁屏 `VerifyStart` 后自动跑 TA 112 轮询、命中/拒绝投一次 `SCAN`、fprintd 取消/收屏立即停；不依赖 Shell 额外调用。`verify`/`enroll` 会话开头先同步 vdev registry；arm 客户端断开即 107 展开。
- **自动录入 arm**：`tools/marathon-fingerprint/marathon-fingerprint` 在 enroll 时先起 `marathon-fp-hal --arm-enroll "$user"` 再起 `fprintd-enroll`；取消杀两个客户端。helper 模拟测试 `tests/packaging/test-fingerprint.sh` PASS（含成功/取消 arm 断言）。
- **开机自启/打包**：
  - `linux-meizu-meizu20` r197：0011 legacy RPMB listener（`CONFIG_QCOM_QSEE_RPMB=y`，`matrix` 激活语义）、0012 qcomtee large-shm（20MiB）、0013 in-tree `meizu_qfs4008_trial` 模块（`=m`）；13 个 patch 应用、`olddefconfig`、模块编译通过（未本地整编完整镜像）。
  - `device-meizu-meizu20-marathon` r25：打包 `marathon-fp-hal`、`qfs4008-tee-probe`、`fingerprint.elf`、`hal.conf`、`marathon-fp-hal.service`；drop-in `[Install]` + preset 启用 HAL 与 fprintd；`fingerprint-sensor.conf` 去掉 `enrollment-disabled=true`（录入开放）。
  - `marathon-shell` r608（含 Settings/OOBE 录入页按压区圆圈 `sensorTarget`、`fingerprintEnrollmentDisabled` 状态读取）。
- **真机（08:40 CST，生产布局已部署）**：`/usr/bin/marathon-fp-hal`、`/usr/bin/qfs4008-tee-probe`、`/usr/lib/qfs4008/fingerprint.elf`、`/etc/marathon-fingerprint/hal.conf`、`marathon-fp-hal.service` (enabled)、`fprintd.service` (enabled)；`/lib/modules/7.4.0/extra/meizu_qfs4008_trial.ko` + depmod；`qcomtee.ko.zst` 换 patched large-shm（stock 留 `.stock` 备份）；当前仍运行 #198 内核（ESP 手刷版）。`fprintd-list user` 仍见 `right-thumb`（本地 stub 在测试中曾被 fprintd 替换逻辑删掉，已按原 89 字节恢复）。
- **已验证**：服务启动链（ExecStartPre RPMB EBUSY 忽略 + modprobe 成功）、自动 verify 布防与取消、helper 自动 enroll 打开/取消 301→107、TA 无残留闩、`fprintd-list` 正常。
- **待用户配合验收**：① 按已录手指确认 `verify-match`；② 重启后确认服务/模块/RPMB 自启、`right-thumb` 保留、锁屏按手指解锁；③ Settings/OOBE 录入新手指（Shell 新 UI 圆圈 + 自动 enroll）；④ 确认提交推送与 CI 出 r197 内核/新镜像。详见 qfs4008-linux `docs/meizu20/handoff-20261225.md` 末节。

#### 2026-12-25 09:00 · 重启自启验证与 service ordering 修复

- 08:54 真机锁屏自动解锁成功（power wake → Shell VerifyStart → HAL 自动
  arm → HIT → `Authentication success: user=user method=fingerprint`）。
- 08:55 重启验证：08:57:48 HAL/fprintd active；dmesg 显示
  `qsee-rpmb register ret=0 (21.798s)`、trial irq 256/257、qcomtee
  srcversion B8227FBF…（large-shm）自动加载；`right-thumb` 模板与
  89B fprintd stub 保留，`fprintd-list user` 正常。
- 修复关机 ordering cycle：HAL unit 去掉 `After=multi-user.target` /
  `ConditionPathExists`, 改 `After=local-fs.target
  systemd-udev-trigger.service` + `ExecStartPre` 等 `/dev/tee0`；新单元
  已装入设备包并部署到手机（未重启）。
- 补回 `fprintd-vdev.conf` `FP_VIRTUAL_DEVICE_HOT_SECONDS=-1`（丢此行
  会让虚拟设备 3 分钟后 TOO_HOT；已回写仓库/设备包/手机）。

#### 2026-12-25 09:15 · 录入进度/解锁假失败修复

- 录入：HAL 不再预投重复检查 SCAN，等 fprintd identify 动作就绪后由第一下触摸完成
  重复检查；后续每按一次（约 1s 再抬指）推进一格，共 9 格；按住不再跳格。Shell
  `Security.rs` 在 helper 拉起后轮询 fprintd `num-enroll-stages`/`scan-type`，读到
  press 后更新页面 9 格（marathon-shell r609）。
- 解锁假失败：清掉孤儿 `vdev-map` 槽 1（仅留 `3 12 user`）和残留 helper/claim 进程；
  HAL 最终部署 `4e535c64…`（干净构建）。
- 设备包 APKBUILD 加 `options="!check !strip"`（TA ELF 无 section，abuild strip 失败
  导致首轮 CI meizu-small 失败）。

#### 2026-12-25 19:30 · 热更新 r609 与录入未定论

- Shell r609 热更新到手机（备份 `/home/user/shell-r607-backup.tar`），19:24 锁屏指纹
  解锁成功；Settings 添加 right-index 时 HAL 打开 301 并扫到 18 帧部分覆盖但无
  `0x640101` accepted；怀疑旧 TA 存储/孤儿模板状态，用户决定重刷新 CI 镜像
  `meizu20-duranium-20261225-7bc92aa`（26122501，commit 7bc92aa1e，shell r609 /
  device r25 / kernel r197，run 51700394126 全绿）。
- 下会话先按 qfs4008-linux handoff 末节验证干净 OOBE 录入（0/9，按住 2–3 秒再抬，
  一次一格，共 9 次），再测锁屏解锁/重启持久化；CI artifact 下载慢，可用 release
  asset（ci-packages）路径。

#### 2026-12-26 · NFC：CUID 卡第 4 块读写与恢复通过

真机镜像 `5cfa7f5e8`（内核包 r198）。临时加载 r199 的 nfc、nci、
nxp_nci、nxp_nci_i2c 四个模块。包内补丁 `0014-nxp-nci-mifare-and-remove.patch`
修改了内核结构体，四个模块须配套更新。重启后恢复镜像自带版本。

控制器的 CORE_INIT_RSP 未列出 0x80，但主动配置 RF_DISCOVER_MAP
协议和接口 0x80/0x80 成功。原先 neard 按 Type 2 发送 Classic 认证，
约每 3 秒读取报错。实测须保留厂商协议、识别写入的四位 ACK
（数据 10 0a，尾状态 14）。通过 AF_NFC 直接认证第 1 扇区，核对同卡和
第 4 块原值后写入 `M20-NFC-TEST-004`，当场读回一致。移开重贴后用新连接
重新认证，读回同一内容，写回备份并确认 16 字节全零。测试后恢复 neard。
测试脚本仅用于真机诊断，系统应用尚未接入 Classic 读写。

旧驱动带电卸载时会在 close 重入 info_lock。另一次带卡下电触发
hung_task panic，上次启动日志显示 nfc_dev_down 持设备锁等待 NCI RX
队列，RX 在 rawsock_destruct 等同一把锁。补丁把注销移到锁外，并在
rawsock_release 取消发送工作后释放目标。已验证下电后卸载、重载。
手动解绑前移卡、停扫描和 neard，确认 NFC_ATTR_DEVICE_POWERED=0。

- [ ] 用 r199 整包重启验收，复测普通 Type 2 标签、取消扫描、熄屏唤醒、
  连续贴卡及带卡关闭，核对内核超时、neard 报错和扫描恢复。
- [ ] 接入系统用户态，区分 Classic 与 Type 2 的命令和响应。诊断时
  neard 会被自动拉起，独占测试期间临时屏蔽服务，退出后解除并启动。
  重新寻卡使用新的 netlink 连接，避免旧的多段响应干扰设备状态查询。

#### 2026-12-26 · 屏下指纹双指重启验收

首次设置录入与解锁由用户实测通过。旧版新增录入时再次取得底层编号 1，
导致旧登记被替换。设备包 r28 的 marathon-fp-hal 显式分配空闲编号，
提交后核对模板集合，原子更新登记表。源码在相邻 qfs4008-linux 仓库
的 hal/marathon-fp-hal。真机直接更新 HAL，未刷整包。

新增后槽位 1 对应模板 2，槽位 2 对应模板 1。重启前两槽各命中两次，
另有一次未匹配。整机重启后两个 QFS 文件与映射均保留，两槽各命中一次，
用户确认两根手指均可解锁。此前低命中率的原因尚未确定。

速度对照：临时缩短前三秒轮询间隔至 15 ms 后，比对命中 8/23，
已恢复原版 60 ms。恢复后用户单测指纹 2，首批 13 次比对仅 1 次命中，
单次采集与比对耗时中位数 196 ms。实际按压次数不确定。低命中率待查。

#### 2026-12-30 · 屏下指纹 r38 对照测试候选

设备包 r38 仅更新指纹 HAL，沿用原有 TA、探针、模板和 PIN 回退。
[源码 53b4f75](https://github.com/RiverKawa271828/qfs4008-linux/commit/53b4f75a093d1654d3b6bf382f594874c775a9c5)
的 [Actions 构建](https://github.com/RiverKawa271828/qfs4008-linux/actions/runs/52558592884)
通过 27 项测试。两轮调整合入同一候选，等下次镜像构建，未热更新或实测。

- HAL 空闲主循环原来每 60 ms 检查请求，现在由 D-Bus 和录入连接唤醒，
  每秒检查核心进程。仅在虚拟设备存在时周期同步，验证启动时直接发 LIST。
  以上只涉及 HAL 空闲唤醒，验证期间仍轮询传感器，未启用 GPIO 唤醒。
- fprintd 更换总线所有者或监视进程退出会撤销旧会话，需新的 VerifyStart。
  若首次采集前核心已退出，重启核心后重新核对会话代次。
  升级后先核对设备包版本和 HAL 校验和，再测冷启动首次录入、挂睡唤醒、
  服务重启后重新亮屏和已有双指解锁。不要手动覆盖 HAL，以免干扰升级器验证。

- 验证开始 600 ms 内空采后等待 30 ms，随后 60 ms。连续短按前两次各等 20 ms。
  这些时间是采集结束后的额外等待，不含传感器采集时间。
- 比对失败后每次等待 50 ms，连续三帧无指恢复计次。连续两帧无指后若下一帧命中
  已登记模板，可直接交付。单个无指帧后再次拒绝仍不重复计错。
- 在同一设备、相同模板下对比 r37 和 r38。左右拇指各独立首按 20 次，记录实际
  按压次数、首按成功次数和按下到解锁耗时。另测未登记手指长按、失败后快速换指、
  验证中熄屏再亮屏及 PIN 取消。检查长按是否重复计错、旧结果是否跨会话生效。
- 用 `journalctl -b -u marathon-fp-hal -o cat | grep 'capture elapsed_ms='` 查看。
  `elapsed_ms` 包含等手指的时间，`scan_ms` 仅为最后一轮采集耗时。
  `challenge_ms`、`auth_ms`、`identify_ms` 来自原厂调用报告，`delivery_ms` 为交付时间。
  `suppressed` 包括等待抬手时的空帧，不能当成失败次数。回退时恢复 r37 的 HAL 即可，
  保留登记数据。

#### 2026-12-30 · r39 / 内核 r207 指纹事件触发候选

下次构建采用 r39 与内核 r207，覆盖上面的 r38 候选。未热更新、未刷机。
[HAL b4cadb0](https://github.com/RiverKawa271828/qfs4008-linux/commit/b4cadb00bc1c3d84aa5d8f40fe7db81455a48fb7)
的 [Actions](https://github.com/RiverKawa271828/qfs4008-linux/actions/runs/52561715275)
通过 31 项测试。内核补丁通过 7.4 源码应用检查，尚待镜像构建和实测。

- 原厂依据见 qfs4008-linux 的 `docs/meizu20/flyme-forensics.md` 开机和解锁时间线。
  Flyme 打开 qbt_fd、qbt_ipc，启用 FD 中断，并随电源状态调整。
  Marathon 的 GPIO40 双边沿有实测，也曾有单次长按无边沿。GPIO41 是 IPC。
- HAL 正常空闲时阻塞等待 D-Bus、录入请求、pidfd 和 inotify。监视建立失败时
  按配置每 5 秒重试。等待 finger-needed 的 2 秒超时只针对未就绪的验证。
- 内核向 root 提供 `/sys/bus/platform/drivers/meizu-qfs4008-trial/*/fd_edges`。
  数值为累计边沿，通知可合并。未打开挂睡 IRQ 唤醒。HAL 仅在验证期间只读
  Goodix 触屏，同一触点进入 (540,1796) 半径 125 px 范围时提示提前采集。
  不独占触屏、不写坐标。两种事件均不能判定匹配或抬手。
- 启动前 600 ms 继续快速采集。之后空采且最近 300 ms 无提示、有可用事件源时，
  等待事件最多 160 ms 再兜底采集。两源都不可用则恢复 r38 间隔。
  漏报可能增加延迟，尤其要测亮屏几秒后才轻触的情况。
- 升级并重启后核对两个包版本和 fd_edges 节点。用
  `journalctl -b -u marathon-fp-hal -o cat | grep -E 'verify hints|verify stopped|capture elapsed_ms|event monitor unavailable'`
  核对 gpio/touch 是否打开。对比同亮度、同锁屏时长无触摸的 scans 和 elapsed_ms，
  另测圈外滑动、圈内轻点、错指后换指、取消和挂睡恢复。fd_hints、touch_hints
  是 HAL 消费的提示数，不是实际按压次数。用同条件能耗测量确认省电幅度。

#### 2026-12-30 · 设备包 r40 / Shell r613 指纹撤销与原生录入

下次镜像使用设备包 r40、Shell r613、内核 r207。未热更新。
[HAL d09c027](https://github.com/RiverKawa271828/qfs4008-linux/commit/d09c0275c1eaf433ec123fea90cac38aecf1fa14)
的 [云端测试](https://github.com/RiverKawa271828/qfs4008-linux/actions/runs/52563203776)
通过 33 项。支持旧版 r39 的事件通知和采集逻辑。

- 删除先由 fprintd 处理，随后 HAL 根据该用户剩余 FP3 记录中的完整虚拟设备键核对并原子更新
  vdev-map。手指名称、HAL 槽位与 TA 模板编号没有一一对应的数值关系。
  首次同步和解锁均过滤无 fprintd 登记的映射。删除失败时保留快捷 PIN。
- **范围限制**：撤销的是解锁授权。原厂单指删除命令 110 的请求格式未确认，
  不直接改写 QFS 文件、contents.dat 或 persist。旧模板仍占用五个底层槽位之一。
  测试请使用专用登记，不要循环删录来测升级。切勿把解锁失败当成模板已擦除的证据。
- P2 沿用 Marathon 自带的首启与设置页、覆盖动画、振动和屏下定位圈。长按说明只在
  开始时出现，后续按原生进度提示移动、调整握姿、采集指尖或侧边。P3 暂停。
- 升级验收先核对现有两指都能用，再删除一根测试指，验证另一根仍能解锁。
  重启后复查列表、已撤销手指和保留手指。确认取消删除、错误 PIN 不改变登记。
  有空位时单独验证录入引导和重试。全部删除和取消 PIN 只在允许清空登记的设备上测。
  如 HAL 报 unsupported/unmapped，先核对 fprintd 存储版本和目录，不清库。

#### 2026-12-26 · 通话上行待排查

当时听筒和免提下行正常，上行无声。挂断后本地采集可检出麦克风输入，两声道电平接近，仍需分别核对媒体 DEC1/2 与通话 VA DMIC0/1 的物理映射。双机复测覆盖听筒、免提、静音恢复、切回听筒及挂断后媒体恢复。记录 InputMuted、VA DMIC MUX、PGA 静音和 AudioReach TX 状态。

#### 2026-12-27 · 通话上行复测入口

设备包 r34 工作区候选的增益、媒体输入切换与双机验收步骤见
[通话音频](VOICE-AUDIO.md)。[TX3 离线测量](voice-meter/README.md)
已观察到两种路由的麦克风入口随静音清零，编码器前无更新。真实来电使用
普通图，尚未测到接通后的编码器输入。上面的双机对测仍待完成。

## 2026-12-27 · 5E9 偏色排查

5E9 在 2592×1944 下报告 RGGB-10-CSI2P。缺少专用调校文件时回落到 uncalibrated.yaml。RAW10 行跨度 3248 字节，有效 3240 字节。减去黑电平后，2×2 块中左上与右下的差异明显小于另一条对角线，优先核对绿色是否位于主对角线。中性场景不足以区分 GRBG 和 GBRG，需要红蓝色块复验。

沿用 0072 的 SoftISP 入口，仅针对 s5k5e9yx04 和 SRGGB10_CSI2P 检查统计与去马赛克，并回归其他三摄。先确认 Bayer 排列，再调整白平衡。

#### 2026-12-30 · Doze 功耗与工具箱 r67 本地候选

魅族 20 拔线放电，显示控制器全部 inactive。电量计满充容量 4107 mAh，
历史从 55% 到 28% 用时 22030 秒，平均每小时下降 4.4 个百分点。
日常 Doze 无内核 suspend 记录。下表为每 4 秒一次的电流采样均值，
短窗口有波动，不能据此承诺续航。电量计分辨率为 1 mAh，短时差值仅供参考。

| 蜂窝 | Wi-Fi | MM GPS RAW/NMEA | 时长 | 平均电流 |
|---|---|---|---:|---:|
| 5G | 开 | 开 | 96 s | 212 mA |
| 5G | 开 | 关 | 96 s | 132 mA |
| 5G | 关 | 关 | 96 s | 61 mA |
| 5G | 重连，采样期间无 SSH 输出 | 关 | 120 s | 136 mA |

- GeoClue InUse 为 false 时，ModemManager 仍启用两路 GPS。单独关闭两路后
  qcom_stats/modem 的 Count 从长期固定的 1848 恢复增长。未确认最初请求方。
  各组 aosd、cxsd 均为 0。USB runtime PM auto 和暂时停用摇一摇分别测了
  60 秒，未见明确电流收益。摇一摇开关 off 仍产生约 26 次每秒的进程唤醒。
- Wi-Fi 省电已开，重连后 120 秒内站点 RX 增加 2565，TX 增加 13。
  下一轮在安静 AP 和日常 AP 各测至少 10 分钟，关联相同频段，记录电量差、
  收发包、ath12k 中断及 PCIe 状态。先区分网络环境和驱动成本。
- 单关蜂窝的样本作废。WwanEnabled=false 后约 47 秒 MM 又显示 connected，
  实际电源 low、分组 detached。重新开启后重启 ModemManager 恢复 5G，
  IMSA 确认语音和短信 available，未实拨。测试后两个网络均已恢复。
- 工具箱 r67 仅本地源码，随下次 Image 构建。灯光秀开关 off 时应释放加速度计，
  on 时应恢复摇动检测。测页面前后 MM Location.Enabled、SignalsLocation、
  GpsRefreshRate，覆盖退出、切后台、再次进入、预先已有 GPS 请求。
  需验证冷启动定位时间及来电、锁屏时窗口是否失活。MM 的来源位由多方共享，
  不能区分页面打开后其他客户端对同一来源的新增请求。

#### 2026-12-30 · Wi-Fi 待机复测，内核 r208 本地候选

本轮内核候选更新为 r208，未推送、编译或刷机。保留工具箱 r67 候选。
旧内核 7.4.0，5 GHz 信道 36，80 MHz，蜂窝开启，GPS RAW/NMEA 关闭。
手机端每 3 秒读电流，按显示控制器、放电状态检查样本。短窗口只比较趋势。

| 状态 | 秒 | 平均 / 中位 mA | PCIe L1.1 / L1.2 进入次数增量 |
|---|---:|---:|---:|
| 已关联，PS on | 54 | 138.9 / 140 | 3751 / 0 |
| PS off | 36 | 141.3 / 138 | 2423 / 0 |
| PS 重新 on | 36 | 141.2 / 134 | 2372 / 0 |
| 断开关联，无线开启 | 54 | 99.1 / 72 | 4595 / 268 |
| 关闭无线 | 54 | 69.3 / 68 | 0 / 392 |
| 重新关联，PS on | 54 | 139.7 / 136 | 3283 / 0 |

第一组 iw 站点 RX 增加 1089，其中 beacon 计数增加 529。wlp1s0 网络接口只有
30 个接收包和 1 个发送包，CE2（目标到主机 WMI）中断 1243 次。此前站点计数
不能直接作为局域网业务量。PCIe 端点各组均为 D0、runtime active。链路进入次数
不代表驻留时间，不能仅凭 D0 或 L1.2 计数判断根因。

临时跟踪 ath12k 的 vif_cfg_changed、link_info_changed 以及
ath12k_wmi_pdev_set_ps_mode。重连及 iw 切换 off/on 时，0x20000
（BSS_CHANGED_PS）共 4 次到达 vif 回调。旧版仅在 link 路径处理，11 次模式调用全部为 mode=0。
0017 将省电通知移至 vif 回调，对已创建且支持 STA PS 的链路应用设置，
关联时按需重放。未改 PCIe 寄存器、ASPM、WoW 或系统挂睡策略。

下次 Image 选择 meizu-meizu20。复测首次关联、切换 PS、关闭再打开无线，
确认 WMI 依次收到相应的模式值，检查内核拒绝命令或超时日志。相同 AP 下熄屏
静置至少 10 分钟，对比电量差、CE2、信标和 L1.2，另验联网延迟、推送、漫游
和热点。补丁能否降低功耗待真机验证。

#### 2026-12-30 · 指纹解锁和单指回收，设备包 r41 / Shell r614

[指纹仓库 7bf850e](https://github.com/RiverKawa271828/qfs4008-linux/commit/7bf850ea0bf17f4f520ea1985acfddc7222e0fb5)
的 [Actions](https://github.com/RiverKawa271828/qfs4008-linux/actions/runs/52574418139)
通过 42 项 Rust 测试和 C 端请求、路径测试。已校验两件 ARM64 文件及 SHA-512，
替换本地设备包中的 HAL 与探针。Shell 与设备包配套升级，内核沿用 r208 候选。
主仓库未推送、未构建镜像、未热更新。真机仍是旧版，没有读写指纹模板。

- 验证取消可直接唤醒等待中的 HAL。TA 调用仍要等本次返回，交付命中前重新检查
  会话和有效登记。手指停在识别圈内时维持快速重试。两路提示都可用且连续安静
  3 秒后，空采间隔上限从 160 增至 280 ms。实测重点是亮屏数秒后短按，
  两路事件同时漏报有增加延迟的风险。保留原有匹配、失败计次及 PIN 路径。
- PIN 验证后由主管进程先核对 FP3 完整键、用户、映射和库存，再按真实编号逐个
  调用 110。124 初始化失败时禁用删除，空库首次录入照常。核对目标消失、
  其他模板元数据不变、重开核心后 125 数量一致，最后才删除对应 fprintd 记录
  并更新映射。无 HAL 的设备仍用原 fprintd-delete。旧版孤儿模板不自动回收。
- 仅明确收到 OK deleted 后写入持久确认记录。若 fprintd 失败，重新确认同一根
  手指可继续清理。若 fprintd 已成功，重启或再次录入前可完成映射清理。
  若底层失去应答或确认记录落盘前断电，无法推断成功，须核对库存，禁止猜号重删。
  旧版仅撤销授权的 --reconcile-delete 保留给旧客户端。
- 升级先测两指各 20 次首按、持续按压、错指后换指、熄屏取消及 PIN 回退。
  经机主同意后用专门的测试指验证删除、重启、另一指解锁和原空位重录。
  模拟测试不能证明这台手机的 TA 已成功回收槽位。不要在日用登记上测试全删。

#### 2026-12-30 · 整机熄屏排查与 USB 自动挂起

实机为设备包 r37、内核 r206。拔线、熄屏、关闭 Wi-Fi，蜂窝保持连接，
每组约 60 秒。除首尾外均开启 USB runtime PM。表中每行是独立观测，
调制解调器活动和电量计刷新会影响短时结果。

| 条件 | 平均电流 mA | 中位数 mA |
|---|---:|---:|
| 原始配置 | 71.1 | 72 |
| 仅 USB auto | 67.2 | 57 |
| 再停摇一摇服务 | 57.0 | 54 |
| 在上一组基础上暂停指纹 HAL | 52.8 | 54 |
| 恢复 HAL，停串口 getty，摇一摇仍停止 | 55.0 | 54 |
| 全部恢复 | 74.2 | 72 |

- 另测 Wi-Fi 连接下 on / auto / on，每组 36 秒，平均 154.8 / 137.3 / 155.8 mA。
  auto 组控制器全程挂起，恢复插线后仍在 auto 下验证充电、UDC configured、
  USB 网络和新 SSH 会话。r41 仅在正常和试启动入口将 a600000.usb 设为 auto，
  沿用驱动 5 秒延迟。救援入口保持原策略。需补测插线开机、OTG 和反复插拔。
- 仅停串口 getty 后运行引用从 2 变 1，时钟仍开。新组装的 ESP 正常入口仅保留
  屏幕控制台，救援继续用内核内置串口参数。沿用旧 ESP 参数的试启动不会自动去掉串口。
- 指纹、Goodix 和 NFC 在六组中都没有新增对应中断。旧 HAL 主线程约 17 次/秒
  主动切换，暂停不影响 1.8 V 供电。未强关传感器和触屏电源。摇一摇开关关闭时
  旧服务仍约 26 次/秒，停服务后 GLINK 由约 32 降至 2 次/秒，ADSP 驻留率
  约 97.3% 升至 99.5%。工具箱 r67 需要复核关闭开关后的传感器订阅。
- GPU、显示子系统和蓝牙串口接近全程 runtime suspended，UFS 约 88–96%。
  相机、视频域关闭，音频 PCM 空闲。DISPCC 仍有引用，AHB prepared 但未使能，
  需要继续核对 DSI PHY 的 iface 时钟生命周期。clk_summary 会暂时唤醒提供者，
  验证门控读单个 clk_prepare_count 和 clk_enable_count。
- 新增 scripts/power/meizu20-idle.py，在手机上用 root 执行，默认 600 秒。
  拔线熄屏后再开始。只输出汇总，显示激活或充电时终止。已在实机做短窗检查。
- 另有熄屏拔线后的持续唤醒。插线熄屏时 Shell 主线程每秒约 0–1 次主动切换，
  关闭再开启 Wi-Fi 后短时升高，随后恢复。保持熄屏拔线，30.1 秒内主动切换
  3762 次，APSS 休眠计数无增长。调度跟踪显示约 8 ms 一次 hrtimer_wakeup。
  Qt 采样中 QUnifiedTimer 每秒推进约 125 次，两个 QQuickAnimatorProxyJob
  同步推进，普通 QTimer 无触发。未定位到具体 QML 控件。
- USB 通知处理和熄屏释放渲染资源的逻辑均来自 Marathon 上游，尚未确认
  两个动画的触发源。按用户决定等待上游修复，r614 不包含本地动画规避改动。
  设备包 r41 保留独立验证过的 USB 控制器自动挂起策略。

#### 2026-12-30 · 熄屏驱动静态复核

按内核 30810e1efcec 和设备包补丁检查。日常 Doze 只关显示，不能假定会执行
系统 suspend 回调。以下按验证顺序排列，尚未测出各项独立的电流贡献。

1. GT9916 的 goodix_berlin_core.c 仅在系统 suspend 时关闭 IRQ 和两路电源，
   没有随显示熄灭切换模式的路径。L9B 为 AVDD，L12B 为 VDDIO。先分别记录
   无触摸和双击唤醒时的 IRQ 与供电请求，确认手势需求后再测低功耗扫描。
   没有 IRQ 不能证明控制器停止扫描。
2. 0013 的 QFS4008 在 probe 用 devm_regulator_get_enable 持有 L4B，
   暂停 HAL 不释放电源。需要让 TA 会话和传感器上下电配合，验证熄屏取消、
   亮屏首按、连续解锁和错误恢复。不能仅按屏幕状态切电。
3. DSI0 PHY 的 iface 接 DISP_CC_MDSS_AHB_CLK。dsi_phy.c 用 pm_clk_add，
   drivers/base/power/clock_ops.c 对普通门控时钟在添加时 prepare，
   runtime suspend 只 disable。clk.c 的 prepare 可持有提供者的运行时引用。
   这可以解释 AHB 的 prepare 非零、enable 为零。核对 PHY 和 DISPCC 的
   runtime_usage、挂起时间及其他 AHB 用户，再判断能否成对释放 prepare。
4. 两颗 SY7808 共用 GPIO49，后闪 probe 拉高，前闪依赖它。关灯后驱动没有
   拉低 EN 的路径。验证需同时覆盖两路亮度、渐变、闪光超时和重新初始化。
   AW8697 已有 stop 进入 standby，0004 的错误路径也尝试停止。应单测持续
   振动中进入系统休眠，不能从缺少 PM 回调推断平时马达一直工作。
5. CS35L45 设置了 3 秒 autosuspend，但 DSP 未预载或未运行时
   runtime_suspend 直接返回成功。对照双功放 DSP 状态与播放前后挂起时间，
   避免仅凭 suspended 判定已执行 hibernate。

另一个优先核对项是 USB 高速信号芯片 NB7VPQ904M（6-001c）。DWC3 自动挂起
没有覆盖它。板级 DTS 只配共享 L15B，没有独立 enable GPIO。
drivers/usb/typec/mux/nb7vpq904m.c 在 probe 申请供电，移除或错误回滚才释放。
orientation 为 NONE 时没有专门的关断分支，TYPEC_STATE_SAFE 也会写入
CHIP_EN 和四路通道使能。芯片内部是否自动省电仍未知。先在拔线状态核对
6-001c-vcc 和 Type-C 状态，再做可恢复的芯片级待机实验。L15B 还供给
功放等设备，不能强关共享电源。回归需覆盖正反插、USB 数据、PD、OTG 和 DP。

实机 USB 连接时，四摄、GT9764 和两路 CS35L45 均为 runtime suspended。
三路 flash 亮度均 0 时 GPIO49 仍为高。脚本 scripts/power/meizu20-idle.py
现会在采样前后读取运行时引用、I²C 设备状态和相关供电计数。已在手机上
单独验证读取函数。unsupported 仅表示没有启用 runtime PM，供电引用也不等于电流。

#### 2026-12-30 · 墙充 PD PPS 实测

首轮 UPower 历史记录中电池净充电功率短时最高 38.4 W，最后约 50 秒为
24.6–25.4 W。第二轮在手机端每 2 秒读取 qcom-battmgr-usb 和
qcom-battmgr-bat 的 voltage_now、current_now，分别相乘并除以 10¹² 得 W。
电量 43% → 45%，电池温度 23–24 °C，PD_PPS 共 28 个样本，首尾间隔 56 秒。

- 手机输入端采样最高 18.489 V × 1.997 A ≈ 36.9 W。中途回落至约 20.4 W，
  最后 5 个样本为 26.2–26.4 W，同期电池净充入 23.9–24.5 W。
- 电脑 USB PD 对照输入约 12.3 W，净充入约 10.9 W。两端顺序读取，
  电量计与输入测量刷新不同步，瞬时比值不能用来算转换效率。
- 当前组合已经能协商 PPS 并充电，暂不需要另移植基础充电驱动。
  未测插座交流功率、其他协议或完整充电曲线。

#### 2026-12-30 · 熄屏后 MMCX 常驻，内核 r209 本地候选

真机运行 r206（uname 构建号 #207）。接电脑 USB，亮屏时 DSI0 PHY 引用 7、
DISPCC 引用 16，AHB prepare/enable 为 4/4。熄屏后两个 CRTC 均 inactive，
面板三路供电 use 均降到 0，MDSS 两个 GDSC 均 off。间隔约 22 秒复查，
PHY 挂起时间增加约 22 秒，DISPCC 始终 active、usage=2，挂起总时长保持 58 ms。
逐个读取 disp_cc* 的时钟计数，仅 mdss_ahb_clk 和 mdss_ahb_clk_src
仍是 prepare/enable 1/0。MMCX 唯一活跃的直接消费者是 DISPCC，性能请求 64。
当时 MMCX 累计 active 68109492 ms、idle 11 ms。该数值是内核电源域记账，
不能直接换算成硬件电流或证明是 AOSS 无驻留的唯一原因。

内核 0b3ccb76b95b 为独立 PLL 用户引入 PHY 的 pm_clk 管理。普通门控在
pm_clk_acquire 时 prepare，在 pm_clk_suspend 时只 disable。clk_core_prepare
会对分支和父时钟分别持有提供者的 runtime PM 引用，与上述两个引用一致。
0018 仅在 meizu,meizu-20 上将 iface 的 prepare/enable 和 disable/unprepare
放入 PHY 运行时恢复与挂起回调，保留独立 PLL 访问和探测失败清理。
其他板仍走 pm_clk。没有强制关域、改频率或改日常挂睡策略。

r209 叠加 r208 的 0017，尚未云构建和上机。需用 Image / meizu-meizu20
试启动，保留可回退的镜像。优先检查冷启动、反复熄亮屏、60/90/120 Hz 切换、
相机预览和播放视频后熄屏。排查 PLL lock、时钟计数告警、并发模式切换时
runtime PM 与时钟 prepare 锁等待、花屏或无法唤醒。如有异常回退 0018。
预期空闲时两个 prepare 均为 0，DISPCC usage=0 且挂起时间增长，
MMCX 空闲时间随窗口增长。仅对比 r206 和 r209 的整机电流不能分离
Wi-Fi 与显示的收益。应使用其余配置相同的 r208 和 r209 做对照。

采样脚本支持先通过 USB 启动再拔线。将脚本放在手机临时目录，
以 root 用 systemd-run --unit=m20-idle --collect python3 /实际路径/meizu20-idle.py
--wait-unplug 180 --seconds 600 启动，拔线、熄屏并静置，结束后接回 USB，
用 journalctl -u m20-idle 读取并删除临时脚本。脚本要求连续约 15 秒满足条件，
每 5 秒检查显示和供电，短于间隔的变化可能漏检。记录集群 S0/S1 的进入与
拒绝次数，以及域空闲比例。SM8550 设备树两个集群状态的最短驻留分别为
9.144 和 10.150 ms。若再次出现约 8 ms 的周期唤醒，优先核对集群进入次数
与 APSS 驻留，不凭定时器周期单独判断因果。

**r206 拔线复核。** 手机端熄屏静置，Wi-Fi 和蜂窝开启。120.1 秒每 5 秒取样，
平均 131.7 mA / 521.5 mW，电量计差 5 mAh。此窗口短，不能外推整夜续航。

| 项目 | 实测 |
|---|---|
| 显示 | 显示子系统、PHY 和两个 MDSS GDSC 挂起或空闲均约 99.9%，面板三路 use 均 0 |
| DISPCC | 挂起 0%，首尾 usage=2，AHB 及父时钟首尾均 1/0，MMCX 空闲 0%，首尾请求 64 |
| SoC | APSS、AOSD、CXSD 均 0 次，DDR 768 MHz 占 99.0%，modem 驻留 97.2%，ADSP 96.6% |
| 唤醒 | Shell 主线程主动切换 125.04/s，摇一摇 25.84/s，指纹 HAL 16.61/s，arch_timer 231.73/s |
| 无线 | CE2 12.80/s，接口 RX/TX 199/12 包，PCIe L1.2 进入 0 次 |
| 其他 | USB、调试串口挂起均 0%，触屏、指纹检测、NFC 中断增量均 0 |

NB7 的 6-001c-vcc 拔线后仍有引用，但插线和拔线读取 regmap 00 都是 XX，
没有得到有效寄存器值，不能确认通道开启。保留共享供电。沿用此前决定，
Shell 动画等待上游处理。设备现状尚未包含 r41、工具箱 r67 和内核 r209。

接回电脑 USB 后另取约 20 秒，首尾熄屏。相同 Shell 主线程主动切换 6 次，
arch_timer 930 次，集群 S0/S1 分别进入 49/808 次，集群空闲 15.47 秒。
APSS 进入 748 次，驻留约 65.9%，同期 DISPCC 挂起和 MMCX 空闲仍均为 0。
这说明 MMCX 保持活跃时 APSS 仍能休眠。拔线后的周期唤醒与显示域常驻要
分开验收。此次插线对照只比较计数，不能把充电电流当作系统功耗。

#### 2026-12-30 · r210 外设合并测试

[测试分支 c0ea3e3](https://github.com/RiverKawa271828/Marathon-Shell/commit/c0ea3e32fe27b91f2c0631b5ca5edfa80dc9da5c)
在 r209 候选基础上另加三份内核补丁，配套设备包 r41、Shell r614 和工具箱 r67。
[Image 工作流](https://github.com/RiverKawa271828/Marathon-Shell/actions/runs/52580511308)
选择 meizu-meizu20。25 个补丁从内核包锁定的源码按顺序零模糊应用，新增三份
补丁通过 checkpatch，指纹助手模拟测试、采样脚本四项测试及功耗回归检查通过。

- 0019。实机 GT9916 IC_INFO 长 199 字节，校验通过，命令地址 0x10174，
  最大长度 16。按 M2381 手势模式 3 随面板熄屏下发 8 字节命令，收到 ACK
  后仅从校验通过的 0xcc 手势报告独立 KEY_WAKEUP。亮屏或 ACK 未确认时复位，
  真实系统休眠仍断电。没有启用系统唤醒 IRQ。实机特性字段为 0，必须确认
  手势是否可用。观察 4-005d/gesture_mode 亮屏 0、熄屏 1、再亮屏 0。
  该值只代表驱动收到确认，需再测单击、双击、锁屏首触、指纹、边缘触摸和
  系统恢复。模块参数 goodix_berlin_core.meizu_gestures=0 可关闭下次熄屏切换。
- 0020。GPIO41 的 IPC 中断仅调试打印，旧机累计 864 次，不能据此估计待机
  收益。默认只保留输入配置，trace_ipc=1 可在装载模块时恢复。GPIO40 的
  双边沿、fd_edges 和 TA 的 L4B 供电照旧。HAL 仍在使用 TA 时不切断电源。
  复核待机主动切换、取消、短按和长按。勿对日用模板做删除测试。
- 0021。插线状态仅通过 regmap 读取 6-001c 寄存器 00，隔离 trace 实例
  记录 I²C 总线 6 两条消息返回 -6（ENXIO）。这不能证明芯片未焊或正在工作。
  仅本机将该驱动的 VCC 请求与 Type-C 方向绑定，断开时尝试清 CHIP_EN，
  释放自身的 L15B 请求，保留开关和 retimer 注册。SAFE 本身不触发断电。
  验证插线开机、正反插、PD PPS、数据与 OTG，检查 6-001c-vcc 和 USB runtime
  状态，注意共享电源可能仍开启。现机电脑 USB 连接只观察到 high-speed。

手机预检前为 26122802、工具箱 r65、内核 r206。已只读核对 Mu、ESP、根 UUID、
本机启动文件及旧事务，无待处理试启动。用户自行下载原版三件套和操作 GUI。
下载后先对照 Actions 的 ZIP 摘要，核对包内 SHA256SUMS，再传入手机独立目录。
建议从试启动检查进入，以便自更新重开后继续相同路径。自更新会归档上次回退
事务。常规升级遇到内核变化会拦截。预检与暂存、写启动菜单、重启相互独立。

#### 2026-12-30 · r211 / r42 / 工具箱 r69 实机记录

- r210 首次保数据升级后，系统 26122901 已启动。拔线灭屏 300.1 秒，每 5 秒采样，均值 75.3 mA、331.2 mW，计量差 4 mAh。电池起始满电，指纹 HAL 因模块加载失败每 3 秒重启。此样本不能代表正常运行的功耗，也不能与旧版短样本直接推算续航。APSS 68.9%，MMCX 空闲 100%，AOSD/CXSD 均 0，modem 71.7%，UFS 挂起 91.3%。
- r210 模块 trial_overlay 位于 .rodata+0xa，libfdt 拒绝未对齐的头，报 Invalid overlay_fdt header。r211 显式 __aligned(8)，云端产物符号位于 +0x10。实机临时加载修复模块，保留 trace_ipc=N 和 fd_edges。若 HAL 已停止并重建了运行目录，重启 fprintd 让其 ProtectSystem=strict 命名空间重新取得 /run/marathon-fp-vdev 写权限。修复后出现 HIT、verify delivered 和两次 vdev-enroll done。
- 调试串口为 a9c000.serial。898000.serial 是 WCN7850 蓝牙，不能当作调试串口关闭。新菜单正常项去除调试参数，救援保留。r42 仅针对自动挂起且仍使用默认延时的设备，将 UFS LUN 等待 2000→750 ms，支持唤醒的 IPA 500→200 ms。未切换到会导致复位的 deep。需要在开机稳定、相同网络、指纹正常的条件下拔线复测，比较 APSS、AOSD、CXSD、modem、IPA、蜂窝收发包、UFS 和功耗，同时检查来电、数据和蓝牙。
- [镜像工作流](https://github.com/RiverKawa271828/Marathon-Shell/actions/runs/52601345189)使用提交 0e72c6edd。r68 的 initramfs 会核对工具箱、包记录及内核模块。过渡到 r69 时使用本次开机有效的只读文件挂载，不能直接覆盖受校验文件。详见 scripts/meizu20-update/README.md。已使用实机启动分区副本、新装 ESP 和模拟多代事务检查回退与轮换。
- 已通过工具箱从 r210 升至 26122902 / 7.4-r211 / 设备包 r42 / 工具箱 r69。实机从 sysa 启动，recovery_a 与 confirmed.img 校验一致。系统进入 running，指纹模块自动加载，HAL 无重启。调试串口已挂起，UFS 和 IPA 延时分别为 750 和 200 ms。
- 拔线灭屏、Wi-Fi 与蜂窝开启，连续两轮各 300.1 秒。采样分别为 56.0 mA / 246.2 mW 和 60.1 mA / 263.8 mW，平均 255.0 mW。APSS 驻留 90.0% / 89.6%，modem 92.2% / 78.1%，UFS 挂起 97.1% / 96.6%，IPA 挂起 99.7% / 99.6%，调试串口两轮均挂起 100%。全程满电，计量差均为零，不能据此推算续航或将与 r210 的差异归因于单项修改。
- 本轮到此结束。AOSD、CXSD 驻留仍为零，蓝牙串口与 Wi-Fi PCIe 控制器未进入运行时挂起。以后再排查并在非满电状态长测，当前数据不足以判定具体阻塞原因。

### 2026-12-31 · r222 双卡与待机

源码与实测记录在 codex/meizu20-pcie-r219 工作树的 devices/meizu/meizu20/IDLE-INVESTIGATION.md。设备包 r46、ModemManager r7 的本地文件已部署到 sysa，回退资料在手机 /var/lib/meizu20-mobile-r222-B6prZo。保留 sysb r219。cell-keeper 现为有界开机 UIM 初始化，不能再按旧文档当作常驻守卫。广电在槽 1，移动在槽 2，自动数据配置只给广电。避免使用旧 cell-switch.sh，等待上游原生切卡。

### 2026-12-31 · 下次会话优先事项（以此节为准）

待机测试延期，未开始采样。实机 r222 sysa，保留 r219。已部署 r47 单卡热插修复，当前中国移动单卡在槽 1，无流量套餐，两个普通数据配置均关闭自动拨号，保留 5G 注册、IMS 和 Wi-Fi。不要用移动卡做数据测试。详情见 codex/meizu20-pcie-r219 工作树的 IDLE-INVESTIGATION.md。

1. 振动手感。用户要短促、离散、干脆的“哒哒哒”，目前松散、有“嗡嗡嗡”的拖尾。核对同机原厂驱动、设备树、波形和校准数据，追踪系统触觉调用到驱动的实际效果，比较脉冲长度、谐振频率、驱动幅度、制动和重复触发。不要靠盲目加大驱动改善手感。
2. 对焦与硬件安全。开机间歇咔咔响，拍照对焦慢，换焦点疑似每次从头扫描。先只读核对实际镜头模组、执行器、原厂驱动及标定，区分对焦、光学防抖和其他声源。对照供电时序、电流限值、位置码与行程、步进、停稳和归位，关联启动日志中的探测重试、上下电与异响。检查相机软件切换焦点时是否重置镜头位置或重新全程搜索。尚无证据认定过流或损坏。确认安全范围前避免反复扫全程、撞限位或提高电流。原厂资料缺失时标明未知项。

### 2026-12-31 · GN5 与 AW8697 只读核查、本地候选

见[主摄与触感核查](GN5-AF-HAPTICS.md)。手机未更新。0.6× 安静，1× 切入和重新对焦会响，优先查 AF，开机还涉及 GN5/OIS 共用供电。0039、0040、0087 可分开验证。未获本机镜头安全行程，不反复扫焦。AW8697 缺原厂 RAM 波形，已补本地镜像可选导入。保留原待机与蜂窝限制。

### 2026-12-31 07:50 · 当前实机以本节为准

默认 2 已启动独立 trial，r222 #223 GN5-AW，启动 ID 484adfe9，系统 running。开机相机无声，主摄和对焦枚举活动时间均为零。0 回 r219，1 救援，工具箱撤回为原 r222。AW8697 已启用原厂波形，启动有两次待机超时。见[部署与首次失败复盘](GN5-AF-HAPTICS.md)末节。后续用 codex/meizu20-pcie-r219 工作树。模块变更必须同步清单和内嵌校验值，禁止只替换系统槽内模块。移动卡仍无流量套餐，不做数据测试。
