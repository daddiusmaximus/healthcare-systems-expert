# Use-case catalogue: 50 hospital use cases from data the hospital already has

> **When to read this:** when you need ideas or a starting point: "give me use cases for a hospital COO", "what can we do with an ADT feed?", "what would a health-system CISO care about?", "pick three demos for a mixed audience". Scan the index, open the entries that fit, then expand the chosen one with the full template in `use-case-design.md`. Every entry names the exact event or field, its owner and its freshness, and points to the reference file that holds the detail.

## Contents
1. How to use this catalogue
2. Rules every entry obeys
3. Index
4. Patient flow (PF-01 to PF-10)
5. Clinical operations (CO-01 to CO-12)
6. IT and integration health (IT-01 to IT-09)
7. Security and privacy (SEC-01 to SEC-10)
8. Business and facilities (BF-01 to BF-09)
9. Also worth considering (one-liners)
10. Picking a set for a workshop
11. Mapping onto a search platform (Splunk)
12. Pitfalls and realism rules
13. Sources

## 1. How to use this catalogue

1. Scan the index for the audience's role and the feeds the hospital says it has. Lead with tier 1 (an ADT copy from the interface engine, engine metrics, identity and infrastructure logs): those start in days to weeks.
2. Open the entry. Each has the same fields: who cares, the question in their words, the data (event, field, system, owner, freshness), a logic sketch, the action, honest value, and difficulty (feasibility tier 1 to 4 and maturity rung, both as defined in `use-case-design.md` sections 5 and 6).
3. Expand it with the template in `use-case-design.md` section 4, check it against the quality bar in section 14, and build synthetic data on Kestrel Valley Medical Center (KVMC, `reference-hospital.md`).
4. Do not promise more than the "Data" line supports. Where a fact is only in a nightly reporting database, the entry says so; do not relabel it real time.

Maturity rungs: 1 visibility, 2 detection, 3 diagnosis, 4 prediction, 5 automation. Feasibility tiers: 1 existing feed, seconds, weeks to first data; 2 orders and results, EHR audit, nurse call, RTLS, device servers; 3 EHR reporting database and staffing systems, nightly; 4 claims, registries, surveys, days to months. "Fit" is workshop fit: how well the case demonstrates with synthetic data.

## 2. Rules every entry obeys

- **State from events.** Nothing in a hospital stores "who is waiting" or "which beds are free". Rebuild state by replaying events per visit (PV1-19), ordered on event time (EVN-6, then EVN-2), never on send time (MSH-7) or index time. Look back further than the longest stay, or seed from a snapshot. `scripts/adt_census.py` does this for ADT; `scripts/hl7_explain.py` annotates any message.
- **Standard exclusions.** Test patients (surname `ZZTEST`, and MSH-11 other than `P`), cancels (A11 cancel visit, A12 cancel transfer, A13 cancel discharge), merges (A40), duplicates after resends (dedupe on MSH-10, and on visit plus trigger plus EVN-6 because a resend can carry a new control ID), and downtime windows. An A08 after a discharge never puts a patient back into a census.
- **Site variants.** ED rooming arrives as A02 at some sites and as A08 with a changed PV1-3 at others; ED-to-inpatient admission as A06 at some and a new A01 at others. Ask before building.
- **What ADT does not carry.** Bed cleaning status (that is the bed-management or environmental services (EVS) system; A20 exists but is rarely sent), triage acuity (Emergency Severity Index, ESI, lives in the ED tracking board), reliable diagnoses, staffing, and observation status as a standard PV1-2 value (it is a local code).
- **Thresholds are relative.** Hour-of-week baselines over 8 to 12 weeks, watch and act levels, a persistence window, holidays and downtime removed. Tie the act level to the site's existing surge or escalation plan.
- **Operations, not clinical decisions.** No entry scores an individual patient's clinical risk. If a design drifts there, stop and refer it to the CMIO (chief medical information officer) and the clinical decision support committee (`use-case-design.md` section 9).
- **PHI (protected health information) on displays.** Counts, rooms and wait bands on boards; names only inside the EHR. Engine logs and search indexes that hold HL7 bodies are PHI stores.
- **Staff data.** Never rank individual nurses or technicians on dashboards; aggregate by unit and hour. Staff-level views exist only in investigations with HR process (diversion, privacy).

## 3. Index

| ID | Use case | Who asks | Primary data | Tier | Rung | Fit |
|---|---|---|---|---|---|---|
| PF-01 | Is the ED waiting room busy? | ED charge nurse | ADT (PV1-3 `WR`) | 1 | 1-2 | High |
| PF-02 | Who has waited too long for triage or a room? | Triage nurse, ED nurse manager | Tracking-board events plus ADT | 2 | 2 | Medium |
| PF-03 | ED boarders now and boarding hours | House supervisor | ADT class or admit order | 1-2 | 1-2 | High |
| PF-04 | Why did walkouts (LWBS) spike? | ED medical director | ADT A03 PV1-36, turnaround, staffing | 1-3 | 3 | High |
| PF-05 | Are ambulances stuck on the wall? | EMS liaison, ED director | EMS records, PV2-38 | 3 | 1-2 | Medium |
| PF-06 | Readiness for the CMS ECAT measure | ED quality director | Tracking board, ADT, orders | 2-3 | 1 | Medium |
| PF-07 | Will we have beds at 14:00? | House supervisor, bed huddle | ADT replay, discharge orders, OR schedule | 1-3 | 1-4 | High |
| PF-08 | Discharged on paper, still in the bed | Unit managers, case management | Discharge order, A03, bed-dirty, transport | 2 | 1-3 | High |
| PF-09 | Hidden capacity: dirty, blocked and idle-clean beds | COO, EVS director | Bed-management and EVS events | 2 | 1-2 | High |
| PF-10 | Observation hours past target | Utilization review manager | ADT class (local obs code), orders | 1-3 | 2 | Medium |
| CO-01 | First-case on-time starts | Perioperative director | Case tracking, SIU schedule | 2-3 | 1-3 | Medium |
| CO-02 | What makes turnovers slow? | Perioperative director | Case tracking, EVS, tray scans | 2 | 3 | Medium |
| CO-03 | Will the OR back up into PACU? | OR charge nurse, house supervisor | Case tracking, PACU events, bed requests | 2 | 2 | Medium |
| CO-04 | Where is lab turnaround lost? | Lab director, ED director | ORM/ORU timestamps | 2 | 1-3 | High |
| CO-05 | Were critical results called in time? | Lab quality lead | ORU OBX-8 `HH`/`LL`, LIS call log | 2 | 2 | Medium |
| CO-06 | Unread imaging backlog and ED CT pace | Radiology operations director | RIS status, ORU, MPPS | 2 | 1-2 | Medium |
| CO-07 | Override rate: staffing problem or outage? | Director of pharmacy | Cabinet transactions, verification queue, engine status | 2 | 3 | High |
| CO-08 | Controlled-substance diversion surveillance | Diversion specialist | Cabinet, eMAR, ADT, time clock | 2-3 | 2 | Medium (handle carefully) |
| CO-09 | Where is barcode scanning worked around? | Medication safety officer | eMAR/BCMA audit | 3 | 2 | Low |
| CO-10 | Are pumps running outside the drug library? | Pharmacy informatics lead | Pump server | 2 | 1-2 | Medium |
| CO-11 | Which alarms drive the alarm load? | Alarm committee, CNO | ORU^R40 or central-station export | 2 | 1-3 | Medium |
| CO-12 | Call-light response at night and falls | CNO, falls committee | Nurse-call log, ADT census | 2 | 1-3 | Medium |
| IT-01 | Silent interface | Integration on-call | KVIE channel statistics | 1 | 2 | High |
| IT-02 | Queue backlog and drain after downtime | Integration manager | Queue depth, oldest-message age | 1 | 1-2 | High |
| IT-03 | Are results filing late in the ED? | ED director, integration | ORU OBR-22 versus engine and ACK times | 1-2 | 2 | High |
| IT-04 | Is the feed lying to me? | Interface analyst, ED informatics | EVN-2 minus EVN-6, A08 ratio, open visits | 1 | 1-2 | High |
| IT-05 | Are we in downtime anywhere? | IT on-call, nursing supervisor | Per-source volume floors, BC PC push log | 1 | 2 | High |
| IT-06 | Are clinicians waiting at log-in? | CMIO, end-user computing | SSO and virtual desktop logs | 1 | 1-2 | Medium |
| IT-07 | Label and wristband printing failures | Lab IS, nursing informatics | Print service logs | 1 | 2 | Medium |
| IT-08 | Devices out of step with ADT or off the network | Clinical engineering | Monitor gateway, pump server, ADT | 2 | 2 | Medium |
| IT-09 | FHIR API health and third-party app use | Interoperability lead | API gateway, authorization server | 1-2 | 1-2 | Medium |
| SEC-01 | Ransomware precursors, framed by clinical service | CISO, SOC | Directory, EDR, network, engine | 1 | 2-3 | High |
| SEC-02 | Help-desk social engineering | SOC lead | Help-desk, identity, remote access | 1 | 2 | High |
| SEC-03 | Vendor remote access outside window | CISO, clinical engineering | Privileged and remote access logs | 1 | 2 | Medium |
| SEC-04 | Medical devices talking where they should not | Clinical engineering, network | Firewall flows, device inventory | 1-2 | 2 | Medium |
| SEC-05 | Backup tampering | Infrastructure, SOC | Backup console | 1 | 2 | Medium |
| SEC-06 | Bulk PHI leaving through legitimate channels | CISO, privacy officer | Engine routes, warehouse queries, DICOM | 1-2 | 2 | Medium |
| SEC-07 | Patient-portal account takeover | Digital lead, SOC | Portal authentication and profile events | 1-2 | 2 | Medium |
| SEC-08 | Snooping: coworker, family, VIP, neighbour | Privacy officer | EHR access log, HR roster, ADT | 2 | 2 | High |
| SEC-09 | Terminated users still active | CISO, HR, privacy | HR feed, directory, EHR log-ins | 1-2 | 2 | High |
| SEC-10 | Break-the-glass outliers and true attribution | Privacy officer, SOC | Restricted-access log, SSO taps | 2 | 2-3 | Medium |
| BF-01 | Is a payer or the clearinghouse down? | Revenue-cycle director | X12 270/271, 999, 277CA | 1-2 | 2 | High |
| BF-02 | Denials by root cause and payer | Denials manager, CFO | X12 835 CAS | 4 | 1-3 | Medium |
| BF-03 | Charge lag by department | Revenue-cycle director | DFT^P03 FT1-4 | 2-3 | 1-2 | Medium |
| BF-04 | Staffing versus census and workload | Staffing office, unit managers | Time and attendance, ADT census | 3 | 1-3 | Medium |
| BF-05 | Where are the pumps, and can we return rentals? | Clinical engineering, supply chain | RTLS, pump server | 2 | 1-3 | High |
| BF-06 | Temperature excursions (vaccines, blood, drugs) | Pharmacy, lab, facilities | Temperature monitoring | 2 | 2 | Medium |
| BF-07 | Did the isolation room hold negative pressure? | Infection prevention, facilities | BMS pressure points, isolation status | 2 | 2 | Medium |
| BF-08 | Staff duress response by zone | Security director | RTLS duress, security dispatch | 2 | 1-2 | Medium |
| BF-09 | Diversion spillover across the system | System command center | Diversion log, ADT at sister hospitals | 1-2 | 1-3 | High |

