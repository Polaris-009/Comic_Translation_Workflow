"""Shared identifiers and paths for a workspace of independent comic issues."""
import hashlib
import json
from pathlib import Path, PureWindowsPath
import re

ROOT = Path(__file__).resolve().parents[2]


def safe_name(value):
    if (not isinstance(value, str) or not value or value != value.strip()
            or value.endswith('.') or re.search(r'[<>:"/\\|?*\x00-\x1f]', value)
            or PureWindowsPath(value).is_reserved()):
        raise ValueError(f'Invalid file or directory name: {value!r}')
    return value


def issue_name(value):
    name = safe_name(value)
    if name.casefold() == 'chapters':
        raise ValueError('The name chapters is reserved for chapter records')
    return name


def page_id(number):
    if not re.fullmatch(r'[0-9]+', str(number)) or int(number) < 1:
        raise ValueError(f'Invalid page number: {number}')
    return f'{int(number):04d}'


def source_path(issue, number):
    path = ROOT / 'pages' / issue_name(issue) / (page_id(number) + '.jpg')
    if not path.is_file():
        raise FileNotFoundError(path)
    return path


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_data(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
