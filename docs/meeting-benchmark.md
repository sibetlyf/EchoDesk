# EchoDesk 1.15.0 中文多人会议实测

## 百炼云端与本地对照

从下文 Eval 的第 0 组选了 R8001_M8004、R8007_M8010、R8008_M8013、R8009_M8019 四个片段，共 177.99 秒、845 个参考字符。按人工时间顺序连接重叠发言，字错率为总编辑距离除以总参考长度，越低越好。表中均使用同一批语音，分段方式不同。

| 识别路径 | 编辑距离 | 字错率 |
| --- | ---: | ---: |
| 本地 SenseVoice，单段采集 / 自适应增益 | 279 / 231 | 33.02% / 27.34% |
| 本地 Paraformer 中文，单段采集 / 自适应增益 | 262 / 201 | 31.01% / 23.79% |
| 百炼 paraformer-realtime-v2，四段分别实时发送 | 361 | 42.72% |
| 百炼 paraformer-v2，四段分别上传文件 | 224 | 26.51% |
| 百炼实时，双轨连续回放加远场增强 | 263 | 31.12% |
| 同次录音自动上传两条完整音轨复核 | 255 | 30.18% |

双轨将前两段和后两段各拼成一路，注入采集线程，经过重采样、WAV 落盘、实时写库和自动复核。各轨首次草稿为 0.782 和 1.578 秒。27 句从服务标注句末到数据库可读的中位数 1.037 秒，P95 为 2.245 秒。停录后约 10.12 秒进入待核对，实时稿保留，纪要调度触发一次，调度下游替换为计数器。四段分开测试时文件耗时 4.05–4.24 秒，实时首次返回最慢 11.5 秒。不能将拼接、并发、增益共同变化的差异全部归因于增益。增强后的本地 Paraformer 在这四段表现最好。

独立片段的文件结果给出 2、2、3、2 个编号，人工为 2、4、3、2 人。以各场第 105 秒后的独立单人窗口临时登记匿名声纹，有效参考覆盖各场 1、0、1、2 人。28 个云端句子中，最终 21 句未赋名，4 句与单人标注一致，另 3 句含多人发言，只能解释为主讲人候选。人工发言与结果重合超过 150 毫秒即计入。没有足够依据估计通用认人准确率。筛选规则在这组录音上调过，仍需独立留出集。

全局听写用第一段前 10 秒替代输入设备，禁用本地识别后返回 61 字符，含回放约 10.41 秒。CosyVoice v3 flash 的 longanyang 固定试听句首包 0.453 秒。未实测火山账户、物理设备、长会或真实断网。

