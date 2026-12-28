# 回声 EchoDesk 宣传片视觉母版

40 秒，1920 × 1080，30 fps。无声 H.264 母版和首屏海报输出至上一级 release。正式声音单独制作，建议以 120 BPM 对齐，三个点击在 5.83 秒、17.33 秒和 34.91 秒。

## 制作内容

素材来自 EchoDesk 1.3.0 Windows 解包程序，使用独立临时数据库内虚构的“星河交付周会”。输入为演示文字，转写片段使用同一组发言制作逐字动效。鼠标轨迹、声波和进度数字是演示层。纪要特写缩短了表格的空白列距。片中没有连接真实会议、录制个人声音或使用真实业务资料。

参照用户提供的 71.32 秒会议产品视频观察从会议到笔记的叙事顺序，参照 Amurex 的 Onboarding.mp4 观察定点缩放与鼠标引导，参照 OpenLess 的 shortcut.mp4 观察小窗入口和短动作停留。也检查了 Anarlog 的 onboarding-demo。本片使用原创动效与软件自身界面，没有混入参考片的像素、人物或声音。

| 时间 | 画面 |
|---|---|
| 0–4 秒 | 品牌图标、声波与介绍 |
| 4–9 秒 | 首页、检测入口、触发规则 |
| 9–15 秒 | 示例发言和说话人 |
| 15–21 秒 | 会议联动卡片，打开已共享文档并定位原文 |
| 21–27 秒 | 任务进度和首页日历 |
| 27–33 秒 | 自定义表格纪要 |
| 33–37 秒 | 任务完成前后的工作台组件 |
| 37–40 秒 | 品牌收尾 |

## 本地复现

从 EchoDesk 仓库根目录运行。依赖 Windows、Microsoft Edge、系统中文字体，Python 包 playwright、imageio-ffmpeg、opencv-python、numpy。重新拍摄还用到 requests。渲染时网页请求由 Playwright 本地拦截，使用 assets 中保存的应用截图。动画按绝对时间绘制，不依赖实时播放速度。

```powershell
python -X utf8 promo/render.py --preview
python -X utf8 promo/render.py
python -X utf8 promo/verify.py
```

verify.py 会完整解码 1,200 帧并检查帧率、时长、编码、分辨率、意外空白、重复帧，再将 16 个关键时刻的校样和检查结果写入 promo/work。也可传入已混音视频路径，检查视觉轨。

capture.py 仅在需要重新拍摄时使用，可传入解包程序的绝对路径。它会更新素材，使用当时的本地日期，日历位置及新版界面可能变化。请保持测试时间在白天，重拍后复核 assets/bounds.json 与 film.js 的特写坐标。调整动效或文字时，直接编辑 film.js 即可。

## 配乐与交付

原创配乐由 Sound 生成。assets/EchoDesk.wav 为本次 40 秒无演唱的电子器乐源文件。mix.py 保留画面原码流，去掉片头配乐静音，加入轻微延迟和结尾淡出，输出双声道 AAC。复现时使用空的目标文件名，脚本不会覆盖已生成的有声成片。

```powershell
python -X utf8 promo/mix.py
python -X utf8 promo/verify.py release/EchoDesk-Promo.mp4
```
