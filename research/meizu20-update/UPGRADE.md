# 魅族 20 保数据升级与回退研究 · 2026-12-28

基线为 Marathon 26122801（9b49c0796）及手装工具箱 r61，仓库 7c78da319。本文区分镜像实测、源码推断和待验证方案。仅在宿主研究，不接 Image、APKBUILD、刷机脚本或发布任务。这是当时的[实验记录](README.md)，现行操作请按工具箱升级说明执行。

**先做小范围用户空间更新。内核更新暂不开放。** ESP 能同时放两套当前大小的文件，但两套内核仍会使用同一个根和同名模块目录。要让“选回旧项”有效，必须先证明旧项能独立找到旧模块、兼容的根和可用的恢复工具。

## 独立 OTA 的目标与验收

面向已经装好的魅族 20，首次安装之后，正常升级不格式化、不整块覆盖 userdata，不要求用户每版重新配置。现有 userdata 同时存放系统与用户数据，安装 APK 仍会写这个文件系统。保数据依靠限定变更范围、迁移与恢复机制，不能只靠分区名白名单。

1. **发布端独立于官方构建。** 只读消费已成功的 Image 产物和匹配 APK，留存每版清单与回退材料。比较两版包构建标识、脚本、文件归属和镜像后处理差异，生成受支持的来源到目标组合。发布签名索引和签名 .m20，记录适用基线、组件、大小、重启要求和回退范围。官方镜像发布成功不等于已有可用 OTA。
2. **手机端统一入口。** 工具箱自检页先支持导入本地包，后续在线检查、断点下载也走同一套验签与预检。显示具体变化、空间、重启和恢复条件，用户确认后交给独立作业。记录已安装组件的真实构建，不因只更新工具箱就把系统标成最新版。
3. **按真实来源选包。** 以本机 26122801 加手装 r61 为首个样本，与纯净 26122801 分开匹配。允许已验证的跨版直升或按顺序逐跳更新，每跳重新验收。没有匹配路径时保持原系统，说明阻塞组件，不自动退到刷机。若新镜像还改了内核，只能单独提供已证实兼容旧内核的组件更新。
4. **保数据验收。** 在副本中预置用户文件、额外安装的应用、修改过的配置及应用数据库，升级、重启、回退后检查内容、所有权、权限、应用可启动和数据可读。保留 /home、账户、网络配置和 /var 下的应用状态，先查清容器数据实际位置。配置做旧默认值、本地值、新默认值三方比较。数据库迁移需要一致性备份与逆向方案，不能用旧快照静默抹掉升级后新增的用户数据。
5. **分阶段放开。** 第一阶段只更新已验证可逆的用户空间组件。第二阶段验证独立维护系统，在当前根未运行时更新基础系统和处理迁移。第三阶段解决第 4 节的内核与 ESP 隔离。整机更新须逐项解释目标镜像差异并通过恢复演练，缺项时只声明实际覆盖的组件。

## 1. 选升级方式

| 变更 | 载荷与落点 | 可退范围与限制 |
|---|---|---|
| 单独工具箱或经审计的桌面组合 | 本地签名 .m20，离线 APK 精确替换，写 ext4，不碰 ESP | 旧 APK、配置和文件备份齐备才可逆。桌面进程重启后再验收。下载、USB 导入只是交付方式 |
| 设备包、服务、基础库、发行版迁移 | 先比对完整依赖、维护脚本、触发器、镜像后处理及 /etc，复杂变更进独立维护环境 | 要有旧根快照或可恢复的文件集及数据迁移逆向方案。单根 ext4 没有现成快照，首版拒绝 |
| 仅改启动参数、外置 DTB 或 initramfs | 先证明内核及模块不变且兼容。另建菜单项和变更文件，保留旧路径。同步核对根内来源 | 旧项仍指向完整旧组合时可手选。仅改根内 /boot 不影响当前 ESP。DTB 变化还要检查 Mu 救援树兼容性 |
| 更换内核或同版本重编 | 同批 EFI、DTB、initramfs、模块、索引、配置及必要固件。根与 ESP 协调更新 | 不允许裸换 EFI、只装内核 APK 或覆盖同名模块。见第 4 节 |
| Mu 或内嵌救援树不兼容 | 停止普通升级，另行评估固件维护 | 不把 boot_b 当 Linux 备用槽。禁止升级器写 boot_b、引导链、基带、校准分区 |
| 整机重装 | 官方 ESP → recovery_a，解压的 root.ext4 经 sparse 转换 → userdata，Mu 单独提供 | 清空 userdata。回刷旧整包仍需独立恢复个人数据。--root-only 仍清空数据，且旧 ESP 的 UUID、内核、模块可能不匹配 |
| 通用 OTA / 分层 / 双根 | 当前 .layers 是离线 system/device EROFS 和校验数据。通用 sysupdate 的 usr、verity、UKI 或载体布局均未部署 | 长期可另研独立系统代际与共享数据、持久尝试次数和健康确认。增量传输只节省带宽，不能提供原子切换 |

