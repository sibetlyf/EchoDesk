# 语音模型下载与恢复

## 使用

打开设置 → 本地模型库，选择 SenseVoice 下载源。自动模式先试两个魔搭仓库，再尝试 HF Mirror 和 Hugging Face。只希望使用魔搭下载权重和词表时选“仅魔搭”。从 1.13.0 起，Silero VAD 随应用安装，在线获取语音包时会跳过已校验的断句文件。声纹和 Ollama 使用各自的下载源。下载进度显示最近一次实际响应的主机、文件、速度和剩余时间估计，速度按当前分段计算。

如果网络暂时中断，重新点击下载会读取当前用户模型目录下 .downloads/speech 的部分文件。服务忽略 Range 时，先切换来源，最后一次允许从头下载。整个文件经过 SHA-256 校验才会提交。不同镜像的仓库名都不是信任依据。模型版本由 optional.json 固定。

## 实现对照

- Yogurt 的 app/src/main/index.ts 与 proxyFetch.ts 调用 Electron 的 session.resolveProxy 和 net.fetch。downloader.ts 检测连续 45 秒无数据，最多尝试 5 次，使用 .part 保存字节并校验 SHA-256。EchoDesk 用 Python requests，遵循其环境和系统代理处理，未移植 Electron 的 PAC 解析过程。
- OpenLess 的 openless-all/app/crates/openless-core/src/model_store.rs 按镜像类型构造请求。默认分段大小 32 MiB，实验模型有独立限制。部分索引和就绪标记区分下载与可用状态。
- OpenASR 的 crates/openasr-core/src/download_source.rs 定义区域候选链。中国区优先使用魔搭。EchoDesk 采用相同的来源优先级思路，在界面允许手动限定下载来源。
- EchoDesk 旧路径的两个不同域名在本机测试中重定向到同一海外对象存储。新路径首选 [魔搭镜像](https://modelscope.cn/models/WEAAEW/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17)。本机实际下载落到 cdn-lfs-cn-1.modelscope.cn。此状态不代表其他网络可达。

## 无网络时

在“本地模型库”点击“导入离线包”，选择 EchoDesk-speech.echomodel。开发工作区也可运行 packaging/speech_repair.py 从已校验的本地模型生成独立修复工具。工具只处理当前 Windows 账户默认安装版模型目录，遇到不同内容先备份，不改会议数据库，不安装应用。自定义 ECHO_MODEL_DIR 请直接使用应用导入。仓库和 GitHub 更新不含模型权重。
