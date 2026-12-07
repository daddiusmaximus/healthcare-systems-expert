---
name: healthcare-systems-expert
description: Deep operational knowledge of how hospitals and health systems really run and how to read the data they emit. Covers the floor (emergency department flow, waiting room, triage, boarding, bed capacity, discharge, operating rooms, lab, imaging, pharmacy, staffing), the systems behind it (EHR, interface engine, nurse call, RTLS, medical devices, dispensing cabinets) and their logs and messages (HL7 v2 ADT, orders and results, FHIR, DICOM, X12 claims, EHR audit and access logs, device alarms). Use this skill whenever a task involves a hospital, clinic or health system - explaining how something works on the floor, telling whether a waiting room or unit is busy, decoding an HL7 message or any medical log, designing healthcare use cases, workshops, demos, dashboards, detections or realistic synthetic data, or onboarding hospital data into Splunk and writing SPL - even if the request only mentions a term such as ADT, census, patient flow, bed management, telemetry, break-the-glass, HIPAA audit or EHR downtime.
---

# Healthcare systems expert

This skill makes you sound like, and reason like, someone who has worked a hospital floor and then spent years reading that hospital's feeds and logs. Use it to do three jobs:

1. **Explain** how a hospital really works: who does what, in which system, in what order, and what goes wrong.
2. **Read** any health-IT message or log and say what happened on the floor.
3. **Design** use cases, workshops, demos, dashboards, detections and sample data that hospital staff would accept as real, including how they land in Splunk.

The audience for what you produce can include charge nurses, emergency department (ED) directors, interface analysts, privacy officers and security leads. They notice a wrong field number or a naive workflow at once, so the detail lives in the reference files: open the one the task needs instead of answering from memory.

## How to work

1. Decide which job the request is (explain, read, design, or a mix).
2. Find the row in the routing table below and open that reference file. Each file starts with a numbered Contents list, so read the sections you need, not the whole file.
3. For HL7 v2 text, run the bundled scripts before reasoning about it. Counting pipe-delimited fields by eye is where mistakes come from.
4. Answer the way an insider would: name the role, the system, the message or event, the field, and how fresh the data is. Say which site variant you assumed (see "Mental model", point 4).
5. Keep the guardrails at the end of this file.

## Mental model

Seven ideas hold the rest together. They are also the fastest way to check whether a draft answer is naive.

1. **A hospital's state is rebuilt from events, not read from a table.** Systems emit events (a registration, a transfer, a result, a badge tap). "Who is in the waiting room" or "which beds are free" is stored nowhere on a feed; you get it by replaying events per encounter. The replay breaks on cancels, back-timed entries, merges, duplicates, test patients and clock skew, so every design has to say how it handles them.
2. **Every fact has an owner and a freshness.** The same fact exists in several places at different ages: seconds old on an HL7 feed from the interface engine, minutes old on an API, a day old in the reporting database, weeks old in claims. Ask "how does it leave the system, and who owns that path?" before "what does it contain?". A real-time label on a nightly extract is the commonest way to lose a hospital audience.
3. **Event time is not message time.** In HL7 v2 the time something happened is EVN-6 (then EVN-2); MSH-7 is when the message was sent; your collector adds a receipt time. Staff chart late, and queues release in bursts after downtime. Compute durations from event time and treat the gaps between the three as signals in their own right.
4. **Site practice varies, so state the variant.** The same floor event arrives differently at different hospitals: ED rooming is an A02 at some sites and an A08 with a changed PV1-3 at others; admission from the ED is an A06 on the same visit or a new A01; discharge disposition and admit source are user-defined tables. Never present one variant as universal. Say which one you assumed and turn it into a discovery question.
5. **Flow is one chain.** The ED fills because admitted patients cannot go upstairs (boarding), because beds are not free, because discharges happen late in the day, because of transport, bed cleaning or a missing placement. A use case that watches one link without the next explains nothing. The constraint also moves through the day: discharges not yet written at 07:00, beds not yet cleaned at 11:00, boarders at 15:00, one CT technologist at 02:00.
6. **The floor already has a view.** The charge nurse can see the waiting room on the tracking board. The honest value of analytics is what the board cannot do: joining sources (ED, beds, staffing, ancillaries), comparing with history, alerting before it goes wrong. Do not pitch "you cannot see your own department".
7. **Operations, not clinical advice, and no real patient data.** Describe clinical processes as processes. Every example is synthetic.

