"""Charts, drawn as plain SVG on the server so they work offline and without scripts.

One series (the weekly count) in one colour. The usual range is a quiet band
behind it. A signal week is marked with a dot as well as a colour, and a week
with no report is drawn as an open ring on the baseline, never as a zero.
Colours come from the stylesheet, so light and dark themes both work.
"""
from __future__ import annotations

from html import escape
from math import ceil, floor, log10
from typing import List, Optional

from . import weeks


def _nice_max(value: float) -> float:
    if value <= 4:
        return 4
    power = 10 ** floor(log10(value))
    for step in (1, 2, 2.5, 4, 5, 8, 10):
        if value <= step * power:
            return step * power
    return 10 * power


def _bar(x: float, y: float, w: float, base: float) -> str:
    """A column with a rounded top and a square foot on the baseline."""
    h = base - y
    r = min(4.0, w / 2, h)
    if h <= 0:
        return ""
    return (f"M{x:.1f},{base:.1f}V{y + r:.1f}Q{x:.1f},{y:.1f} {x + r:.1f},{y:.1f}"
            f"H{x + w - r:.1f}Q{x + w:.1f},{y:.1f} {x + w:.1f},{y + r:.1f}V{base:.1f}Z")


def series_chart(points: List[dict], focus: Optional[int], label: str) -> str:
    """Weekly counts with the usual range behind them. `points` come from review.history()."""
    if not points:
        return ""
    width, height = 960, 320
    left, right, top, bottom = 46, 46, 18, 34
    plot_w, plot_h = width - left - right, height - top - bottom
    base = top + plot_h
    n = len(points)
    band = plot_w / n
    bar_w = max(1.5, min(24.0, band - 2))
    highest = max([p["cases"] or 0 for p in points] + [p["line"] or 0 for p in points])
    top_value = _nice_max(highest * 1.08)
    y = lambda v: base - plot_h * v / top_value  # noqa: E731

    out = [f'<svg class="chart" viewBox="0 0 {width} {height}" role="img" aria-label="{escape(label)}" preserveAspectRatio="xMidYMid meet">']
    for i in range(5):
        value = top_value * i / 4
        yy = y(value)
        out.append(f'<line class="{"axis" if i == 0 else "grid"}" x1="{left}" x2="{width - right}" y1="{yy:.1f}" y2="{yy:.1f}"/>')
        text = f"{value:,.0f}" if value == int(value) else f"{value:,.1f}"
        out.append(f'<text class="tick" x="{left - 8}" y="{yy + 4:.1f}" text-anchor="end">{text}</text>')
        out.append(f'<text class="tick" x="{width - right + 8}" y="{yy + 4:.1f}">{text}</text>')  # repeated on the right, where a phone starts

    # The usual range: from zero up to the line above which a count is rare. A report that followed silent
    # weeks is judged against all of those weeks together, so its range is taller; it is drawn apart, hatched.
    steps, open_run, held = [], False, []
    for i, p in enumerate(points):
        x0, x1 = left + i * band, left + (i + 1) * band
        if p["line"] is not None and p.get("held", 1) > 1:
            held.append(f'<rect class="usual held" x="{x0:.1f}" y="{y(p["line"]):.1f}" width="{x1 - x0:.1f}" height="{base - y(p["line"]):.1f}"/>')
        if p["line"] is None or p.get("held", 1) > 1:
            if open_run:
                steps.append(f"V{base:.1f}Z")
                open_run = False
            continue
        yy = y(p["line"])
        steps.append((f"V{yy:.1f}" if open_run else f"M{x0:.1f},{base:.1f}V{yy:.1f}") + f"H{x1:.1f}")
        open_run = True
    if open_run:
        steps.append(f"V{base:.1f}Z")
    if steps:
        out.append(f'<path class="usual" d="{"".join(steps)}"/>')
    if held:
        out.append('<defs><pattern id="hatch" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
                   '<rect class="hatch-bg" width="5" height="5"/><line class="hatch-line" x1="0" y1="0" x2="0" y2="5"/></pattern></defs>')
        out += held

    last_label_x = -999.0
    for i, p in enumerate(points):
        x0 = left + i * band
        cx = x0 + band / 2
        day = weeks.monday(p["week"])
        if day.day <= 7 and day.month in (1, 4, 7, 10) and cx - last_label_x > 70 and cx < width - right - 30:
            out.append(f'<line class="tickmark" x1="{cx:.1f}" x2="{cx:.1f}" y1="{base}" y2="{base + 5}"/>')
            out.append(f'<text class="tick" x="{cx:.1f}" y="{base + 20}" text-anchor="middle">{weeks.month_label(p["week"])}</text>')
            last_label_x = cx

        tip = [weeks.label(p["week"])]
        if p["cases"] is None:
            tip.append("No report")
        else:
            tip.append(f'{p["cases"]:,} {"case" if p["cases"] == 1 else "cases"}')
        if p["expected"] is not None:
            e = p["expected"]
            tip.append("Usual: less than 1" if e < 0.95 else ("Usual: about %.0f" % e if e >= 10 else "Usual: about %.1f" % e))
            tip.append(f'Rare above {p["line"]:,}')
            if p.get("held", 1) > 1:
                tip.append(f'After {p["held"] - 1} missed {"week" if p["held"] == 2 else "weeks"}: judged against {p["held"]} weeks together')
        if p["status"] == "signal":
            tip.append("Signal")
        classes = "pt" + (" focus" if p["week"] == focus else "")
        out.append(f'<g class="{classes}" data-tip="{escape("|".join(tip))}"><title>{escape(", ".join(tip))}</title>')
        out.append(f'<rect class="hit" x="{x0:.1f}" y="{top}" width="{band:.1f}" height="{plot_h}"/>')
        if p["cases"] is None:
            out.append(f'<circle class="gap" cx="{cx:.1f}" cy="{base - 5:.1f}" r="3.2"/>')
        else:
            signal = p["status"] == "signal"
            d = _bar(cx - bar_w / 2, y(p["cases"]), bar_w, base)
            if d:
                out.append(f'<path class="bar{" signal" if signal else ""}" d="{d}"/>')
            if signal:
                out.append(f'<circle class="mark" cx="{cx:.1f}" cy="{max(top + 6, y(p["cases"]) - 9):.1f}" r="4.5"/>')
        out.append("</g>")
    out.append("</svg>")
    return "".join(out)