## 4. Patient flow

### PF-01 Is the ED waiting room busy?
The commissioner's own example and the model entry; worked in full in `use-case-design.md` section 10A and `ed-patient-flow.md` section 9.
- **Who cares:** ED charge nurse, ED nurse manager, house supervisor. Tempo: minutes.
- **Question:** "Are we getting slammed?" Operationally: is the count of patients registered and not yet roomed above the 90th percentile for this hour of week, held for 15 minutes, and is the longest current wait over 60 minutes?
- **Data:** ADT from the EHR via the `KVIE` engine, seconds old. Registration A04 with PV1-3 `KVED^WR^^KVMC`, arrival time EVN-6 (PV1-44 where populated); rooming as A02, or A08 with changed PV1-3 (site variant); departure A03 (LWBS disposition in PV1-36, site code) or A11. Arrival mode PV2-38 (table 0430) where sent. Owner: integration team; registration owns content.
- **Logic:** replay per visit; waiting = class `E`, current location `WR`. Exclude `ZZTEST`, cancelled visits, ambulance patients awaiting offload (they never enter `WR`; an ambulance patient triaged to the lobby does). The results-pending lounge `RP` is not the waiting room. Longest wait = now minus EVN-6 of the A04. Pair the count with arrival rate versus rooming rate: a rising gap is the early signal.
- **Action:** charge nurse follows surge-plan step 1 (open fast track `FT1`-`FT8` early or past 22:00, start provider-in-triage, call the on-call nurse); step 2 escalates to the house supervisor.
- **Value:** LWBS rate (KVMC baseline 2.8%) and median door-to-provider (22 min), same months year over year; finance prices retained visits at contribution margin. Balancing metric: length of stay.
- **Difficulty:** tier 1, weeks; rung 1 then 2; rung 3 adds boarders, staffing and CT turnaround.
- **Traps:** quick registration then full registration (A04 then A08); walkouts sit in `WR` until someone files an A03 hours later (back-timed 10 to 40 minutes); downtime bursts; a fixed threshold fires every Monday afternoon and never at 03:00.
- **See:** `ed-patient-flow.md` sections 9 and 11; `hl7v2-workflows.md` section 9.

```
MSH|^~\&|EHR|KVMC|KVIE|KVH|20261206143207-0600||ADT^A04^ADT_A01|KV2612061432070001|P|2.5.1
EVN|A04|20261206143207-0600||||20261206143100-0600
PID|1||40718265^^^KVH^MR||HALVORSEN^DANA||19840317|F||||||||||70023318845
PV1|1|E|KVED^WR^^KVMC||||||||||||||||3104458821
```

Dana Halvorsen arrives at 14:31 (EVN-6) and is registered at 14:32 (EVN-2 and MSH-7); PV1-3 puts her in the waiting room, PV1-19 is the visit and PID-18 the account.

### PF-02 Who has waited too long for triage or a room?
- **Who cares:** triage nurse, ED charge nurse, ED nurse manager. Tempo: minutes.
- **Question:** "Is anyone sitting out there too long?" Operationally: untriaged over 15 minutes; ESI 2 not roomed after 10 to 15 minutes; ESI 3 over 2 hours without a reassessment documented (local policy sets the numbers).
- **Data:** ED tracking-board event log (triage start and end, ESI level, reassessment, rooming), real time inside the EHR but often next-day in the reporting database unless a live interface exists; ADT for arrival and location. ESI is not in ADT.
- **Logic:** per active visit in `WR`: time since arrival, triage status, ESI, time since last reassessment; list sorted by breach.
- **Action:** triage nurse reassesses or escalates to the charge nurse for a room or provider-in-triage. It is a process timer, not a clinical score.
- **Value:** share of breaches by hour; door-to-triage (under 10 min is a common internal target, rule of thumb).
- **Difficulty:** tier 2 (needs a live tracking-board event feed, which many sites lack: ask first); rung 2.
- **Traps:** the board itself may already show this, so check before building; reassessment documented late looks like none; names stay inside the EHR.
- **See:** `ed-patient-flow.md` sections 5, 6 and 14.

### PF-03 ED boarders now and boarding hours
- **Who cares:** house supervisor, bed placement lead, ED nurse manager, CNO. Tempo: minutes to shift.
- **Question:** "How many are we holding, and since when?" Admitted patients still located in the ED, and the time from admit decision to ED departure.
- **Data:** variant A: A06 (class `E` to `I`) EVN-6 to the A02 out of `KVED`. Variant B: new A01, then A02 or the ED A03. Where class changes only on unit arrival, the admit decision comes from the admit or bed-request order (ORM/OMG where interfaced, else bed-management events). All seconds old.
- **Logic:** boarder = active visit, location in `KVED`, admit decision recorded. Count at an instant and sum hours per day. State which start point you use (disposition, admit order, bed request, inpatient admission).
- **Action:** feeds the bed huddle and the capacity escalation level; house supervisor pulls discharges forward, opens surge beds, requests inpatient nurses to take report early.
- **Value:** boarder hours per day and admitted-patient ED length of stay (KVMC median 372 min, boarding about 148 min). ECAT counts boarding over 240 minutes as an access failure.
- **Difficulty:** tier 1 where the admit event fires at decision; tier 2 if it needs orders; rung 1-2; rung 4 (forecast for 15:00) needs PF-07.
- **Traps:** boarders are usually still cared for by ED nurses, so they belong in crowding, not in the waiting count; psychiatric holds in `BH1`-`BH6` dominate the tail, report them separately; hallway spaces `H01`-`H10` in use are themselves a crowding signal.
- **See:** `ed-patient-flow.md` section 7; `inpatient-flow-capacity.md` section 8; `hl7v2-workflows.md` sections 4 and 9.

### PF-04 Why did walkouts (LWBS) spike last Tuesday?
- **Who cares:** ED medical director, ED nurse manager. Tempo: daily to monthly.
- **Question:** "What was different on the day LWBS doubled?"
- **Data:** A03 with the site's LWBS code in PV1-36 (no national code); replayed waiting census, rooming rate and boarders (PF-01, PF-03); lab and CT turnaround (CO-04, CO-06); staffing from the scheduling system (shift-level).
- **Logic:** rung 3 diagnosis: line up the hourly waiting count, boarders, open rooms, arrivals and ancillary turnaround for the day against its hour-of-week norm; find the hour the gap opened.
- **Action:** ED leadership changes the fast-track hours, provider schedule or escalation trigger; brings boarding evidence to the capacity committee.
- **Value:** LWBS rate (KVMC 2.8%; US hospital median rose from 1.1% in 2017 to 2.1% at the end of 2021, Janke 2022 via `ed-patient-flow.md`).
- **Difficulty:** tier 1 for ADT, tier 3 for staffing; rung 3.
- **Traps:** LWBS, left before treatment complete, AMA and elopement are split differently everywhere; LWBS often filed hours later in a clean-up; lead with output (boarding) not input.
- **See:** `ed-patient-flow.md` sections 7, 12 and 13.

### PF-05 Are ambulances stuck on the wall?
- **Who cares:** EMS liaison, ED director, regional EMS agency. Tempo: minutes (alert) to monthly (review).
- **Question:** "How long do crews wait to hand over?" Ambulance arrival to transfer of care, usually as the 90th percentile.
- **Data:** EMS notification apps and patient care reports (NEMSIS elements), minutes for alerts but days for reports, owned by the EMS agency; ED arrival A04 with PV2-38 ambulance codes where sent; ED occupancy and hallway use from PF-01 and PF-03.
- **Logic:** offload interval per ambulance arrival from EMS times; correlate with ED occupancy and boarders by hour.
- **Action:** ED charge nurse assigns an offload nurse or hallway space; leadership shares the trend with EMS.
- **Value:** offload interval at the 90th percentile against the locally set target (often 20 to 30 min); crew hours returned to the street.
- **Difficulty:** tier 3 (EMS data belongs to another organization); rung 1-2.
- **Traps:** ED "arrival" is a documentation event, not the moment the stretcher entered; ambulance patients awaiting offload are not waiting-room patients.
- **See:** `ed-patient-flow.md` sections 4 and 10.

