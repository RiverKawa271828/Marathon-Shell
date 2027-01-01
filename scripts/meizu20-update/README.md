# 魅族 20 工具箱 · 本地保数据升级

r75 会检查本机和目标根镜像的 APK 数据库、启动文件及当前挂载。手机只需要同一轮构建的三个原版 ZIP，不需要旧镜像、差分包、逐版升级描述文件或单独的更新器。可以跨版本，能否安装取决于内容兼容性。不联网下载。

工具箱首页右上角显示已安装的完整包版本。自更新重开后，先核对页面顶部的工具箱和系统版本，再继续检查。整机自检可只看未通过和存疑项，复制的脱敏摘要仍包含全部项目、系统版本和工具箱版本。

## 共用后端和发行配置（r74）

唯一源码在 `packaging/packages/meizu20-tools/`。两个发行版在云端从同一个提交取 `__main__.py`、`boottrial.py`、`bootmenu.py`、`planner.py`、`toolbox.py`、`build.py`，分别记录提交和输入校验和。打包命令为 `python3 -IB build.py 输出路径 [--profile marathon|nura]`，默认 Marathon。压缩包内 `distribution` 与 `resume-protocol` 分别写入发行名和 `1`。运行时无切换参数，不能用 ZIP、环境变量或桌面选择器改变发行策略。旧版无发行字段的协议 1 工具箱仅按 Marathon 处理。

Nura 的原系统和候选系统都要有 `/usr/lib/nura-release`，内容为两行 `NURA_M2381=00000207` 和 `DESKTOP=plasma-mobile`（或 `phosh`）。版本固定八位并须递增。设备包为 `device-meizu-meizu20`，桌面及对应的 `postmarketos-ui-桌面` 必须与本机一致。三件套共用前缀 `meizu20-nura-YYYYMMDD-提交`，提交用 7 至 40 个小写十六进制字符。Mu、ESP 分别以 `.mu.img.zip`、`.esp.img.zip` 结尾，根镜像以 `.plasma-mobile.root.ext4.zst.zip` 或 `.phosh.root.ext4.zst.zip` 结尾。两个根镜像可以同目录，本机只选自己的桌面。无本机标识的主机执行元数据演练时只放一个桌面。

Nura 用 `python3 -IB /usr/libexec/meizu20-update.pyz check 目录` 取得 `KERNEL=<token>`，核实发布来源与摘要并单独授权后执行 `kernel-upgrade 目录 --checked <token>`。只支持独立槽，工具箱随槽交付。可用 `status --gui` 查询，按状态使用 `kernel-resume`、`trial-revert`、`trial-discard`、`discard-incomplete`、`restart`，预检缓存可用 `clear-cache` 清除。不要把旧版 Marathon 的离线差量升级或单独工具箱更新入口接到 Nura。无发行记录的旧 Nura 必须先独立完成可信基线部署和共享配置迁移。禁止跨系统、跨桌面直接覆盖。

两个桌面的根 UUID 必须与共用 ESP 主项及各自 fstab 一致，EFI、DTB、initramfs 和早期模块须配套。要求 APK 数据库位于 `/usr/lib/apk/db`，具有 `/var/lib/systemd-apk/installed.units`，启动归档提供受支持的 `init_2nd.sh` 挂载点。启动参数分别用 `marathon` 或 `nura` 前缀，普通主项为 `entry=0`，目录槽为 `entry=2` 并指定 `slot`。设备功耗策略应覆盖 0 和 2，救援项不传参数。Marathon 已覆盖，Nura 需独立验收。

Mu 压缩成员必须恰为 1,105,920 字节，核对仓库 `devices/meizu/meizu20/mu-image.pin` 的固定摘要。本机先核实机型、根 UUID 和分区身份，仅对 boot_b 对应长度的前缀做同一校验，不写 boot_b。ZIP 摘要和预检令牌只能检出变化，不能认证发布人。首次使用本策略会淘汰旧策略预检缓存。

### 中断和回退边界

