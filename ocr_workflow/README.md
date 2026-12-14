# 漫画翻译工具

完整命令和文件示例见 [工作流](../workflow.md)。

| 入口 | 用途 |
|---|---|
| `tools/ingest_issue.py` | 导入 CBZ、ZIP 和图片目录，生成页码及来源表 |
| `tools/source_pages.py`、`tools/selection.py` | 按原刊标识解析原页和章节选页 |
| `tools/ocr/local_ocr.py` | [本地 OCR 与精简载荷](tools/ocr/README.md) |
| `tools/compose.py` | 按核对后的 OCR 行和坐标编写译稿 |
| `tools/render_issue.py` | 从逐页译稿清稿、嵌字、裁剪并记录成图哈希 |
| `tools/chapter_package.py` | `init` 建章、`check` 准备目检、`pack` 打包、`verify` 验收 |
| `tools/chapter_pdf.py` | 嵌入 JPEG 并检查页面几何、图像字节和书签 |
| `tools/review_pdf_chapters.py` | 用 Poppler 生成 PDF 预览和待审记录 |
