"""Render AFX profile artwork from GitHub's contribution calendar."""
import json
import math
import sys
from datetime import date, timedelta
from pathlib import Path
from xml.sax.saxutils import escape

LEVELS = ["NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE"]
DOTS = ["#29292d", "#59101c", "#9b142a", "#db2039", "#ff2544"]
MONO = "ui-monospace, SFMono-Regular, Consolas, monospace"


def label(x, y, value, size, color, anchor="start"):
    return (f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-family="{MONO}" '
            f'font-size="{size}" fill="{color}">{escape(str(value))}</text>')


def calendar_days(source):
    if source.get("errors"):
        raise ValueError("GitHub returned errors instead of a complete calendar.")
    weeks = source["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    days = []
    for week in weeks:
        for item in week["contributionDays"]:
            day = date.fromisoformat(item["date"])
            count = item["contributionCount"]
            if not isinstance(count, int) or count < 0:
                raise ValueError(f"Invalid contribution count for {day}")
            days.append((day, count, LEVELS.index(item["contributionLevel"])))
    days.sort()
    if len(days) < 350 or any(b[0] - a[0] != timedelta(days=1) for a, b in zip(days, days[1:])):
        raise ValueError("Calendar is incomplete. Keeping the previous artwork.")
    return days


# The picture element can request a still frame even when the browser treats
# an external SVG as a separate document with its own media preferences.
STILL_START = ('<style>#still:target ~ .artwork *{animation:none!important}'
               '#still:target ~ .artwork .motion,#still:target ~ .artwork .eaten,'
               '#still:target ~ .artwork .probe{display:none}</style><g id="still"/><g class="artwork">')


def document(title, desc, height, elements):
    return "\n".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 {height}" role="img" aria-labelledby="title desc">',
        f'<title id="title">{escape(title)}</title><desc id="desc">{escape(desc)}</desc>',
        STILL_START,
        f'<rect width="1000" height="{height}" fill="#09090b"/>',
        *elements, '</g></svg>', ''
    ])