证据见[整机组装](../../scripts/build-meizu20-image.sh)、[刷写白名单](../../scripts/flash/flash-meizu20.sh)、[离线拆层](../../scripts/layers/split-meizu20-image.sh)、[通用 OTA](../../docs/OTA.md)。相邻 Nura 的 docs/UPGRADE.md 已限制旧脚本。其“先装模块再写 ESP，中间禁止重启”仍有掉电窗口，不能直接照搬。

## 2. 包内与机上分开

现有 Image 的 .esp.img、.root.ext4.zst、.mu.img 是分发的安装材料。新镜像 ESP 的 root=UUID 指向新根。保留原根时必须从实际挂载源读 UUID，对照 fstab、现有主项并保留其他挂载配置。不要把整张新 ESP 或新 fstab 发给旧根。旧镜像只能作为对照，不能代替机上备份。

签名版 [wip 打包器](wip/scripts/meizu20-update/bundle.py) 的 ZIP_STORED 布局如下，早期 target.apk / rollback.apk 样本与它不兼容。

```text
manifest.json                 schema=1, kind=userspace, device, source, target,
                              kernel, before/after[name]=[V,C], files[path]=SHA256
manifest.sig                  SSH 签名，绑定清单原始字节
apk                           aarch64 离线运行时
libapk.so.3.0.0
before/<name>-<version>.apk   精确旧构建
after/<name>-<version>.apk    精确目标构建
```

- 以 installed 的 P/V/C 和载荷摘要为准。本地 r61 与云 r61 同版不同构建。用对应提交的组缓存找包并与镜像数据库交叉核对，旧包可能只在本地。缓存失效后仍须能恢复。局部升级记录组件履历，不改写整机版本。
- [安装器原型](wip/packaging/packages/meizu20-tools/meizu20-update) 只允许 meizu20-tools、marathon-shell、marathon-icon-theme、shoal-pilot 的同名集合替换。direction 检查设备包存在、内核和所选包标识，未充分约束整机来源、组合依赖和被手改文件。禁脚本和提交钩子，不能由数据库复原推断服务、缓存、文件都已恢复。
- 正式版须在受信任的独立作业内重新验签、核对设备和基线、拒绝重复或越界条目、检查包内路径和脚本、空间、电量、并发与挂睡。模拟正反两个方向，额外增删包或无法还原即拒绝。不能让升级入口随工具箱降级一同消失。
- 建议另定义启动类格式，旧安装器继续拒绝。清单增加所需 Mu 能力及已验摘要、两侧内核 C、kernelrelease、模块树及索引摘要、EFI/DTB/initramfs 摘要、允许的命令行模板、空间预算和恢复条件。载荷按 after/boot/、after/packages/ 和对应 before/ 分组。机上生成的 initramfs 要另外记录实际摘要及生成输入。禁止清单自由指定块设备或执行脚本。
- 机上每次事务独立保存原签名包、world、数据库、配置及属性、文件清单、旧启动文件和完整 ESP 读回、阶段日志。重要备份还要异机保存。签名包内的 before/ 无法代表用户修改。跨文件系统不存在一次原子提交。

## 3. 实际启动链与误区

ABL 选 b → boot_b 中 Mu → recovery_a 的 100 MiB FAT32 → /nura/boot.conf → EFI-stub → userdata 单根 ext4。按分区名解析并校验容量、设备身份，不固定 sde27。实验 Mu 与仓库固定版不能因救援树相同就推定二进制相同。

| ESP 主项 | 26122801 根内来源与实测 |
|---|---|
| /EFI/BOOT/BOOTAA64.EFI | /boot/vmlinuz-efi，9,019,904 B。根内 /boot/EFI/BOOT/BOOTAA64.EFI 仅 153,088 B，不能取这个同名文件 |
| /nura/sm8550-meizu-20.dtb | /boot/dtbs/qcom/sm8550-meizu-20.dtb，139,248 B，与 /boot 下平铺副本一致 |
| /nura/initramfs.img | /boot/initramfs，15,004,543 B。内含 9 个压缩模块，逐个比对与根一致。内核包在 installed 记录 380 个模块 |
| /nura/boot.conf | [组装脚本](../../scripts/assemble-meizu20-esp.sh) 从 CONFIG_CMDLINE 替换 root、去调试参数，主项附加外置 dtb= 和启动标记。fstab 还承担 mkinitfs 非空检查 |

