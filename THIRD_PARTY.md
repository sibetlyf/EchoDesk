# 实现来源与分发边界

本地构建，用于个人审核。代码基线取自此前 meeting-assistant 的 Python 本地服务、音频、语音、Agent 和 React 适配。工作台、Windows 自动化探针、生命周期和安装器在 EchoDesk 内维护。未导入 SoulMirror 代码、桥接器或其入会脚本。

- Amurex Web 52e7870 的会议库与详情适配位于 frontend/amurex。上游授权待核实。
- Yogurt 45a91cd 的日程、逐字稿、录音浮条与波形适配位于 frontend/yogurt，见 yogurt-source-LICENSE.txt。
- OpenLess 的 Windows Unicode 输入思路和端口见 desktop_voice.py，附上游 openless-LICENSE.txt。Anarlog 参考见 anarlog-LICENSE.txt。OpenASR 中的测试用语音留在工作区测试夹具，未作为用户数据打包。
- UI 使用 React、GridStack、GSAP、Lucide、DOMPurify 与 marked。Python 依赖和前端锁定版本见 requirements-lock.txt 和 package-lock.json。
- 主程序包含 CPU Ollama、sherpa-onnx 运行时。另供可选 Qwen2.5 1.5B、SenseVoice、Whisper、Silero、CAM++ 与说话人分割模型。离线包中的权重按 optional.json 分项校验。

这是工程来源记录。外部分发前需逐一核实上游代码和模型许可、相应源码提供义务、商用及再分发条件。
## 1.2.0 新增依赖

- 官方 A2UI React 与 web_core 包。版本见 package-lock.json。会议界面使用 Basic Catalog v1，限制可执行动作和可引用范围。项目说明见 https://a2ui.org/specification/v1.0-a2ui/ 。
- 文档转换用 python-docx、python-pptx、openpyxl、xlrd、olefile、striprtf、pypdf、defusedxml，版本见 requirements-lock.txt。
- 独立拟声包取自 https://k2-fsa.github.io/sherpa/onnx/tts/zipvoice.html 的 ZipVoice distill INT8 中英权重、vocos_24khz 和 espeak-ng-data 等。未包含示例人物录音。仅限本地评估，外发前需逐项确认语料、声码器、语音数据和再分发条款。
- 阿里云非实时识别字段依据 https://help.aliyun.com/zh/model-studio/non-realtime-speech-recognition-user-guide 。只导入用户取得的结果文件，不包含百炼凭证。

## 1.10.0 桌面与 Agent 依赖

- DeepSeek Harness，Copyright (c) 2026 DeepSeek，MIT。Python 移植 packages/session-search/session-search-sqlite/src/match.ts 的 matchScore，版本 a27af8b2726eccfcbdbffc1c79b5100248bb81bc。完整许可在 DeepSeek-Harness-LICENSE.txt，随安装包分发。
- DSH a27af8b 的 AgentLoop、LLM、会话和工具插件，Cordis、Cosmokit、Schemastery 与 Zod 4.6.6 使用 MIT 许可。Node.js 24.19.0 及其依赖的完整许可随附于 _internal/dsh。SoundCard 0.4.6，BSD。具体依赖版本见 requirements-lock.txt。
- Microsoft.Web.WebView2 SDK 1.0.2210.55 的 WinForms、Core 和 x64 Loader，许可随程序 native/WebView2-LICENSE.txt 分发。系统 WebView2 Runtime 单独提供。

- DSH mcp-client 工具适配器来自相同固定提交，MIT。@modelcontextprotocol/client、core 2.2.0 及传递依赖的许可随包保存在 _internal/dsh。websocket-client 1.9.0 许可随包保存在 _internal。

Silero VAD 6.2.3 · Copyright (c) 2020-present Silero Team · MIT · Silero-VAD-LICENSE.txt · https://github.com/snakers4/silero-vad/tree/5cd7945676eb32225748052e2e6a0580e4686a08 · bundled ONNX SHA-256 1a153a22f4509e292a94e67d6f9b85e8deb25b4988682b7e174c65279d8788e3.