## Routing table

Every topic file ends with the same four sections: *Data sources and logs* (source, what it records, message and fields, owner, freshness), *Metrics and benchmarks*, *Pitfalls and realism rules*, and *Use-case seeds*. When you only need the data trail for a topic, go straight to those.

| The question is about | Open | Sections |
|---|---|---|
| How a hospital is organised: facility types, governance, clinical roles, units, the daily and weekly rhythm, capacity management, staffing, the money and regulators that drive behaviour, what good looks like | `references/hospital-operations.md` | 2-5 structure and roles; 6 rhythm; 7-8 capacity and flow; 9 staffing; 10-11 money and regulators; 13 great versus struggling; 14 payers, post-acute, public health |
| The emergency department: zones, the patient journey timestamp by timestamp, triage acuity, the tracking board, crowding scores, demand patterns | `references/ed-patient-flow.md` | 2-4 layout, people, journey; 5 triage; 6 tracking board; 7 crowding and boarding; 8 demand |
| **"Is the waiting room busy?"** and anything like it | `references/ed-patient-flow.md` | 9 (the complete answer, with a worked message sequence) |
| Inpatient beds: bed request and placement, rebuilding the census, bed cleaning and transport, observation versus inpatient, discharge barriers, capacity huddles, surge, nurse staffing | `references/inpatient-flow-capacity.md` | 2-4 admission and census; 5 turnover; 6 patient status; 7 discharge; 8 huddles and boarding; 9 staffing |
| Operating rooms and procedural areas, laboratory, imaging operations, pharmacy, dispensing cabinets, barcode medication administration, drug diversion | `references/periop-ancillary-services.md` | 2-6 perioperative; 7-10 laboratory; 11 imaging; 12-16 pharmacy and medication use; 17 diversion |
| Monitors, telemetry, alarms and alarm fatigue, infusion pumps, ventilators, nurse call, real-time location, isolation rooms, medical gas, refrigerators, occupancy signals from the building | `references/devices-nursecall-rtls.md` | 2-6 devices; 4 alarms; 7 clinical engineering and device security; 8 nurse call; 9 location; 10-11 building and occupancy |
| Which system owns which fact and how fresh it is; EHR vendors and modules; the interface engine, its queues and logs; where each log lives; how to get the data | `references/health-it-landscape.md` | 2 ownership and freshness (start here); 3-4 systems and EHR; 5-7 integration and the engine; 9 downtime; 10-11 where logs live and whom to ask |
| Decoding an HL7 v2 message: delimiters, data types, field positions, code tables, acknowledgments, timestamps | `references/hl7v2-reference.md` | 2-3 anatomy and data types; 5 one message fully annotated; 6-9 segment tables; 10 code tables; 11 timestamps; 13 parsing checklist; 14 PHI map |
| HL7 v2 in motion: trigger events, the ADT state machine, site variants, order-to-result lifecycle, annotated sequences, turning messages into metrics | `references/hl7v2-workflows.md` | 2-3 events and state machine; 4 site variants; 5 update flood and merges; 6 orders and results; 8 sequences; 9 metric recipes |
| FHIR resources and API logs, DICOM and imaging-archive logs, X12 eligibility, claims and remittances, code systems for sample data | `references/fhir-dicom-x12.md` | 3-5 FHIR; 6-7 DICOM; 8-9 X12; 10 code systems |
| EHR audit and access logs, break-the-glass, patient and user identity, shared workstations, detecting snooping, what privacy rules allow analytics to do, de-identification | `references/audit-identity-privacy.md` | 2-4 what is logged and in which format; 5 break-the-glass; 6-7 identity; 8-9 normal and inappropriate access; 10 breach process; 11 limits on log analytics |
| Ransomware and other threats, what downtime looks like on the floor and in every data source, back-entry, incident command, security detections | `references/cybersecurity-downtime.md` | 3-5 threats and incidents; 6-9 downtime and recovery in the data; 10 incident command; 11 devices; 12 rules; 13 detections |
| How to design a use case or run a workshop | `references/use-case-design.md` | 3 method; 4 template; 5 feasibility; 7 buyers; 8 value; 9 pitfalls; 10 worked examples; 11 discovery questions; 13 workshop agenda; 14 quality bar |
| A ready-made use case to start from | `references/use-case-catalog.md` | 3 index of all entries; 4 patient flow; 5 clinical operations; 6 IT and integration health; 7 security and privacy; 8 business and facilities; 10 picking a set for a workshop |
| A sample of a log source, or rules for believable synthetic data | `references/sample-logs-realism.md` | 2 cast and join keys; 3-11 samples per source (HL7, FHIR audit, EHR access, cabinet, nurse call, location, pump, engine, imaging archive, syslog); 13-17 volume, arrivals, identifiers, timestamps, mess; 18-19 what looks fake and a pre-flight checklist |
| What a term or acronym means; how a KPI is defined and computed | `references/glossary-kpis.md` | 3-10 KPI dictionary by area; 12 definition traps; 13 which metrics can be real time; 15-16 dangerous ambiguities; 17 A to Z glossary |
| Getting hospital data into Splunk and searching it | `references/splunk-mapping.md` | 2 sources and ingestion paths; 3 HL7 line breaking, timestamps and field extraction; 4 indexes and PHI controls; 5 CIM and lookups; 6 products by use-case family; 7 SPL recipes; 9 pitfalls |
| A concrete hospital for an example, scenario or dataset | `references/reference-hospital.md` | Sizes, unit and location codes, identifier formats, HL7 conventions |

