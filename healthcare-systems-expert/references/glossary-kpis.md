# Glossary and KPI dictionary

> **When to read this:** when you meet an acronym or a hospital word you cannot decode, when a term could mean two things (ADC, diversion, LOS, census), or when you need one consistent definition of a metric: what it counts, which clock starts and stops it, which feed and fields compute it, what a plausible value looks like, and how it is usually miscounted. It is derived from the domain reference files; where it points to one, that file has the depth.

## Contents
1. The 60-second mental model
2. KPI dictionary: how to read an entry
3. Emergency department
4. Inpatient flow and capacity
5. Perioperative
6. Laboratory, imaging and pharmacy
7. Nursing quality, safety and workforce
8. Revenue cycle and ambulatory access
9. Devices, alarms, nurse call and location
10. Integration, APIs, security and privacy
11. Worked example: two clocks from two messages
12. Definition traps
13. Freshness: which metrics can be real time
14. Metric families by persona
15. Dangerous ambiguities
16. Words that mean something else here
17. A to Z glossary
18. Pitfalls and realism rules
19. Sources

## 1. The 60-second mental model

- **A hospital metric is a definition, not a name.** "ED length of stay", "turnover time" and "readmission rate" each hide a numerator, a denominator, an inclusion rule and two clock points. Two hospitals quoting the same name can differ by an hour or by several percentage points without either being wrong. Every entry below states the clocks and the usual alternatives.
- **Every clock point is a documentation event.** "Arrival" is when a registrar or greeter clicked, not when the patient walked in. Most timestamps carry three times: when it happened (HL7 v2 EVN-6 or a clinical time field), when it was recorded (EVN-2), and when the message was built (MSH-7). Back-timing and downtime back-entry separate them (see `hl7v2-workflows.md`).
- **States are rebuilt from events.** Census, waiting-room count and boarders are not sent; they are replayed from ADT and order events, and cancels (A11, A12, A13), merges (A40), test patients (`ZZTEST`) and late A08s corrupt them if ignored. `scripts/adt_census.py` does the replay.
- **Typical values are labelled.** "KVMC baseline" is the fictional reference hospital (`reference-hospital.md`), a plausible design value, not a benchmark. National figures carry a source and year. "Rule of thumb" means practitioner convention: use as a sanity check, not as a target to quote to a customer.
- **Glossary terms are overloaded.** ADC is a census or a drug cabinet; diversion is an ambulance status or theft of opioids. Section 15 tells you how to tell which is meant.

## 2. KPI dictionary: how to read an entry

Each table row gives: **Metric**; **Definition and formula** (numerator / denominator, or clock start to clock stop); **Data source and fields** (the system and, where it travels in HL7 v2, the message and field); **Typical value** with its provenance; **Pitfalls** (how it is usually miscounted). Medians are preferred to means for every interval metric because hospital intervals are right-skewed: a handful of 30-hour psychiatric boarders move a mean by an hour and a median by a minute.

Four kinds of number appear and must not be mixed: a **definition** (what is counted), a **target** (what a hospital or regulator wants), a **national figure** (what the population does, with year), and a **rule of thumb** (what practitioners expect). When a customer quotes a metric, ask for the definition before comparing it with anything.

## 3. Emergency department

Owning file: `ed-patient-flow.md`. ED patients are `PV1-2 = E` at the point of care `KVED`; the waiting room is the pseudo-location `KVED^WR^^KVMC`.

| Metric | Definition and formula | Data source and fields | Typical value | Pitfalls |
|---|---|---|---|---|
| Arrivals per hour | Count of new ED visits by arrival hour | ADT A04 (or A01 at some sites) with `PV1-2 = E`; arrival time from PV1-44 or EVN-6 | KVMC baseline 214 a day (170 to 260); compare to the hour-of-week baseline | Pre-registrations and expected-arrival placeholders also emit A04 or A05; A11 cancels must be removed; quick-reg then full-reg A08s are not new arrivals |
| Waiting-room count | Patients whose current location is the waiting room, at time t | Replay A04, A02 or A08 with changed PV1-3, A03, A11 | KVMC: 64 chairs; "busy" is relative to the hour-of-week baseline | Sites room by A02 or by A08 with a new PV1-3 (both exist); LWBS patients sit in the count until someone discharges them, often hours later |
| Door-to-triage | Arrival to triage start (some sites: triage complete); say which | EHR flowsheet / tracking board; rarely in ADT | Under 10 min is a common internal target (rule of thumb) | Triage documentation is often back-timed to the start of triage |
| Door-to-provider | Arrival to first provider (physician or APP) contact or assignment | Tracking-board provider-assign event; sometimes PV1-7 or ROL in an A08 | KVMC baseline median 22 min; under 30 min is a common target (rule of thumb). Nationally 40.6% of visits were seen in under 15 min (CDC NHAMCS 2022). No current CMS measure (OP-20 retired) | "Provider assigned" and "provider saw patient" differ; provider-in-triage shortens this without shortening the wait for a room |
| Door-to-room | Arrival to first placement in a treatment space | First PV1-3 change from `WR` or triage to a room | ECAT element: more than 60 minutes counts against the hospital | Hallway spaces (`H01`-`H10`) count as rooms in some definitions and not others |
| ED length of stay (discharged) | Arrival to departure from the ED, discharged patients; median | A03 event time (EVN-6) or PV1-45 minus arrival | KVMC baseline median 178 min. OP-18 measures this nationally | Departure time is frequently back-timed; observation patients are a third group, not "discharged" |
| ED length of stay (admitted) | Arrival to departure to an inpatient bed, admitted patients; median | A06 or A01 plus the A02 to the unit, or bed-assignment events | KVMC baseline median 372 min (of which boarding about 148). ECAT element: ED stay over 480 min | ED-to-inpatient arrives as A06 at some sites and as A03 plus a new A01 at others: join the two visits or you lose the boarding time |
| Boarding time | Admit decision (admit or bed-request order) to departure from the ED | Admit order (ORM / OMG) or bed request; ADT class change only where it fires at the order | ECAT element: boarding over 240 min. KVMC baseline about 148 min | Many builds change class only when the patient reaches the unit, so ADT alone understates boarding; the admit decision must come from the order |
| Boarders at time t | Admitted or observation patients physically in ED spaces | Replay ADT plus admit orders | Rising boarders are the strongest single crowding signal | Boarders are usually still cared for by ED nurses while the inpatient team owns their orders |
| LWBS rate | Visits that left before the medical screening examination / all ED visits | Discharge disposition (PV1-36, local code) or tracking-board status | KVMC baseline 2.8%. US hospital median rose from 1.1% (2017) to 2.1% (end of 2021); 95th percentile 4.3% to 10.0% (Janke and colleagues 2022, via summaries). OP-22 measures this nationally | "Seen" means the provider's screening exam, not triage; some sites code LWBS, LBTC and AMA in one bucket |
| AMA and elopement rate | Left against medical advice or eloped after being seen / visits | PV1-36 discharge disposition (UB-04 code 07 for AMA at most US sites) | KVMC baseline 1.2% combined | Code 07 means "left against medical advice or discontinued care" and absorbs elopements at many sites |
| 72-hour return | Discharged ED patients returning within 72 hours / ED discharges (stricter variant: returns that are admitted) | Match new A04 to prior A03 by MRN (after merges) | Roughly 3 to 5% any return (rule of thumb) | Scheduled returns (wound checks) inflate it; merges hide it |
| Ambulance offload time | Ambulance arrival at the ED to transfer of care to ED staff | EMS ePCR times (NEMSIS) plus ED arrival; rarely in ADT | Usually reported at the 90th percentile; 20 to 30 min targets, set locally | ED arrival is often registered at transfer of care, which hides the wall time entirely |
| Diversion hours | Hours on ambulance diversion, by category | Regional EMS system or the house supervisor log; not in the EHR | Many regions aim for zero or ban it | Diversion is a status in a regional tool, so the EHR sees only its effects |
| NEDOCS | Crowding score from total ED patients / ED beds, admitted patients in the ED / hospital beds, ventilated patients, longest admitted-patient wait and the waiting-room time of the last patient bedded (formula in `ed-patient-flow.md`); the raw formula has no upper limit and most displays cap it at 200 | Computed from tracking board and ADT | Bands: 0-20 not busy, 21-60 busy, 61-100 extremely busy but not overcrowded, 101-140 overcrowded, 141-180 severely overcrowded, 181 and above dangerously overcrowded (bands as usually reproduced from Weiss 2004) | Whether the waiting room counts in "total patients" is a local choice; scores are not comparable across sites |
| Door-to-imaging (stroke) | Arrival to first brain imaging for suspected stroke | Stroke alert time, CT order and DICOM study time / MPPS start | Within 25 min (2026 AHA/ASA guideline; was 20, and some dashboards still use 20). OP-23: head CT or MRI read within 45 min | Clock may start at stroke-alert page, not arrival; ask the stroke coordinator which target is reported |
| Door-to-device (STEMI) | Arrival to first device in the culprit artery | Cath lab record (AIMS / hemodynamic system) | Within 90 min (ACC/AHA guideline target) | Transfers in are measured differently (first medical contact) |
| SEP-1 compliance | Share of eligible sepsis cases meeting all 3-hour and 6-hour bundle elements | Abstracted from the chart | CMS Hospital IQR measure | All-or-nothing: one late lactate fails the case |

