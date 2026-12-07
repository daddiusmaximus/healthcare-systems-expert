# Emergency department patient flow, crowding, and "is the waiting room busy?"

> **When to read this:** any question about how an emergency department (ED) works hour to hour, what its timestamps and metrics mean, why it crowds, and how to tell from data whether the waiting room is busy right now. Section 9 is the full answer to the waiting-room question, with a worked example and a checklist of traps. Examples use Kestrel Valley Medical Center (`reference-hospital.md`).

## Contents
1. The 60-second mental model
2. Zones and front-end models
3. People
4. The patient journey, timestamp by timestamp
5. Triage acuity
6. The tracking board and its event log
7. Crowding, boarding and crowding scores
8. Demand patterns
9. Is the waiting room busy? The complete answer
10. The EMS interface
11. Data sources and logs
12. Metrics and benchmarks
13. Pitfalls and realism rules
14. Use-case seeds
15. Sources

## 1. The 60-second mental model

An ED is a queueing system with three parts, and insiders describe every problem in those terms (the input-throughput-output model of Asplin and colleagues, 2003).

- **Input:** unscheduled arrivals by foot and by ambulance. The ED cannot refuse them: under the Emergency Medical Treatment and Labor Act (EMTALA) anyone who presents must get a medical screening examination, and registration must not delay it. Arrivals follow a very stable daily curve (section 8).
- **Throughput:** triage, rooming, evaluation, tests, treatment, a disposition decision. Limited by treatment spaces, nurses, providers, and lab and imaging turnaround.
- **Output:** the patient leaves the treatment space: home, to an inpatient bed, to observation, to another facility. Output is mostly outside the ED's control because it depends on inpatient beds.

The single most important insight: **a crowded waiting room is usually an output problem, not an input problem.** Admitted patients who cannot go upstairs ("boarders") occupy treatment spaces, so the rate at which waiting patients are roomed collapses even when arrivals are normal. An agent that explains a busy waiting room only by "lots of people came in" will sound like an outsider.

The second insight: **hospital systems record events, not states.** No message says "there are 19 people in the waiting room". That number is rebuilt by replaying registrations, location changes, departures and cancellations, and each of those can be late, back-timed, duplicated or missing (section 9).

## 2. Zones and front-end models

KVMC's ED (`KVED`) has 54 licensed treatment spaces. The same zones exist under other names almost everywhere.

| Zone | KVMC code | What happens | Data note |
|---|---|---|---|
| Ambulance bay and EMS entrance | none | Crews roll in, give report to the charge or triage RN, wait for a space | Usually no location code; patient is registered straight into a room or a hallway space |
| Walk-in entrance, greeter, quick registration | none | Name, date of birth, complaint; wristband; encounter created | Creates the encounter; first timestamp for walk-ins |
| Triage | `TR1`-`TR3` | Vital signs, brief history, acuity assigned | Many sites never move the patient's location to a triage room in the system |
| Waiting room | `WR` | Registered, not yet roomed | A pseudo-location, not a bed; 64 chairs shared with companions |
| Main pods | `ED01`-`ED36` | Core treatment rooms | Real beds with a bed status |
| Resuscitation and trauma | `RS1`-`RS4` | Critical patients, trauma activations | Kept open on purpose; "empty" does not mean "available" |
| Fast track | `FT1`-`FT8` | Low-acuity (ESI 4 and 5) stream, often staffed by advanced practice providers | Closed 22:00-10:00 at KVMC: capacity changes by hour |
| Behavioral health | `BH1`-`BH6` | Safe rooms for psychiatric patients | Longest stays in the department; frequent boarding |
| Hallway spaces | `H01`-`H10` | Stretchers in corridors when rooms are full | Use is itself a crowding signal; some sites never build them in the system |
| Results-pending lounge | `RP` | Recliners for patients who have been seen and no longer need a bed ("vertical care") | Looks like waiting, but the patient is in active treatment |
| Observation / clinical decision unit | `CDU` | Short-stay protocol care, usually under 24 to 48 hours | Separate unit at KVMC; a move there ends the ED stay |

Front-end models change what the data looks like, so ask which one a site runs before interpreting its timestamps.

| Model | What it does | Effect on data |
|---|---|---|
| Traditional triage | Register, triage, wait, room, then provider | Clean sequence; door-to-provider includes the whole wait |
| Pull-to-full (direct bedding) | If a space is open, room first; triage and registration happen at the bedside | Roomed time precedes triage time; patient never appears in `WR`; "triage" is no longer a queue |
| Provider in triage (PIT) / rapid medical evaluation | A physician or advanced practice provider sees patients at triage and starts orders | Door-to-provider drops to minutes while the patient still waits an hour for a room. The waiting room now holds patients with orders in progress |
| Split flow | ESI 3 patients who can sit upright go to a vertical stream (chairs, results-pending) instead of a bed | Many patients are never assigned a conventional room; occupancy by bed understates load |
| Fast track | Separate low-acuity stream | Two queues with different service rates: never compute one "expected wait" for both |

## 3. People

| Role | What they do in flow terms | Trace they leave |
|---|---|---|
| Greeter / quick-registration clerk | Creates the encounter | Registration event, workstation log |
| Triage RN | Assigns acuity, starts protocol orders, re-checks the waiting room | Triage start and end, acuity, vital signs |
| Charge RN | Runs the board: assigns rooms and nurses, decides hallway use, calls the house supervisor | Bed assignments; often little direct documentation |
| Flow coordinator (some sites) | Pulls patients from waiting room to rooms, chases dispositions | Location changes |
| Primary RN, ED technicians, paramedics | Assessment, medications, specimens, ECGs | Nursing documentation, barcode scans, specimen collect times |
| Attending physician, residents, advanced practice providers (APPs: nurse practitioners and physician assistants) | Evaluation, orders, disposition | "Provider assigned" event, orders, disposition order |
| Scribe | Documents for the provider | Notes authored on the provider's behalf |
| Registrar (bedside registration) | Completes demographics and insurance after rooming | A stream of update messages (A08) |
| Unit clerk / health unit coordinator | Phones, consult pages, transfer paperwork | Little |
| Environmental services (EVS), transport | Clean rooms, move patients | Bed status changes, transport job times |
| Pharmacist, social worker, case manager, psychiatric liaison, security | Specialist support | Consult orders and notes |
| House supervisor, bed management | Assign inpatient beds to ED admits | Bed request and assignment times (see `inpatient-flow-capacity.md`) |

## 4. The patient journey, timestamp by timestamp

HL7 trigger events below are the common patterns; the site's build decides which are actually sent. Field-level detail is in `hl7v2-reference.md`, generic state machines in `hl7v2-workflows.md`.