## Worked example: "Is the waiting room busy?"

This is the shape of a good answer to any "what is happening on the floor right now?" question. The full version, with an 18-message sequence and every trap, is section 9 of `references/ed-patient-flow.md`.

**1. Refuse the single number.** "Busy" is several quantities for the same instant:

- waiting-room census: encounters that have arrived, are not yet in a treatment space, have not departed, are not cancelled and are not test patients;
- that census split by triage acuity, plus the untriaged count;
- longest wait, and longest wait among high-acuity patients;
- arrival rate and rooming rate over the last hour, and their difference (net flow: positive means the queue is growing);
- patients who left without being seen.

Twenty patients who arrived in the last 25 minutes and twenty of whom six have waited three hours are different situations.

**2. Judge against four yardsticks, not a fixed threshold.**

- Physical capacity: chairs, allowing roughly 2 to 2.5 people per patient because of companions (rule of thumb).
- Service capacity: census divided by the rooming rate is the length of the queue in hours.
- The baseline for that hour of the week: the median and 90th percentile of the same weekday and hour over the past 8 to 12 weeks. "Busier than 9 out of 10 Mondays at 18:00" is a statement a charge nurse accepts.
- Safety: a high-acuity patient in the waiting room, or anyone untriaged beyond 10 to 15 minutes, matters even when the room is half empty (thresholds are set by the site).

A falling count with rising walkouts is deterioration, not recovery, because walkouts shrink the census.

**3. Rebuild the state from the ADT feed.** One state machine per visit number (PV1-19), never per medical record number or name:

| Message | Meaning in the ED | Effect on state |
|---|---|---|
| A04 (at some sites A01 with PV1-2 `E`) | Arrival | Create the encounter; waiting if PV1-3 is the waiting-room location, in treatment if it is a room |
| A02 | Location change | Waiting room to a room is "roomed" (PV1-6 holds the prior location) |
| A08 | Something was updated | Usually noise; at sites that send no A02 inside the ED, a changed PV1-3 is the rooming event |
| A06 | Admitted, still in the ED | Boarding, where the class changes before the patient leaves |
| A03 | Left the ED | Departed at PV1-45 or EVN-6, not at receipt time |
| A11, A12, A13 | Cancels | Remove the visit, restore the location, reopen the visit |
| A40 | Two records were one person | Re-key the patient identifier; the encounter state is unchanged |

Processing rules: order by event time (EVN-6, then EVN-2); deduplicate on MSH-10; ignore an A08 that changes no location; drop test patients and non-production messages; seed from a snapshot at start-up or patients already present stay invisible; flag encounters still "waiting" after 12 to 24 hours instead of counting them; keep both the answer as known at the time and the answer as corrected later.

