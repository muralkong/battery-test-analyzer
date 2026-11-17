"""Small, dependency-free HTML/SVG report helpers (copied per standalone repo)."""
from html import escape
import math

PALETTE = ["#2563eb", "#0f9d8a", "#e67e22", "#9b51e0", "#e05263"]


def table(headers, rows):
    head = "".join(f"<th>{escape(str(x))}</th>" for x in headers)
    body = "".join("<tr>" + "".join(f"<td>{escape(str(x))}</td>" for x in row) + "</tr>" for row in rows)
    return f'<div class="table-wrap"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def cards(items):
    return '<div class="cards">' + "".join(f'<div class="card"><div class="label">{escape(str(label))}</div><div class="value">{escape(str(value))}</div><small>{escape(str(note))}</small></div>' for label, value, note in items) + '</div>'


def chart(series, title, x_label="Time (h)", y_label="", y_bounds=None):
    """series: (label, [(x,y), ...]); large traces are evenly downsampled for SVG."""
    clean = [(str(label), [(float(x), float(y)) for x, y in points if math.isfinite(float(x)) and math.isfinite(float(y))]) for label, points in series]
    all_points = [point for _, points in clean for point in points]
    if not all_points:
        return '<p class="note">No plottable samples.</p>'
    xmin, xmax = min(p[0] for p in all_points), max(p[0] for p in all_points)
    ymin, ymax = (y_bounds if y_bounds is not None else (min(p[1] for p in all_points), max(p[1] for p in all_points)))
    if xmax == xmin:
        xmax += 1
    if ymax == ymin:
        ymin -= 0.5
        ymax += 0.5
    if y_bounds is None:
        pad = (ymax - ymin) * .08
        ymin -= pad
        ymax += pad
    left, top, width, height = 74, 26, 800, 276
    def px(x): return left + (x - xmin) / (xmax - xmin) * width
    def py(y): return top + height - (y - ymin) / (ymax - ymin) * height
    parts = [f'<svg viewBox="0 0 920 390" role="img" aria-label="{escape(title)}"><title>{escape(title)}</title>']
    for i in range(6):
        x = xmin + (xmax-xmin)*i/5
        y = ymin + (ymax-ymin)*i/5
        parts.append(f'<line x1="{left}" y1="{py(y):.1f}" x2="{left+width}" y2="{py(y):.1f}" stroke="#e5eaf2"/><text x="{left-10}" y="{py(y)+4:.1f}" text-anchor="end">{y:.3g}</text><text x="{px(x):.1f}" y="{top+height+23}" text-anchor="middle">{x:.3g}</text>')
    for index, (label, points) in enumerate(clean):
        color = PALETTE[index % len(PALETTE)]
        step = max(1, math.ceil(len(points)/900))
        sampled = points[::step]
        if points and sampled[-1] != points[-1]: sampled.append(points[-1])
        coords = ' '.join(f'{px(x):.2f},{py(y):.2f}' for x,y in sampled)
        parts.append(f'<polyline fill="none" stroke="{color}" stroke-width="2.2" points="{coords}"/>')
        legend_x = 80 + index*260
        parts.append(f'<line x1="{legend_x}" y1="365" x2="{legend_x+22}" y2="365" stroke="{color}" stroke-width="3"/><text x="{legend_x+30}" y="369">{escape(label)}</text>')
    parts.append(f'<text x="470" y="344" text-anchor="middle">{escape(x_label)}</text><text x="18" y="166" transform="rotate(-90 18 166)" text-anchor="middle">{escape(y_label)}</text></svg>')
    return '<section class="panel"><h2>'+escape(title)+'</h2>'+''.join(parts)+'</section>'


def page(title, subtitle, content, badge="ENGINEERING PORTFOLIO"):
    return f'''<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{escape(title)}</title><style>
    *{{box-sizing:border-box}} body{{margin:0;background:#f1f5fa;color:#183047;font-family:Inter,"Noto Sans KR",Arial,sans-serif;line-height:1.6}}header{{background:#11283e;color:white;padding:48px max(24px,calc((100% - 1160px)/2)) 42px}}header h1{{font-size:34px;letter-spacing:-1px;line-height:1.2;margin:15px 0}}header p{{max-width:900px;color:#c9d6e5}}.badge{{font-size:11px;letter-spacing:2px;color:#79daca;font-weight:700}}main{{max-width:1208px;margin:auto;padding:28px 24px 50px}}.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:16px;margin-bottom:25px}}.card,.panel{{background:white;border:1px solid #dde6f0;border-radius:12px;padding:23px;box-shadow:0 3px 9px #142b4510}}.card{{min-width:0;overflow-wrap:anywhere}}.card small{{display:block;line-height:1.5}}.label{{line-height:1.5;min-height:36px;font-size:12px;text-transform:uppercase;letter-spacing:1px;color:#5b7083}}.value{{font-size:31px;line-height:1.4;font-weight:700;color:#133d61;margin:9px 0}}small,.note{{color:#60758a}}.panel{{margin:22px 0}}.panel h2{{margin:0 0 14px;font-size:19px}}.callout{{padding:17px 20px;background:#e7f3f4;border-left:4px solid #0f9d8a;border-radius:4px}}.warning{{background:#fff1dd;border-color:#d98021}}.table-wrap{{overflow-x:auto}}table{{border-collapse:collapse;width:100%;font-size:13px}}th,td{{text-align:left;padding:11px 12px;border-bottom:1px solid #e3eaf2;white-space:nowrap}}th{{color:#496177;background:#f5f8fc}}svg{{width:100%;height:auto;display:block}}svg text{{font:12px Arial,sans-serif;fill:#5c7084}}code{{background:#eaf0f6;border-radius:4px;padding:2px 6px}}footer{{font-size:12px;color:#718295;margin-top:26px}}@media(max-width:650px){{header h1{{font-size:27px}}main{{padding:18px 12px}}.panel{{padding:15px}}}}@media print{{body{{background:white}}header{{padding:24px}}.panel,.card{{box-shadow:none;break-inside:avoid}}}}
    </style></head><body><header><span class="badge">{escape(badge)}</span><h1>{escape(title)}</h1><p>{escape(subtitle)}</p></header><main>{content}<footer>Reproducible engineering demo · All figures are generated from the supplied inputs · No external network requests.</footer></main></body></html>'''
