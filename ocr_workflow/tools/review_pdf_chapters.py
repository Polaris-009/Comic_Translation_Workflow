"""Render chapter PDFs with Poppler and prepare contact sheets for manual review."""
import argparse
from pathlib import Path
import shutil
import subprocess

from PIL import Image, ImageDraw

from selection import package_filename, require
from source_pages import ROOT, read_data, sha, write_json


def review(renderer, selection):
    path = (ROOT / selection).resolve()
    require(path.is_relative_to(ROOT / 'work/chapters') and path.name == 'selection.json',
            'Expected a chapter selection')
    directory = path.parent / 'review'
    validation = read_data(directory / 'validation.json')
    package = ROOT / 'output' / package_filename(read_data(path))
    digest = sha(package)
    require(digest == validation['sha256'], 'PDF changed since packaging')
    work = directory / 'pdf_pages' / digest[:12]
    work.mkdir(parents=True, exist_ok=True)
    with package.open('rb') as stream:
        subprocess.run([renderer, '-r', '48', '-png', '-', 'page'], cwd=work, stdin=stream, check=True)
    files = sorted(work.glob('page-*.png'), key=lambda p: int(p.stem.split('-')[-1]))
    require(len(files) == validation['pages'], 'Poppler page count mismatch')
    sheet = Image.new('RGB', (min(6, len(files))*175, ((len(files)+5)//6)*260), '#dddddd')
    draw = ImageDraw.Draw(sheet)
    for number, file in enumerate(files):
        with Image.open(file) as image:
            image.thumbnail((170, 235))
            x, y = number % 6 * 175, number // 6 * 260
            sheet.paste(image, (x+(175-image.width)//2, y+22))
            draw.text((x+5, y+4), str(number+1), fill='black')
    contact = directory / 'pdf_contact.png'
    sheet.save(contact)
    record = directory / 'pdf_visual_review.json'
    if not record.exists() or read_data(record).get('package_sha256') != digest:
        write_json(record, dict(status='pending', package_sha256=digest, pages=len(files)))
    print(f'{len(files)} pages rendered. Review {contact} and record findings in {record}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('selections', nargs='+', type=Path)
    args = parser.parse_args()
    renderer = shutil.which('pdftoppm')
    if not renderer:
        parser.error('Poppler pdftoppm is required for PDF visual review')
    for selection in args.selections:
        review(renderer, selection)