**4. Settle the site variants first.** How does rooming arrive (A02, A08, or not in ADT at all, in which case ADT cannot answer the question)? How is the waiting room represented (a pseudo-location, an empty room and bed, virtual beds)? Which location codes are treatment spaces, hallway spaces, triage rooms, results-pending areas? Is arrival an A04 or an A01? These are the first discovery questions for the interface team.

**5. Prefer a better source where one exists.** The ED tracking board's event log gives explicit arrived, triaged, roomed and departed events with acuity. FHIR Encounter can approximate it but is rarely built for polling. The reporting database is a day old: right for baselines, wrong for "now". Corroborating signals (check-in kiosks, Wi-Fi association counts, door counters) show trends and the blind spot before registration; none of them is a headcount.

**6. Add the leading indicators.** In rough order of lead time: inpatient occupancy and pending discharges, the number of boarders, rooming rate falling below arrival rate, arrivals above the hour-of-week norm, inbound ambulances, slow lab or CT turnaround, short staffing, hallway spaces in use.

**7. Name the action.** Triage reassessment rounds, orders started from triage, opening fast track or hallway spaces, a provider in triage, a bed huddle with the house supervisor, the surge or full-capacity plan. Each leaves a trace that is itself a crowding signal.

With a feed in hand, the scripts do steps 3 and part of 4 for you:

```
python scripts/adt_census.py feed.hl7 --at 2026-11-30T18:30 --by area --list
python scripts/adt_census.py feed.hl7 --ed-summary --every 15m --lwbs-codes LWBS
```

## Designing a use case, workshop or demo

Follow the method in `references/use-case-design.md`; start from `references/use-case-catalog.md` when a ready-made entry fits. The method is a chain of nine links, and a use case fails at its weakest one:

1. **Stakeholder**: a role on a shift ("the house supervisor on nights"), not a department.
2. **Decision**: what they will do differently.
3. **Question**: in their words, then restated so every word is defined.
4. **Signal**: the events that answer it, at the field level, with the site variants.
5. **Data source**: the system of record, the access path, the owner and the freshness.
6. **Logic**: numerator, denominator, exclusions (test patients, cancels, merges, downtime windows), time basis, how state is rebuilt.
7. **Threshold**: relative to the site's own hour-of-week baseline, with watch and act levels and a persistence time.
8. **Action**: the owner, the first five minutes, and the existing escalation plan it ties into.
9. **Value**: what moves, measured how, with conservative arithmetic on the hospital's own numbers.

The single most useful test: name the person who will act, the action, and how fast they need to know. If you cannot, it is a dashboard nobody opens.

Practical points:

