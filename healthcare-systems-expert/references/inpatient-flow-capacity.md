# Inpatient flow and capacity: from bed request to discharge

> **When to read this:** when a question or use case involves getting a patient into an inpatient bed, keeping beds turning over, observation versus inpatient status, discharge delays, capacity huddles and surge, nurse staffing, or patient transport, and you need to know which system records each step and how to rebuild unit census or bed state from events. The ED side of boarding is in `ed-patient-flow.md`; house-wide governance and the money in `hospital-operations.md`; message-level ADT detail in `hl7v2-workflows.md` and `hl7v2-reference.md`.

## Contents
1. The 60-second mental model
2. Ways in and the admit decision
3. Bed request to occupied bed: placement
4. The inpatient ADT lifecycle and rebuilding census
5. Bed turnover: environmental services and transport
6. Patient status: observation, inpatient and utilization review
7. Discharge and its barriers
8. Capacity huddles, surge levels and boarding from the inpatient side
9. Nurse staffing: grids, ratios, acuity and the float pool
10. Life on the unit: what leaves data
11. Data sources and logs
12. Metrics and benchmarks
13. Pitfalls and realism rules
14. Use-case seeds
15. Sources

## 1. The 60-second mental model

An inpatient bed is a loop: **request, assign, clean, occupy, discharge, dirty, clean, available**. Every arc of that loop is owned by a different team (placement, unit charge nurse, environmental services, transport, physicians, case management), and each team records its piece in a different system. The hospital runs out of beds far more often because the loop is slow than because beds do not exist: a 420-bed hospital at 85% average occupancy is "full" at 14:00 because morning admissions and post-operative patients arrive before the day's discharges leave.

Four facts drive almost everything:

- **Arrivals peak before departures.** Elective surgery and ED admissions build from late morning; discharges cluster from about 12:00 to 17:00 (rule of thumb). The gap shows up as ED boarders and post-anaesthesia care unit (PACU) holds.
- **A bed is not capacity unless it is clean and staffed.** "Physically empty" beds that are dirty, blocked (isolation partner, broken equipment) or unstaffed are not available. Bed-management dashboards distinguish these; ADT does not.
- **Status is money and rules, not location.** An observation patient and an inpatient can lie in identical beds on the same unit; the difference drives billing, Medicare skilled-nursing eligibility and patient notices (section 6).
- **Systems emit events, not states.** Census, bed status and "who is waiting for what" must be rebuilt from ADT, bed-board, environmental services (EVS) and transport event streams, and every one of those streams has cancels, late entries and back-timed events (section 4).

At Kestrel Valley Medical Center (KVMC, see `reference-hospital.md`): about 26,000 inpatient discharges a year (roughly 70 a day, more on weekdays, fewer on weekends), about 7,500 observation stays, an average daily census of about 357 in 420 staffed beds, and about 57% of admissions arriving through the ED.

## 2. Ways in and the admit decision

| Route | How it starts | Where it is recorded | Typical share / note |
|---|---|---|---|
| ED admission | ED physician calls hospitalist or specialty; admitting physician enters admit (or observation) order; bed request created | EHR order; bed request in bed-management or the EHR's patient-flow module | Largest route at most community hospitals (KVMC about 57%) |
| Direct admission | Clinic or physician office sends patient straight to a unit or admitting area | Pre-admit (ADT A05) or admit (A01) when the patient arrives; often a placement request first | Small but disruptive: needs a bed that the ED is also waiting for |
| Transfer in | Outside hospital calls the transfer center; accepting physician agrees; placement finds a bed; transport arranged (ground or air) | Transfer-center software (call log, accept or decline, reason); later a pre-admit or admit in ADT | ICU and specialty heavy at tertiary centres; declines for "no bed" are a key capacity signal |
| Post-operative | Surgery booked with a planned post-op bed (inpatient or "extended recovery"/outpatient in a bed) | OR schedule plus bed request; status often changes after surgery | Elective schedule is the most predictable arrival stream: plan beds from it |
| Labor and delivery | Mother presents to OB triage; admitted to L&D; moves to mother-baby; newborn gets its own encounter | ADT for mother and newborn (A01/A04 for newborn varies) | Self-contained flow; rarely competes for general beds |

The admit order usually specifies **level of care** (ICU, progressive/step-down, telemetry, med-surg), **status** (inpatient or observation), **service and attending**, and constraints. Time stamps that matter: decision to admit (often the admit order or the hospitalist "accepted" time), bed request, bed assigned, bed ready, patient arrived. Which of those exist as discrete timestamps varies by site and build.

## 3. Bed request to occupied bed: placement

**Who places.** A patient placement (bed management) team, usually 24/7, often co-located with the transfer center in a capacity command centre, under the house supervisor (nursing supervisor) out of hours. In smaller hospitals the house supervisor does it alone.

**Constraints the placement coordinator juggles**, roughly in order of how hard they bind:

1. Level of care and monitoring (telemetry boxes are finite; KVMC has 180 transmitters).
2. Isolation: airborne-infection isolation (negative-pressure) rooms for suspected TB, measles, varicella; contact or enteric precautions (MRSA, C. difficile) needing a private room or a cohort partner.
3. Semi-private rooms: sex matching and isolation compatibility. In KVMC unit 5N (semi-private), a C. difficile patient in 5304-A blocks 5304-B: the bed is "empty" but not available.
4. Service and geographic cohorting (hospitalist teams assigned to units, orthopaedics to 6W, oncology to 6E).
5. Special needs: bariatric bed, sitter or safety room for behavioural risk, fall risk near the station, neutropenic precautions.
6. Staffing: the unit has the bed but not the nurse ("the bed is closed for staffing").

**The timestamp chain and its gaps:**

| Interval | What happens | Usual cause of delay |
|---|---|---|
| Admit decision to bed request | Hospitalist evaluates; orders entered | Waiting for admitting physician to see patient; disagreement on level of care or status |
| Bed request to bed assigned | Placement matches request to a bed | No clean bed of the right type; waiting for a known discharge |
| Bed assigned to bed ready | Bed is dirty or the current occupant has not left | Discharge not yet executed; EVS backlog |
| Bed ready to report given | ED nurse gives handoff to receiving nurse | Receiving nurse busy, shift change, unit "slowing" admissions |
| Report to transport requested to arrival | Transport job dispatched; patient moved | Transport backlog; patient needs monitor or nurse escort (ICU, tele) |

