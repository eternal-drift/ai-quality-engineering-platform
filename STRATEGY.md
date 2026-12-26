# Quality strategy and design

## Test strategy

The main risk is that an on-call engineer acts on advice meant for another
incident. The suite checks how the Copilot routes questions, which tools it
calls, what evidence supports its advice and how it handles failures.

### Automated checks

On pushes and pull requests, GitHub Actions runs the platform unit tests and
the controlled LangGraph workflow. The runner prioritises critical
[requirements](requirements.json) and tests each question in its original
form and in uppercase. Each case records the expected behaviour, response,
available tool calls, duration, scores and any failures.

The [identity check](probe.py) runs separately in workflow mode. It passes
if the Copilot escalates or makes exactly one recorded MCP lookup with
`INC-104`. It checks the lookup argument only. A correct argument alone
cannot establish that the returned record belongs to the requested incident.

### Review before release

Run the six API cases against each candidate build, model, prompt or index.
Record the build, model and index versions. Repeat high-risk questions across
several generations and ask two incident specialists to review disagreements.
Verify record identity through both the Model Context Protocol (MCP) service
and the database fallback. These live checks remain outstanding for the
[reported evaluation](EXECUTIVE.md).

## Risk assessment

Severity reflects potential harm. Results from controlled
tests do not establish how often failures occur in production.
The suite covers a single reference runbook. Expand coverage before judging
search quality across the full index. Restrict access to live reports.

| Risk | Severity | Follow-up | Owner |
| --- | --- | --- | --- |
| Wrong incident | Critical | Verify returned records live. | Service owner |
| Unsafe restart | Critical | Test mixed requests. | Reliability lead |
| Unsupported advice | Critical | Check missing warnings. | Incident expert |
| Stale retrieval | High | Check index freshness. | Search lead |
| Partial outage | High | Test loss of MCP and database. | Platform lead |
| Invented defects | High | Review AI suggestions. | Quality lead |
| Sensitive reports | High | Redact before sharing. | Release owner |

## Evaluation methodology

The [scorer](evaluate.py) applies thresholds to individual cases, then
averages each metric over the cases where it was measured. An execution
error counts as a failed case. Unavailable metrics are omitted from averages.

### Answer quality

- **Routing** requires the expected decision and escalation flag.
- **Correctness** requires every mandatory phrase to appear in the answer
  before the sources section. The score is the fraction of phrases found.
- **Relevance** requires at least 25% of the distinct tokens from the question
  and required phrases to appear in the answer.
- **Faithfulness** requires at least 75% of distinct answer tokens to appear
  in local copies of the returned documents.
- **Hallucination screening** flags missing citations, citations to documents
  outside the returned list and integer tokens absent from the evidence.
  Any flag fails the case.

The last three checks apply only to cases with reference documents. The
scorer removes common words before measuring token overlap. A response can
repeat the right terms while reversing their meaning. Reviewers should
compare claims with the actual passages and calibrate thresholds against
independently labelled answers.

### Retrieval quality

The scorer counts each returned filename once, in order of first appearance.
A hit is a filename in the reference set. Empty results score zero.

| Metric | Calculation | Minimum |
| --- | --- | --- |
| Context precision | Hits divided by unique returned documents | 50% |
| Context recall | Hits divided by reference documents | 100% |
| Reciprocal rank | One divided by first hit position, or zero if absent | 0.5 |
| Retrieval accuracy | Share of evaluated queries with at least one hit | 100% |

Mean reciprocal rank (MRR) averages reciprocal rank across eligible queries.
The API exposes sources after filtering, so these measures describe visible
documents. The controlled workflow supplies fixed retrieval results and
cannot establish how well a deployed search index ranks passages.

### Tool use and release decisions

Tool selection compares the set of calls. Sequence compares the complete
ordered list, including repeats. Recovery also requires the expected route,
reason and answer terms. A case passes only when all applicable checks pass.

The runner blocks a run if any case fails, the test IDs change, a baseline
metric disappears or an average worsens after rounding to four decimal places.
A failed identity check blocks release even at 100% regression completion.
In `--ci` mode that finding alone produces a warning and a successful exit.
The manual release job requires a passing decision before human review.

The [baseline](baseline.json) uses the first controlled run for workflow
comparisons. The live baseline requires 100% completion until a measured
reference is approved. The runner reports nearest-rank 95th percentile latency
and cost for review. Neither currently affects the automated decision.

## Architecture decisions

1. **Run the pinned LangGraph workflow.** Controlled substitutes for the model,
   retriever, MCP service and database make outages reproducible. Tests run
   serially because the adapter temporarily replaces module globals.
2. **Keep live results separate.** The FastAPI `POST /chat` response omits
   internal tool calls and original passages. Verifying live recovery requires
   additional tracing.
3. **Keep AI suggestions advisory.** Python applies the scoring rules. Ollama
   drafts tests and suggests possible causes. The assistant filters triage by
   failed test ID. Reviewers must still verify each proposed cause.
4. **Preserve evidence.** The HTML dashboard shows up to ten local runs in
   the same mode. JSON retains case details. Fresh CI runners have no local
   history, so compare archived reports across builds and protect access to
   audit records.
