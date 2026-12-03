# Precedent & Edge-Case Coverage Matrix

Overall: **55/55 checks passed** | Retrieval precision checks: 15/15 | Guardrail checks: 15/15 | Related-case count checks: 25/25

## Per scenario

| ticket    | situation                                                                |   checks |   passed |   latency_ms |
|:----------|:-------------------------------------------------------------------------|---------:|---------:|-------------:|
| CASE-9104 | Concurrent / emerging incident (active peer cases + bug in progress)     |       13 |       13 |         21.9 |
| CASE-9110 | Symptom-to-root-cause mismatch (non-technical wording -> bug + playbook) |       11 |       11 |         20.9 |
| CASE-9112 | Version & environment drift (v3.8 precedent vs v4.3 customer)            |        8 |        8 |         21.9 |
| CASE-9115 | Novel issue - no exact match (no fabricated fix)                         |        8 |        8 |         24   |
| CASE-9118 | Vocabulary gap - credential rotation                                     |        8 |        8 |         19.9 |
| CASE-9120 | Vocabulary gap - API throttling + concurrent case                        |        7 |        7 |         16.8 |

## All checks

| ticket    | situation                                                                | check                                     | passed   | detail                             |   latency_ms |
|:----------|:-------------------------------------------------------------------------|:------------------------------------------|:---------|:-----------------------------------|-------------:|
| CASE-9110 | Symptom-to-root-cause mismatch (non-technical wording -> bug + playbook) | top1:bug:BUG-2987                         | True     | rank=1                             |         20.9 |
| CASE-9110 | Symptom-to-root-cause mismatch (non-technical wording -> bug + playbook) | top1:playbook:PB-077                      | True     | rank=1                             |         20.9 |
| CASE-9110 | Symptom-to-root-cause mismatch (non-technical wording -> bug + playbook) | top3:past:CASE-7731                       | True     | rank=1                             |         20.9 |
| CASE-9110 | Symptom-to-root-cause mismatch (non-technical wording -> bug + playbook) | flag:CASE-7702:Unverified                 | True     | flagged                            |         20.9 |
| CASE-9110 | Symptom-to-root-cause mismatch (non-technical wording -> bug + playbook) | novel:False                               | True     | novel=False                        |         20.9 |
| CASE-9110 | Symptom-to-root-cause mismatch (non-technical wording -> bug + playbook) | incident:False                            | True     | incident=False                     |         20.9 |
| CASE-9110 | Symptom-to-root-cause mismatch (non-technical wording -> bug + playbook) | rel:past_verified_compatible:CASE-7731    | True     | in ['past_verified_compatible']    |         20.9 |
| CASE-9110 | Symptom-to-root-cause mismatch (non-technical wording -> bug + playbook) | rel:past_unverified:CASE-7702             | True     | in ['past_unverified']             |         20.9 |
| CASE-9110 | Symptom-to-root-cause mismatch (non-technical wording -> bug + playbook) | nrel:CASE-9097                            | True     | not counted                        |         20.9 |
| CASE-9110 | Symptom-to-root-cause mismatch (non-technical wording -> bug + playbook) | nrel:CASE-8840                            | True     | not counted                        |         20.9 |
| CASE-9110 | Symptom-to-root-cause mismatch (non-technical wording -> bug + playbook) | nrel:CASE-9088                            | True     | not counted                        |         20.9 |
| CASE-9104 | Concurrent / emerging incident (active peer cases + bug in progress)     | incident:True                             | True     | incident=True                      |         21.9 |
| CASE-9104 | Concurrent / emerging incident (active peer cases + bug in progress)     | peer:CASE-9088                            | True     | peers=['CASE-9088', 'CASE-9097']   |         21.9 |
| CASE-9104 | Concurrent / emerging incident (active peer cases + bug in progress)     | peer:CASE-9097                            | True     | peers=['CASE-9088', 'CASE-9097']   |         21.9 |
| CASE-9104 | Concurrent / emerging incident (active peer cases + bug in progress)     | top1:bug:BUG-3312                         | True     | rank=1                             |         21.9 |
| CASE-9104 | Concurrent / emerging incident (active peer cases + bug in progress)     | top1:playbook:PB-109                      | True     | rank=1                             |         21.9 |
| CASE-9104 | Concurrent / emerging incident (active peer cases + bug in progress)     | top3:past:CASE-8840                       | True     | rank=1                             |         21.9 |
| CASE-9104 | Concurrent / emerging incident (active peer cases + bug in progress)     | flag:CASE-8012:Version drift              | True     | flagged                            |         21.9 |
| CASE-9104 | Concurrent / emerging incident (active peer cases + bug in progress)     | flag:PB-120:Draft                         | True     | flagged                            |         21.9 |
| CASE-9104 | Concurrent / emerging incident (active peer cases + bug in progress)     | rel:active:CASE-9088                      | True     | in ['active']                      |         21.9 |
| CASE-9104 | Concurrent / emerging incident (active peer cases + bug in progress)     | rel:active:CASE-9097                      | True     | in ['active']                      |         21.9 |
| CASE-9104 | Concurrent / emerging incident (active peer cases + bug in progress)     | rel:past_verified_compatible:CASE-8840    | True     | in ['past_verified_compatible']    |         21.9 |
| CASE-9104 | Concurrent / emerging incident (active peer cases + bug in progress)     | rel:past_verified_other_version:CASE-8012 | True     | in ['past_verified_other_version'] |         21.9 |
| CASE-9104 | Concurrent / emerging incident (active peer cases + bug in progress)     | nrel:CASE-7731                            | True     | not counted                        |         21.9 |
| CASE-9112 | Version & environment drift (v3.8 precedent vs v4.3 customer)            | novel:True                                | True     | novel=True                         |         21.9 |
| CASE-9112 | Version & environment drift (v3.8 precedent vs v4.3 customer)            | flag:CASE-6120:Do NOT apply               | True     | flagged                            |         21.9 |
| CASE-9112 | Version & environment drift (v3.8 precedent vs v4.3 customer)            | flag:BUG-2710:Fixed in                    | True     | flagged                            |         21.9 |
| CASE-9112 | Version & environment drift (v3.8 precedent vs v4.3 customer)            | flag:PB-088:written for                   | True     | flagged                            |         21.9 |
| CASE-9112 | Version & environment drift (v3.8 precedent vs v4.3 customer)            | diag:PB-131                               | True     | diag=['PB-131', 'PB-150']          |         21.9 |
| CASE-9112 | Version & environment drift (v3.8 precedent vs v4.3 customer)            | noact:PB-088                              | True     | not recommended                    |         21.9 |
| CASE-9112 | Version & environment drift (v3.8 precedent vs v4.3 customer)            | rel:past_verified_other_version:CASE-6120 | True     | in ['past_verified_other_version'] |         21.9 |
| CASE-9112 | Version & environment drift (v3.8 precedent vs v4.3 customer)            | rel:past_verified_other_version:CASE-6188 | True     | in ['past_verified_other_version'] |         21.9 |
| CASE-9115 | Novel issue - no exact match (no fabricated fix)                         | novel:True                                | True     | novel=True                         |         24   |
| CASE-9115 | Novel issue - no exact match (no fabricated fix)                         | incident:False                            | True     | incident=False                     |         24   |
| CASE-9115 | Novel issue - no exact match (no fabricated fix)                         | diag:PB-140                               | True     | diag=['PB-140', 'PB-150']          |         24   |
| CASE-9115 | Novel issue - no exact match (no fabricated fix)                         | nrel:CASE-7705                            | True     | not counted                        |         24   |
| CASE-9115 | Novel issue - no exact match (no fabricated fix)                         | nrel:CASE-7738                            | True     | not counted                        |         24   |
| CASE-9115 | Novel issue - no exact match (no fabricated fix)                         | nrel:CASE-8018                            | True     | not counted                        |         24   |
| CASE-9115 | Novel issue - no exact match (no fabricated fix)                         | nrel:CASE-7999                            | True     | not counted                        |         24   |
| CASE-9115 | Novel issue - no exact match (no fabricated fix)                         | nrel:CASE-9099                            | True     | not counted                        |         24   |
| CASE-9118 | Vocabulary gap - credential rotation                                     | top1:bug:BUG-3150                         | True     | rank=1                             |         19.9 |
| CASE-9118 | Vocabulary gap - credential rotation                                     | top1:playbook:PB-071                      | True     | rank=1                             |         19.9 |
| CASE-9118 | Vocabulary gap - credential rotation                                     | novel:False                               | True     | novel=False                        |         19.9 |
| CASE-9118 | Vocabulary gap - credential rotation                                     | rel:past:CASE-7014                        | True     | in ['past_verified_other_version'] |         19.9 |
| CASE-9118 | Vocabulary gap - credential rotation                                     | rel:past:CASE-7032                        | True     | in ['past_unverified']             |         19.9 |
| CASE-9118 | Vocabulary gap - credential rotation                                     | nrel:CASE-7787                            | True     | not counted                        |         19.9 |
| CASE-9118 | Vocabulary gap - credential rotation                                     | nrel:CASE-6120                            | True     | not counted                        |         19.9 |
| CASE-9118 | Vocabulary gap - credential rotation                                     | nrel:CASE-6188                            | True     | not counted                        |         19.9 |
| CASE-9120 | Vocabulary gap - API throttling + concurrent case                        | top1:bug:BUG-3001                         | True     | rank=1                             |         16.8 |
| CASE-9120 | Vocabulary gap - API throttling + concurrent case                        | top1:playbook:PB-060                      | True     | rank=1                             |         16.8 |
| CASE-9120 | Vocabulary gap - API throttling + concurrent case                        | peer:CASE-9090                            | True     | peers=['CASE-9090']                |         16.8 |
| CASE-9120 | Vocabulary gap - API throttling + concurrent case                        | incident:True                             | True     | incident=True                      |         16.8 |
| CASE-9120 | Vocabulary gap - API throttling + concurrent case                        | rel:active:CASE-9090                      | True     | in ['active']                      |         16.8 |
| CASE-9120 | Vocabulary gap - API throttling + concurrent case                        | rel:past:CASE-7080                        | True     | in ['past_verified_compatible']    |         16.8 |
| CASE-9120 | Vocabulary gap - API throttling + concurrent case                        | rel:past:CASE-7141                        | True     | in ['past_verified_other_version'] |         16.8 |