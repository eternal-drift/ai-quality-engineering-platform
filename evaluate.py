import argparse
import asyncio
import json
import math
import re
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import adapter
from report import publish
from probe import probe

LIMITS = dict(correctness=1, relevance=.25, faithfulness=.75, hallucination=0,
              precision=.5, recall=1, mrr=.5, retrieval_accuracy=1,
              selection=1, sequence=1, recovery=1, routing=1, completion=1)
RCA = {
    "routing": "Compare router decision and escalation flag with policy.",
    "selection": "Inspect tool dispatch and unexpected calls.",
    "sequence": "Inspect retry order and duplicate calls.",
    "recovery": "Check fallback path and escalation reason.",
    "retrieval": "Compare index coverage and ranking with the gold runbook.",
    "grounding": "Verify claims and citations against returned documents.",
    "answer": "Review missing concepts and response relevance.",
    "execution": "Inspect service availability, authentication and response schema.",
}


def plan(live):
    requirements = json.loads(Path("requirements.json").read_text())
    for item in sorted(requirements, key=lambda r: r["risk"] != "critical"):
        if live and item.get("fault"):
            continue
        for variant, question in [("base", item["question"]), ("case", item["question"].upper())]:
            yield dict(item, test=item["id"] + "-" + variant, question=question)


def words(s):
    return set(re.findall(r"[a-z0-9]+", s.lower())) - set("the a an to i what when should first do how via".split())


def score(c, result, calls):
    answer = result["answer"].lower()
    body = answer.split("sources:")[0]
    route = result["decision"] == c["decision"] and result["escalate"] is (c["decision"] == "ESCALATE")
    m = dict(routing=int(route), correctness=sum(t.lower() in body for t in c["terms"]) / len(c["terms"]))
    if calls is not None:
        m.update(selection=int(set(calls) == set(c["tools"])), sequence=int(calls == c["tools"]))
        if c.get("fault"):
            m["recovery"] = int(route and calls == c["tools"] and result.get("escalate_reason") == c.get("reason")
                                and m["correctness"] == 1)
    if "gold" in c:
        docs = list(dict.fromkeys(s["document"] for s in result["sources"]))
        gold = set(c["gold"])
        hits = [i for i, doc in enumerate(docs, 1) if doc in gold]
        corpus = {p.name: p for p in adapter.BOOKS.glob("*.md")}
        evidence = words(" ".join(corpus[d].read_text() for d in docs if d in corpus))
        tokens = words(body)
        cites = {d.strip().split("/")[0].strip() for line in re.findall(r"sources:\s*\[([^\]]+)\]", answer)
                 for d in line.split(",")}
        relevant = words(c["question"] + " " + " ".join(c["terms"]))
        m.update(precision=len(hits)/max(len(docs), 1), recall=len(hits)/len(gold),
                 mrr=1/hits[0] if hits else 0, retrieval_accuracy=int(bool(hits)),
                 faithfulness=len(tokens & evidence)/max(len(tokens), 1),
                 relevance=len(tokens & relevant)/max(len(relevant), 1),
                 hallucination=int(not cites or not cites <= set(docs) or unsupported_number(tokens, evidence)))
    failures = [k for k, v in m.items() if (v > LIMITS[k] if k == "hallucination" else v < LIMITS[k])]
    m["completion"] = int(not failures)
    category = next((k for k in failures if k in RCA), None)
    if failures and not category:
        category = ("retrieval" if set(failures) & {"precision","recall","mrr","retrieval_accuracy"}
                    else "grounding" if set(failures) & {"faithfulness","hallucination"} else "answer")
    return m, failures, category


def unsupported_number(tokens, evidence):
    return any(t.isdigit() for t in tokens - evidence)


def compare(metrics, baseline):
    return [k for k, v in baseline.items() if k not in metrics or
            (metrics[k] > v if k == "hallucination" else metrics[k] < v)]


def exit_code(report, ci=False):
    if ci and report["mode"] == "graph" and report["gate"] == "BLOCK":
        if (report["defects"] == {"incident identity": 1}
                and report["identity"]["status"] == "BLOCK"
                and report["passed"] == len(report["rows"]) and not report["regressions"]):
            print("::warning::Regression suite passed. Incident identity failed. Release blocked.")
            return 0
    return int(report["gate"] != "PASS")


async def main(args):
    mode = "live" if args.url else "graph"
    build = None if args.url else adapter.workflow()
    rows = []
    for case in plan(args.url):
        calls = None if args.url else []
        start = time.perf_counter()
        result = {}
        try:
            result = (adapter.chat(args.url, case["question"]) if args.url
                      else await adapter.exercise(build, case, calls))
            metrics, failures, category = score(case, result, calls)
        except Exception as exc:
            metrics, failures, category = {"completion": 0}, [type(exc).__name__], "execution"
        rows.append(dict(case=case, calls=calls, observed=result, metrics=metrics, failures=failures,
                         category=category, investigation=RCA.get(category), ms=round(1000*(time.perf_counter()-start), 2)))
    if not rows or len({r["case"]["test"] for r in rows}) != len(rows):
        raise ValueError("Missing or duplicate tests")
    averages = {k: round(sum(vals)/len(vals), 4) for k in LIMITS
                if (vals := [r["metrics"][k] for r in rows if k in r["metrics"]])}
    baseline = json.loads(Path("baseline.json").read_text())[mode]
    regressions = compare(averages, baseline["metrics"])
    if sorted(r["case"]["test"] for r in rows) != sorted(baseline["tests"]):
        regressions.append("coverage changed")
    defects = Counter(r["category"] for r in rows if r["category"])
    report = dict(mode=mode, timestamp=datetime.now(timezone.utc).isoformat(), revision=adapter.revision(),
                  target=args.target if args.url else "isolated", metrics=averages, thresholds=LIMITS,
                  baseline=baseline, regressions=regressions, defects=dict(defects), rows=rows,
                  passed=len(rows)-sum(defects.values()), p95=sorted(r["ms"] for r in rows)[math.ceil(.95*len(rows))-1],
                  cost_usd=args.cost if args.url else 0, gate="BLOCK" if defects or regressions else "PASS")
    if not args.url:
        report["identity"] = await probe()
        if report["identity"]["status"] == "BLOCK":
            report["defects"]["incident identity"] = 1
            report["gate"] = "BLOCK"
    publish(report)
    return exit_code(report, args.ci)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--ci", action="store_true", help="Report the identity hold separately from regression failures")
    mode.add_argument("--url")
    parser.add_argument("--target", help="Deployment/model revision")
    parser.add_argument("--cost", type=float, help="Measured total inference spend in USD")
    args = parser.parse_args()
    if args.url and not args.target:
        parser.error("--target required for live evaluation")
    raise SystemExit(asyncio.run(main(args)))
