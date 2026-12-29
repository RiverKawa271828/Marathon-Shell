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
