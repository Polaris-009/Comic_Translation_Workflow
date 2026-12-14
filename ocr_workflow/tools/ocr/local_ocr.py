"""Project-local, CPU-only OCR. Never edits source, translation, or CBZ files."""
import argparse
from contextlib import chdir
import hashlib
import importlib.metadata
import json
import math
import os
from pathlib import Path
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[3]


sys.path.insert(0, str(ROOT / 'ocr_workflow/tools'))
from source_pages import issue_name, page_id, source_path, write_json


def cache_signature(args):
    names = ["PP-OCRv5_server_det", args.recognizer]
    files = []
    for name in names:
        folder = ROOT / ".ocr" / "models" / name
        for path in sorted(folder.glob("*")):
            if path.is_file():
                stat = path.stat()
                files.append([name, path.name, stat.st_size, stat.st_mtime_ns])
    metadata = dict(versions={p:importlib.metadata.version(p) for p in ["paddleocr","paddlepaddle","paddlex"]},
                    models=names, model_files=files, max_side=1600, threads=args.threads,
                    mkldnn=not args.no_mkldnn, recognition_batch_size=8, schema=1)
    return hashlib.sha256(json.dumps(metadata,sort_keys=True).encode()).hexdigest()


class MemorySampler:
    def __init__(self):
        import psutil
        self.process = psutil.Process()
        self.peak_rss = self.process.memory_info().rss
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.sample, daemon=True)

    def sample(self):
        while not self.stop.wait(0.05):
            self.peak_rss = max(self.peak_rss, self.process.memory_info().rss)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *args):
        self.stop.set()
        self.thread.join()
        self.peak_rss = max(self.peak_rss, self.process.memory_info().rss)


def initialize(threads, recognizer, mkldnn):
    for key in ["OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"]:
        os.environ[key] = str(threads)
    os.environ["PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK"] = "True"
    os.environ["PADDLE_PDX_CACHE_HOME"] = str(ROOT / ".ocr" / "cache" / "paddlex")
    os.environ["PADDLEOCR_HOME"] = str(ROOT / ".ocr" / "cache" / "paddleocr")
    os.environ["HF_HOME"] = str(ROOT / ".ocr" / "cache" / "huggingface")
    os.environ["PADDLE_HOME"] = str(ROOT / ".ocr" / "cache" / "paddle")
    # Paddle's Windows backend needs ASCII model paths even in a Unicode workspace.
    paths = [Path(".ocr/models") / n for n in ["PP-OCRv5_server_det", recognizer]]
    for path in paths:
        if not (path / "inference.pdiparams").is_file():
            raise FileNotFoundError(f"Model missing: {path.name}; run ocr_workflow/tools/ocr/download_models.py first")
    started = time.perf_counter()
    from paddleocr import PaddleOCR
    imported = time.perf_counter()
    pipeline = PaddleOCR(
        device="cpu", cpu_threads=threads, enable_mkldnn=mkldnn, enable_hpi=False,
        text_detection_model_name="PP-OCRv5_server_det", text_detection_model_dir=str(paths[0]),
        text_recognition_model_name=recognizer, text_recognition_model_dir=str(paths[1]),
        use_doc_orientation_classify=False, use_doc_unwarping=False,
        use_textline_orientation=False, text_det_limit_side_len=1600,
        text_det_limit_type="max", text_recognition_batch_size=8,
    )
    loaded = time.perf_counter()
    return pipeline, dict(import_seconds=imported-started, model_init_seconds=loaded-imported,
                          total_init_seconds=loaded-started)


def normalize(result, issue, page, source_hash):
    raw = result.json
    if isinstance(raw, str):
        raw = json.loads(raw)
    raw = raw.get("res", raw)
    texts = raw["rec_texts"]
    scores = raw["rec_scores"]
    polygons = raw["rec_polys"]
    if not (len(texts) == len(scores) == len(polygons)):
        raise RuntimeError("Inconsistent OCR result lengths")
    lines = []
    for n, (text, score, polygon) in enumerate(zip(texts, scores, polygons), 1):
        points = [[float(v) for v in pair] for pair in polygon]
        xs, ys = [v[0] for v in points], [v[1] for v in points]
        x, y = math.floor(min(xs)), math.floor(min(ys))
        lines.append(dict(id=f"{page}-L{n:03d}", en=text, confidence=float(score),
                          polygon=points, ocr_bbox=[x,y,math.ceil(max(xs))-x,math.ceil(max(ys))-y],
                          low_confidence=float(score) < 0.90))
    from PIL import Image
    with Image.open(source_path(issue, page)) as im:
        size = list(im.size)
    return dict(schema_version=2, issue=issue, page=page, source_sha256=source_hash, image_size=size,
                engine="PaddleOCR 3.3.2 / PaddlePaddle 3.2.2", language_scope="Source text",
                reading_order="engine order; comic panel reading order has not been verified",
                warning="ocr_bbox is a text detection box, not a balloon boundary or an erase mask",
                lines=lines)


