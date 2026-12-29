# 魅族 20 离线升级研究

本目录记录 26122801 和 26122802 两版镜像的离线实验。面向设备的现行操作见[工具箱升级说明](../../scripts/meizu20-update/README.md)。以下原型未接入系统打包和发布流程，不要在手机或宿主系统上以管理员权限运行。

| 要核对的问题 | 实验记录 |
| --- | --- |
| 哪些升级能保留原根、用户数据和启动链 | [包布局、启动约束与回退](UPGRADE.md) |
| 试启动未确认或写入中断后如何恢复 | [双目录状态机和 Qt 离屏测试](ATOMIC.md) |
| 上游 OTA 能否直接使用，差分能节省多少空间 | [上游方案与差分实验](UPSTREAM-OTA.md) |
| 保留原根时如何处理安装中断 | [虚拟机故障演练](nura-lab/README.md) |
| 跨内核版本如何隔离模块 | [试启动与模块隔离](nura-lab/trial/README.md) |

## 复现条件

- 使用可信的云端镜像和隔离的临时目录。文中版本、路径和结果描述实验当时的环境。镜像、设备备份、软件包数据库、测试包和日志不随仓库分发。实验结束后清理临时副本。
- `wip/` 中的打包器和校验程序仅用于离线研究。`rehearse.py` 和 `recovery-test.py` 需要自行准备的测试包及对应的 OpenSSH allowed signers 文件。该文件位于校验程序同目录，文件名为 `update-signers`，测试主体为 `meizu20`。使用独立测试密钥，不提交签名配置和密钥。没有可信签名配置时不得继续安装。
- 各实验使用副本、用户命名空间或虚拟机。进程退出测试不能证明掉电安全，离屏首帧也不能证明设备驱动正常。安装确认、独立恢复环境和真实断电恢复仍需单独验证。

## 方案取舍

| 场景 | 建议路径 | 条件和风险 |
|---|---|---|
| 工具箱、桌面、电话 | 首选离线 APK 组合包，按构建标识精确替换 | 依赖闭合、脚本与配置差异审计。只修改 ext4 上包管理的文件，用户目录不覆盖，桌面更新后由用户安排重启 |
| 基础库、系统服务或大版本迁移 | 另做离线维护环境及迁移清单 | 在线跨版本混装有进程、ABI 和配置风险，当前原型拒绝 |
| 内核、DTB、initramfs | 同轮模块与启动文件成组更新，必要时才更新 recovery_a 内的 ESP | 不能照刷新镜像的 ESP。保留本机 root UUID 和 fstab。不能先破坏旧模块和救援路径 |
| Mu 固件 | 独立维护，普通升级禁止写 boot_b | 当前 Mu 已能加载外置 DTB。boot_b 和引导、基带、持久校准分区不进入升级包 |
| A/B 系统层 | 远期重构，不能直接使用 Image 的 .layers | 现为单根 ext4，EROFS 仅离线产物。通用 sysupdate 依赖 usr、verity、UKI 分区，现机不具备。全刷 userdata 会清空数据 |

## 拟议的独立工作流与包

不修改官方 Image、打包动作或刷机流程。在 fork 独立 workflow_dispatch 验证成功后再接 workflow_run。限定仓库、分支、成功的非开发版 Image、机型、源与目标提交。读取同仓 ci-packages 草稿中的组 tar 和已通过门禁的 root.ext4 的 /usr/lib/apk/db/installed。packages.txt 只有版本，不能识别同版重编。scripts/ci/fetch-packages 默认指向上游，不能直接照用。按对应提交的 scripts/ci/packages.py key 定位，精确匹配 C: 字段，检查包内容、脚本、依赖和镜像后处理。保留回退包，避免依赖可能清理的 CI 缓存。

当前 .m20 草案为无二次压缩的 ZIP。manifest.json 声明 schema、device、kind、source、target、kernel、before/after 各包版本和构建标识及 files 的 SHA-256。manifest.sig 为 SSH 签名。before/ 和 after/ 放成对 APK，另带签名清单约束的 aarch64 apk、libapk.so.3.0.0，因手机没有 apk 命令。第一版候选仅工具箱、marathon-shell、marathon-icon-theme、shoal-pilot。不能将局部升级标为全镜像等价。拒绝降级到没有升级器的工具箱，保留独立救援入口。
