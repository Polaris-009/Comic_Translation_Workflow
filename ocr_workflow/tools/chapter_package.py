"""Prepare, check, package and verify a comic chapter."""
import argparse
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from PIL import Image
from chapter_pdf import write_pdf, verify_pdf
from selection import package_filename, prepare, require, validate_selection
from source_pages import ROOT, read_data, sha, source_path, write_json


def inspect_page(page, chapter):
    issue, pid = page['issue'], page['page_id']
    source = source_path(issue, pid)
    digest = sha(source)
    require(digest == page['source_sha256'], f'Source changed: {source}')
    with Image.open(source) as image:
        size = image.size
        image.verify()
    row = dict(page, dimensions=list(size), output=source.relative_to(ROOT).as_posix(),
               output_sha256=digest, translation_sha256=None, translated_segments=0, erase_patches=0)
    if page['role'] == 'cover' or page['wordless']:
        require(page.get('crop_bbox') is None, 'Preserved pages cannot be cropped')
        return row, []

    workspace = ROOT / 'work' / issue
    ocr = read_data(workspace / 'ocr' / f'{pid}.ocr.json')
    require(ocr['source_sha256'] == digest and ocr['issue'] == issue and ocr['page'] == pid,
            f'OCR mismatch: {source}')
    text_path = workspace / pid / 'text.json'
    text = read_data(text_path)
    require(text['page'] == source.name, f'Translation page mismatch: {text_path}')
    output = workspace / 'rendered' / source.name
    row.update(output=output.relative_to(ROOT).as_posix(), output_sha256=sha(output),
               translation_sha256=sha(text_path))
    report = read_data(workspace / pid / 'render.json')
    require(report['warnings'] == [] and all(report[k] == row[k] for k in
            ('source_sha256', 'translation_sha256', 'output_sha256', 'output')),
            f'Stale rendering or warnings: {text_path}')
    crop = page.get('crop_bbox')
    require(crop == report.get('crop_bbox') == text.get('crop_bbox'), f'Crop mismatch: {source}')
    left, top, width, height = crop if crop is not None else [0, 0, *size]
    require(0 <= left < left + width <= size[0] and 0 <= top < top + height <= size[1],
            f'Crop outside original: {source}')
    with Image.open(output) as image:
        require(image.size == (width, height), f'Wrong dimensions: {output}')
        image.verify()
    row['dimensions'] = [width, height]
    segments = []
    for item in text['items']:
        x, y, w, h = item['bbox']
        require(w >= 5 and h >= 5 and 0 <= x <= size[0]-w and 0 <= y <= size[1]-h,
                f'Invalid text box: {text_path}')
        original, translated = item.get('en', '').strip(), item.get('zh', '').strip()
        if not original and not translated:
            row['erase_patches'] += 1
            continue
        require(original and translated, f'Incomplete translation: {text_path}')
        require(left <= x <= left+width-w and top <= y <= top+height-h,
                f'Translation outside crop: {text_path}')
        segments.append(dict(chapter=chapter, issue=issue, page_id=pid, segment=len(segments)+1,
                             en=original, zh=translated, bbox=item['bbox'],
                             ocr_ids=item.get('ocr_ids', []), source_note=item.get('source_note', '')))
    require(segments, f'No translations: {text_path}')
    row['translated_segments'] = len(segments)
    return row, segments


