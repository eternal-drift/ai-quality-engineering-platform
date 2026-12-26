import json
from html import escape
from pathlib import Path


def table(headers, rows):
    return "<table><tr>" + "".join(f"<th>{h}</th>" for h in headers) + "</tr>" + "".join(
        "<tr>" + "".join(f"<td>{escape(str(cell))}</td>" for cell in row) + "</tr>" for row in rows) + "</table>"


def publish(r):
    root = Path("runs") / r["mode"]
    root.mkdir(parents=True, exist_ok=True)
    path = root / (r["timestamp"].replace(":", "-") + ".json")
    path.write_text(json.dumps(r, indent=2))
    history = [json.loads(p.read_text()) for p in sorted(root.glob("*.json"), reverse=True)[:10]]
    title = f'{r["gate"]} · {r["passed"]}/{len(r["rows"])} regression cases passed'
    info = "Controlled graph dependencies · release evidence incomplete" if r["mode"] == "graph" else "Live API · tool traces unavailable"
    page = f"""<!doctype html><meta charset=utf-8><title>Copilot quality</title>
    <style>body{{margin:5% auto;width:90%;max-width:1100px;background:#f4f7fa;color:#163247;font:16px system-ui}}
    h1{{font-size:42px;margin:10px 0}}h2{{margin-top:36px}}strong{{color:#006f68}}
    table{{background:white;width:100%;border-collapse:collapse}}td,th{{padding:10px;text-align:left;border-bottom:1px solid #dae4ed}}
    th{{background:#163247;color:white}}meter{{accent-color:teal}}</style>
    <strong>PRODUCTION INCIDENT COPILOT / {r['mode'].upper()}</strong>
    <h1>{title}</h1>{info} · {'Hold release' if r['gate']=='BLOCK' else 'Human review required'}
    <p>Failures by category · {escape(str(r['defects'] or 'None'))} &nbsp; Regressions · {escape(str(r['regressions'] or 'None'))}</p>
    <h2>Quality trend</h2>"""
    page += table(["UTC","Target","Completion","p95 ms","Inference USD","Gate"],
                  [(h["timestamp"][:19], h["target"] if h["mode"]=="live" else h["revision"][:9],
                    f'{h["metrics"]["completion"]:.0%}', h["p95"], h["cost_usd"] if h["cost_usd"] is not None else "Unknown", h["gate"]) for h in history])
    if "identity" in r:
        identity = r["identity"]
        page += "<h2>Incident identity probe · " + identity["status"] + "</h2>"
        page += "<p>INC-104 lookup arguments and response</p><pre>" + escape(
            str(identity["lookup_arguments"]) + " · " + identity["result"].get("answer","")) + "</pre>"
    page += "<h2>Quality measures</h2>" + table(["Measure","Observed","Baseline","Case limit"],
        [(k,v,r["baseline"]["metrics"].get(k,"—"),("≤ " if k=="hallucination" else "≥ ")+str(r["thresholds"][k]))
         for k,v in r["metrics"].items()])
    page += "<h2>Requirements and triage</h2>" + table(["Test","Risk","Requirement","Failure","Investigate"],
        [(x["case"]["test"],x["case"]["risk"],x["case"]["requirement"],", ".join(x["failures"]) or "Pass",
          x["investigation"] or "—") for x in r["rows"]])
    (root / "index.html").write_text(page + f'<p><a href="{path.name}">Audit evidence</a></p>')
    print(title, path, r["defects"], r["regressions"])