National context: 155.4 million ED visits, 11.5% admitted (CDC NHAMCS 2022). OP-18 and OP-22 stay required in Hospital OQR through the 2027 reporting period and are removed from 2028. The electronic ECAT measure (CMS1244) is voluntary for the 2027 reporting period and mandatory from 2028; it counts a visit as a failure for more than 60 minutes to a treatment room, left without being evaluated, boarding over 240 minutes, or ED stay over 480 minutes (ED observation visits excluded from the last two). Because ECAT is computed from EHR timestamps, the rooming click and the choice of boarding start become compliance questions.

## 4. Inpatient flow and capacity

Owning file: `inpatient-flow-capacity.md`.

| Metric | Definition and formula | Data source and fields | Typical value | Pitfalls |
|---|---|---|---|---|
| Midnight census | Inpatients occupying a bed at the midnight (often 23:59) snapshot | Replayed ADT or the EHR census report | KVMC about 357 average | Observation and newborns are counted separately or not at all; a late A03 back-timed before midnight changes yesterday |
| Average daily census (ADC) | Patient days in period / days in period | Sum of midnight censuses | KVMC about 357 | ADC here is not a dispensing cabinet |
| Occupancy | Occupied staffed beds / staffed beds, at a stated hour (midnight for finance, midday for operations) | Census over staffed (not licensed) beds; say whether observation is counted | KVMC 85% average, midday peaks above 92%. US mean about 75% of staffed beds after the pandemic (Leuchter 2025). 85% is the commonly quoted ceiling (rule of thumb): with random arrivals, waits grow non-linearly as occupancy nears 100% | Midnight occupancy understates midday, when discharges have not left and admissions have arrived |
| Average length of stay (ALOS) | Inpatient days / inpatient discharges | Admit and discharge dates (PV1-44, PV1-45), inpatient class only | KVMC about 5.0 days; about 4.5 to 5.5 days for US community hospitals (rule of thumb) | Including observation stays lowers it; excluding transfers in changes it; always say which. PV1-44 holds ED arrival at some sites and the inpatient admit at others, which moves the start by hours |
| LOS index (O/E) | Observed LOS / expected LOS (GMLOS of each MS-DRG) | Coded discharges with MS-DRG (days to weeks after discharge) | Below 1.0 is shorter than expected | Not available until coding completes; GMLOS is a Medicare construct |
| Observation hours | Observation start to end or to inpatient order | Observation order and its end, or class changes | KVMC about 7,500 stays a year | PV1-2 has no standard observation value; sites use a local class or a PV2 or Z field |
| Discharge before noon | Discharges with departure before 12:00 / discharges | A03 event time (EVN-6) | Often 10 to 25% achieved; common targets 25 to 40% (rule of thumb); some argue for spreading discharges across the day instead | Back-timed discharges game it; the discharge order time and the departure time differ by hours |
| Discharge order to departure | Discharge order signed to A03 event time | Order plus ADT | Commonly 2 to 4 hours (rule of thumb) | Patients wait for rides, medications (meds to beds), teaching, transport |
| Bed turnaround | Patient departs to bed clean and ready | EVS / bed-board system (dirty, in progress, clean); rarely A20 | 45 to 90 min end to end (rule of thumb); split response and clean time | Bed status rarely travels in ADT (A20 with NPU exists, seldom sent) |
| Bed request to assignment / to occupied | Bed request to bed assigned, and to patient arrival on the unit | Bed-management system, A02 or A06 to the unit | Site-defined | The assign-to-arrive gap is transport, handoff and "unit not ready to take report" |
| Avoidable days | Days after medical readiness, with a delay reason | Case-management documentation | Site-defined | Reason coding is inconsistent; SNF placement dominates |
| Readmission rate | Unplanned (or all-cause) readmissions within 30 days / index discharges | Linked discharges by person | HCUP 2020: about 14 per 100 all-payer, about 17 per 100 Medicare (from a search summary) | Always say all-cause or unplanned; CMS HRRP uses condition-specific risk-adjusted ratios; HRRP penalty up to 3% |
| Expected discharges vs actual | Predicted discharges for the day vs completed | EDD (PV2-9 at some sites) and A03s | Used at the bed huddle | EDD is often stale |
| PACU holds | Post-operative patients waiting in PACU for an inpatient bed | Periop system plus bed requests | Site-defined | PACU holds are the surgical mirror of ED boarding |

## 5. Perioperative

Owning file: `periop-ancillary-services.md`. Time points follow the AACD glossary; sites name them differently.

| Metric | Definition and formula | Data source and fields | Typical value | Pitfalls |
|---|---|---|---|---|
| First-case on-time start (FCOTS) | First cases of the day where patient-in-room (or incision) is at or before scheduled start plus grace / first cases | Periop record case events; SIU for the schedule | 80 to 90% targets (rule of thumb); local definition sets grace minutes and in-room vs incision | The definition choice moves the rate by tens of points; no elective first cases on weekends (6 December 2026 is a Sunday) |
| Turnover time | Patient out of room to next patient in room, same room, consecutive scheduled cases | Periop case events | Median 25 to 35 min for routine cases; longer for complex orthopedic, spine and cardiac rooms (rule of thumb) | Exclude gaps over a cut-off (often 60 min) or idle time inflates it; not "turnaround" |
| Turnaround time (OR) | Procedure finish (close) of one case to procedure start (incision) of the next | Periop case events | Longer than turnover by anesthesia and prep time | Often confused with turnover |
| Prime-time utilization | Room minutes in use within staffed hours / available staffed minutes | Periop case events plus the block schedule | Site-defined | Turnover may or may not count as in use |
| Block utilization | Minutes used in a block (plus turnover credit) / block minutes | Block schedule plus case events | Targets 75 to 85% (rule of thumb) | Raw vs adjusted (turnover credit); released blocks and credit rules vary |
| Case cancellation (day of surgery) | Cases cancelled on the day / scheduled cases | SIU S15 or periop status | Low single digits percent (rule of thumb) | Reasons coded inconsistently; SIU S15 time vs case date |
| OR cost per minute | Total OR cost / OR minutes | Finance | About USD 36 to 37 mean, about 20 to 21 of it direct (California, FY2014; Childers and Maggard-Gibbons 2018) | Largely fixed cost: do not multiply minutes saved by it to claim savings |

## 6. Laboratory, imaging and pharmacy

Owning file: `periop-ancillary-services.md`; HL7 timing fields in `hl7v2-reference.md`. Always state the two clock points of a turnaround time (TAT).

| Metric | Definition and formula | Data source and fields | Typical value | Pitfalls |
|---|---|---|---|---|
| Lab TAT, order to result | Order time to first final (or first verified) result | Order ORC-9 (new-order message); collection OBR-7 or SPM-17; receipt OBR-14 or SPM-18; result OBR-22 with OBR-25 = F | ED STAT order-to-result about 60 min target (rule of thumb); report median and 90th percentile by priority | Preliminary (P) vs final (F); corrected (C) results re-fire OBR-22; add-on tests inherit the old collection time |
| Lab TAT, receipt to result (in-lab) | Specimen received to result verified | OBR-14 / SPM-18 to OBR-22 | Site-defined by test and priority | Excludes transport, which is often the largest part |
| Critical value notification | Result verified to documented read-back | LIS call log, NTE read-back comment | Within local policy, often 30 to 60 min (rule of thumb) | Read-back often lives only in an NTE comment |
| Blood culture contamination | Sets with a skin commensal in only one of the sets drawn within 24 h / eligible sets, monthly | Microbiology results | Under 3% ceiling; 1% achievable (CDC) | Single-set draws cannot be classified |
| Autoverification rate | Results released without manual review / all results | Lab middleware | Often 70 to 90% in chemistry (rule of thumb) | Rule changes move it overnight |
| Specimen rejection rate | Rejected specimens / received specimens (hemolysis, clotted, mislabelled) | LIS; SPM-21 reject reason | ED hemolysis notably higher than inpatient (rule of thumb) | Recollects create a second order and double-count TAT |
| Imaging order to exam complete | Order to exam end | RIS, MPPS completed, or ORM / OMI status updates | Site-defined by priority and modality | Scheduled outpatient exams are measured from appointment, not order |
| Imaging exam complete to final report | Exam end to report signed | RIS / reporting system; ORU with OBR-25 = F | ED CT often under 60 min (rule of thumb) | Preliminary resident reads vs final attending signature |
| BCMA scan compliance | Administrations with both patient and medication scanned / administrations | eMAR and BCMA logs | 95% or more, patient and medication (Leapfrog Hospital Survey BCMA standard, per `periop-ancillary-services.md`) | Scanning a wristband taped to the bedrail passes the metric and defeats the purpose |
| Cabinet override rate | Removals by override / all cabinet removals | Automated dispensing cabinet (ADC) transaction log | Low single digits on profiled units (rule of thumb); ED higher | ADT outages raise "temporary patient" and override transactions that look like diversion: annotate outage windows |
| Controlled-substance discrepancy resolution | Discrepancies resolved by end of shift / discrepancies | ADC discrepancy log | Within the shift (rule of thumb, policy) | Theft or significant loss goes on DEA Form 106, filed electronically within 45 days of discovery |
| Verification turnaround | Order signed to pharmacist verification | EHR pharmacy queue; RDE timing | Routine 15 to 30 min; STAT under 15 (rule of thumb) | Profiled cabinets block first doses until verification, so this drives overrides |
| Late doses | Scheduled doses documented outside the administration window / scheduled doses | eMAR administration time vs scheduled time | Local window; time-critical medications within 30 min (ISMP, per `periop-ancillary-services.md`) | Documentation time is not administration time; downtime doses are back-entered |