### PF-06 Are we ready for the CMS ECAT measure?
- **Who cares:** ED quality director, ED medical director, CMIO. Tempo: monthly.
- **Question:** "What share of our visits would fail ECAT?" The Emergency Care Access and Timeliness electronic measure (CMS1244) counts a visit with any of: more than 60 minutes to a treatment room, left without being evaluated, boarding over 240 minutes, ED stay over 480 minutes.
- **Data:** ED location periods (`WR` versus treatment spaces) from ADT or the tracking board; admit decision, admit order or bed-assignment order for boarding start; departure. Four strata: under 18 and 18 or over, each with and without a mental-health principal diagnosis (diagnosis from the reporting database, nightly).
- **Logic:** per visit flags for each failure; rate by hour, stratum and component; exclude ED observation stays from the last two components.
- **Action:** quality and informatics fix the location master and the rooming click, then target the dominant failure.
- **Value:** the four component rates. Voluntary for the 2027 reporting period, mandatory from 2028; OP-18 and OP-22 remain required through 2027.
- **Difficulty:** tier 2-3; rung 1.
- **Traps:** the specification accepts several boarding start points; the rooming click and location master become compliance questions; do not compute from MSH-7.
- **See:** `ed-patient-flow.md` section 12.

### PF-07 Will we have enough beds at 14:00, by level of care?
- **Who cares:** house supervisor, 07:00 bed huddle, command-center director. Tempo: shift.
- **Question:** "Where are today's beds coming from?" Expected free beds per unit and level of care at 14:00 against expected demand.
- **Data:** ADT replay for current census (seconds); discharge orders (real time where interfaced, else nightly); expected discharge dates from case management (daily, rarely interfaced); A16 pending discharge and A14 pending admit where sent; SIU surgical schedule for post-op admissions; ED boarders (PF-03); bed blocks from bed management.
- **Logic:** supply = beds now free and clean + discharges expected by 14:00 (ordered first, then expected-discharge-date today) - blocked beds; demand = boarders + scheduled post-op admits + expected ED admits by hour. Show midday and midnight census: occupancy at KVMC averages 85% and peaks above 92% at midday.
- **Action:** feeds the Real-Time Demand Capacity huddle; house supervisor targets specific discharges, opens surge beds or declares a capacity level.
- **Value:** forecast error by unit (track it); boarding hours and transfer declines for capacity. Do not convert hours to cash.
- **Difficulty:** tier 1 for census, tier 3 for expected discharge dates; rung 1 (counts), rung 4 (forecast) after history and validation.
- **Traps:** observation patients occupy beds but not inpatient statistics; bed assigned is not patient arrived; empty is not available (dirty, blocked, wrong sex for a semi-private room in `5N`).
- **See:** `inpatient-flow-capacity.md` sections 3, 4 and 8; `hospital-operations.md` section 7.

### PF-08 Discharged on paper, still in the bed
- **Who cares:** unit nurse managers, case management, hospitalist lead, COO. Tempo: shift and daily.
- **Question:** "Which patients with a discharge order are still here, and what are they waiting for?"
- **Data:** discharge order event (ORM where interfaced; otherwise reporting tables, nightly); A03 EVN-6; bed-dirty time from bed management; transport job request and completion; pharmacy discharge prescriptions where visible.
- **Logic:** order-to-departure per discharge; use the earliest physical signal (bed dirty, transport drop-off) because A03 can be filed before or long after departure. Break down by unit, team, hour and barrier.
- **Action:** charge nurse and case manager clear the barrier (ride, prescription, transport, paperwork); command center escalates stalls over a set age.
- **Value:** order-to-departure median (commonly 2 to 4 hours, rule of thumb) and discharges before noon (often 10 to 25%); freed bed-hours matter only where boarders and transfer declines show demand.
- **Difficulty:** tier 2; rung 1-3.
- **Traps:** discharge time is when someone clicked; weekend discharges drop (fewer consultants, therapists, case managers); do not blame one department from one interval.
- **See:** `inpatient-flow-capacity.md` section 7; `hospital-operations.md` section 17.

### PF-09 Hidden capacity: dirty, blocked and idle-clean beds
- **Who cares:** COO, EVS director, house supervisor. Tempo: minutes to shift.
- **Question:** "Which beds have been dirty for over an hour, blocked with stale reasons, or clean and unassigned while patients wait?"
- **Data:** bed-management and EVS job events (dirty, assigned, in progress, clean, inspected, blocked with reason), real time but often vendor-hosted (outsourced EVS); transport events; ADT for departures and pending bed requests. Not in ADT.
- **Logic:** per bed state machine from bed-management events; flag dirty over 60 to 90 minutes, blocks older than their reason allows, clean beds unassigned over 30 minutes with a request pending.
- **Action:** EVS supervisor reassigns cleaners or calls a STAT clean; placement assigns the clean bed; nursing clears stale blocks.
- **Value:** dirty-to-clean turnaround (45 to 90 minutes end to end, rule of thumb), split into response and clean time; boarder hours during peak discharge hours.
- **Difficulty:** tier 2 (vendor API or database; months if outsourced); rung 1-2.
- **Traps:** EVS completion taps are batched, identical timestamps across rooms are normal; clock skew between bed management and the EHR makes short intervals negative (clamp and flag).
- **See:** `inpatient-flow-capacity.md` section 5.

### PF-10 Observation hours past target
- **Who cares:** utilization review (UR) manager, case management director. Tempo: daily.
- **Question:** "Which observation patients are past 24 hours, need the MOON notice, or are heading past two midnights?"
- **Data:** class history from A01, A04, A06, A07, A08 (the observation code is local: PV1-18, a custom PV1-2 value or the service); observation and inpatient orders; payer from IN1 or registration (Medicare Outpatient Observation Notice, MOON, is due by 36 hours).
- **Logic:** observation start to now. For billing, observation time starts at the documented clock time observation care began under the practitioner's order (Medicare Claims Processing Manual chapter 4, section 290.2.2, per secondary summaries): not the order timestamp alone and not the A04, so take it from the nursing "observation start" documentation where it exists. Flag 24 hours, MOON unsigned approaching 36 hours, and stays crossing a second midnight for status review.
- **Action:** UR nurse reviews status with the physician advisor; case manager delivers the notice.
- **Value:** observation hours per stay, notices on time, conversions (A06) by payer. Compliance value, not cash.
- **Difficulty:** tier 1-3 (the MOON signature usually lives in the reporting database); rung 2.
- **Traps:** status changes are retrospective and cluster 08:00 to 11:00 on weekdays after UR review; the MOON is owed to Original Medicare and Medicare Advantage enrollees alike (CMS), and Medicare Advantage plans must follow the two-midnight benchmark from 2024 (42 CFR 422.101(b)(2)), but commercial payers set their own status rules.
- **See:** `inpatient-flow-capacity.md` section 6.

## 5. Clinical operations

### CO-01 First-case on-time starts
- **Who cares:** perioperative director, anesthesia chair, OR charge nurse. Tempo: daily to monthly. Weekdays only (no elective first cases on a Sunday such as 6 December 2026).
- **Question:** "Why did only 60% of first cases start on time this month, and which reason dominates?"
- **Data:** surgical schedule SIU S12 to S26 (SCH and AIS/AIL/AIP segments), real time; case tracking events (patient in room, anesthesia start, incision), real time on boards, next day in reporting; pre-op checklist completion (EHR).
- **Logic:** first case per room per weekday; on time if patient-in-room at or before scheduled start plus grace. Attribute delay to the last pre-op step completed late.
- **Action:** periop director fixes the dominant cause (consent, H&P, late surgeon, transport from the floor).
- **Value:** on-time rate against 80 to 90% targets (rule of thumb); never multiply minutes by OR cost per minute, which is largely fixed.
- **Difficulty:** tier 2-3; rung 1-3.
- **Traps:** retrospective entry clusters on the scheduled time; the definition (grace, patient-in-room versus incision) moves the number tens of points.
- **See:** `periop-ancillary-services.md` sections 3, 4 and 20.

### CO-02 What makes turnovers slow?
- **Who cares:** perioperative director, EVS and sterile processing managers. Tempo: daily to monthly.
- **Question:** "Is it cleaning, instruments or anesthesia?"
- **Data:** case tracking patient-out and next patient-in, same room; EVS cleaning events for the OR; instrument tracking tray scans (sterile processing, minutes); anesthesia ready time from the anesthesia record.
- **Logic:** turnover = out to next in, consecutive cases, excluding gaps over a threshold; decompose into cleaning, set-up and patient-ready segments.
- **Action:** periop leaders fix the largest segment (parallel cleaning, tray readiness, pre-op handoff).
- **Value:** median turnover (25 to 35 min routine, rule of thumb) and its 90th percentile.
- **Difficulty:** tier 2; rung 3.
- **Traps:** turnover and turnaround are different intervals; add-on cases distort room sequences.
- **See:** `periop-ancillary-services.md` sections 4 and 5.

### CO-03 Will the OR back up into PACU?
- **Who cares:** OR charge nurse, PACU charge nurse, house supervisor. Tempo: minutes to shift.
- **Question:** "Are post-op patients ready to leave PACU with no inpatient bed to go to?"
- **Data:** PACU events (Phase I ready, PACU out), real time; post-op bed requests and assignments (bed management); periop ADT moves (A02 into PACU locations, site variant); case-tracking progress against the schedule.
- **Logic:** PACU hold = Phase I ready to PACU out where the reason is no bed; project PACU occupancy from in-progress cases. Link to ICU blocked beds (downgrade orders not moved for over 4 hours).
- **Action:** house supervisor prioritises post-op placements; OR delays the next start in extreme cases.
- **Value:** PACU hold minutes; any sustained holds are a capacity alarm.
- **Difficulty:** tier 2; rung 2.
- **Traps:** PACU bays are not inpatient beds; holds of ICU patients reflect ICU outflow, not OR performance.
- **See:** `periop-ancillary-services.md` section 19; `inpatient-flow-capacity.md` section 14.

