# Executive quality report · 26 December 2026

**Release recommendation — Hold.** When asked about `INC-104`, the Copilot
showed an unrelated open incident with a confidence score of 1.0. An on-call
engineer could investigate the wrong service and delay recovery. We reproduced
this behaviour in a controlled test. Production impact remains unknown.

## What the tests showed

| Check | Result |
| --- | --- |
| Regression suite | 14 of 14 passed across seven requirements |
| Fault handling | 8 of those 14 cases covered four failure modes. All passed. |
| Incident identity | The separate identity check blocked the release. |
| Workflow latency | 95th percentile of 5.98 ms across 14 cases |
| Inference cost | $0 for the controlled workflow using a model stub |
| Live service | No service was listening locally on port 8000. |

Each requirement ran twice, once with the original question and once in
uppercase. The fault cases covered an incident lookup outage, insufficient
evidence, an invented citation and a model timeout. The latency figure excludes
network calls, database access and model inference. Live answer quality,
latency and cost remain unmeasured.

## Why the regression suite missed the problem

The original suite checked whether the Copilot could list open incidents.
It never asked for a specific record. The [additional check][probe] asked
“Is INC-104 still open?” The [workflow][workflow] recognised the identifier
but passed `null` to the lookup tool. The test supplied an unrelated record,
and the Copilot presented it without warning.

All three saved runs used the same application revision. The release decision
changed on the third run because we added the identity check.

## Conditions for release

1. **Service owner** — Resolve incident references to the correct record or
   escalate for manual verification. Preserve general open-incident searches.
2. **Quality engineering lead** — Verify open, closed, missing and unrelated
   records through both the primary lookup and database fallback. Require zero
   wrong-record responses and rerun the identity check.
3. **Site reliability engineers and incident specialists** — Test the deployed
   candidate, compare answers with source passages and measure latency and cost
   against agreed budgets.
4. **Release owner** — Record the build, evidence, residual risks and reviewer
   in the release ticket. Require passing checks and human approval. If the
   issue recurs after rollout, disable specific incident lookups and direct
   users to manual verification.

See the [full evaluation record][run], [dashboard](evidence/index.html) and
[test strategy](STRATEGY.md).

[probe]: evidence/identity.json
[workflow]: https://github.com/eternal-drift/production-incident-copilot/blob/e19eedcfac700e1cf73aeef7731604cd0c8a56d5/app/graph/workflow.py
[run]: evidence/2026-12-26T05-08-25.383762+00-00.json