def locations(days):
    start = days[0][0]
    sunday = start - timedelta(days=(start.weekday() + 1) % 7)
    return {(offset // 7, offset % 7): (day, count, level)
            for day, count, level in days for offset in [(day - sunday).days]}


def month_marks(tiles):
    for (week, row), (day, _, _) in tiles.items():
        if day.day <= 7 and row == 0 and 1 <= week <= max(w for w, _ in tiles) - 1:
            yield week, day.strftime("%b")


def snake_calendar(days, tiles):
    columns = max(w for w, _ in tiles) + 1
    dx = min(16.7, 895 / columns)
    x = lambda week: 75 + dx * week
    y = lambda row: 81 + 16 * row
    path = [(-4, 0)]
    row = 0
    for week in range(-3, columns + 5):
        path.append((week, row))
        if any(tiles.get((week, r), (None, 0, 0))[1] for r in range(7)):
            target = 6 - row
            step = 1 if target > row else -1
            for r in range(row + step, target + step, step):
                path.append((week, r))
            row = target
    arrival = {pos: i for i, pos in enumerate(path)}
    parts = [
        '<defs><clipPath id="field"><rect x="55" y="69" width="920" height="123"/></clipPath></defs>',
        '<style>@media (prefers-reduced-motion:reduce){.motion,.eaten{display:none}}</style>',
        label(34, 35, 'CONTRIBUTION SNAKE', 16, '#ffffff'),
        label(966, 35, f'{sum(n for _, n, _ in days):,} contributions', 14, '#ff344c', 'end'),
        *(label(x(w), 61, name, 11, '#c7c7ca') for w, name in month_marks(tiles)),
        *(label(33, y(r) + 4, s, 10, '#c7c7ca') for r, s in [(1,'M'), (3,'W'), (5,'F')])
    ]
    for pos, (day, count, level) in tiles.items():
        wx, wy = pos
        rect = f'x="{x(wx)-5.8:.2f}" y="{y(wy)-5.8:.2f}" width="11.6" height="11.6" rx="2.5"'
        parts.append(f'<rect {rect} fill="{DOTS[level]}"><title>{day}: {count}</title></rect>')
        if count:
            at = arrival[pos] / (len(path) - 1)
            parts.append(f'<rect class="eaten" {rect} fill="{DOTS[0]}" opacity="0">'
                         f'<animate attributeName="opacity" calcMode="discrete" dur="25s" repeatCount="indefinite" '
                         f'values="0;0.9;0" keyTimes="0;{at:.6f};1"/></rect>')
    parts.append('<g class="motion" clip-path="url(#field)">')
    for lag, color in [(3,'#971326'),(2,'#d31b32'),(1,'#ff2544'),(0,'#ffffff')]:
        frames = [path[max(i - lag, 0)] for i in range(len(path))]
        coords = ';'.join(f'{x(w):.2f} {y(r):.2f}' for w, r in frames)
        parts.append(f'<g><animateTransform attributeName="transform" type="translate" values="{coords}" '
                     f'dur="25s" repeatCount="indefinite" calcMode="linear"/>'
                     f'<rect x="-6" y="-6" width="12" height="12" rx="4" fill="{color}"/></g>')
    parts.extend(['</g>', label(34, 219, days[0][0].isoformat(), 12, '#c7c7ca'),
                  label(966, 219, days[-1][0].isoformat(), 12, '#c7c7ca', 'end')])
    return document("Contribution snake", "The snake collects squares for days with contributions.", 240, parts)


def skyline(days, tiles):
    columns = max(w for w, _ in tiles) + 1
    step = min(15.1, 815 / columns)
    peak = max(n for _, n, _ in days)
    parts = ['<style>@keyframes light{0%,100%{opacity:0}45%{opacity:.55}}'
             '.glint{opacity:0;animation:light 6s ease-in-out infinite}'
             '@media(prefers-reduced-motion:reduce){.glint{animation:none}}</style>',
             label(34, 35, 'CONTRIBUTION SKYLINE', 16, '#ffffff'),
             label(966, 35, f'Peak day  /  {peak} contributions', 14, '#ff344c', 'end')]
    for (w, r), (day, count, level) in sorted(tiles.items(), key=lambda v: (v[0][1], v[0][0])):
        px, py = 100 + w * step - r * 9, 132 + w * 0.8 + r * 8
        h = 2 + (67 * math.sqrt(count / peak) if peak else 0)
        a = (px, py - h)
        b = (px + step * .9, py + .72 - h)
        c = (b[0] - 8, b[1] + 7)
        d = (px - 8, py + 7 - h)
        def face(points, fill):
            coords = ' '.join(f'{i:.2f},{j:.2f}' for i, j in points)
            return f'<polygon points="{coords}" fill="{fill}"/>'
        parts.extend([f'<g><title>{day}: {count}</title>',
                      face([d, c, (c[0], c[1]+h), (d[0], d[1]+h)], '#60101c' if count else '#1b1b1f'),
                      face([c, b, (b[0], b[1]+h), (c[0], c[1]+h)], '#991329' if count else '#252529'),
                      face([a, b, c, d], DOTS[level])])
        if count:
            delay = w / columns * 4
            parts.append(f'<g class="glint" style="animation-delay:{delay:.2f}s">'
                         + face([a, b, c, d], '#ffffff') + '</g>')
        parts.append('</g>')
    parts.extend(label(round(47 + w * step), 254, name, 11, '#c7c7ca') for w, name in month_marks(tiles))
    parts.append(label(34, 283, 'Taller blocks mark days with more contributions.', 13, '#eeeeee'))
    return document('3D contribution graph', 'One block per day. Weeks run left to right.', 305, parts)


def weekly_activity(days, mobile=False):
    """Draw the most recent twelve Sunday-to-Saturday weeks, including the current partial week."""
    end = days[-1][0]
    current_sunday = end - timedelta(days=(end.weekday() + 1) % 7)
    start = current_sunday - timedelta(weeks=11)
    counts = [0] * 12
    for day, count, _ in days:
        if start <= day <= end:
            counts[(day - start).days // 7] += count

    total = sum(counts)
    maximum = max(counts)
    first_label = start.strftime('%d %b %Y')
    last_label = end.strftime('%d %b %Y')
    w, h = (620, 260) if mobile else (1000, 228)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-labelledby="title description">',
        '<title id="title">GitHub activity</title>',
        f'<desc id="description">{total:,} contributions from {first_label} through {last_label}. '
        'Each bar is a week, with the latest week on the right.</desc>',
        STILL_START,
        '<defs><linearGradient id="red" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#ff2544"/>'
        '<stop offset="1" stop-color="#9d1226"/></linearGradient></defs>',
        '<style>.probe{opacity:0}@media(prefers-reduced-motion:no-preference){'
        '.probe{opacity:1;animation:probe 5s linear infinite}'
        '@keyframes probe{from{transform:translateX(0)}to{transform:translateX(var(--span))}}'
        '.shine{animation:scan 7s ease-in-out infinite}'
        '@keyframes scan{0%,16%,80%,100%{opacity:0}44%{opacity:.65}}}</style>',
        f'<rect width="{w}" height="{h}" fill="#09090b"/>',
        label(27 if mobile else 39, 35 if mobile else 42, 'GITHUB ACTIVITY', 18, '#ff4158'),
    ]
    size = (70 if mobile else 94) if total < 10000 else (55 if mobile else 75)
    parts.append(f'<text x="{22 if mobile else 34}" y="{104 if mobile else 133}" fill="#f8f8f8" '
                 f'font-family="Arial, Helvetica, sans-serif" font-weight="800" font-size="{size}">{total:,}</text>')
    if mobile:
        label_x = max(196, 35 + len(f'{total:,}') * size * .64)
        parts.extend([label(label_x, 77, 'contributions', 21, '#f8f8f8'),
                      label(label_x, 104, 'in 12 weeks', 20, '#b9b9bd')])
        baseline, left, pitch, width, chart_height = 207, 32, 48, 33, 70
    else:
        parts.extend([label(40, 164, 'contributions in 12 weeks', 18, '#f8f8f8'),
                      label(40, 203, f'{first_label} – {last_label}', 15, '#b9b9bd')])
        baseline, left, pitch, width, chart_height = 163, 452, 42, 29, 97
    right = left + 11 * pitch + width
    for y in (baseline - chart_height, baseline - chart_height / 2, baseline):
        parts.append(f'<path d="M{left-4} {y}H{right+4}" fill="none" stroke="#36363a" stroke-dasharray="3 6"/>')
    span = right - left
    parts.append(f'<g style="--span:{span}px"><g class="probe">'
                 f'<path d="M{left} {baseline-chart_height}V{baseline+5}" stroke="#ff2544" '
                 'stroke-opacity=".45" stroke-dasharray="3 4"/>'
                 f'<path d="M{left-3} {baseline+7}l3 -4 3 4z" fill="#ff2544"/></g></g>')
    for i, count in enumerate(counts):
        x = left + i * pitch
        height = max(3, round(chart_height * count / maximum)) if maximum else 3
        y = baseline - height
        week_start = start + timedelta(weeks=i)
        week_end = min(end, week_start + timedelta(days=6))
        parts.append(f'<g><title>{week_start.isoformat()} to {week_end.isoformat()}: {count} contributions</title>')
        if count:
            parts.append(f'<rect x="{x}" y="{y}" width="{width}" height="{height}" rx="2" fill="url(#red)"/>')
            parts.append(f'<rect class="shine" x="{x}" y="{y}" width="{width}" height="3" rx="1" '
                         f'fill="#ffffff" opacity="0" style="animation-delay:{i * 0.19:.2f}s"/>')
        else:
            parts.append(f'<rect x="{x}" y="{baseline-2}" width="{width}" height="2" fill="#77777d"/>')
        if maximum and i == counts.index(maximum):
            parts.append(label(x + width/2, y - 6, str(count), 15, '#f8f8f8', 'middle'))
        parts.append('</g>')
    parts.extend([label(left, baseline + 32, first_label if mobile else start.strftime('%d %b'), 16, '#bebec2'),
                  label(right, baseline + 32, last_label if mobile else end.strftime('%d %b'), 16, '#bebec2', 'end'),
                  '</g></svg>', ''])
    return '\n'.join(parts)


if __name__ == '__main__':
    days = calendar_days(json.loads(Path(sys.argv[1]).read_text()))
    tiles = locations(days)
    dest = Path(sys.argv[2])
    dest.mkdir(parents=True, exist_ok=True)
    for name, content in [('snake.svg', snake_calendar(days, tiles)), ('skyline.svg', skyline(days, tiles)),
                          ('contribution-weeks.svg', weekly_activity(days)),
                          ('contribution-weeks-mobile.svg', weekly_activity(days, mobile=True))]:
        (dest / name).write_text(content, encoding='utf-8')