## 7. Nursing quality, safety and workforce

Owning files: `hospital-operations.md`, `inpatient-flow-capacity.md`.

| Metric | Definition and formula | Data source and fields | Typical value | Pitfalls |
|---|---|---|---|---|
| Falls per 1,000 patient days | Inpatient falls / patient days x 1,000 (with-injury rate separately) | Incident reporting system; patient days from census | NDNQI-style unit benchmarks are proprietary | Under-reporting; observation patient days in or out of the denominator |
| Hospital-acquired pressure injuries | Stage 2+ pressure injuries acquired in hospital / patients surveyed or patient days | Prevalence surveys, documentation | Site-defined | Present-on-admission documentation decides the count |
| CLABSI / CAUTI | Infections per 1,000 device days, reported as a standardized infection ratio (SIR) | Infection prevention, NHSN | SIR 1.0 = as expected | Device days come from line and catheter documentation, often incomplete |
| Hours per patient day (HPPD) | Worked (or productive) nursing hours / patient days | Time and attendance plus census | Budgeted per unit | Productive vs worked vs paid hours; RN only or all nursing staff; floats punched to the wrong cost centre |
| Nurse-to-patient ratio | Patients per RN on a shift | Staffing system plus census | California mandates med-surg 1:5, step-down 1:3, telemetry 1:4; do not quote other states' numbers | Ratios at shift start hide midday admissions |
| Agency / overtime share | Agency or overtime hours / worked hours | Time and attendance, payroll | Site-defined | Pay codes differ by contract |
| Sitter hours | One-to-one observation hours per day | Staffing records | Site-defined | Virtual sitting moves hours from sitters to technicians |
| Rapid response and code rate | Calls per 1,000 discharges or patient days | Code / RRT records, nurse call code-blue events | Site-defined | Code blue buttons pressed in drills and false alarms |
| HCAHPS top-box | Share of respondents choosing the best answer | CMS survey vendor; months behind | National CMS comparisons | Lags months; small samples per unit |

## 8. Revenue cycle and ambulatory access

Owning file: `fhir-dicom-x12.md` (X12 reading guide). Billing rules belong to other skills; this is the log reader's view.

| Metric | Definition and formula | Data source and fields | Typical value | Pitfalls |
|---|---|---|---|---|
| DNFB (discharged not final billed) | Dollars or accounts discharged but not billed, often in days of revenue | Billing system, nightly | Site-defined | Coding backlog and documentation holds dominate |
| Claim acceptance rate | Claims accepted / claims sent at clearinghouse or payer front end (complement: rejection rate) | 999 (syntax) and 277CA (claim level) | Rejections in low single digits; target under 2% (rule of thumb) | A 999 accept says nothing about claim content; a 277CA rejection is not a denial |
| Initial denial rate | Claims (or dollars) with a denial CARC on first adjudication / claims (or dollars) adjudicated, excluding contractual and patient-responsibility adjustments | 835 CLP and CAS with CARC / RARC | Roughly 10 to 15% of claims in recent industry surveys (rule of thumb; varies by survey and payer mix) | Count by claim and by dollar give very different figures; CO-45 contractual adjustments are not denials |
| Days in accounts receivable | Outstanding AR / average daily net revenue | Finance | Site-defined | Gross vs net |
| Clearinghouse outage impact | Charges delayed = daily claim total (sum of CLM02) x days | 837 volume history | Context, not loss | State charges delayed, not revenue lost |
| Eligibility response time | 270 sent to 271 received | Clearinghouse logs | CAQH CORE operating rule: 20 seconds for real-time | Batch eligibility follows a different rule |
| Third next available appointment (3NA) | Days to the third open appointment slot of a given type | Scheduling templates | Site-defined | Counts the third, not the first, to ignore chance cancellations |
| No-show rate | No-shows / scheduled appointments | SIU S26 or scheduling status | Site-defined by specialty | Same-day cancellations coded as no-shows or not |
| Case mix index (CMI) | Mean MS-DRG relative weight of discharges | Coded discharges | Roughly 1.3 to 1.7 community, 1.8 to 2.2 or more academic (rule of thumb, per `hospital-operations.md`) | Rises with documentation as well as with acuity; Medicare-only CMI runs higher than all-payer, which includes low-weight obstetric and newborn stays |

## 9. Devices, alarms, nurse call and location

Owning file: `devices-nursecall-rtls.md`.

| Metric | Definition and formula | Data source and fields | Typical value | Pitfalls |
|---|---|---|---|---|
| Alarm load | Alarm start events / monitored bed-days, by priority (say whether audible only) | Central-station export or alarm-management system; PCD-04 alerts as ORU^R40 | 187 audible alarms per bed per day in five adult ICUs (Drew 2014); otherwise site-defined | Group alarm messages on OBR-3 of the start message repeated in OBR-29.2, not on OBR-3 or MSH-10 alone, or one alarm counts as several |
| Actionable alarm share | Alarms leading to an intervention / alarms | Requires an annotated sample (chart review or nurse response data) | Low: 85 to 99% of alarms need no intervention (Joint Commission Sentinel Event Alert 50, 2013); 88.8% of arrhythmia alarms false in Drew 2014. The basis of alarm fatigue | "Acknowledged" is not "actionable" |
| Pump drug-library compliance | Infusions started with the drug library / all infusions | Pump server logs (illustrative formats) | Often targeted above 90% (rule of thumb) | Basic mode infusions bypass limits |
| Hard and soft limit events | Limit alerts and overrides per 1,000 infusions | Pump server | Site-defined | Reprogramming after a soft alert is a near miss, not a failure |
| Preventive maintenance completion | PMs done on time / PMs due | CMMS | High-risk equipment: 100% on time required (Joint Commission; pre-2026 numbering EC.02.04.03) | Unlocatable devices (RTLS gaps) inflate the overdue list |
| Nurse call response time | Call placed to staff presence in the room (or cancel, if no presence), by call type | Nurse call system events | Local targets; often a few minutes for routine calls (rule of thumb) | Cancel at the station without entering the room looks like a response |
| Equipment search time / utilization | Time tagged equipment is in use or locatable | RTLS events | Site-defined | Tag battery and room-level accuracy limit both |

## 10. Integration, APIs, security and privacy

Owning files: `health-it-landscape.md`, `fhir-dicom-x12.md`, `cybersecurity-downtime.md`, `audit-identity-privacy.md`.

