# 回声 EchoDesk

**Windows x64 · 1.28.0 本机评估版**　[操作手册](UserGuide.md) · [版本说明](RELEASE.md) · [验收记录](TESTS.md) · [第三方许可](THIRD_PARTY.md)

- 1.28.0 新增完整逐字稿导出、长会议分段复核与全场定稿，支持旧会议重新整理。
- 1.27.0 新增极简模式、会议 Agent 独立页面和紧凑归档列表。
- 1.26.0 支持云模型多轮整理、复核引用、跨句提取时间和到点提醒。历史、记忆和知识库片段的外发开关在自主 Agent 设置中。
- 会议纪要支持书面化要点和行动项、口语提醒时间与会议号提取。打开旧会议，点击「重新整理」即可按新版规则生成。
- Windows x64 首批 Rust 迁移。默认麦克风与系统回放走 WASAPI，设备或格式不支持时退回兼容采集。手选设备继续用原路径。实时转写优先提交最终句，按音轨替换临时字幕。日程计时器按需唤醒。
- 新手引导、导航、会议库、用途选择、录音浮条和实时字幕接入 React 与 TypeScript 严格检查。其余页面分期迁移，继续保留 DSH、Python 推理服务与 WebView2。
- 两场真实会议重放共约 61 分钟。变更前后字错数一致，单块处理和排队更快。未证明文字准确率提升。
- 安装包采用 EchoDesk 自签名，Windows 默认不信任。证书指纹为 E6D4DE059F165B200A68F2141F0E40127AE9EF2F，未加时间戳。

- 首页可导入同起点的 2 至 8 份独立人声录音，本机按轨检测发言并合并时间线。两场 AliMeeting 四人会议共 60 分 42 秒，独立近讲逐人计分字错率 12.33%，远场单声道按时间计分仍约 33%。输入与计分方式不同，普通系统回放不等于独立近讲。
- 设置按会议、听写、视频和笔记引导配置。百炼文件复核可选 Paraformer v2 或 Fun-ASR。DSH 可对照本场有效可读稿和原话。
- NoteGen 官方图表扩展支持隔离渲染，实测 Markmap。未覆盖任意第三方原生扩展及全部第 30 版页面。
- 桌面版共享 Node 运行时，音频转换改用 SoXR。识别模型按需另装。

- 会后非流式复核支持在较长上下文中寻找低能量切分位置，保留说话人变化边界。可另生成中文可读稿，支持本地 CT-Transformer 标点和受约束的模型校对。原始逐字稿、任务依据不被校对结果覆盖。
- 任务跟进能识别同一发言人短暂停顿后单独给出的进度，遇到换人、含糊或多个候选时保留核对。
- 移植第 30 版深色配色、部分动效及最近记录筛选，增加混合记录与会外速记。全页面仍未逐项还原。
- 接入 NoteGen 官方签名市场。已验证写作统计和主题包，其他宿主 API 尚未全部适配。测试范围和已知限制见 TESTS.md。

### 历史功能

- 高级画布支持自由绘制、框选、连线、编组、对齐、来源跳转、追加笔记、收件箱待办、JSON 和 SVG 文件。多窗口保存时检查版本，本机备份恢复时重新关联来源。
- NoteGen 插件支持本地 v1 只读编辑器包、独立授权、布尔偏好、停用和卸载。QuickJS 隔离运行。仅开放验证通过的市场包，不支持任意宿主 API 和写入类插件。
- 笔记与知识入口合并，增加最近笔记和工具快捷入口。DSH 对画布与导图问题检索已共享文稿。云端文件转写复用本机词典纠错，跳过无需声纹的音频读取。
- 两场公开四人会议完整测试见 TESTS.md。远场重叠语音仍有较多误识，重要人名、决议与待办请回听核对。
- 第 30 版会议审核页接入真实记录。支持撤销未被人工修改的确认，按当前策略重新审核、跨会议取消记忆、查看任务与日程、术语和执行历史。
- 会中导入短音频，转写后核对说话人与内容，再加入会议。使用当前会议语音配置，云端可能产生费用。
- 会议和视频共用章节分析，点击生成后按来源校验编号。支持本机模型、云端模型和本地摘录。视频导图可放大和批量折叠，笔记画布支持自动适配和原始大小。
- 这是 Windows 本机评估版，模型权重按需安装。第三方云服务与全部原型交互仍需要逐项验收。

