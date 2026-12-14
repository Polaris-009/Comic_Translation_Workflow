# 本地漫画 OCR

按 [工作流](../../../workflow.md) 导入原刊并核图选页后，从工作区根目录运行。

```powershell
& ./.ocr/venv/Scripts/python.exe ./ocr_workflow/tools/ocr/local_ocr.py run --issue '样书-卷一' --pages 2 3
& ./.ocr/venv/Scripts/python.exe ./ocr_workflow/tools/ocr/local_ocr.py compact --issue '样书-卷一' --input './work/样书-卷一/ocr/0002.ocr.json'
```

原始结果与检测框预览位于 `work/<原刊标识>/ocr/`，精简结果在其 `compact/` 子目录。每次只传一本中的待译页。默认复用匹配的缓存，`--force` 会重新识别。原文纠错和译文写入对应页的 `text.json`。

环境和模型位于根目录 `.ocr/`。`setup.ps1` 和 `download_models.py` 用于恢复环境。读取配置文件前先询问用户。
