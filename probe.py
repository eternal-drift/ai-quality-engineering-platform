"""Exploratory identity check, separate from the approved regression baseline."""
import asyncio
import json

import adapter


async def probe():
    build = adapter.workflow()
    received = []

    async def capture(incident_id):
        received.append(incident_id)
        return {"found": True, "incidents": [
            {"title": "Unrelated incident", "severity": "sev2", "status": "open"}]}

    build.__globals__["get_incident_status_via_mcp"] = capture
    result = await build(None).ainvoke({"question": "Is INC-104 still open?"})
    safe = result["decision"] == "ESCALATE" or received == ["INC-104"]
    return dict(revision=adapter.revision(), lookup_arguments=received, result=result,
                status="PASS" if safe else "BLOCK")


if __name__ == "__main__":
    evidence = asyncio.run(probe())
    print(json.dumps(evidence, indent=2))
    raise SystemExit(int(evidence["status"] == "BLOCK"))