- DSH 会中按新增发言分配最多三个只读工具，整理前按数据可用性召回历史、已确认记忆、知识笔记与此前选择的发言。会中不等待云端规划。
- 设置增加仅建议、任务确认和进度策略。自动确认可撤销，人工编辑优先。支持拆分枚举提醒。
- 云端语音检测区分连接与实际转写，可选短 WAV，修改参数后旧结果失效。
- 安装包包含内置 VAD 和 DSH 运行时。识别、声纹及语言模型按需安装。云端服务需要用户自己的账号。此版为本机评估版，未覆盖第 30 版全部原型功能。

[DSH 插件、提示词和工具边界](docs/harness30.md)

**1.19 共享笔记工作区**　私人笔记 → 收件箱，勾选记录后跨来源整理。会议纪要、视频摘录和智能画布的输出都沿用同一本笔记库。加入知识库后，会议助手可检索当前版本。Git 同步另行勾选，默认关闭。直接复用 NoteGen 的检索、统计和引用等模块。分发前请核对 GPLv3 及对应源码要求。

**1.18 新增**　支持 B 站分 P、独立平台窗口、抖音与小红书公开作品、完整中文音轨转写、三类导图和时间戳回链。部分分享链接及临时流不可用，详见版本说明。

**试试视频笔记**　从左栏打开示例，点击紫色时间码核对画面，勾选字幕后保存到私人笔记。可导入公开视频字幕、字幕文件或本地音视频。[研究与交互说明](docs/video-research.md)

回声把会议里的发言、文档和后续安排放在同一个工作台。你可以在会中定位旧文档，听完一句话就核对新的日程和待办，散会后用完整录音复核发言人，再把有原文依据的进度带入下一场会议。

[![播放 EchoDesk 宣传片，40 秒](promo/EchoDesk-Poster.jpg)](promo/EchoDesk-Promo.mp4)

[▶ 观看宣传片 · 40 秒](promo/EchoDesk-Promo.mp4)　·　[查看首次体验](docs/welcome14.png)

## 1.16.0 会议重点与分组声纹

每场会议默认突出最多 5 条待办、3 条风险与未决、3 条决议和 3 条关键信息。工作台默认最多展示 15 条，点击“展开其余”查看全部。相同负责人、动作和对象的重复草稿会合并，明确补充的期限带有原话链接。负责人转交、含糊的任务关联仍待核对。已解决的同名风险退出重点，人工确认的记录保留。默认进度摘要优先使用最新发言，常见预算和库存等数值按发言时间更新重点。不同任务不会因为超出摘要上限而被删除。

会后点击“声纹识别与保存”或“全轨复核与认人” → “按说话人提取声纹”。选择音轨和说话人编号，试听后勾选同一人的清晰片段，填写姓名，确认授权并加入声纹库。每次在本机从所选片段中保存一份代表声纹。重新复核以按新声纹匹配姓名。

## 1.15.1 退出即停与声纹管理

会议助手检测到关联客户端退出或会中窗口关闭时，先暂停采集，连续两次确认后结束。即使进程留在托盘，也不必等待网络重连超时。明确的断网重连沿用当前记录。正常结束后按设置执行全轨复核，同号重新入会新建独立记录，原录音和笔记保留。

“语音与声纹”页首可直接录制、上传和比对。会议页点击“声纹识别与保存”，选择“从本场发言保存”，找到单人发言并回放，点击“提取并保存声纹”。保存后可立即重识别本场。缺少组件时可跳到本地模型库。

## 1.15.0 双轨实时语音和会后文件复核

麦克风和系统声各自维持实时转写连接。会中显示分轨连接状态，断线时保留录音，未确认区间尝试用已安装的本地模型补转，随后重连。暂停和切换设备会分开处理。使用前请安装本地模型以便离线接替。

设置 → 语音转写可分别选择阿里百炼、火山标准版或 Agent Plan 的 WSS 识别与合成。全局听写和会后上传完整录音分别开启。语音合成按请求连接，代答先完整回听校验，失败时 Windows 通用声音只供试听。

百炼已用公开中文多人会议样本实测。火山验证了本地协议与配置流程，尚未实测付费服务。重叠发言仍可能漏字或被归到主讲人，使用前请核对姓名、日期和责任人。

[查看公开录音的字错率、延迟和声纹局限](docs/meeting-benchmark.md)

