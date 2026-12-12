"""Export a self-contained HTML report and standalone vector figures."""

from html import escape
from pathlib import Path

INK = "#102d43"
MUTED = "#486378"
GRID = "#dce8ee"
OCEAN = "#007f84"
ORANGE = "#b24a2c"
PURPLE = "#66549b"
COLORS = {
    "static": "#63798a", "fixed": ORANGE, "channel": PURPLE,
    "proposed": OCEAN, "sensitivity": "#1757a0",
}


class Figure:
    def __init__(self, title, description, width=900, height=420):
        self.parts = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}" role="img" aria-label="{escape(title)}">',
            f"<title>{escape(title)}</title><desc>{escape(description)}</desc>",
        ]
        self.rect(0, 0, width, height, "white")
        self.text(24, 34, title, size=24, bold=True)

    def rect(self, x, y, width, height, fill, rounded=0):
        self.parts.append(f'<rect x="{x:.2f}" y="{y:.2f}" width="{width:.2f}" '
                          f'height="{height:.2f}" fill="{fill}" rx="{rounded}" />')

    def line(self, x1, y1, x2, y2, color=GRID, width=1, dashed=False):
        dash = ' stroke-dasharray="7 5"' if dashed else ""
        self.parts.append(f'<line x1="{x1:.2f}" y1="{y1:.2f}" x2="{x2:.2f}" y2="{y2:.2f}" '
                          f'stroke="{color}" stroke-width="{width}"{dash} />')

    def circle(self, x, y, radius, fill, stroke="white"):
        self.parts.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{radius}" fill="{fill}" '
                          f'stroke="{stroke}" stroke-width="2" />')

    def text(self, x, y, value, fill=INK, size=15, anchor="start", bold=False):
        weight = 700 if bold else 400
        self.parts.append(f'<text x="{x:.2f}" y="{y:.2f}" fill="{fill}" font-size="{size}" '
                          f'font-family="Arial, sans-serif" font-weight="{weight}" '
                          f'text-anchor="{anchor}">{escape(str(value))}</text>')

    def legend(self, labels, y, spacing=220):
        for index, (label, color) in enumerate(labels):
            x = 26 + index * spacing
            self.rect(x, y - 11, 13, 13, color, rounded=3)
            self.text(x + 20, y, label, size=13)

    def render(self):
        return "\n".join([*self.parts, "</svg>"])


def topology(settings):
    figure = Figure("Acoustic network topology", "Two seabed sources send data to a surface sink "
                    "via six relay candidates. In grayhole trials R1 has reduced forwarding.",
                    height=450)
    xmap = lambda x: 96 + 0.81 * x
    ymap = lambda y: 79 + 0.78 * y
    coords = {node: (xmap(px), ymap(py)) for node, (px, py) in settings["positions_m"].items()}
    figure.rect(90, 79, 735, 321, "#eff7fa", rounded=6)
    for depth in (0, 100, 200, 300, 400):
        y = ymap(depth)
        figure.line(90, y, 824, y, "#b4d2de" if depth == 0 else GRID)
        figure.text(80, y + 5, f"{depth} m", fill=MUTED, size=13, anchor="end")
    for source, relays in settings["routes"].items():
        for relay in relays:
            color = ORANGE if relay == "R1" else OCEAN if relay == "R3" else "#7b98aa"
            for origin, destination in ((source, relay), (relay, "Sink")):
                figure.line(*coords[origin], *coords[destination], color,
                            4 if relay in {"R1", "R3"} else 1.5, dashed=relay == "R3")
    for node, (x, y) in coords.items():
        figure.circle(x, y, 9, ORANGE if node == "R1" else INK)
        if node == "Sink":
            figure.text(x, y - 15, "Surface sink", anchor="middle", bold=True)
        elif node.startswith("S"):
            figure.text(x + 15, y + 5, f"{node} source / monitor", size=13, bold=True)
        else:
            figure.rect(x - 18, y + 12, 36, 21, "white", rounded=4)
            figure.text(x, y + 27, node, size=13, anchor="middle", bold=True)
    figure.legend([("R1 path in grayhole cases", ORANGE),
                   ("S1 bypass via R3", OCEAN), ("Other candidate paths", "#7b98aa")], 430)
    return figure