| Step | Timestamp name | Recorded by | Typical feed | Caveats |
|---|---|---|---|---|
| Arrival, walk-in | Arrival or "door" time | Quick registration | ADT A04 (register a patient): PV1-2 `E`, PV1-3 waiting room, PV1-44 arrival time | Door time is when the clerk starts the record. A queue at the desk is invisible |
| Arrival, ambulance | Arrival time | Charge RN, clerk or registrar | A04, often straight to a room; PV2-38 mode of arrival | Often entered after the patient is on a stretcher and back-timed; some sites pre-register from the radio report, which puts arrival before the patient is in the building |
| Chief complaint | none separate | Registration or triage | PV2-3 (admit reason) or an OBX | Free text at registration, coded pick-list at triage |
| Triage start, triage end | Triage started / completed | Triage RN | Tracking-board events; sometimes an A08 carrying acuity in an OBX or Z-segment | Under direct bedding triage follows rooming. End time is when the nurse signs, not when the conversation ended |
| Waiting | none | Nobody | Nothing is emitted while a patient waits | Waiting is the absence of events: it must be inferred |
| Rooming | Roomed time | Charge RN, primary RN or tech | ADT A02 (transfer), or A08 with a changed PV1-3, or tracking-board only | The most variable event in the feed (section 9.3). Often clicked minutes after the patient is in the room |
| Nurse assessment | First RN assessment | Primary RN | EHR documentation, not ADT | Charted in batches |
| First provider contact | Provider assigned / "seen by provider" | Provider | Tracking-board event; PV1-7 may update via A08 | Usually the time the provider clicks their name onto the patient, which can be before or after the real first contact |
| Orders | Order time | Provider or protocol | ORM/OMG order messages | Triage protocol orders predate the provider |
| Specimen collection, imaging | Collect time, exam begin and end | RN or tech; technologist | Lab and radiology messages (`periop-ancillary-services.md`) | Collection time is the label scan, usually reliable |
| Results | Result time | Lab and imaging systems | ORU result messages | "Resulted" is not "seen by the provider" |
| Disposition decision | Disposition time / decision to admit | Provider | Disposition or admit order; tracking-board event | Start of the boarding clock. Sites differ on whether it is the admit order, the bed request or the consultant's acceptance |
| Bed request, bed assigned | Request, assigned, ready | Provider order, bed management | Bed-management system; sometimes ADT A14/A15 (pending admit / pending transfer) | Often not in the ADT feed at all |
| Admit | Admission time | Registration or the admit order | A06 (change outpatient to inpatient) on the same visit, or A03 on the ED visit plus A01 on a new inpatient visit | The patient is still physically in the ED. Where class changes at the admit order, PV1-2 `I` with PV1-3 still an ED room is a boarder. Many builds change class only when the patient reaches the unit; there, boarders are invisible in ADT |
| Departure to the unit | ED departure | RN or transport | A02 to the inpatient bed | End of the boarding clock and of ED length of stay |
| Discharge home | Departure time | Primary RN | A03 (discharge / end visit), PV1-45, PV1-36 disposition | Clicked at the end of the nurse's task list; rooms are often physically empty 5 to 20 minutes before A03 |
| Observation | Observation start | Order | Class change (A06 or A08; value is site-defined) and a transfer if there is a unit | Observation is an outpatient status even when the patient is in a bed overnight |
| Transfer out | Departure | RN | A03 with a transfer disposition | Long waits for an accepting facility and transport |
| Left without being seen (LWBS) | Departure time, estimated | Triage RN or clerk | A03 with a site-defined disposition | Discovered when the patient does not answer a call; closed late and back-timed (section 9) |
| Left before treatment complete, against medical advice (AMA), elopement | Departure | RN | A03; UB-04 patient status `07` is "left against medical advice or discontinued care" | Sites split these categories differently; compare definitions before comparing rates |
| Death | Time of death | Provider | A03; UB-04 status `20` expired | The body may stay in the room: the bed is not free |

Two rules follow from this table. First, **use the "occurred" time, not the "recorded" time**: in HL7 that is EVN-6 (event occurred) rather than EVN-2 (recorded) or MSH-7 (message sent). EVN-6 is optional and many feeds leave it empty; then PV1-44 and PV1-45 still give true arrival and departure, but moves can only be timed by EVN-2, which is when someone clicked. Second, **expect logical order violations**: provider-before-triage (provider in triage), room-before-registration (ambulance), departure-before-disposition (charting catch-up). Realistic sample data contains a few percent of these.

## 5. Triage acuity

US EDs almost universally use the **Emergency Severity Index (ESI)**, a five-level scale. It was developed by Wuerz and Eitel in the late 1990s; the Agency for Healthcare Research and Quality published the 2005 and 2012 handbooks; the Emergency Nurses Association (ENA) has owned and maintained it since 2019. The current handbook is the fifth edition (ENA, 2023). It calls decision point D "high-risk vital signs"; staff trained on version 4 still say "danger zone vitals".

| Decision point | Question | Result |
|---|---|---|
| A | Does the patient need an immediate life-saving intervention (airway or respiratory support, emergency medication, hemodynamic intervention)? | ESI 1 |
| B | High-risk situation (may become unstable or deteriorate), newly altered mental status, or severe pain or distress? | ESI 2 |
| C | How many different types of resource will this patient need to reach a disposition? | None: ESI 5. One: ESI 4. Two or more: go to D |
| D | Are vital signs high-risk? Over age 18: heart rate over 100, respiratory rate over 20, or oxygen saturation under 92%. Children have age-banded limits (ages 1 to 3: heart rate over 140, respiratory rate over 40; ages 5 to 12: over 120 and over 30) | Reassess: consider up-triage to ESI 2; otherwise ESI 3 |

"Resources" are counted by type, not by item (a blood count plus electrolytes is one; a blood count plus a chest film is two): laboratory tests (blood, urine); ECG and plain films; CT, MRI, ultrasound, angiography; intravenous fluids; intravenous, intramuscular or nebulized medications; specialty consultation; a simple procedure such as a laceration repair or urinary catheter (one resource) or a complex procedure such as procedural sedation (two). History and examination, point-of-care tests, a saline lock, oral medications, tetanus immunization, prescription refills, simple wound care, and crutches, splints and slings are not resources.

What a log reader needs to know about ESI:

- **ESI measures acuity and expected resource use, not time targets.** The handbook defines no expected time to physician for any level. Sites set their own alerts, commonly "ESI 2 waiting more than 10 to 15 minutes" (rule of thumb borrowed from the timed scales below).
- **ESI 3 is the problem class.** It is about half of all patients (49% at KVMC), needs a bed and several resources, and is sick enough to deteriorate in the waiting room. Waiting-room risk lives in ESI 2 and 3.
- **Acuity changes.** A re-triage overwrites or appends. Keep the history; "acuity at first triage" and "current acuity" are different fields.
- **Acuity is absent until triage ends.** A patient with no acuity is not low acuity; they are unassessed. Dashboards should show "untriaged" as its own, worrying category.
- **Typical mix** (rule of thumb): ESI 1 about 1%, ESI 2 15 to 25%, ESI 3 45 to 55%, ESI 4 20 to 30%, ESI 5 under 5%. Mis-triage is common: the handbook itself cites studies in which only about 59% of ESI assignments were accurate, and drift toward level 3 is a known pattern.
- In HL7 v2 there is no dedicated standard field. Sites send acuity as an OBX (LOINC `11283-9`, acuity assessment at first encounter, is the code used in public-health syndromic-surveillance feeds where acuity is sent at all), in PV2-25 (visit priority code, user-defined table 0217), or in a Z-segment.

Other countries use timed five-level scales, where each level has a target time to physician: the Canadian Triage and Acuity Scale (CTAS: level 1 immediate, 2 within 15 min, 3 within 30, 4 within 60, 5 within 120), the Australasian Triage Scale (ATS: immediate, 10, 30, 60, 120 min) and the Manchester Triage System (red immediate, orange 10 min, yellow 60, green 120, blue 240). In all of these, 1 is the sickest.

## 6. The tracking board and its event log