### CO-04 Where is lab turnaround lost?
- **Who cares:** lab director, ED medical director. Tempo: shift to monthly.
- **Question:** "Why does the ED think labs are slow?" Order-to-collect, collect-to-receive, receive-to-result, by hour and unit.
- **Data:** ORC-9 on the new order (`NW`); collection OBR-7 or SPM-17; receipt OBR-14 or SPM-18; result release OBR-22 on the final ORU (OBR-25 `F`). Seconds old through `KVIE`; owner: lab IS and integration.
- **Logic:** join order to first final result on the placer number (`ORD` + 9 digits) and lab accession (`L2612060187` pattern); median and 90th percentile per segment for STAT ED orders.
- **Action:** lab fixes the receive-to-result segment; nursing or phlebotomy owns order-to-collect; facilities owns the tube system (also-consider list).
- **Value:** ED STAT order-to-result (about 60 min is a common target, rule of thumb) and its tail.
- **Difficulty:** tier 2; rung 1-3.
- **Traps:** never use MSH-7 after a backlog; keyed collection times bunch on the hour and sometimes precede the order; corrected results (`C`) and add-ons are not new demand.
- **See:** `periop-ancillary-services.md` sections 8, 9 and 19; `hl7v2-workflows.md` section 6.

### CO-05 Were critical results called in time?
- **Who cares:** lab quality lead, lab director, chief quality officer. Tempo: daily review.
- **Question:** "Which critical values took longer than policy to reach a responsible clinician?"
- **Data:** final ORU with OBX-8 abnormal flag `HH` or `LL` (HL7 table 0078 in v2.5.1: above upper or below lower panic limits; `AA` is the non-numeric counterpart; later releases label them "critical high" and "critical low"; many labs also mark criticals with a local flag or comment, so confirm with the LIS analyst), OBR-22 release time; read-back time from the LIS call log or a result comment (NTE). Owner: lab.
- **Logic:** release to documented read-back per critical result; share inside policy (often 30 to 60 minutes, rule of thumb).
- **Action:** lab quality reviews outliers with the calling team; escalation path for unreachable clinicians.
- **Value:** compliance rate with the accreditor's timely-reporting requirement (formerly NPSG.02.03.01; under the National Performance Goals from 2026).
- **Difficulty:** tier 2; rung 2.
- **Traps:** read-back often lives in free text; repeat criticals on one patient are handled by policy and should not count as misses.
- **See:** `periop-ancillary-services.md` section 19; `hl7v2-workflows.md` section 13.

### CO-06 Unread imaging backlog and ED CT pace
- **Who cares:** radiology operations director, ED director. Tempo: minutes to shift.
- **Question:** "Which studies are aging unread past target, and is the ED CT (`CT1`) keeping pace?"
- **Data:** RIS exam status (ORM status, exam end) and final report ORU; DICOM Modality Performed Procedure Step (MPPS) completion and PACS association logs from `KVMC_CT1`; imaging accession `CT2600041275` pattern.
- **Logic:** unread = exam ended, no final report; age by priority and setting. Scanner pace = gaps in associations longer than usual idle time and image store latency.
- **Action:** radiology reassigns reads; ED charge nurse knows to expect delays; clinical engineering checks a quiet scanner.
- **Value:** exam-end to final report (ED CT often under 60 minutes, rule of thumb). Stroke door-to-imaging (25 minutes, AHA/ASA 2026) as process timing only.
- **Difficulty:** tier 2; rung 1-2.
- **Traps:** DICOM times carry no time zone and modality clocks drift (use PACS receive or MPPS time); one accession can be several studies.
- **See:** `periop-ancillary-services.md` section 11; `fhir-dicom-x12.md` sections 6 and 7.

### CO-07 Dispensing-cabinet overrides: staffing problem or outage?
- **Who cares:** director of pharmacy, medication safety officer, pharmacy informatics. Tempo: shift to daily.
- **Question:** "Why did overrides on 4W jump, and is it verification delay, an ADT outage or behaviour?"
- **Data:** cabinet transactions (remove, override, temporary patient) from the cabinet console, minutes old but often daily extracts; pharmacist verification queue length and order-to-verify time from EHR pharmacy (real time in application, next day in reporting); `KVIE` queue age on the ADT route to the cabinets (IT-02).
- **Logic:** override rate by unit and hour; overlay verification turnaround and engine outage windows; residual overrides are the ones to review.
- **Action:** pharmacy adds verification staff at peak or fixes the profile; IT fixes the ADT route; medication safety reviews residuals.
- **Value:** override rate (low single digits on profiled units, rule of thumb); verification turnaround (routine 15 to 30 min, STAT under 15, rule of thumb).
- **Difficulty:** tier 2; rung 3.
- **Traps:** during an ADT outage "temporary patient" and override transactions rise and look like diversion; ED and anesthesia cabinets are often non-profiled, so overrides are normal there.
- **See:** `periop-ancillary-services.md` sections 12 and 13; `health-it-landscape.md` section 15.

### CO-08 Controlled-substance diversion surveillance
- **Who cares:** diversion specialist, director of pharmacy, nurse managers, HR. Tempo: daily to weekly review, never real-time alerts to managers.
- **Question:** "Whose controlled-substance patterns are outliers among peers on the same unit and role?"
- **Data:** cabinet removes, wastes, returns, discrepancies; eMAR administrations; ADT (was the patient on the unit); time clock (was the user on shift). Cabinet clocks drift and queue transactions offline.
- **Logic:** reconcile removal to administration to waste in mg per user; peer comparison by unit, role and shift; flags for removals after discharge or off-shift, waste without timely witness, high removals per patient.
- **Action:** diversion team reviews context, with HR due process; a confirmed theft or significant loss is reported on DEA Form 106 within 45 days of discovery.
- **Value:** time from first anomaly to review; discrepancies resolved within the shift. Do not claim prevented harm.
- **Difficulty:** tier 2-3 (four sources and HR agreements); rung 2.
- **Traps:** peer outliers often have the sickest patients or most shifts; annotate interface outages; dose units rarely match one to one; demos use invented staff and say so.
- **See:** `periop-ancillary-services.md` section 17.

### CO-09 Where is barcode scanning worked around?
- **Who cares:** medication safety officer, CNIO, unit managers. Tempo: monthly.
- **Question:** "Which units administer without scanning the patient or the medication, and when?"
- **Data:** eMAR and barcode medication administration (BCMA) audit trail: scan events, override reasons, administration time, workstation. Usually reporting database (next day).
- **Logic:** administrations with both patient and medication scanned over all administrations, by unit, hour, medication class and device (scanner versus workstation-only documentation); clusters at shift end.
- **Action:** fix hardware (dead scanners, unreadable wristbands from IT-07, unbarcoded unit doses) before training people.
- **Value:** scan compliance (patient and medication both scanned) against 95% or more of administrations on the ICU and medical-surgical units the Leapfrog Hospital Survey BCMA standard covers.
- **Difficulty:** tier 3; rung 2.
- **Traps:** emergency and procedural areas legitimately scan less; per-nurse league tables damage trust.
- **See:** `periop-ancillary-services.md` section 14.

### CO-10 Are pumps running outside the drug library?
- **Who cares:** pharmacy informatics lead, medication safety officer, clinical engineering. Tempo: weekly to monthly.
- **Question:** "Which units and pump models program infusions without the library, and is the latest library on every pump?"
- **Data:** pump server events (program, library or basic mode, limit alerts, overrides, library version), near real time when pumps are connected, otherwise on wireless sync. Where pump-EHR interoperability exists: auto-programming orders go to the pump as IHE PIV `RGV^O15`, and what actually ran comes back as IHE IPEC `ORU^R42`.
- **Logic:** library-mode infusions over all infusions by unit and model; pumps on an old library version; soft-limit overrides by drug.
- **Action:** pharmacy adjusts limits that are overridden routinely; clinical engineering pushes library updates to stragglers.
- **Value:** library compliance (often targeted above 90%, rule of thumb); auto-programming rate where integrated.
- **Difficulty:** tier 2; rung 1-2.
- **Traps:** pumps that never sync look compliant by absence; ICU Medical Plum 360 reports through MedNet, Plum Duo and Solo through LifeShield, so one site can have two servers.
- **See:** `devices-nursecall-rtls.md` section 5; `periop-ancillary-services.md` section 15.

### CO-11 Which alarms drive the alarm load?
- **Who cares:** alarm committee, CNO, nurse managers on telemetry (`5W`, `5E`). Tempo: monthly, plus before and after any configuration change.
- **Question:** "Which ten alarm labels make half the noise on 5W, and what changed after the SpO2 delay went to 15 seconds?"
- **Data:** IHE alert feed `ORU^R40` (alarm start, end, priority in OBX-8, parameter, limits), real time; or the central-station export (batch); alarm-routing middleware (dispatched, accepted, escalated). Owner: clinical engineering; nursing informatics owns routing.
- **Logic:** alarm starts per monitored bed-day by label and priority; group an alarm's messages on OBR-3 of the start message repeated in OBR-29.2 of the later ones, not on OBR-3 or MSH-10 alone.
- **Action:** committee changes default limits, delays or routing; marks the change on every trend.
- **Value:** alarms per bed per day (Drew 2014: 187 audible alarms per bed per day in five adult ICUs); share routed to handsets.
- **Difficulty:** tier 2; rung 1-3. Analysing waveforms to recommend treatment is out of scope (regulated).
- **Traps:** configuration changes create step changes; test and maintenance alarms; missing end events must be closed by rule and flagged.
- **See:** `devices-nursecall-rtls.md` sections 3 and 4.

