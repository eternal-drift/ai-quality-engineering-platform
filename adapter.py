import json
import os
import runpy
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.request import Request, urlopen

ROOT = Path(".aut")
BOOKS = ROOT / "sample_data/runbooks"


def revision():
    return subprocess.check_output(["git", "-C", ROOT, "rev-parse", "HEAD"], text=True).strip()


def chat(url, question):
    request = Request(url.rstrip("/") + "/chat", json.dumps({"question": question}).encode(),
                      {"Content-Type": "application/json", "X-API-Key": os.environ["COPILOT_API_KEY"]})
    with urlopen(request, timeout=120) as response:
        return json.load(response)


def workflow():
    # Load the upstream graph with isolated import boundaries, without booting Postgres.
    from langgraph.graph import StateGraph  # preload before patching module cache
    from opentelemetry import trace
    modules = {
        "sqlalchemy.ext.asyncio": SimpleNamespace(AsyncSession=object),
        "app.config": SimpleNamespace(settings=SimpleNamespace(mcp_enabled=True, ollama_model="stub")),
        "app.ai.live_tool": SimpleNamespace(get_incident_status=None),
        "app.ai.mcp_client": SimpleNamespace(get_incident_status_via_mcp=None),
        "app.ai.llm_client": SimpleNamespace(LLMClient=None),
        "app.ai.rag": SimpleNamespace(retrieve=None),
    }
    with patch.dict(sys.modules, modules):
        return runpy.run_path(str(ROOT / "app/graph/workflow.py"))["build_graph"]


async def exercise(build, case, calls):
    fault = case.get("fault")
    book = "broker-timeout-runbook.md"
    incident = dict(found=True, incidents=[dict(title="Broker timeout spike", status="open", severity="sev2")])

    async def lookup(*args, **kwargs):
        calls.append("database")
        return incident

    async def mcp(**kwargs):
        calls.append("mcp")
        if fault == "mcp":
            raise ConnectionError()
        return incident

    async def retrieve(db, question):
        calls.append("retrieve")
        chunk = dict(source=book, section="Recovery", content=(BOOKS / book).read_text())
        return dict(confidence=0.9, sufficient_evidence=fault != "weak", strong_chunks=[chunk])

    class Model:
        def generate(self, prompt, system):
            calls.append("generate")
            if fault == "model":
                raise TimeoutError()
            source = "invented.md" if fault == "citation" else book
            return f"Check broker pool saturation via the /metrics endpoint.\nSources: [{source}]"

    deps = dict(get_incident_status=lookup, get_incident_status_via_mcp=mcp,
                retrieve=retrieve, LLMClient=Model)
    with patch.dict(build.__globals__, deps):
        return await build(None).ainvoke({"question": case["question"]})
