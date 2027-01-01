"""Create the historical hourly figure from the same view as the CSV export."""
from pathlib import Path
import sqlite3
from .collect import load_reference, SCHEMA


def render():
    db = sqlite3.connect(":memory:")
    db.executescript(SCHEMA)
    load_reference(db)
    rows = list(db.execute("SELECT * FROM hourly_profile ORDER BY hour"))
    db.close()
    lines = ['''<svg xmlns="http://www.w3.org/2000/svg" width="980" height="405" viewBox="0 0 980 405" role="img" aria-labelledby="profiletitle">
<title id="profiletitle">Historical route estimates in Varanasi, 2019. The largest travel time premium was 33.43 percent at 18:00.</title>
<rect width="980" height="405" rx="15" fill="#f4f6ef"/>
<g fill="#183835" font-family="Arial, sans-serif">
<text x="36" y="43" font-size="25" font-weight="bold">Extra travel time by hour · Varanasi</text>
<text x="36" y="72" font-size="16">Relative to the archive’s no-traffic estimates, June–November 2019</text>
<text x="939" y="43" text-anchor="end" font-size="17" font-weight="bold" fill="#954019">137,592 route queries</text>''']
    baseline = 280
    for pct in (-10, 0, 10, 20, 30):
        y = baseline - pct*5
        color = '#8aa49b' if pct == 0 else '#d5ded6'
        lines.append(f'<path d="M78 {y}H945" stroke="{color}"/><text x="65" y="{y+5}" font-size="15" text-anchor="end">{pct}%</text>')
    for h, n, speed, pct in rows:
        x = 82 + h*36
        y = baseline - max(pct, 0)*5
        color = '#b14d20' if h==18 else ('#0a6960' if pct>=0 else '#819a99')
        lines.append(f'<rect x="{x}" y="{y}" width="26" height="{abs(pct)*5}" fill="{color}" rx="2"><title>{h:02}:00 · {n} queries · {speed} km/h · {pct}%</title></rect>')
        if h % 2 == 0:
            lines.append(f'<text x="{x+13}" y="353" text-anchor="middle" font-size="16">{h:02}:00</text>')
        if h == 18:
            lines.append(f'<text x="{x+13}" y="{y-8}" text-anchor="middle" fill="#954019" font-size="18" font-weight="bold">+{pct}%</text>')
    lines.append('<text x="36" y="386" font-size="15">Source · Akbar et al. (2023), Zenodo 10499064, CC BY 4.0 · KashiFlow aggregation · Historical estimates</text></g></svg>')
    return "\n".join(lines)+"\n"


if __name__ == "__main__":
    Path("assets/profile.svg").write_text(render(), encoding="utf8")
