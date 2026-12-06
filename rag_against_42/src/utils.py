import os
from typing import Any
import json


def ft_open(filename: str) -> str:
    """Open a file """
    with open(filename, 'r', encoding='utf-8') as f:
        src_file = f.read()
    return src_file


def get_offsets(lines: list[str]) -> list[int]:
    """get offsets of files list"""
    line_offsets: list[int] = [0]
    for i, item in enumerate(lines):
        offset = line_offsets[i] + len(item)
        line_offsets.append(offset)
    return line_offsets


def hard_split(
    s: int,
    e: int,
    line_offsets: list[int],
    max_size: int
) -> list[tuple[int, int]]:
    """breakk into our string"""
    chunk_start = s
    if max_size <= 0:
        raise ValueError("max_size should be positive.")
    if e - s <= max_size:
        return [(s, e)]
    elem = [off for off in line_offsets if s < off < e]
    bound = elem + [e]
    res = []
    i = 0
    while chunk_start < e:
        last_good = None
        while i < len(bound) and bound[i] - chunk_start <= max_size:
            last_good = bound[i]
            i += 1
        if last_good is not None:
            res.append((chunk_start, last_good))
            chunk_start = last_good
        else:
            res.append((chunk_start, chunk_start + max_size))
            chunk_start += max_size
    return res


def cache_load(path: str) -> dict[str, Any]:
    """Load data form the cache"""
    try:
        data = json.loads(ft_open(path))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def cache_save(path: str, data: dict[str, Any]) -> None:
    """Save data into the cache for fast ans or indexing next time"""
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(data, f)
        os.replace(tmp, path)  # atomic: Ctrl-C never leaves half a file
    except OSError:
        pass