def check_reviews(path, details, prepare_review):
    review = read_data(path) if path.exists() else {'pages': []}
    previous = {(p['issue'], p['page_id']): p for p in review['pages']}
    rows = []
    for detail in details:
        identity = {key: detail[key] for key in ('issue', 'page_id', 'role', 'wordless',
                    'source_sha256', 'output_sha256', 'translation_sha256')}
        record = previous.get((detail['issue'], detail['page_id']), {})
        if not all(k in record and record[k] == v for k, v in identity.items()):
            record = dict(identity, status='pending')
        rows.append(record)
    if prepare_review:
        write_json(path, dict(review, pages=rows))
        print(f'Check each page and record the result in {path}')
    else:
        require(len(rows) == len(review['pages']) and all(p['status'] == 'passed' for p in rows),
                'Missing or stale page reviews. Run check and review all pending pages.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='mode', required=True)
    init = commands.add_parser('init')
    init.add_argument('--series', required=True)
    init.add_argument('--year', type=int)
    init.add_argument('--chapter', required=True)
    init.add_argument('--source', nargs=2, action='append', required=True, metavar=('ISSUE', 'PAGES'))
    for mode in ('check', 'pack', 'verify'):
        commands.add_parser(mode).add_argument('selection', type=Path)
    args = parser.parse_args()
    if args.mode == 'init':
        prepare(args)
        return
    path = (ROOT / args.selection).resolve()
    require(path.is_relative_to(ROOT / 'work' / 'chapters') and path.name == 'selection.json',
            'Expected work/chapters/<chapter>/selection.json')
    data = read_data(path)
    package = ROOT / 'output' / package_filename(data)
    require(path.parent.name == package.stem, 'Selection folder and delivery name differ')
    validate_selection(data)
    details, segments = [], []
    for page in data['pages']:
        row, translations = inspect_page(page, data['chapter'])
        details.append(row)
        segments.extend(translations)
    check_reviews(path.parent / 'review/visual_review.json', details, args.mode == 'check')
    if args.mode == 'check':
        return
    if args.mode == 'pack':
        package.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=path.parent, suffix='.building', delete=False) as handle:
            temporary = Path(handle.name)
        try:
            write_pdf(temporary, data, details, ROOT)
            verify_pdf(temporary, data, details)
            temporary.replace(package)
        finally:
            temporary.unlink(missing_ok=True)
    pdf_checks = verify_pdf(package, data, details)
    package_hash = sha(package)
    pdf_review_path = path.parent / 'review/pdf_visual_review.json'
    pdf_review = read_data(pdf_review_path) if pdf_review_path.exists() else {}
    pdf_reviewed = (pdf_review.get('status') == 'passed' and
                    pdf_review.get('package_sha256') == package_hash)
    if args.mode == 'verify':
        require(pdf_reviewed, 'Render and visually review the current PDF; record its SHA256 in review/pdf_visual_review.json')
    result = dict(status='verified' if pdf_reviewed else 'structure_verified',
                  chapter=data['chapter'], publication_year=data['publication_year'],
                  source_issues=data['source_issues'],
                  pages=len(details), story_pages=sum(r['role'] == 'story' for r in details),
                  cover_pages=sum(r['role'] == 'cover' for r in details), translated_segments=len(segments),
                  erase_patches=sum(r['erase_patches'] for r in details), render_warnings=0,
                  format='pdf', **pdf_checks,
                  reviewed_artifact_hashes_match=True,
                  pdf_visual_review_matches_package=pdf_reviewed,
                  package=str(package.relative_to(ROOT)).replace('\\', '/'),
                  bytes=package.stat().st_size, sha256=package_hash, page_details=details)
    (path.parent / 'review/validation.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (path.parent / 'translation_segments.jsonl').write_text(
        ''.join(json.dumps(s, ensure_ascii=False) + '\n' for s in segments), encoding='utf-8')
    md = [f'# {data["series"]} #{data["chapter"]} 双语脚本', '',
          '仅列正文译文，清稿补丁单独统计。', '']
    for page in data['pages']:
        md.extend([f'## 来源 {page["issue"]} / {page["page_id"]}', ''])
        if page['role'] == 'cover':
            md.extend(['原封面，保留源图原字节，不计入正文译文。', ''])
            continue
        if page['wordless']:
            md.extend(['无字正文，保留原图。', ''])
            continue
        for s in segments:
            if (s['issue'], s['page_id']) != (page['issue'], page['page_id']):
                continue
            md.extend([f'### {s["segment"]}', '', s['en'], '', s['zh'], ''])
            if s['source_note']:
                md.extend(['原文说明：' + s['source_note'], ''])
    (path.parent / 'translation.md').write_text('\n'.join(md), encoding='utf-8')
    print(json.dumps({k: v for k, v in result.items() if k != 'page_details'}, ensure_ascii=False))


if __name__ == '__main__':
    main()