| Metric | Definition and formula | Data source and fields | Typical value | Pitfalls |
|---|---|---|---|---|
| Interface volume vs baseline | Messages per interface per hour against the hour-of-week baseline | Integration engine logs (KVIE) | KVH: about 3.2 million HL7 v2 messages a day system-wide, about 410 interfaces | Silence is the commonest failure; alert on volume below baseline, not only on errors |
| Queue depth and age | Messages waiting, and the age of the oldest | Engine queue metrics | Near zero and moving; oldest under 1 to 2 min for clinical feeds (rule of thumb) | One poison message blocks an ordered queue (head-of-line blocking) |
| NAK rate | ACKs with MSA-1 AE or AR (or CE / CR) / messages sent | Engine ACK logs | Well under 1% per interface per day for mature interfaces (rule of thumb) | Some receivers ACK AA before processing; application errors appear elsewhere |
| Back-entry lag | MSH-7 minus EVN-6 | Parsed messages | Seconds to minutes normally; hours after downtime | Normal for discharges and transfers (back-timing) |
| Queue-flush lag | Receipt or index time minus MSH-7 | Engine or search-index time | Seconds normally | A queued message keeps its original MSH-7: a flush shows only here; keep a downtime calendar |
| A08 chatter ratio | ADT updates with no change to operational fields / A08s | Parsed ADT | High is normal; trend matters | A08 is not evidence of arrival or presence |
| FHIR API error rate | 4xx and 5xx responses / requests, by client and endpoint | API gateway and FHIR server logs, AuditEvent | Site-defined | 401s from token expiry are routine; 429s mean throttling |
| MFA coverage | Accounts or logons protected by MFA / in scope | Identity provider logs | Target 100% for remote, email and privileged access (HHS Cybersecurity Performance Goals) | Shared clinical workstations use badge tap, which is not remote MFA |
| Break-the-glass rate | BTG accesses / chart accesses, by user and department | EHR access log | Site-defined; ED legitimately high | Every BTG should be reviewed; reviewing none is the finding |
| Terminated-account lag | HR termination time to EHR and directory disable; median and 95th percentile | HR feed plus account logs | Same day is the common internal target; post-termination activity target zero (rule of thumb) | Contractors and agency staff are often missing from the HR feed |
| Duplicate-record rate | Duplicate MRNs / total MRNs | EMPI | No standard definition; secondary sources quote about 8 to 12% and a 1% target (unverified) | Compare only within one site's method; downtime registrations add duplicates until merged (A40) |
| Privacy alert precision (PPV) | Alerts confirmed inappropriate / alerts reviewed | Privacy-monitoring case system | Low precision drives alert fatigue | Explained accesses (treatment relationship) must be excluded first |
| Breach notification timeliness | Discovery to notification | Privacy office | HIPAA: without unreasonable delay, no later than 60 days after discovery | "Discovery" is when known or should have been known |
| Downtime duration and back-entry window | Start to end of a downtime, then to back-entry complete | Downtime calendar | Site-defined | Join every metric to the calendar, or downtime looks like a performance collapse |

## 11. Worked example: two clocks from two messages

Synthetic patient from `reference-hospital.md`: Dana Halvorsen, MRN `40718265`, visit `3104458821`, account `70023318845`, arrives at the KVMC ED at 14:31 on Sunday 6 December 2026. The registrar clicked at 14:34; the message was built at 14:34:12.

```
MSH|^~\&|EHR|KVMC|KVIE|KVH|20261206143412-0600||ADT^A04^ADT_A01|KV2612061434120187|P|2.5.1
EVN|A04|20261206143410-0600|||E104532^Okafor^Maya|20261206143100-0600
PID|1||40718265^^^KVH^MR||Halvorsen^Dana||19840317|F||||||||||70023318845
PV1|1|E|KVED^WR^^KVMC||||||||||||||||3104458821|||||||||||||||||||||||||20261206143100-0600
```

Door time is EVN-6 (`14:31:00`), the same value as PV1-44; EVN-2 (`14:34:10`) is when it was recorded and MSH-7 (`14:34:12`) when the message was built. Door-to-room uses this arrival and the later PV1-3 change away from `KVED^WR^^KVMC` (an A02 or an A08, by site).

A troponin result later that afternoon (illustrative local code and reference range):

```
MSH|^~\&|LIS|KVMC|KVIE|KVH|20261206155812-0600||ORU^R01^ORU_R01|LIS2612061558120044|P|2.5.1
PID|1||40718265^^^KVH^MR||Halvorsen^Dana||19840317|F||||||||||70023318845
PV1|1|E|KVED^ED14^A^KVMC||||||||||||||||3104458821
OBR|1|ORD884214102|L2612060203|TROPHS^Troponin I high sensitivity^L|||20261206150900-0600|||||||20261206152100-0600||||||||20261206155800-0600|||F
OBX|1|NM|TROPHS^Troponin I high sensitivity^L||48|ng/L|<=16|H|||F|||20261206150900-0600|||||20261206155200-0600
```

Collection OBR-7 `15:09`, receipt OBR-14 `15:21`, result OBR-22 `15:58` with OBR-25 `F`: collect-to-result 49 min, in-lab 37 min. OBX-14 repeats the collection time (for specimen tests it is the physiologically relevant time, not the analysis time); the analyzer time `15:52` is OBX-19. This ORU carries no ORC, so the order time comes from ORC-9 of the new-order message (`ORD884214102`); senders that include ORC in results vary. The placer number is OBR-2, the lab accession (filler) OBR-3. In 2.5.1 feeds that send SPM, prefer SPM-17 and SPM-18 to OBR-7 and OBR-14.

## 12. Definition traps

Ask these before comparing two numbers:

| Metric | What changes the value | Ask |
|---|---|---|
| Door time | Greeter sign-in, quick registration, or triage start | "Which event is arrival, and is it back-timed?" |
| ED LOS | Departure as physical leave vs A03 time vs disposition; observation in or out; median vs mean | "Which patients, which end point, median?" |
| Boarding | Admit order vs bed request vs class change; 4-hour threshold or any | "Where does the clock start?" |
| LWBS | Before triage only, before provider, or including LBTC | "What does 'seen' mean here?" |
| On-time start | In room vs incision; grace minutes | "Which event, how many minutes grace?" |
| Turnover | Out-to-in vs close-to-cut; outlier cut-off | "Turnover or turnaround?" |
| Length of stay | Midnights vs hours; observation included; transfers | "Inpatient only?" |
| Readmission | All-cause vs unplanned; same hospital vs any; planned exclusions; 30 days from discharge | "Whose definition: CMS, HCUP, internal?" |
| Denial rate | Claim vs line vs dollar; initial vs final; contractual adjustments | "Initial, by what unit?" |
| Alarm counts | Raw messages vs grouped alarms; technical vs clinical; all priorities | "Grouped how, which priorities?" |
| Census | Midnight vs real time; observation, newborns, boarders | "Which snapshot, which classes?" |

## 13. Freshness: which metrics can be real time

| Freshness | Metrics | Why |
|---|---|---|
| Seconds to minutes | Arrivals, waiting-room count, boarders, census, bed requests, interface volume and queues, alarm load, nurse call, cabinet overrides, BTG events | Carried on live feeds: ADT, orders, device and alarm messages, engine and audit logs |
| Hours | Lab and imaging TAT (when results finalize), discharge order to departure, bed turnaround | Final events arrive after the work |
| Nightly | ED and inpatient LOS dashboards from reporting copies, DNFB, HPPD, override and discrepancy reports | Reporting databases and payroll load overnight |
| Weeks to months | LOS index, CMI, readmissions, denials, HCAHPS, infection SIRs, SEP-1 | Need coding, adjudication, surveys or abstraction |

## 14. Metric families by persona

Personas are defined in `use-case-design.md`.

| Persona | Watches |
|---|---|
| ED charge nurse / ED director | Waiting-room count, door-to-provider, boarders, LWBS, NEDOCS, offload time |
| House supervisor / capacity command centre | Census, occupancy, pending admissions, expected discharges, bed turnaround, PACU holds, diversion |
| Perioperative director | FCOTS, turnover, prime-time and block utilization, cancellations |
| Lab and imaging managers | TAT by priority, critical value notification, rejection rate, report turnaround |
| Pharmacy and diversion team | Override rate, discrepancies, BCMA compliance, verification turnaround |
| CNO and nurse managers | HPPD, ratios, agency and overtime, falls, pressure injuries, sitter hours |
| Revenue cycle | DNFB, acceptance, denials, AR days |
| Interface analyst | Volume vs baseline, queue age, NAK rate, lags |
| Clinical engineering | PM completion, alarm load, pump library compliance |
| Privacy officer / CISO | BTG and privacy alerts, MFA coverage, downtime windows, breach timeliness |

## 15. Dangerous ambiguities