def sparkline(counts: List[Optional[int]]) -> str:
    """The last half-year at a glance, with the newest week picked out. Decorative: the sentence beside it carries the meaning."""
    counts = counts[-26:]
    if not counts:
        return ""
    width, height = 208, 44
    band = width / len(counts)
    bar_w = max(1.5, band - 2)
    top_value = max([c or 0 for c in counts] + [1])
    out = [f'<svg class="spark" viewBox="0 0 {width} {height}" aria-hidden="true" focusable="false">']
    out.append(f'<line class="axis" x1="0" x2="{width}" y1="{height - 0.5}" y2="{height - 0.5}"/>')
    for i, c in enumerate(counts):
        x = i * band + (band - bar_w) / 2
        if c is None:
            out.append(f'<circle class="gap" cx="{x + bar_w / 2:.1f}" cy="{height - 4}" r="1.8"/>')
            continue
        h = max(1.0, (height - 6) * c / top_value) if c else 0
        if h:
            cls = "bar signal" if i == len(counts) - 1 else "bar"
            out.append(f'<rect class="{cls}" x="{x:.1f}" y="{height - 1 - h:.1f}" width="{bar_w:.1f}" height="{h:.1f}" rx="1"/>')
    out.append("</svg>")
    return "".join(out)


def meter(share: float) -> str:
    """How much of something arrived, as a thin bar."""
    share = max(0.0, min(1.0, share))
    return (f'<span class="meter" role="img" aria-label="{share:.0%}"><span style="width:{ceil(share * 100)}%"></span></span>')


def range_bars(rows: List[tuple], label: str, unit: str) -> str:
    """Compare a few ranges on one scale. rows: (name, low, high). One colour; every bar carries its own figures."""
    if not rows:
        return ""
    width, row_h, left, right = 860, 58, 14, 150
    top_value = _nice_max(max(high for _, _, high in rows))
    plot = width - left - right
    height = row_h * len(rows) + 8
    out = [f'<svg class="ranges" viewBox="0 0 {width} {height}" role="img" aria-label="{escape(label)}">']
    for i, (name, low, high) in enumerate(rows):
        y = i * row_h
        x0, x1 = left + plot * low / top_value, left + plot * high / top_value
        w = max(6.0, x1 - x0)
        text = f"{low:.0f} to {high:.0f}" if round(low) != round(high) else f"{low:.0f}"
        out.append(f'<text class="name" x="{left}" y="{y + 20}">{escape(name)}</text>')
        out.append(f'<line class="track" x1="{left}" x2="{left + plot}" y1="{y + 38}" y2="{y + 38}"/>')
        out.append(f'<rect class="range" x="{x0:.1f}" y="{y + 30}" width="{w:.1f}" height="16" rx="4"><title>{escape(name)}: {text} {escape(unit)}</title></rect>')
        out.append(f'<text class="val" x="{x0 + w + 10:.1f}" y="{y + 43}">{text} {escape(unit)}</text>')
    out.append("</svg>")
    return "".join(out)