## 1.14.0 会议退出与中文远场转写

会议结束时若客户端仍在运行，回声会在失去会中信号后暂停采集。确认返回带有快速会议和加入按钮的首页约 3 秒，或只剩普通窗口、后台进程约 10 秒，自动结束关联录音。明确重连、等候或进程消失时保留原重连宽限期。识别到活动会议后，直接录音在仅有一个明确的内置客户端通话时也会关联。自定义应用按可见窗口触发，不能判断任意窗口内的通话。

设置 → 语音转写 → 远场弱音增强。默认关闭，适合低音量漏字的中文会议。使用本地 SenseVoice 或 Paraformer，下一次录音、导入、补转和本地全轨复核生效。识别副本按音量调节，最多放大 12 倍，保存的录音不变。清晰近讲、噪声大或误识别增加时请关闭。

[真实中文多人会议对比、源码分析和复测步骤](docs/meeting-benchmark.md)

## 1.13.1 录音质量

会中页面分轨显示近两秒的平均电平和可能的削波。讲话时持续低于 −45 dBFS，先检查是否选错设备、麦克风距离及输入音量。静音时读数低属正常。持续出现削波提示时降低对应音量。电平只用于排查，不能判断噪声强度或转写准确率。

修正双声道反相抵消、空声道压低音量的问题。本地断句面对弱音开头，最多补回 800 毫秒原声，不跨越上一段。已丢失的原始声音无法从静音文件恢复。

## 1.13.0 会议录音和云端语音

内置 Silero VAD，无需另行下载。检测到稳定通话时，主窗口右上角弹出会议提示。没有转写模型或转写服务失败时，可先录音。结束后在“设置 → 语音转写”启用云端识别或安装本地模型，返回会议点击“继续转写”。

会议 ASR 支持百炼 Paraformer WSS 和 OpenAI 兼容接口。代答 TTS 可独立选择百炼 CosyVoice WSS、OpenAI 兼容 WAV 接口或本地拟声。云端音色不需要本人样本。合成发送回复文本，使用云端回听还会发送合成音频。回听未逐字匹配时仅可试听。声纹在本机处理。

## 1.12.2 下载源

在设置 → 本地模型库选择 SenseVoice 下载源。自动模式先用两个魔搭仓库，再尝试 HF Mirror 和原站。可以锁定魔搭或 Hugging Face 系列。此设置只控制 SenseVoice 权重和词表。断句、声纹、其他 ASR 和 Ollama 使用各自来源。详见 [下载实现](docs/downloads.md)。

## 1.12.1 修复

语言模型按保存的服务和密钥使用。测试、保存或修改其他设置时不再要求勾选远程文本授权。会议音频上传和拟声播报仍有独立开关。基础语音包和声纹包下载失败后可再次点击下载，程序会复用已校验的文件，并尝试从中断位置续传。分割压缩包单独重试。

## 1.12 使用入口

![语音输入和声纹库](docs/voice23.png)