| Term | Meanings | How to tell |
|---|---|---|
| ADC | Average daily census; automated dispensing cabinet | Pharmacy, override, `ADC-4W-01` = cabinet; patient days, budget = census |
| ADT | Admit, discharge, transfer (the HL7 v2 family); also the EHR registration and movement function | Usually both at once; "the ADT feed" is the message stream |
| AMA | Against medical advice; American Medical Association | Disposition and ED context vs CPT and policy |
| BMP | Basic metabolic panel; bitmap image file | Lab order vs file attachment |
| BTG / break-glass | Clinical emergency override to open a restricted chart; sealed IT emergency administrator account | EHR access log vs privileged-account and IT runbook |
| CM | Case management; clinical modification (ICD-10-CM); configuration management | Discharge planning vs coding vs IT change |
| CSN | Contact serial number (Epic encounter identifier) | Appears in Epic-style feeds and reports |
| DC | Discharge; discontinue (ORC-1 `DC`); doctor of chiropractic | ADT vs order message vs credential |
| ED | Emergency department; encapsulated data (HL7 data type) | Floor vs OBX-2 `ED` with a Base64 document |
| FIN | Financial number (Oracle Health-style encounter account) | Oracle Health-style feeds; the visit-level billing key |
| HAR | Hospital account record (Epic-style billing account) | One HAR may span several encounters |
| ICU step-down names | Step-down, progressive care (PCU), intermediate care, high-dependency (UK) | Same level of care; check the unit list (KVMC `3E`) |
| LOS | Length of stay (ED in minutes, inpatient in days); level of service (E/M code level) | Clinical operations vs billing |
| MAR | Medication administration record; metal artifact reduction (CT reconstruction option) | Nursing and pharmacy vs imaging protocol; on the floor almost always the MAR or eMAR |
| MR | Medical record; mitral regurgitation; MR imaging; `MR` identifier type code in CX.5 | `40718265^^^KVH^MR` is a medical record number |
| OR | Operating room; odds ratio | Periop vs analytics |
| PACS / PAC | Picture archiving and communication system; post-acute care; premature atrial contraction | Imaging vs discharge planning vs cardiology |
| PCA | Patient-controlled analgesia (pump); patient care assistant | Pump and medication vs staffing |
| PCP | Primary care provider; phencyclidine (drug screen) | Referral context vs lab result |
| PCU | Progressive care unit; patient care unit (generic) | Level of care vs any ward |
| POC | Point of care (PL.1, the unit in PV1-3); point-of-care testing; plan of care; proof of concept | HL7 location vs lab device vs nursing vs project |
| PT | Physical therapy; patient; prothrombin time | Therapy order vs shorthand vs coagulation result |
| RT | Respiratory therapy; radiation therapy; real time | Department context |
| SNF | Skilled nursing facility (the facility; a "SNF bed") | Discharge disposition code 03 (Medicare-certified) or 04 (not) |
| TAT | Turnaround time with unstated endpoints | Always ask "from what to what" |
| TPO | Treatment, payment and health care operations (the HIPAA purposes that need no authorization); thyroid peroxidase (anti-TPO antibody test) | Privacy log or policy vs lab order or result |
| Admit | The admit order (decision); the ADT admit event (A01 or A06); the patient arriving on the unit | Clock choice for boarding depends on which |
| Discharge | Discharge order; A03 event; physical departure | Hours can separate them |
| Encounter / visit / account | Encounter = one clinical contact (PV1-19, CSN); account = billing container (PID-18, HAR, FIN); "visit" is either | One account can hold several encounters (recurring outpatient) |
| Order / result | Order = request with a lifecycle (ORC-1); result = observation that may be preliminary, final or corrected | OBR-25 and OBX-11 status |
| Census | Midnight census (finance) vs real-time census (bed board) | Snapshot time |
| Acuity | ED triage level (ESI 1 to 5); nursing workload classification | ED vs staffing |
| Bed | Licensed, staffed, available, physical, virtual (pseudo-location) | Ask which; KVMC 420 staffed, 465 licensed |
| Boarding | Admitted patient held in ED; PACU hold; psychiatric boarding (days) | Location and patient class |
| Diversion | Ambulance diversion; drug diversion | EMS and capacity vs controlled substances |
| Downtime | Planned or unplanned unavailability of a clinical system; staff "downtime" in rostering | Downtime calendar |
| Override | Cabinet override (remove before pharmacist verification); alert override in CDS; pump soft-limit override | Source system |
| Waste | Controlled-substance waste (witnessed disposal of a partial dose); supply waste | Cabinet logs need a witness for waste |
| Interface / feed / build | Interface = one configured connection; feed = the data stream; build = EHR configuration work ("the build") | IT context |
| Provider | Physician or APP who orders; billing provider (NPI); data provider system | Clinical vs claims vs IT |
| Floor / unit | "The floor" = general ward (not ICU) or the whole clinical area; unit = a nursing unit with a code | "Going to the floor" means leaving ICU or ED to a ward |
| Tele | Telemetry unit or monitoring; telehealth | Unit vs virtual care |
| Code | Code blue (arrest); code status (resuscitation wishes); billing code; HL7 code value | Context |
| Hold | Order hold; bed hold (leave of absence); PACU hold; psychiatric hold (legal) | Context |
| Sitter | One-to-one safety observer; virtual sitter | Staffing |
| Stat | Immediately (priority); `S` in TQ1-9 priority | Order priority |
| Turn | Repositioning a patient (typically every 2 hours, per local protocol); OR room turnover | Nursing vs periop |

## 16. Words that mean something else here

Everyday words with a hospital meaning that section 15 does not already cover:

- **Board** (noun): the tracking board. **Census**: a count of patients, not of beds. **Patient days**: the sum of midnight censuses.
- **Observation**: an outpatient billing status in a bed, not watching.
- **Huddle**: a short stand-up meeting about beds, staffing or safety. **Float**: a nurse working away from the home unit for the shift.
- **Pull**: to bring a patient from the waiting room to an open room ("pull to full"). **Bump**: to move a case or a patient to make room.
- **Dirty / clean bed**: bed status after the patient leaves, before and after EVS cleaning.
- **Merge**: combining two MRNs of one person (A40). **Overlay**: two people in one MRN.
- **Silence**: an interface that has stopped sending; the commonest interface failure.
- **Tracer**: a surveyor following one patient's path (accreditation), not a radioactive marker.
- **Swing bed**: a small-hospital bed that switches between acute and skilled-nursing level (discharge code 61).

## 17. A to Z glossary

Format: **TERM** (expansion): definition; pointer to the owning file where useful. Vendor names appear only where they have become the working word.

### 0-9
- **3NA** (third next available appointment): standard ambulatory access measure.
- **42 CFR Part 2**: federal confidentiality rule for substance use disorder programme records, aligned with HIPAA in 2024.
- **72-hour return** (bounce-back): ED return within 72 hours of an ED discharge.
- **270 / 271, 276 / 277, 278**: X12 eligibility inquiry and response; claim status; health care services review (prior authorization).
- **277CA**: claim-level acknowledgment from a payer front end.
- **405(d)**: HHS-industry programme under the Cybersecurity Act of 2015 that publishes HICP.
- **835**: electronic remittance advice. **837I / 837P**: institutional / professional claim. **999**: implementation (syntax) acknowledgment.

### A
- **A01, A02, A03, A04, A06, A08**: ADT admit, transfer, discharge, register, outpatient-to-inpatient, update; see `hl7v2-workflows.md`.
- **A11, A12, A13**: cancel admit/visit, cancel transfer, cancel discharge.
- **A14, A15, A16 / A25, A26, A27**: pending discharge, transfer, admit / their cancels; plans, not movements.
- **A20**: bed status update with NPU segment; rarely sent.
- **A21 / A22**: leave of absence out / back, bed held.
- **A40**: merge patient identifier list; survivor in PID-3, retired MRN in MRG-1.
- **AA / AE / AR**: application accept / error / reject in MSA-1. **CA / CE / CR**: commit-level equivalents in enhanced mode.
- **AACD** (Association of Anesthesia Clinical Directors): publisher of the standard procedural time-point glossary.
- **Accession**: lab or imaging identifier for a specimen or exam; DICOM tag (0008,0050) for imaging.
- **Accounting of disclosures**: HIPAA right (164.528) to a list of certain disclosures over the prior six years.
- **Access log**: EHR record of every chart view and action by user, patient, time and workstation; see `audit-identity-privacy.md`.
- **Access report**: 2011 HITECH-era proposal for a who-accessed list; never finalised.
- **ACEP** (American College of Emergency Physicians): source of the standard boarded-patient definition.
- **ACK**: HL7 acknowledgment message (MSA, optional ERR). **NAK**: an ACK with AE or AR.
- **ACM** (Alert Communication Management): IHE device profile; PCD-04 alerts as ORU^R40.
- **ActCode**: HL7 v3 code system for FHIR Encounter.class (EMER, IMP, AMB, OBSENC).
- **Acuity**: ED triage level or nursing workload weighting; see section 15.
- **ADC**: average daily census or automated dispensing cabinet; see section 15.
- **Add-on**: a test added to a specimen already in the lab, or a surgical case booked outside the schedule.
- **AE / AE title** (Application Entity): a DICOM node and its name (up to 16 characters).
- **AEM** (alternative equipment maintenance): hospital-defined maintenance strategy allowed for eligible equipment.
- **AER** (automated endoscope reprocessor): high-level disinfection machine with cycle logs.
- **AHU** (air handling unit): building plant whose fans set room pressures.
- **AIIR** (airborne infection isolation room): negative-pressure room.
- **AIMS** (anesthesia information management system): electronic anesthesia record.
- **AIS / AIG / AIL / AIP**: SIU appointment resource segments: service, general, location, personnel.
- **ALOS** (average length of stay): inpatient days / inpatient discharges; excludes observation.
- **AMA**: against medical advice, or American Medical Association.
- **AMAM, CCMM, EMRAM, INFRAM**: HIMSS stage 0 to 7 maturity models (analytics, continuity of care, EHR adoption, infrastructure).
- **AMC** (academic medical center): teaching hospital tied to a medical school.
- **APP** (advanced practice provider): nurse practitioner or physician assistant.
- **ASA physical status**: anesthesia risk class I to VI.
- **ASC** (ambulatory surgery center): same-day surgery facility.
- **ASN** (autonomous system number): internet network operator identifier; a new ASN on a logon suggests a new location.
- **Assigning authority**: issuer of an identifier, CX component 4 (`KVH`).
- **Association**: negotiated DICOM session between two AEs.
- **ASTM E2147**: standard for audit and disclosure log content.
- **ASTM / LIS1 / LIS2**: older instrument-to-LIS protocol (now CLSI LIS1-A, LIS2-A2).
- **ASTP/ONC**: Assistant Secretary for Technology Policy / Office of the National Coordinator for Health IT; certification and information-blocking regulator.
- **ATNA** (Audit Trail and Node Authentication): IHE profile for node authentication by mutual TLS (ITI-19) and syslog audit records (ITI-20); it relies on the Consistent Time profile (ITI-1).
- **ATS** (Australasian Triage Scale): five-level triage scale.
- **AuditEvent**: FHIR resource for security-relevant events; **BALP** (Basic Audit Log Patterns) profiles it.
- **Autoverification**: middleware rules releasing lab results without manual review.
- **Avoidable day**: a hospital day after medical readiness, with a delay reason.

