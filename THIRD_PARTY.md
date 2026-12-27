# 实现来源与分发边界

本地构建，用于个人审核。代码基线取自此前 meeting-assistant 的 Python 本地服务、音频、语音、Agent 和 React 适配。工作台、Windows 自动化探针、生命周期和安装器在 EchoDesk 内维护。未导入 SoulMirror 代码、桥接器或其入会脚本。

- Amurex Web 52e7870 的会议库与详情适配位于 frontend/amurex。上游授权待核实。
- Yogurt 45a91cd 的日程、逐字稿、录音浮条与波形适配位于 frontend/yogurt，见 yogurt-source-LICENSE.txt。
- OpenLess 的 Windows Unicode 输入思路和端口见 desktop_voice.py，附上游 openless-LICENSE.txt。Anarlog 参考见 anarlog-LICENSE.txt。OpenASR 中的测试用语音留在工作区测试夹具，未作为用户数据打包。
- UI 使用 React、GridStack、GSAP、Lucide、DOMPurify 与 marked。Python 依赖和前端锁定版本见 requirements-lock.txt 和 package-lock.json。
- 主程序包含 CPU Ollama、sherpa-onnx 运行时。另供可选 Qwen2.5 1.5B、SenseVoice、Whisper、Silero、CAM++ 与说话人分割模型。离线包中的权重按 optional.json 分项校验。

这是工程来源记录。外部分发前需逐一核实上游代码和模型许可、相应源码提供义务、商用及再分发条件。