def comparison(title, metric, cases, method_ids, summaries, labels):
    figure = Figure(title, f"{title} for {len(cases)} scenarios. "
                    "Exact values are labeled on each horizontal bar.", height=360)
    left, plot_width = 205, 245
    for panel, case in enumerate(cases):
        panel_start = 24 + panel * 440
        bar_left = left if panel == 0 else 475
        width = 212 if panel == 0 else plot_width
        figure.text(panel_start, 77, case.replace(" / ", " · "), bold=True)
        for tick in (0, 25, 50, 75, 100):
            x = bar_left + tick / 100 * width
            figure.line(x, 105, x, 302)
            figure.text(x, 326, f"{tick:g}", fill=MUTED, size=12, anchor="middle")
        for index, method in enumerate(method_ids):
            y = 125 + index * 38
            value = summaries[case, method][metric]
            color = COLORS[method]
            if panel == 0:
                figure.text(25, y + 5, labels[method], size=14)
            end = bar_left + value / 100 * width
            figure.rect(bar_left, y - 8, end - bar_left, 17, color, rounded=3)
            figure.text(end + 7, y + 5, f"{value:.1f}%", size=12, bold=True)
    figure.text(875, 327, "Percent", fill=MUTED, size=12, anchor="end")
    return figure


def line_frame(figure, total_minutes, ymax, ticks, axis_label, min_value=0):
    left, right, top, bottom = 82, 863, 70, 320
    xmap = lambda x: left + (right - left) * x / total_minutes
    ymap = lambda y: bottom - (bottom - top) * (y - min_value) / (ymax - min_value)
    figure.text(left, 56, axis_label, fill=MUTED, size=13)
    for tick in ticks:
        y = ymap(tick)
        figure.line(left, y, right, y)
        figure.text(left - 12, y + 5, f"{tick:g}", fill=MUTED, size=13, anchor="end")
    figure.line(left, top, left, bottom, MUTED)
    figure.line(left, bottom, right, bottom, MUTED)
    steps = min(6, total_minutes // 30)
    for tick in range(steps + 1):
        minute = total_minutes * tick / steps
        x = xmap(minute)
        figure.line(x, bottom, x, bottom + 5, MUTED)
        figure.text(x, bottom + 23, f"{minute:g}", fill=MUTED, size=13, anchor="middle")
    figure.text(right, bottom + 45, "Simulated minutes (round end)", fill=MUTED, size=13,
                anchor="end")
    return xmap, ymap


def line_series(figure, points, xmap, ymap, color):
    previous = None
    for minute, value in points:
        if value is None:
            previous = None
            continue
        point = (xmap(minute), ymap(value))
        if previous is not None:
            figure.line(*previous, *point, color, width=2.6)
        figure.circle(*point, 4.5, color)
        previous = point


def trust_chart(rows, minutes):
    figure = Figure("Trust across monitoring rounds", "R1 and honest R4 trust in the "
                    "first busy 50% omission run. Missing points indicate insufficient evidence.")
    relays = [("R1", ORANGE), ("R4", OCEAN)]
    visible = [row["trust"] for row in rows
               if row["relay"] in dict(relays) and row["trust"] is not None]
    ymax = max(1.25, max(visible, default=1))
    xmap, ymap = line_frame(figure, minutes, ymax, (0, 0.25, 0.60, 0.80, 1, 1.25), "Trust score")
    figure.line(xmap(0), ymap(0.60), xmap(minutes), ymap(0.60), ORANGE, width=1.4, dashed=True)
    for relay, color in relays:
        line_series(figure, [(row["minute"], row["trust"]) for row in rows if row["relay"] == relay],
                    xmap, ymap, color)
    for row in rows:
        if row["relay"] == "R1" and row["new_suspect"]:
            x, y = xmap(row["minute"]), ymap(row["trust"])
            figure.circle(x, y, 10, "none", ORANGE)
            right_side = row["minute"] <= minutes / 2
            figure.text(x + (16 if right_side else -16), y + 6, f"R1 confirmed at {row['minute']} min",
                        fill=ORANGE, size=13, anchor="start" if right_side else "end", bold=True)
    figure.legend([("R1, 50% configured omission", ORANGE),
                   ("R4, honest relay", OCEAN), ("Threshold at 0.60", "#98624d")], 394, spacing=240)
    return figure


def routes_chart(rows, minutes, per_source):
    figure = Figure("S1 route assignments", "Packets assigned to R1, R2 and R3 by round "
                    "in the first busy 50% omission run.")
    step = max(1, (per_source + 3) // 4)
    ymax = step * 4
    xmap, ymap = line_frame(figure, minutes, ymax, range(0, ymax + 1, step), "Packets routed per round")
    colors = {"R1": ORANGE, "R2": PURPLE, "R3": OCEAN}
    for relay, color in colors.items():
        line_series(figure, [(row["minute"], row["routed"]) for row in rows if row["relay"] == relay],
                    xmap, ymap, color)
    figure.legend(list(colors.items()), 394, spacing=104)
    return figure


CSS = """
:root {color-scheme:light; font-family:system-ui,sans-serif; color:#102d43; background:#edf5f8}
* {box-sizing:border-box}
body {margin:0}
main {max-width:1040px; margin:auto; padding:0 24px 64px}
header {padding:50px 0 30px; border-bottom:3px solid #007f84}
h1 {font-size:clamp(1.9rem,5vw,3.35rem); line-height:1.06; letter-spacing:-.045em; max-width:850px; margin:.2em 0 .4em}
h2 {font-size:1.62rem; margin-top:0; letter-spacing:-.025em}
h3 {font-size:1.1rem}
p,li {line-height:1.55}
.course {color:#006b70; font-size:.78rem; text-transform:uppercase; letter-spacing:.14em; font-weight:800}
.lead {font-size:1.1rem; max-width:800px}
section {margin-top:34px}
.cards {display:grid; grid-template-columns:repeat(auto-fit,minmax(210px,1fr)); gap:12px}
.card {background:#fff; padding:16px; border:1px solid #d6e7ed; border-radius:12px}
.card strong {font-size:1.9rem; letter-spacing:-.05em; color:#006b70}
.card p {font-size:.92rem; margin:6px 0 0}
figure {margin:16px 0; background:#fff; border:1px solid #d6e7ed; border-radius:13px; overflow:hidden; break-inside:avoid}
figure svg {display:block; width:100%; height:auto}
figcaption {color:#34566c; padding:12px 20px 16px; border-top:1px solid #d6e7ed; line-height:1.5}
.table-scroll {overflow:auto; background:#fff; border-radius:10px; border:1px solid #d6e7ed}
table {border-collapse:collapse; width:100%; font-size:.86rem; font-variant-numeric:tabular-nums}
caption {text-align:left; padding:12px 14px; font-weight:700}
th,td {border-bottom:1px solid #d6e7ed; padding:8px 10px; text-align:left}
th {background:#dcecf1}
tr:nth-child(even) td {background:#f5fafb}
a {color:#0b5891; text-underline-offset:2px}
code {background:#dcecf1; padding:1px 4px; border-radius:3px}
.formula {background:#fff; padding:12px 16px; border-left:4px solid #007f84}
footer {margin-top:36px; padding-top:14px; border-top:1px solid #bdd3df; font-size:.92rem}
@media print {
  :root {background:#fff}
  main {padding:0}
  header {padding-top:8px}
  section {margin-top:20px}
  h2,h3 {break-after:avoid}
  .cards {break-inside:avoid}
  figure svg {max-height:315px}
  tr {break-inside:avoid}
}
"""


def num(value, decimals=1, suffix=""):
    return "—" if value is None else f"{value:.{decimals}f}{suffix}"


def create_report(out: Path, settings, summary, evidence, routes, _delivery):
    calm, busy, mild, strong = [case["name"] for case in settings["scenarios"]]
    labels = {method["name"]: method["label"] for method in settings["methods"]}
    grouped = {(row["scenario"], row["method"]): row for row in summary}
    active_methods = list(labels)[1:]
    p60, p80, strong60 = (grouped[mild, "proposed"], grouped[mild, "sensitivity"],
                         grouped[strong, "proposed"])
    fixed = grouped[busy, "fixed"]
    filtered = grouped[busy, "proposed"]
    trials = settings["trials_per_scenario"]
    seed = settings["seed_start"]
    minutes = settings["rounds"] * settings["round_minutes"]
    traffic_rate = settings["packets_per_source_per_round"]
    detail = [row for row in evidence if row["scenario"] == strong and row["method"] == "proposed"]
    path = [row for row in routes if row["scenario"] == strong
            and row["method"] == "proposed" and row["source"] == "S1"]
    first = next(row for row in detail if row["relay"] == "R1")
    confirmed = next((row for row in detail if row["relay"] == "R1" and row["new_suspect"]), None)
    if confirmed:
        event = (f"In seed {seed}, R1 entered the suspect list at minute {confirmed['minute']}. "
                 "Its later scores disappear when it receives too few monitored packets.")
    else:
        event = f"In seed {seed}, R1 never met the two-round confirmation rule."
    captions = {
        "topology": "Each source also monitors its selected relay. Every relay can reach the surface "
                    "sink. R3 is S1’s highest-scoring alternate route while R1 is listed and R3 is clear.",
        "false_positives": "Each rate is the share of honest relays ever listed over all runs in that "
                           "scenario. For the busy all-honest case, the fixed watchdog averaged "
                           f"{fixed['false_alerts_per_run']:.2f} false alerts per run and the proposed "
                           f"0.60 rule averaged {filtered['false_alerts_per_run']:.2f}.",
        "detection": "Each rate is the share of runs in which R1 was listed by the end of the run. "
                     "The table includes 95% Wilson intervals and time to confirmation.",
        "delivery": "Delivery is the percent of all source packets that arrived at the surface sink. "
                    "Every method uses the same packet-level random draws for each seed.",
        "trust": event,
        "routes": "Assignments take effect in the round after confirmation. Horizontal positions "
                  "mark round ends. S1 still uses its unaffected planned routes.",
    }
    figures = {
        "topology": topology(settings),
        "false_positives": comparison("False-positive rate with all relays honest", "false_positive_pct",
                                     (calm, busy), active_methods, grouped, labels),
        "detection": comparison("R1 confirmed by the end of the run", "detection_pct",
                                (mild, strong), active_methods, grouped, labels),
        "delivery": comparison("Packet delivery to the surface sink", "mean_pdr_pct",
                               (mild, strong), list(labels), grouped, labels),
        "trust": trust_chart(detail, minutes),
        "routes": routes_chart(path, minutes, traffic_rate),
    }
    assets = out / "figures"
    assets.mkdir(exist_ok=True)
    embeds = {}
    for name, figure in figures.items():
        svg = figure.render()
        (assets / (name + ".svg")).write_text(svg, encoding="utf-8")
        embeds[name] = f"<figure>{svg}<figcaption>{escape(captions[name])}</figcaption></figure>"

    rows = []
    for row in summary:
        low, high = row["detection_ci_low_pct"], row["detection_ci_high_pct"]
        confidence = "—" if low is None else f"{low:.1f}–{high:.1f}%"
        detection = ("—" if row["detection_pct"] is None else
                     f"{row['detections']}/{trials} ({row['detection_pct']:.1f}%)")
        cells = [
            row["scenario"], labels[row["method"]], detection, confidence,
            num(row["median_detection_min"], 0), num(row["false_positive_pct"], 1, "%"),
            num(row["mean_pdr_pct"], 2, "%"), f"{row['mean_gain_over_static_pp']:+.2f}",
        ]
        rows.append("<tr>" + "".join(f"<td>{escape(str(cell))}</td>" for cell in cells) + "</tr>")
    fields = "".join(f'<th scope="col">{col}</th>' for col in (
        "Scenario", "Method", "Detected", "95% CI", "Median min",
        "False positives", "Mean PDR", "Δ PDR (pp)",
    ))
    table = f'<div class="table-scroll"><table><thead><tr>{fields}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>'

    html = f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Observability-aware grayhole detection | Simulation results</title>
<style>{CSS}</style>
<body><main>
<header><div class="course">Wireless Networks · Simulation Results</div>
<h1>Observability-aware grayhole detection underwater</h1>
<p class="lead">A packet-level simulation of whether the surface sink can identify a relay that
selectively drops packets while acoustic monitoring is unreliable.</p>
<p>{trials} seeds per case · {minutes} simulated minutes per run ·
{traffic_rate:,} packets per source every {settings['round_minutes']} minutes</p></header>
<section class="cards" aria-label="Key measurements">
<div class="card"><strong>{p60['detections']}/{trials}</strong><p>30% grayhole detections at the project threshold of 0.60</p></div>
<div class="card"><strong>{p80['detections']}/{trials}</strong><p>30% grayhole detections at the sensitivity threshold of 0.80</p></div>
<div class="card"><strong>{strong60['mean_gain_over_static_pp']:+.2f} pp</strong><p>Delivery change with the 0.60 rule in the 50% grayhole case</p></div>
</section>
<section><h2>Network and detection method</h2>
{embeds['topology']}
<ol>
<li><strong>Filter.</strong> Begin with packets whose receipt at the relay is known. Exclude a
watch window if the monitor was transmitting, detected overlapping acoustic traffic, or recorded
a receiver fault. A clear window can still lose the acoustic signal.</li>
<li><strong>Score.</strong> Each observable window contributes a distance-based probability
of overhearing an honest forward. Sum these probabilities to get expected forwards heard.</li>
<li><strong>Confirm and reroute.</strong> At each 30-minute boundary the sink scores each relay.
A score below threshold in two consecutive rounds confirms a suspect. Each scored round
needs at least {settings['min_windows']} eligible windows. A missing score breaks the streak.
The sink ranks confirmed suspects by their estimated drop at confirmation and routes around
them from the next round when an alternative exists.</li>
</ol>
<p class="formula"><strong>Trust = heard forwards ÷ expected forwards heard.</strong>
Estimated drop (%) = max(0, 1 − trust) × 100. In the project example, 60 heard out of 72
expected gives trust 0.833 and estimated drop 16.7%. Scores above 1 can occur from sampling.</p>
</section>
<section><h2>Comparison across scenarios</h2>
<p>The fixed watchdog divides heard forwards by accepted packets and uses a 0.70 threshold.
The channel-only baseline adjusts the expected count by distance and uses all accepted windows.
All active methods use two-round confirmation, the same evidence minimum, and the same rerouting policy.
Static routing provides the delivery reference. The calm and busy cases block 15% and 50% of
monitor windows in expectation. The grayhole cases use the busy setting.</p>
{embeds['false_positives']}
{embeds['detection']}
{embeds['delivery']}
{table}
<p>Detection time is measured from run start. Its median uses runs with successful detection.
False positives use all honest relays as the denominator. PDR is the mean end-to-end
packet delivery ratio across seeds. Δ PDR compares each method with static routing
using the same seed, in percentage points. A dash means the metric is inapplicable or
there were no detected cases for the median.</p>
</section>
<section><h2>One run, from evidence to route change</h2>
<p>At the first round boundary in seed {seed}, R1 accepted {first['accepted']} packets.
The monitor excluded {first['tx_busy']} transmit-busy, {first['overlap']} overlapping,
and {first['receiver_fault']} receiver-fault windows. It heard {first['heard']} of
{first['expected_heard']:.1f} expected forwards across {first['observable']} observable windows.
The resulting trust score was {num(first['trust'], 3)}.</p>
{embeds['trust']}
{embeds['routes']}
</section>
<section><h2>How to interpret the results</h2>
<ul>
<li>When expected hearing is correctly modeled, a relay dropping 30% of accepted packets
should have trust near 0.70. That makes 0.60 conservative for this case. The 0.80
setting is a sensitivity check and needs calibration before use in a different network.</li>
<li>The fixed and channel-only methods include blocked windows in their evidence.
In busy conditions that lowers their scores even for a healthy relay. A higher detection
rate therefore needs to be read alongside false positives and delivery.</li>
<li>A confirmed suspect stays listed for the run. If every route for a source is listed,
the source keeps its planned routes. This can limit the delivery gain from an aggressive detector.</li>
<li>The clear-window success model is <code>0.98 × exp(−distance_m / 1600)</code>.
The simulator uses independent synthetic draws for modem observations, relay forwarding,
and delivery. It assumes accurate busy-window diagnostics, known relay receipt, and reliable
round-end reports. Deployment would need measured link probabilities, imperfect reports,
and a timing-aware acoustic channel model. A suspect score indicates anomalous forwarding.</li>
</ul>
</section>
<footer><p>Project method from <em>Underwater Wireless Sensor Networks</em>, sections II–V.
The reference UnetStack project describes comparable watchdog baselines.
The charts and tables above come from this Python simulation.
<a href="https://github.com/AppajiDheeraj/grayhole-sentinel">Grayhole Sentinel repository</a></p>
<p>Data files include <a href="summary.csv">summary.csv</a>, <a href="trials.csv">trials.csv</a>,
<a href="relay_rounds.csv">relay_rounds.csv</a>, <a href="delivery_by_round.csv">delivery_by_round.csv</a>,
<a href="routes_by_round.csv">routes_by_round.csv</a>, <a href="ranked_suspects.json">ranked_suspects.json</a>,
and <a href="settings.json">settings.json</a>.</p></footer>
</main></body></html>"""
    (out / "report.html").write_text(html, encoding="utf-8")
