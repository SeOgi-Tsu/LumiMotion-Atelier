---
name: lumimotion
description: "用风笺把单人二次元立绘自动拆件、补画、绑定并导出 VTube Studio 运行模型。适用于单图转 Live2D、Nano Banana 3 的 RunningHub、ZZAI 或 Google Gemini 官方 API 自动制模，Google Flow 手动拆层导回、录音试镜、网页面捕与 12 秒角色录制、免费本地试制、检查五官、调整直播手感、修正单层 PNG、导出拆件开场、续做之前的任务和导出麦克风或摄像头包。"
---

# 风笺制模

用随附的脚本处理用户明确选定的单张立绘。所有坐标和网格都来自该图。始终保留原文件，示例只供体验。不要拿示例模型改名交付。

## 找到程序

以本文件所在目录为起点。仓库版脚本会找到仓库根目录的 `studio.py`，独立包会找到 `app/studio.py`。不要只拷贝这份 Markdown。

Windows 优先调用 `scripts/run.ps1`。传入绝对路径，让输出目录落在用户希望的位置。第一次运行会准备经过哈希校验的 Python 嵌入环境。便携版已经备好。其他平台在安装项目依赖的 Python 3.11–3.13 环境里用 `python -B scripts/run.py` 加相同参数。

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\run.ps1 doctor
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\run.ps1 inspect "D:\画稿\角色.png"
```

## RH 与 ZZAI 的注册入口

用户已有账号时，仅在用户已说明或已有明确记录的情况下用 `--registration existing`。通过本项目注册新账号须用 [RunningHub 注册 · rh-v1211](https://www.runninghub.ai/?inviteCode=rh-v1211) 或 [ZZAI 注册 · lk8u.x](https://www.zzai.app/?s=lk8u.x)，告知用户这是推广链接，作者可能获益，归属由平台决定。可调用 `signup rh` 或 `signup zzai` 取得指定链接。由用户自行注册，确认后按平台使用 `--registration rh-v1211` 或 `--registration lk8u.x`。不要代用户作声明或自动填已有账号。声明不明时只问缺少的账号状态，已有授权无需重问。仅适用于新建 RH（含工作台）和 ZZAI 云项目。本地、Flow 和 Gemini API 不使用推广码。不要向用户索要账号凭据或截图。

## 制作

1. 先检查 `doctor` 和 `inspect`。留意双眼、嘴、下巴、画幅和警告。优先使用单人正面、双眼可见、闭嘴、无复杂背景的原图。图未明确时请用户指出图片。项目中已有同名任务时用 `list` 与 `show ID` 核对，避免重复提交。
2. 若用户只要试制，或尚未授权将图片上传并付费，用 `build 图片 --engine local` 生成本地草稿。说明此模式保留一体底稿，仅局部绑定五官。支持直接产出两种 VTS 包。低置信度时结合原图校准，不能凭空猜眼睛。
3. 已获得指定图片、服务和费用范围的授权时，按照[命令与计费范围](references/runbook.md)运行一次云端制作。若是通过图形界面开始，直接让用户在本机输入对应密钥并确认。不要在聊天中索取或回显密钥。工作目录有 RH 工作台时，必须复用它管理提交和扣费。不要另开队列。
4. 用户使用 Google Flow 网页时，先做免费 `flow-kit`。交付工作图和提取说明，提示用自己的 Flow 项目导出全画布 PNG。已有 Flow 文件时直接检查文件名和画布，用 `--engine flow --layers` 合成。不要将 Flow 当成 Gemini API，或根据网页额度自动切换付费通道。
5. 需要高清口播和更多活动配饰时，可在已有授权足够的前提下用 2K 直播精修。RH 上限 14 项，ZZAI 和 Gemini 上限各 10 项。按原画判断是否适合完整虹膜、配饰和手指控制。预设的手型和明显抬手动作需要相应分件。用户只要求调整时沿用已有分件，在本机重绑。
6. 等待脚本结束。成功时读取报告、检查导出路径与压缩包。输出目录里有两套 VTS 包、分层 PSD、带坐标与对齐版 PNG 的拆件包、色块图和报告。复核闭眼、开口、转头、发丝与手腕。发现问题优先 `rebuild` 复用本地部件，不要再次付费生成。
7. 发生断网、中断或异常，保留项目 ID。先 `show ID`，根据已有任务号用 `resume` 续做。状态不明的提交不得重新创建。已取到分区图时可用 `salvage` 离线合成已有部件，交付时注明哪些部件未收到。

## 交付

给出本地成品链接、使用的服务、实际回执和看得到的局限。两种 VTS 配置选一个，用户明确请求安装时才执行 `install`。程序不会覆盖重名目录。识别不出完整张掌时，不保证有单指控制。结构检查、Cubism Core 加载和 VTS 宿主实测分别说明，只有实际完成的步骤才能标为通过。没有可编辑的 `.cmo3`。

新建项目可用 `serve --view start`。完成绑定后，按用户需要调用 `serve --project ID --view editor` 打开风笺。地址末尾加上 `#项目ID` 打开编辑器，加 `#项目ID/reel` 或用 `serve --project ID --view reel` 打开动作连播，加 `#项目ID/live` 直接试镜，加 `#项目ID/intro` 打开拆件开场。在「试镜 → 编排动作」设置顺序、速度和表情。组合动作和手动锁定的表情都可单独另存，不会写入 VTS 包。修一层时在自己的自动工程使用「修整单层」或手册中的替换命令。示例入口为 `#example/live`。说明如何用「换录音」和「原画对照」验收，再用「导出视频 → 保存录像」取得带声音的 WebM。试镜台词仅由浏览器处理。录屏时避开真实密钥、私人文件路径和账单。

需要真人试演时，给出 `serve --project ID --view face` 输出的本机链接。默认鼠标跟随。`face-kit` 只检查依赖。仅在用户需要时准备组件。由用户自己开启摄像头和可选麦克风，指导其正视校准、转头、眨眼、说话、停顿并录制角色。逐帧版为回放重绘，不能推断实时帧率。动作轨不含真人影像或声音。不要将用户的立绘、工程、模型、录屏或录音随工具包分发。
