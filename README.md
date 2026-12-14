# Comic Translation Workflow

[English](#comic-translation-workflow) · [简体中文](#漫画翻译工作流)

Turn a CBZ, ZIP, or folder of comic scans into a translated chapter PDF. The tools run OCR locally, clean and letter the regions you specify, and check the exported PDF against the reviewed pages. You supply the translations, confirm reading order, and review the artwork. The default setup is for English comics translated into Simplified Chinese.

You can split one issue into chapters or combine several issues in reading order. Covers and wordless pages can pass through unchanged after import. A two-page spread stays on one landscape PDF page.

## OCR and acknowledgments

This workflow uses the open-source **[PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR)** toolkit from the PaddlePaddle community. Thanks to the contributors to PaddleOCR, [PaddlePaddle](https://github.com/PaddlePaddle/Paddle), and [PaddleX](https://github.com/PaddlePaddle/PaddleX). These upstream repositories publish their code under Apache-2.0. [PaddleOCR license](https://github.com/PaddlePaddle/PaddleOCR/blob/main/LICENSE)

[The OCR runner](ocr_workflow/tools/ocr/local_ocr.py) uses CPU inference. [The model downloader](ocr_workflow/tools/ocr/download_models.py) fetches the official PP-OCRv5 models during setup.

| Task | Model |
| --- | --- |
| Locate text | `PP-OCRv5_server_det` |
| Recognize English text by default | `en_PP-OCRv5_mobile_rec` |
| Choose an alternative recognizer | `--recognizer PP-OCRv5_server_rec` |

The local workflow handles page selection, OCR caching, lettering, review records, and PDF export. The OCR output provides text and coordinates for the translator. [Upstream OCR documentation](https://www.paddleocr.ai/latest/en/version3.x/pipeline_usage/OCR.html)

## Quick start

### 1. Set up on Windows

Run the examples in one PowerShell session from the repository root. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and put [Poppler](https://poppler.freedesktop.org/)'s `pdftoppm` on your `PATH`. Check the [font paths](ocr_workflow/tools/core/render.py) for the styles you use. Dialogue defaults to `C:/Windows/Fonts/simhei.ttf`.

```powershell
$tools = './ocr_workflow/tools'
$python = './.ocr/venv/Scripts/python.exe'
& "$tools/ocr/setup.ps1" -Python '3.12'
uv --no-config pip install --python $python Pillow reportlab pypdf
Get-Command pdftoppm
```

Setup downloads packages and models into the local environment under `.ocr/`. The setup script uses the Aliyun PyPI mirror by default. To use PyPI, append `-IndexUrl 'https://pypi.org/simple/'` to the `setup.ps1` command.

### 2. Import and select pages

Replace the input path and issue ID. Inspect the imported scans before choosing pages. Here `c1,2,w3` keeps page 1 as the cover, translates page 2, and preserves page 3 as a wordless page.

```powershell
$issue = 'Example-01'
& $python "$tools/ingest_issue.py" 'D:\Comics\Example.cbz' --issue $issue
& $python "$tools/chapter_package.py" init --series 'Example' --chapter 1 --source $issue 'c1,2,w3'
$selection = './work/chapters/Example_1/selection.json'
& $python "$tools/ocr/local_ocr.py" run --issue $issue --pages 2
```

Use `2-8` for a range or repeat `--source` to add another issue. When resuming a chapter, reuse its `selection.json` and existing drafts.

### 3. Translate and letter the page

Compare `work/Example-01/ocr/0002.ocr.json` with `pages/Example-01/0002.jpg`. Check who is speaking and where each balloon ends. Edit `work/Example-01/0002/text.json` in UTF-8. The example assumes a white balloon. Measure your own `bbox` as `[left, top, width, height]` in original image pixels.

```json
{
  "page": "0002.jpg",
  "items": [
    {"bbox": [45, 130, 190, 57], "en": "", "zh": "", "erase": "all", "erase_thresh": 250, "bg": [255, 255, 255]},
    {"bbox": [40, 120, 210, 80], "en": "Hello!", "zh": "你好！", "erase": "none", "font_size": 26}
  ]
}
```

The first item removes the original lettering. The second places the translation inside the balloon. Keep the cleanup box clear of the balloon outline.

```powershell
& $python "$tools/render_issue.py" $issue 2
& $python "$tools/chapter_package.py" check $selection
```

Compare `work/Example-01/rendered/0002.jpg` with the source. Check the cover and wordless page too. For each page that passes inspection, change its `status` from `pending` to `passed` in `work/chapters/Example_1/review/visual_review.json`. After edits, render again and rerun `check`.

### 4. Export and verify

```powershell
& $python "$tools/chapter_package.py" pack $selection
& $python "$tools/review_pdf_chapters.py" $selection
```

Open `output/Example_1.pdf` and the contact sheet in the chapter's `review/pdf_contact.png`. Check page order, orientation, and legibility. After the PDF passes inspection, set `status` to `passed` in `review/pdf_visual_review.json`, then run the final check.

```powershell
& $python "$tools/chapter_package.py" verify $selection
```

A `verified` result in `review/validation.json` confirms that the review records match the current files and that the PDF passed the page count, size, placement, bookmark, and embedded JPEG checks.

## Files and guides

| Path | Contents |
| --- | --- |
| `pages/<issue>/` | Imported scans and source inventory |
| `work/<issue>/` | OCR results, translations, render reports, and lettered pages |
| `work/chapters/<chapter>/` | Page selection, bilingual script, previews, and review records |
| `output/` | Chapter PDFs named `Series_Chapter.pdf` or `Series(Year)_Chapter.pdf` |

Further guides are in Chinese. [Full workflow](workflow.md) · [CLI tools](ocr_workflow/README.md) · [Quality review](QUALITY_CONTROL.md) · [Glossary](glossary.md) · [Progress log](PROGRESS.md)

## License

The code and documentation in this repository are available under the [MIT License](LICENSE). Third-party libraries and models retain their respective licenses.

---

# 漫画翻译工作流

[返回英文版](#comic-translation-workflow)

从 CBZ、ZIP 或漫画图片目录制作翻译版章节 PDF。工具在本地识别文字，按指定区域清稿、嵌字，并将导出的 PDF 与复核过的页面逐一比对。译者负责核对阅读顺序、填写译文和检查画面。默认流程适用于英文漫画转简体中文。

一本原刊可以拆成多章，多本原刊也可以按阅读顺序合章。封面和无字页可直接使用导入后的原图，横向跨页在 PDF 中保留为完整一页。

## OCR 来源与致谢

本工作流使用飞桨社区开源的 **[PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR)**。感谢 PaddleOCR、[PaddlePaddle](https://github.com/PaddlePaddle/Paddle) 和 [PaddleX](https://github.com/PaddlePaddle/PaddleX) 的贡献者。上述上游仓库的代码均采用 Apache-2.0 许可证。[查看 PaddleOCR 许可证](https://github.com/PaddlePaddle/PaddleOCR/blob/main/LICENSE)

[本地 OCR 脚本](ocr_workflow/tools/ocr/local_ocr.py) 使用 CPU 推理。安装时，[模型下载脚本](ocr_workflow/tools/ocr/download_models.py) 会获取官方 PP-OCRv5 模型。

| 用途 | 模型 |
| --- | --- |
| 定位文字 | `PP-OCRv5_server_det` |
| 默认识别英文 | `en_PP-OCRv5_mobile_rec` |
| 切换识别模型 | `--recognizer PP-OCRv5_server_rec` |

OCR 为译者提供原文和坐标。选页、识别结果缓存、嵌字、复核记录和 PDF 导出由本工作流处理。[PaddleOCR 官方文档](https://www.paddleocr.ai/latest/en/version3.x/pipeline_usage/OCR.html)

## 快速开始

### 1. 在 Windows 上准备环境

在项目根目录打开 PowerShell，以下命令在同一窗口依次运行。安装 [uv](https://docs.astral.sh/uv/getting-started/installation/)，将 [Poppler](https://poppler.freedesktop.org/) 的 `pdftoppm` 加入 `PATH`，并核对所用样式的[字体路径](ocr_workflow/tools/core/render.py)。对白默认使用 `C:/Windows/Fonts/simhei.ttf`。

```powershell
$tools = './ocr_workflow/tools'
$python = './.ocr/venv/Scripts/python.exe'
& "$tools/ocr/setup.ps1" -Python '3.12'
uv --no-config pip install --python $python Pillow reportlab pypdf
Get-Command pdftoppm
```

首次安装会下载依赖和模型，运行环境位于 `.ocr/`。安装脚本默认使用阿里云 PyPI 镜像。使用官方 PyPI 时，在 `setup.ps1` 命令末尾加上 `-IndexUrl 'https://pypi.org/simple/'`。

### 2. 导入漫画并选页

把示例路径和原刊标识换成自己的。导入后先看图确认页序，再选页。示例中的 `c1,2,w3` 表示保留第 1 页原封面，翻译第 2 页，原样保留已确认无字的第 3 页。

```powershell
$issue = 'Example-01'
& $python "$tools/ingest_issue.py" 'D:\Comics\Example.cbz' --issue $issue
& $python "$tools/chapter_package.py" init --series 'Example' --chapter 1 --source $issue 'c1,2,w3'
$selection = './work/chapters/Example_1/selection.json'
& $python "$tools/ocr/local_ocr.py" run --issue $issue --pages 2
```

连续页码可写成 `2-8`。多本合章时按顺序重复 `--source`。继续已有章节时，沿用该章的 `selection.json` 和逐页译稿。

### 3. 核译、清稿与嵌字

对照 `work/Example-01/ocr/0002.ocr.json` 和原图 `pages/Example-01/0002.jpg`，核对发言人和气泡边界。用 UTF-8 编辑 `work/Example-01/0002/text.json`。下例适用于白底气泡，`bbox` 按原图像素填写 `[左上角横坐标, 左上角纵坐标, 宽, 高]`，实际坐标需逐页测量。

```json
{
  "page": "0002.jpg",
  "items": [
    {"bbox": [45, 130, 190, 57], "en": "", "zh": "", "erase": "all", "erase_thresh": 250, "bg": [255, 255, 255]},
    {"bbox": [40, 120, 210, 80], "en": "Hello!", "zh": "你好！", "erase": "none", "font_size": 26}
  ]
}
```

第一项清除原字，第二项在气泡内排入译文。清稿框应避开气泡边线。

```powershell
& $python "$tools/render_issue.py" $issue 2
& $python "$tools/chapter_package.py" check $selection
```

将 `work/Example-01/rendered/0002.jpg` 与原图对照，也要检查封面和无字页。每页目检通过后，在 `work/chapters/Example_1/review/visual_review.json` 中将对应页的 `status` 从 `pending` 改为 `passed`。修改译稿后重新渲染并运行 `check`。

### 4. 导出与验证

```powershell
& $python "$tools/chapter_package.py" pack $selection
& $python "$tools/review_pdf_chapters.py" $selection
```

打开 `output/Example_1.pdf` 和章节目录下的 `review/pdf_contact.png` 联系表，检查页序、横竖方向和文字可读性。目检通过后，将 `review/pdf_visual_review.json` 中的 `status` 改为 `passed`，再执行最终验证。

```powershell
& $python "$tools/chapter_package.py" verify $selection
```

当 `review/validation.json` 显示 `verified` 时，复核记录与当前文件匹配，PDF 的页数、尺寸、图片位置、封面书签和嵌入 JPEG 也已通过检查。

## 文件与指南

| 路径 | 内容 |
| --- | --- |
| `pages/<原刊标识>/` | 导入原页与来源清单 |
| `work/<原刊标识>/` | OCR 结果、译稿、渲染报告与成图 |
| `work/chapters/<章节名>/` | 选页清单、双语脚本、预览与复核记录 |
| `output/` | 章节 PDF，命名为 `书名_章节.pdf` 或 `书名(年份)_章节.pdf` |

[完整工作流](workflow.md) · [命令行工具](ocr_workflow/README.md) · [质量复核指南](QUALITY_CONTROL.md) · [译名表](glossary.md) · [进度表](PROGRESS.md)

## 许可证

本仓库的代码和文档采用 [MIT 许可证](LICENSE)。第三方依赖和模型各自遵循其原有许可条款。