The tracking board (also "the board", "track board", "ED map") is the live grid that runs the department: one row per patient, shown on wall monitors and every workstation. It is a module of the ED information system (Epic's ED module is ASAP; Oracle Health's, formerly Cerner's, is FirstNet; MEDITECH and others have equivalents). It is the operational truth in real time, and it is richer than the ADT feed.

Typical columns: room, patient name (masked on public-facing displays), age and sex, chief complaint, ESI (colour-coded), length of stay (colour escalates with time), status, assigned nurse and provider (initials), order-status icons (labs collected, resulted, imaging done, medication due), disposition, bed-request status, isolation and fall-risk flags, comments.

Typical status values (illustrative; names vary): `Arrived`, `Triage`, `Waiting`, `Roomed`, `Seen`, `Results pending`, `Ready for dispo`, `Admit - bed requested`, `Admit - bed assigned`, `Discharge ordered`, `Departed`. Boards also show views such as "waiting room", "to be seen" (roomed with no provider yet), "boarders" and "expected arrivals".

Under the board is an event table: one row per event per encounter, with event type, event time, recording time, user and workstation. An illustrative export (not any vendor's real format):

```
event_ts,recorded_ts,dept,visit,event,value,loc,user,workstation
2026-11-30T18:11:30-06:00,2026-11-30T18:12:04-06:00,KVED,3104396107,ARRIVED,WALK_IN,WR,E104611,KV-ED-WS001
2026-11-30T18:13:55-06:00,2026-11-30T18:13:58-06:00,KVED,3104396107,TRIAGE_START,,WR,E101877,KV-ED-WS003
2026-11-30T18:16:42-06:00,2026-11-30T18:16:42-06:00,KVED,3104396107,TRIAGE_COMPLETE,ESI=2,WR,E101877,KV-ED-WS003
2026-11-30T18:19:10-06:00,2026-11-30T18:19:58-06:00,KVED,3104396107,ROOMED,,ED14,E101877,KV-ED-WS003
2026-11-30T18:23:05-06:00,2026-11-30T18:23:05-06:00,KVED,3104396107,PROVIDER_ASSIGNED,E100284,ED14,E100284,KV-ED-WS014
```

Why this matters: triage start and end, provider assignment, disposition decision and bed request are tracking-board events and usually **do not exist in ADT**. A site that offers only ADT can give you census, waits to room and length of stay, but not door-to-provider or boarding time. Tracking-board events reach analysts either through a real-time interface or API built for the purpose (uncommon), or through the reporting database the next day (common). In Epic-style environments the reporting database (Clarity) is loaded by a nightly extract, while the board and the EHR's own operational reports read the live production database. That is why the charge nurse sees "now" and the analyst, using the easy data source, sees yesterday.

## 7. Crowding, boarding and crowding scores

**Boarding** is holding a patient in the ED after the decision to admit (or to place in observation) because no inpatient bed is available. The American College of Emergency Physicians (ACEP) defines a boarded patient as one who remains in the ED after being admitted or placed into observation status but has not been transferred to an inpatient or observation unit. The Joint Commission's patient-flow standard (LD.04.03.11 in the manual in force through 2025) says boarding is a hospital-wide problem that leadership must measure and manage, and recommends that boarding time not exceed 4 hours (standard number and wording from memory). The same 4-hour line is the boarding threshold in the new CMS access-and-timeliness measure (section 12).

Why boarding dominates everything:

- A boarder uses an ED space and an ED nurse for hours while generating no ED throughput. Ten boarders in KVMC's 36 main rooms remove 28% of main capacity.
- Boarding peaks when inpatient occupancy is high (KVMC midday above 92%) and discharges are late. Boarder counts typically build overnight and through the morning and fall after afternoon inpatient discharges (rule of thumb; pattern varies).
- **Psychiatric boarding** is the extreme case: patients wait for an inpatient psychiatric bed or a transfer, commonly for one to several days, in rooms the ED cannot reuse.
- Peer-reviewed studies link boarding and crowding to delayed antibiotics and analgesia, more medication errors, longer inpatient stays, higher mortality among admitted patients, ambulance diversion and more walkouts. Describe this as an established association in the literature, not as a figure for a particular site.

Crowding scores in real use:

**NEDOCS (National Emergency Department Overcrowding Scale; Weiss and colleagues, 2004).** The most widely deployed, often computed automatically and shown on the board and to the house supervisor.

```
NEDOCS = -20
       + 85.8 x (total patients in the ED / number of ED beds)
       + 600  x (admitted patients in the ED / number of hospital beds)
       + 13.4 x (number of patients on ventilators in the ED)
       + 0.93 x (longest wait of an admitted patient in the ED, hours)
       + 5.64 x (waiting-room time of the last patient placed in a bed, hours)
```

| Score | Label |
|---|---|
| 0-20 | Not busy |
| 21-60 | Busy |
| 61-100 | Extremely busy but not overcrowded |
| 101-140 | Overcrowded |
| 141-180 | Severely overcrowded |
| 181 and above | Dangerously overcrowded |

The six bands are the ones usually reproduced from the original paper (cut-offs and labels not checked against the paper itself). The raw formula has no upper limit; many displays cap it at 200.

Worked at KVMC at 18:45: 71 patients in the department (52 in treatment and hallway spaces, 19 in the waiting room), 54 ED beds, 11 boarders, 420 hospital beds, 1 ventilated patient, longest boarder 9.5 hours, last patient roomed waited 1.4 hours. Counting the waiting room, as KVMC does: NEDOCS = -20 + 85.8 x 1.315 + 600 x 0.0262 + 13.4 + 0.93 x 9.5 + 5.64 x 1.4 = -20 + 112.8 + 15.7 + 13.4 + 8.8 + 7.9 = about 139, "overcrowded", two points short of "severely overcrowded". Counting only the 52 patients in treatment and hallway spaces, the first term falls to 82.6 and the score to about 108. Same department, same minute, 30 points apart: the input definitions matter more than the coefficients.

So ask how a site computes it. The coefficients above are the published ones; the inputs are local choices. The MDCalc calculator defines ED beds as licensed beds and total patients as including those doubled up in rooms and in hallway beds, and does not mention the waiting room. One widely used regional status system (Juvare EMResource) uses the same coefficients but counts hallway spaces and chairs as ED beds, excludes pediatric and obstetric beds from hospital beds, includes waiting-room patients in total patients, uses critical-care patients in the ED for the ventilator term, and labels the bands Normal (0-50), Busy (51-100), Overcrowded (101-140), Severe (141-180) and Disaster (181 and above).

Limitations to state when using it: it was derived by regression against staff opinion at academic EDs, so it is a perception index, not an outcome predictor; the total-patients term dominates; it performs poorly at small and at very large EDs; and it says nothing about acuity or staffing. Trend it against the site's own history rather than comparing hospitals.

**EDWIN (Emergency Department Work Index; Bernstein and colleagues, 2003).** EDWIN = sum over triage levels of (n_i x t_i) / (N_a x (B_T - B_A)), where n_i is patients at triage level i, t_i the level on a scale reversed so that 5 is the sickest, N_a the attending physicians on duty, B_T treatment bays and B_A admitted patients holding in the ED. Under 1.5 is an active but manageable ED, 1.5 to 2 busy, over 2 crowded (formula and thresholds from memory of the paper). It is the only common score that includes acuity and physician staffing; it ignores the waiting room unless those patients are counted in n_i.

Others seen in practice: READI, the Work Score, ICMED, and local "surge level" or "capacity alert" colours that mix NEDOCS with inpatient occupancy. Many hospitals simply watch four raw numbers: total census, waiting count, boarders, longest wait.

## 8. Demand patterns

ED arrivals are among the most predictable signals in a hospital. The curve has the same shape almost everywhere: a trough around 04:00 to 06:00, a steep ramp from 07:00, a peak around 10:00 to 12:00, a long plateau until about 20:00, then a decline to midnight.

Hourly weights for generating arrivals (percent of the day's arrivals in each hour, summing to 100). These are an approximation derived from the shape of published arrival curves, not a quoted dataset:

| Hour | 00 | 01 | 02 | 03 | 04 | 05 | 06 | 07 | 08 | 09 | 10 | 11 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| % | 2.7 | 2.3 | 2.0 | 1.8 | 1.7 | 1.8 | 2.2 | 3.0 | 4.1 | 5.1 | 5.8 | 6.0 |

| Hour | 12 | 13 | 14 | 15 | 16 | 17 | 18 | 19 | 20 | 21 | 22 | 23 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| % | 5.9 | 5.8 | 5.6 | 5.6 | 5.6 | 5.7 | 5.7 | 5.5 | 5.0 | 4.4 | 3.7 | 3.0 |

At KVMC (214 a day) that is about 3.6 arrivals an hour at 04:00 and 12.8 at 11:00. Generate arrivals within each hour as a Poisson process: real arrivals cluster, and a quiet ten minutes followed by six registrations is normal.

- **Occupancy lags arrivals.** Census is arrivals accumulated over a three- to six-hour stay, so department census peaks in the mid-afternoon to late evening and is slow to fall. The waiting room is typically worst from late morning to late evening; midnight can still be full on a bad day.
- **Day of week** (multipliers, approximation): Monday 1.07, Tuesday 1.02, Wednesday 1.00, Thursday 0.99, Friday 0.99, Saturday 0.96, Sunday 0.97. Monday is the busiest day at most EDs.
- **Season:** respiratory-virus season (roughly December to February) raises volume and admission rate, especially pediatric; summer raises trauma. Use plus or minus 5 to 10% as a rule of thumb.
- **Holidays:** the holiday itself is quiet; the day after is heavy, because people defer care and clinics are closed. The Monday after Thanksgiving is a classic bad day.
- **Acuity by hour:** overnight arrivals are fewer but skew sicker and more often arrive by ambulance; fast-track-type complaints concentrate in the day and evening.
- **Pediatric EDs** peak later, in the evening, after school and work.

Always judge "busy" against the baseline for that hour of that weekday, not against a daily average: 12 waiting at 03:00 is a crisis, 12 waiting at 18:00 on a Monday is ordinary.

## 9. Is the waiting room busy? The complete answer

### 9.1 What to measure

"Busy" is not one number. A complete answer reports these, for the same instant:

| Quantity | Definition |
|---|---|
| Waiting-room census | Encounters with ED arrival recorded, not yet in a treatment space, not departed, not cancelled, not test patients |
| Waiting by acuity | The census split into ESI 1-2, 3, 4-5 and untriaged |
| Longest wait | Now minus arrival time of the oldest encounter in the census |
| Oldest high-acuity wait | The same, restricted to ESI 1-2 (and often ESI 3 with abnormal vital signs) |
| Untriaged count and oldest untriaged | Arrived, no acuity yet |
| Arrival rate | Arrivals in the last 60 minutes |
| Rooming rate | Patients moved from waiting room to a treatment space in the last 60 minutes |
| Net flow | Arrival rate minus rooming rate minus walkouts: positive means the queue is growing |
| Expected wait | For a given stream, patients ahead of equal or higher priority divided by that stream's rooming rate |
| People in the room | Patients plus companions: multiply patients by roughly 2 to 2.5 (rule of thumb) |

Census alone misleads: 20 patients who all arrived in the last 25 minutes after a bus crash is a different situation from 20 patients of whom six have waited over three hours.

### 9.2 What "busy" means

Judge the numbers against four yardsticks.

1. **Physical capacity.** KVMC has 64 chairs. With companions, about 25 to 30 waiting patients fill the room. Beyond that people stand, wait in cars, or leave.
2. **Service capacity.** If the rooming rate is 9 an hour, 18 waiting is a two-hour queue; if boarders have cut the rooming rate to 3 an hour, the same 18 is a six-hour queue. Net flow tells you which way it is heading.
3. **Baseline for that hour of the week.** Compare with the median and 90th percentile of the same weekday and hour over the past 8 to 12 weeks. "Busier than 9 out of 10 Mondays at 18:00" is a statement a charge nurse accepts.
4. **Safety.** Any ESI 1 in the waiting room is an error state. An ESI 2 waiting beyond 10 to 15 minutes, an untriaged patient beyond 10 to 15 minutes, or an ESI 3 beyond two hours without reassessment are the alerts that matter clinically (site-set thresholds; rules of thumb). A room can be half-empty and unsafe.

Long waits drive walkouts. LWBS patients are mostly ESI 4 and 5 with some 3s, and the rate climbs steeply once waits pass one to two hours (rule of thumb). Walkouts shrink the census, so **a falling waiting-room count with a rising LWBS rate is deterioration, not recovery**.

### 9.3 Computing it from an HL7 ADT feed

Treat each ED encounter as a state machine keyed on the visit number (PV1-19), never on the MRN and never on the name.

States: `WAITING`, `IN_TREATMENT`, `RESULTS_PENDING`, `BOARDING`, `DEPARTED`, `CANCELLED`. Waiting-room census is the count of encounters in `WAITING` at the department of interest.

| Message | Meaning in the ED | State change | Fields |
|---|---|---|---|
| A04 register a patient | Arrival | Create encounter. `WAITING` if PV1-3 is the waiting-room location, `IN_TREATMENT` if it is a room, bay or hallway space | PV1-2 `E`, PV1-3, PV1-19, PV1-44, EVN-6, PV2-38 |
| A02 transfer | Location change | Set location from PV1-3 (PV1-6 holds the prior location). Waiting room to room is "roomed" | PV1-3, PV1-6, EVN-6 |
| A08 update | Anything changed | Noise for most purposes. At sites that do not send A02 inside the ED, a changed PV1-3 on an A08 is the rooming event | PV1-3; compare with stored value |
| A06 change outpatient to inpatient | Admitted, still in the ED (only where class changes before the patient leaves; section 4) | `BOARDING` if PV1-3 is still an ED location | PV1-2 becomes `I` |
| A01 admit | At some sites, ED arrival; at others, the inpatient admission after the ED visit | Read the site's build: with PV1-2 `E` treat as arrival | PV1-2, PV1-3 |
| A03 discharge / end visit | Left the ED | `DEPARTED`, at PV1-45 or EVN-6, not at receipt time | PV1-36, PV1-45 |
| A11 cancel admit / visit notification | Registration was an error | `CANCELLED`: remove from every count, past and present | PV1-19 |
| A12 cancel transfer | The move did not happen | Restore prior location | PV1-3 carries the location to return to |
| A13 cancel discharge | Discharged in error | Reopen: return to the last location | PV1-3 |
| A40 merge patient identifiers (A34 in older builds) | Two MRNs were the same person | Re-key the MRN from MRG-1 to PID-3; encounter state is unchanged | MRG-1, PID-3 |
| A09 / A10 patient departing / arriving, tracking | Temporary moves, such as to imaging, where the site uses them | Do not change the assigned location | PV1-11 temporary location |

Site-dependent variants to settle before writing any logic:

- **How rooming arrives:** A02, or A08 with a new PV1-3, or not at all (tracking board only, with PV1-3 fixed at the department for the whole visit). In the last case ADT cannot answer the waiting-room question.
- **How the waiting room is represented:** an explicit pseudo-location (KVMC: `KVED^WR^^KVMC`), an empty room and bed with only the point of care filled (`KVED^^^KVMC`), or a pool of virtual beds. "Waiting" is then "PV1-3 has no real room".
- **Which locations are treatment spaces:** you need the site's location master. Classify every code as waiting, triage, treatment, hallway, internal waiting, or off-department. Triage rooms are a judgement call: most sites count a patient in `TR2` as still waiting.
- **Whether arrival is A04 or A01**, and whether admission is A06 on the same visit or a new visit.
- **Shared departments:** an adult and a pediatric ED, or an ED and an attached urgent care, may register at one desk under one point-of-care code and split only by room. Filter on location, not on the registering workstation.

Processing rules:

1. Order by EVN-6 (EVN-2 where the site leaves EVN-6 empty), breaking ties by EVN-2 then MSH-7. Never by arrival order at your collector. A live stream cannot be sorted, so store the event time of the last location change applied to each encounter and discard any location update older than it.
2. Deduplicate on MSH-10 (message control ID); interface engines resend.
3. Ignore an A08 whose PV1-3 equals the stored location, and at A02-rooming sites never let an A08 move a patient.
4. Exclude test patients by rule (KVMC: surname `ZZTEST`) and non-production processing IDs (MSH-11 other than `P`).
5. Seed state from a snapshot at start-up (tracking-board extract or a bed-census query). Without it, patients registered before your window are invisible until they move.
6. Expire stale encounters: an ED encounter still `WAITING` after 12 to 24 hours is almost certainly an unclosed record. Flag it rather than counting it.
7. Keep two answers: "as known at time T" (what a live display showed) and "as corrected later" (after back-timed events). They differ, and both are legitimate.

### 9.4 Computing it from the tracking board or FHIR

- **Tracking-board events** (section 6) give the best answer: explicit `ARRIVED`, `TRIAGE_COMPLETE`, `ROOMED`, `DEPARTED` events with acuity, in near real time. Waiting = arrived, with no roomed and no departed event. This source also distinguishes waiting-for-triage from triaged-and-waiting, and exposes results-pending patients.
- **FHIR Encounter (R4):** search for `class` = `EMER` (v3-ActCode) and `status` in `arrived`, `triaged`, `in-progress`. `arrived` and `triaged` approximate the waiting room; `Encounter.location` (each with a `status` and `period`) gives the current and past locations; `Encounter.period.start` is arrival; `Encounter.priority` may carry acuity; `Encounter.hospitalization.dischargeDisposition` the exit path. Caveats: many EHR FHIR servers expose only a subset of statuses, map every active ED patient to `in-progress`, and are built for single-patient reads, so polling "all current ED encounters" every minute may be unsupported or throttled. Subscriptions are rarely available for this. See `fhir-dicom-x12.md`.
- **The reporting database cannot answer a real-time question.** Nightly extracts are a day old by design. They are the right source for baselines, hour-of-week percentiles and validating the live calculation, and the wrong source for "now".
- **Vendor capacity dashboards and bed-management systems** already compute most of this. The honest positioning for a new analytic is not "you cannot see your waiting room" (the charge nurse can, on the board) but "you cannot see it alongside boarding, inpatient capacity, staffing and history, or get alerted when it is about to go wrong".

### 9.5 Non-clinical signals that corroborate

| Signal | What it shows | Reliability and caveats |
|---|---|---|
| Check-in kiosk or queue-management system | Arrivals before registration, sometimes the pre-registration queue | Good where used; covers walk-ins only; not all patients use it |
| Registration workstation activity | Burst of registrations at the front desk | Good proxy for arrival rate; says nothing about departures |
| Wi-Fi or Bluetooth device counts at waiting-room access points | People in the area | Counts devices, not patients: companions, staff, passers-by, people with two devices or none. MAC address randomization inflates unique counts over time; use concurrent associations, not daily uniques. Treat as a trend, never a headcount. Location data about patients' phones is privacy-sensitive: aggregate only |
| People counters (door beams, thermal or camera-based) | Entries and exits, occupancy | Drift accumulates in in/out counters; cannot tell patients from companions; cameras in clinical areas raise privacy and policy questions |
| Real-time location (RTLS) badges or patient tags | Staff presence at triage; patient position if tagged at arrival | Few EDs tag waiting patients. See `devices-nursecall-rtls.md` |
| Public wait-time feeds (hospital website, billboard) | A published "ED wait" | Usually a rolling average of door-to-provider for recently seen patients, refreshed every few minutes to an hour, often capped or suppressed when high. A marketing number: lagging, and not the wait a new ESI 3 patient will have |
| Inbound EMS notifications | Ambulances minutes away | A true leading indicator of demand, mostly bypassing the waiting room but consuming rooms |
| Parking and entrance counts | Vehicles in the ED lot | Weak, shared with visitors; corroboration only |
| Nurse call, overhead pages, security calls | Stress in the department | Indirect |

Use these to corroborate and to fill the blind spot before registration, not to replace the encounter-based count.

### 9.6 Leading indicators

A waiting room rarely fills without warning. In rough order of lead time:

1. **Inpatient occupancy and pending discharges** (hours ahead): high occupancy with few discharge orders by late morning predicts afternoon boarding.
2. **Boarder count and boarder hours** (one to three hours ahead): each boarder removes a treatment space.
3. **Rooming rate falling below arrival rate** (immediate): the queue is growing.
4. **Arrival surge against baseline:** arrivals in the last hour above the 90th percentile for that hour of the week.
5. **Inbound ambulances and trauma or stroke activations:** each pulls a nurse and a provider off the main flow for 30 minutes or more.
6. **Slow ancillary turnaround:** when lab or CT turnaround stretches (analyzer down, one CT out of service), every roomed patient stays longer and rooms stop turning over.
7. **Short staffing:** closed rooms because of nurse call-outs; a provider gap at shift change; fast track not opened.
8. **Hallway spaces in use** and **results-pending lounge full:** the overflow valves are already open.

### 9.7 What the hospital does about it

In roughly escalating order: triage RN reassessment rounds of the waiting room; protocol (standing) orders from triage so tests run during the wait; open or extend fast track; add a provider in triage; move stable patients to the results-pending lounge; open hallway spaces; call in staff; a bed huddle with the house supervisor to expedite inpatient discharges and bed cleaning; activate the surge plan or **full-capacity protocol** (boarders move to inpatient hallways so the burden is shared across units); and, where local EMS policy still allows, **ambulance diversion**. Each of these leaves a trace: a fast-track room in use outside normal hours, hallway locations occupied, a diversion status change, inpatient-hallway location codes. Those traces are themselves crowding signals.

### 9.8 Worked example at KVMC

Monday 30 November 2026, the Monday after Thanksgiving, 18:00 to 19:10. The example follows nine visits out of the several dozen in the department so the arithmetic is visible. KVMC's build for these examples: arrival is A04, rooming is A02, the waiting room is `KVED^WR^^KVMC`.

A snapshot at 18:00 shows one of the followed visits in the waiting room (`3104458806`, there since 17:20, ESI 3) and one in room ED22 (`3104458790`). Then the feed delivers:

| # | MSH-7 (sent) | Event | EVN-6 (occurred) | Visit (PV1-19) | PV1-3 after | Note |
|---|---|---|---|---|---|---|
| 1 | 18:12:04 | A04 | 18:11:30 | 3104396107 | `KVED^WR` | Walk-in, chest pain |
| 2 | 18:13:40 | A04 | 18:13:05 | 3104458822 | `KVED^WR` | Walk-in, ankle injury; registered under new MRN 40991307 |
| 3 | 18:16:10 | A04 | 18:15:20 | 3104458823 | `KVED^RS2` | Ambulance (PV2-38 `A`), straight to a resuscitation bay |
| 4 | 18:17:02 | A08 | 18:16:42 | 3104396107 | `KVED^WR` | Triage complete, ESI 2 in an OBX |
| 5 | 18:19:58 | A02 | 18:19:10 | 3104396107 | `KVED^ED14^A` | Roomed; PV1-6 `KVED^WR` |
| 6 | 18:20:50 | A04 | 18:20:15 | 3104458824 | `KVED^WR` | Walk-in, abdominal pain |
| 7 | 18:22:55 | A04 | 18:22:40 | 3104458825 | `KVED^WR` | Surname `ZZTEST`: an analyst testing a printer |
| 8 | 18:24:02 | A08 | 18:24:02 | 3104458824 | `KVED^WR` | Insurance added; location unchanged |
| 9 | 18:27:05 | A04 | 18:26:30 | 3104458826 | `KVED^WR` | Walk-in, cough |
| 10 | 18:29:40 | A04 | 18:29:10 | 3104458827 | `KVED^WR` | Clerk registered a visitor by mistake |
| 11 | 18:31:15 | A08 | 18:30:50 | 3104458824 | `KVED^WR` | Triage complete, ESI 3 |
| 12 | 18:34:45 | A11 | 18:34:45 | 3104458827 | none | Registration cancelled |
| 13 | 18:37:00 | A40 | 18:37:00 | none | none | MRG-1 `40991307` merged into PID-3 `40718302` (the ankle patient had a prior record) |
| 14 | 18:40:35 | A02 | 18:40:20 | 3104458790 | `KVED^RP` | From ED22 to the results-pending lounge |
| 15 | 18:45:30 | A02 | 18:45:00 | 3104458806 | `KVED^H03` | Roomed to a hallway space after 85 minutes |
| 16 | 18:52:10 | A02 | 18:52:00 | 3104458822 | `KVED^FT3` | Roomed to fast track; message carries MRN 40718302 |
| 17 | 18:52:20 | A08 | 18:50:30 | 3104458822 | `KVED^WR` | Delayed in a queue retry; describes the state before message 16 |
| 18 | 19:05:10 | A03 | 18:48:00 | 3104458826 | `KVED^WR` | PV1-36 `LWBS`, PV1-45 18:48: did not answer three calls |

Messages 1, 5 and 18 in full (segments trimmed to the fields discussed):

```
MSH|^~\&|EHR|KVMC|KVIE|KVH|20261130181204-0600||ADT^A04^ADT_A01|KV2611300044127|P|2.5.1
EVN|A04|20261130181204-0600||||20261130181130-0600
PID|1||40733914^^^KVH^MR||OKONKWO^DANIEL^R||19680314|M||||||||||70023291407
PV1|1|E|KVED^WR^^KVMC|E||||||EMR|||||||||3104396107|||||||||||||||||||||||||20261130181130-0600
PV2|||^CHEST PAIN|||||||||||||||||||||||||||||||||||F
```

```
MSH|^~\&|EHR|KVMC|KVIE|KVH|20261130181958-0600||ADT^A02^ADT_A02|KV2611300044163|P|2.5.1
EVN|A02|20261130181958-0600||||20261130181910-0600
PID|1||40733914^^^KVH^MR||OKONKWO^DANIEL^R||19680314|M||||||||||70023291407
PV1|1|E|KVED^ED14^A^KVMC|E||KVED^WR^^KVMC||||EMR|||||||||3104396107|||||||||||||||||||||||||20261130181130-0600
```

```
MSH|^~\&|EHR|KVMC|KVIE|KVH|20261130190510-0600||ADT^A03^ADT_A03|KV2611300044391|P|2.5.1
EVN|A03|20261130190510-0600||||20261130184800-0600
PID|1||40833571^^^KVH^MR||LINDQVIST^MARA^J||19990822|F||||||||||70023318850
PV1|1|E|KVED^WR^^KVMC|E||||||EMR|||||||||3104458826|||||||||||||||||LWBS||||||||20261130182630-0600|20261130184800-0600
```

Reading them: MSH-7 is when the message was sent, EVN-2 when the event was recorded, EVN-6 when it happened. PV1-2 `E` is the emergency patient class, PV1-3 the assigned location, PV1-6 the prior location (A02 only), PV1-10 the hospital service, PV1-19 the visit number, PV1-36 the discharge disposition (user-defined table 0112; `LWBS` is KVMC's own code), PV1-44 arrival and PV1-45 departure. PV2-3 carries the complaint and PV2-38 the mode of arrival (user-defined table 0430; `F` on foot and `A` ambulance are the HL7-suggested values, quoted from memory, and sites substitute their own). In the A03, the event was recorded at 19:05:10 but occurred at 18:48:00: a 17-minute back-time.

The census this implies for the followed visits:

| As of | Naive count (A04 +1, A03 -1, no snapshot) | Correct live count | Who is waiting | Physically in the room |
|---|---|---|---|---|
| 18:16:30 | 3 | 3 | 806, 107, 822 | 3 |
| 18:30:00 | 7 | 5 | 806, 822, 824, 826, 827 | 4 (827 was never a patient) |
| 18:46:00 | 7 | 3 | 822, 824, 826 | 3 |
| 19:00:00 | 7 | 2 | 824, 826 | 1 (826 walked out at 18:48) |
| 19:10:00 | 6 | 1 | 824 | 1 |

At 19:10 the one remaining patient (visit ending 824, ESI 3) has waited 50 minutes; arrival to triage completion took 10.6 minutes. Recomputed afterwards with the back-timed departure, the 19:00 census was 1, not 2.

The traps this sequence illustrates:

- **Right number, wrong patients (18:16:30).** The naive count agrees by luck: it misses the seeded patient (806) and wrongly includes the ambulance patient (823) who went straight to `RS2`. Agreement on a total proves nothing; validate at the encounter level.
- **Not every A04 enters the waiting room** (message 3). Check PV1-3.
- **A08 is noise** (messages 4, 8, 11): three updates, no movement. At a busy site A08s outnumber every other ADT event several-fold. A counter that treats each message as an arrival is wrong within minutes.
- **Test patients** (message 7) are registered in production every day and are often never discharged.
- **Cancels** (message 12) must remove the visit retroactively: 827 should not appear in arrival counts or in LWBS.
- **Merges** (message 13) change the MRN in mid-visit. State keyed on MRN would show the ankle patient leaving and a new one appearing; state keyed on the visit number is unaffected.
- **Results-pending is not the waiting room** (message 14), even though the patient is sitting in a recliner waiting. Nor is it a free bed until ED22 is cleaned.
- **Hallway spaces are treatment spaces** (message 15). If `H03` is missing from the location master, the patient either stays "waiting" for ever or vanishes.
- **Out-of-order delivery** (messages 16 and 17). Applying messages in arrival order, with A08 allowed to set location, puts the fast-track patient back in the waiting room. Sorting by EVN-6 fixes it.
- **Back-timed departure** (message 18). From 18:48 to 19:05 the feed, the board and every dashboard showed a patient who was not there. Live counts overstate by the walkouts not yet noticed; this is inherent, not a bug.
- **Cold start.** Without the 18:00 snapshot, visit 806 is unknown until message 15, which then looks like a patient roomed from nowhere.

### 9.9 Checklist: everything that makes a naive count wrong

1. Counting messages instead of encounters (A08 noise, resends, duplicates on MSH-10).
2. Using message or receipt time instead of EVN-6; ignoring back-timed events.
3. Applying messages in delivery order.
4. No start-up snapshot; state lost on restart.
5. Encounters never closed in the feed (missed A03, patient admitted on a new visit, downtime gaps), so the count only ever grows. Compare against a nightly truth and expire stale records.
6. Test patients, training patients and non-production messages.
7. Ignoring A11, A12 and A13 cancels.
8. Keying on MRN, so merges and "unknown patient" temporary registrations (trauma aliases) break state.
9. Assuming rooming is an A02 when the site uses A08, or the reverse, or when rooming is not in ADT at all.
10. An incomplete location master: hallway, virtual, overflow, triage and results-pending codes unclassified.
11. Shared registration across adult and pediatric EDs or urgent care.
12. Direct bedding: when beds are open nobody passes through `WR`, so a waiting count of zero means "not crowded", and a sudden non-zero count marks the moment the department filled.
13. Ambulance patients, who usually bypass the waiting room but may be sent to it ("triaged to the lobby") when stable and the department is full.
14. Provider in triage and split flow: patients with orders running who are still, physically, in the waiting room.
15. Patients present before registration (a queue at the desk, people in cars) and companions: the room looks fuller than the count.
16. Walkouts not yet recorded: the count looks fuller than the room.
17. Boarders and observation patients whose class changed but whose location is still the ED.
18. Clock and time-zone errors: missing offsets, daylight-saving transitions (the 01:00 hour repeats in November), devices not synchronized.
19. Reading a reporting database and calling it live.
20. Comparing against a daily average instead of the hour-of-week baseline.

## 10. The EMS interface

- **Pre-arrival notification.** Crews call or radio a short report (age, complaint, vital signs, estimated time of arrival) to the charge RN or a base-station nurse; some regions use notification apps or computer-aided-dispatch links that put an "expected arrival" row on the tracking board. Stroke, STEMI, trauma and sepsis alerts are activated from this report, before the patient exists in the EHR. Data: radio logs, an app record, an "expected patient" entry, a paging-system activation.
- **Trauma activation levels.** Trauma centers use tiered activation (commonly a full or level-1 activation with the surgeon at the bedside, a partial or level-2 activation, and a consult tier); criteria and names vary by center. Each activation pages a team and leaves paging and tracking-board events.
- **Offload ("wall") time.** The interval from ambulance arrival at the ED to transfer of care to ED staff. When no space is free the crew waits with the patient against the wall. In the national EMS data standard (NEMSIS version 3) it is computed in the crew's electronic patient care report from patient arrived at destination (`eTimes.11`) to destination transfer of care (`eTimes.12`); the hospital often records neither precisely. A common target is 20 to 30 minutes at the 90th percentile (targets are set by state and local EMS agencies; varies).
- **Diversion.** A hospital status telling EMS to take patients elsewhere, by category (full ED diversion, trauma, stroke, cath lab, psychiatric). Status is posted in a regional EMS or public-health status system and logged with start and end times. Some regions have restricted or banned ED diversion (Massachusetts has banned it since 2009) because it moves crowding rather than relieving it. Walk-ins still come.
- **The patient care report.** The crew's record (times, assessments, treatments) is completed after the call and reaches the hospital chart as a PDF, a print-out or through an exchange hub, often hours later. It is the only source for pre-hospital times such as first medical contact.

## 11. Data sources and logs

| Source | What it records | Message or event, key fields | Owner | Freshness |
|---|---|---|---|---|
| ADT feed from the EHR via the interface engine (`KVIE`) | Arrival, location changes, class changes, departure, cancels, merges | A04, A02, A08, A06, A03, A11-A13, A40; PV1-2, -3, -6, -19, -36, -44, -45; EVN-6 | Integration team; registration owns the content | Seconds |
| ED tracking-board event log | Triage, acuity, rooming, provider assignment, disposition, bed request, departure | Event type, event time, recorded time, user, workstation (vendor-specific) | ED informatics / EHR ED analysts | Real time in the application; next day in the reporting database unless a live interface exists |
| Order and result feeds | Order, collect, result times for lab and imaging | ORM/OMG, ORU; order and accession numbers | Lab, imaging, integration | Seconds to minutes |
| Bed-management / capacity system | Bed request, assignment, bed status, cleaning | Vendor-specific; sometimes A14/A15, A20 (bed status update) | Patient placement, house supervisors | Real time |
| EHR reporting database | Everything above, cleaned and joined | SQL tables | Analytics / business intelligence | Nightly |
| FHIR API | Encounter, Location, Observation | Encounter.status, class, location, period | EHR and API team | Real time per read; bulk use limited |
| EMS: dispatch, notification apps, patient care reports | Pre-arrival alerts, offload times | NEMSIS elements; app events | EMS agencies; ED for the app | Minutes (alerts) to days (reports) |
| Regional status system | Diversion and capacity status | Status change with start and end | ED charge RN, house supervisor, regional agency | Minutes |
| Queue kiosks, people counters, Wi-Fi controllers, RTLS | Presence and movement of people and devices | Check-in events, in/out counts, client associations, badge location events | IT, facilities, security | Seconds to minutes |
| Staffing and scheduling system | Who is on shift, call-outs | Shift records | Nursing administration | Per shift |
| Public quality reporting (CMS Care Compare) | OP-18, OP-22 and others by hospital | Published measure values | CMS | Quarterly refresh, data about a year old |

## 12. Metrics and benchmarks

National figures drift; give the year. "EDBA" is the Emergency Department Benchmarking Alliance, whose definitions are the de facto vocabulary for ED operations.

| Metric | Precise definition | Computed from | Typical value or benchmark | Source |
|---|---|---|---|---|
| Arrivals per hour | Count of ED arrival events per clock hour | A04 (PV1-44) | KVMC about 3.6 to 12.8; see section 8 | KVMC baseline; approximation |
| Door-to-triage | Arrival to triage start (some sites: triage end) | Arrival, triage event | Under 10 min is a common internal target | Rule of thumb |
| Door-to-room | Arrival to first treatment space | Arrival, rooming event | Highly variable; minutes off-peak, hours when boarding | Rule of thumb |
| Door-to-provider ("door-to-doc") | Arrival to first contact with a physician or APP | Arrival, provider event | KVMC median 22 min; under 30 min is a common target. Nationally 40.6% of visits were seen in under 15 minutes in 2022 | KVMC baseline; rule of thumb; CDC FastStats (NHAMCS 2022) |
| Length of stay, discharged | Arrival to departure for patients discharged home; median | Arrival, departure | KVMC 178 min. CMS OP-18b national figures have run roughly 2.5 to 3 hours, longer at high-volume EDs (unverified: look up the current Care Compare release) | KVMC baseline; CMS Care Compare (not opened) |
| Length of stay, admitted | Arrival to departure from the ED for admitted patients | Arrival, transfer out | KVMC 372 min | KVMC baseline |
| Boarding time | Decision to admit (admit order or bed request, per site) to departure from the ED | Disposition event, transfer out | KVMC 148 min median. Joint Commission recommended not over 4 hours; CMS ECAT counts boarding over 240 minutes as an access failure | KVMC baseline; Joint Commission (from memory); CMS1244 specification |
| Boarder hours | Sum of boarding time over patients in a period, or boarders present at an instant | As above | Trend against own history | none |
| Left without being seen | Patients who leave before the medical screening examination by a provider, divided by arrivals | Disposition | KVMC 2.8%. US hospital median rose from 1.1% in 2017 to 2.1% at the end of 2021; at the 95th percentile, from 4.3% to 10.0% | Janke and colleagues, JAMA Network Open 2022 (figures from summaries of the paper; paper not opened) |
| Left before treatment complete, AMA, elopement | Left after being seen, before discharge; definitions vary | Disposition | KVMC 1.2% combined | KVMC baseline |
| 72-hour returns | Discharged ED patients who return to the ED within 72 hours; often with "and admitted" as a stricter variant | Encounter history by MRN | Roughly 3 to 5% any return (rule of thumb) | Rule of thumb |
| Ambulance offload time | Ambulance arrival to transfer of care; usually 90th percentile | EMS record | 20 to 30 min targets, set locally | Varies by EMS agency |
| Diversion hours | Hours on diversion per month | Status system | Many regions aim for zero or ban it | Varies |
| Hallway use | Patient-hours in hallway locations | Location history | Zero when not crowded | none |
| ED occupancy | Patients in treatment spaces (or all ED patients, per site) divided by licensed treatment spaces | State at an instant | Over 100% is routine at crowded sites | none |
| Admission rate | Admitted (often plus observation) divided by arrivals | Disposition | KVMC 16% plus 3% observation. Nationally 11.5% of ED visits ended in hospital admission in 2022; tertiary and teaching hospitals such as KVMC run higher | KVMC baseline; CDC FastStats (NHAMCS 2022) |
| Visits per treatment space | Annual visits divided by treatment spaces | Volume | About 1,400 to 1,600 a year; KVMC 1,444 | Rule of thumb |
| Patients per provider hour | Arrivals divided by provider hours staffed | Volume, schedule | About 1.8 to 2.5 for physicians, depending on acuity | Rule of thumb |
| National ED volume | Visits per year, US | Survey | 155.4 million in 2022, 47.3 visits per 100 people (still the latest year on the CDC page in December 2026) | CDC FastStats (NHAMCS 2022) |
| Door-to-ECG | Arrival to first ECG for chest pain | Arrival, ECG acquisition time | Within 10 min | ACC/AHA target, restated in the ENA ESI handbook |
| Door-to-balloon (door-to-device) | Arrival to coronary device for STEMI | Arrival, cath-lab device time | Within 90 min | ACC/AHA guideline target (from memory) |
| Door-to-CT and door-to-needle | Arrival to head CT start; arrival to thrombolytic for stroke | Arrival, imaging, medication administration | CT started within 25 min and read within 45 min (the long-standing targets; OP-23 uses the 45). The 2026 AHA/ASA guideline also says the first brain scan within 25 min of arrival; some dashboards and certification programs still use the 20 min figure from the 2019 update, so ask which one the stroke coordinator reports (see `periop-ancillary-services.md`). Needle within 60 min (many programs aim for 45 or 30) | AHA/ASA stroke targets (from memory) |
| Sepsis bundle timing | Elements completed within 3 and 6 hours of sepsis "time zero" | Orders, results, administrations | CMS SEP-1 | CMS |

CMS measure status (verify against the current specifications before quoting; this area is changing). ECAT matters to a log reader because it is an electronic measure computed from EHR timestamps rather than by chart abstraction. Time to treatment room is the gap between the start of the ED location period and the start of the treatment-location period on the encounter, and the specification accepts any of a decision-to-admit evaluation, an admit order, a bed-assignment order or the start of the inpatient admission as the start of boarding. The rooming click, the location master and the choice of boarding start therefore become compliance questions:

| Measure | What it is | Status as of late 2026 |
|---|---|---|
| OP-18 | Median time from ED arrival to ED departure for discharged ED patients, chart-abstracted (strata: a overall, b reporting measure, c psychiatric and mental health patients, d transfer patients) | Required in the Hospital Outpatient Quality Reporting (OQR) program through the 2027 reporting period; removed beginning with the 2028 reporting period (2030 payment determination). Only rural emergency hospitals, in their own program, may report ECAT in its place from 2027 |
| OP-22 | Left without being seen, submitted once a year through the web tool | Same timetable: required through 2027, removed from the 2028 reporting period |
| OP-23 | Head CT or MRI interpretation within 45 minutes of arrival for stroke patients | In the measure set for the 2025 reporting period and not among the removals in the 2026 final rule (later years not checked) |
| ED-1, ED-2 | Arrival to departure, and admit decision to departure, for admitted patients | Retired from inpatient reporting; the last form was the ED-2 electronic measure (end date around the 2023 reporting period, unverified). No required national boarding measure until the new one starts |
| OP-20 | Door to diagnostic evaluation by a qualified medical professional | Retired years ago; this is why there is no national door-to-provider measure |
| Emergency Care Access and Timeliness (ECAT) electronic clinical quality measure, CMS1244 | Share of all ED visits (all ages, all payers) with any of four access failures: more than 60 minutes from arrival to placement in a treatment room or dedicated treatment area; left without being evaluated; boarding more than 240 minutes from decision to admit to ED departure; ED stay more than 480 minutes from arrival to physical departure. Visits with an ED observation stay are excluded from the last two. Four strata: under 18 and 18 or over, each with and without a mental-health principal diagnosis | Adopted into the OQR program by the calendar-year 2026 outpatient payment final rule (November 2025): voluntary for the 2027 reporting period, mandatory from the 2028 reporting period (2030 payment determination), submitted by 15 May of the following year. The overall score and the four component rates are to be publicly displayed once reporting is mandatory |

## 13. Pitfalls and realism rules

- **Lead with output, not input.** Explain a crowded waiting room through boarding and inpatient capacity first.
- **"Arrival" is a documentation event.** It is neither the moment the patient entered the building nor comparable between walk-ins and ambulance patients.
- **Door-to-provider is gameable and model-dependent.** A provider in triage produces a 5-minute figure and a 3-hour stay. Always pair it with length of stay and LWBS.
- **Medians hide the tail.** Report the 90th percentile and the longest current wait; the harm is in the tail.
- **Boarding time has several start points** (disposition selected, admit order, bed request, inpatient admission). Even the CMS ECAT specification accepts more than one. State which one a number uses.
- **LWBS, left before treatment complete, AMA and elopement are split differently everywhere.** The CMS measure and the EDBA definitions do not line up exactly.
- **Observation patients are outpatients.** They do not count as admissions for some metrics and do for others.
- **Psychiatric patients distort every average.** Report them separately, as OP-18 does with its own stratum and ECAT does with its mental-health strata.
- **Empty is not available.** A room is dirty after departure, and resuscitation bays are held open.
- **Capacity changes by hour.** Fast track closes; pods close overnight with staffing. Occupancy needs a time-varying denominator.
- **NEDOCS is not comparable across hospitals**, and its inputs (ED beds, whether the waiting room is in "total patients") are local choices.
- **Realistic synthetic data:** Poisson arrivals on the hourly curve; lognormal lengths of stay with a long right tail; rooming events recorded 1 to 5 minutes late; a few percent of events out of logical order; A08s outnumbering other ADT events; an occasional `ZZTEST` registration, cancelled registration and merge; LWBS departures back-timed by 10 to 40 minutes; boarders as class `I` in ED rooms; no patient names on anything described as a public display.
- **Do not promise what the feed cannot give.** ADT alone yields census, door-to-room and length of stay. Door-to-provider, triage times and boarding need tracking-board events.

## 14. Use-case seeds

1. **Is the waiting room busy right now, and is it getting worse?** ED charge RN, house supervisor. Waiting census by acuity, longest wait, arrival rate against rooming rate, against the hour-of-week baseline.
2. **Who is waiting unsafely?** Triage RN, ED nurse manager. ESI 2 waiting over 10 to 15 minutes, untriaged over 15 minutes, ESI 3 over 2 hours without reassessment.
3. **Will we be boarding by mid-afternoon?** House supervisor, chief nursing officer. Inpatient occupancy, pending discharges, current boarders, admission forecast from the arrival curve.
4. **Why did LWBS spike last Tuesday?** ED medical director. Replay of census, rooming rate, boarders, staffing and ancillary turnaround for that day.
5. **Are ambulances stuck on the wall?** EMS liaison, ED director. Offload interval from EMS data against ED occupancy and hallway use.
6. **Is the feed lying to me?** Interface analyst, ED informatics. Encounters open over 24 hours, A08-to-A04 ratio, back-time distribution (EVN-2 minus EVN-6), out-of-order rate, test-patient registrations.
7. **Did a lab or CT slowdown back up the ED?** ED director, lab and imaging managers. Turnaround against roomed-patient length of stay and rooming rate.
8. **Are we ready for the new CMS access-and-timeliness measure?** Quality director. Share of visits with each of the four access failures (over 60 minutes to a room, left unevaluated, boarding over 240 minutes, stay over 480 minutes), by hour and by the measure's age and mental-health strata.
9. **What does a downtime do to flow?** Chief information officer, ED director. Gap in ADT events, back-entered registrations afterwards, length-of-stay distortion (see `cybersecurity-downtime.md`).
10. **Is the public wait-time number honest?** Marketing, patient experience. Published figure against actual door-to-provider for patients arriving at that moment.
11. **How many boarder hours did psychiatric holds consume?** Behavioral health leadership. Location history of `BH` rooms and disposition times.
12. **When should fast track open?** ED nurse manager. ESI 4-5 arrivals and waits by hour against fast-track staffed hours.

## 15. Sources

Pages opened while writing or reviewing this file:

- [ENA, Emergency Severity Index Handbook, fifth edition, 2023](https://media.emscimprovement.center/documents/Emergency_Severity_Index_Handbook.pdf) (copy hosted by the EMSC Innovation and Improvement Center: algorithm, high-risk vital signs, resource lists, ownership history)
- [eCQI Resource Center: CMS1244 v1.2.000, Emergency Care Access & Timeliness (Hospital OQR)](https://ecqi.healthit.gov/sites/default/files/ecqm/measures/CMS1244-v1.2.000-QDM.html) (numerator thresholds, exclusions, strata, timestamp definitions)
- [Quality Reporting Center: calendar year 2026 OPPS final rule, Hospital OQR and REHQR programs, slides of 14 January 2026](https://qualityreportingcenter.com/globalassets/oqr-2026-events/oqr-reh-011426/oqr-reh-final-rule_final3508u.pdf) (ECAT adoption timetable, removal of OP-18 and OP-22, OP-23 in the measure set)
- [CMS fact sheet: calendar year 2027 OPPS/ASC final rule](https://www.cms.gov/newsroom/fact-sheets/calendar-year-2027-hospital-outpatient-prospective-payment-system-opps-ambulatory-surgical-center-0) (no change to the ED measures mentioned)
- [CDC NCHS FastStats: emergency department visits](https://www.cdc.gov/nchs/fastats/emergency-department.htm) (NHAMCS 2022 visits, rate, admission share, share seen in under 15 minutes)
- [Juvare EMResource help: NEDOCS calculation](https://docs.juvare.com/emresource/help/status-types/nedocs-calculation.htm) (formula, input definitions, one implementation's bands)
- [MDCalc: NEDOCS score](https://www.mdcalc.com/calc/3143/nedocs-score-emergency-department-overcrowding) (input definitions)
- [HL7 v2.5.1 PV2 segment](https://www.hl7.eu/refactored/segPV2.html) (PV2-3, PV2-25 and PV2-38 names and table numbers)

Named in the text but not opened (their details here come from memory or from search summaries; open them before quoting): Janke, Melnick and Venkatesh, JAMA Network Open 2022 (LWBS rates); Weiss and colleagues, Academic Emergency Medicine 2004 (NEDOCS bands); Bernstein and colleagues, Academic Emergency Medicine 2003 (EDWIN); Asplin and colleagues, Annals of Emergency Medicine 2003; the ACEP policy statement on boarding; the Joint Commission patient-flow standard; the ACC/AHA and AHA/ASA time targets; the Federal Register text of the 2026 OPPS final rule; CMS Care Compare; LOINC 11283-9; HL7 version 2.5.1 chapter 3 and tables 0112 and 0430; the FHIR R4 Encounter resource; NEMSIS version 3.
