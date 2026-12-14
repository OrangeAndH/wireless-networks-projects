"""Create the offline results report and reusable SVG figures."""

from html import escape


def topology(layers):
    positions = {"Source": (80, 174), "Sink": (820, 174)}
    for index, pair in enumerate(layers):
        positions.update({relay: (227 + 149 * index, 100 + 144 * lane)
                          for lane, relay in enumerate(pair)})
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 330" '
        'role="img" aria-label="Ten-node network and local monitoring directions" '
        'font-family="Arial, sans-serif">',
        '<title>Ten-node network and local monitoring directions</title>',
        '<rect width="900" height="330" fill="#fff"/>',
        '<defs><marker id="mon" viewBox="0 0 10 10" refX="9" refY="5" '
        'markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L10,5 L0,10z" '
        'fill="#b44d32"/></marker></defs>',
        '<text x="24" y="34" fill="#133048" font-size="23" font-weight="bold">'
        'Data moves right. Upstream nodes listen for their next relay.</text>',
    ]
    for origins, destinations in zip((("Source",), *layers), (*layers, ("Sink",))):
        for origin in origins:
            x1, y1 = positions[origin]
            for destination in destinations:
                x2, y2 = positions[destination]
                main = origin in {"Source", "R1", "R3", "R5", "R7"} and destination in {
                    "R1", "R3", "R5", "R7", "Sink"}
                color, width = ("#087c83", 4) if main else ("#b6cdd8", 1.5)
                parts.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" '
                             f'stroke="{color}" stroke-width="{width}"/>')
    for node, (x, y) in positions.items():
        target = node == "R3"
        fill, stroke = ("#fff2ec", "#b44d32") if target else ("#f1f8fa", "#276078")
        parts.append(f'<rect x="{x - 42}" y="{y - 19}" width="84" height="38" rx="8" '
                     f'fill="{fill}" stroke="{stroke}" stroke-width="2"/>')
        parts.append(f'<text x="{x}" y="{y + 5}" font-size="15" font-weight="bold" '
                     f'fill="#133048" text-anchor="middle">{node}</text>')
    for origin, destination in zip(("R3", "R5", "R7"), ("R1", "R3", "R5")):
        x1, y1 = positions[origin]
        x2, y2 = positions[destination]
        parts.append(f'<path d="M {x1 - 22} {y1 - 22} Q {(x1 + x2) / 2} {y1 - 58} '
                     f'{x2 + 22} {y2 - 22}" fill="none" stroke="#b44d32" stroke-width="2" '
                     'stroke-dasharray="5 4" marker-end="url(#mon)"/>')
    parts.extend([
        '<text x="24" y="294" fill="#133048" font-size="14">'
        'Teal links show the preferred data path. Pale links show alternate hops.</text>',
        '<text x="24" y="316" fill="#b44d32" font-size="14">'
        'Dashed arrows show selected forwards overheard by their upstream senders.</text>',
        '</svg>',
    ])
    return "\n".join(parts)


def delivery_chart(summary, scenarios):
    styles = (("static", "Static", "#7890a0"), ("proposed", "Proposed 0.60", "#087c83"),
              ("sensitivity", "Proposed 0.80", "#1758a0"))
    lookup = {(row["scenario"], row["method"]): row["mean_pdr_pct"] for row in summary}
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 415" role="img" '
        'aria-label="Mean packet delivery under three grayhole scenarios" font-family="Arial,sans-serif">',
        '<title>Mean packet delivery under three grayhole scenarios</title>',
        '<rect width="900" height="415" fill="#fff"/>',
        '<text x="24" y="36" fill="#133048" font-size="23" font-weight="bold">'
        'Packet delivery to the surface sink</text>',
    ]
    for tick in (0, 25, 50, 75, 100):
        x = 300 + tick * 5.3
        parts.append(f'<path d="M{x} 73V359" stroke="#dce9ee"/>')
        parts.append(f'<text x="{x}" y="380" text-anchor="middle" font-size="13" '
                     f'fill="#486378">{tick}%</text>')
    for index, scenario in enumerate(scenarios):
        y = 98 + 94 * index
        caption = scenario.replace("Busy, ", "")
        parts.append(f'<text x="24" y="{y + 10}" fill="#133048" '
                     f'font-size="13" font-weight="bold">{escape(caption)}</text>')
        for offset, (method, label, color) in enumerate(styles):
            value = lookup[scenario, method]
            yy = y + offset * 21
            parts.append(f'<rect x="300" y="{yy - 10}" width="{5.3 * value:.2f}" height="15" '
                         f'fill="{color}" rx="3"/>')
            parts.append(f'<text x="{307 + 5.3 * value:.2f}" y="{yy + 3}" '
                         f'fill="#133048" font-size="12">{value:.2f}%</text>')
    for index, (_, label, color) in enumerate(styles):
        x = 280 + index * 161
        parts.append(f'<rect x="{x}" y="394" width="14" height="14" fill="{color}" rx="3"/>')
        parts.append(f'<text x="{x + 21}" y="406" fill="#133048" font-size="13">{label}</text>')
    return "\n".join([*parts, "</svg>"])


STYLE = """
:root{color:#133048;background:#ebf4f7;font:16px/1.55 system-ui,sans-serif}
main{max-width:1000px;margin:auto;padding:38px 22px 55px}
header{border-bottom:3px solid #087c83;padding-bottom:14px}
h1{font-size:clamp(1.8rem,5vw,3.2rem);line-height:1.06;letter-spacing:-.03em;margin:0}
h2{margin-top:28px;line-height:1.2}
figure{background:white;margin:0 0 12px;border-radius:12px;overflow:hidden;border:1px solid #d4e5ed}
figure svg{display:block;width:100%;height:auto}
figcaption{padding:10px 16px;border-top:1px solid #d4e5ed}
.table{overflow:auto;border:1px solid #d4e5ed;border-radius:10px}
table{border-collapse:collapse;width:100%;background:white;font-size:.87rem}
th,td{padding:8px 10px;text-align:left;border-bottom:1px solid #d4e5ed}
th{background:#dbeaf0}
tr:nth-child(even) td{background:#f5fafb}
a{color:#1758a0}
"""


