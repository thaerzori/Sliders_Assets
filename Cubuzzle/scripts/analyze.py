"""Score puzzle ambiguity at several grid sizes. All distances use RGB in [0,1]."""
import hashlib
import json
import re
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[1]
TIERS = ('01-Easy', '02-Moderate', '03-Hard', '04-Expert')
WEIGHTS = dict(tileSimilarity=30, rotationAmbiguity=20, colorSimilarity=15,
               uniformRegions=15, edgeAmbiguity=10, repeatingPatterns=10)


def tiles(image, n, side):
    small = image.resize((n*side, n*side), Image.Resampling.LANCZOS)
    pixels = np.asarray(small, dtype=float) / 255
    return pixels.reshape(n, side, n, side, 3).swapaxes(1, 2).reshape(-1, side, side, 3)


def distances(a, b):
    # Pairwise mean absolute difference.
    a, b = a.reshape(len(a), -1), b.reshape(len(b), -1)
    return np.abs(a[:, None] - b).mean(axis=2)


def nearest(d):
    d = d.copy()
    np.fill_diagonal(d, np.inf)
    return d.min(axis=1)


def measure(image, n):
    t = tiles(image, n, 6)
    rotations = [distances(t, np.rot90(t, k, axes=(1, 2))) for k in range(4)]
    similar = nearest(np.min(rotations, axis=0))
    ambiguous = np.diag(np.min(rotations[1:], axis=0))
    # Channel quantiles capture both the dominant color and its spread.
    colors = np.quantile(t, [.15, .5, .85], axis=(1, 2)).swapaxes(0, 1)
    fine = tiles(image, n, 20)
    contrast = fine.std(axis=(1, 2)).mean(axis=1)
    # Compare each real join to the best wrong neighbor in any orientation.
    grid = np.arange(n*n).reshape(n, n)
    gaps = []
    for k in range(4):
        ids = np.rot90(grid, k)
        left, right = ids[:, :-1].ravel(), ids[:, 1:].ravel()
        rotated = np.rot90(fine, k, axes=(1, 2))
        costs = [distances(rotated[:, :, -1], np.rot90(fine, j, axes=(1, 2))[:, :, 0])
                 for j in range(4)]
        true = costs[k][left, right]
        wrong = np.min(costs, axis=0)
        wrong[left, right] = np.inf
        gaps.extend(nearest(wrong)[left] - true)
    # Texture descriptor using the strength of local changes at several scales.
    texture = []
    for step in (1, 3, 7):
        axes = [np.abs(fine[:, step:] - fine[:, :-step]),
                np.abs(fine[:, :, step:] - fine[:, :, :-step])]
        texture.append(np.sort([a.mean(axis=(1, 2, 3)) for a in axes], axis=0).T)
    repeat = nearest(distances(np.hstack(texture), np.hstack(texture)))
    features = [
        np.exp(-similar / .12), np.exp(-ambiguous / .12),
        np.exp(-nearest(distances(colors, colors)) / .09), np.exp(-contrast / .09),
        np.clip(.65 - np.array(gaps) / .18, 0, 1), np.exp(-repeat / .018)]
    return {key: round(100*value.mean(), 2) for key, value in zip(WEIGHTS, features)}


def raw(metrics):
    return sum(metrics[k]*w for k, w in WEIGHTS.items()) / 100


def inspect(path):
    with Image.open(path) as src:
        if src.format not in ('JPEG', 'PNG', 'MPO') or src.width * src.height > 50000000:
            raise ValueError(f'Unsupported image: {path}')
        image = ImageOps.exif_transpose(src).convert('RGB')
        side = min(image.size)
        crop = ImageOps.fit(image, (side, side))
        return {str(n): measure(crop, n) for n in (4, 5, 6)}


def score(value):
    # Fixed anchors derived from the first 31 images, never re-rank on upload.
    return round(float(np.interp(value, [20, 35, 41, 48, 70], [1, 25, 50, 75, 100])))


def tier(value):
    if type(value) is not int or not 1 <= value <= 100:
        raise ValueError('Complexity must be an integer from 1 to 100')
    return (value-1)//25 + 1


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf8')


def run(root=ROOT):
    overrides = json.loads((root/'overrides.json').read_text())
    incoming = root/'Incoming'
    folders = [incoming] + [root/'Levels'/name for name in TIERS]
    paths = sorted((p for folder in folders for p in folder.iterdir()
                    if p.name != '.gitkeep'), key=lambda p: p.name.casefold())
    manifest = root/'manifest.json'
    old = json.loads(manifest.read_text())['images'] if manifest.exists() else []
    by_name = {Path(item['file']).name: item for item in old}
    by_hash = {item['sha256']: item for item in old}
    records, moves, details = [], [], {}
    seen, hashes = set(), set()
    for path in paths:
        if (path.is_symlink() or not path.is_file() or
                path.suffix.lower() not in ('.png', '.jpg', '.jpeg')):
            raise ValueError(f'Expected a PNG or JPEG file: {path}')
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        prior = by_name.get(path.name) or by_hash.get(digest, {})
        slug = re.sub('[^a-z0-9]+', '-', path.stem.lower()).strip('-')
        key = prior.get('id', slug or digest[:16])
        if key in seen or digest in hashes:
            raise ValueError(f'Duplicate image or ID: {path}')
        seen.add(key)
        hashes.add(digest)
        boards = inspect(path)
        details[key] = boards
        values = {n: score(raw(v)) for n, v in boards.items()}
        estimate = score(sum(map(raw, boards.values())) / len(boards))
        manual = overrides.get(key, {})
        final = manual.get('complexity', estimate)
        level = tier(final)
        if manual.get('difficulty', level) != level:
            raise ValueError(f'Inconsistent override: {key}')
        target = folders[level]/path.name
        if target != path:
            if target.exists():
                raise FileExistsError(target)
            moves.append((path, target))
        records.append(dict(id=key, file=target.relative_to(root).as_posix(),
                            difficulty=level, complexity=final, estimatedComplexity=estimate,
                            boardComplexity=values, sha256=digest,
                            classification='manual' if 'complexity' in manual else 'automatic',
                            enabled=manual.get('enabled', prior.get('enabled', True))))
    if overrides.keys() - seen:
        raise ValueError(f'Unknown overrides: {overrides.keys()-seen}')
    for source, destination in moves:
        source.rename(destination)
    incoming.joinpath('.gitkeep').touch()
    records.sort(key=lambda r: (r['complexity'], r['id']))
    write_json(manifest, dict(version=1, analyzerVersion='1.0', images=records))
    reports = root/'Reports'
    reports.mkdir(exist_ok=True)
    write_json(reports/'difficulty-scores.json', details)
    from urllib.parse import quote
    lines = ['# Cubuzzle difficulty estimates', '',
             'Picture | Tier | Overall | 4×4 | 5×5 | 6×6',
             '---|---|---:|---:|---:|---:']
    for item in records:
        name = TIERS[item['difficulty']-1][3:]
        link = quote(item['file'])
        cells = ' | '.join(map(str, item['boardComplexity'].values()))
        lines.append(f"[{item['id']}](../{link}) | {name} | {item['complexity']} | {cells}")
    (reports/'README.md').write_text('\n'.join(lines)+'\n', encoding='utf8')
    for i, name in enumerate(TIERS, 1):
        print(name, sum(r['difficulty'] == i for r in records))


if __name__ == '__main__':
    run()
