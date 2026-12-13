# 代码、素材和外部服务

## 源码

风笺的程序、脚本、界面与文档按 [MIT](LICENSE) 提供。`atelier/moc.py` 参考并移植了 [PrismRig](https://github.com/baobao2333/PrismRig) 及 KomaRig 的 MOC3 数据布局，保留了[原有署名和许可证](licenses/PrismRig.txt)。

## 示例

`example/` 中的凛为本项目制作的示例角色，包含一张生成的立绘和由它自动生成的文件。截图沿用同一角色。示例随项目提供，用于学习、录制本工具的演示、测试和复现。源码许可证只适用于代码与文档。独立发布角色、用作商业形象或重新授权前，请确认素材使用范围。用户自己的立绘、生成结果和账号不随项目分发。

## 运行环境

源码仓库没有内置 Python 解释器。Windows 便携包按 [runtime-lock.json](runtime-lock.json) 指定的 SHA-256 解包以下原版组件，保留依赖附带的许可证和第三方声明。安装器在本机 `runtime/` 内准备相同环境。

| 组件 | 上游 | 包内文件 |
| --- | --- | --- |
| CPython | [Python Windows 发行版](https://www.python.org/downloads/windows/) | `runtime/LICENSE.txt` |
| NumPy | [numpy](https://pypi.org/project/numpy/2.2.6/) | `runtime/Lib/site-packages/numpy-2.2.6.dist-info/LICENSE.txt` |
| Pillow | [Pillow](https://pypi.org/project/Pillow/12.1.1/) | `runtime/Lib/site-packages/pillow-12.1.1.dist-info/licenses/` |
| OpenCV | [opencv-python-headless](https://pypi.org/project/opencv-python-headless/4.12.0.88/) | `runtime/Lib/site-packages/cv2/LICENSE.txt` 和 `LICENSE-3RD-PARTY.txt` |

## 第三方产品

Live2D、Cubism、VTube Studio、RunningHub、ZZAI 和 Nano Banana 等名称用于说明兼容格式或外部服务。风笺为独立项目。仓库与便携包均不包含 Cubism Editor、Cubism Core、Live2D SDK、VTube Studio、第三方服务凭据或模型权重。网页只读取风笺自己保存的插值数据，不能直接加载任意第三方 MOC3。

云端模式通过用户选择的服务完成图像生成，遵循该服务自己的价格、隐私条款、地区和账户权限。分发前应检查服务可用性和素材授权。