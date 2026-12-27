# 回声工作区前端

在 EchoDesk 下执行 npm ci 和 npm run build。生产入口是 workspace.js 和 workspace.css，Flask 提供本机静态资源，运行时不需要启动 Node 或请求外部 CDN。

## 上游来源

- 本机 meeting-ref/amurex-web，提交 52e7870。Card.jsx 来自 src/components/ui/card.jsx，MeetingGrid.jsx 来自 src/app/meetings/page.js 的会议卡片循环，MeetingHeader.jsx 适配 src/app/meetings/[id]/page.js 的标题和时间。保留本地会话，移除了 Next Link、账户与云数据依赖。本地该仓库根目录未见独立 LICENSE，分发前需核实授权。
- 本机 meeting-ref/yogurt-source，提交 45a91cd。周历取自 Agenda.tsx、agenda.ts 及 workspace.css。录音取自 RecordingPill.tsx、LevelBars.tsx、RecordingTime.tsx、wave.ts 和 speechWave.ts。逐字稿取自 Transcript.tsx 与 shared/transcript.ts，替换 Electron 事件并接入本地帧计时、双轨音量和声纹标记。MIT 许可保存在上一级 yogurt-source-LICENSE.txt。图标替换为 Lucide。
- 页面导航、首页、会议库和录音浮条由 index.jsx 维护。日程周视图、会议详情标题和逐字稿通过挂载点接入原页面。日程表单、问答、事项、设置、声纹及笔记编辑仍由 main.js 管理。切页前先卸载 React 挂载点，保留原业务事件和数据接口。
- 客户端检测由后端返回平台状态。前端不再加载 SoulMirror 模块。

## 验证

tests/desktop_flow.py 验证混排、进程触发、纪要、工作台、预约及返回导航。音频和重连覆盖范围见根目录 TESTS.md。
