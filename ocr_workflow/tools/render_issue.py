"""Render one or more translated pages and save their review evidence."""
import argparse
import json
from PIL import Image, ImageDraw, ImageChops

from core.render import draw_item
from source_pages import ROOT, issue_name, page_id, read_data, sha, source_path, write_json


def render_page(issue, number):
    pid = page_id(number)
    source = source_path(issue, pid)
    workspace = ROOT / 'work' / issue
    folder = workspace / pid
    translation = folder / 'text.json'
    data = read_data(translation)
    if data['page'] != source.name:
        raise ValueError(f'Translation must refer to {source.name}')
    boxes = {}
    if (folder / 'boxes.json').exists():
        boxes = {box['id']: box for box in read_data(folder / 'boxes.json')['boxes']}
    with Image.open(source) as image:
        image = image.convert('RGB')
    draw = ImageDraw.Draw(image)
    warnings = []
    for item in data['items']:
        box = item if item.get('bbox') else boxes.get(item.get('id'))
        if not box:
            raise ValueError(f'Missing bbox: {item}')
        polygon = item.get('clip_polygon')
        if polygon:
            before = image.copy()
        draw_item(draw, image, item, box, warnings)
        if polygon:
            allowed = Image.new('L', image.size, 0)
            ImageDraw.Draw(allowed).polygon([tuple(p) for p in polygon], fill=255)
            image.paste(before, (0, 0), ImageChops.invert(allowed))

    crop = data.get('crop_bbox')
    if crop is not None:
        x, y, w, h = crop
        if not (0 <= x < x+w <= image.width and 0 <= y < y+h <= image.height):
            raise ValueError(f'Invalid crop: {crop}')
        image = image.crop((x, y, x+w, y+h))
    output = workspace / 'rendered' / source.name
    output.parent.mkdir(parents=True, exist_ok=True)
    if not data['items'] and crop is None:
        output.write_bytes(source.read_bytes())
    else:
        image.save(output, quality=93, subsampling=1)
    report = dict(page=pid, output=output.relative_to(ROOT).as_posix(), items=len(data['items']),
                  warnings=warnings, source_sha256=sha(source), translation_sha256=sha(translation),
                  output_sha256=sha(output), crop_bbox=crop)
    write_json(folder / 'render.json', report)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('issue', type=issue_name)
    parser.add_argument('pages', nargs='+', type=page_id)
    args = parser.parse_args()
    for pid in args.pages:
        print(json.dumps(render_page(args.issue, pid), ensure_ascii=False))