Insider detail: units commonly resist arrivals during the hour around shift change (roughly 06:45 to 07:45 and 18:45 to 19:45 for 12-hour shifts) and some sites formalise this as a "no transfer" window. A long "bed ready to arrival" interval with a clean bed is a unit-acceptance problem, not an EVS problem; separating those two intervals is the single most useful thing a flow dashboard can do.

**Where the data lives.** The bed request, assignment and readiness live in a bed-management system: either the EHR's own module (in Epic this is part of Grand Central, its ADT and patient-flow application, which also covers EVS and transport at many sites) or a standalone vendor such as TeleTracking. A standalone system gets ADT from the integration engine (KVMC: `KVIE`) to know who is in which bed; an EHR-native module sees ADT internally. Either way it generates its own events (request created, bed assigned, bed status changed, job created). Bed assignment may or may not produce an ADT message: some builds send a pending transfer (A15) or pending admit (A14) carrying the assigned bed in PV1-42 (pending location); many send nothing until the patient arrives.

**Assignments churn.** A busy placement desk reassigns a patient two or three times (a better-matched bed opens, a discharge falls through, the ED patient's level of care changes). Take the last assignment for interval metrics, and count reassignments per request as their own signal: high churn means placement is chasing discharges that were forecast but not executed.

## 4. The inpatient ADT lifecycle and rebuilding census

Field-level detail is in `hl7v2-reference.md` and `hl7v2-workflows.md`; this is the inpatient summary.

| Event | Trigger | Meaning for census | Common trap |
|---|---|---|---|
| A01 | Admit | Patient joins inpatient census at PV1-3 | Some sites send A01 at the admit order while the patient is still in the ED |
| A06 | Change outpatient/ED to inpatient | Class change, same encounter | Other sites send a new A01 instead (settled site variant) |
| A07 | Change inpatient to outpatient | Class change (for example status downgrade) | Rarely sent; often an A08 with a new PV1-2 or patient type |
| A02 | Transfer | Patient leaves PV1-6 (prior location), occupies PV1-3 | Entered after the fact; event time (EVN-6) earlier than send time |
| A03 | Discharge | Patient leaves census; disposition in PV1-36, time in PV1-45 | Discharge "in the system" can be hours after physical departure, or before it |
| A08 | Update patient information | No movement, but may change class, service, attending | Used as a catch-all; filter carefully |
| A11 / A12 / A13 | Cancel admit / cancel transfer / cancel discharge | Undo the prior event | Must be applied, or census drifts. Per the standard, A12 carries the pre-transfer location in PV1-3 and A13 carries the post-cancel location in PV1-3 (the patient is back in the bed) |
| A14 / A15 / A16 | Pending admit / pending transfer / pending discharge | No census change; signal of intent | Many sites never send them |
| A27 / A26 / A25 | Cancel pending admit / transfer / discharge | Undo the pending signal | Pending events without cancels create phantom future movement |
| A17 | Swap patients | Two patients exchange beds in one message (two PID/PV1 groups) | Parsers that read only the first PID group lose one patient |
| A21 / A22 | Leave of absence / return | Patient temporarily out (therapeutic pass, rare in acute care) | Include or exclude from census by local rule |
| A20 | Bed status update (NPU segment) | Bed, not patient | Exists in the standard; seldom sent (settled) |

**Example: telemetry admission from the ED, then discharge to skilled nursing.** Synthetic patient Tomas Lindqvist (male, born 2 August 1951), MRN `40733190`, visit `3104461207`, account `70023321476`. He is admitted from ED room 14 to telemetry unit 5W, room 5112, bed A. The admit order was signed at 17:52 on 6 December 2026; the patient physically arrived on 5W at 21:39 and the A02 was filed at 21:45.

```
MSH|^~\&|EHR|KVMC|KVIE|KVH|20261206214512-0600||ADT^A02^ADT_A02|KV00918273|P|2.5.1
EVN|A02|20261206214508-0600||||20261206213900-0600
PID|1||40733190^^^KVH^MR||LINDQVIST^TOMAS^E||19510802|M||||||||||70023321476
PV1|1|I|5W^5112^A^KVMC|E||KVED^ED14^A^KVMC|P20417^ARCHAMBAULT^NADIA^^^^^^KVH|||MED|||||||||3104461207
```

Reading it: EVN-2 (`20261206214508-0600`) is when the transfer was recorded; EVN-6 (`20261206213900-0600`) is when it happened; MSH-7 is when the message was sent. PV1-2 `I` shows he was already an inpatient (this site changes class at the admit order, so his roughly four hours as a boarder appear in ADT as an inpatient sitting in an ED location). PV1-3 is the new bed, PV1-6 the prior location, PV1-10 `MED` the hospital service, PV1-19 the visit number, PID-18 the account.

Three days later he is discharged to a skilled nursing facility. The order was signed at 10:05; he left by stretcher van at 14:20; the unit clerk filed the discharge at 14:31.

```
MSH|^~\&|EHR|KVMC|KVIE|KVH|20261209143115-0600||ADT^A03^ADT_A03|KV00977140|P|2.5.1
EVN|A03|20261209143110-0600||||20261209142000-0600
PID|1||40733190^^^KVH^MR||LINDQVIST^TOMAS^E||19510802|M||||||||||70023321476
PV1|1|I|5W^5112^A^KVMC|E||KVED^ED14^A^KVMC|P20417^ARCHAMBAULT^NADIA^^^^^^KVH|||MED|||||||||3104461207|||||||||||||||||03||||||||20261206175200-0600|20261209142000-0600
```

Here PV1-36 is `03` (discharged to a skilled nursing facility, from the UB-04 discharge status list that US sites usually load into user-defined table 0112), PV1-44 is the admit date and time and PV1-45 the discharge date and time. PV1-44 to PV1-45 spans three inpatient midnights, which is what makes him eligible for a Traditional Medicare SNF stay (section 6); had he spent the first night in observation, he would not be. Note the 4 h 15 min from discharge order to departure: that interval is invisible in ADT and must come from the order (or the case-management record).

**If the site sends bed status.** A minority of builds emit A20 from the bed-management system:

```
MSH|^~\&|BEDMGMT|KVMC|KVIE|KVH|20261209143118-0600||ADT^A20^ADT_A20|BM00450021|P|2.5.1
EVN|A20|20261209143117-0600
NPU|5W^5112^A^KVMC|H
```

NPU-1 is the bed location and NPU-2 the bed status from HL7 table 0116 (`H` housekeeping, meaning dirty; see section 5 for the suggested values). Table 0116 is user-defined, so a site may extend or replace those values.

**Rebuilding census from ADT.** Replay events in event-time order (EVN-6, falling back to EVN-2) per visit number; apply cancels as reversals; take each visit's location and class at the cut-off time.

- **Unit census now**: visits whose last applied movement is an admit, transfer, class change, cancel-transfer or cancel-discharge, grouped by the unit component of PV1-3.
- **Midnight census**: the same at 23:59:59 local time each day; **patient days** are the sum of midnight censuses. A patient admitted and discharged the same day is usually counted as one patient day by convention, although the midnight snapshot misses them: check the finance definition before comparing.
- **Observation hours**: from the observation start to discharge or conversion to inpatient. For billing, the start is the documented time observation care began under the order, not the order timestamp; in a feed, the status-change event is the nearest proxy. Observation patients are excluded from inpatient days but occupy beds, so an operational occupancy figure must include them.

A minimal sketch of the 6 December midnight census in a pipe-style search language (illustrative and untested; field names such as `evn_6`, `pv1_3_1` and `pv1_19` stand for the parsed HL7 fields, and the first line stands for however your platform selects ADT messages):

```
<ADT messages, from 120 days ago to tomorrow>
    trigger IN ("A01","A02","A03","A06","A07","A08","A11","A12","A13") NOT pid_5_1=ZZTEST
| eval evt=strptime(coalesce(evn_6, evn_2), "%Y%m%d%H%M%S%z")
| where evt < strptime("20261207000000-0600", "%Y%m%d%H%M%S%z")
| eval _time=evt, move=if(trigger="A08", null(), trigger)
| stats latest(move) as last_move latest(pv1_3_1) as unit latest(pv1_2) as class by pv1_19
| where isnotnull(last_move) AND NOT in(last_move, "A03", "A11") AND class="I"
| stats count as midnight_census by unit
```

Why it is shaped this way: the filter is on event time, not on the platform's own event timestamp (usually MSH-7), so a discharge filed at 00:10 and back-timed to 23:50 still counts; the search window must reach back past the longest current stay (or start from a census snapshot), or long-stayers whose A01 is older than the window vanish; and A08 is allowed to update location and class but not to decide whether the patient is still here, because A08s routinely arrive after discharge (coding and disposition corrections) and would otherwise resurrect discharged patients. A boarder at a site that changes class at the admit order appears under unit `KVED`.

Simplifications that will bite: A12 must restore the pre-transfer location (the standard puts it in PV1-3 on the A12; confirm the site follows that), A17 carries two patients, merges (A34/A40) change identifiers, `ZZTEST` patients must be excluded, and an observation patient whose class uses a site-specific code is silently excluded or included depending on how `class` is mapped (PV1-2 has no standard observation value: look at PV1-18 patient type or a site code).

## 5. Bed turnover: environmental services and transport

**The bed status lifecycle** (names vary by product; HL7 table 0116 suggested values in brackets: the table has only C, H, O, U, K and I, so states such as "clean in progress" exist only in the bed-management system):

| State | Meaning | Entered by |
|---|---|---|
| Occupied (`O`) | Patient in bed | ADT admit or transfer |
| Dirty / housekeeping (`H`) | Patient left; needs cleaning | ADT discharge or transfer-out, often automatic |
| Clean in progress | EVS staff accepted and started | EVS worker on handheld or phone |
| Available / unoccupied (`U`) | Clean and ready | EVS completion, sometimes after a supervisor check |
| Blocked / closed (`C`) | Not usable: maintenance, staffing, isolation partner | Placement or charge nurse |
| Contaminated (`K`) / isolated (`I`) | Needs isolation clean or held for isolation | Varies by build |

**EVS job lifecycle.** Discharge in ADT sets the bed dirty, which creates an EVS job (or the unit marks the bed dirty manually when the patient leaves before the discharge is filed). Job states: requested, assigned (dispatched to a named worker), in progress, completed, sometimes inspected. Priorities: "stat" for beds with an ED or PACU patient already assigned. Clean types: daily (occupied room), discharge, isolation discharge (longer; C. difficile rooms need a sporicidal agent), and terminal clean. Ultraviolet disinfection devices add a cycle and have their own run logs.

Typical intervals (rule of thumb, varies by site and shift): response time (dirty to in progress) 15 to 45 minutes, clean time 30 to 45 minutes for a standard discharge clean and longer for isolation, so end to end commonly 45 to 90 minutes, with evenings and nights slower because EVS staffing is thinner. Older deployments recorded EVS status by staff dialling a phone code into the bed-tracking system; newer ones use a mobile app. Both make "complete" taps late or batched: a worker who finishes three rooms and taps them all at once produces three identical completion times.

**Transport job lifecycle**: requested (by unit, placement, imaging or discharge), dispatched or assigned, acknowledged, in progress (patient picked up), completed (dropped off), with cancel and delay reasons. Job types: admission (ED to unit), inter-unit transfer, to and from imaging or procedures, discharge to lobby or discharge lounge, specimen and equipment runs at some sites. Typical internal job times are commonly quoted at 20 to 30 minutes from request to completion (rule of thumb). Monitored patients (telemetry, ICU) need a nurse or a portable monitor, so their transport time depends on nurse availability, not the transporter.

**What the logs look like** (illustrative: vendor formats are proprietary):

```
2026-12-09T14:31:17-06:00 bedmgmt event=BED_STATUS bed=5W-5112-A old=OCCUPIED new=DIRTY trigger=ADT_A03 visit=3104461207
2026-12-09T14:31:18-06:00 evs event=JOB_CREATED job=EVS2612090417 bed=5W-5112-A type=DISCHARGE priority=ROUTINE isolation=NONE
2026-12-09T14:52:40-06:00 evs event=JOB_ASSIGNED job=EVS2612090417 emp=E118204
2026-12-09T15:06:05-06:00 evs event=JOB_STARTED job=EVS2612090417 emp=E118204
2026-12-09T15:41:47-06:00 evs event=JOB_COMPLETED job=EVS2612090417 emp=E118204 clean_min=35.7
2026-12-09T15:41:48-06:00 bedmgmt event=BED_STATUS bed=5W-5112-A old=DIRTY new=AVAILABLE trigger=EVS
```

Note that the bed went dirty at 14:31, a few seconds after the A03 left the EHR (MSH-7 14:31:15), although the patient left at 14:20: the 11 minutes are lost to the EVS clock unless the unit marks the bed dirty at departure. Response time here is 35 minutes (dirty to started) and turnaround 70 minutes (dirty to available).

The next patient for that bed is an ED admission. Her transport job (illustrative format; synthetic patient, visit `3104462950`):

```
2026-12-09T15:48:20-06:00 transport event=JOB_CREATED job=TR2612090655 type=ADMISSION from=KVED-ED22-A to=5W-5112-A mode=STRETCHER monitor=Y visit=3104462950 requested_by=lfairholm
2026-12-09T15:58:02-06:00 transport event=JOB_ASSIGNED job=TR2612090655 emp=E120377
2026-12-09T16:06:44-06:00 transport event=JOB_DELAYED job=TR2612090655 reason=WAITING_ON_RN
2026-12-09T16:19:30-06:00 transport event=PATIENT_PICKED_UP job=TR2612090655
2026-12-09T16:31:55-06:00 transport event=JOB_COMPLETED job=TR2612090655
```

The 13-minute delay coded "waiting on RN" is typical for a telemetry patient who needs a nurse or portable monitor for the trip; the 43-minute total is the transport system's number, while the unit will see the A02 only when the receiving nurse completes arrival in the EHR, perhaps several minutes later.

**Rebuilding bed state.** Bed-management event streams are easier to replay than ADT because each event names the bed and the new status, but the same rules apply: order by event time, keep the last status per bed at the cut-off, and treat any bed stuck in a transitional state (dirty or clean in progress for many hours) as a data-quality flag (a missed completion tap) rather than a real dirty bed. Cross-check against ADT: a bed that ADT says is occupied but bed management says is available means one system missed a message.

## 6. Patient status: observation, inpatient and utilization review

**Observation** is an outpatient service: the patient is in a bed being assessed or treated to decide whether admission is needed. **Inpatient** status requires an inpatient admission order from a qualified practitioner and, for Medicare, is judged against the two-midnight rule. **Outpatient in a bed / extended recovery** is used after outpatient surgery. All three can look the same on the bed board.

**The two-midnight rule** (Medicare, admissions on or after 1 October 2013; 42 CFR 412.3): inpatient admission is generally appropriate when the admitting practitioner expects the patient to need medically necessary hospital care spanning at least two midnights; time already spent in the hospital as an outpatient (ED, observation) counts toward that expectation. Procedures on the Medicare inpatient-only list are appropriate as inpatient regardless. Shorter inpatient stays can still be justified case by case. For coverage from 1 January 2024, the CY2024 Medicare Advantage final rule (CMS-4201-F) requires Medicare Advantage plans to follow the inpatient admission criteria of 42 CFR 412.3 (written into 42 CFR 422.101(b)(2)): the two-midnight benchmark, the case-by-case exception and the inpatient-only list. The separate two-midnight *presumption* (a fee-for-service medical-review instruction that limits review of stays crossing two midnights) does not bind them, per CMS's February 2024 FAQ as reported in secondary summaries, so plans can still review and deny, and observation-versus-inpatient disputes with plans remain a daily case-management task.

**Why status matters operationally:**

- Traditional Medicare covers a skilled nursing facility (SNF) stay only after three consecutive inpatient midnights; observation days do not count. Status therefore drives discharge options. Many Medicare Advantage plans, and some accountable-care arrangements under a CMS waiver, drop the three-day requirement, so check the payer before assuming.
- The Medicare Outpatient Observation Notice (MOON, 42 CFR 489.20(y)) must be given to Medicare beneficiaries receiving observation services as outpatients for more than 24 hours, no later than 36 hours after observation begins, or sooner if the patient is transferred, discharged or admitted; it may be given before 24 hours. It needs a signature (or a staff attestation if the patient refuses) and an oral explanation. The Important Message from Medicare (IM, 42 CFR 405.1205) must be given to inpatients at or near admission and no later than two calendar days after it, and a follow-up copy as far ahead of discharge as possible but not more than two calendar days before it (not needed if the first copy was delivered within two calendar days of discharge). "Within 48 hours" is a common misstatement: the rule is calendar days. At many sites patient access delivers the first IM at registration and case management the follow-up, so the two copies come from different roles and sometimes different screens. Both notices create signature timestamps in the EHR, and "MOON due" and "IM follow-up due" worklists are a natural real-time use case.
- Changing inpatient to observation before discharge requires a utilization review committee physician's concurrence (and the attending's), must happen while the patient is still in hospital, and is billed with condition code 44.
- Observation is billed by the hour, so observation start and end times are audited.

