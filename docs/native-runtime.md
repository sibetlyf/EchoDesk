# EchoDesk 1.25 的进程边界与回退

## 从设备到逐字稿

WinForms 和 WebView2 继续使用原有窗口及快捷键。React 通过同一套本机接口订阅状态。状态字段 nativeRuntime 只表示已加载 ABI 1，不保证某条设备流使用了原生采集。

- app.Capture 每轨分配一个读取线程。默认设备通过 default_audio.Follow 在这个线程初始化 COM、打开 Rust WASAPI、获取完整 100 ms 音频帧、释放句柄和反初始化 COM。切换时检查设备 ID，刷新旧的 VAD。无设备、格式协商失败或读失败时回退到原兼容实现。手选设备沿用 PyAudioWPatch，按需初始化。
- native/src/capture.rs 请求 48 kHz float 共享模式。系统轨使用回放标志。每次调用归还所有 WASAPI 缓冲区，跨块尾帧保留在当前设备内。音频静默时补零，避免阻塞退出。多声道混音跳过零能量声道，在反相抵消时保留最强声道。SoXR 负责 16 kHz 重采样。
- Python 先写入音轨，再投递识别。native/src/dispatch.rs 仅保存作业编号，最多 150 份最终句与每轨一份可替换草稿。Python 持有数组，最终句 FIFO 优先，草稿轮转。条件变量唤醒等待中的工作线程。代次、暂停与停止状态校验发生在发布前。无法中断已在运行的模型推理。
- native/src/service.rs 管理日程计时和唤醒。没有近期事件时最多休眠四秒，数据库事务提交后可提前唤醒。Python 在原工作线程回调内检查日程、执行入会规则。会议检测、托盘、DSH 工具权限、模型推理、归档及对话保持原有实现。
- 设置 ECHODESK_NATIVE=0 后重启，恢复 Python 队列、原采集和固定轮询。切换不改变库表、声纹、原始音轨或现有设置。

## 构建和回归

使用 Windows x64 MSVC、Windows SDK 和 Rust stable。锁定的依赖见 native/Cargo.lock。DLL 要与 native_core.py 的 ABI 匹配。运行时无需 Cargo 或 Rust 编译器。新增的 TSX 页面使用 npm run check 检查，遗留 JSX 和 main.js 按模块迁移。

1. 运行 cargo test --manifest-path native/Cargo.toml --release --locked，然后 cargo build --manifest-path native/Cargo.toml --release --locked。
2. 运行 python -m unittest discover 和 python tests/dispatch_latency.py。tests/native_smoke.py 会读十秒当前系统回放，仅读取帧数，不保存音频。tests/long_fetch.py 从公开数据集准备材料，依赖可用的临时空间。
3. 分别在 ECHODESK_NATIVE=0 与 1 下运行 tests/native_bench.py 和 tests/meeting_live.py 1 --from-long。前者重放两场完整录音，后者截取各 45 秒作为两条同时输入的轨道。二者均不会打开实际麦克风。不要将回放结果当作硬件测量。
4. 使用 packaging/pack.py 生成包。需要签名时在运行 tests/installer.py 前执行 packaging/sign.ps1 -Thumbprint <个人代码签名证书指纹>。自签名需要显式添加 -AllowSelfSigned，发布前单独校验签名、摘要和信任状态。不可提交私钥。