### CO-12 Call-light response at night and falls
- **Who cares:** CNO, falls committee, unit managers, patient-experience leader. Tempo: monthly.
- **Question:** "How quickly are bathroom and bed-exit calls answered at night, and does it track with falls?"
- **Data:** nurse-call log (call placed, staff presence, cancel, escalation; type and priority), real time with daily reports; bed-exit alarms where integrated; ADT census for calls per patient-day; incident reports (days, protected).
- **Logic:** response = presence (or cancel if no presence) minus placed, by call type, unit and hour; state the definition.
- **Action:** managers adjust night assignments, hourly rounding or sitter use; falls committee reviews units with long bathroom-call waits.
- **Value:** response by call type against local targets; falls per 1,000 patient days (trend). The AHRQ 2017 estimate of added cost per fall with injury (USD 6,694) has an interval that includes zero, so quote it as a published estimate, never as site savings (`use-case-design.md` section 8).
- **Difficulty:** tier 2; rung 1-3.
- **Traps:** badge presence is not the person; aggregate by unit and hour, never rank individual staff (often limited by agreement where staff are unionised).
- **See:** `devices-nursecall-rtls.md` section 8; `use-case-design.md` section 8.

## 6. IT and integration health

### IT-01 Silent interface
- **Who cares:** integration on-call analyst; consumers: service desk, lab and pharmacy directors. Tempo: minutes. Worked in full in `use-case-design.md` section 10B.
- **Question:** "Is anything stuck?" For each of about 410 `KVIE` interfaces, is time since last message outside its hour-of-week norm?
- **Data:** engine channel statistics (received, filtered, queued, sent, errored, oldest-queued age) and ACKs (MSA-1 `AA`/`AE`/`AR`), seconds old, no PHI needed for counters.
- **Logic:** per channel minutes since last inbound message; act when silence exceeds about 3 times the normal maximum gap for that hour of week, or queue grows for 10 minutes (starting values, tune in shadow mode).
- **Action:** integration runbook (restart, fail over, call vendor); tell affected departments to start downtime procedures per policy.
- **Value:** minutes from failure to detection from incident tickets; count of outages first reported by the floor.
- **Difficulty:** tier 1, days; rung 2.
- **Traps:** `Errored = 0` while a receiver is down (it shows as queued); clinic feeds are legitimately silent at 03:00, the ED and lab never; maintenance windows and batch interfaces.
- **See:** `health-it-landscape.md` sections 6, 7 and 13.

### IT-02 Queue backlog and drain after downtime
- **Who cares:** integration manager, clinical informatics. Tempo: minutes during recovery; post-event review.
- **Question:** "How long did each queue take to drain after Sunday night's planned downtime, and which clinical feeds were last?"
- **Data:** queue depth and oldest-message age per outbound channel; receipt or index time versus MSH-7 (queue flush) versus EVN-6 (back-entry).
- **Logic:** drain time = receiver recovery to backlog zero; two lags measured separately: MSH-7 minus EVN-6 (back-entry) and receipt minus MSH-7 (queue flush). Keep a downtime calendar.
- **Action:** prioritise ADT and results channels during recovery; annotate downstream metrics for the window.
- **Value:** drain minutes per channel; oldest-message age under 1 to 2 minutes for clinical feeds in steady state (rule of thumb).
- **Difficulty:** tier 1; rung 1-2.
- **Traps:** a queued message keeps the MSH-7 stamped at build, so release shows only in receipt time; duplicates after ACK timeouts (dedupe).
- **See:** `health-it-landscape.md` sections 7 and 9; `cybersecurity-downtime.md` section 8.

### IT-03 Are results filing late in the ED?
- **Who cares:** ED director, lab IS, integration team. Tempo: minutes.
- **Question:** "Is the LIS releasing results that the EHR has not filed?"
- **Data:** outbound ORU rate from the LIS versus inbound at the EHR on `KVIE`; OBR-22 release time; engine receipt and ACK time from the EHR (MSA-1).
- **Logic:** end-to-end latency = EHR acknowledgment time minus OBR-22, per message; alert on rate mismatch or latency above the hour-of-week norm.
- **Action:** integration on-call investigates; lab phones critical results while the feed is degraded.
- **Value:** end-to-end latency (seconds to a couple of minutes when healthy, rule of thumb); clinical-impact view: "ED chemistry results delayed 18 minutes".
- **Difficulty:** tier 1-2; rung 2.
- **Traps:** ACK time is engine-side, not clinician-visible time; corrected results double-count.
- **See:** `health-it-landscape.md` section 13; `periop-ancillary-services.md` section 21.

### IT-04 Is the feed lying to me?
- **Who cares:** interface analyst, ED informatics, anyone building on ADT. Tempo: daily, and before any go-live of a flow dashboard.
- **Question:** "Can we trust this feed for flow metrics?"
- **Data:** every ADT message: EVN-2 minus EVN-6 (back-timing), share of A08 (update chatter, rule of thumb 40 to 70%), cancel rate (A11 + A12 + A13), visits open over 24 hours in the ED, beds with two occupants, `ZZTEST` and MSH-11 `T` traffic, A40 merge bursts.
- **Logic:** the data-quality checklist in `hl7v2-workflows.md` section 12 as daily counts by unit, desk and user (EVN-5 operator).
- **Action:** ADT analysts and registration managers fix desks with high cancel or back-timing; analytics adjusts exclusions.
- **Value:** fewer metric disputes; data-quality findings closed.
- **Difficulty:** tier 1; rung 1-2. Good first exercise in a workshop.
- **Traps:** a change in the A08 ratio after an upgrade is a build change, not a floor change; time zones and the fall-back hour.
- **See:** `hl7v2-workflows.md` sections 5, 9 and 12; `ed-patient-flow.md` section 14.

### IT-05 Are we in downtime anywhere right now?
- **Who cares:** IT on-call, nursing supervisor, emergency manager. Tempo: minutes.
- **Question:** "Is a unit or a whole system dark, and are the downtime reports fresh?"
- **Data:** per-source message volume against hour-of-week floors (ADT, orders, results, pharmacy); business-continuity PC push log (last report push per unit, hourly to four-hourly); EHR client and VDI session counts.
- **Logic:** silence on one interface is that interface; silence on all is the engine, network or EHR. Recovery shows two ways: back-entry after EHR downtime (current MSH-7, hours-old EVN-6) and queue flush after an engine or receiver outage (hours-old MSH-7, current receipt time).
- **Action:** declare downtime per policy; check that every unit's downtime PC has a report newer than the push interval.
- **Value:** time to declare; units with stale downtime reports; clean exclusion windows for ED and lab metrics.
- **Difficulty:** tier 1; rung 2.
- **Traps:** read-only is not up (orders go on paper and never appear electronically); third-party outages look like your own.
- **See:** `cybersecurity-downtime.md` sections 6, 7 and 9; `health-it-landscape.md` section 9.

### IT-06 Are clinicians waiting at log-in?
- **Who cares:** CMIO, end-user computing, nurse managers. Tempo: daily to weekly.
- **Question:** "How long from badge tap to a usable EHR session, by workstation and hour?"
- **Data:** single sign-on (SSO) tap events (user, badge, workstation such as `KV-ED-WS014`, result), virtual desktop broker session and reconnect times; Windows unlock and reconnect events (4800, 4801, 4778, 4779 appear only when "Audit Other Logon/Logoff Events" is enabled).
- **Logic:** tap to session-ready per event; 90th percentile by workstation model, unit and shift-change window (06:30 to 07:30 and 18:30 to 19:30).
- **Action:** end-user computing fixes slow images, profiles or capacity at shift change.
- **Value:** seconds per log-in times log-ins per shift, reported as clinician time, not cash; single-digit seconds is the aim.
- **Difficulty:** tier 1; rung 1-2.
- **Traps:** shared workstations and fast user switching; workstation-on-wheels (`KV-4W-WOW07`) Wi-Fi roaming.
- **See:** `health-it-landscape.md` section 8; `audit-identity-privacy.md` section 7.

### IT-07 Label and wristband printing failures
- **Who cares:** lab IS, nursing informatics, ED registration. Tempo: minutes to daily.
- **Question:** "Which label printers fail most, and do failures delay specimen collection or wristbanding?"
- **Data:** print service logs (printer, job type, status, reprints), seconds old; lab collection times (CO-04); registration events (A04).
- **Logic:** failure and reprint rate by printer and job type; join to collection delay on the same unit and hour.
- **Action:** service desk replaces or reconfigures printers; ED registration keeps a fallback printer.
- **Value:** print failure rate (low single digits or less, rule of thumb); fewer unscannable wristbands for BCMA (CO-09).
- **Difficulty:** tier 1; rung 2.
- **Traps:** reprints for legitimate reasons (extra tubes) look like failures.
- **See:** `health-it-landscape.md` sections 12 to 15.

### IT-08 Devices out of step with ADT or off the network
- **Who cares:** clinical engineering (HTM), nursing informatics, device integration team. Tempo: daily.
- **Question:** "Which monitors send data for patients ADT says are discharged, and which pumps have not checked in for 30 days?"
- **Data:** monitor gateway `ORU^R01` (PID-3, PV1-3, OBX-18 device such as `MON-MICU-08`); pump server last-contact per pump (`PMP-004417`); ADT state; CMMS asset records.
- **Logic:** device-patient association versus ADT location at event time; pumps with no server contact in 30 days against the fleet of 1,100.
- **Action:** nursing fixes the association at discharge; clinical engineering finds or retires missing pumps.
- **Value:** association errors per week; pumps not checked in (low single digits percent, rule of thumb); feeds BF-05.
- **Difficulty:** tier 2; rung 2.
- **Traps:** device clocks drift; unvalidated device data never reaches the chart; patient identity is joined, not native.
- **See:** `devices-nursecall-rtls.md` sections 2 and 5.

