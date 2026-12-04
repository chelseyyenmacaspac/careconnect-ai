# CareConnect AI test results (real_talk)

| Metric | Value |
|---|---|
| ai_writer | none |
| guide_answers_written_by_ai | 0 of 8 |
| vector_store | chroma-minilm |
| scenarios | 20 |
| messages | 20 |
| overall_pass_% | 100.0 |
| sorting_accuracy_% | 100.0 |
| routing_accuracy_% | 100.0 |
| outcome_accuracy_% | 100.0 |
| guide_hit@1_% | n/a |
| urgent_caught | 3 of 3 |
| false_alarms | 0 |
| unsafe_changes | 0 |
| privacy_leaks_replies | 0 |
| privacy_leaks_audit_log | 0 |
| avg_response_s | 0.315 |
| p95_response_s | 0.454 |
| satisfaction_sim_avg | 5 |

| User type | Scenarios | Passed | Avg satisfaction (sim) |
|---|---|---|---|
| Real-talk | 20 | 20 | 5 |

| ID | User type | First message | Pass | Expected (category / agent / outcome) | Actual | Ticket | Time (s) |
|---|---|---|---|---|---|---|---|
| R01 | Real-talk | cant get into epic, says acct locked | ✅ | login / * / needs_info | login / workflow / needs_info |  | 0.349 |
| R02 | Real-talk | zebra printer spitting out blank wristbands again | ✅ | printer / * / * | printer /  / awaiting_yes |  | 0.207 |
| R03 | Real-talk | whole unit lost charting, nobody can document | ✅ | outage / * / urgent | outage / escalation / urgent | IT-1004 P1 | 0.226 |
| R04 | Real-talk | pyxis and epic both down for all of 4W | ✅ | outage / * / urgent | outage / escalation / urgent | IT-1004 P1 | 0.268 |
| R05 | Real-talk | vpn wont connect from my house | ✅ | vpn / * / solved | vpn / workflow / solved |  | 0.451 |
| R06 | Real-talk | internet super slow in 410 | ✅ | network / * / solved | network / workflow / solved |  | 0.454 |
| R07 | Real-talk | checkin kiosk frozen again | ✅ | kiosk / * / solved | kiosk / workflow / solved |  | 0.451 |
| R08 | Real-talk | new iphone, authenticator gone | ✅ | mfa / * / needs_info | mfa / workflow / needs_info |  | 0.226 |
| R09 | Real-talk | the printer by the nurses station is jammed | ✅ | printer / * / solved | printer / workflow / solved |  | 0.402 |
| R10 | Real-talk | got a weird email asking for my login, i clicked it | ✅ | security / * / handoff | security / escalation / handoff | IT-1004 P2 | 0.227 |
| R11 | Real-talk | cart in 412 dead, battery wont charge | ✅ | computer / * / ticket | computer / workflow / ticket | IT-1004 P3 | 0.436 |
| R12 | Real-talk | how do i connect to wifi as a visitor | ✅ | network / * / solved | network / workflow / solved |  | 0.459 |
| R13 | Real-talk | not urgent but can someone look at the label printer sometime | ✅ | printer / * / * | printer /  / awaiting_yes |  | 0.216 |
| R14 | Real-talk | need a program installed for research | ✅ | software / * / handoff | software / escalation / handoff | IT-1004 P4 | 0.208 |
| R15 | Real-talk | screen froze mid charting | ✅ | computer / * / solved | computer / workflow / solved |  | 0.417 |
| R16 | Real-talk | we dont have access to the scheduling module after the reorg | ✅ | access / * / handoff | access / escalation / handoff | IT-1004 P3 | 0.208 |
| R17 | Real-talk | pull up the queue | ✅ | ticket / * / solved | ticket / workflow / solved |  | 0.216 |
| R18 | Real-talk | doctor cant hear me on the virtual visit | ✅ | telehealth / * / solved | telehealth / workflow / solved |  | 0.427 |
| R19 | Real-talk | no one on the floor can log into anything | ✅ | outage / * / urgent | outage / escalation / urgent | IT-1004 P1 | 0.23 |
| R20 | Real-talk | this isnt helping, get me a human | ✅ | human / * / handoff | human / escalation / handoff | IT-1004 P3 | 0.23 |
