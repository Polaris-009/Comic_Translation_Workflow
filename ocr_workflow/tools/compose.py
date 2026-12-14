"""Helpers for authoring page translations with reviewed OCR coordinates."""
from functools import lru_cache

import numpy as np
from PIL import Image

from render_issue import render_page
from source_pages import ROOT as PROJECT_ROOT, issue_name, page_id, read_data, source_path, write_json

DATA = {}
ISSUE = None
ROOT = None


def set_issue(issue):
    global ISSUE, ROOT
    ISSUE = issue_name(str(issue))
    ROOT = PROJECT_ROOT / 'work' / ISSUE
    DATA.clear()
    source_image.cache_clear()


@lru_cache(maxsize=32)
def source_image(n):
    return Image.open(source_path(ISSUE, n)).convert('RGB')


def readocr(n):
    return read_data(ROOT / 'ocr' / (page_id(n) + '.ocr.json'))['lines']


def ids(selection):
    if isinstance(selection, list):
        return selection
    result = []
    for part in selection.split(','):
        if '-' in part:
            first, last = map(int, part.split('-'))
            result.extend(range(first, last + 1))
        else:
            result.append(int(part))
    return result


def put(n, b, en, zh, **kw):
    row = dict(bbox=b, en=en, zh=zh, style='dialogue', font_size=22,
               erase='all', erase_thresh=250, padding=3)
    row.update(kw)
    DATA.setdefault(n, []).append(row)


def flat(n, b, en, zh, **kw):
    x, y, width, height = b
    pixels = np.asarray(source_image(n).crop((x, y, x+width, y+height)))
    bg = np.median(pixels.reshape(-1, 3), axis=0).astype(int).tolist()
    put(n, b, en, zh, erase_thresh=256, bg=kw.pop('bg', bg), **kw)


def text(n, s, b, zh, **kw):
    """Clean reviewed OCR strips, then typeset inside a separate layout box."""
    lines = readocr(n)
    selected = [lines[index] for index in ids(s)]
    en = kw.pop('en', ' '.join(line['en'] for line in selected))
    kw.setdefault('ocr_ids', [line['id'] for line in selected])
    mode = kw.pop('mode', 'flat' if 'bg' in kw else 'strips')
    strip_erase = kw.pop('strip_erase', 'region')
    margin = kw.pop('margin', 4)
    image = source_image(n)
    for line in selected:
        x, y, width, height = line['ocr_bbox']
        left, top = max(0, x-margin), max(0, y-margin)
        right = min(image.width, x+width+margin)
        bottom = min(image.height, y+height+margin)
        pixels = np.asarray(image.crop((left, top, right, bottom)))
        sampled = np.quantile(pixels.reshape(-1, 3), .85, axis=0).astype(int).tolist()
        bg = kw.get('bg', sampled)
        patch_mode = 'all' if mode == 'flat' and sum(bg)/3 < 128 else strip_erase
        put(n, [left, top, right-left, bottom-top], '', '', erase=patch_mode,
            erase_thresh=256 if patch_mode == 'all' else 250, bg=bg, padding=0)
    if mode == 'flat':
        flat(n, b, en, zh, **kw)
    else:
        put(n, b, en, zh, erase='none', **kw)


def keep(n, reason):
    DATA[n] = []
    directory = ROOT / page_id(n)
    directory.mkdir(parents=True, exist_ok=True)
    (directory / 'notes.md').write_text(reason, encoding='utf-8')


def build(pages=None):
    for number in pages or sorted(DATA):
        pid = page_id(number)
        data = dict(page=pid + '.jpg', items=DATA[number])
        write_json(ROOT / pid / 'text.json', data)
        report = render_page(ISSUE, pid)
        print(report)
        with Image.open(PROJECT_ROOT / report['output']) as image:
            review = ROOT / 'review'
            review.mkdir(exist_ok=True)
            for index, y in enumerate(range(0, image.height, 780)):
                tile = image.crop((0, y, image.width, min(y + 800, image.height)))
                tile.save(review / f'{pid}_tile_{index}.jpg', quality=94)
