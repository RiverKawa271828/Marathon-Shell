# Nura → Marathon · 魅族 20 灯效交接（2026-12-27）

下一次工具箱升级可与 [GNSS](NURA-GNSS-20261227.md) 合并。Nura 用临时程序验过，手机仍装 r53，临时件已清。Marathon 尚未打包或上机。

## 取源码

Marathon 的 `packaging/packages/meizu20-tools/APKBUILD` 当前为 0.2.0-r53，钉 `c970c257`。同一工作区的 meizu20-tools 仓本地提交 `ee323f26e11b4330952be1de9442ea64bf08cffa` 已包含 GNSS 两笔及以下四笔。整包同步时一并按 GNSS 卡处理 ModemManager r6。等源码对远端构建可用后再更新提交钉、校验和及 pkgrel，保留 Marathon 的启动器补丁、QtQuick 前端和授权规则。只取灯效时可将以下四笔依次作为本地补丁，无需改内核或设备树。

| 提交 | 变化 |
| --- | --- |
| 2e0e306 | alternate 每相位 400 ms，flow 每格 3 帧 × 20 ms，保持 60 ms/格 |
| a59fd26 | 七项统一单调时钟绝对休眠，随机灯只等下一次变化，骰子中断后不再亮结果 |
| 8dbcff7 | breath 六灯同档，breath2 奇偶各三灯同档，淡出至 1 档再统一关闭 |
| ee323f2 | 更正常亮换算资料和注释，无运行时变化 |

## 验证与遗留

- 宿主按 Marathon APKBUILD 的 C 文件清单编译通过，启动器补丁通过 git apply --check。工具仓运行 `cc -Isrc tests/breath.c src/eff_breath*.c -o /tmp/test-breath && /tmp/test-breath`，已覆盖两个周期合计 252 个停止时点。
- Nura #200 临时 ARM64 程序各测约 2 秒。alternate 和 random 旧版各耗约 2 秒用户态 CPU 时间，优化后七项均显示 0.00 秒（精度 0.01 秒）。最后改过的两种呼吸各另测 6 秒，退出含 320/240 ms 淡出，驱动恢复，两路亮度为 0。
- Marathon 整包上机后用工具箱依次预览七项，核对流光方向、交替节奏、随机错峰、追逐对径、骰子中断和呼吸组内同步。确认退出后手电筒可用。沿用 ringlight-live 的驱动卸载与恢复流程，避免并发访问。
- 用户认可组内一致性。保留的 1–7 档仍有台阶感，峰值刺眼。降到 5 档后台阶更明显，已撤回。不要恢复组内错档或重试已判闪烁的 125/400 Hz 软件 PWM。
- 详见工具仓 `docs/led-ring-guide.md` §3。Flyme 模块常亮请求步进约 4.2 mA，17.58 mA 属于第三路闪光换算，单珠电流未经仪器测量。现有灯效直接写相邻码。未确认更细量程或硬件 PWM，保持原限幅，不翻转共用 EN。
