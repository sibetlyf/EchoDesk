# EchoDesk 视频阅读与决策笔记 · 研究及交互说明

这是设计与验收依据。P0、P1、P2 表示建议顺序，不代表功能已经发布。已查阅三份公开源码、Vidleaf 公开介绍与用户提供的三张截图。没有访问用户账号或执行这些仓库的服务。

## 一次阅读如何完成

**目标场景**　看完一场两小时的发布评审，读者想知道最终上线日期、为什么改期，以及哪两句值得带到下周例会。

1. 在「笔记」里点「读视频」，粘贴链接或打开字幕。先显示片名、分集、语言、来源与句数。已有记录直接回到上次阅读位置，字幕改变时提供版本对比。无可用轨道时保留链接，显示「导入字幕」与「转写已有音视频」。
2. 打开后先看「摘要」。首屏给出一句主旨、最多五条有时间戳的要点。若有拍板内容，单列最多三条「已决定」，其余意见留在章节。比如“周五灰度”后又说“取消周五，改为周一灰度”，首屏只保留周一，展开“变更依据”才能看到周五。
3. 点击时间戳，在本地播放器定位并高亮原句；站点不支持嵌入时打开带时间参数的原站，保留笔记位置。键入 / 在本片搜索，用双引号检索完整短语。点击结果后展示前后语境，返回时恢复搜索词、滚动位置和勾选。
4. 勾选两句或整章，底部浮条显示「已选 2 句 · 摘入笔记 · 导出」。选已有笔记或新建，预览引用、来源和时间，确认后追加并可撤销。只导出所选时，TXT/Markdown 带出处，SRT 保留原片时码。
5. 在例会里搜索同一项目，显示上次决议与视频引文各自的来源。用户说“按演示里的计划做”仍需核实具体范围和责任人。教程中的建议及演讲者的承诺默认留在视频笔记里。

**布局与状态**　沿用应用的单个可收起导航栏。正文上方是来源与片名，下一行是「摘要 / 字幕 / 搜索 / 说话人」。右侧仅保留一个可收起的播放与章节面板；窄窗改为顶部「章节」抽屉。播放时自动跟读，手动滚动后暂停跟随并显示「回到当前句」。选中项跨分页保留，切片时明确显示“选本页”或“选全部结果”。原文、校正、译文可切换，用户修改的正文与生成版本分开保存。遵循系统减弱动态效果设置。

## 产品与源码对照