### IT-09 FHIR API health and third-party app use
- **Who cares:** interoperability lead, privacy officer, CIO. Tempo: minutes (availability) to monthly (app review).
- **Question:** "Are our FHIR APIs up and fast, and which apps touch the most patients?"
- **Data:** API gateway log (method, path, status, latency, client_id, user, patient context, scope); SMART authorization server (grants, `invalid_grant`, `invalid_client`); Bulk Data job logs (kick-off, polls, downloads, transactionTime); FHIR AuditEvent where kept.
- **Logic:** availability and p95 latency per endpoint; distinct patients per client_id per day against its stated purpose; bulk jobs that run twice or off schedule.
- **Action:** API team fixes errors; privacy and interoperability review apps whose reach exceeds purpose.
- **Value:** availability (99.5 to 99.9% site objectives, rule of thumb); apps reviewed.
- **Difficulty:** tier 1-2; rung 1-2.
- **Traps:** FHIR logical ids are not MRNs (never join on id alone); PHI in query strings; paged searches are not one chart each; sandbox clients inflate counts.
- **See:** `fhir-dicom-x12.md` sections 3 to 5.

## 7. Security and privacy

### SEC-01 Ransomware precursors, framed by clinical service
- **Who cares:** CISO, SOC lead; consumers: incident commander, CIO. Tempo: minutes.
- **Question:** "Is something starting that could take down ED lab results or the EHR?"
- **Data:** Windows security events (4769 Kerberos service tickets with RC4 encryption type 0x17 across many service accounts; 4728, 4732 and 4756 additions to global, local and universal security groups, watched for privileged groups; 4720 new accounts); EDR (remote-management tools on servers, backup deletion, tool tampering, mass renames); NetFlow east-west scanning; `KVIE` channel state.
- **Logic:** score chains of precursors per host; tag each asset with the clinical service it carries (EHR, lab interface, PACS, pharmacy) so the alert reads in clinical terms.
- **Action:** SOC triage; isolation decisions go through the incident commander, because shutting a network stops ICU charting.
- **Value:** mean time to detect and contain; tabletop findings closed. Do not claim breach cost avoided (IBM healthcare average USD 6.64 million in 2026 is an expected-loss figure, not a saving).
- **Difficulty:** tier 1; rung 2-3.
- **Traps:** responders' own actions during an incident look malicious (log them); EDR cannot run on many devices (measure the gap); never page clinicians.
- **See:** `cybersecurity-downtime.md` sections 3, 13 and 14.

### SEC-02 Help-desk social engineering
- **Who cares:** SOC lead, identity team, service-desk manager. Tempo: minutes.
- **Question:** "Who had a password reset and a new MFA device in the same hour, then logged in remotely?"
- **Data:** service-desk tickets and identity-management events (reset, MFA enrolment), remote-access gateway (user, source IP, MFA result), directory log-ons.
- **Logic:** sequence within a short window per account (the help-desk pattern HHS HC3 warned the sector about in 2024); raise severity for finance, payroll and privileged users.
- **Action:** SOC suspends the session and verifies with the user's manager out of band; payroll checks for changed bank details.
- **Value:** sequences caught before payment diversion; time to containment.
- **Difficulty:** tier 1; rung 2.
- **Traps:** genuine new-phone enrolments on Monday mornings; help-desk data may sit in an IT service tool not yet forwarded.
- **See:** `cybersecurity-downtime.md` section 13.

### SEC-03 Vendor remote access outside window
- **Who cares:** CISO, clinical engineering director, IT vendor management. Tempo: minutes and quarterly review.
- **Question:** "Which vendors were in clinical systems outside their contracted window or without a ticket?"
- **Data:** privileged and vendor remote-access logs (user, source IP, target, session ID, recording), change tickets, device security platform.
- **Logic:** session times against contracted windows and open tickets; sessions during a planned downtime freeze.
- **Action:** security terminates or challenges the session; vendor management reviews the contract.
- **Value:** vendor accounts reviewed (quarterly review is common); sessions without tickets trending down.
- **Difficulty:** tier 1; rung 2.
- **Traps:** device vendors often keep their own remote paths outside the broker; emergency support is legitimate but must be ticketed after.
- **See:** `cybersecurity-downtime.md` sections 13 and 16.

### SEC-04 Medical devices talking where they should not
- **Who cares:** clinical engineering, network team, CISO. Tempo: minutes (alert) and monthly (risk).
- **Question:** "Which device VLANs talk to the internet or to unusual peers, and which devices run unsupported operating systems?"
- **Data:** firewall and NetFlow by VLAN; device inventory from a medical-device security platform (device type, OS, firmware, VLAN) and the CMMS (location, owner); NAC policy events.
- **Logic:** flows from device VLANs to internet or user VLANs not on the allow-list; new device types on clinical VLANs; vulnerable firmware reachable from user networks.
- **Action:** network tightens segmentation with clinical engineering, inside device maintenance windows.
- **Value:** segmentation violations closed; unsupported devices with compensating controls.
- **Difficulty:** tier 1-2; rung 2.
- **Traps:** devices cannot run agents; vendor-required cloud connections are legitimate (document them); never quarantine a device in use without clinical engineering.
- **See:** `cybersecurity-downtime.md` section 11; `devices-nursecall-rtls.md` section 7.

### SEC-05 Backup tampering
- **Who cares:** infrastructure lead, SOC. Tempo: minutes.
- **Question:** "Has anyone changed retention, deleted restore points or logged into the backup console from a new host?"
- **Data:** backup console job, retention and deletion events with admin account; directory log-ons.
- **Logic:** any retention reduction or restore-point deletion outside change control; admin log-on from a never-seen host.
- **Action:** SOC verifies with the backup owner immediately; lock immutable copies.
- **Value:** time to detect; timed restore tests of the EHR, directory and engine at least annually.
- **Difficulty:** tier 1; rung 2.
- **Traps:** legitimate clean-up jobs; backup tools sometimes log only locally.
- **See:** `cybersecurity-downtime.md` sections 13 and 14.

### SEC-06 Bulk PHI leaving through legitimate channels
- **Who cares:** CISO, privacy officer, integration manager. Tempo: minutes to daily.
- **Question:** "Is patient data leaving through the interface engine, the warehouse or PACS in a way nobody approved?"
- **Data:** `KVIE` route configuration and volume per external destination; reporting-server and warehouse query logs (account, rows, export); DICOM audit and PACS logs (wildcard C-FIND, C-MOVE to unknown AE titles, DICOMweb bulk WADO from a new client); EHR report exports.
- **Logic:** new outbound destination or rising volume to an external endpoint; large queries or exports from accounts outside analytics; image retrieval to unknown AEs.
- **Action:** SOC and privacy confirm business purpose with the data owner; block and investigate if none.
- **Value:** unapproved routes found; time to detect.
- **Difficulty:** tier 1-2; rung 2.
- **Traps:** month-end registry and payer extracts are large and legitimate; study counts are not image counts (alert at association level).
- **See:** `cybersecurity-downtime.md` section 13; `fhir-dicom-x12.md` section 14.