**Utilization review (UR)**: a Medicare Condition of Participation (42 CFR 482.30). UR nurses review new admissions (typically within one business day) and continued stays against screening criteria (the two commercial sets are InterQual and MCG), escalate doubtful cases to a physician advisor (who also takes the "peer-to-peer" calls with a plan's medical director after a denial), and exchange clinical reviews with payers, who issue authorization numbers and approved days. Data trail: UR review records with criteria met or not met, status recommendation, payer reference number, denial or "pended" status; these live in the case-management module or a separate UR platform and are rarely interfaced in real time.

**Status in the data.** Status changes appear as A06/A07 at some sites and as A08 with changed PV1-2, PV1-18 (patient type) or hospital service at others. Observation-to-inpatient conversions commonly happen the morning after arrival when UR reviews overnight admissions, so a cluster of class changes around 08:00 to 11:00 on weekdays is normal. Retrospective changes after discharge exist and are invisible to anyone who stopped listening at A03.

## 7. Discharge and its barriers

**The happy path**: medically ready, discharge order, medication reconciliation and prescriptions (often filled by an outpatient pharmacy delivering to the bedside, "meds to beds"), patient education and after-visit summary, equipment delivered, ride arrives, nurse removes lines and completes discharge navigator, patient leaves, discharge filed in ADT, bed goes dirty.

**Barriers, in roughly the order they bite during a day:**

1. **Medical readiness and the decision.** Waiting for a consultant's sign-off, a test result, an imaging read, a procedure slot, or therapy evaluation (the physical therapy recommendation usually decides home versus facility). Many stays are extended by one day because a test ordered on day two was not performed until day three.
2. **The discharge order is late.** Hospitalists round on 16 to 20 patients; discharges are prioritised but compete with new admissions and sick patients. Some sites have "discharge order by 10:00" goals.
3. **Discharge execution.** Medication reconciliation, prescriptions with prior authorization, teaching (insulin, anticoagulants, new devices), durable medical equipment (oxygen, walker, hospital bed), home infusion set-up.
4. **Transport home.** Family available after work; wheelchair van or stretcher transport scheduled for mid-afternoon.
5. **Post-acute placement.** Referral to SNFs, inpatient rehabilitation, long-term acute care, home health or hospice, sent through e-referral platforms; waiting for acceptance, a bed, and payer authorization (Medicare Advantage and commercial plans often require prior authorization for SNF and rehab, and weekend responses are slow).
6. **Social and legal barriers.** No safe discharge address, homelessness, needing a guardian or conservator, uninsured patients that facilities will not accept, patients on dialysis or ventilators that few facilities take. These are the "long stayers" whose days are counted in weeks.

**Case management** (registered nurse case managers plus social workers) owns barriers 5 and 6 and the discharge-planning work the CMS Condition of Participation requires (42 CFR 482.43), including offering the patient a choice of post-acute providers. It maintains the **expected discharge date (EDD)** agreed at rounds (the attending owns the medical estimate; case management keeps it current), and in many hospitals records **avoidable days** with a delay-reason code (for example "awaiting SNF bed", "awaiting payer authorization", "awaiting guardianship") once the patient is medically ready. Data trail: EDD and readiness flags in the EHR (sometimes in PV2-9, expected discharge date, though more often in a case-management record that is not interfaced), referral sent, viewed, accepted and declined events in the e-referral platform, and avoidable-day entries, usually entered daily during working hours and therefore one business day stale.

**Multidisciplinary rounds** (morning, at bedside or a board: physician, charge nurse, case manager, therapy, pharmacy) set the day's plan and update the EDD. Patients flagged "discharge today" at rounds are the morning bed forecast for placement.

**Discharge before noon.** Many hospitals target a share of discharges before noon to free beds for afternoon arrivals. The debate: a before-noon target can be met by holding a patient who was ready the previous evening, which lengthens stays, and published studies disagree on whether higher before-noon rates reduce ED boarding (unverified here: check current literature before quoting any effect size). The more robust lever is executing tomorrow's discharges early, which requires the order and the barriers to be cleared the day before.

**Discharge lounges** take patients who have their discharge order but wait for a ride or medications, freeing the bed; they work only if bed status changes when the patient leaves the room, not when they leave the building (look for a transfer to a lounge location, or a separate tracking event).

**The weekend dip.** Fewer discharges on Saturday and Sunday (lighter case management, consultants and post-acute facilities accepting fewer patients), while ED admissions continue, so Monday starts full. At KVMC scale, a plausible pattern is 80 or more discharges on a weekday and 45 to 55 on a Sunday (illustrative).

**Discharge disposition** travels in PV1-36 as a UB-04 patient discharge status code at most US sites:

| Code | Meaning |
|---|---|
| 01 | Home or self-care |
| 02 | Short-term general hospital for inpatient care |
| 03 | Skilled nursing facility with Medicare certification, in anticipation of covered skilled care (a swing bed in this hospital is 61) |
| 04 | Intermediate care facility (newer wording: facility providing custodial or supportive care; CMS directs transfers to a SNF without Medicare certification here) |
| 05 | Designated cancer centre or children's hospital |
| 06 | Home under care of an organised home health service |
| 07 | Left against medical advice or discontinued care |
| 09 | Admitted as an inpatient to this hospital (used on outpatient claims) |
| 20 | Expired |
| 21 | Discharged to court or law enforcement |
| 30 | Still a patient |
| 43 | Federal health care facility |
| 50 | Hospice, home |
| 51 | Hospice, medical facility |
| 61 | Hospital-based Medicare-approved swing bed |
| 62 | Inpatient rehabilitation facility or unit |
| 63 | Medicare-certified long-term care hospital |
| 64 | Nursing facility certified under Medicaid but not Medicare |
| 65 | Psychiatric hospital or psychiatric distinct part unit |
| 66 | Critical access hospital |
| 69 | Designated disaster alternative care site |
| 70 | Another type of health care institution not defined elsewhere |

Codes 81 to 95 repeat these destinations with a planned acute readmission (for example 83 is a Medicare-certified SNF with a planned readmission). Codes 40 to 42 appear only on hospice claims; 08, 71 and 72 were discontinued on 1 October 2005 but survive in old data. Code 05 changed meaning: its older definition was "another type of institution for inpatient care", which included psychiatric hospitals and units until they moved to 65 in January 2005, so a long history of 05 is not comparable across the change. Disposition is often corrected by health information management after discharge, so the value in the A03 is not always the final billed value.

## 8. Capacity huddles, surge levels and boarding from the inpatient side

**The bed huddle.** Most hospitals run one or more capacity huddles a day (commonly around 08:00 to 09:00, early afternoon, and before the evening shift), led by the house supervisor or capacity command centre: each unit's charge nurse reports census, pending discharges and their time, admissions pending, closed beds and staffing; placement reports ED boarders, PACU holds, transfer-centre requests and expected surgical admissions. Output: a forecast ("we need 38 beds by 19:00 and expect 31") and actions.

**Surge levels.** Hospitals define capacity levels (colours or numbers, for example green, yellow, orange, red, or a black or "internal disaster" level), triggered by ED boarders, occupancy, ICU beds and staffing. Typical escalation actions: expedite discharges, open surge beds or flex a unit (PACU or procedure areas as overnight inpatient space), call in staff with incentive pay, restrict transfers in, delay elective admissions, and ultimately request ambulance diversion where local rules allow. Some hospitals use a **full capacity protocol** that moves admitted boarders out of the ED into inpatient hallways, spreading the load across units (the approach associated with Stony Brook University Hospital). Triggers and levels are local policy; the data trail is usually a status board or a manual log, sometimes an incident-command entry, so the level change is rarely a clean machine event.

**Boarding seen from the inpatient side.** For the ED's view see `ed-patient-flow.md`. From the inpatient side: an admitted patient waiting in the ED is "ours" for orders (hospitalist) but not for nursing at most sites; some hospitals send inpatient nurses to care for boarders or count them on the receiving unit's census. In ADT, a boarder looks like an inpatient class at an ED location only where the class changes at the admit order (settled site variant); otherwise the admit or bed-request order is the only marker. **PACU holds** are the operating room's equivalent: post-op patients waiting for an inpatient or ICU bed occupy PACU bays, which then delays the next cases.

**ICU as the system constraint.** ICUs fill first and empty slowest. An ICU patient ready to step down needs a progressive care or telemetry bed; when none is free, the ICU bed is blocked, the ED holds a critical patient, and the OR may cancel a case needing post-operative ICU care. Track "ICU downgrade order to transfer" as its own metric; long intervals there propagate to every other queue.

**Unit transfers** (level-of-care changes, service changes, moving a patient to a cohort unit) consume the same placement, EVS and transport capacity as admissions and are often deferred at busy times. A transfer creates two bed events (dirty bed behind, occupied bed ahead) and an A02.

## 9. Nurse staffing: grids, ratios, acuity and the float pool

**How a shift gets staffed.** Schedules are built in four- or six-week cycles (often with self-scheduling), against a **staffing grid** per unit that sets the number of registered nurses (RNs) and nursing assistants for each census level. Two to four hours before each shift, the staffing office or house supervisor compares projected census and acuity with scheduled staff, then balances: float pool nurses, per diem staff, incentive or overtime shifts, travel or agency nurses, and when census is low, cancelling or putting staff "on call". At shift start the charge nurse makes **patient assignments**; these are recorded in the EHR as care-team or treatment-team assignments, which is the only reliable link between a named nurse and a patient.

**Ratios.** California mandates minimum nurse-to-patient ratios by unit type, for example 1:5 for medical-surgical, 1:4 for telemetry and 1:3 for step-down, with 1:2 in intensive care. The ratios apply at all times, including meal and rest breaks, which is why California units staff a "break nurse" and why a ratio-compliance report needs care-team assignment data at minute level, not shift totals. Other states use staffing committees, disclosure rules or narrower ratio laws; do not quote numeric ratios for other states without checking. Elsewhere, ratios are set by grids and union contracts.

**Acuity.** Patient classification systems weight patients by workload (drips, isolation, frequent assessments, confusion, total care), often derived automatically from EHR documentation. Acuity feeds the next shift's grid, but scores lag because they come from documentation that is itself charted late.

**Sitters and patient safety attendants** (one-to-one observation for suicide risk, delirium or falls) are a fast-growing cost and are drawn from the same pool as nursing assistants; sitter orders are in the EHR, sitter hours in time and attendance.

**Data trail** (this is where staffing analytics live or die):

| System | Record | Freshness | Notes |
|---|---|---|---|
| Time and attendance | Clock punches (employee number, badge, clock ID, time, punch type), cost-centre transfers, pay codes (regular, overtime, call-back, incentive) | Punches real time; timecards approved per pay period | UKG (formerly Kronos) is widely used; the December 2021 ransomware attack on UKG's Kronos Private Cloud left many hospitals on manual timekeeping for weeks |
| Scheduling and staffing | Scheduled shifts, open needs, float assignments, cancellations, agency bookings | Shift-level, updated through the day | Products include UKG, symplr and EHR-integrated tools; varies by site |
| EHR care-team assignment | Which nurse holds which patient, with start and end times | Real time, but often entered at the start of shift only | The join between staffing and outcomes |
| HR system | Job code, unit, FTE, hire and termination dates | Daily batch | Also the identity source for access provisioning (see `audit-identity-privacy.md`) |

Key caution: scheduled, clocked and at-the-bedside are three different numbers. A nurse clocked into 4W may be floated to 5W without a cost-centre transfer, so worked hours by unit drift from reality unless float transfers are punched.

What the trail looks like (illustrative formats: time-clock exports and staffing extracts are vendor-specific):

```
2026-12-09T06:52:31-06:00 timeclock clock=TC-4W-01 emp=E108846 badge=B5507719 punch=IN costcenter=4W paycode=REG
2026-12-09T11:02:10-06:00 timeclock clock=TC-5W-01 emp=E108846 badge=B5507719 punch=TRANSFER costcenter=5W paycode=REG
2026-12-09T15:00:00-06:00 staffing unit=5W shift=19:00 census_proj=29 grid_rn=7 sched_rn=6 need_rn=1 action=FLOAT_REQUEST
2026-12-09T19:24:45-06:00 timeclock clock=TC-5W-01 emp=E108846 badge=B5507719 punch=OUT costcenter=5W paycode=REG
```

The 19:24 punch-out, 24 minutes after a 19:00 shift end, is ordinary: handoff and late charting push most 12-hour shifts past their end, and incidental overtime of that kind is one of the cost signals staffing analysts look for.

A 12-hour day shift of 07:00 to 19:00 is typical for inpatient nursing; staffing decisions for the night shift are made in the mid-afternoon, which is why the 15:00 capacity huddle and the staffing office's need list must agree.

**Supply cabinets** leave a similar trail at the bedside level: automated supply cabinets on each unit record user (badge or employee number), item, quantity, and patient when the item is chargeable; refills by materials staff against PAR (periodic automatic replenishment) levels; and discrepancies. Weight-based and RFID cabinets record removals without a login. Supply transactions are a rough proxy for activity and for which patient was being cared for where. Pharmacy dispensing cabinets are covered in `periop-ancillary-services.md`.

```
2026-12-09T11:34:07-06:00 supplycab cabinet=SUP-5W-01 user=E108846 action=REMOVE item=GAUZE-4X4-STERILE qty=2 visit=3104461207 chargeable=N
2026-12-09T22:40:51-06:00 supplycab cabinet=SUP-5W-01 user=E131980 action=REFILL item=GAUZE-4X4-STERILE qty=14 par=30 onhand_after=30
```

(Illustrative; the cabinet name `SUP-5W-01` is an invented supply-cabinet counterpart to the `ADC-<unit>-<nn>` medication cabinet convention.)

## 10. Life on the unit: what leaves data

A compressed map of the nursing and physician day, for working out which activities can be seen in data:

| Activity | Where it is recorded | Visibility |
|---|---|---|
| Shift report and handoff (07:00 and 19:00 for 12-hour shifts) | Handoff tool or nothing | Often only the care-team assignment change |
| Vital signs (commonly every 4 hours on med-surg, more often on telemetry and step-down, continuous with hourly charting in ICU) | Flowsheets, often via device integration | Validated rows; device data may be time-stamped by the device, charting time by the EHR |
| Early-warning scores and rapid response calls | EHR score calculation; rapid response note; paging | Rapid response and code calls are discrete, countable events |
| Medication passes (09:00, 21:00 peaks) | Barcode medication administration records | See `periop-ancillary-services.md` |
| Hourly or purposeful rounding, turning, fall-risk checks | Flowsheet rows or rounding apps | Often charted in batches |
| Call lights and bed-exit alarms | Nurse call system | See `devices-nursecall-rtls.md` |
| Physician rounds, notes, orders, consults | EHR orders and notes (signed time and service time differ) | Orders are the clearest timestamps of decisions |
| Discharge order, medication reconciliation, discharge summary | EHR | Discharge summary often signed after the patient leaves |

**Units that flow differently:**

| Unit (KVMC code) | What is different | Data consequence |
|---|---|---|
| ICUs (`MICU`, `SICU`, `CVICU`) | Admissions from ED, OR and outside transfers; exit only by downgrade, death or rare direct discharge | Long "downgrade order to transfer" intervals; few A03s from ICU locations |
| Observation unit (`CDU`) | Protocol-driven stays, target under 24 to 48 hours | High turnover; status changes to inpatient move the patient (A02 plus class change) |
| Labor and delivery, mother-baby (`LD`, `2W`) | Mother moves L&D to mother-baby; newborn gets a separate encounter and often a temporary name | Newborn encounters appear mid-stream; mother-baby pairs must be linked for census |
| NICU (`NICU`) | Long stays, transfers in from other hospitals | Skews length of stay; exclude or segment |
| Behavioural health (`7N`) | Legal holds, locked unit, discharge often depends on court or placement | Avoidable days dominated by placement; disposition 21 (court or law enforcement) appears |
| Inpatient rehabilitation (`REHAB`) | Admission requires a rehab-specific assessment and is a separate level of care with its own payment rules | Transfers in from acute units look like A02 at some sites and a new encounter at others |

**Quality programmes that touch flow** (each leaves timestamps): falls and pressure injuries (incident reports, counted per 1,000 patient days), catheter and central-line days (device-day flowsheets feeding the infection denominators reported to the CDC's National Healthcare Safety Network), isolation precautions (an EHR flag that drives private-room placement), early mobility and delirium screening (flowsheets), sepsis and stroke timing (orders and results; ED-heavy), and readmission reduction (discharge disposition plus follow-up appointment scheduling).

Practical point: many timestamps describe when something was documented, not when it happened. Flowsheet rows can be back-timed to the observation time, orders can be entered with a past effective time, and transfers and discharges are often filed after the patient moved. Always ask which time a field holds.

## 11. Data sources and logs

| Source | What it records | Message or event and key fields | Owner | Freshness |
|---|---|---|---|---|
| ADT feed | Admits, transfers, discharges, class changes, cancels | ADT A01, A02, A03, A06, A08, A11-A13 (pending A14-A16 where sent); EVN-2, EVN-6, PV1-2, PV1-3, PV1-6, PV1-19, PV1-36, PV1-44, PV1-45 | Patient access / EHR ADT team; interface team | Seconds to minutes; but the clinical event may be hours earlier |
| Bed-management system | Bed requests, assignments, bed status, blocks, holds | Proprietary events (illustrative); occasionally ADT A20 with NPU | Patient placement / capacity centre | Real time |
| EVS tracking | Clean jobs, assignment, start, completion, inspection | Proprietary job events with job id, bed, employee, type, priority | EVS (often an outsourced vendor) | Real time, with late or batched taps |
| Patient transport dispatch | Transport jobs and delays | Proprietary job events: request, assign, pick up, drop off, cancel reason | Transport (often with EVS) | Real time |
| Transfer centre | Calls, accept or decline, reason, bed type requested | Call log and case records | Transfer centre | Real time; reason codes free text at many sites |
| EHR orders | Admit, observation, transfer, discharge orders | Order events (ORM/OMG where interfaced; otherwise EHR reporting tables) | Physicians; EHR team | Real time in the EHR; reporting copy usually nightly |
| Case management / UR | EDD, readiness, barriers, avoidable days, reviews, payer authorizations | Case-management records; rarely interfaced | Case management | Daily, business hours |
| Post-acute e-referral platform | Referrals sent, viewed, accepted, declined | Platform events | Case management | Real time inside the platform; export batch |
| Time and attendance | Punches, pay codes, transfers | Punch records | Payroll / HR / staffing office | Real time punches; approved per pay period |
| Staffing and scheduling | Schedules, needs, floats, cancellations | Shift records | Staffing office | Shift-level |
| Supply cabinets | Item removals, refills, discrepancies | Cabinet transactions (user, item, qty, patient) | Supply chain | Real time at the cabinet; ERP interface batched |
| Capacity huddle / surge log | Level, forecast, actions | Manual board or spreadsheet | House supervisor | Several times a day, manual |

## 12. Metrics and benchmarks

| Metric | Precise definition | Computed from | Typical value or benchmark | Source |
|---|---|---|---|---|
| Average length of stay (ALOS) | Inpatient days divided by inpatient discharges for the period (observation excluded) | ADT; finance | About 4.5 to 5.5 days for US community hospitals (pre-2020 nearer 4.6 to 4.7, higher since); KVMC 5.0 | Rule of thumb; HCUP's 2021 national inpatient sample summary shows a mean of about 5.2 days (seen in search results, not opened) |
| Geometric mean LOS (GMLOS) and LOS index | GMLOS is the expected stay per MS-DRG published by CMS; LOS index is observed over expected | Billing (DRG) plus ADT | Index below 1.0 is better than expected | CMS MS-DRG tables (definition) |
| Occupancy | Midnight census divided by staffed beds; operational occupancy uses a midday count including observation | ADT | 85% is a common planning ceiling; above it, waits rise steeply | Rule of thumb (queueing: little slack absorbs variability) |
| Bed turns | Discharges per staffed bed per period | ADT | Varies by service | Derived |
| Discharges before noon | Share of inpatient discharges with departure (or discharge event) before 12:00 | ADT A03 time (EVN-6) | Common targets 25% to 40% | Rule of thumb; definitions vary |
| Discharge order to departure | Discharge order signed to patient leaving the room | Order time plus A03 EVN-6 or bed-dirty time | Several hours is common | Rule of thumb |
| Bed request to bed assigned; bed assigned to arrival | Intervals in section 3 | Bed-management events plus ADT | Site-specific; split the two | Derived |
| EVS turnaround | Bed dirty to bed available, with response and clean time split | EVS and bed events | 45 to 90 minutes end to end | Rule of thumb |
| Transport job time | Request to completion | Transport events | 20 to 30 minutes | Rule of thumb |
| Observation rate and hours | Observation stays divided by (observation plus inpatient) for a population; hours from start to end | ADT class plus orders | Track trend, compare by payer | Derived |
| Avoidable days | Days after medically ready, by delay reason | Case-management records | Site-specific | Derived |
| ICU downgrade delay | Downgrade order to transfer out of ICU | Orders plus ADT A02 | Site-specific | Derived |
| Readmission rate | Readmissions within 30 days of an index discharge divided by index discharges; state whether all-cause or unplanned only | ADT across encounters (same hospital only); claims (any hospital) | All-payer about 14 per 100 index stays; Medicare about 17 (2020) | HCUP Statistical Brief 304 (seen in search results, not opened); CMS measures use risk adjustment and exclusions, so they differ |
| Hours per patient day (HPPD) | Worked nursing hours divided by patient days for the unit | Time and attendance plus census | Unit-type specific | Derived |
| Falls and pressure injuries | Events per 1,000 patient days | Incident reports plus census | Benchmark against NDNQI-style peer groups | Derived |
| Rapid response and code rates | Calls per 1,000 patient days or discharges; codes outside ICU | Paging or event logs | Site-specific | Derived |

## 13. Pitfalls and realism rules

1. **Discharge time is not departure time.** A03 can be filed before the patient leaves (clerk files at order) or hours later (filed at end of shift). Use EVN-6 and cross-check with bed-dirty and transport completion.
2. **Bed assigned is not patient arrived.** Bed management marks the bed assigned or reserved at assignment (and many boards then count it as unavailable); ADT shows it occupied only at arrival. Measure both.
3. **Cancels must be replayed.** A11, A12, A13 and the pending cancels reverse earlier events. A census that ignores A13 loses patients; one that ignores A11 keeps phantoms.
4. **Observation is not a PV1-2 value.** Find the site's observation code (PV1-18, a custom class or the service) before counting inpatients.
5. **Same-day stays and the midnight census.** A patient in and out the same day has zero midnight census days; finance usually counts one patient day. State which you use.
6. **Semi-private blocks and closed beds.** "Empty" beds in ADT may be blocked for isolation, maintenance or staffing; only bed management knows.
7. **EVS completion is batched.** Identical completion timestamps across several rooms are a realism marker, not a bug, and they inflate apparent clean times for the first rooms.
8. **Test patients and training environments.** Exclude `ZZTEST` patients and anything from non-production feeds.
9. **Weekly and daily rhythm.** Realistic data has discharges clustered about 12:00 to 17:00, admissions spread with an afternoon and evening peak, fewer discharges on weekends, and a Monday surge. Flat distributions look fake.
10. **Status changes are retrospective.** Observation-to-inpatient changes cluster on weekday mornings; inpatient-to-observation (condition code 44) changes must happen before discharge, but billing corrections can happen later.
11. **Staffing data is three numbers.** Scheduled, clocked and assigned differ; floats without cost-centre transfers put hours on the wrong unit.
12. **Outsourced EVS and transport** mean their logs may sit in a vendor's system: check access before designing a use case on them.
13. **Clock skew between systems.** Bed management, EVS and the EHR may run on different clocks; differences of a minute or two make short intervals negative. Clamp and flag rather than drop.

## 14. Use-case seeds

1. "Where are today's beds coming from?" (bed placement coordinator): pending discharges with EDD today, discharge orders signed, minus beds assigned; signals from case management, orders and ADT.
2. "Why is the clean bed still empty?" (house supervisor): beds available for more than 30 minutes with an assigned patient waiting; bed-management plus ADT.
3. "EVS response by hour and shift" (EVS director): dirty-to-in-progress times by hour; EVS job events.
4. "Discharge order to departure by unit and hospitalist team" (CMO, nurse managers): order events plus A03 EVN-6.
5. "Avoidable days by reason and payer" (case management director): case-management delay codes joined to payer.
6. "ICU blocked beds" (critical care director): ICU downgrade orders without transfer for more than 4 hours, linked to ED ICU boarders and PACU holds.
7. "Observation hours watch" (UR manager): observation patients past 24 hours without a signed MOON (due by 36 hours) and past two midnights (status review).
8. "Staffing versus census" (staffing office): projected census from huddle and pending admissions versus scheduled RNs per the grid; time and attendance plus ADT.
9. "Transfer-centre declines for no bed" (CEO, strategy): declined outside transfers by reason; transfer-centre log.
10. "Weekend discharge gap" (COO): discharges by day of week against admissions; ADT.
11. "Hallway beds and surge level timeline" (nursing administration): surge-level log against boarders and occupancy.

## 15. Sources

- [HL7 v2 NPU segment (hl7.eu)](https://www.hl7.eu/refactored/segNPU.html)
- [HL7 table 0116, Bed Status (hl7.eu)](https://www.hl7.eu/refactored/tab0116.html)
- [CMS Blue Button data dictionary: patient discharge status code](https://bluebutton.cms.gov/resources/variables/ptnt_dschrg_stus_cd)
- [HL7 v2 chapter 3, Patient Administration (hl7.eu): A12 and A13 location rules](https://www.hl7.eu/refactored/ch03.html)
- [42 CFR 489.20(y), Medicare Outpatient Observation Notice (Cornell LII)](https://www.law.cornell.edu/cfr/text/42/489.20)
- [42 CFR 405.1205, Important Message from Medicare timing (Cornell LII)](https://www.law.cornell.edu/cfr/text/42/405.1205)
- [42 CFR 422.101, Medicare Advantage coverage requirements (Cornell LII)](https://www.law.cornell.edu/cfr/text/42/422.101)

Seen only in search-result summaries, not opened: CMS's February 2024 FAQ that the two-midnight presumption does not apply to Medicare Advantage; HCUP Statistical Brief 304 readmission rates; the HCUP 2021 length-of-stay figure. Everything else (workflow descriptions, interval rules of thumb, the 42 CFR 412.3, 482.30 and 482.43 citations, California's ratios, the UKG outage, product names) is from working knowledge; figures without a source above are labelled rule of thumb.