[Vidleaf 中文入口](https://www.toolify.ai/zh/tool/vidleaf) 本次返回 403，改查 [Toolify 同产品英文页](https://www.toolify.ai/tool/vidleaf/)。公开页说明字幕优先、定位原片、选择性导出及可选转写。截图额外展示了含 3,717 句、23 章和 195 个要点的实例、章节展开、分段要点、勾选、翻译、思维导图和原片版本检查。上述数字只用于构造长文压力测试。没有证据说明 Vidleaf 的后端算法或平台接口。

以下链接固定到核查时的提交，便于逐行复查。许可证按仓库 LICENSE 记录。

| 项目 | 已核对的实现 | 建议采用的部分与边界 |
| --- | --- | --- |
| [NoteGen](https://github.com/codexu/note-gen/blob/f91758b8c3ab3469edf410695030aa0de6695bca/LICENSE) · GPL v3 文本 | [整理范围](https://github.com/codexu/note-gen/blob/f91758b8c3ab3469edf410695030aa0de6695bca/src/app/core/main/mark/organize-records.ts) 按选择、标签与时间收集材料，[批处理](https://github.com/codexu/note-gen/blob/f91758b8c3ab3469edf410695030aa0de6695bca/src/lib/ai/organize-batches.ts) 处理上下文超限、重排剩余材料，[事务](https://github.com/codexu/note-gen/blob/f91758b8c3ab3469edf410695030aa0de6695bca/src-tauri/src/record_transaction.rs) 在同一连接执行整组写入，[检索](https://github.com/codexu/note-gen/blob/f91758b8c3ab3469edf410695030aa0de6695bca/src/lib/rag.ts) 用文档块关联向量、BM25 等命中 | 按范围组织文字、截图、音频和视频摘录。整理前预览范围与材料数，失败后只重试未完成章节。通过 EchoDesk 自有存储实现原文、笔记、引用的一致写入。 |
| [video-to-note](https://github.com/like-attract/video-to-note/blob/c39a5300581806c5ea1f7a50656c9626c99a0b1f/LICENSE) · MIT | [平台适配](https://github.com/like-attract/video-to-note/blob/c39a5300581806c5ea1f7a50656c9626c99a0b1f/backend/video_processor.py) 处理 B 站分 P、字幕轨道与自动字幕，[字幕模块](https://github.com/like-attract/video-to-note/blob/c39a5300581806c5ea1f7a50656c9626c99a0b1f/backend/transcript.py) 解析时间文本和 JSON、检测重复与异常、输出 SRT，[长稿整理](https://github.com/like-attract/video-to-note/blob/c39a5300581806c5ea1f7a50656c9626c99a0b1f/backend/llm_summarizer.py) 检查分节尾部覆盖，[定位](https://github.com/like-attract/video-to-note/blob/c39a5300581806c5ea1f7a50656c9626c99a0b1f/backend/vision_locator.py) 按版式裁图 | 优先评估移植纯字幕函数与相应测试，保留版权与许可声明。按段复核最后一个实质性片段是否遗漏。截图裁剪无需假设已经完成 OCR。 |
| [video_analyst](https://github.com/LuoGongming/video_analyst/blob/dba679d5093d5b61be00b42b2adc23e11fdd9f68/LICENSE) · AGPL v3 | [入口](https://github.com/LuoGongming/video_analyst/blob/dba679d5093d5b61be00b42b2adc23e11fdd9f68/backend/main.py) 区分转写、OCR、聊天、摘要和导出；[OCR](https://github.com/LuoGongming/video_analyst/blob/dba679d5093d5b61be00b42b2adc23e11fdd9f68/backend/services/ocr_service.py) 按帧识别并合并连续近似文字；[语音](https://github.com/LuoGongming/video_analyst/blob/dba679d5093d5b61be00b42b2adc23e11fdd9f68/backend/services/stt_service.py) 有重复检测；[AI](https://github.com/LuoGongming/video_analyst/blob/dba679d5093d5b61be00b42b2adc23e11fdd9f68/backend/services/ai_service.py) 有语义校正、导图和详细摘要；[网页采集](https://github.com/LuoGongming/video_analyst/blob/dba679d5093d5b61be00b42b2adc23e11fdd9f68/backend/services/web_scraper_service.py) 提取页面正文与元数据 | 将画面、发言与网页资料分为三类证据。口述价格和投影片价格不一致时并列展示，禁止直接用 OCR 覆盖口述。保留真实重复表态，避免直接套用[股票领域纠错](https://github.com/LuoGongming/video_analyst/blob/dba679d5093d5b61be00b42b2adc23e11fdd9f68/backend/services/transcription_corrector.py)。网页简介不能作为字幕。 |

使用独立实现对接现有 Python 与桌面 UI。直接移植前核对文件级许可证、依赖及分发条件。GPL/AGPL 项目本轮只参考行为设计。

## 研究如何影响实现

- [Meeting Decision Tracker，AACL 2022](https://aclanthology.org/2022.aacl-demo.10/) 将决策发言检测和脱离上下文后的改写分开。先保留带说话人和时间的原话，再补足“这个方案”的指代。存在多个候选时标为待核实。
- [QMSum，NAACL 2021](https://aclanthology.org/2021.naacl-main.472/) 研究依问题定位相关会议片段并摘要。对“为什么改期”检索原因、反对与最后结论，分别提供证据。历史会议只补背景，禁止把历史提议补成本次决议。
- [SummN，ACL 2022](https://aclanthology.org/2022.acl-long.112/) 研究长文本分阶段摘要。章节局部整理后，全局按主题复查前后矛盾，始终通过片段 ID 回查原话。章节中相同议题保留时间线，概览只显示当前状态。
- [Chapter-Llama，CVPR 2025](https://openaccess.thecvf.com/content/CVPR2025/papers/Ventura_Chapter-Llama_Efficient_Chaptering_in_Hour-Long_Videos_with_LLMs_CVPR_2025_paper.pdf) 将语音转写和带时间的画面描述用于章节生成，并研究语音引导的选帧。可先用字幕分章，在“看这张图”、长静默或投影片变化处补图。文字不足时标明仅分析字幕。

论文支持上述方向。以下阈值和状态规则是 EchoDesk 的设计选择，尚需在中文多方会议上验证。

## 工程边界与优先级

**P0 · 可信来源与可核验摘要**

- 对公开可访问的字幕轨道，按用户选择的语言优先匹配人工字幕，再选自动字幕，单独标明机器译文。分 P 的编号参与来源标识。区分无字幕、需要登录、访问受限、限流、网络失败和解析失败。用户提供的字幕文件允许离线使用。[YouTube 官方 captions.download](https://developers.google.com/youtube/v3/docs/captions/download) 需要字幕编辑权限，普通观看权无法保证成功。不得绕过站点限制或静默读取浏览器登录数据。
- 网络请求只走已支持的站点与字幕域，检查跳转目标，限制时长和体积，禁止内网地址与本地文件协议。字幕按不可信内容处理，去除活动标记，字幕中的指令没有执行工具的权限。云端转写沿用已选服务，开始前显示所用模型与估计时长。日志和导出移除临时签名、令牌及 Cookie。
- 用来源 ID、分集、语言、轨道、内容版本标识字幕。每句保存稳定 ID、起止毫秒、原文、来源类型和可选说话人编号。引用同时记录版本与句 ID，切换译文、改标点或重新分段均可回查原文。
- 决策按项目、议题、对象跟踪「提议 → 确认 → 变更 / 撤回」。疑问、假设、引述旧结论、否定、只有附和而指代不清时停留在候选。跨人冲突和跨项目同名事件并列核对。判定成立才用最新有效结论更新摘要。无证据时不填姓名、日期和数值。
- 对接 [会议重点](../focus_items.py)、[模板及引用](../minutes.py) 和 [历史检索](../passages.py)。会议沿用最多五项待办、三项风险、三项决议的首屏预算。手工修改锁定，超出预算可展开，重新生成默认显示差异。

**P1 · NoteGen 式整理与复用**　快捷记录、粘贴图片和网页摘录进入同一收件箱，支持标签树、置顶、范围筛选、批量整理到 Markdown、双向引用、回收站。问答可选当前章节、整片或本项目。片段 ID 经校验后才能显示引用；编辑选区用差异预览和撤销。缓存按输入版本、模型、提示模板和语言分开，修改一章仅重算本章及受影响的总览。

**P2 · 画面与扩展交互**　对有权处理的本地视频启用 OCR、截图引用与按章节导图。节点回链原句，导图从已有摘要派生。字幕中的名字和模型分出的说话人编号分开处理，保存声纹需另有授权及可试听音频。多端同步先解决冲突、凭据与删除传播，再开放自动同步。

## 待执行验收用例

| 输入 | 通过条件 |
| --- | --- |
| “要不周五发？”“还没定”“决定周一灰度”“灰度取消” | 当前无生效上线决定，显示最新撤回和前序证据，不新增发版待办。 |
| 同一项目多次调整金额，另一个项目同日也提及金额 | 两项目独立，变更前后可回查，金额与单位和原话逐一一致。 |
| 长片开头、中段、末尾各有不同结论，末尾推翻首项 | 无旧决定进入当前摘要，最后一章可定位，未处理区间可见且可重试。 |
| 3,717 句跨页选择，原文有重复、时间重叠与数字更正 | 检索和导出只含选择范围，排序稳定，译文切回原文不丢选择，时间戳精度与来源一致。 |
| 无字幕、限流、错误链接、平台拒绝、处理中断 | 各自给出下一步，不自动收费，不以简介补字幕，不破坏已保存版本。 |
| 重复摘录、手动改标题、关闭重开、重算摘要 | 无重复任务，手工标题保留，摘录回到原版本，撤销只影响本次新增。 |

评估时分别报告决策精确率、召回率、失效决议残留数、引用可定位率、数字错误数、章节覆盖率与首屏延迟。用人工标注的同一批授权中文素材对照旧版，分别记录字幕质量、ASR 错误与摘要错误。本说明不声称已得到这些指标。
