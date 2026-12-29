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

## 视频导入组件

- [video-to-note](https://github.com/like-attract/video-to-note) c39a530 的 MIT 方法保留在 video_import/reference.py，随附 video-to-note-LICENSE.txt。
- [yt-dlp](https://github.com/yt-dlp/yt-dlp) 2026.12.12 用于媒体解析和网页数据处理，随附 yt-dlp-LICENSE.txt。
- [imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg) 0.8.2 使用 BSD 2-Clause，随附 imageio-ffmpeg-LICENSE.txt。独立 FFmpeg 可执行文件 9.0.2 自报 GPL v3 或更新版本，随附 FFmpeg-LICENSE.txt。[FFmpeg 源码](https://ffmpeg.org/download.html) 与 [二进制获取脚本](https://github.com/imageio/imageio-ffmpeg/blob/main/tools/download_ffmpeg.py)。本包供本机评估，外部分发前需核对对应构建源码与许可证交付。


## NoteGen 与笔记编辑器

直接复用 [NoteGen 0.43.0 源码](https://github.com/codexu/note-gen/tree/3f041d6c273bca2bddabd81ff329d4ed65dcdfb1)，版权属于 NoteGen 贡献者。原 src/lib 下的 editor-statistics、markdown-to-plain-text、lexical-tokenizer、bm25、record-display-preferences 及 wiki/citations 六个 TypeScript 文件置于 frontend/notegen，保留上游 GPLv3 许可，全文见安装目录 _internal/NoteGen-LICENSE.txt。对应构建源码和脚本随私有仓库 sibetlyf/EchoDesk 的 v1.19.0 标签向此次接收者提供。对外再分发前须处理组合程序的许可兼容性、完整对应源码及接收者权利，不能将本版视为已取得闭源商业分发授权。

编辑与阅读使用 Tiptap、Markdown-it、KaTeX、fflate。许可文本见 Notebook-LICENSE.txt。Git 由用户单独安装。

## NoteGen 插件隔离环境

quickjs-emscripten-core 与 @jitl/quickjs-singlefile-browser-release-sync 0.32.0。

quickjs-emscripten:
The MIT License

quickjs-emscripten copyright (c) 2019-2024 Jake Teton-Landis

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.


quickjs:
QuickJS Javascript Engine

Copyright (c) 2017-2021 Fabrice Bellard
Copyright (c) 2017-2021 Charlie Gordon

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in
all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL
THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
THE SOFTWARE.

## 1.23.0

NoteGen 市场公钥与目录验证流程参考 codexu/note-gen f91758b 的 src-tauri/src/plugins.rs。仅在用户选择时下载插件。CT-Transformer 权重由用户选装，没有随包分发。cryptography 51.0.1 使用 BSD 许可。

Copyright (c) Individual contributors.
All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:

    1. Redistributions of source code must retain the above copyright notice,
       this list of conditions and the following disclaimer.

    2. Redistributions in binary form must reproduce the above copyright
       notice, this list of conditions and the following disclaimer in the
       documentation and/or other materials provided with the distribution.

    3. Neither the name of PyCA Cryptography nor the names of its contributors
       may be used to endorse or promote products derived from this software
       without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND
ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED
WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT OWNER OR CONTRIBUTORS BE LIABLE FOR
ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES
(INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES;
LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON
ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT
(INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS
SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.

- [Python-SoXR 1.2.0](https://github.com/dofuuz/python-soxr) 及 libsoxr，LGPL。可替换的动态模块，许可见安装目录 _internal/soxr-licenses。NoteGen 图表扩展从市场按需安装，未打包分发扩展资源。

- Rust 原生模块使用 [windows-rs 0.58](https://github.com/microsoft/windows-rs/tree/0.58.0) 的 WASAPI 与 COM 绑定。MIT 许可文件位于 native/windows-LICENSE.txt，随安装包分发。
