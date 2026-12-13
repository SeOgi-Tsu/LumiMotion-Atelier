# 用 Google 制作立绘模型

手里有 Gemini API Key、希望选好图后自动完成，选 **Google Gemini 官方 API**。平时只用 Flow 网页，选 **Google Flow · 导回图层**。两条路径共用同一套本地绑定程序。

## Gemini 官方 API

1. 用自己的 Google 项目在 [Google AI Studio](https://aistudio.google.com/apikey) 管理密钥与用量，确认有 [Gemini Nano Banana 3](https://aistudio.google.com/docs/models/gemini-nano-banana-3) 的访问权限。API 结算和 Flow 网页额度分开核实。
2. 在风笺点 **导入立绘**，选择 **Google Gemini 官方 API**，只在本机表单填入密钥。命令行和 Skill 可使用本地环境变量 `GEMINI_API_KEY`。不要向聊天窗口提供密钥。
3. 标准最多两次请求，先生成语义分区图，再生成六个全画布 PNG。精拆最多四次请求，另补闭眼线和说话口型。直播精修最多十次，在精拆基础上再请求六份眼部与衣装细节。支持选择 1K 和 2K。确认允许上传和计费后才开始。收费基于 Google 项目实际用量，单次请求可含多张图片。
4. 完成后检查双眼、闭嘴、半睁眼、手腕和转头时的发丝接缝。用 **开播试镜** 听一段人声。满意后导出模型。

程序使用 [Interactions API](https://aistudio.google.com/docs/interactions-overview) 和官方[图层分离格式](https://aistudio.google.com/docs/image-generation#layer-decomposition)。处理副本随请求直接发送至 Google，传入 `store: false`。这项设置只控制交互存储，服务方的处理与保留仍以账户条款为准。风笺保存图层、哈希和少量回执信息供本机续做。不要公开项目目录。

**超时先查用量。** 结果不明时会停止，不自动再发。收到的完整图片会缓存在本机，校准失败后可以继续原任务。未返回完整图层、透明度不符合要求或重复图片会触发检查。已获得分区时可用已有部件合成。Gemini 接口没有 RH 或 ZZAI 的任务号接回流程。

## 只有 Flow 网页额度

风笺不会接管 Google 登录、浏览器 Cookie 或个人 Flow 项目。Flow 中的提取由你自己进行，网页可用功能和费用随账号而定。先查看 [Google 的图片编辑与 Image Extract 说明](https://support.google.com/flow/answer/16729550?hl=en)。

1. 导入原图，选 **Google Flow · 导回图层 → 工作包**。解压后得到 `source.png`、`extract.txt`、说明和分部件提示词。工作图可能为匹配长宽比增加透明留白。
2. 打开 [Google Flow](https://flow.google.com/)，在自己的项目里导入 **source.png**。选择图像编辑的 **Image Extract**。一次可提取至多六层。若界面允许填写分层说明，可使用 `extract.txt` 中的内容。
3. 尽量分出后发、身体、素面、双眼和前发。保持原始坐标与完整画布。下载 PNG，不裁边、不截屏、不把几层拼在一张图上。若某层合并了，回到同一张 `source.png`，用工作包的单层提示词补这一层。
4. 回到原来的风笺项目，拖入多张 PNG 或一个 ZIP。风笺会按文件名、透明区域和位置推测部件。**逐张看缩略图**，有猜错的用下拉框改。底色和合成预览选“忽略”。添加错文件时可清空暂存列表，原图不受影响。
5. 选 **使用已导图层绑定**。这一步在本机完成。没有分区图时，至少要有身体、素面和前发或后发之一，背景应透明或可可靠分离。复杂背景和手指等细节优先补一张分区图。

| 目标文件名 | 应该看到什么 |
| --- | --- |
| `body.png` | 颈部、身体、衣服和手臂，遮住的衣料补全 |
| `back.png` | 位于身体和头部后方的发束 |
| `face.png` | 没有眼睛、眉毛或嘴唇的脸，含补齐的额头 |
| `fringe.png` | 刘海和挡在身体前面的发束，头饰下方补齐 |
| `eyes.png` | 同一画布上的一对睁眼，含眼白、瞳孔、睫线和高光 |
| `map.png` | 按 `prompts/map.txt` 生成的纯色色块图，区分头发、手、兽耳和尾巴等 |
| `closed.png` | 一对自然闭合的睫线 |
| `mouth.png` | 原唇线上一张轻轻张开的嘴 |
| `pupils.png` | 一对完整虹膜，含上睑挡住的圆弧 |
| `whites.png` | 不带虹膜的眼白和睫线，与虹膜成对使用 |
| `happy.png` | 笑眼时上弯的睫线，区别于自然闭眼 |
| `ornament.png` | 单独补出的发饰 |
| `fabric.png` | 按提示词配色的衣装分区，可用黑底 |
| `lining.png` | 去掉活动配饰及外披后补全的衣装，与衣装分区成对使用 |

部件都可以分次导入。单张最多 30 MiB，单次最多 96 MiB，最多暂存 16 张。只导入分区图也可以绑定，缺少的遮挡补画无法凭空恢复。颜色图缺少手和尾巴时，程序不会给没有轮廓依据的部件强加独立控制。

## 命令行例子

在项目根目录运行。Windows 便携包可将 `python` 换成 `.\runtime\python.exe`。第一条和第二条分别用于准备工作包和导回。运行第二条前把返回图按上表命名。

```powershell
python -B studio.py flow-kit "D:\画稿\星.png" --out "D:\交接\星-Flow.zip"
python -B studio.py build "D:\画稿\星.png" --engine flow --layers "D:\交接\星-返回层" --out "D:\交付\星-Flow"
```

已明确选择 API 付费制作且在本机配置好密钥时，精拆可用下列命令。

```powershell
python -B studio.py build "D:\画稿\星.png" --engine gemini --tier fine --resolution 2K --allow 4 --out "D:\交付\星-Google"
```

本版已在模拟 Google 接口上跑完分层、补画、缓存恢复和打包。Flow 导入使用一套由 RH 输出的真实图层验证，Google 网页提取和 API 实际计费尚未验证。