- 固定偏移布局生成器仅留在历史测试。旧 Marathon trial 记录仍按原始 ESP 指纹校验并支持确认、撤回。新事务只使用动态 FAT 布局。发布目录后、替换指针前中断会按发布标记恢复，取消清理中断可重新查询。未知块或撕裂写入不自动覆盖。
- 回退前校验前一代 ESP、目录槽清单和受保护文件。仅保证保留当前菜单中的上一代及原始救援入口，不保证无限追溯。旧动态暂存缺少共享配置摘要时需先撤回或清理后重新预检。工具箱自更新在应用中断时保留备份并阻止下一次安装，需人工核验，勿直接删除事务标记。
- 目录槽切换绑定 /usr、/boot 和 installed.units。/etc、其余 /var 和 /home 由各槽共用，服务运行时数据库、网络设置、权限和用户数据不会随系统回退。安装前检查 devshell、包归属、触发器及维护脚本，发布前复核关键共享策略摘要。不会自动运行迁移脚本。Nura 不继承 Marathon 设备包 r48 → r64 的特例。

## 三件套内的工具箱自更新

从 r75 开始，Marathon 独立槽使用单独的授权流程。已安装的更新器和镜像中的新版都必须支持此流程。检查只读取候选程序，不执行。核对发布来源和三个 ZIP 的摘要后，选择“信任来源并更新工具箱”，再选择“继续检查原三件套”。新版后端以管理员权限运行，完整预检通过后仍需单独确认安装。当前槽、图形界面和回退备份保持原样，切换到新版系统后才永久更新工具箱。旧版 r71 不能自行获得这一入口。

临时程序要求 Marathon 的 slot-protocol 1、正确的 APK 文件归属、摘要、依赖及更高版本。授权与该轮预检、当前数据库和操作步骤绑定，清除缓存、重启或缓存超时后重新检查。协议和文件校验均不能证明发布者身份。Nura 不执行此流程。

旧 Marathon 实机的 Mu 与发行原件可能不同，仅额外接受既有的 boot_b 全分区固定摘要。ZIP 始终要求发行原件。针对 #73 的冷启动切换，只接受已核对的 systemd 263-r1 到 r2 脚本组合。目标内核 r226 内置 GENI，保留 r223 回退所需的原始黑名单，不改共享配置。

### 原始系统上的工具箱安装

页面顶部直接读取当前系统、机型、运行内核、内核包、设备包、Shell 和工具箱版本。原始系统上的升级检查比较目标根镜像的 APK 版本号。已从独立系统启动时，工具箱及其数据库受开机校验保护，升级会将同版或新版工具箱随系统写入新目录，旧系统保持不变。若镜像内的工具箱更旧，保留本机版本。单独自更新时，新版必须同时兼容当前系统和目标系统，支持数字版本和 -r 修订号。下次工具箱代码或布局变化时递增 APKBUILD 的 pkgrel，系统版本独立递增。只改代码不改包版本不会触发自更新。

1. 选择可信的较新系统三件套。看到更新工具箱提示后单独授权。核对预检显示的三件套 SHA-256。仅提取工具箱所属文件，合并包记录、脚本和触发器。不执行镜像里的安装脚本。
2. **更新工具箱会归档上一次系统回退备份**，旧回退按钮随之失效。需要先退回旧系统时请先回退。归档在 /var/lib/meizu20-local-update/toolbox-*/previous-system，自更新文件备份在同目录 files。不能保证突然断电后自动恢复。
3. 成功后工具箱重开，点“继续检查原三件套”并重新授权。沿用原目录、摘要和检查模式，不保存密码。系统升级仍须单独授权。若重开失败，请手动重新进入工具箱选择原目录。

## 保数据升级

Marathon 工具箱 r76 修复了常规升级预检中找不到 `/usr/lib/sysupdate.d/10-usr-verity.transfer` 的问题。镜像构建会移除 postmarketOS 的更新源，APK 清单仍保留记录。更新器核实本机和目标镜像的更新源目录均为空后，才会忽略属于 `postmarketos-duranium` 且符合构建清理规则的普通文件记录。其他缺失文件仍会阻止升级。不要手动补空文件或删除 APK 记录。

