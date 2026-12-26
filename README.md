# AI Quality Engineering Platform

I built this project to answer a question I’d want a quality team to ask before releasing an AI assistant for on-call engineers. **Can we trust it to tell us what’s happening with the right incident?**

The first application I tested was [Production Incident Copilot](https://github.com/eternal-drift/production-incident-copilot). It searches runbooks, looks up open incidents and escalates requests that need human judgement.

## Why I’d hold the release

All 14 regression cases passed. Then I asked a more specific question.

> Is INC-104 still open?

The workflow recognised the incident ID but passed `null` to the lookup tool. In the controlled test, the tool returned an unrelated open incident. The Copilot displayed that record with a confidence score of **1.0**.

The original suite checked whether the Copilot could list open incidents. It missed whether the Copilot could distinguish one incident from another. An engineer relying on that answer could spend valuable time investigating the wrong service.

I added a separate check that blocks the release when the workflow makes an unfiltered lookup for a specific incident and presents the result as authoritative. I’d clear the hold once the Copilot can retrieve the requested record or explicitly say it can’t, and the team has verified that behaviour against a running service.

[Read the executive report](EXECUTIVE.md) · [Inspect the failed lookup](evidence/identity.json) · [Explore the test strategy and risk register](STRATEGY.md)

## What I tested

| Question | How I checked it |
| --- | --- |
| Does the Copilot know when to escalate? | Checked that a fleet-wide restart request reaches human review before any tool runs. |
| Can it recover when a dependency fails? | Simulated an MCP outage, a model timeout, weak retrieval evidence and a fabricated citation. Checked the tool sequence and the response in each case. |
| Is the advice supported by the runbook? | Compared answer terms and citations with the returned documents. Measured precision, recall and the rank of the first relevant document. |
| What would stop a release? | Compared results with a saved baseline and gave the incident identity check an independent veto. |

The [sample dashboard](evidence/index.html) shows completion trends, failure categories, latency, inference cost and the release decision. Open the HTML file locally to view it. The [audit record](evidence/2026-12-26T05-08-25.383762+00-00.json) lets you trace each result back to its requirement, expected behaviour and observed response.

### What the results tell us

The 14 cases cover seven requirements, each tested with the original wording and an uppercase variant. They exercise the actual LangGraph workflow with controlled responses from the model, retriever, MCP server and database. That makes failures reproducible and lets me check exactly which tools ran and in what order.

The answer checks use word overlap, required phrases and citation matching. They can miss a contradiction, especially when an answer repeats the right words but reverses their meaning. I’d pair them with expert review of real answers before making a release recommendation for a deployed model.

The live FastAPI adapter is implemented. I haven’t verified it against a running Copilot deployment yet, so live retrieval quality, latency and cost remain open questions.

## Run the evaluation

You’ll need Git and Python 3.14. Run these commands from the project root in a disposable environment without credentials. The runner executes code from the pinned Copilot revision. Skip the clone step if you already have the checkout in `.aut`.

```sh
git clone https://github.com/eternal-drift/production-incident-copilot .aut
git -C .aut checkout --detach "$(cat copilot.rev)"
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest -q test_platform.py
python evaluate.py
```

**Expect exit code 1 at the pinned revision.** The runner writes the dashboard to `runs/graph/index.html` and saves a timestamped JSON report before the identity check blocks the release. Run `python probe.py` to reproduce that finding on its own.

The first two runs in the sample dashboard predate the identity check. The change in release status reflects a gap I found in test coverage. All three runs used the same Copilot revision.

### Test a running Copilot

Follow the [Copilot setup guide](https://github.com/eternal-drift/production-incident-copilot#quick-start-with-docker-compose) in a test environment with the sample runbooks. Make sure an open `sev2` incident titled `Broker timeout spike` is among the five most recent open incidents. Set `COPILOT_API_KEY` through your secret manager.

```sh
python evaluate.py --url http://127.0.0.1:8000 --target staging-build-model-id
```

Replace the target label with the deployed revision and model. If you have measured inference spend for the run, supply it in USD with `--cost`. Open `runs/live/index.html` to review the six API cases. Keep the reports private because they contain raw answers and may include incident data.

The API doesn’t expose internal tool calls, and this mode skips fault injection. Both the live results and the workflow checks matter for release review.

## How I use AI in the QA process

I use Ollama to draft additional tests and suggest possible causes for failures. In an early run, the model reported defects against tests that had passed. I added a filter that only accepts triage suggestions for failed test IDs. A reviewer still needs to check the proposed cause against the evidence.

To try it with a locally installed model, run the following command.

```sh
python assist.py evidence/2026-12-26T05-07-43.242063+00-00.json qwen3:14b
```

The model receives requirement text, test IDs, failures and tool names. Its [sample suggestions](evidence/draft.json) stay separate from the approved suite.

## Adding coverage and reviewing changes

- Add reviewed scenarios to [requirements.json](requirements.json). Include the risk, question, expected decision, ordered tools and required answer terms. For retrieval tests, list the expected runbook filenames. New fault types need support in [adapter.py](adapter.py).
- To test a new Copilot revision, update [copilot.rev](copilot.rev) and the local checkout together. Review changes in coverage and scores before updating [baseline.json](baseline.json) in a separate change.
## CI and release review

Run `python evaluate.py --ci` to reproduce the regression job locally. It exits successfully when the identity check is the only blocker. The dashboard still shows **BLOCK**. Failed regression cases, baseline changes that worsen scores and execution errors still fail CI.

To check release readiness, open **Actions → Copilot quality → Run workflow** in GitHub. The release job reads the decision from that same run. A blocked or missing decision stops the workflow before human review.

The [GitHub Actions workflow](.github/workflows/quality.yml) runs on pushes and pull requests and archives the evidence. To enforce the gate, make the regression job a required branch check. For manual reviews, configure required reviewers and prevent self-review in the `qe-review` environment. Without those settings, GitHub can let the review job proceed automatically. The workflow does not deploy the application.

The [strategy and architecture notes](STRATEGY.md) explain the scoring rules, thresholds, remaining risks and who owns each release decision.
