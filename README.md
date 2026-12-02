# PPT Photo Corrector

[![tests](https://github.com/tolshao/ppt-photo-corrector/actions/workflows/tests.yml/badge.svg)](https://github.com/tolshao/ppt-photo-corrector/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

将侧面拍摄的投影/PPT 照片自动矫正为正视图，并抑制投影仪刷新与手机滚动快门共同造成的水平明暗、偏色条纹。

> 本项目只在本地处理图片，不上传照片或调用在线服务。

## 视频会议照片与无损 PDF

在仓库根目录安装依赖后，按需要选择命令：

```bash
python meeting_slide.py preview photo.jpg corners.png
python meeting_slide.py export photo.jpg slide.jpg --aspect 16:9
python meeting_slide.py pdf corrected_jpg slides.pdf
python meeting_slide.py pdf original_photos corrected_slides.pdf --rectify --aspect 16:9
```

校正时先核对预览中的四角。已有 JPG 时使用第三条命令，JPEG 原始数据直接嵌入 PDF。第四条命令从原照直接生成 PDF，透视校正后的像素采用无损压缩。目录按文件名升序排列，每图一页。

## 功能

- 自动检测投影区域的四个角点并进行透视变换
- 默认输出为常见的 16:9 PPT 比例，也支持 4:3 或保持检测比例
- 估计沿横向缓慢变化的二维频闪条纹场，降低条纹而尽量保留文字边缘
- 自动批量处理当前目录中的图片
- 支持手动指定四角，便于处理自动检测失败的复杂场景
- 支持 JPG、JPEG、PNG、BMP、TIFF、WebP、HEIC 和 HEIF
- 可生成角点标注图，方便检查自动检测结果

## 工作原理

处理流程分为两步：

1. 从缩小后的图像中分割高亮、偏冷或中性的投影区域，结合凸包和长直线寻找四边形边界，再通过单应性变换拉正。
2. 拉正后先沿水平方向平滑掉文字等局部结构，然后从竖直方向提取周期性 RGB 偏移并反向补偿。与整图模糊相比，这种方式更有利于保留文字和图表细节。

## 环境要求

- Python 3.10 或更高版本
- NumPy
- OpenCV
- HEIC/HEIF 还需要以下任意一种：
  - `pillow-heif`
  - ImageMagick（macOS 可执行 `brew install imagemagick`）

安装基础依赖：

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
```

如需通过 Python 直接读取 HEIC：

```bash
python3 -m pip install pillow-heif
```

## 快速开始

### 图形界面

安装依赖后启动：

```bash
python3 ppt_photo_corrector_gui.py
```

可以直接把一张或多张图片拖入窗口，也可以点击“选择图片”。点击“开始处理”后，程序会在第一张图片所在目录自动新建 `corrected/` 文件夹，并把这一批结果写入其中。界面提供：

- 16:9、4:3 和自动比例
- `0` 到 `1.5` 的去频闪强度
- 可选的角点检查图
- 进度和单张失败提示
- 完成后直接打开输出文件夹

拖拽由 TkinterDnD 提供，支持 Windows 与 macOS；即使拖拽组件加载失败，文件选择按钮仍可使用。

### 命令行

处理当前文件夹中的全部支持图片：

```bash
python3 ppt_photo_corrector.py
```

处理指定图片：

```bash
python3 ppt_photo_corrector.py IMG_4287.HEIC
```

输出默认写入当前目录的 `corrected/`。

第一次处理某种拍摄构图时，建议保存角点检测图：

```bash
python3 ppt_photo_corrector.py IMG_4287.HEIC --debug
```

检查 `corrected/IMG_4287_corners.jpg` 中的绿色四边形是否贴合 PPT 边界。

## 常用参数

增强或减弱频闪抑制：

```bash
python3 ppt_photo_corrector.py photo.jpg --flicker-strength 1.2
python3 ppt_photo_corrector.py photo.jpg --flicker-strength 0.7
```

关闭频闪抑制，只做透视矫正：

```bash
python3 ppt_photo_corrector.py photo.jpg --flicker-strength 0
```

处理 4:3 PPT，或不强制宽高比：

```bash
python3 ppt_photo_corrector.py photo.jpg --aspect 4:3
python3 ppt_photo_corrector.py photo.jpg --aspect auto
```

自动检测失败时，按左上、右上、右下、左下的顺序指定原图像素坐标：

```bash
python3 ppt_photo_corrector.py photo.jpg \
  --corners "420,600;5100,850;5250,3500;360,3650"
```

查看全部参数：

```bash
python3 ppt_photo_corrector.py --help
```

更完整的中文说明见 [`docs/使用说明.md`](docs/%E4%BD%BF%E7%94%A8%E8%AF%B4%E6%98%8E.md)。

## 局限性

- PPT 四边严重遮挡、过曝或超出照片时，自动检测可能失败，可使用 `--corners`。
- 算法主要针对水平滚动快门条纹；局部摩尔纹、严重失焦和已经丢失的高光细节无法完全恢复。
- 不同投影设备的条纹周期不同，可通过 `--band-sigma` 在通常的 `8` 到 `25` 范围内调节。

## 隐私与示例图片

仓库默认忽略常见图片格式、`corrected/` 和角点调试图，避免误提交会议内容或参会人员照片。若需要发布示例，请先确认图片不含敏感信息，再使用 `git add -f` 明确添加。

## 开发与测试

```bash
python3 -m unittest discover -s tests -v
python3 -m py_compile ppt_photo_corrector.py
```

## 桌面版下载与构建

无需安装 Python 的桌面版本发布在 [GitHub Releases](https://github.com/tolshao/ppt-photo-corrector/releases)：

- Windows x64：解压后运行 `PPT-Photo-Corrector.exe`
- macOS Apple Silicon：适用于 M1/M2/M3/M4/M5 等芯片
- macOS Intel：适用于 Intel Mac

macOS 应用目前没有 Apple 开发者签名。首次启动若被 Gatekeeper 阻止，请在 Finder 中右键应用并选择“打开”，或前往“系统设置 → 隐私与安全性”确认打开。

发布构建由 [`.github/workflows/release.yml`](.github/workflows/release.yml) 完成。PyInstaller 不能跨平台编译，因此工作流分别在 Windows、macOS ARM 和 macOS Intel runner 上原生构建。创建版本 Release：

```bash
git tag v1.1.0
git push origin v1.1.0
```

TkinterDnD 的原生库通过 `packaging/hook-tkinterdnd2.py` 一并打包。

欢迎通过 Issue 报告无法识别的构图；请优先提供经过脱敏或合成的图片。

## 作为 AI Skill 使用

仓库根目录同时符合 Codex Skill 结构：

```text
ppt-photo-corrector/
├── SKILL.md
├── agents/openai.yaml
├── ppt_photo_corrector.py
└── ...
```

AI 读取 [`SKILL.md`](SKILL.md) 后，会调用与人工 CLI 相同的脚本，并按任务选择宽高比、频闪强度、调试角点和手动角点回退方式。Skill 默认允许根据“侧拍 PPT 拉正、投影频闪去除”等请求自动触发。

发布到 GitHub 后，可将整个仓库安装到 Codex skills 目录：

```bash
git clone https://github.com/aeolus-yang/PPT-Photo-Corrector.git \
  ~/.codex/skills/ppt-photo-corrector
```

重启或重新加载 Codex 后，可以直接请求：

```text
使用 $ppt-photo-corrector，把当前文件夹中的侧拍 PPT 拉正并去除频闪，先生成角点检查图。
```

也可以让支持从 GitHub 安装 Skill 的客户端直接安装仓库根目录。Skill 不会把图片上传到网络，且不会自动提交会议照片。

## 许可证

本项目采用 [MIT License](LICENSE)，可供个人、团队和 AI 工作流使用、修改与分发。

版本变化见 [CHANGELOG.md](CHANGELOG.md)。
