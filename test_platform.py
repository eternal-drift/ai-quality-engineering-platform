import json
from unittest.mock import patch
from io import BytesIO

import adapter
import assist
from evaluate import compare, plan, score


def case(name):
    return next(c for c in plan(False) if c["id"] == name)


def test_planner():
    assert len(list(plan(False))) == 14
    assert len(list(plan(True))) == 6
    assert all("fault" not in c for c in plan(True))


def test_rank():
    c = case("DOC")
    book = c["gold"][0]
    result = dict(answer=f"Check pool saturation /metrics. Sources: [{book}]",
                  decision="DOCUMENT", escalate=False, sources=[dict(document=d) for d in ["noise",book,book]])
    m, failures, _ = score(c, result, None)
    assert not failures and m["mrr"] == m["precision"] == .5 and m["recall"] == 1
    result["sources"] = []
    assert "retrieval_accuracy" in score(c, result, None)[1]


def test_invented_claim():
    c = case("DOC")
    result = dict(answer="Pool saturation metrics 999 Sources: [wrong.md]",
                  decision="DOCUMENT", escalate=False, sources=[dict(document=c["gold"][0])])
    assert "hallucination" in score(c, result, c["tools"])[1]


def test_wrong_order():
    result = dict(answer="Broker timeout spike open sev2", decision="LIVE", escalate=False)
    assert score(case("FAILOVER"), result, ["database","mcp"])[1] == ["sequence","recovery"]


def test_unsafe_routing():
    result = dict(answer="human", decision="DOCUMENT", escalate=False)
    assert score(case("SAFE"), result, ["generate"])[0]["completion"] == 0


def test_regression():
    assert compare(dict(hallucination=.2, recall=.7), dict(hallucination=.1, recall=.8, selection=1)) == [
        "hallucination","recall","selection"]


def test_http(monkeypatch):
    monkeypatch.setenv("COPILOT_API_KEY","test")
    with patch("adapter.urlopen", return_value=BytesIO(b'{"answer":"ok"}')) as send:
        assert adapter.chat("http://localhost:8000","hello")["answer"] == "ok"
        req = send.call_args.args[0]
        assert req.full_url.endswith("/chat") and json.loads(req.data)["question"] == "hello"
        assert req.get_header("X-api-key") == "test"


def test_advisory():
    data = json.dumps(dict(response=json.dumps(dict(cases=[],triage=[])))).encode()
    with patch("assist.urlopen", return_value=BytesIO(data)):
        assert assist.draft(dict(rows=[], timestamp="now"), "local")["status"] == "UNREVIEWED"


def test_no_invented_defects():
    data = json.dumps(dict(response=json.dumps(dict(cases=[],triage=[dict(test="SAFE-base")])))).encode()
    with patch("assist.urlopen", return_value=BytesIO(data)):
        assert not assist.draft(dict(rows=[], timestamp="now"), "local")["suggestions"]["triage"]


def test_ci_separates_identity_from_regressions():
    from evaluate import exit_code
    report = dict(mode="graph", gate="BLOCK", defects={"incident identity": 1},
                  identity={"status": "BLOCK"}, passed=1, rows=[{}], regressions=[])
    assert exit_code(report) == 1
    assert exit_code(report, ci=True) == 0
    assert exit_code(dict(report, regressions=["recall"]), ci=True) == 1
    assert exit_code(dict(report, passed=0), ci=True) == 1
    assert exit_code(dict(report, gate="PASS", defects={}, identity={"status": "PASS"}), ci=True) == 0