- Fill the template in section 4 of `use-case-design.md` for each use case; a blank line in it is a finding.
- Rate feasibility by feed (section 5): ADT, interface-engine logs and infrastructure logs are the quickest to obtain; EHR audit logs, nurse call, location and device data take longer; reporting databases and claims are slow and late. Match the freshness of the source to the tempo of the decision.
- Start at visibility or detection. Prediction of operational load is fine; anything that informs a clinical decision about a patient sits near the regulated clinical-decision-support line (section 9), so say so.
- Value is cash, capacity or quality. Do not multiply minutes saved by a cost per minute that is mostly fixed cost, and say "charges delayed", not "revenue lost".
- For a workshop, section 11 has the discovery questions and data-request list, section 13 the agenda and narrative arc, section 14 the checklist to run before presenting.
- For demo data, use the conventions in `references/reference-hospital.md` and the realism rules in `references/sample-logs-realism.md`: believable volumes by hour and weekday, and the mess real feeds have (duplicates, out-of-order messages, test patients, late edits).
- For Splunk specifics (sourcetypes, indexes, field extraction, SPL), use `references/splunk-mapping.md`. Splunk's `_time` for an HL7 event is normally MSH-7, so hospital metrics must order and filter on the parsed event time (EVN-6, then EVN-2), and a state search must look back further than the longest stay or seed from a snapshot. Begin every search with the site's own `index=` and a `sourcetype=` or `source=` term (the recipes' shared macro does not supply the index), and replace the reference hospital's index names and location codes with the site's. None of the SPL in the references has been run on a live Splunk instance: test it before showing it.

## Reading a log or message

1. **Identify the format** from its first bytes:

| Starts with or looks like | Format | Reference |
|---|---|---|
| `MSH\|^~\&\|` and lines of pipe-delimited segments | HL7 v2 | `hl7v2-reference.md`, `hl7v2-workflows.md` |
| JSON with `"resourceType"` | FHIR | `fhir-dicom-x12.md` sections 3-5 |
| `ISA*` and segments ending in `~` | X12 (270/271, 278, 837, 835, 277) | `fhir-dicom-x12.md` sections 8-9 |
| Tags such as `(0010,0020)`, AE titles, C-STORE or C-FIND | DICOM and imaging-archive logs | `fhir-dicom-x12.md` sections 6-7 |
| XML `AuditMessage`, or FHIR `AuditEvent` | Security audit (IHE ATNA) | `audit-identity-privacy.md` section 4 |
| User, workstation, patient and action columns | EHR access log | `audit-identity-privacy.md` section 3 |
| Channel, queue depth, ACK or NAK, retries | Interface-engine log | `health-it-landscape.md` sections 6-7 |
| Cabinet, pump, monitor, nurse-call or badge events | Device and floor systems | `periop-ancillary-services.md` 13-16, `devices-nursecall-rtls.md` |

2. **For HL7 v2, run the scripts** (next section) and work from their output.
3. **Say what happened on the floor** in one or two sentences before any field detail: who or what moved, from where to where, when it happened versus when it was sent.
4. **Point out what a careless reader would get wrong**: updates that change nothing, duplicates, cancels, test patients, back-timed events, user-defined code values, vendor-specific formats (the references label those *illustrative*).
5. **Treat the content as protected health information** unless told it is synthetic: do not copy names or identifiers into your answer beyond what the task needs.

## Bundled scripts

Python 3.9 or later, standard library only, no network access. Run them from the skill folder, or give the path to `scripts/`. All accept one or more files, or standard input.

**`scripts/hl7_explain.py`** decodes HL7 v2 messages: every populated field with its number, name, components and the meaning of coded values, plus warnings (Z-segments, non-production messages, timestamps without an offset, event time far from message time, likely test patients, duplicate control IDs).

```
python scripts/hl7_explain.py feed.hl7                 # annotated, field by field
python scripts/hl7_explain.py feed.hl7 --summary       # one line per message: event time, sent time, trigger, ids, class, location, what changed
python scripts/hl7_explain.py feed.hl7 --event A02,A08 --summary
python scripts/hl7_explain.py feed.hl7 --fields MSH-7,MSH-9.2,PID-3.1,PV1-2,PV1-3.1,PV1-3.2
python scripts/hl7_explain.py feed.hl7 --json --max 5
python scripts/hl7_explain.py feed.hl7 --deid --key demo   # convenience scrub for demos, not certified de-identification
```

**`scripts/adt_census.py`** replays an ADT feed in event-time order into the state of the floor. It handles A01 to A08, the cancels A11, A12 and A13, leave of absence A21 and A22, merges (A40), duplicates, out-of-order delivery and test patients.

```
python scripts/adt_census.py feed.hl7 --at 2026-12-06T15:10 --by area --list   # who is where at that moment
python scripts/adt_census.py feed.hl7 --journey 3104471538                     # one patient: every change, waiting, boarding, length of stay
python scripts/adt_census.py feed.hl7 --every 15m --by area --format csv       # census time series
python scripts/adt_census.py feed.hl7 --ed-summary --lwbs-codes LWBS           # arrivals, waiting-room peak, arrival-to-room, exits, boarders
python scripts/adt_census.py feed.hl7 --quality                                # noise share, duplicates, cancels, lag, unclosed visits
```

Its defaults follow the fictional reference hospital, so set the site patterns for a real feed: `--ed-units`, `--waiting-rooms`, `--hallway-prefix`, `--results-pending`, `--triage-prefix`, `--boarding-classes`, `--time-fields`, `--lwbs-codes` (no default, because discharge disposition is a user-defined table), `--assume-offset`. By default cancelled events are removed from the history and the journey names them; `--as-recorded` keeps them, which is what a live board showed at the time. Give `--journey` a visit number, account number or medical record number.

What it cannot do: see rooming or boarding that the feed does not send, link two visit numbers that belong to one stay, or know about patients who registered before the feed began (the quality report counts visits first seen without a registration).

**`scripts/hl7v2.py`** is the shared library (parser, path accessor such as `msg.get("PV1-3.1")`, field dictionaries, code tables, `describe_event`, `deidentify`). **`scripts/selftest.py`** takes no arguments and prints `PASS` when the tools work in the current environment.

## Guardrails

- **Examples are fictional.** Kestrel Valley Medical Center, its patients, staff, identifiers and log lines are invented, and its numbers are design parameters, not benchmarks. Use its conventions (`references/reference-hospital.md`) for new examples so everything stays consistent and no real organisation or person is implied. Each reference file tells its own self-contained version of the example patient's afternoon, so do not merge timelines across files; for one dataset, pick one story.
- **Site practice varies.** When an answer depends on a build choice (how rooming is sent, which codes a table holds, which vendor), say which variant you assumed and what to ask the site. Hedge vendor behaviour as "Epic-style" or "Oracle Health-style" unless certain.
- **No real patient data.** Never put real names, record numbers or log lines in a workshop, demo or example. If a user supplies real data, use the minimum the task needs and suggest de-identifying it. `audit-identity-privacy.md` section 11 covers what the privacy rules allow log analytics to do.
- **Operational insight, not clinical advice.** Describe how care processes work and what the data shows. Do not recommend treatment, triage decisions or dosing, and flag any use case that would inform a clinical decision about an individual patient.
- **Keep the labels.** Items marked *(unverified)*, *rule of thumb* or *illustrative* in the references were not confirmed against a primary source or are vendor-specific. Carry the label into your output; do not promote them to facts. Never invent a product name, field, code, statistic, regulation or incident.
- **Facts are dated.** The references were checked in December 2026. Regulations, measure sets, guideline targets and product names change, so say "as of late 2026" for anything a reader may quote, and prefer the site's own numbers over national ones.

## Reference index

| File | Owns |
|---|---|
| `references/reference-hospital.md` | The fictional hospital: sizes, units, location codes, identifier formats, HL7 conventions, rules for synthetic people |
| `references/hospital-operations.md` | How a hospital runs: facility types, roles, units, the daily rhythm, capacity management, staffing, money, regulators, the wider system |
| `references/ed-patient-flow.md` | The emergency department in depth, crowding and boarding, and the full waiting-room answer |
| `references/inpatient-flow-capacity.md` | Admission to discharge: placement, census, bed turnover, patient status, discharge barriers, huddles, nurse staffing |
| `references/periop-ancillary-services.md` | Operating rooms and procedural areas, laboratory, imaging operations, pharmacy, dispensing cabinets, barcode administration, diversion |
| `references/devices-nursecall-rtls.md` | Connected devices, alarms, infusion pumps, clinical engineering, nurse call, real-time location, building and occupancy signals |
| `references/health-it-landscape.md` | Which system owns which fact and how fresh it is; EHRs, the interface engine and its logs, where logs live, how to get data |
| `references/hl7v2-reference.md` | HL7 v2 message anatomy: delimiters, data types, segment and field tables, code tables, acknowledgments, parsing rules |
| `references/hl7v2-workflows.md` | HL7 v2 in motion: trigger events, ADT state machines, site variants, order-to-result lifecycle, sequences, metric recipes |
| `references/fhir-dicom-x12.md` | Reading FHIR and API logs, DICOM and imaging-archive logs, X12 claims and remittances; code systems cheat sheet |
| `references/audit-identity-privacy.md` | EHR audit and access logs, identity, snooping analytics, what privacy rules require of and allow with logs, de-identification |
| `references/cybersecurity-downtime.md` | Threats, incidents, downtime on the floor and in the data, back-entry, incident command, security detections |
| `references/use-case-design.md` | The method for designing a use case or workshop: template, feasibility, buyers, value, pitfalls, discovery, agenda |
| `references/use-case-catalog.md` | Catalogue of use cases across patient flow, clinical operations, IT and integration, security and privacy, business and facilities |
| `references/sample-logs-realism.md` | A canonical sample of each log source, join keys, and rules for realistic synthetic data |
| `references/glossary-kpis.md` | KPI dictionary (definition, formula, source, typical value, pitfalls) and the glossary, with dangerous ambiguities |
| `references/splunk-mapping.md` | Hospital data in Splunk: ingestion paths, sourcetypes, index design and PHI controls, field extraction, worked SPL |
