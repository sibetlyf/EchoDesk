# EchoDesk 的 DSH 执行链

构建基于 [官方源码 a27af8b](https://github.com/deepseek-ai/deepseek-harness/tree/a27af8b2726eccfcbdbffc1c79b5100248bb81bc)。在仓库根目录运行 npm ci 和 ./packaging/dsh.ps1。脚本检查源码版本和工作树、Node Windows x64 版本及许可摘要。开发运行时位于 build/dsh，安装版位于 _internal/dsh。打包使用 esbuild 将 llm 的 attribution.ts 动态包版本读取改为编译时读取，避免运行时误读应用目录的 package.json。

## 运行顺序

1. 收到转写时 app.py 提交 live，engine.py 在归档后提交 post，工作台可以提交 manual。SQLite 保存目标、队列、来源版本和步骤。会中合并 180 毫秒，同一工作线程串行处理。深度任务有独立线程和进程。
2. dsh_host.mjs 按官方 packages/core/agent-loop/tests/loop.spec.ts 的生产插件加载顺序挂载 Cordis、LlmRuntime、SessionStore、持久会话数据服务、投影、系统提示、工具、NativeToolRegistry、AgentRegistry 和 AgentLoop。没有打包测试适配器。每个任务创建新会话，空闲后释放插件，进程最多复用 200 轮。
3. MeetingAdapter 通过标准输入输出请求下一步。harness.py 按权限构造候选集，模型规划只接收目标、标题、近期原话和各步骤命中数量。实时任务在本机选工具。只接受当前输入中的连续关键词。工具名和调用编号交给 AgentLoop。关键词留在 Python。NativeToolRegistry 调用注册工具后，桥接层再次核对工具名、来源和权限，完成后将结果数量送回会话。
4. 每次成功查询都先提交检查点。用户取消、内容变更、主动遗忘或停用权限时重新检查。引用在查看及保存前重新查询并比较摘要。跨会记忆来自标记原话和已确认记录，不把模型自述当作长期事实。
5. 桥接层首次等待最多 2 秒，后续每次读消息最多 1 秒，故障后 15 秒内使用本机循环。该时限仅针对子进程响应。模型与数据库各有自己的执行时间。模型服务故障时仍能由 DSH 调度本机策略。引擎故障时改由 Python 继续已提交任务。每步可见两种状态。

## 权限边界

计划阶段只注册 harness_tools.py 中获准的只读工具。调用使用官方 mcp-client 的 createMcpToolDefinition 和 CallToolResult 校验。父子进程通过本机管道传输 JSON-RPC，执行 initialize、notifications/initialized、tools/list 和 tools/call，控制消息另带 op 标记。该通道供内置工具使用，不提供外部网络入口。

执行阶段由桌面服务提出一个已授权的动作，独立会话仅注册这一个无参数工具。approve_task 与 add_event 重新计算原文摘要，使用 SQLite 写事务核对候选状态并防止重复写入。join_meeting 消费已授权日程并复查客户端。voice_reply 在播报前再次验证发言人与上下文。write_selection 写入前检查原焦点和选区。写通道不可用时拒绝执行，超时后检查实际状态，不自动重发。

录音、声纹向量、客户端控制、音频输出、剪贴板及通知保留在原应用服务中。日历、跨会任务与代答工具读取已关联的状态。共享文档沿用知识库权限。保存跟进笔记需要确认。没有加载通用命令行、任意插件、远程 MCP 或外发工具。

## 复现

使用项目的 Python 3.12 虚拟环境，在项目根目录运行以下命令。最后一项使用打包目录，可在安装前执行。

```powershell
.venv/Scripts/python.exe -X utf8 -m unittest test_harness
.venv/Scripts/python.exe -X utf8 tests/dsh_latency.py
.venv/Scripts/python.exe -X utf8 tests/dsh_providers.py dist/EchoDesk/EchoDesk.exe
```