def write_report(output, settings, summary, reports, trust):
    cases = settings["scenarios"]
    methods = {method["name"]: method["label"] for method in settings["methods"]}
    silent = cases[-1]["name"]
    honest_silent = cases[-2]["name"]
    display = {(row["scenario"], row["method"]): row for row in summary}
    silent_attacked = display[silent, "proposed"]
    silent_honest = display[honest_silent, "proposed"]
    attempts = [row for row in reports if row["scenario"] == silent and row["method"] == "proposed"]
    absent = sum(not row["report_arrived"] for row in attempts if row["monitor"] == "R3")
    example = next((row for row in trust if row["scenario"] == silent and row["method"] == "proposed"
                    and row["relay"] == "R3" and row["confirmed_this_round"]), None)
    seed = settings["seed"]
    detail = (f"In seed {seed}, the sink confirmed R3 at minute {example['minute']} from reports "
              f"by {escape(example['reporting_monitors'].replace(',', ', '))}. "
              if example else f"In seed {seed}, R3 did not meet the two-round confirmation rule. ")
    detail += (f"The trace contains {absent} withheld R3-to-sink summaries about its downstream relay. "
               "The sink receives independent reports about R3 from the preceding layer.")
    network = topology(settings["layers"])
    delivery = delivery_chart(summary, (cases[2]["name"], cases[3]["name"], silent))
    figures = output / "figures"
    figures.mkdir(exist_ok=True)
    (figures / "topology.svg").write_text(network, encoding="utf-8")
    (figures / "delivery.svg").write_text(delivery, encoding="utf-8")
    rows = []
    for item in summary:
        found = "—" if item["detections"] is None else f'{item["detections"]}/{item["runs"]}'
        median_min = "—" if item["median_detection_min"] is None else f'{item["median_detection_min"]:g}'
        values = (item["scenario"], methods[item["method"]], found, median_min,
                  f'{item["false_alerts"]}/{item["honest_relay_instances"]}',
                  f'{item["mean_pdr_pct"]:.2f}%', f'{item["gain_over_static_pp"]:+.2f}')
        rows.append("<tr>" + "".join(f"<td>{escape(value)}</td>" for value in values) + "</tr>")
    title = "Improved Underwater Grayhole Simulation"
    duration = settings["rounds"] * settings["round_minutes"]
    html = f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><style>{STYLE}</style>
<main><header><h1>{title}</h1>
<p>Hop-by-hop monitoring across eight relays, one source, and one surface sink.
{settings['runs']} seeds per scenario · {duration} simulated minutes per run ·
{settings['packets_per_round']} packets per round</p></header>
<h2>Who monitors whom?</h2>
<figure>{network}<figcaption>After the next relay accepts a packet, the upstream sender
listens for that relay's forward. For example, R1 listens to R3, and R3 listens to R5.
R7 and R8 forward directly to the sink.</figcaption></figure>
<p>Each sender reports heard forwards and observable windows for its next relay. The
sink combines the reports and calculates trust as heard forwards divided by expected
heard forwards. The proposed method excludes blocked windows and adjusts the expectation
for each monitor's link. A relay needs 20 eligible windows for a score. Two consecutive
scores below threshold add it to the suspect list. The next round can avoid a suspect
by using its alternate in the same layer.</p>
<h2>What happens when a relay stops reporting?</h2>
<p>With the 0.60 rule, when R3 was honest and sent no monitoring reports, the sink
raised {silent_honest['false_alerts']} false alerts across
{silent_honest['honest_relay_instances']} honest relay instances. When R3 silently
dropped 50% of packets, R3 was detected in {silent_attacked['detections']} of
{settings['runs']} runs. {detail}</p>
<h2>Measured results</h2>
<figure>{delivery}<figcaption>Each delivery bar uses all source packets as the
denominator. Both threshold settings share their random inputs with static routing.</figcaption></figure>
<div class="table"><table><thead><tr>
<th>Scenario</th><th>Method</th><th>R3 detected</th><th>Median minutes</th>
<th>False alerts / honest</th><th>Mean delivery</th><th>Gain (pp)</th>
</tr></thead><tbody>{''.join(rows)}</tbody></table></div>
<p>Median detection time uses detected runs. Gain is the percentage-point change
in delivery against static routing for the same scenario and seeds.</p>
<h2>Simulation assumptions</h2>
<p>The network uses fixed positions, synthetic distance-dependent acoustic loss,
and known first-hop receipt at every monitoring pair. End-of-round reports reach the sink
except for deliberately withheld reports in the designated scenarios. Report counts from
different upstream senders are combined only for the packets those senders handed off.
The topology includes alternate paths by construction. Real deployment would require
measured link probabilities, report delivery, and modem timing.</p>
<p><a href="summary.csv">Summary CSV</a> · <a href="trials.csv">All trials</a> ·
<a href="monitor_reports.csv">Monitor reports</a> · <a href="relay_rounds.csv">Trust by round</a> ·
<a href="routes_by_round.csv">Relay assignments</a> · <a href="ranked_suspects.json">Suspect rankings</a> ·
<a href="settings.json">Settings</a></p></main></html>"""
    (output / "report.html").write_text(html, encoding="utf-8")