复现双轨测试时按下文准备公开音频，在独立进程设置 DASHSCOPE_API_KEY、ECHODESK_PUBLIC_BENCH=yes，可选 DASHSCOPE_WORKSPACE，从仓库根目录运行 python tests/cloud_meeting_bench.py。该操作上传四段语音两次且产生费用。请勿将密钥写入项目。接口参见[百炼实时识别](https://help.aliyun.com/zh/model-studio/paraformer-client-events)、[录音识别](https://help.aliyun.com/zh/model-studio/paraformer-recorded-speech-recognition-restful-api)、[火山方案](https://docs.volcengine.com/docs/ark/agent-plan-personal-voice-model?lang=zh)。

## 1.14.0 本地基准

## 建议

中文会议先试 Paraformer 中文并指定中文。清晰通话保持默认，音量小且持续漏字再开启“远场弱音增强”。不能以这批结果保证所有会议都适用。双轨设备请优先用耳机，避免扬声器播放被麦克风重复录入。

## 数据与限制

[AliMeeting / OpenSLR 119](https://www.openslr.org/119/) 由 Alibaba Group 发布，许可 CC BY-SA 4.0。使用 Eval 远场八通道中的前两路及人工 TextGrid，8 场会议各 2 个片段，合计 784.84 秒、4,065 个归一化参考字符。只保留[逐片段数值](meeting-results.csv)，不分发录音或原文。

按文件名排序，第 1、3、5、7 场前段用于调参，另 4 场前段留出。取 5 秒之后第一个标注起点，约 40 秒后沿重叠发言延长至标注结束。另取全部 8 场约 105 秒附近的片段复查。这些后段与前段属于相同会议，不是独立的说话人泛化评测。先前的 18 秒合成录音未计入。

用中文模式，本地模型预加载后计时，不调用云服务。参考按说话起点排序，将繁体转为简体、去标点和标注符号、统一英文大小写，以编辑距离总和除以参考总字数计算字错率（CER），越低越好。保留语气词，不将数字改写为汉字。重叠说话的顺序差异、漏掉的第二个人都会影响 CER，未独立计算说话人错误率。

## 五款模型

首组 4 场共 177.99 秒、845 字。原声第 1 路直接输入，原声混合为前两路等权混合。采集回放使用相同两路升到 48 kHz，通过默认设备读取逻辑、每 100 毫秒混音和重采样、写入再读取单声道 16 kHz PCM16 WAV。三个条件共用 Silero 断句、说话人切分和 ASR。采集前后应比较混合与回放两列。RTF 为计算耗时除以音频时长，包含回放转换及分人，不含模型冷启动或等待人说话。部分测试同时进行，耗时用于估计量级。

| 本地模型 | 原声第 1 路 CER | 原声混合 CER | 采集回放 CER | 原声混合 RTF | 回放 RTF |
| --- | ---: | ---: | ---: | ---: | ---: |
| Paraformer 中文 | 37.51% | 36.45% | 31.01% | 0.039 | 0.044 |
| SenseVoice Small | 39.76% | 39.53% | 33.02% | 0.030 | 0.040 |
| Whisper Tiny | 77.40% | 73.73% | 75.50% | 0.039 | 0.061 |
| Whisper Base | 66.15% | 68.64% | 67.46% | 0.081 | 0.098 |
| Whisper Small | 59.17% | 57.63% | 54.32% | 0.197 | 0.267 |

回放前后有好有坏，量化和分帧会改变断句边界。没有证据表明本机数字重采样必然降低识别率。模拟设备不涉及实体麦克风、系统驱动、蓝牙或会议软件的压缩和回声。不能由此排除实际设备问题。

## 增益与断句

识别副本按最近峰值估计增益，100 毫秒衰减系数 0.91，目标峰值 0.8，上限 12 倍，每轨独立。原始 WAV 与云转写路径不变。增强作用在断句之前，因而可能改变分段、分人和声纹证据。以下均为同条件回放。

| 组别 | SenseVoice 默认 → 增强 | Paraformer 默认 → 增强 |
| --- | ---: | ---: |
| 调参 4 场 | 33.02% → 27.34% | 31.01% → 23.79% |
| 留出 4 场 | 13.17% → 13.30% | 9.52% → 10.95% |
| 同场后段 8 段 | 34.94% → 32.16% | 33.06% → 31.55% |
| 汇总 16 段 | 30.43% → 27.60% | 28.19% → 26.05% |

留出组出现退化，因此增强默认关闭。只对移动平均功率低于 −45 dBFS 的块做增益也试过，留出组分别达到 16.17%、12.52%，未采用。首组固定 12 倍加 850 毫秒断句后附加 80 Hz 高通，SenseVoice 字错率从 24.85% 升到 26.39%，未采用。延长断句会拖慢定稿，继续使用实时 380 毫秒。Whisper 日志有解码长度警告，试将每秒 token 上限从 6 加到 12，Tiny 和 Base 均退化，已撤回。

## 双轨原速端到端

两条模拟默认端点以原速同时播放不同会议 R8001_M8004 和 R8008_M8013 的前段，测试两路共享算力和通道隔离。经过录音线程、实时草稿、分人、识别、SQLite 写入和停止收尾，核对 49 秒双轨 WAV 及已整理状态。开启弱音增强，中文识别。未测 Agent 生成内容。每 50 毫秒采样，统计停止前已观察的 18 个定稿片段。定稿从片段音频结束计时，包含等待断句。草稿从录音开始计时，包含原声起始停顿。

| 模型 | 麦克风首稿 | 系统声首稿 | 定稿 P50 | 定稿 P95 | 两轨编辑距离合计 |
| --- | ---: | ---: | ---: | ---: | ---: |
| SenseVoice | 1.016 s | 3.375 s | 0.696 s | 3.177 s | 88 / 423 |
| Paraformer | 0.954 s | 3.329 s | 0.720 s | 3.213 s | 83 / 423 |

## 源码对照

- Yogurt [chunker.ts](https://github.com/FrigadeHQ/yogurt/blob/45a91cd218603b92dae860729b39a6329f9709f1/app/src/main/asr/chunker.ts) 按音轨估计噪声底，约 1 秒停顿切分，15 秒上限，末尾 2 秒寻找安静处。草稿与定稿分开。EchoDesk 保留短断句，避免强制拉长等待。
- Yogurt [aec.ts](https://github.com/FrigadeHQ/yogurt/blob/45a91cd218603b92dae860729b39a6329f9709f1/app/src/main/asr/aec.ts) 按时间轴为每个 10 毫秒麦克风帧提供系统播放参考，使用 AEC3。[echoDetect.ts](https://github.com/FrigadeHQ/yogurt/blob/45a91cd218603b92dae860729b39a6329f9709f1/app/src/main/asr/echoDetect.ts) 另按包络和延迟一致性检测回声。识别用处理副本与原始录音分离。
- OpenLess [audio_dsp.rs](https://github.com/Open-Less/openless/blob/2179aa2707638d6ea0ca70c218e8b34dbc72065c/openless-all/app/crates/openless-core/src/audio_dsp.rs) 配置默认 RNNoise、AGC，AEC 和电平 VAD 默认关闭。[echo.rs](https://github.com/Open-Less/openless/blob/2179aa2707638d6ea0ca70c218e8b34dbc72065c/openless-all/app/crates/openless-core/src/audio/echo.rs) 提供带时间戳的播放参考和可选自适应滤波。不同 ASR 供应商分段行为不同。
- 本次复用设计思路，在识别副本上做可选增益。未接入 AEC3 或 RNNoise。AliMeeting 阵列通道没有独立的扬声器回放参考，无法用它测出 AEC 的真实效果。

## 复测

从上方数据源获取 Eval_Ali.tar.gz 放入 .scratch，安装 5 个本地模型及分人组件。Windows 项目虚拟环境执行以下命令。测试目录留在版本控制之外，完成后清理原始数据。

~~~powershell
.venv/Scripts/python.exe tests/prepare_meetings.py
.venv/Scripts/python.exe tests/meeting_bench.py 0 01234 raw mix captured
.venv/Scripts/python.exe tests/meeting_bench.py 0 01 adaptive
.venv/Scripts/python.exe tests/meeting_bench.py 1 01 raw mix captured adaptive
.venv/Scripts/python.exe tests/meeting_bench.py 2 01 captured adaptive
.venv/Scripts/python.exe tests/meeting_live.py 0
.venv/Scripts/python.exe tests/meeting_live.py 1
~~~
