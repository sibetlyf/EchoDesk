# 回声 1.23 · 长会议复核实验

## 哪些代码影响了实现

- [Yogurt 的分段器](https://github.com/FrigadeHQ/yogurt/blob/b69850e/app/src/main/asr/chunker.ts) 按 100 毫秒帧估计音量，为避免大量一两秒的碎片延长允许停顿，限制最长窗口并保留尾音。[重新转录队列](https://github.com/FrigadeHQ/yogurt/blob/b69850e/app/src/main/asr/reread.ts) 说明原录音与最终转写模型可以解耦。回声在会后重新读取原音，候选与原稿分开，涉及人工确认、身份或任务冲突时不强制采用。
- [Yogurt 声学回声检测](https://github.com/FrigadeHQ/yogurt/blob/b69850e/app/src/main/asr/echoDetect.ts) 统计多个双活窗口的延迟分布。[OpenLess 回放参考](https://github.com/Open-Less/openless/blob/ef087aa/openless-all/app/crates/openless-core/src/audio/echo.rs) 使用带采集时间的队列。[WhisperX](https://github.com/m-bain/whisperX) 将语音区间、识别与说话人对齐分开。此次公开远场样本只有一个混合通道，没有独立扬声器回放参考，未把重复用语视作回声，也未声称完成双轨声学回声消除测试。
- [sherpa-onnx 离线标点](https://k2-fsa.github.io/sherpa/onnx/c-api/html/punctuation.html) 支持 CT-Transformer。这里通过同一套本地运行库处理中文，下载官方 int8 压缩包校验 SHA-256，只读取模型内容，不解压包内路径。
- [NoteGen 原生市场验证逻辑](https://github.com/codexu/note-gen/blob/f91758b/src-tauri/src/plugins.rs) 以原始目录字节和 Ed25519 校验签名。EchoDesk 使用第三方库 cryptography 校验签名，再验安装包摘要和文件散列，执行范围受宿主接口限制。

## 两场完整录音

按 tests/long_fetch.py、tests/long_boundaries.py、tests/long_review.py、tests/long_workflow.py 顺序运行。使用 [AliMeeting Eval](https://www.openslr.org/119/) 两场各四人远场录音第一通道，共 3641.85 秒。参考全文按起点串接，重叠讲话仍计分。下面是使用同一中文 Paraformer 的编辑距离，越小越好。

| 实验 | R8001_M8004，10715 字 | R8003_M8001，10195 字 |
| --- | ---: | ---: |
| 仅拼接近距离 VAD 片段 | 4880 | 2552 |
| 12–18 秒低能量边界，实验脚本不分人 | 4388 | 2398 |
| 1.22 正式复核，开启分离 | 5178 | 2707 |
| 1.23 复核长窗候选，开启分离 | 4631 | 2562 |
| 1.23 复核长窗候选，关闭分离 | 4666 | 2455 |

正式复核在约 50 秒的分离上下文中再分段，对有效语音保留半秒上下文，切开说话人变化点。测量后补充短于 12 秒的窗口沿用原有 VAD 的回归保护，未据此重新计算上表。评测中开启了远场增益。模型、噪声、标注和重叠对字错率都有影响，两个样本不足以推断常规用户环境的结果。

开启分离的两场离线用时分别为 130.38、209.45 秒，旧版 135.44、133.55 秒。第二场并发执行开发与回归，不宣称加速。声纹以录音前 1/3 的相对纯净区域注册 3 和 4 人，仅在后续单人标注覆盖 65% 以上的片段计分。正确、误认、拒识分别为 14/0/9 和 35/0/8。较长窗口减少了可评分片段，不能把零误认外推到全部发言，也不能与旧版直接比较覆盖率。

## 可读稿与任务

通过 tests/long_reading.py 传入官方 CT 压缩包，加 --qwen 可额外执行本机模型。仅对可读稿补标点与校对。逐字稿保留，模型结果不写入任务、日程或声纹。原话中的姓名、否定和承诺程度仍建议人工回听。实际录音的进度卡均为 0，历史检索返回记录不说明实际项目之间存在承接。另用 test_followup.py 测试交接、改期、重复、换人、含糊表达和相邻进度的受控场景。

两场共 639 个段落，CT 和本地规则处理全部，569 条符合语言模型长度范围。本机 Qwen 2.5 1.5B 对两场分别采用了 46 和 62 条修改。第一场耗时 143.44 秒。第二场首次遇到非预期模型输出后提前停止，修复单批异常后重跑耗时 168.56 秒。余下文本保留本地整理。未逐句鉴定语义。自动整理默认关闭，可以在设置开启或在复核页手动生成。