def overlay(data, target):
    from PIL import Image, ImageDraw, ImageFont
    im = Image.open(source_path(data["issue"], data["page"])).convert("RGB")
    draw = ImageDraw.Draw(im)
    font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 12)
    for line in data["lines"]:
        color = "red" if line["low_confidence"] else "green"
        draw.polygon([tuple(p) for p in line["polygon"]], outline=color, width=2)
        x, y, _, _ = line["ocr_bbox"]
        draw.text((x,max(0,y-13)),line["id"].split("-")[-1],font=font,fill=color)
    im.save(target, quality=92)


def one_page(pipeline, issue, page, target, make_overlay=False, signature=None):
    import cv2
    import numpy as np

    source = source_path(issue, page)
    raw = source.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    started = time.perf_counter()
    results = list(pipeline.predict(cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)))
    predicted = time.perf_counter()
    if len(results) != 1:
        raise RuntimeError("Expected exactly one image result")
    data = normalize(results[0], issue, page, digest)
    data["cache_signature"] = signature
    write_json(target / (page + ".ocr.json"), data)
    exported = time.perf_counter()
    if make_overlay:
        overlay(data, target / (page + ".overlay.jpg"))
    return dict(page=page, image_size=data["image_size"], source_sha256=digest,
                inference_seconds=predicted-started, normalize_and_json_seconds=exported-predicted,
                ocr_and_json_seconds=exported-started, lines=len(data["lines"]),
                low_confidence_lines=sum(x["low_confidence"] for x in data["lines"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["run", "compact"])
    parser.add_argument("--pages", nargs="+")
    parser.add_argument("--issue", required=True, type=issue_name)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--recognizer", choices=["en_PP-OCRv5_mobile_rec", "PP-OCRv5_server_rec"], default="en_PP-OCRv5_mobile_rec")
    parser.add_argument("--no-mkldnn", action="store_true")
    parser.add_argument("--force", action="store_true", help="Ignore saved source/config-matched caches")
    parser.add_argument("--input", type=Path)
    args = parser.parse_args()
    issue = args.issue
    target = ROOT / 'work' / issue / 'ocr'
    if args.mode == "compact":
        if not args.input:
            parser.error("compact requires --input <page.ocr.json>")
        data = json.loads(args.input.read_text(encoding="utf-8"))
        if data["issue"] != issue or page_id(data["page"]) != data["page"]:
            parser.error("Input does not belong to this issue or has an invalid page ID")
        target = target / "compact"
        compact = dict(issue=issue, page=data["page"], source_sha256=data["source_sha256"],
                       reading_order=data["reading_order"],
                       lines=[dict(id=r["id"],en=r["en"]) for r in data["lines"]])
        path = target / (data["page"] + ".compact.json")
        write_json(path, compact)
        print(path.relative_to(ROOT))
        return
    if not args.pages:
        parser.error("run requires an explicit --pages list")
    if args.threads < 1:
        parser.error("threads must be positive")
    args.pages = list(dict.fromkeys(map(page_id, args.pages)))
    for page in args.pages:
        source_path(issue, page)
    started = time.perf_counter()
    signature = cache_signature(args)
    pending = list(args.pages)
    cache_hits = []
    if not args.force:
        for page in args.pages:
            cache = target / (page + ".ocr.json")
            if not cache.exists():
                continue
            data = json.loads(cache.read_text(encoding="utf-8"))
            digest = hashlib.sha256(source_path(issue, page).read_bytes()).hexdigest()
            if (data.get("cache_signature") == signature and data.get("source_sha256") == digest
                    and data.get("issue") == issue and data.get("page") == page):
                pending.remove(page)
                cache_hits.append(page)
    if not pending:
        print(json.dumps(dict(mode="cache_hit_only", pages=cache_hits,
                              elapsed_seconds=time.perf_counter()-started,
                              llm_api_calls=0, llm_tokens=0, model_loaded=False)), flush=True)
        return
    with chdir(ROOT), MemorySampler() as memory:
        pipeline, startup = initialize(args.threads, args.recognizer, not args.no_mkldnn)
        records = []
        for page in pending:
            record = one_page(pipeline, issue, page, target, make_overlay=True, signature=signature)
            records.append(record)
            print(json.dumps(record),flush=True)
    summary = dict(protocol=dict(mode="run", device="cpu", precision="FP32", threads=args.threads,
                   mkldnn=not args.no_mkldnn, detector="PP-OCRv5_server_det", recognizer=args.recognizer,
                   max_detection_side=1600, recognition_batch_size=8, llm_api_calls=0,
                   llm_tokens_for_local_ocr=0), startup=startup, records=records,
                   cache_hits=cache_hits, cache_signature=signature,
                   peak_rss_bytes_sampled_50ms=memory.peak_rss,
                   total_process_seconds=time.perf_counter()-started)
    write_json(target / "measurement.json", summary)


if __name__ == "__main__":
    main()