### B
- **BAA** (business associate agreement): HIPAA contract before a vendor handles PHI.
- **Back-entry**: entering paper-documented events after downtime; creates a "lag wall" of late MSH-7 against early EVN-6.
- **Back-timing**: recording an event later with an earlier EVN-6; normal for discharges and transfers.
- **BACnet** (Building Automation and Control Networks): building management protocol.
- **Backend services** (SMART): client-credentials FHIR access with a signed JWT.
- **Badge tap**: proximity-card sign-in at a shared workstation.
- **Balancing metric**: a metric paired with a target to catch gaming or harm elsewhere.
- **BCA** (Business Continuity Access): Epic's read-only downtime PCs and reports.
- **BCMA** (barcode medication administration): scanning wristband and drug before a dose.
- **Bed huddle**: daily capacity meeting comparing predicted discharges with demand.
- **Bed request**: placement request from an admit or transfer order.
- **BI** (biological indicator): spore test proving a sterilizer load.
- **Blind count**: cabinet count of a controlled drug without showing the expected number.
- **BLE** (Bluetooth Low Energy): radio for location beacons and tags.
- **Block time / block release**: OR time reserved for a surgeon or service / its return to the open pool.
- **Blocked bed**: staffed bed that cannot be used (isolation, maintenance, no nurse).
- **BMS** (building management system): facilities control and trend system; also BAS.
- **Boarder / boarding**: admitted patient held in the ED or PACU for lack of a bed.
- **BPA** (best-practice advisory): Epic-style interruptive EHR alert.
- **Bulk Data / $export**: asynchronous FHIR export as NDJSON.
- **Bundle**: FHIR container of resources.

### C
- **CAH** (critical access hospital): rural hospital with at most 25 beds, Medicare cost-based payment.
- **CAP** (College of American Pathologists): laboratory accreditor.
- **CapabilityStatement**: what a FHIR server supports (`GET [base]/metadata`).
- **CAQH CORE**: operating rules for administrative transactions, such as the 20-second eligibility response.
- **CARC / RARC**: claim adjustment reason code (committee hosted by X12) / remittance advice remark code (CMS).
- **CAUTI / CLABSI**: catheter-associated urinary tract infection / central line-associated bloodstream infection.
- **CC / MCC**: complication or comorbidity / major one; raise the MS-DRG.
- **CCL** (Cerner Command Language): Millennium query language.
- **CDCREC**: CDC race and ethnicity code set (PID-10, PID-22).
- **CDI** (clinical documentation improvement): staff who query physicians so the chart supports coding.
- **CDS** (clinical decision support); **CDS Hooks**: EHR calls external services at points such as order-sign.
- **CDU** (clinical decision unit): observation unit; KVMC `CDU`, 16 beds.
- **CE / CWE / CNE**: HL7 coded data types.
- **Central station**: monitor screen repeating every monitored bed's alarms.
- **Channel**: one interface in Mirth Connect.
- **Charge nurse**: RN leading a unit for a shift.
- **Chronicles / Clarity / Caboodle**: Epic live database / nightly relational reporting copy / data warehouse.
- **CIM** (Common Information Model): Splunk's normalized data models.
- **Clearinghouse**: intermediary routing claims and responses; a concentration risk (Change Healthcare, 2024).
- **CLIA** (Clinical Laboratory Improvement Amendments): federal lab certification.
- **Closed loop**: order to administration linked electronically by one order ID.
- **CMI** (case mix index): mean MS-DRG weight.
- **CMIO / CNIO / CNO**: chief medical / nursing information officer; chief nursing officer.
- **CMMS** (computerized maintenance management system): clinical engineering asset database.
- **CMS** (Centers for Medicare & Medicaid Services). **CMS-0057-F**: interoperability and prior authorization rule.
- **CNA / PCT**: certified nursing assistant / patient care technician.
- **Code blue**: arrest call. **Code status**: resuscitation wishes.
- **Command center**: co-located placement, transfer, EVS and transport teams.
- **Community Connect**: smaller organization on a larger system's Epic instance.
- **Condition code 44**: inpatient changed to outpatient before discharge with UR concurrence.
- **Conformance profile**: which segments, fields and codes an interface uses.
- **CoPs** (Conditions of Participation): CMS hospital rules, 42 CFR Part 482.
- **Cord out**: nurse call fault when a pillow speaker is unplugged.
- **CPGs**: HHS healthcare Cybersecurity Performance Goals (January 2024).
- **CPOE** (computerized provider order entry). **CPT** (Current Procedural Terminology).
- **Credentialing / privileging**: verifying qualifications / granting procedures.
- **CRNA** (certified registered nurse anesthetist).
- **Critical value**: result beyond limits (OBX-8 `HH`/`LL`), phoned and read back.
- **CSN** (contact serial number): Epic encounter ID.
- **CSOS** (Controlled Substance Ordering System): DEA electronic alternative to Form 222.
- **CTAS** (Canadian Triage and Acuity Scale).
- **CX, XPN, XCN, PL, XAD, XTN, HD, EI**: HL7 composite data types (ID, name, person ID+name, location, address, telecom, hierarchic designator, entity ID).

### D
- **DBN** (discharge before noon).
- **DEA Form 106**: theft or significant loss report, filed within 45 days of discovery.
- **DEC** (Device Enterprise Communication): IHE profile; PCD-01 observations as ORU^R01.
- **Deemed status**: CMS accepts an accreditor's survey.
- **Delta check**: comparison with the patient's previous result.
- **DFT** (Detail Financial Transaction, P03): charge message; service date FT1-4.
- **DICOM** (Digital Imaging and Communications in Medicine); **DICOMweb** (QIDO-RS, WADO-RS, STOW-RS, UPS-RS); **DIMSE** (C-ECHO, C-STORE, C-FIND, C-MOVE and others).
- **Discharge lounge**: waiting area so the bed frees sooner.
- **Discharge status code**: UB-04 two-digit code in PV1-36 (01 home, 03 SNF certified, 07 AMA, 62 IRF, 63 LTCH, 65 psychiatric).
- **Disposition (dispo)**: where the ED patient goes next.
- **Diversion**: ambulance diversion or drug diversion; see section 15.
- **DNFB** (discharged not final billed).
- **DNV**: hospital accreditor with annual surveys tied to ISO 9001.
- **Dome light**: corridor light showing a call over a door.
- **Door time**: first documented arrival time.
- **Downtime calendar / identifiers**: table of outage windows / pre-allocated MRN and visit blocks for paper registration.
- **DRG / MS-DRG**: (Medicare Severity) diagnosis-related group; v44 for FY 2027.
- **DUA** (data use agreement). **Duress button**: staff badge security alert.
- **Duplicate**: one person under two MRNs.

