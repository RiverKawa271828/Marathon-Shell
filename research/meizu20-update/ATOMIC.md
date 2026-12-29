# 魅族 20 原子更新实验 · 2026-12-29

实验对象为 26122801 与 26122802 的文件副本。只在宿主运行，不接手机、不操作分区、不安装启动服务。

## 原子性和回退是两件事

先将新系统装进独立目录 B，使用中的 A 保持不变。把“下次选择哪套系统”压缩成同一文件系统上一次状态文件替换，这一步提供原子可见性。增量包决定传多少文件，原子切换决定这些文件什么时候一起生效。断电耐久还依赖写入顺序、文件系统和存储设备。切换本身不检查新版本能否正常启动。

[slots.py](slots.py) 假设一个受信、独占的控制进程，状态在 A/B 之外。每轮启动先恢复再选择。写者用 flock 互斥，候选目录完成后用 sync -f 刷盘，再写同目录临时状态文件、fsync、os.replace、fsync 父目录。摘要覆盖内容、路径、权限、属主和链接目标，不包含扩展属性、ACL、硬链接拓扑。摘要只用于发现意外变化，不能替代签名信任链。状态丢失、损坏或已确认树摘要异常时停止，不猜测应启动哪一套。

| 持久状态 | 下次进入时的处理 |
|---|---|
| stable | 使用上次确认的系统 |
| building | 丢弃此次选择，使用旧系统，失败目录留到下次构建 |
| ready | 复核候选，先持久写入 trying 消耗一次尝试，再交给候选。损坏则选旧系统 |
| trying | 上次未确认，自动恢复旧系统。只有当前控制进程验证健康、再核对候选摘要后才能提交新的 stable |

更新进程退出不会自己唤醒恢复程序。实验用重新进入控制程序模拟重启，真实设备还需早期启动选择器和失联后的看门狗。选回旧系统不恢复共享数据，必须保证新旧版本能共读或有可逆迁移。两套目录共享同一物理盘，无法抵御文件系统整体损坏。

## 自动恢复验证

[recovery-test.py](recovery-test.py) 在独立用户命名空间运行。使用原签名工具箱样包、宿主 apk.static 和手装 r61 文件，在非活动目录执行 APK 事务。检查新版 31 个文件、831 包标识、world、共享测试文件和旧树摘要。没有运行维护脚本。原 wip 安装器的原地 pending 仍会阻止重试，不能把已部分改写的根直接认作健康的 A。

- 模拟半写数据库、APK 已返回但 world 未恢复、安装结束尚未公布、候选损坏、试启动中断、健康拒绝、候选准备好尚未启动、确认后退出。每次重新选择两轮，覆盖恢复幂等性。
- 另测并发写者、元数据替换失败、确认 B 后反向 APK 更新至 A、已确认树损坏。旧树不可信时停止，禁止自动选用未知版本。
- 使用子进程退出和故障注入，未模拟闪存掉电、真实 initramfs、硬件重启或整个手机的数据恢复。

## Qt 和桌面增量验证

[qt-trial.py](qt-trial.py) 从两版官方根导出的 /usr 取材，在 26122801 的独立副本中只替换 qt6-qtdeclarative 和 marathon-shell 的不同文件。两包 D 与 p 字段各自相同。Qt 6.12.1-r100 → r102，桌面 1.0.0-r612 同版本换构建。两包 /usr 共 2361 个路径，分别变化 169、39 个，目标文件总计 117457764 字节（约 112 MiB，未压缩）。另一个 /etc/fonts/conf.d/60-marathon-sail-sans.conf 两版均指向 /usr/share/fontconfig/conf.avail/60-marathon-sail-sans.conf。

这是运行时组合验证。保留旧 APK 数据库和版本号，故意不将此目录导出为可安装系统。未取得完整匹配的正反向 APK 组，不能证明 apk 求解、触发器、升级脚本或依赖闭包。整棵 /usr 的 debugfs 导出存在非零 UID/GID 映射告警，未验证真实设备的全部文件属性。副本未叠加手装工具箱。

### 模拟环境与失败记录