从 r75 遇到此错误时，选择含 r76 或更高版本工具箱的可信新版三件套，先按提示单独更新工具箱，再继续检查。仅重新选择原来的 r75 三件套不会修复本机程序。

1. 先备份重要数据并接通电源。将以下三个 ZIP 保持原名放在同一目录，每次只放一套。存好后根分区至少留出 6 GiB，大镜像和历史备份可能需要更多。
   - `meizu20-duranium-日期-提交.mu.img.zip`
   - `meizu20-duranium-日期-提交.esp.img.zip`
   - `meizu20-duranium-日期-提交.root.ext4.zst.zip`
2. 打开工具箱 → 系统升级与自检 → 选择升级包并检查，选择目录并授权。检查不会安排安装。核对来源、版本和三个 ZIP 的 SHA-256。离线检查无法认证发布者。
3. 预检会把已验证的根镜像与 ESP 暂存在仅 root 可读的目录，最多复用 30 分钟。确认安装时检查原 ZIP 和暂存文件的设备号、inode、大小、修改时间和状态变更时间，继续核对本机软件、启动区及目标启动文件。选择其他包会替换缓存，点“取消并清理预检缓存”可立即移除。超时或重启后需重新解压。
4. 工具箱自动判断是否需要更新启动文件。先看检查结果，再单独授权升级。保持接电，不要退出工具箱。
   - 从原始系统启动且启动文件兼容时，工具箱暂存差异并备份。安排成功后可查询、取消或手动重启。离线服务在登录前执行并再次重启，屏幕可能暂时不显示进度。回到桌面后查询状态，可安排回退最近一次升级。
   - 启动文件有变化或当前已运行独立系统时，使用独立目录。至少预留 12 GiB，接电且电量至少 60%，准备独立救援手段。授权后会准备新系统并改写 recovery_a 上的 FAT，设新系统为默认项。写入期间断电可能导致无法启动。若新系统无法启动，重启时按住音量上，选上一个版本。新旧系统共用 /home、/etc 和 /var，回退无法撤销应用写入。

## 连续升级与启动菜单

r69 按当前 FAT32 分配表和目录读取 Mu 启动菜单，核对机型、当前根 UUID、Mu 固件、已启动系统、受保护文件及本次事务的备份。当前支持魅族 20 m2381 的 100 MiB recovery_a 布局和已验证的 Mu。保留对旧版 trial 事务的识别和恢复。不能在其他机型、未知启动器或任意自定义菜单上使用。

启动项显示系统版本和内核包修订号。新系统默认启动，上一版作为回退项，救援项仍使用原始内核及内置命令行。正常启动保留 tty1，移除 ttyMSM0 及其调试参数。每次只复用当前菜单未引用的升级槽。三个槽轮换，菜单和启动文件先在副本中生成并执行 fsck.fat，再分阶段写入并回读。只有完成前一轮升级并从默认项进入后才能继续。若刚恢复旧菜单，先重启回旧版本并按提示清理。

r70 在复用旧槽位前，将已核对的槽位名称和当前启动分区的 SHA-256 保存在当前系统的升级记录中。取消或回退并清理后，只有原槽位目录已移除且启动分区完全一致时，才能凭该记录再次复用。对于旧版已经丢失记录的槽位，不会自动认领未知文件。

## 清理中断的准备文件

点“查询升级状态”并授权。识别到未完成的暂存目录后，页面会显示占用空间。点“删除未完成的升级文件”并授权，再重新检查升级包。清理保留原始 ZIP、回退备份和个人数据。工具箱会加锁并核对启动区和目录状态，无法确认安全时拒绝删除。不要手动清空升级目录。

整机自检独立授权。运行自检不会准备更新。

## 兼容性与数据边界

