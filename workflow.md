# 漫画翻译工作流

每次任务先确认源文件、作品名、目标章节、原文和目标语言、阅读方向及选页范围。接续时查 [进度](PROGRESS.md)、[译名](glossary.md) 和对应章节清单。翻译、修页、重打包前阅读 [质量复核指南](QUALITY_CONTROL.md)。

以下 PowerShell 示例在工作区根目录运行。示例取一张封面、两张需翻译的正文和一张无字页，实际范围以看图结果为准。

## 1. 导入原页

```powershell
$tools = './ocr_workflow/tools'
$ocrPython = './.ocr/venv/Scripts/python.exe'
$pdfPython = "$env:USERPROFILE/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe"
$issue = '样书-卷一'
& $ocrPython "$tools/ingest_issue.py" 'D:\Comics\样书.cbz' --issue $issue
```

- 输入可以是 CBZ、ZIP 或图片目录。目录会递归取图，按路径中的数字自然排序。每个原刊标识在工作区唯一，建议包含书名和卷期，保留名为 `chapters`。省略 `--issue` 时采用源文件去后缀的名称或目录名。已有数据会阻止重复导入。
- `pages/<原刊标识>/inventory.json` 记录来源、原文件名、页 ID 和导入页 SHA256。页 ID 从 `0001` 起，每本独立编号。常规 JPEG 保留原字节，有方向标记需旋转的图、PNG 和 WebP 转成正向 JPEG，透明区域铺白。保留源包供对照。
- 核对文件名排序、封面、跨页、正文起止、广告后续页和附录。按用户要求决定翻译范围，在章节目录的 `notes.md` 里记录跳页、裁剪和特殊保留项的理由。

## 2. 建立章节清单

```powershell
& $pdfPython "$tools/chapter_package.py" init --series '样书' --year 2024 --chapter 1 --source $issue 'c1,2-3,w4'
$selection = './work/chapters/样书(2024)_1/selection.json'
```

`--source` 后跟原刊标识和页码。普通页码表示翻译，`c1` 表示保留第 1 页作封面，`w4` 表示经核实的无字正文。`2-5` 包含首尾，`all` 把全部页面作为待译正文。每本可选一张前置封面，也可直接从正文开始。封面和无字页直接使用导入原图，均须目检。需要翻译的封面按普通页选入。

多本合章时按阅读顺序重复 `--source`，例如 `--source 卷一 'c1,2-5' --source 卷二 'c1,3-8'`。每本内部页码递增且唯一。同一本拆章时分别建清单。年份可省略，章节号支持文字。名称使用合法的 Windows 文件名。

`init` 创建选页清单和缺失的逐页译稿。接续时复用已有清单。每个源页共用一份译稿和成图，如需并存不同译版，应使用独立的原刊标识。

## 3. 识别和翻译

```powershell
& $ocrPython "$tools/ocr/local_ocr.py" run --issue $issue --pages 2 3
& $ocrPython "$tools/ocr/local_ocr.py" compact --issue $issue --input "./work/$issue/ocr/0002.ocr.json"
```

按原刊分别运行，只传需翻译的页码。默认英文模型，其他语言可试用本机 `--recognizer PP-OCRv5_server_rec` 并先核对样页。`compact` 可选，便于按文字 ID 取原文。原图与模型参数匹配时复用缓存。保留原 OCR，在译稿中纠错。

逐格核对说话人、断词、阅读顺序、语气、数字和专名。对白、旁白、标题和能安全处理的拟声词按语境翻译。压画面的艺术字、商标、签名等按任务约定保留或加旁注。将新增译名记入 [译名表](glossary.md)。

填写 `work/<原刊标识>/0002/text.json` 等逐页文件，使用 UTF-8。`en` 存放核对后的原文，`zh` 存放译文。下例坐标仅示意，须按原图像素实测。

```json
{
  "page": "0002.jpg",
  "items": [
    {"bbox": [45, 130, 190, 57], "en": "", "zh": "", "erase": "all", "erase_thresh": 250, "bg": [255, 255, 255]},
    {"bbox": [40, 120, 210, 80], "en": "Hello!", "zh": "你好！", "erase": "none", "style": "dialogue", "font_size": 26, "ocr_ids": ["0002-L001"]}
  ]
}
```

`bbox` 为原图左上角起算的 `[x,y,宽,高]`。清稿项的原文和译文都留空，放在绘字项之前。疑点写入 `source_note`。如需裁剪混合页，在清单对应页和该页译稿顶层写入相同的 `crop_bbox`，先在原图坐标嵌字，再裁剪。普通横向跨页整页保留。

## 4. 渲染与逐页验收

```powershell
& $ocrPython "$tools/render_issue.py" $issue 2 3
& $pdfPython "$tools/chapter_package.py" check $selection
```

成图在 `work/<原刊标识>/rendered/`，每页渲染报告在对应译稿旁。`check` 检查来源、OCR、译稿、成图、坐标和警告，并在章节 `review/visual_review.json` 中生成待审条目。对照原图查看所有入选页，正文按原生尺寸检查残字、边框、漏译和溢出。逐页通过后才把对应 `status` 从 `pending` 改为 `passed`，记录保留项和修订结果。修页后重渲并重跑 `check`，文件哈希变动的页面会回到待审状态。

## 5. PDF 交付

```powershell
& $pdfPython "$tools/chapter_package.py" pack $selection
& $pdfPython "$tools/review_pdf_chapters.py" $selection
```

`pack` 将 PDF 直接写入 `output/样书(2024)_1.pdf`，无年份时为 `output/样书_1.pdf`。每张入选图占一页，按 144 像素/英寸换算尺寸，直接嵌入 JPEG。章节目录保留双语脚本 `translation.md`、`translation_segments.jsonl` 和验证结果。

使用 Poppler 渲染后查看 `review/pdf_contact.png` 和 `review/pdf_pages/` 下的逐页预览。核对选页顺序、阅读方向、封面书签、横跨页和修订页，必要时在 PDF 中放大检查。确认当前 PDF 通过后，将 `review/pdf_visual_review.json` 的 `status` 改为 `passed` 并记下检查结果。

```powershell
& $pdfPython "$tools/chapter_package.py" verify $selection
```

以 `review/validation.json` 中的 `verified` 为交付依据。`structure_verified` 表示结构已通过，仍需完成 PDF 目检。修订后重新检查受影响的页面并打包验证。更新进度、术语和交付路径。

## 运行环境

本机使用工作区的 OCR 虚拟环境进行导入、识别和嵌字，PDF 工具使用包含 Pillow、ReportLab 和 pypdf 的 Python。命令示例中的解释器路径可替换。PDF 预览依赖 PATH 中的 `pdftoppm`。读取任何配置文件前先询问用户，代码中不用表情符号。