- 使用 Bubblewrap 隔离网络、进程、临时目录及设备，候选 /usr 只读。先让镜像里的 aarch64 qmlscene 加载 Qt Quick Controls 并执行定时器，再启动真实 marathon-shell-bin。每轮新建运行目录，在 60 秒内等待 frameSwapped 产生的 marathon-shell-ready，并检查进程再存活两秒。采用 offscreen 与软件渲染，模拟器不提供真实 GPU、触摸、基带、登录和系统总线。首帧不能代表这些功能通过。
- 宿主 QEMU 8.2.2 在增量与完整目标上均见过内部 SIGSEGV（addr=0x20）。basic 渲染循环、强制 QML 解释执行未稳定消除。无法仅凭此归因于版本混装，也未定位根因。改用本地 pmbootstrap 缓存中验签通过的静态 QEMU 11.1.4-r1，恢复默认 CPU 和 QML 执行设置，提供无外部服务激活的私有会话总线。只在 temp 内使用，未替换宿主 QEMU。
- 实验日志输出目录为 temp/ota-study/qt-slots/。first-failure.log 和 target-basic.log 为早期故障对照，baseline、trial、rollback、confirmed 分别记录初始、试启动、回退和再次试启动。目标对照用 --probe target。

### 最终结果

QEMU 11.1.4 下整轮退出码 0。旧版 A、增量 B、未确认后自动退回 A、重建并确认 B 四次均通过 Qt Quick Controls 和真实桌面首帧检查。日志首帧分别为 8754、9148、7697、7626 ms，仅用于识别启动阶段，不能作为手机性能数据。最后重新进入选择器仍选择 B。独立的完整新版 /usr 与增量 /usr 对照各额外重复两次，全部通过。日志仍有音频服务、dconf、字体配置和 DRM 设备缺失，未做应用功能验收。

## 与现有启动链衔接

两版启动文件差异见 [UPGRADE.md 第 8 节](UPGRADE.md)。目标 initramfs 的 init_2nd.sh 挂载根后直接 switch_root /sysroot。现有 marathon-boot-health.service 依赖 systemd-boot 的 LoaderBootCountPath，tryboot 两个服务受树莓派固件条件限制。它们不会自动选择这里的目录。无需把该机制依赖在 Mu 的 BootNext 上。

下一步先用独立虚拟机测试真实挂载与重启。优先保留原根作为救援入口，候选使用独立 /usr、匹配的 APK 数据库和配置，明确 /etc、/var、/home 以及各应用数据库的共享边界。必须在首次执行候选代码前消费试启动次数，候选挂死要有独立看门狗。确认需关联本次启动、版本、桌面持续存活、数据可读与核心服务。生产环境不能让不受信的用户进程单凭一个文件提交更新。还需验证可用空间、整树校验耗时、文件能力和安全标签、签名索引与独立救援。在此之前不改手机启动链。

## 复现

在仓库根运行。Qt 试验使用 Linux x86_64 上的 Bubblewrap、QEMU user、GNU coreutils。预留两份导出和两个临时目录的空间。仅首次创建夹具时执行导出，勿覆盖已存在的夹具。

```sh
lab=research/meizu20-update
old=temp/meizu20-duranium-20261228-9b49c07
new=temp/meizu20-duranium-20261228-67926d7
unshare -Ur python3 -B "$lab/recovery-test.py" "$new"/*.root.ext4 ../pmos_linux/pmos/.pmbootstrap/apk.static
q=temp/ota-study/qt-slots
mkdir -p -m700 "$q"
for side in A target; do
    img=$old
    if [ "$side" = target ]; then img=$new; fi
    if mkdir "$q/$side"; then
        unshare -Ur debugfs -R "rdump /usr $q/$side" "$img"/*.root.ext4 2>"$q/$side.log"
        ln -s usr/lib "$q/$side/lib"
    fi
done
pm=$(realpath ../pmos_linux/pmos/.pmbootstrap)
pkg=$pm/cache_apk_x86_64/qemu-aarch64-11.1.4-r1.5186f5a5.apk
"$pm/apk.static" --keys-dir "$pm/config_apk_keys" verify "$pkg" &&
    tar -xOzf "$pkg" usr/bin/qemu-aarch64 > "$q/qemu11" &&
    chmod 700 "$q/qemu11"
python3 -B "$lab/qt-trial.py" "$q" --probe target
python3 -B "$lab/qt-trial.py" "$q"
```
