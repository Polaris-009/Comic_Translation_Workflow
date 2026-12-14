"""Import a CBZ, ZIP or image directory into a new, naturally ordered issue."""
import argparse
from io import BytesIO
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from PIL import Image, ImageOps
from source_pages import ROOT, issue_name, page_id, sha, write_json


def natural_key(name):
    return [int(part) if part.isdecimal() else part.casefold()
            for part in re.split(r'([0-9]+)', name)]


def import_images(folder, names, read):
    images = [name for name in names
              if Path(name).suffix.lower() in ('.jpg', '.jpeg', '.png', '.webp')
              and not any(p.startswith('.') or p == '__MACOSX' for p in Path(name).parts)]
    if not images:
        raise ValueError('No JPEG, PNG or WebP images found')
    if len(images) != len(set(images)):
        raise ValueError('Duplicate image names in archive')
    entries = []
    for index, name in enumerate(sorted(images, key=natural_key), 1):
        raw = read(name)
        path = folder / (page_id(index) + '.jpg')
        with Image.open(BytesIO(raw)) as image:
            image.load()
            if image.format == 'JPEG' and image.getexif().get(274, 1) == 1:
                path.write_bytes(raw)
            else:
                frame = ImageOps.exif_transpose(image).convert('RGBA')
                canvas = Image.new('RGB', frame.size, 'white')
                canvas.paste(frame, mask=frame.getchannel('A'))
                canvas.save(path, quality=98, subsampling=0)
        entries.append(dict(page_id=path.stem, member=name, source_sha256=sha(path)))
    return entries


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('--issue', help='Unique folder name, defaults to the input name')
    args = parser.parse_args()
    source = args.source.resolve(strict=True)
    issue = issue_name(args.issue or (source.name if source.is_dir() else source.stem))
    dest = ROOT / 'pages' / issue
    if dest.exists() or (ROOT / 'work' / issue).exists():
        parser.error('Issue already exists. Pick a new --issue to avoid overwriting pages or work.')
    dest.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=dest.parent) as temp:
        folder = Path(temp) / 'import'
        folder.mkdir()
        if source.is_dir():
            names = [p.relative_to(source).as_posix() for p in source.rglob('*') if p.is_file()]
            entries = import_images(folder, names, lambda name: (source / name).read_bytes())
        else:
            with ZipFile(source) as archive:
                entries = import_images(folder, archive.namelist(), archive.read)
        write_json(folder / 'inventory.json', dict(source=source.name, pages=entries))
        folder.rename(dest)
    print(f'{issue}: {len(entries)} pages -> {dest}')


if __name__ == '__main__':
    main()
