# 魅族 20 的 Pilot CPU 优化

基线为 Marathon 上游 `f9ebc3be4`。这是可独立移除的下游改动。模型、嵌入服务、应用和用户数据格式沿用上游。没有启用 GPU 或 NPU。

## 运行与回退

- 通用的 `marathon-llm-runtime` 保留 ARMv8.2-A、DotProd 和 FP16。子包 `marathon-llm-runtime-meizu20` 仅在同版本运行时与 `device-meizu-meizu20-marathon` 共存时自动安装。它包含单独编译的 I8MM 程序。
- 仅当设备树含有完整的 `meizu,meizu-20` 且选择了 Pilot 专用模型时，启动器才应用魅族策略。SM8550 实测容量为 222×3、657×4、1024×1。上游以最大值的 75% 计算快核数，只计入一颗，最终使用两个线程。至少有四个可用 CPU 时将生成和批处理均设为四线程，不绑核。
- 缺少 I8MM 指令或子包时继续使用通用程序。要连同线程策略一起停用，在手机普通用户下执行 `touch ~/.local/share/marathon-llm/stock-runtime`。删除这个空文件即可恢复。等待聊天服务空闲退出后再提问，已有会话无需中断。不要用 `legacy` 做对照，它还会切换模型。
- 用 `systemctl --user show marathon-llm-chat -p MainPID --value` 取得运行中的 PID，在 `/proc/<PID>/cmdline` 检查程序名和两个线程参数。切换运行时会重新预热提示词缓存，模型文件仍留在原处。

## 上游接管条件

1. 上游线程选择能在 SM8550 上识别中间性能簇时，用同一 GGUF、相同采样设置和未命中的提示词复测。短问答、长提示词、发热和前台流畅度满足要求后移除 `chat_args` 的线程覆盖。
2. 上游发布按 CPU 能力分派的 I8MM 内核或经实测更合适的后端时，先确认通用包能在魅族 20 使用该路径。随后删除专用子包、第二次构建和启动器分支，恢复上游打包方式，检查升级后无遗留子包或失效的程序引用。
3. 最后一项覆盖移除时一并清理 `stock-runtime` 判断和专用测试。每次改动递增相应包的 pkgrel 并更新 run 的 SHA-512。用 `sh tests/packaging/test-meizu-pilot.sh` 做无编译检查，发布前通过 Image 的 meizu-meizu20 构建和保数据升级验证。

## 2026-12-30 真机基线

[Image 52585317182](https://github.com/RiverKawa271828/Marathon-Shell/actions/runs/52585317182) 的 base 和 llm-runtime 已通过。启动器与源码匹配，0.8.0-r3 子包的安装条件含同版本运行时和魅族设备包，程序反汇编含 436 条 SMMLA。手机临时目录运行，未安装或改动系统。原版对照为 0.8.0-r2。

魅族 20、LFM2.5-1.2B-Instruct-QAD-Q4_0、独立进程、温度参数 0、流式输出 96 token。每组先问行星介绍（31 token），再分析 24 天气象记录（469 token），均无提示词缓存命中。轮换顺序测三轮，以下为长提示词各列中位数。首字从请求发出到首段非空内容，未计进程启动和 Pilot 应用的工具选择。

| 模式 | 读入 token/s | 生成 token/s | 首字 | 总时间 |
| --- | ---: | ---: | ---: | ---: |
| 原版 2 线程 | 106.40 | 33.94 | 4.42 s | 7.21 s |
| 原版 4 线程 | 168.25 | 44.54 | 2.81 s | 4.97 s |
| I8MM 4 线程 | 199.43 | 43.06 | 2.36 s | 4.54 s |

I8MM 的收益集中在读入阶段。短提示词总时间中位数由 3.22 s 降至 2.49 s。USB 充电时 CPU 热区瞬时读数最高 95.1 °C，不能据此推断持续负载能效。仍需验证整机自动安装、长时间温控与前台流畅度。

## 2026-12-30 Adreno 和 Hexagon 探测

这组对照使用手机自带 Alpine llama-server 1.2.0-r0 和同一个 LFM2.5 GGUF。没有改动 Pilot 的默认后端。临时加载经 Alpine 签名校验的 mesa-vulkan-freedreno 26.3.3-r1 与 libdisplay-info 0.4.0-r0，限定 VK_DRIVER_FILES。日志确认 Turnip Adreno 740 接收了 17/17 层，模型缓冲区 661.25 MiB。

下表为同一服务程序的单次请求，4 线程、单槽、8192 上下文、Flash Attention 开启、batch 512、ubatch 128、无缓存命中、生成 96 token。不含启动时间。与前一节的 Pilot 专版不是同一程序。

| 输入 | 后端 | 读入 token/s | 生成 token/s | 首字 | 总时间 |
| --- | --- | ---: | ---: | ---: | ---: |
| 31 token | CPU | 134.77 | 46.05 | 0.24 s | 2.30 s |
| 31 token | Vulkan | 62.33 | 19.74 | 0.50 s | 5.32 s |
| 2269 token | CPU | 157.30 | 32.51 | 14.43 s | 17.36 s |
| 2269 token | Vulkan | 327.01 | 18.85 | 6.96 s | 12.00 s |

关闭 Flash Attention、默认 ubatch 时，2269 token 请求触发 Mesa workgroup barrier 错误且没有返回正文。改动两个参数后成功，未隔离单一原因。另一轮卸载 8 层的 469 token 输入仅生成 8.66 token/s。短问答和缓存命中后的生成优先保留 CPU。GPU 仍需验证长上下文稳定性、前台帧时间和能耗。

CDSP 的 FASTRPC_IOCTL_GET_DSP_INFO 返回架构 0x01008c73（V73）、4 路 128 B HVX、8 MiB VTCM 和 unsigned PD 支持。以 fastrpc 服务账号在私有挂载命名空间中映射 /mnt/dsp/cdsp，Alpine FastRPC 1.0.10 的 v68 calculator 样例在域 3 返回 0 至 99 的和 4950、最大值 99。此项仅验证 CDSP 计算。

上游 llama.cpp b13805 Linux Snapdragon 包含 V73 skeleton。主机端使用 glibc 且未导出动态插件入口。临时兼容实验在枚举阶段出现 SIGSEGV，未测出 NPU 推理速度。后续应在云端为 musl 构建匹配版本的 ggml-hexagon 主机库，保留服务账号隔离，先验证 V73 算子正确性。不要将测试适配库打入镜像。