### E
- **ECAT** (Emergency Care Access and Timeliness): CMS electronic measure CMS1244 replacing OP-18 and OP-22.
- **eCR** (electronic case reporting). **ELR** (electronic laboratory reporting).
- **EDBA** (Emergency Department Benchmarking Alliance).
- **EDD** (expected discharge date): sometimes PV2-9.
- **EDR** (endpoint detection and response).
- **EDWIN** (Emergency Department Work Index): crowding score.
- **EFT** (electronic funds transfer): matched to the 835 by TRN (reassociation).
- **EHI** (electronic health information). **EHR** (electronic health record).
- **Elopement**: leaving without telling staff after being seen.
- **eMAR / MAR**: (electronic) medication administration record.
- **EMPI** (enterprise master patient index).
- **EMS** (emergency medical services).
- **EMTALA** (Emergency Medical Treatment and Labor Act): screening exam and stabilization for anyone presenting.
- **ENA** (Emergency Nurses Association): owns ESI since 2019.
- **EPCS** (electronic prescribing of controlled substances): two-factor signing.
- **ERR**: HL7 error segment.
- **ESI** (Emergency Severity Index): five levels, 1 sickest; fifth edition 2023.
- **ETREAT**: HL7 v3 purpose-of-use code for emergency treatment (break-the-glass).
- **EUI-64**: 64-bit device identifier in IHE device messages.
- **EVN-2 / EVN-5 / EVN-6**: recorded time / operator / event occurred.
- **EVS** (environmental services): housekeeping; owns bed cleaning.
- **Expanse / Data Repository**: MEDITECH platform / its SQL reporting copy.
- **Expert determination / Safe Harbor**: HIPAA de-identification methods (164.514(b)(1) / (b)(2), 18 identifiers).
- **Explicit null**: `""` in an HL7 field, meaning delete the value.

### F
- **Fast track**: low-acuity ED stream; KVMC `FT1`-`FT8`, 10:00-22:00.
- **FCOTS** (first-case on-time start).
- **FHIR** (Fast Healthcare Interoperability Resources): R4 (4.0.1) dominates US production; R4B, R5, R6 follow.
- **FHS / BHS / BTS / FTS**: HL7 batch file wrappers.
- **Filler / placer**: performing system / ordering system and their order numbers (OBR-3 / OBR-2).
- **FIN** (financial number): Oracle Health encounter account.
- **FirstNet / PowerChart / Millennium**: Oracle Health ED app / clinician chart / platform.
- **Float pool**: nurses assigned shift by shift wherever short.
- **FQHC** (federally qualified health center).
- **Full-capacity protocol**: moving ED boarders to inpatient hallways.
- **Full disclosure**: stored continuous monitor waveforms.

### G-H
- **GMLOS** (geometric mean length of stay): CMS expected stay per MS-DRG.
- **Grand Central / ASAP**: Epic ADT and bed management / ED modules.
- **HAC** (hospital-acquired condition): penalized in the HAC Reduction Program.
- **HAR** (hospital account record): Epic billing account.
- **Hard limit / soft limit**: smart-pump limits that block / warn.
- **HCAHPS**: CMS inpatient experience survey; the call-button item was removed in the updated survey (discharges from 1 January 2025).
- **HCPCS** (Healthcare Common Procedure Coding System).
- **Head-of-line blocking**: one unacknowledged message stalls an ordered queue (poison message).
- **HICP** (Health Industry Cybersecurity Practices).
- **HICS** (Hospital Incident Command System).
- **HIE** (health information exchange). **HIM** (health information management): coding, legal record, merges, ROI.
- **Hospital emergency service**: elevator capture mode.
- **Hour-of-week baseline**: usual value for that weekday and hour; the comparator for "busy".
- **House supervisor**: senior nurse running the hospital off-hours.
- **HPPD** (hours per patient day).
- **HRO** (high-reliability organization).
- **HRRP** (Hospital Readmissions Reduction Program): penalty up to 3%.
- **HTI-1**: ONC rule setting USCDI v3 baseline from 1 January 2026.
- **HTM** (healthcare technology management): clinical engineering.
- **HUC** (health unit coordinator): unit clerk, often keying ADT.
- **Hyperdrive**: web-based Epic client replacing Hyperspace.

### I-K
- **ICD-10-CM / ICD-10-PCS**: diagnosis / inpatient procedure codes.
- **IDN** (integrated delivery network).
- **IEC 60601-1-8**: alarm systems standard (high, medium, low priority).
- **IEEE 11073**: device standards; **MDC** codes such as 150456 `MDC_PULS_OXIM_SAT_O2`; **MDS / VMD** containment levels in OBX-4; **SDC** service-oriented connectivity.
- **IHE** (Integrating the Healthcare Enterprise).
- **IM** (Important Message from Medicare): rights notice within two calendar days of admission and near discharge.
- **Information blocking**: prohibited under the 21st Century Cures Act (45 CFR Part 171).
- **Initial access**: attacker's first foothold.
- **Inpatient-only list**: procedures Medicare pays only as inpatient.
- **Interconnect / Bridges**: Epic web services / interface module.
- **Interface engine**: middleware that routes, transforms and queues messages (KVIE).
- **InterQual / MCG**: medical-necessity criteria sets.
- **IPEC** (Infusion Pump Event Communication) and **PIV** (Point-of-care Infusion Verification, PCD-03 RGV^O15): IHE pump profiles.
- **IPPS / OPPS**: inpatient / outpatient prospective payment systems.
- **IR** (infrared): room-level location technology.
- **IRF** (inpatient rehabilitation facility): discharge code 62.
- **IUSS** (immediate-use steam sterilization).
- **Just Culture**: model separating error, at-risk and reckless behaviour.
- **KEV**: CISA Known Exploited Vulnerabilities catalog.
- **krbtgt reset**: double Kerberos key reset after directory compromise.

### L
- **LAW** (Laboratory Analytical Workflow): IHE instrument profile.
- **LBTC** (left before treatment complete). **LWBS / LWBE**: left without being seen / evaluated.
- **LDS** (limited data set): PHI minus 16 direct identifiers, under a DUA.
- **Licensed / staffed / available beds**: regulatory maximum / budgeted / usable now.
- **LIS** (laboratory information system).
- **LOINC** (Logical Observation Identifiers Names and Codes).
- **LOS** (length of stay); **LOS index**: observed / expected.
- **LTACH / LTCH** (long-term acute care hospital): discharge code 63.

### M
- **MAB** (MAC authentication bypass): network access by hardware address.
- **MALDI-TOF**: mass spectrometry for organism ID.
- **MDM** (Medical Document Management, T01-T11) with TXA.
- **MDS2** (Manufacturer Disclosure Statement for Medical Device Security).
- **MEC** (medical executive committee).
- **MFA** (multi-factor authentication). **MFN** (master file notification).
- **Midnight census**: patients in beds at the midnight (often 23:59) snapshot.
- **Minimum necessary**: HIPAA standard for non-treatment uses.
- **MLLP** (Minimal Lower Layer Protocol): start 0x0B, end 0x1C 0x0D.
- **MOON** (Medicare Outpatient Observation Notice): for observation over 24 hours, within 36 hours.
- **MPPS** (Modality Performed Procedure Step). **MWL** (Modality Worklist).
- **MRG**: merge segment (MRG-1 patient, MRG-3 account, MRG-5 visit).
- **MRN** (medical record number): KVMC 8 digits, authority `KVH`.
- **MSA**: acknowledgment segment (MSA-1 code, MSA-2 control ID).
- **MSE** (medical screening examination): what "seen" means in LWBS.
- **MSH-7 / MSH-9 / MSH-10 / MSH-11**: message time / type / control ID / processing ID (P, T, D).
- **MTP** (massive transfusion protocol). **MTS** (Manchester Triage System).

### N
- **NAC** (network access control).
- **NDC** (National Drug Code): billed as 11 digits. **NDJSON**: newline-delimited JSON.
- **NEDOCS** (National Emergency Department Overcrowding Scale): crowding score, usually displayed 0 to 200. **NDNQI** (National Database of Nursing Quality Indicators): proprietary nursing-quality benchmarking.
- **NEMSIS** (National EMS Information System). **NHAMCS**: CDC ED survey.
- **NFPA 99 / NFPA 110**: health care facilities code / emergency power.
- **NHSN** (National Healthcare Safety Network): CDC infection and capacity reporting.
- **NIS2**: EU cybersecurity directive. **NIST CSF**: framework, version 2.0.
- **NPI** (National Provider Identifier): 10 digits, Luhn check with prefix 80840; synthetic NPIs must fail it.
- **NPU**: bed status segment (NPU-1 location, NPU-2 status, table 0116).
- **NTE**: notes segment.