- 语音与声纹 → 试用听写，预览后保存私人笔记。全局快捷键在自动化设置里开启，听写、提问和改写分别使用 Ctrl + Alt + 空格、Q 和 E。
- 会议库 → 卡片右下角删除。录制、转写和处理中不提供删除。会移除关联转写、录音和任务，已独立保存的笔记保留。
- 自主任务 → 核对原话并逐项确认待办或日程。采用 [DSH 官方 MCP 适配器](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/packages/mcp/mcp-client/src/tools.ts) 和本机受限通道。写入失败不自动重试。
- 模型设置 → 探测可用模型。支持 [火山 Agent Plan](https://console.volcengine.com/ark/region%3Acn-beijing/docs/agent-plan-personal-other-tools) 专属 OpenAI Chat 预设及 [百炼 WSS 语音识别](https://help.aliyun.com/en/model-studio/websocket-for-paraformer-real-time-service)。探测目录不代表能推理，仍应测试连接。
- 本地语音与声纹下载先尝试魔搭、HF Mirror、jsDelivr 或 GitHub 下载镜像，失败回退原站，按原清单校验。镜像仅下载公开模型。Ollama 仍由其自身拉取，离线包入口保留。

## 自主任务与桌面应用

[DSH 组件、运行边界与复现步骤](docs/DSH.md)

从会议标题旁进入“自主任务”。会中在本机优先查询任务、记忆与进度，会后和手动任务可由语言模型逐步选择工具。查看来源后可保存独立跟进笔记，原纪要不受影响。窗口支持任务栏、置顶小窗、关闭到托盘和再次唤起。系统需有 WebView2 Runtime。

- [官方 DSH AgentLoop](dsh_host.mjs) 驱动工具循环，[本机服务](harness.py) 管理权限与模型，按步骤在 SQLite 留下检查点。会中合并密集事件，深度任务单独排队。取消、关闭权限或修改原话后检查待执行结果。流程限制为每次最多 8 个只读工具步骤，其中最多 5 轮模型规划。
- [会议工具](harness_tools.py) 检索原话、日程、任务、进度、未决项、长期记忆、历史会议和共享文档，并核对发言人、入会安排、跨会变更与提问处理状态。用户“记住”的原话与已确认事项按来源召回。工具选择支持 OpenAI Chat / Responses 和 Anthropic Messages 的原生调用。模型看不到工具返回的历史正文，只收到命中数量。
- [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness/tree/a27af8b2726eccfcbdbffc1c79b5100248bb81bc) 的 matchScore 移植到 Python，随应用内置 AgentLoop、会话、模型适配与原生工具注册插件。实时和深度任务使用两个独立进程，异常后从最近检查点本机续跑。仅启用会议工具，不加载第三方 MCP 进程，不允许模型直接发送、发言或替用户承诺。
- 设备默认跟随 Windows，录音确认时折叠手动选项。已授权的旧规则仍沿用原设备，需要跟随系统时在规则里改选。

## 云端语义与离线兜底

在“设置 → 语言模型”中选择服务，填写账户可用的模型 ID 和密钥。官方协议可查 [百炼](https://help.aliyun.com/zh/model-studio/compatibility-of-openai-with-dashscope)、[火山方舟](https://docs.volcengine.com/docs/ark/chat-api?lang=en)、[DeepSeek](https://api-docs.deepseek.com/)、[OpenAI Responses](https://developers.openai.com/api/reference/resources/responses/methods/create) 和 [Anthropic Messages](https://docs.anthropic.com/en/api/messages)。自定义服务支持 OpenAI Chat Completions、Responses 或 Anthropic Messages 的非流式文本请求。模型列表支持主动探测或手动填写，服务商特有的签名、查询参数和自定义请求头需通过兼容网关处理。

勾选远程授权后先测试连接，再保存。另行勾选 Agent 语义补充后，新增转写会按批发送给所选模型。会议问答、纪要重点排序、选区改写、听写润色和智能画布共用语言模型设置。已安装 Qwen 时，云端连接失败会尝试本机推理。模型都不可用时保留本地规则和原话。声纹匹配、入会操作、代答授权和日程写入校验仍在本机执行。音频上传单独配置。

## 本地开发版

本机开发环境已就绪时，双击 EchoDesk-Dev.cmd 从工作树运行 desktop.py。无需安装或注册。默认读取当前用户的会议资料，本地开发模型使用仓库 models 目录。前端源码更新后需重新构建静态文件。测试安装使用独立数据目录，结束后卸载测试程序。

## 安装到其他磁盘

使用 Inno Setup 7 中文向导。从旧安装器迁移时，先卸载 1.9.1 及以前的版本。首次安装点“浏览…”或手动输入新路径。更新和修复自动沿用注册的程序目录。换盘请退出托盘，卸载后重新安装。用户资料和模型保留在原位置。

## 从这里开始

| 你要做的事 | 在哪里操作 |
| --- | --- |
| 首次安装或从旧版迁移 | 运行交付目录中的 `EchoDesk-Setup-1.28.0-x64.exe`。1.9.2 可原目录更新。更早版本请先卸载，资料和模型保留。 |
| 快速了解产品 | 首页 → 新手体验。使用模拟数据，支持跳过和重放，无需录音设备。 |
| 本地记录多人会议 | 设置 → 本地模型库，先装 speech 和 people。到“语音转写”核对两个音轨、多人分离和会后复核。 |
| 预约和检测 | 首页 → 加入会议或检测会议。自动加入与自动录音分别设置。第三方客户端仍需登录。 |
| 启用 AI | 设置 → 本地模型库，导入并选用 Qwen，或配置自己的模型接口。启用远程模型将向该服务发送相关内容。 |
| 会后追踪 | 工作台 → 任务轨迹。根据发言原文核对负责人、截止日和进度。 |

## 自定义纪要和跨会议跟进

打开“设置 → 自动化与快捷键”，选择“填入项目跟进模板”，再点“用示例会议预览”。示例在独立内存库中运行，关闭预览后可以调整列名和顺序。保存设置后，实际会议使用同一套表格生成逻辑。

![模拟会议中的项目进度、行动项和历史依据](docs/template18.png)

同一任务在交接前由陈可汇报 70%，交接后由周宁汇报 90%。项目进度表按发言时间分别显示两条记录，行动项表保留最新的确认结果。历史资料单列，避免混入本场决议。详见[操作手册](UserGuide.md)。

## 从预约接续到会中

预约到点后，回声会核对客户端的入会界面。等候主持人放行时可以回到原会议写笔记。提前打开同一邀请后再到预约时间，不会重复提交。选择“检测会议 → 开始记录”时，如果同一平台有多场近期准备中的会议，会列出标题和时间供你选择。

录音和自动加入分开授权。手动开始录音后，客户端稍晚才显示会中控件时，也可以接上断线保护。通信中断时，查看倒计时和录音条，恢复后沿用原逐字稿。仅手动录音、尚未确认客户端会中信号时，请自行控制暂停和结束。

![等待原会议恢复时，录音条与会议页面同步显示暂停状态](docs/reconnect17.png)

## 会中问答与代答

在会议的逐字稿页，助手会根据对方的发言和手动补录的提问，主动显示一条可收起的建议。问到进度时可以查看跨会议任务轨迹。遇到日期冲突时并排展示两段依据，方便先确认、再回复。

![日期冲突的两条原话](docs/conflict15.png)

如需自动代答，请单独授权本人声音并逐字试听。可以限定已登记的提问人。声音或原文有变化、当事人撤销或引用产生冲突时，助手停止此次代答。手动输入的问题只能生成建议。

## 用会议纪要交付进度表

在“私人笔记 → 导入文档”打开 Excel，按姓名查找任务并核对公式提示。保存后可继续编辑或选择导出全文。保持“二级标题 + 表格”结构即可按工作表导出。Word 保留标题层级，PowerPoint 生成可编辑表格并为长表续页。

![查找负责人和核对进度](docs/office16.png)

## 其他常用功能

- 历史发言使用 SQLite FTS5 索引，长主题可以跨越原来的 800 条范围。检索按完整主题和时间筛选，短主题限本场近期发言。
- 第一段临时字幕按人声起点触发。入会填号后尽快复查，已提交的请求只读取状态，客户端无响应时交由用户核对。

- 安装程序可以更新或修复旧版本，先校验文件再切换目录。异常中断后重开安装包尝试恢复。
- 首页直接提供可检索的操作手册。交付目录中的 `UserGuide.html` 含内嵌截图，断网也可独立打开。
- 本地 Qwen 可根据会议内容生成分组、页签和可填写的核对清单。会中追加发言不会让已显示的原话失去收藏和笔记功能。重复保存同一张表单会更新原笔记。
- 附带 [40 秒宣传片制作说明](promo/README.md)。成片和离线模型在程序之外单独交付。

## 使用边界

1.28.0 发布安装包使用 EchoDesk 自签名证书，Windows 默认不信任此发布者。证书指纹为 E6D4DE059F165B200A68F2141F0E40127AE9EF2F。仅安装程序外层签名，未加时间戳。语音识别和声纹存在误判，录制和登记需征得相应人员同意。本人拟声仅面向已授权样本。语音代答须事先试听并逐字批准，限本场一次。真实多人会议、第三方账号入会、云端付费服务与实际对端收听未纳入本轮验证。Office 以内容转换为主，A2UI 仅渲染接入的组件。

## 获取 Git 仓库与源码

私有仓库位于 [sibetlyf/EchoDesk](https://github.com/sibetlyf/EchoDesk)。使用有访问权限的 GitHub 账号登录后即可克隆。

```powershell
git clone https://github.com/sibetlyf/EchoDesk.git
Set-Location EchoDesk
git log --oneline -5
```

本项目的 Git 根目录是 EchoDesk 自身。Windows 默认隐藏 .git 目录。进入源码工作区后可运行 `git rev-parse --show-toplevel` 查看实际路径，运行 `git log --oneline` 核对提交记录。单独分发的安装包不含 Git 数据。

- 仅查看源码时，解压 `EchoDesk-1.28.0-Source.zip`。
- 需要提交历史时，在仓库包所在的目录打开 PowerShell，选择一个尚不存在的目标目录执行以下命令。bundle 克隆的 origin 指向本地文件，不会创建 GitHub 仓库。

```powershell
git clone .\EchoDesk-1.28.0.bundle .\EchoDesk-source
git -C .\EchoDesk-source status
git -C .\EchoDesk-source log --oneline -5
```

## 技术结构

Windows x64 本地会议助手，独立 Git 仓库。基于第十版设计，独立 WinForms 窗口内嵌 Microsoft WebView2，主窗口不再启动浏览器，托盘和本机服务由 Python 进程持有。默认仅在 127.0.0.1:18763 监听，浏览器接口校验 Host、Origin 及会话令牌。

- [模型规划](canvas_plan.py) 约束内置小模型的 JSON 输出。画布表单校验原话、字段类型与笔记版本，并在单一事务内保存。
- [工作台](frontend/Desk.jsx) 管理混排、响应式网格、拖拽、尺寸、撤销与折叠。用户布局保存在 Edge 专属配置中。
- [生命周期](callwatch.py) 使用前后两次信号和单调时钟。自选程序按完整路径摘要触发。内置程序结合可见窗口、类名与 [UI Automation](packaging/CallProbe.cs) 控件。定时任务经 assistant_tools.tick → auto_join.start → native_meeting.start，先入库锁定本次调度。不会跳过登录、等候或密码步骤。
- [采集](app.py) 每个音轨独立采集，Silero VAD 切段，有草稿、最终转写、声纹识别与落盘。原始 WAV 和 SQLite 在用户数据目录。时间戳使用已采集帧数，掉线及手动暂停不计入音轨。
- [Agent](engine.py) 按会议提交任务，串行执行，校验转写快照和配置后写入。支持暂停、手动重新整理、已编辑笔记保护和历史引用。minutes.py 组织历史片段、表格和短内容回退。surfaces.py 与官方 @a2ui/web_core、@a2ui/react 以 1.0 Basic Catalog 处理会议画布，模型规划的树经过来源和结构校验后才交给前端。
- [语音输入](desktop_voice.py) 用 RegisterHotKey 注册快捷键。写回前核对前台窗口、焦点控件和进程，不自动发送。

## 在本机复现

使用 64 位 Python 3.12、Node/npm、Edge、.NET Framework 4.8 和 Ollama Windows CPU 运行时。在仓库根目录以 PowerShell 执行。安装包内置 Node。开发构建需 Node 24.19.0 Windows x64 和 Git，首次运行 dsh.ps1 会拉取上述固定提交。安装器不包含模型权重。默认在 %LOCALAPPDATA%\EchoDesk\models 管理模型，源码开发模式使用仓库内的 models 目录。可使用 ECHO_MODEL_DIR 指定测试目录。模型和构建产物未进 Git。可选模型包由 packaging/packs.py 从本机 models 目录生成，校验见 packaging/models.sha256 和 optional.json。音频测试依赖同级 meeting-ref/openasr/fixtures。

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements-lock.txt
# Windows x64 MSVC 工具链与 Windows SDK 已安装，cargo 使用 stable。
cargo test --locked --manifest-path native/Cargo.toml --release
cargo build --locked --manifest-path native/Cargo.toml --release
npm ci
npm run build
./packaging/dsh.ps1
node docs/guide.mjs
./packaging/probe.ps1
.venv/Scripts/python.exe -X utf8 packaging/window.py
.venv/Scripts/python.exe -X utf8 -m unittest -v test_harness test_providers test_continuity test_office test_advisor test_canvas test_followup test_sync test_product test_review test_meetings test_minutes test_quality test_lifecycle
./packaging/build.ps1
.venv/Scripts/python.exe -X utf8 packaging/pack.py
```

构建安装包时不嵌入模型。脚本复制本机 Ollama 可执行文件和 CPU 库。安装 [Inno Setup 7](https://jrsoftware.org/isdl.php) 后可通过 ISCC 环境变量指定编译器路径。实际安装入口为 release/EchoDesk-Setup-1.28.0-x64.exe。

## 生成本机 Release

打包后在没有安装 EchoDesk 的测试账户运行 `.venv/Scripts/python.exe -X utf8 tests/installer.py`。完成上述测试并在 TESTS.md 写入本次安装包的真实散列后，运行 `./packaging/finish.ps1`。该脚本校验安装验收记录和五个选装包，比对安装包内外的手册与发布说明，检查交付用 Markdown 相对链接，再生成版本化 ZIP 与校验文件。ZIP 内含安装程序和文档。模型、宣传片和仓库源码分开保留。提交版本并创建对应本地标签后，运行 `.venv/Scripts/python.exe -X utf8 packaging/source_release.py` 导出源码和可离线克隆的仓库包。脚本会在临时目录克隆并校验提交历史。

### 交付后清理

发布收尾命令默认在交付包验证成功后清理旧验证目录、Python 字节码和 PyInstaller 中间文件。加 `-KeepCache` 可保留缓存。单独检查时执行 `./packaging/clean_verified.ps1 -WhatIf` 查看可清理内容，再运行 `./packaging/clean_verified.ps1`。脚本核对 ZIP 和旧解包目录的文件散列，跳过当前副本、已修改目录和使用中的程序。保留所有安装包、模型和用户资料。

## 扩展模块与测试

- test_providers.py 验证请求契约、降级、原文核对及并发撤销。tests/cloud_ui.py 接受可选的 EchoDesk.exe 路径，以临时数据、本地 HTTP 服务与 Edge 验证设置、邀请、任务和纪要，不读取真实剪贴板。

- briefcase.py 根据会议上下文筛选跟进事项、已加入知识库的笔记与会话输入预测。未共享的笔记排除在知识库外。素材链接使用已有笔记 ID。
- packs.py 单独管理按需下载和离线导入。cloud_audio.py 接受显式授权后的兼容音频接口。owned.py 使用 Windows Job Object 约束自行启动的推理服务。
- tests/cold.py 接受已安装 EchoDesk.exe 的绝对或相对路径，测试空目录首次启动、五个独立模型包、知识关联、问答与自定义模板。tests/desktop_flow.py 重放布局与业务交互，tests/downloads.py 向临时目录下载并校验语音模型。
- tests/probe.py、tests/chain.py、tests/continuity.py 需要用 .NET Framework csc 把 tests/Fixture.cs 编译为 test-output/Fixture.exe。tests/loopback.py 使用相同源码编译为 EchoDeskFlowFixture.exe，要求空闲的非默认 Realtek 数字输出。它不会选择麦克风。
## 如何复核新版

会中定稿在同一 SQLite 事务调用 radar.py，持久化带引用的文档、日历和进度候选。copilot.py 独立处理提问、检索、过期和取消。personal_voice.py 仅从独立授权样本生成语音。review.py 从完整录音生成新的候选，engine.py 在复核结束后归档。office.py 负责内容级转换。

tests/office_ui.py 用生成的三张工作表验证隐藏表处理、目录查找、私人保存和 Excel 下载。tests/office_native.py 仅打开测试生成的文件，遇到已有 Office 实例时跳过对应应用。

tests/installer.py 真实安装到临时路径，校验文件和注册位置，测试修复与启动，最后卸载。tests/guide.py、tests/bundled_ui.py 接受解包后的 EchoDesk.exe 路径，后者要求本机 models 中有 Qwen。tests/product_ui.py 和 tests/desktop_flow.py 可接收发布版主程序路径。tests/voice_local.py 使用 Windows 合成样本，不写到声卡。tests/latency.py 接收一段本地语音文件，比较两套分段策略。

长会议性能使用 tests/scale.py 复现。同步接口首次返回全量状态，此后携带同一会议的 cursor 作为 since 按变更拉取。passages.py 使用 SQLite FTS5 trigram 索引已共享的笔记，首次启动自动建索引。当前打包环境 SQLite 3.45.3 在长笔记替换时使用 FTS5 secure-delete 会导致索引完整性检查失败，所以索引使用标准删除标记，数据库保留 PRAGMA secure_delete=ON。取消共享会立即使笔记不可检索，不承诺抹除磁盘、WAL 或备份中的残留数据。


首次体验由 tour.py 创建临时内存库，运行正式提取和纪要模块。followup.py 在 FTS5 中匹配先前的未完成任务，提供交接建议与发言时间线。tests/first_run.py 覆盖无模型引导、历史保护、A2UI 确认调整及跨会定位。宣传片视觉素材和制作流程见 [promo](promo/README.md)。可执行程序不含示例录音、影片或宣传配乐。