[1] rescue 和 [0] 共用 EFI。[1] 不指定 initrd，空参数使用内建 root=/dev/sda22 和 Mu 提供的树，仍需要可用的同一根、systemd 和后续模块。能绕过部分外置文件故障，不能救损坏的 EFI、FAT 或根。[qbootctl -m](../../packaging/packages/device-meizu-meizu20-marathon/qbootctl-meizu.service) 标记的是 GPT 槽成功，无法确认某个 Linux 构建可用。

实验版 Mu-Silicium 加 VolumeHandle 修补，路径 Platforms/Meizu/m2381Pkg。以下是源码推断，未在两份 Mu 上逐项实测。

- Include/NuraBoot.h 最多 8 项。Library/NuraDeviceBootManagerLib 的 NuraRegisterBootOptions 按配置段出现顺序组装 BootOrder。Applications/NuraBoot 按 ID 选择，找不到时才用 DefaultIndex，注册失败也有直接启动默认项的路径。**首段与 default= 必须一致**，ID 唯一。只改 default=2 不能保证优先启动 [2]。
- Library/NuraBootLib 的 NuraBootStartEntry 读不到内核会返回，读不到 initrd 却可能继续 StartImage。只有控制权返回固件才可能继续下一项。内核卡死、panic 重启、挂根失败、桌面黑屏都不能靠 BootOrder 计次。变量为 RAM 后端，不能依赖跨重启 BootNext。参见[启动链记录](../../devices/meizu/meizu20/BOOT-CHAINS.md)。

## 4. 内核试启动与回退协议（设计，未部署）

7.4-r206 的 kernelrelease 是 7.4.0，LOCALVERSION 为空、自动后缀和 MODVERSIONS 关闭。换 pkgrel 不会自动隔离 /usr/lib/modules/7.4.0。旧内核运行中也可能按需加载新模块。只改目录名、只保留旧 EFI 或比较 uname 都不够。

1. **先隔离根侧。** 若已有不同 kernelrelease，仍须证明包替换不会删除旧树、旧依赖、索引和固件。同名时首选独立试验根，或研究由各自 initramfs 在首次加载前提供独立模块树并跨 switch_root 保持，另验无 initrd 的 rescue。现有官方产物没有这套切换机制。未证明隔离就停在预检，不要求官方更改内核命名。
2. **再暂存启动文件。** 保留 [0] 和 [1] 原路径，候选放 /nura/trial/{k.efi,init.img,board.dtb}。先写文件、同步、重新读取并校验，最后才引入 [2]，保持 [0] 首段和 default=0。FAT 目录、分配表和菜单仍是共享故障点。改名、双份配置或 sync 不能保证断电原子性，Mu 也不会自动读取备份菜单。
3. **手选一次。** 经用户安排用音量上菜单选 [2]，保持原默认项。核对实际启动标记、根 UUID、内核构建、模块来源、驱动、桌面解锁、触控、网络、实际 modem/IMS 和自检。进不了系统需人工复位，下一次常规启动应回旧首项，前提是旧链完整。没有自动重启保证。
4. **确认与提交分开。** 新系统确认通过后才考虑调整首段和 default，保留旧完整项及独立恢复材料，复验冷启动和手选旧项。若无法安全发布菜单或回退数据迁移，保持试验状态。自动回退另需启动前可读写的持久计数、超时复位及成功确认，当前链路未具备。

| 失败点 | 可执行的恢复与边界 |
|---|---|
| 预检或下载中断 | 丢弃未验证暂存，不写系统 |
| APK 安装报错，作业健在 | 原型尝试反向替换。复核全库、world、文件及配置，差异未清不能报成功 |
| 掉电或 APK 数据库与文件不一致 | pending 只阻止继续。独立维护环境根据持久日志逐项对账、恢复文件和元数据。不能只还数据库或盲重跑 |
| 候选坏，旧项和旧根完整 | 菜单选回旧主项，核实模块来源，再撤候选。旧项与候选共享坏根时无效 |
| 菜单或 FAT 损坏 | 需要外部 fastboot 救援能力和异机保存的本机旧 ESP，先确认旧根和旧模块仍配套。只恢复 recovery_a 不能修复已覆盖的根 |
| 根损坏或不可逆数据迁移 | 需要独立维护环境及匹配的根与数据备份。交接中的刷前 Nura 归档不是当前 Marathon 整盘备份 |

## 5. 可复现实验

