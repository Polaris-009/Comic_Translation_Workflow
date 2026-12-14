"""Download pinned official inference models into this project only."""
import hashlib
import json
from pathlib import Path
import tarfile
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[3]
BASE = "https://paddle-model-ecology.bj.bcebos.com/paddlex/official_inference_model/paddle3.0.0/"
MODELS = ["PP-OCRv5_server_det", "PP-OCRv5_server_rec", "en_PP-OCRv5_mobile_rec"]


def main():
    records = []
    for name in MODELS:
        target = ROOT / ".ocr" / "models" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        archive = target.parent / (name + "_infer.tar")
        started = time.perf_counter()
        url = BASE + name + "_infer.tar"
        if (target / "inference.pdiparams").is_file() and any((target / n).is_file() for n in ["inference.json", "inference.pdmodel"]):
            records.append(dict(name=name, source=url, status="existing_extracted_model_ready",
                                archive_retained=archive.exists(), elapsed_seconds=time.perf_counter()-started))
            print(name + " ready (existing local model)", flush=True)
            continue
        if not archive.exists():
            partial = archive.with_suffix(".partial")
            print("Downloading " + name, flush=True)
            with urllib.request.urlopen(url, timeout=90) as response, partial.open("wb") as out:
                while chunk := response.read(1024 * 1024):
                    out.write(chunk)
            partial.replace(archive)
        if not target.exists():
            stage = target.parent / (name + "_unpack")
            stage.mkdir(exist_ok=True)
            with tarfile.open(archive) as tf:
                tf.extractall(stage, filter="data")
            candidates = list(stage.rglob("inference.pdiparams"))
            if len(candidates) != 1:
                raise RuntimeError("Unexpected archive structure: " + name)
            candidates[0].parent.rename(target)
        records.append(dict(name=name, source=url, archive_bytes=archive.stat().st_size,
                            archive_sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),
                            elapsed_seconds=time.perf_counter() - started))
        print(name + " ready", flush=True)
    (ROOT / ".ocr" / "models" / "download_record.json").write_text(
        json.dumps(records, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
