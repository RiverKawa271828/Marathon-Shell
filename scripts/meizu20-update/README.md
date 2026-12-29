# 魅族 20 工具箱 · 本地保数据升级

r66 的常规升级从本机和目标根镜像的 APK 数据库现场生成差异。手机只需要同一轮构建的三个原版 ZIP，不需要旧镜像、差分包、逐版升级描述文件或单独的更新器。可以跨版本，能否安装取决于内容兼容性。不联网下载。

工具箱首页右上角显示已安装的完整包版本。自更新重开后，先核对页面顶部的工具箱和系统版本，再继续检查。整机自检可只看未通过和存疑项，复制的脱敏摘要仍包含全部项目、系统版本和工具箱版本。

## 三件套内的工具箱自更新

页面顶部直接读取当前系统、机型、运行内核、内核包、设备包、Shell 和工具箱版本。常规检查和试启动检查比较目标根镜像的 APK 版本号。相同或旧版保留本机版本。新版必须同时兼容当前系统和目标系统，支持数字版本和 -r 修订号。下次工具箱代码或布局变化时递增 APKBUILD 的 pkgrel，系统版本独立递增。只改代码不改包版本不会触发自更新。

1. 选择可信的较新系统三件套。看到更新工具箱提示后单独授权。三件套的 SHA-256 会再次核对。仅提取工具箱所属文件，合并包记录、脚本和触发器。不执行镜像里的安装脚本。
2. **更新工具箱会归档上一次系统回退备份**，旧回退按钮随之失效。需要先退回旧系统时请先回退。归档在 /var/lib/meizu20-local-update/toolbox-*/previous-system，自更新文件备份在同目录 files。不能保证突然断电后自动恢复。
3. 成功后工具箱重开，点“继续检查原三件套”并重新授权。沿用原目录、摘要和检查模式，不保存密码。系统升级仍须单独授权。若重开失败，请手动重新进入工具箱选择原目录。

## 常规升级

1. 先备份重要数据并接通电源。将以下三个 ZIP 保持原名放在同一目录，每次只放一套。存好后根分区至少留出 6 GiB，大镜像和历史备份可能需要更多。
   - `meizu20-duranium-日期-提交.mu.img.zip`
   - `meizu20-duranium-日期-提交.esp.img.zip`
   - `meizu20-duranium-日期-提交.root.ext4.zst.zip`
2. 打开工具箱 → 系统升级与自检 → 保数据升级，选择目录并授权检查。检查会在临时目录解压、计算差异，完成后清理，不安排升级。核对来源、版本、三个 ZIP 的 SHA-256 和提示。**离线检查不能认证发布者**，请只选择自己从可信构建取得的文件。
3. 检查通过后，另行授权安排升级。工具箱会再次校验输入、暂存文件并备份。不要退出工具箱。安排成功后可查询、取消或手动重启。离线服务在登录前执行并再次重启，屏幕可能暂时不显示进度。
4. 回到桌面后查询状态。已安装时可安排回退，取消后可用已准备的文件重新安排。新事务会归档上一轮备份，界面只回退最近一次。准备后不要变更系统包。回退前也会检查系统快照，防止覆盖后装的软件。

页面底部的整机自检独立授权。运行自检不会准备更新。

## 试启动 · 内核和设备树（实验）

仅适配已核验的 m2381 原始启动布局。使用同样的三个 ZIP，至少预留 12 GiB。先备份数据，准备好独立救援手段。此路径与常规升级二选一。

1. 在“系统升级与自检”展开试启动，选“试启动 · 选择目录并检查”。通过后另行授权准备，暂存候选系统和启动材料。检查与准备均不写启动区。
2. 接电并保持电量至少 60%。启用菜单会改写 recovery_a 上的 FAT 数据，断电可能导致无法启动。旧系统仍为默认项。首次重启按住音量上，手动选择 Marathon trial。
3. 进入试用系统后查询升级状态，核对硬件和应用，确认后才默认进入新系统。试用和原系统共用 /home、/etc 和 /var，回退无法撤销应用写入。恢复原菜单后需先回原系统再清理。一次只支持一个候选系统，确认后不能叠加下一次试启动。

## 常规升级兼容性与数据边界

- 从系统版本文件识别魅族 20 Marathon，只接受较新目标。检查 ZIP 文件名、成员和 CRC、Mu 文件头、根 UUID、fstab、ESP 内的启动文件。Mu 不参与安装。对比本机 EFI、DTB 和 initramfs 内容，忽略启动归档的构建时间、inode 号与系统版本字段。启动链实质变化时停止，不写 ESP、Mu、userdata 镜像、/boot 或 fstab。
- 比较工具箱依赖与目标系统提供的包、命令和动态库。兼容则保留本机工具箱及其 APK 记录、触发器和维护脚本，即使镜像自带工具箱更旧。目标工具箱更新时先走上述流程。依赖不兼容时中止。
- 比较包记录中的路径、权限和校验值，核实将要替换的本地文件，提取目标文件并校验。处理支持的 /usr 文件、系统版本信息、服务清单和 APK 元数据。不覆盖 /home、账户、个人应用库及本地 /etc 设置。对缺少本机包、额外 world 项、特殊权限、新目录、维护脚本或触发器变化等需要迁移的情形停止。没有验证所有未改动文件，也没有通用配置迁移。
- 支持普通替换错误时逆序还原。无法保证断电或启动失败自动恢复。系统回退不能撤销应用对个人数据的修改。异常时保留 /var/lib/meizu20-local-update 和日志，特别是 applying-new、applying-old 状态，不要强行重复安装。

## 命令行与本地测试

在手机上用 `sudo python3 -IB /usr/libexec/meizu20-update.pyz check 目录` 检查。其他命令包括 `upgrade 目录`、`prepare 目录`、`install`、`status`、`cancel`、`rollback`。offline 仅由 systemd 调用。

在已配置的测试构建中，可用 `-DBUILD_TESTING=ON -DMARATHON_MEIZU20_UPDATE_TESTS=ON` 启用这组本机测试，再运行 `ctest --test-dir build -R "^MeizuUpdate_" --output-on-failure`。自检和界面测试默认使用 `temp/r65-build/pkg`，可用 CMake 变量 `MEIZU20_TOOLS_PKG` 指向其他打包目录。界面测试需要 Qt 6 的 qmltestrunner，可通过环境变量 `QMLTESTRUNNER` 指定。

在仓库根构建和测试。构建只用标准库。测试依赖本机 temp 私有镜像和工作区夹具，使用隔离目录和虚拟机，不连接手机。release.py 只为历史样本测试提供对照文件，打包器不会读取它。模拟后续版本只用于测试连续事务，不作为发布物。

```sh
python3 -B scripts/meizu20-update/build.py temp/meizu20-update.pyz
python3 -B scripts/meizu20-update/test_local.py
python3 -B scripts/meizu20-update/test_local.py --next
python3 -B scripts/meizu20-update/test_local.py --toolbox
python3 -B scripts/meizu20-update/test_self_check.py temp/r65-build/pkg/usr/bin/meizu20-self-check
sh scripts/meizu20-update/run.sh
python3 -B research/meizu20-update/nura-lab/cli-test.py
python3 -B scripts/meizu20-update/test_boottrial.py
python3 -B research/meizu20-update/nura-lab/cli-test.py --trial
```