仓库根运行下列命令。只接受普通镜像文件，依赖 Bash、debugfs、blkid、mtools、dosfstools、zstd、cpio。仅用于可信的本轮基线，临时 FAT 副本随运行结束删除。

```sh
bash research/meizu20-update/esp-lab.sh \
  temp/meizu*9b49c07/*root.ext4 temp/meizu*9b49c07/*esp.img
```

[演练脚本](esp-lab.sh) 比对根与 ESP、追加同构建第三项、读回两组文件、恢复原菜单并保留未被菜单引用的候选文件。三个阶段 fsck.fat -n 均通过。原剩余 79,858,688 B，追加后 55,693,312 B。另在副本分别注入错误 UUID、损坏 DTB、缺失 initrd，三次均拒绝，原 ESP 摘要未变。只验证布局和正常写完后的文件一致性，没有验证异版内核、固件执行、掉电或回刷。

下一步优先在独立磁盘副本做同名模块冲突和中断恢复演练，验证旧根完全可用，再做菜单切换实验。用户空间原型另需完成签名封装、异常输入和断电恢复测试。两条路径都不依赖改动官方构建。

## 6. dd 可以做什么

dd 只按字节复制，不会解 ZIP、解 sparse、调整 UUID、处理 AVB 或提供回滚。以下均指已核验的原始镜像，不代表已授权写机。

- **根内 /boot** 是普通目录。升级 Linux 内核时应维护根内文件、模块与 ESP 的配对，无需改 boot_b，不能把 EFI 直接写到分区起点。
- **recovery_a** 可以整分区复制。26122801 ESP 是 104,857,600 B 的原始 FAT32，与交接容量一致。适合外部救援或离线恢复已验证的本机配对备份。整写会同时覆盖 FAT、旧主项、救援项和菜单，断电可能全失。日常试启动优先只追加文件，避免整刷。
- **boot_b** 在块设备层也可写，但本机刷前原始备份为 100,663,296 B，实验 Mu 仅 1,110,016 B，与备份前缀逐字节相符。其后的区域含非零数据，分区末尾有 AVBf 标记。官方 Mu 为 1,105,920 B，甚至短于在机实验版。短写会保留旧尾部，不能推断旧页脚有效或 ABL 会接受；也不能擅自补零。完整原分区恢复与换新版 Mu 是两件事。普通更新继续禁止写 boot_b，固件更换另验启动链和外部救援。
- 实际恢复前必须确认独立可用的外部救援、异机完整备份和摘要、当前设备与分区名解析、容量、未挂载且无其他写者、稳定供电。写后要求成功退出、刷盘、重新读回目标范围并比对，再离线检查 FAT 和启动配对。任一失败不重启。fastboot 模式下主机通常拿不到手机分区块设备，不能直接用主机 dd 替代 fastboot。

## 7. 本轮增量基线与故障演练

