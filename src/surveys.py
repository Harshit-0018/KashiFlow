"""Re-extract factual volume measurements from the two public report tables."""
import csv
from pathlib import Path
import subprocess
from urllib.request import urlopen

SOURCES = {
    'cdp': 'https://rcueslucknow.org/jnnurm/Varanasi/PART%201%20Final%20Report.pdf',
    'jica': 'https://openjicareport.jica.go.jp/pdf/1000031820_02.pdf',
}
CLASSES = {
    'cdp': 'truck bus tractor bullock_cart jeep car auto_rickshaw rickshaw two_wheeler cycle',
    'jica': 'mixed_including_pedestrians motor_three_wheeler car_jeep small_goods heavy',
}


def extract(key, text):
    cdp = key == 'cdp'
    start = 'Traffic volume at major intersections' if cdp else 'Traffic Volume at Nearby Roads'
    end = 'Source: Traffic Police Department' if cdp else 'Source: JST'
    table = text.rsplit(start, 1)[-1].split(end, 1)[0]
    names = CLASSES[key].split()
    rows = []
    for line in table.splitlines():
        cells = line.replace(',', '').split()
        count = len(names) + int(cdp)
        if len(cells) <= count or not all(c.isdecimal() for c in cells[-count:]):
            continue
        site = ' '.join(cells[:-count])
        if site == 'Dharamshal':  # name wraps onto a second line
            site = 'Dharamshala'
        values = [int(c) for c in cells[-count:]]
        total = values.pop() if cdp else None
        flag = 'no_published_total' if total is None else ('match' if total == sum(values) else 'mismatch')
        for category, value in zip(names, values):
            rows.append((key, site, category, value, total, flag))
    if len(rows) != (130 if cdp else 10) or len(set(r[:3] for r in rows)) != len(rows):
        raise ValueError(f"{key} report structure has changed. Inspect the source table.")
    return rows


def build(folder):
    folder.mkdir(exist_ok=True, parents=True)
    rows = []
    for key, url in SOURCES.items():
        path = folder / (key + '.pdf')
        if not path.is_file():
            with urlopen(url, timeout=70) as response:
                body = response.read(20_000_001)
            if not body.startswith(b'%PDF') or len(body) > 20_000_000:
                raise ValueError("Unexpected report")
            path.write_bytes(body)
        raw = subprocess.check_output(['pdftotext', '-layout', str(path), '-'], encoding='utf8')
        rows.extend(extract(key, raw))
    with (folder / 'surveys.csv').open('w', newline='', encoding='utf8') as out:
        writer = csv.writer(out, lineterminator='\n')
        writer.writerow(('source','location','category','count','published_total','check_total'))
        writer.writerows(rows)


if __name__ == '__main__':
    build(Path('private/reports'))
