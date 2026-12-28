# 回声 EchoDesk

Windows x64 本地会议助手，独立 Git 仓库。基于第十版设计，应用窗口由 Edge 应用模式承载，托盘和本机服务由 Python 进程持有。默认仅在 127.0.0.1:18763 监听，浏览器接口校验 Host、Origin 及会话令牌。

- [使用与安装](UserGuide.md) · [验收记录](TESTS.md) · [来源与许可](THIRD_PARTY.md)
- [工作台](frontend/Desk.jsx) 管理混排、响应式网格、拖拽、尺寸、撤销与折叠。用户布局保存在 Edge 专属配置中。
- [生命周期](callwatch.py) 使用前后两次信号和单调时钟。自选程序按完整路径摘要触发。内置程序结合可见窗口、类名与 [UI Automation](packaging/CallProbe.cs) 控件。定时任务经 assistant_tools.tick → auto_join.start → native_meeting.start，先入库锁定本次调度。不会跳过登录、等候或密码步骤。
- [采集](app.py) 每个音轨独立采集，Silero VAD 切段，有草稿、最终转写、声纹识别与落盘。原始 WAV 和 SQLite 在用户数据目录。时间戳使用已采集帧数，掉线及手动暂停不计入音轨。
- [Agent](engine.py) 按会议提交任务，串行执行，校验转写快照和配置后写入。支持暂停、手动重新整理、已编辑笔记保护和历史引用。minutes.py 组织历史片段、表格和短内容回退。surfaces.py 与官方 @a2ui/web_core、@a2ui/react 以 1.0 Basic Catalog 处理会议画布，模型规划的树经过来源和结构校验后才交给前端。
- [语音输入](desktop_voice.py) 用 RegisterHotKey 注册快捷键。写回前核对前台窗口、焦点控件和进程，不自动发送。

## 在本机复现

使用 64 位 Python 3.12、Node/npm、Edge、.NET Framework 4.8 和 Ollama Windows CPU 运行时。在仓库根目录以 PowerShell 执行。生产运行时无需 Node。安装器不包含模型权重。默认在 %LOCALAPPDATA%\EchoDesk\models 管理模型，源码开发模式使用仓库内的 models 目录。可使用 ECHO_MODEL_DIR 指定测试目录。模型和构建产物未进 Git。可选模型包由 packaging/packs.py 从本机 models 目录生成，校验见 packaging/models.sha256 和 optional.json。音频测试依赖同级 meeting-ref/openasr/fixtures。

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements-lock.txt
npm ci
npm run build
./packaging/probe.ps1
.venv/Scripts/python.exe -X utf8 -m unittest -v test_meetings test_minutes test_quality test_lifecycle
./packaging/build.ps1
.venv/Scripts/python.exe -X utf8 packaging/pack.py
```

打包时 models 目录仅保留待分发模型。脚本复制本机 Ollama 可执行文件和 CPU 库。安装器 --verify-install 只在安装包旁新建独立目录、解包校验并在该目录内测试快捷方式，不注册到系统。实际安装入口为 release/EchoDesk-Setup-1.4.0-x64.exe。

## 扩展模块与测试

- briefcase.py 根据会议上下文筛选跟进事项、已加入知识库的笔记与会话输入预测。未共享的笔记排除在知识库外。素材链接使用已有笔记 ID。
- packs.py 单独管理按需下载和离线导入。cloud_audio.py 接受显式授权后的兼容音频接口。owned.py 使用 Windows Job Object 约束自行启动的推理服务。
- tests/cold.py 接受已安装 EchoDesk.exe 的绝对或相对路径，测试空目录首次启动、五个独立模型包、知识关联、问答与自定义模板。tests/desktop_flow.py 重放布局与业务交互，tests/downloads.py 向临时目录下载并校验语音模型。
- tests/probe.py、tests/chain.py 需要用 .NET Framework csc 把 tests/Fixture.cs 编译为 test-output/Fixture.exe。tests/loopback.py 使用相同源码编译为 EchoDeskFlowFixture.exe，要求空闲的非默认 Realtek 数字输出。它不会选择麦克风。
## 1.4.0 本机评估

会中定稿在同一 SQLite 事务调用 radar.py，持久化带引用的文档、日历和进度候选。copilot.py 独立处理提问、检索、过期和取消。personal_voice.py 仅从独立授权样本生成语音。review.py 从完整录音生成新的候选，engine.py 在复核结束后归档。office.py 负责内容级转换。

执行 python -m unittest test_followup test_sync test_product test_review test_meetings test_minutes test_quality test_lifecycle。tests/product_ui.py 和 tests/desktop_flow.py 可接收发布版主程序路径。tests/voice_local.py 使用 Windows 合成样本，不写到声卡。tests/latency.py 接收一段本地语音文件，比较两套分段策略。

长会议性能使用 tests/scale.py 复现。同步接口首次返回全量状态，此后携带同一会议的 cursor 作为 since 按变更拉取。passages.py 使用 SQLite FTS5 trigram 索引已共享的笔记，首次启动自动建索引。当前打包环境 SQLite 3.45.3 在长笔记替换时使用 FTS5 secure-delete 会导致索引完整性检查失败，所以索引使用标准删除标记，数据库保留 PRAGMA secure_delete=ON。取消共享会立即使笔记不可检索，不承诺抹除磁盘、WAL 或备份中的残留数据。


1.4.0 首次使用体验使用 tour.py 创建临时内存库，运行正式提取和纪要模块。followup.py 在 FTS5 中匹配先前的未完成任务，提供交接建议与发言时间线。tests/first_run.py 覆盖无模型引导、历史保护、A2UI 确认调整及跨会定位。宣传片视觉素材和制作流程见 [promo](promo/README.md)。可执行程序不含示例录音、影片或宣传配乐。