- 26122801 根内 installed 与留存 base.db 字节一致。手机留存 live.db 831 包，按 P/V/C 仅 meizu20-tools 从 r60 变为手装 r61。按留存库重跑 test.m20 的本地 r61 → 云 r61 → 本地 r61，831 包标识、world 和工具箱文件复原。仅临时根和宿主 apk.static，未执行维护脚本。样包 source 是 39ef74845，不能用作 26122801 整机升级证明。
- [compare.py](compare.py) 对照实机留存清单与解压后的目标镜像，核验两组 ESP 与各自根的配对，比较菜单时消除根 UUID 的预期变化。同一基线自比未检出启动差异。输出是候选差异清单，不能直接按清单删除或降级用户包。仍须比对新旧官方清单，单独识别本地改动、模块树、脚本和镜像后处理。
- [boot-rehearsal.py](boot-rehearsal.py) 从 r206 根提取 380 个压缩模块，用隔离目录模拟同名新模块，在临时 FAT 写入带不可启动标记的替身。分别模拟仅写模块、只写一个启动文件、全部暂存、菜单已改、FAT 首扇区损坏、主动撤回菜单。六种场景都能从原副本还原 ESP 并复查旧模块和测试文件。损坏场景假设外部恢复可用。未模拟真实掉电、模块挂载切换或内核执行，不产生可安装包。
- [旧任务](https://github.com/RiverKawa271828/Marathon-Shell/actions/runs/52310264355/job/161779200303) 的 qt6-qtdeclarative 链接报 libQt6LanguageServer.a 使用 LTO 15.1，工具链要求 16.0。[重发任务](https://github.com/RiverKawa271828/Marathon-Shell/actions/runs/52320908033) 在 fork 的 7c78da319，机型 meizu-meizu20，layers=true，after=26122801，沿用缓存，不带开发密钥。未修改配方或 CI。待新镜像下载后再做真实对比。

仓库根运行，最后一行的 NEW_ROOT 和 NEW_ESP 指向解压后已校验的新镜像。

```sh
d=temp/meizu20-duranium-20261228-9b49c07
lab=research/meizu20-update
python3 -B "$lab/boot-rehearsal.py" "$d"/*.root.ext4 "$d"/*.esp.img
python3 -B "$lab/compare.py" temp/ota-study/live.db "$d"/*.root.ext4 "$d"/*.esp.img --target "$NEW_ROOT" "$NEW_ESP"
```

## 8. 26122801 → 26122802 实包核对与中断演练 · 2026-12-29

[Image 52337350003](https://github.com/RiverKawa271828/Marathon-Shell/actions/runs/52337350003) 成功，提交 67926d774。temp 下三份 ZIP 的 SHA-256 与该任务 artifacts API 的 digest 全部相符。目标根 8 GiB，e2fsck -fn 通过，两版各自的 FAT、根 UUID、fstab、启动文件配对已检查。手机未连接，实机基线仍为上次保存的 live.db。

**本轮建议保留现机启动链，暂缓整机升级。** 两版官方 Mu 一致（在机实验 Mu 另计），EFI、DTB、内核配置、消除 UUID 后的菜单一致。两份 /usr/lib/modules 目录递归比较无差异，各有 380 个 .ko.zst。initramfs 的 639 个 newc 条目顺序相同，唯一变化是 usr/lib/os-release 的 IMAGE_VERSION、CONFEXT_LEVEL、SYSEXT_LEVEL 由 26122801 改为 26122802。保留旧启动文件只适用于本轮组件方案，完整迁移仍要核对版本字段和扩展兼容性。不能套用新版 ESP 的根 UUID。

- 留存手机到新版有 24 个包标识变化，无增删。libarchive 3.8.11-r1 → 3.8.12-r0，nghttp2-libs 1.71.0-r0 → 1.72.0-r0，qt6-qtdeclarative 6.12.1-r100 → 6.12.1-r102。其余 21 个同版本重编，包括手装 r61 到云 r61。
- 两份官方根的 world 相同。24 个变化包中 13 个有 APK 文件记录变化，共 238 条，其中 Qt Declarative 169、marathon-shell 39。此处比较数据库的路径、a 和 Z 记录，不覆盖生成文件、镜像后处理或用户修改。两版各 97 份维护脚本，去掉构建标识后仅工具箱 trigger 的版本名称变化，内容相同。该脚本会操作服务及用户目录下旧 prox-guard 链接，演练禁用脚本，不能直接推断实机无副作用。
- [rehearse.py](rehearse.py) 在临时根放入手装 r61 文件及留存数据库。既有 test.m20 的目标工具箱 C 标识与 26122802 一致，正向安装后 31 个文件与目标根逐字节一致。反向恢复全部 831 个包标识和原工具箱文件，world、模拟用户文件、配置及应用状态均通过核对。使用宿主 apk.static，未执行包内 aarch64 运行时。样包提交字段仍为 39ef74845 → 7c78da319，不得当作本次正式升级包。
- 隔离原型先检查 OpenSSH 签名文本的边界、折行、编码和结尾，再交给 ssh-keygen 验签。截断、尾随字符、签名内容改动、非信任密钥、改清单、重复清单、多余文件、改 APK 八项均拒绝。子进程在 APK 返回后、恢复 world 前退出，数据库已变为目标，pending 和 world.saved 仍在，再次安装被拦截。仅验证该进程退出点，没有验证断电或自动恢复。
- 下一步先在副本实现中断后的独立恢复，按文件、包标识与 world 联合判定状态。再收集与两版 C 字段匹配的桌面及依赖正反向 APK，验证 Qt、桌面、服务与配置迁移。当前白名单不含上述基础库，不能把样包当作整机升级，也不能仅改 os-release。

从仓库根复现，需本机私有演练材料及已解压的镜像。仅使用普通用户命名空间运行测试。

```sh
lab=research/meizu20-update
old=temp/meizu20-duranium-20261228-9b49c07
new=temp/meizu20-duranium-20261228-67926d7
python3 -B "$lab/compare.py" temp/ota-study/live.db "$old"/*.root.ext4 "$old"/*.esp.img --target "$new"/*.root.ext4 "$new"/*.esp.img
python3 -B "$lab/audit.py" "$old"/*.root.ext4 "$new"/*.root.ext4
unshare -Ur python3 -B "$lab/rehearse.py" "$new"/*.root.ext4 ../pmos_linux/pmos/.pmbootstrap/apk.static
```
