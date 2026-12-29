# Marathon 上游 OTA 和魅族 20 小包实验 · 2026-12-29

本轮只读核对 [上游 main 8eb5ebb6b](https://github.com/patrickjquinn/Marathon-Shell/tree/8eb5ebb6b7c6d8a1e4ef3e18c90d029e60cf5ff4)，未合并到移植分支。以下区分上游设计、设备现状与本地实验。

## 官方更新路径

1. [发布端](https://github.com/patrickjquinn/Marathon-Shell/blob/8eb5ebb6b/scripts/ota/marathon-ota) 按渠道、机型和版本准备压缩镜像及 AppStream 元数据，用 GPG 签署 SHA256SUMS。GitHub Actions 的 Image 下载件不是可直接导入的 OTA 源。官方用的 GPG 信任链与本地 .m20 的 SSH 签名不同。
2. [Shell 更新后端](https://github.com/patrickjquinn/Marathon-Shell/blob/8eb5ebb6b/crates/marathon-shell-native/src/updates.rs) 通过 org.freedesktop.sysupdate1 查 host 目标。计费网络或未充电且电量低于 30% 会推迟下载。systemd-sysupdated 根据 transfer 模板匹配版本、验签并安装。不同硬件写入位置不同。
3. [OTA 设计](https://github.com/patrickjquinn/Marathon-Shell/blob/8eb5ebb6b/docs/OTA.md) 中 QEMU A/B 使用 /usr、verity 和 UKI，Pi 用固件一次性试启动。手机最相关的是 Jolla、MP01 的 marathon-carrier，Q25 有自己的相近实现。在 userdata 上保留独立的 ext4 根文件，下载时保护当前版本，普通模板最多保留两份受管根。下载完由 arm 迁移指定状态并准备内核、initramfs、DTB、带次数的启动项与回退项。此前断电可在下一次启动补做 arm。
4. systemd-boot 每次尝试消耗一次计数。通用 carrier 的 boot-check 会核对桌面进程、首帧、显示和稳定时间，之后 boot-bless 可按命令行找到对应条目并移除计数。无需依赖跨重启保存 BootNext，但仍需启动器能可靠写回计数。未确认且次数耗尽后下一次启动回退，卡死时还需要看门狗或手动复位。共享数据和未列入迁移的状态不随系统自动回退。
5. [分层设计](https://github.com/patrickjquinn/Marathon-Shell/blob/8eb5ebb6b/docs/design/SYSTEM_DEVICE_SPLIT.md) 将通用系统和设备分成两个 EROFS，独立版本、分别安装、兼容后配对。host 是系统，device 是独立组件，过渡版本有 bridge 帮助获取设备层。当前 Shell 主路径仍只查 host。只变设备层可省去系统下载，Qt 和桌面变化仍需系统层。不能将其等同于文件级差分。

## 对魅族 20 的约束

- 两版镜像内有 systemd-sysupdated 和 marathon-health，/usr/lib/sysupdate.d 为空，未见设备 transfer、carrier.conf，也未在 import-pubring.pgp 中找到 Marathon OTA 公钥指纹。设备清单 ota=generic 只选择模板目录。[构建开关](../../scripts/build-image.sh) 要求 ab 布局或 carrier，魅族包装脚本明确在根构建时关闭层模式，随后才离线拆分。两版 .layers 都不能作为当前 Mu 的可直接启动更新。
- [设备校验](../../tools/devices/devices.py) 要求 carrier 同时有 boot.carrier、LUKS 与启动计数。当前启动路径为 Mu → recovery_a 上 nura/boot.conf → EFI 内核 → 单根 ext4。内核不是 systemd-boot，现有菜单不消费 +3.conf。原根也没有文件根、独立加密 home 和启动项管理这套布局。只改设备开关或复制 transfer 会留下不可启动的更新。
- 维持现状，不改公共 Settings、Image、Mu、ESP、分区或原生更新源。小包独立预检、保留回退材料，借用上游的版本保护、启动健康和失败标记。若将来追求完整原生兼容，先在独立测试镜像验证 Mu 能否加载 systemd-boot、可写计数、DTB 传递、双根空间、加密 home 迁移和独立救援，再考虑 carrier。上游 bridge 要求已有 carrier 更新路径，不能给本机直接引导迁移。

## 实测体积和差分样包

- 两份干净镜像均为 8 GiB 逻辑长度。新版 root ZIP 1740100679 字节（1.62 GiB），宿主稀疏解压实占 3247677440 字节（3.02 GiB）。两份解压件合计约 6.05 GiB，另存 ZIP 还要另算。手机实际写入、闪存磨损、临时文件峰值及安全预留均未测。不能把 3.02 GiB 当作保证值。
- [root-size.py](root-size.py) 以干净旧镜像作块字典，目标每个非零块可按内容在旧镜像任意位置命中。4 KiB 分块时未命中部分经 zstd -3 约 83 MiB，64 KiB 则约 1.47 GiB。不含重建索引、签名及校验成本，实机根已有用户变化。此为传输量估算，重建新根仍要空间。
- [file-delta.py](file-delta.py) 对两版 Qt Declarative 和 marathon-shell 共 208 个变化文件分别比较 zstd -6 完整压缩和基于旧文件的差分，逐文件保留较小者。全文件压缩 38.84 MiB，正向 18.88 MiB、反向 18.65 MiB，双向 ZIP 含实验清单 37.64 MiB。正反向逐字节核验全部通过。样包 temp/ota-study/qt-shell-26122801-02.lab.zip 未签名，非 .m20，禁止上机。仅覆盖两包，其他 22 个变化包未包含。
- 正式路径优先研究对 APK 本体做差分，在非活动目录还原并校验原始 APK，再交给包管理器。旧 APK 未必在手机，不能由 installed 数据库还原原始包字节。缺少旧包时应支持完整的单包下载。文件还原实验不更新数据库、不跑触发器，不能直接当安装器。

## 测试边界

隔离导出上游快照后，carrier 测试 82 项通过、31 项跳过。补入临时 EROFS、verity 工具后，OTA 测试 52 项通过、2 项跳过、15 项失败或报错，层测试 5 项通过、6 项失败。日志有宿主 dump.erofs 1.7.1 不支持 --cat、systemd-sysupdate 找不到测试 transfer 等问题，不能宣称上游端到端通过。本地离线实验不依赖这些失败用例。

[delta-smoke.py](delta-smoke.py) 从旧版副本应用样包，再以还原出的新版文件为来源反向应用。两次都核对两包 /usr 的 2361 个路径及原数据库，QEMU 11.1.4 下 Qt Quick Controls 与真实桌面首帧均通过。仅离屏检查，环境限制见 [ATOMIC.md](ATOMIC.md)。复现时须提供独立核验过的样包摘要。摘要不能代替发布签名。

```sh
python3 -B research/meizu20-update/delta-smoke.py temp/ota-study/qt-slots \
  temp/ota-study/qt-shell-26122801-02.lab.zip \
  "${SAMPLE_SHA256:?请提供已核验的样包摘要}"
```