- 默认配置只接受较新的魅族 20 Marathon 系统。检查 ZIP 文件名、成员和 CRC、Mu 原件长度与固定 SHA-256、根 UUID、fstab 和 ESP 启动文件。Mu 不参与安装。比较 EFI、DTB 和 initramfs 内容时忽略归档构建时间、inode 号和系统版本字段。启动文件有实质变化时需通过额外的设备和布局检查。
- 比较工具箱依赖与目标系统提供的包、命令和动态库。兼容则保留本机工具箱及其 APK 记录、触发器和维护脚本，即使镜像自带工具箱更旧。目标工具箱更新时先走上述流程。依赖不兼容时中止。
- 比较包记录中的路径、权限和校验值，核实将要替换的本地文件，提取目标文件并校验。处理支持的 /usr 文件、系统版本信息、服务清单和 APK 元数据。不覆盖 /home、账户、个人应用库及本地 /etc 设置。对缺少本机包、额外 world 项、特殊权限、新目录、维护脚本或触发器变化等需要迁移的情形停止。没有验证所有未改动文件，也没有通用配置迁移。
- 跨槽预检对设备包 1.0.0-r48 → r64 增加一项限定检查。仅当两份安装、升级脚本分别命中已审核摘要，其他非工具箱维护脚本不变，旧模块策略与新镜像的厂商规则匹配，旧生成器和待退役链接已清理，qbootctl 启用链接与目标服务均存在时，才可沿用共享 /etc。该路径不执行维护脚本，不写入共享配置。仍有旧链接、自定义模块策略或其他脚本变化时停止，不能据此认定任意旧系统均可跨槽。
- 支持普通替换错误时逆序还原。无法保证断电或启动失败自动恢复。系统回退不能撤销应用对个人数据的修改。异常时保留 /var/lib/meizu20-local-update 和日志，特别是 applying-new、applying-old 状态，不要强行重复安装。

## 命令行与本地测试

旧版 trial-* 命令保留用于诊断，图形界面统一从升级包检查进入。

在手机上用 `sudo python3 -IB /usr/libexec/meizu20-update.pyz check 目录` 检查。其他命令包括 `upgrade 目录`、`prepare 目录`、`install`、`status`、`cancel`、`rollback`。offline 仅由 systemd 调用。

在已配置的测试构建中，可用 `-DBUILD_TESTING=ON -DMARATHON_MEIZU20_UPDATE_TESTS=ON` 启用这组本机测试，再运行 `ctest --test-dir build -R "^MeizuUpdate_" --output-on-failure`。自检和界面测试默认使用 `temp/r65-build/pkg`，可用 CMake 变量 `MEIZU20_TOOLS_PKG` 指向其他打包目录。界面测试需要 Qt 6 的 qmltestrunner，可通过环境变量 `QMLTESTRUNNER` 指定。

使用 GitHub Actions 构建。在仓库根运行以下测试。测试依赖本机 temp 私有镜像和工作区夹具，使用隔离目录和虚拟机，不连接手机。release.py 只为历史样本测试提供对照文件，打包器不会读取它。模拟后续版本只用于测试连续事务，不作为发布物。

```sh
unshare -Ur python3 -B scripts/meizu20-update/test_interrupted.py
python3 -B scripts/meizu20-update/test_update_policy.py
python3 -B scripts/meizu20-update/test_cache.py
python3 -B scripts/meizu20-update/test_service_links.py
python3 -B scripts/meizu20-update/test_cancel_reuse.py
# 用已备份的普通文件测试，禁止传入块设备
python3 -B scripts/meizu20-update/test_rotation.py "$CURRENT_ESP_COPY" "$TARGET_ESP_COPY"
python3 -B scripts/meizu20-update/test_rotation.py "$NURA_ESP_COPY" "$NURA_ESP_COPY" nura
python3 -B scripts/meizu20-update/test_local.py
python3 -B scripts/meizu20-update/test_local.py --next
python3 -B scripts/meizu20-update/test_local.py --toolbox
python3 -B scripts/meizu20-update/test_self_check.py temp/r65-build/pkg/usr/bin/meizu20-self-check
sh scripts/meizu20-update/run.sh
python3 -B research/meizu20-update/nura-lab/cli-test.py
python3 -B scripts/meizu20-update/test_boottrial.py
python3 -B research/meizu20-update/nura-lab/cli-test.py --trial
```