### O
- **O/E** (observed to expected).
- **OBR / OBX**: request and result segments; OBR-25 and OBX-11 result status (P, F, C).
- **Observation**: outpatient status in a bed; PV1-2 has no standard value for it.
- **OCR** (Office for Civil Rights): HIPAA enforcer.
- **Offload time** (wall time): ambulance arrival to handover.
- **OP-18 / OP-22**: CMS ED median time / LWBS measures.
- **OQR / IQR**: CMS outpatient / inpatient quality reporting programmes.
- **ORC-1**: order control (NW new, CA cancel request, OC cancelled, DC discontinue, SC status, RE results). **ORC-30**: `VO` verbal, `PH` telephone.
- **ORM / OML / OMG / OMI / OMP**: order messages. **ORU**: results (R01); device alerts ORU^R40.
- **Overlay**: two people's data in one MRN; worst identity error.

### P
- **PACS** (picture archiving and communication system). **VNA** (vendor neutral archive).
- **PACU** (post-anesthesia care unit); **PACU hold**.
- **PAR level** (periodic automatic replenishment).
- **PAT** (pre-admission testing).
- **Patient class** (PV1-2, table 0004): common values E, I, O, P (preadmit), R (recurring), B (obstetrics); observation is local.
- **Patient days**: sum of midnight censuses.
- **PCD-01 / PCD-04**: IHE device observation / alert transactions.
- **PCR / ePCR** (patient care report): EMS record.
- **PCU** (progressive care unit): step-down; KVMC `3E`.
- **PD1-12** (protection indicator). **PV1-16** (VIP indicator).
- **PDMP** (prescription drug monitoring program).
- **PEEP** (positive end-expiratory pressure).
- **PHI** (protected health information).
- **Physician advisor**: second-level status reviewer.
- **PIT** (provider in triage).
- **PIX / PDQ**: IHE identity cross-reference / demographics query.
- **PM** (preventive maintenance).
- **POCT / POCT1-A**: point-of-care testing / its connectivity standard.
- **PPR** (patient-provider relationship): Oracle Health access concept.
- **PPV** (positive predictive value).
- **Preference card**: surgeon's supply and set-up list.
- **Presence**: nurse call state when a caregiver is in the room.
- **Production**: InterSystems (HealthShare, IRIS) integration configuration holding its business services, processes and operations. **Processing ID**: MSH-11.
- **Pseudo-location**: non-bed location code (`WR`, hallway, `RP`).
- **PSI** (patient safety indicator).
- **Pull-to-full** (direct bedding).
- **PV1-3 / PV1-19 / PV1-36 / PV1-44 / PV1-45**: location / visit number / discharge disposition / admit time / discharge time. **PV2-38**: mode of arrival (table 0430).

### Q-R
- **QC queue**: PACS holding area for unmatched studies.
- **QHIN** (Qualified Health Information Network) under **TEFCA**.
- **Quick registration**: minimal ED registration; full details follow in A08s.
- **R4 / R4B / R5 / R6**: FHIR releases.
- **RCA** (root cause analysis).
- **RDE / RDS / RAS / RGV**: pharmacy order, dispense, administration, give messages; **RXO, RXE, RXD, RXG, RXA, RXR** segments.
- **Read-back**: documented confirmation of a critical value.
- **Reassociation**: matching 835 to EFT.
- **Reflex test**: lab-added test.
- **REH** (rural emergency hospital): since 2023.
- **Revenue code**: NUBC 4-digit department code (0450 emergency room).
- **RIS** (radiology information system).
- **ROI** (release of information).
- **ROL**: role segment.
- **RRT** (rapid response team).
- **RTDC** (Real-Time Demand Capacity): IHI method.
- **RTLS** (real-time location system).
- **RTO** (recovery-time objective).
- **RxNorm / RXCUI**: normalized drug names / IDs.

### S
- **SBOM** (software bill of materials); **Section 524B**: FD&C cyber-device provision.
- **SCH**: scheduling segment.
- **Scope**: OAuth permission string (`patient/Observation.rs`).
- **SEP-1**: CMS sepsis bundle measure.
- **Shadow mode**: running an alert silently to measure it.
- **SIEM / SOC**: security event platform / security operations centre.
- **SIR** (standardized infection ratio): NHSN observed / predicted infections; 1.0 = as expected.
- **Silence detection**: alerting on volume below baseline.
- **SIU**: scheduling messages (S12 book, S13, S14, S15 cancel, S26 no-show).
- **SMART**: OAuth 2.0 app launch profile (EHR or standalone).
- **SMAT / Thread / TPS / Xlate**: Cloverleaf saved messages / connection / Tcl procedure / translation.
- **Snooping**: viewing a record without a work reason.
- **SNF** (skilled nursing facility). **SNOMED CT**.
- **SOP class / UID / presentation context / storage commitment**: DICOM object type / identifier / negotiated syntax / archive confirmation.
- **SPD** (sterile processing department).
- **SPM**: specimen segment (SPM-17 collected, SPM-18 received, SPM-21 reject reason).
- **SSO** (single sign-on). **VDI** (virtual desktop infrastructure).
- **Staffing grid**: census-to-staff table.
- **Stat clean / terminal clean**: priority clean / full disinfection.
- **STEMI** (ST-elevation myocardial infarction).
- **SUD** (substance use disorder).
- **Subscription / SubscriptionTopic**: FHIR push notifications.
- **SVAP** (Standards Version Advancement Process).
- **Swing bed**: acute or skilled bed in a small hospital.
- **Syndromic surveillance feed**: filtered ADT to public health.

### T
- **TAT** (turnaround time): state both endpoints.
- **Telemetry**: continuous remote ECG on a floor unit.
- **Temporary patient**: placeholder in a cabinet or ancillary system when ADT is down.
- **TJC** (The Joint Commission): National Performance Goals replaced NPSGs from 1 January 2026.
- **TQ1**: timing segment (TQ1-9 priority).
- **Tracer**: surveyor following one patient's path.
- **Tracking board**: live ED grid.
- **Treatment relationship**: link that explains an access.
- **Trigger event**: MSH-9 component 2 (A04, O01, R01).
- **Turnover / turnaround (OR)**: out-to-in / close-to-incision.
- **Two-midnight rule**: inpatient generally appropriate when care spans two midnights (42 CFR 412.3; admissions from 1 October 2013).
- **TXA**: document header segment.
- **Type of bill**: 4-character UB-04 code (0131); last digit frequency (1, 7, 8).

### U-Z
- **UB-04**: institutional claim form whose codes fill PV1-4, PV1-14, PV1-36.
- **UDI** (Unique Device Identifier).
- **UL 1069**: nurse call safety standard.
- **Unvalidated data**: device values not yet confirmed by a nurse.
- **UR** (utilization review).
- **US Core / USCDI**: US FHIR profiles / required data elements.
- **USP 797 / 800**: sterile compounding / hazardous drugs.
- **UWB** (ultra-wideband): sub-metre location.
- **VBP** (Value-Based Purchasing): 2% withhold.
- **Virtual nursing / virtual sitting**: remote RN work / camera observation.
- **VLAN** (virtual LAN).
- **VXU**: immunization message (V04).
- **Westgard rules**: lab QC rules.
- **WMTS** (Wireless Medical Telemetry Service): 608-614, 1395-1400, 1427-1432 MHz.
- **WOW** (workstation on wheels): `KV-4W-WOW07`.
- **X12**: US administrative EDI (ISA / GS / ST envelopes).
- **Z-segment**: site-defined segment.
- **Zombie visit**: open visit whose closing event was missed.

## 18. Pitfalls and realism rules

- Never quote a metric name without its definition; never compare two sites' values without asking the section 12 questions.
- Never present the KVMC baseline as a national benchmark.
- Use EVN-6 (then EVN-2) for clock points, never MSH-7; measure back-entry and queue-flush lags separately.
- Exclude `ZZTEST` patients, `MSH-11 = T` or `D` messages, A11-cancelled visits, and annotate downtime windows before computing any rate.
- Medians and 90th percentiles for intervals; means only for counts and rates.
- Readmissions: say all-cause or unplanned. Revenue: say charges delayed, not revenue lost. OR minutes: not cost savings.
- Do not cite an NPSG number as current (replaced by National Performance Goals from 2026).

## 19. Sources

Derived from the skill's own reference files; national figures are as cited there (CDC NHAMCS 2022, HCUP 2020, Leuchter 2025, Janke 2022, Drew 2014, Joint Commission Sentinel Event Alert 50, Childers and Maggard-Gibbons 2018, CMS measure specifications, 2026 AHA/ASA stroke guideline, Leapfrog BCMA standard, HHS Cybersecurity Performance Goals). The HCAHPS call-button change is from `devices-nursecall-rtls.md` (NRC Health 2025 survey crosswalk). MS-DRG v44 for FY 2027 discharges is from a search summary of CMS pages (not opened).

- [HL7 v2.5.1 OBX segment (hl7.eu)](https://www.hl7.eu/refactored/segOBX.html): OBX-14 is the physiologically relevant time (specimen collection for specimen tests); OBX-19 is the analysis time.
