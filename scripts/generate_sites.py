"""Generate deterministic synthetic HTML pages and a C-friendly CSV manifest."""
import argparse
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / 'site_repo'
FIELDS = ['site_id', 'site_name', 'page_id', 'file', 'body_bytes', 'delay_min_ms', 'delay_max_ms']
# Sizes are whole application page bodies, not real HTTP resources or TLS records.
PROFILES = [
    ('site_01', 'text_blog', [2048, 3072, 4096], 800, 1600),
    ('site_02', 'news_portal', [8192, 16384, 12288, 24576, 10240], 300, 900),
    ('site_03', 'image_gallery', [32768, 196608, 262144, 131072], 150, 450),
    ('site_04', 'short_feed', [1024, 1536, 2048, 1024, 3072, 1536, 2048, 1024], 50, 180),
    ('site_05', 'document_library', [4096, 65536, 524288], 1200, 2400),
]

def page_bytes(site, name, page, size):
    prefix = f'<!doctype html>\n<html lang="en"><head><meta charset="utf-8"><title>{name} {page}</title></head>\n<body><h1>{name}</h1><p>Synthetic fixture: {site}, page {page}.</p>\n<pre>\n'.encode('ascii')
    suffix = b'\n</pre></body></html>\n'
    line = f'{site}/{page}: deterministic simulated page content.\n'.encode('ascii')
    remaining = size - len(prefix) - len(suffix)
    assert remaining >= 0
    return prefix + (line * (remaining // len(line) + 1))[:remaining] + suffix

def expected_rows():
    for site, name, sizes, low, high in PROFILES:
        for page, size in enumerate(sizes):
            yield [site, name, str(page), f'{site}/page_{page:03d}.html', str(size), str(low), str(high)]

def generate():
    ROOT.mkdir(exist_ok=True)
    for site, name, sizes, _, _ in PROFILES:
        (ROOT / site).mkdir(exist_ok=True)
        for page, size in enumerate(sizes):
            (ROOT / site / f'page_{page:03d}.html').write_bytes(page_bytes(site, name, page, size))
    with (ROOT / 'manifest.csv').open('w', encoding='ascii', newline='') as f:
        writer = csv.writer(f, lineterminator='\n')
        writer.writerow(FIELDS)
        writer.writerows(expected_rows())

def check():
    with (ROOT / 'manifest.csv').open(encoding='ascii', newline='') as f:
        reader = csv.reader(f)
        assert next(reader) == FIELDS
        rows = list(reader)
    assert rows == list(expected_rows()), 'Unexpected manifest contents'
    for site, name, page, filename, size, low, high in rows:
        path = (ROOT / filename).resolve()
        assert path.is_relative_to(ROOT.resolve())
        assert 0 < int(size) <= 1048575
        assert 0 <= int(low) <= int(high) < 30000
        assert path.read_bytes() == page_bytes(site, name, int(page), int(size)), filename
    actual = {p.relative_to(ROOT).as_posix() for p in ROOT.glob('site_*/*.html')}
    assert actual == {row[3] for row in rows}, 'Unexpected or missing page file'
    print(f'PASS: 5 sites, {len(rows)} pages; manifest, paths, exact bytes and frame limits verified')

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Validate without modifying files')
    args = parser.parse_args()
    if not args.check:
        generate()
    check()
