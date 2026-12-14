"""Build a chapter inventory from explicitly selected source pages."""
import re
from pathlib import Path

from source_pages import ROOT, issue_name, page_id, read_data, safe_name, write_json


def require(condition, message):
    if not condition:
        raise ValueError(message)


def package_filename(data):
    series = safe_name(data['series'])
    chapter = safe_name(data['chapter'])
    year = data.get('publication_year')
    if year is not None:
        require(type(year) is int and 1000 <= year <= 9999, 'Expected a four-digit year')
        series += f'({year})'
    return f'{series}_{chapter}.pdf'


def selected_pages(issue, spec):
    inventory = read_data(ROOT / 'pages' / issue / 'inventory.json')
    hashes = {row['page_id']: row['source_sha256'] for row in inventory['pages']}
    if spec == 'all':
        spec = f'1-{len(hashes)}'
    for part in spec.split(','):
        match = re.fullmatch(r'([cw]?)([0-9]+)(?:-([0-9]+))?', part.strip())
        require(match, f'Invalid page selection: {part}')
        kind, first, last = match.groups()
        start, end = int(first), int(last or first)
        require(1 <= start <= end <= len(hashes), f'Page range outside {issue}: {part}')
        for number in range(start, end + 1):
            pid = page_id(number)
            yield dict(issue=issue, page_id=pid, role='cover' if kind == 'c' else 'story',
                       wordless=kind == 'w', source_sha256=hashes[pid])


def validate_selection(data):
    issues = [issue_name(name) for name in data['source_issues']]
    require(issues and len(set(i.casefold() for i in issues)) == len(issues),
            'Use a single page list per issue')
    pages = data['pages']
    require([p['order'] for p in pages] == list(range(1, len(pages) + 1)), 'Invalid page order')
    for issue in issues:
        rows = [p for p in pages if p['issue'] == issue]
        require(any(p['role'] == 'story' for p in rows), f'No story pages for {issue}')
        covers = [p for p in rows if p['role'] == 'cover']
        require(not covers or covers == rows[:1], f'Only one leading cover allowed for {issue}')
    keys = []
    for row in pages:
        require(row['role'] in ('cover', 'story') and type(row['wordless']) is bool,
                'Unknown role or wordless flag')
        require(page_id(row['page_id']) == row['page_id'], 'Invalid page ID')
        keys.append((issues.index(row['issue']), int(row['page_id'])))
    require(keys == sorted(set(keys)), 'Duplicate or out-of-order page')


def prepare(args):
    data = dict(series=args.series, chapter=args.chapter, publication_year=args.year,
                source_issues=[], pages=[])
    directory = ROOT / 'work' / 'chapters' / Path(package_filename(data)).stem
    for name, spec in args.source:
        issue = issue_name(name)
        data['source_issues'].append(issue)
        for row in selected_pages(issue, spec):
            row['order'] = len(data['pages']) + 1
            data['pages'].append(row)
    validate_selection(data)
    directory.mkdir(parents=True, exist_ok=False)
    write_json(directory / 'selection.json', data)
    for row in data['pages']:
        if row['role'] == 'story' and not row['wordless']:
            draft = ROOT / 'work' / row['issue'] / row['page_id'] / 'text.json'
            if not draft.exists():
                write_json(draft, dict(page=row['page_id'] + '.jpg', items=[]))
    print((directory / 'selection.json').relative_to(ROOT))