### SEC-07 Patient-portal account takeover
- **Who cares:** digital front-door lead, SOC, revenue cycle. Tempo: minutes.
- **Question:** "Is someone stuffing credentials into the portal or hijacking proxy access?"
- **Data:** portal authentication events (account, IP, result), proxy-access grants, demographic and address changes, statement-delivery changes.
- **Logic:** many accounts with few attempts each from one source; proxy access added then used within minutes from a new device; address change followed by statement or refund redirection.
- **Action:** SOC blocks sources and forces resets; patient access verifies changed demographics.
- **Value:** takeovers stopped; fraudulent refunds avoided (use the site's own cases).
- **Difficulty:** tier 1-2; rung 2.
- **Traps:** families legitimately share devices and IPs; carrier-grade NAT pools many users behind one address.
- **See:** `cybersecurity-downtime.md` section 13; `audit-identity-privacy.md` section 12.

### SEC-08 Snooping: coworker, family, VIP, neighbour
- **Who cares:** privacy officer and analysts; consumers HR, compliance. Tempo: daily review queue, never real-time alerts to managers. Worked in full in `use-case-design.md` section 10C.
- **Question:** "Who looked at records they had no reason to see?"
- **Data:** EHR access log (user, role, department, workstation, MRN, encounter, activity, time; real time in the EHR, nightly in reporting); HR roster (department, address, manager); ADT care-team and unit; VIP flag (PV1-16 or an EHR flag).
- **Logic:** flag same surname or address, employee-patients, VIPs, no encounter in the user's department, access long after discharge, volume outliers; resolve merges first.
- **Action:** analyst reviews, interviews if needed, follows sanction policy with HR; if the access is a reportable breach, HIPAA notification is due without unreasonable delay and no later than 60 calendar days from discovery.
- **Value:** cases per analyst hour; time to close inside the breach clock. Breaches avoided cannot be proven: do not claim them.
- **Difficulty:** tier 2, months; rung 2 with human review.
- **Traps:** small towns make family-name rules noisy; shared workstations misattribute (SEC-10); unions must know monitoring exists.
- **See:** `audit-identity-privacy.md` sections 8 to 10.

### SEC-09 Terminated users still active
- **Who cares:** CISO, HR, privacy officer. Tempo: daily.
- **Question:** "Did anyone touch a chart or log in after leaving?"
- **Data:** HR termination feed (daily, sometimes late), directory account disable times, EHR log-ins and access log, remote-access log.
- **Logic:** termination time to disable per system (median and 95th percentile); any activity after termination.
- **Action:** identity disables immediately; privacy reviews any chart access after termination.
- **Value:** terminated-account lag (same day is the common internal target); post-termination activity (target zero).
- **Difficulty:** tier 1-2; rung 2.
- **Traps:** HR effective dates are back-dated; per-diem and agency staff leave without a termination event; affiliated physicians are not in HR at all.
- **See:** `audit-identity-privacy.md` section 13.

### SEC-10 Break-the-glass outliers and true attribution
- **Who cares:** privacy officer, SOC analyst. Tempo: daily.
- **Question:** "Which break-the-glass users are far above peers, and who was really at `KV-ED-WS014` when it happened?"
- **Data:** restricted-access log (user, patient, reason code, comment, time); SSO tap events and EHR log-ins on the same host and minute; endpoint events.
- **Logic:** per-user break-the-glass rate against role and department peers; attribute any action on a shared workstation by joining SSO tap and EHR session, never by Windows account alone.
- **Action:** privacy reviews outliers; SOC uses attribution for endpoint incidents (USB copies).
- **Value:** reviews completed; misattributed cases avoided.
- **Difficulty:** tier 2; rung 2-3.
- **Traps:** "break-the-glass" also names emergency admin accounts (separate metric); most reasons are "direct patient care" and ED users legitimately break the glass more.
- **See:** `audit-identity-privacy.md` sections 5 and 7.

## 8. Business and facilities

### BF-01 Is a payer or the clearinghouse down?
- **Who cares:** revenue-cycle director, patient access manager. Tempo: minutes (eligibility) to hours (claims).
- **Question:** "Are eligibility checks failing for one payer, or are claims not being acknowledged at all?"
- **Data:** X12 270/271 eligibility (seconds; AAA-03 reject reasons such as 42 unable to respond at current time, usually transient, 72 invalid or missing subscriber ID, 75 subscriber not found; payers differ in which of 72 and 75 they return); 999 (minutes to hours) and 277CA (hours to 2 days) acknowledgments from the clearinghouse.
- **Logic:** 270-to-271 latency and AAA 42 rate per payer against norm; missing 999s for a day; AAA 72/75 by registration desk is a training signal, not an outage.
- **Action:** revenue cycle switches to portal checks or an alternate clearinghouse; IT confirms it is not internal.
- **Value:** for an outage, state charges delayed (daily total of CLM02 times days), not revenue lost.
- **Difficulty:** tier 1-2 (EDI files or clearinghouse reports); rung 2.
- **Traps:** a 277CA rejection is not a denial; third-party outages look internal; CAQH CORE requires eligibility responses within 20 seconds in real-time mode.
- **See:** `fhir-dicom-x12.md` sections 8 and 9; `cybersecurity-downtime.md` section 14.

### BF-02 Denials by root cause and payer
- **Who cares:** denials manager, CFO, patient access and coding leaders. Tempo: weekly to monthly.
- **Question:** "What is our true initial denial rate, and which front-end, mid-cycle or back-end cause drives it?"
- **Data:** 835 remittance claim adjustment (CAS group and CARC codes, RARC remarks) per claim and line, days to weeks after the claim; 837 for what was billed.
- **Logic:** denied on first adjudication (excluding patient-responsibility and contractual adjustments) over adjudicated; net reversals (CLP02 = 22) before summing; map codes to root-cause buckets.
- **Action:** fix the source (registration, authorization, documentation); work appeals by expected yield.
- **Value:** initial denial rate (roughly 10 to 15% of claims in recent industry surveys); dollars recovered are cash.
- **Difficulty:** tier 4; rung 1-3. Never "real-time denials": ADT says nothing about adjudication.
- **Traps:** 835s cover many dates of service; one claim, several 835s. Detailed denial work-up belongs to other published skills.
- **See:** `fhir-dicom-x12.md` sections 9 and 12.

### BF-03 Charge lag by department
- **Who cares:** revenue-cycle director, department managers. Tempo: daily.
- **Question:** "Which departments post charges late and hold accounts in discharged-not-final-billed?"
- **Data:** DFT^P03 charge messages: FT1-4 transaction (service) date, FT1-5 posting date, FT1-6 type (`CG` charge, `CD` credit), FT1-7 transaction code (the charge-master item); often nightly batches, so a DFT spike at 00:00 to 03:00 is normal; account holds from EHR billing work queues (daily).
- **Logic:** charge lag = FT1-5 (or MSH-7 where FT1-5 is empty) minus FT1-4, as a distribution by department; credits (`CD`) net against charges; accounts waiting on late charges past the bill-hold days.
- **Action:** department managers fix charge capture workflows.
- **Value:** days of charge lag and DNFB (discharged not final billed) dollars, a cash-timing gain.
- **Difficulty:** tier 2-3; rung 1-2.
- **Traps:** late charges after a correction are legitimate; batch posting makes posting time a batch time.
- **See:** `hl7v2-workflows.md` sections 7 and 13.

### BF-04 Staffing versus census and workload
- **Who cares:** staffing office, unit managers, CNO. Tempo: shift (plan) and pay period (review).
- **Question:** "Are we staffed to the patients we have at 14:00, not the midnight count?"
- **Data:** time and attendance punches (near real time, approved per pay period) and scheduling (shift-level); ADT census and events per unit per shift (admissions, transfers, discharges add workload); agency and overtime pay codes.
- **Logic:** worked hours per patient day (HPPD) by unit; projected census against the staffing grid; ADT event counts as a workload adjustment.
- **Action:** staffing office floats or cancels staff before the shift; managers review overtime and agency drivers.
- **Value:** agency and overtime spend that stops (cash). California ratios (med-surg 1:5, step-down 1:3, telemetry 1:4) are law there; elsewhere ratios are policy.
- **Difficulty:** tier 3; rung 1-3.
- **Traps:** scheduled, clocked and assigned hours differ; floats without cost-centre transfers put hours on the wrong unit; individual-level views are labour-relations sensitive.
- **See:** `inpatient-flow-capacity.md` section 9; `hospital-operations.md` section 9.

### BF-05 Where are the pumps, and can we return rentals?
- **Who cares:** clinical engineering, supply chain, nurse managers. Tempo: shift (find) and monthly (fleet size).
- **Question:** "Where are the 1,100 pumps, which units hoard them, and how many rentals can go back?"
- **Data:** RTLS tag location (zone, enter, exit) where pumps are tagged; pump server events (infusing or idle, last contact); CMMS asset records; rental invoices.
- **Logic:** pumps infusing at the daily peak over fleet; idle pumps by zone; hoarding = idle pumps above PAR (periodic automatic replenishment level) on a unit.
- **Action:** equipment distribution redistributes; supply chain returns rentals.
- **Value:** rental returns are cash from invoices; peak utilisation often well under 50% of fleet (rule of thumb).
- **Difficulty:** tier 2; rung 1-3.
- **Traps:** RTLS confidence and dead batteries; soiled-utility pumps count as unavailable, not idle.
- **See:** `devices-nursecall-rtls.md` sections 5 and 9.

### BF-06 Temperature excursions (vaccines, blood, medications)
- **Who cares:** pharmacy, lab and blood bank, facilities. Tempo: minutes (alarm) and monthly (compliance).
- **Question:** "Which refrigerators went out of range, for how long, and was each excursion acknowledged?"
- **Data:** temperature monitoring readings every 5 to 15 minutes (sensor, value, status, excursion, acknowledgement).
- **Logic:** contiguous out-of-range periods per sensor; unacknowledged excursions; units mixing C and F after upgrades.
- **Action:** pharmacy or lab quarantines product and assesses stability; facilities repairs the unit.
- **Value:** zero unreported excursions; product waste avoided from the site's own records.
- **Difficulty:** tier 2; rung 2.
- **Traps:** door-open spikes during stocking; sensor maintenance gaps look like silence.
- **See:** `devices-nursecall-rtls.md` section 10.

### BF-07 Did the isolation room hold negative pressure?
- **Who cares:** infection prevention, facilities. Tempo: minutes and per-stay review.
- **Question:** "Did room 4130 hold negative pressure the whole time an airborne-isolation patient was there?"
- **Data:** building management system (BMS) differential-pressure points for airborne infection isolation rooms (AIIR), every few minutes; ADT location history; isolation status from the EHR (an order or flag, varies by site).
- **Logic:** minutes at or beyond the setpoint over occupied isolation minutes per stay.
- **Action:** facilities fixes the room; infection prevention moves the patient if needed.
- **Value:** AIIR pressure compliance (100% target; ASHRAE 170, CDC).
- **Difficulty:** tier 2; rung 2.
- **Traps:** pressure units (inches of water versus pascals); door-open transients; BMS clocks without offsets.
- **See:** `devices-nursecall-rtls.md` section 10.

### BF-08 Staff duress response by zone
- **Who cares:** security director, ED nurse manager, workplace-violence committee. Tempo: minutes and monthly.
- **Question:** "How fast does security reach a staff duress press, and where are the slow zones?"
- **Data:** RTLS duress-button events (tag, zone, time); security dispatch log (assigned, on scene); ED and behavioral health locations.
- **Logic:** press to on-scene by zone, hour and shift.
- **Action:** security adjusts post positions; facilities adds coverage in dead zones.
- **Value:** response time distribution; staff-reported confidence.
- **Difficulty:** tier 2; rung 1-2.
- **Traps:** drills and test presses; staff location data is sensitive outside the incident itself.
- **See:** `devices-nursecall-rtls.md` sections 9 and 15.

### BF-09 Diversion spillover across the system
- **Who cares:** system command center, regional EMS, KVN and KVL ED leaders. Tempo: minutes to monthly.
- **Question:** "When KVMC went on diversion, did KVN's ED absorb the ambulances, and did it then board?"
- **Data:** diversion log (facility, service, start, end, reason; manual, minutes to hours); A04 at KVN and KVL with PV2-38 ambulance codes where sent; boarders at each site (PF-03).
- **Logic:** ambulance arrivals per hour at neighbours during KVMC diversion against the same hours without it.
- **Action:** command center balances load, accepts transfers, or ends diversion earlier.
- **Value:** diversion hours by cause (cyber-caused diversion is a board metric); transfers accepted.
- **Difficulty:** tier 1-2 (one enterprise EHR feeds all KVH sites); rung 1-3.
- **Traps:** many regions restrict or ban diversion; arrival mode is not always sent.
- **See:** `cybersecurity-downtime.md` sections 10 and 18; `ed-patient-flow.md` section 11.

## 9. Also worth considering (one-liners)

Each is sound and backed by a reference file; expand with the template when a customer asks.

- **Transfer-center declines for no bed** (CEO, strategy): declines by reason and hour from the transfer-center log; reason codes are often free text. `inpatient-flow-capacity.md`.
- **Weekend discharge gap and Monday gridlock** (COO, CNO): A03 by weekday against Monday 08:00 census and boarding. `hospital-operations.md`.
- **All-cause 30-day readmission screen** (quality): A03 joined to later A01/A06 on PID-3 through merges; same hospital only, not the official risk-adjusted measure. `hl7v2-workflows.md`.
- **Day-of-surgery cancellations** (periop business manager): SIU S15 inside 24 hours, reason from SCH-6 if sent; a moved case keeps its ID. `periop-ancillary-services.md`.
- **Specimen rejection and hemolysis by collecting unit** (core lab manager): SPM-21 reject reasons. `periop-ancillary-services.md`.
- **PACS QC queue and worklist misses** (PACS administrator): stores without accession, worklist C-FIND with zero matches. `fhir-dicom-x12.md`.
- **Clinic no-shows and late cancellations** (ambulatory operations): SIU S26 or no-show status, S15 inside 24 hours; no-shows filed days later. `hl7v2-workflows.md`.
- **Duplicate-record births** (HIM director): A40 merges and A11 cancels by registering desk and user (EVN-5). `audit-identity-privacy.md`.
- **Tube-system faults and STAT delays** (lab director): tube transaction and fault log joined to receive times. `devices-nursecall-rtls.md`.
- **Lobby and entrance busyness** (operations): Wi-Fi client counts and people counters against hour-of-week; a proxy, not a patient count. `devices-nursecall-rtls.md`.
- **Is the public wait-time number honest?** (patient experience, marketing): published figure against actual door-to-provider for patients arriving then. `ed-patient-flow.md`.
- **After-hours charting** (CMIO): access-log activity after shift end by role; a workload signal, not a performance one. `audit-identity-privacy.md`.
- **Stale executive dashboards** (CIO): last successful nightly load per source. `health-it-landscape.md`.

## 10. Picking a set for a workshop

| Audience | Lead | Second | Third |
|---|---|---|---|
| ED and nursing leaders | PF-01 | PF-03 | PF-04 |
| COO, capacity command center | PF-07 | PF-09 | PF-08 |
| CIO, integration team | IT-01 | IT-04 | IT-05 |
| CISO, SOC | SEC-01 | SEC-02 | SEC-08 |
| Privacy office | SEC-08 | SEC-09 | SEC-10 |
| Pharmacy and medication safety | CO-07 | CO-10 | CO-08 |
| CFO, revenue cycle | BF-01 | BF-03 | BF-02 |
| Mixed audience | One incident seen by all: IT-01 (ADT route to cabinets stalls) then CO-07 (overrides rise) then PF-01 (ED waits grow) then IT-02 (recovery) | | |

Use one story: KVMC on Sunday 6 December 2026, Dana Halvorsen arriving at 14:31; put any operating-room exercise on a weekday with its own invented identifiers. Start every workshop with IT-04 or PF-01 on raw messages; it teaches the event-to-state idea all others depend on. Progressive exercises and agenda: `use-case-design.md` section 13.

## 11. Mapping onto a search platform (Splunk)

This section applies when the workshop or demo tool is Splunk-based. HL7, X12, DICOM and vendor device logs have no Common Information Model (CIM) data model: index them under custom sourcetypes and extract fields at search time (PV1-3, EVN-6 and so on). Splunk's automatic timestamp recognition takes the first timestamp in an HL7 message, which is MSH-7: either point timestamp extraction at EVN, or compute an event time as EVN-6, then EVN-2, at search time and order and filter on it. Keep index time too, because receipt time minus MSH-7 is the queue-flush lag (IT-02). Security and identity sources map onto standard CIM data models (names checked against CIM documentation through search summaries; dataset lists vary by CIM version):

| Entries | Main data | CIM data model or approach |
|---|---|---|
| PF, CO, IT-03, IT-04, BF-03, BF-09 | HL7 v2 via `KVIE` | Custom sourcetype; state rebuild in search or a summary index |
| IT-01, IT-02, IT-05 | Engine statistics | Custom metrics or events; per-channel hour-of-week baselines |
| IT-06, SEC-02, SEC-09, SEC-10 | SSO, directory, VPN | Authentication; Change (its Account_Management dataset) for account and group changes |
| SEC-01, SEC-05 | EDR, directory, backup | Endpoint, Change, Authentication |
| SEC-04, SEC-06 | Firewall, NetFlow, DNS, IDS | Network_Traffic; Network_Resolution (DNS); Intrusion_Detection |
| IT-09, SEC-07 | API gateway, portal | Web for request logs; Authentication for log-ins |
| SEC-08 | EHR access log | Custom sourcetype (vendor format, illustrative), restricted index |
| BF-01, BF-02 | X12 files | Custom sourcetype; segment-level extraction |

Source-specific add-ons and sourcetype names belong in `splunk-mapping.md`; do not invent them here.

## 12. Pitfalls and realism rules

- **A real-time label on a nightly source** is the fastest way to lose an informatics audience. Expected discharge dates, flowsheets, diagnoses, BCMA audit and most EHR reports are nightly unless the site has a live interface.
- **Data the hospital does not have:** bed cleaning status in ADT; acuity in ADT; real-time denials; staff-level productivity that unions have agreed to; monitor waveforms in the chart; outside-hospital readmissions from ADT; EMS offload times inside the hospital's own systems.
- **Every interval needs its definition** (start event, end event, clock) and a balancing metric (door-to-provider with length of stay and LWBS; first-case starts with turnover; override rate with verification time).
- **Outage windows poison derived metrics**: ED and lab turnaround, census, diversion analytics and privacy alerts (back-entry looks like snooping, overrides look like diversion). Keep a downtime calendar and annotate.
- **Name the owner, not the user**: the lab uses the LIS but lab IS owns it; nursing uses monitors but clinical engineering owns them; EVS may be an outsourced vendor holding its own data.
- **Value is cash, capacity or quality**, never hours multiplied by cost per day or OR cost per minute; the hospital's finance team owns the number.
- **Synthetic data only**, following `reference-hospital.md`: MRN 8 digits with authority `KVH`, visit numbers starting `31`, `ZZTEST` test patients, staff such as login `mokafor`, invented vendor event names labelled illustrative.
- **Vendor names hedged**: say "Epic-style" or "Oracle Health-style" unless certain; module names are a credibility test (`health-it-landscape.md` section 14).

## 13. Sources

This file is derived: every fact comes from the skill's own reference files, which carry their own sources. Files used: `use-case-design.md`, `reference-hospital.md`, `ed-patient-flow.md`, `inpatient-flow-capacity.md`, `hospital-operations.md`, `periop-ancillary-services.md`, `hl7v2-workflows.md`, `health-it-landscape.md`, `audit-identity-privacy.md`, `devices-nursecall-rtls.md`, `fhir-dicom-x12.md`, `cybersecurity-downtime.md`. No web page was read in full while checking this file. The points below were checked only through search-result summaries of these pages (not opened), so treat them as second-hand:

- AAA-03 codes 42, 72, 75: [X12 RFI 1716](https://x12.org/resources/requests-for-interpretation/rfi-1716-271-2100c-aaa03-42), [Stedi: AAA eligibility errors](https://www.stedi.com/blog/aaa-eligibility-errors-in-plain-english); they agree with `fhir-dicom-x12.md` section 9.
- `HH`, `LL`, `AA` meanings and later "critical" labels: [HL7 v2.5 table 0078 (hl7.eu)](https://www.hl7.eu/HL7v2x/v25/hl7v25tab0078.htm), [FHIR R4 v2-0078 value set](https://hl7.org/fhir/R4/v2/0078/v2-0078.vs.xml.html).
- MOON owed to Original Medicare and Medicare Advantage enrollees: [CMS, FFS & MA MOON](https://www.cms.gov/medicare/forms-notices/beneficiary-notices-initiative/ffs-ma-moon).
- Observation start time: secondary summaries of Medicare Claims Processing Manual chapter 4, section 290.2.2 (the manual itself was not read).
- CIM data model and dataset names: [Splunk CIM, Change data model](https://docs.splunk.com/Documentation/CIM/latest/User/Change) and [CIM 4.3.0 overview](https://docs.splunk.com/Documentation/CIM/4.3.0/User).
- Field positions FT1-4/5/6/7, SCH-6, SPM-21, EVN-5 and PV1-16 come from the finished reference files (`hl7v2-workflows.md` section 7, `periop-ancillary-services.md` sections 3 and 10, `audit-identity-privacy.md` sections 5 and 6). Windows event IDs 4720, 4728 and 4732 are from general knowledge, not checked.
