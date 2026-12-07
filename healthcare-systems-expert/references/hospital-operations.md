# Hospital operations: how a hospital actually runs

> **When to read this:** you need to understand the hospital as an operating system: who does what, how the building changes over 24 hours, what limits capacity, what leaders are measured on, what separates a great hospital from a struggling one, and where the hospital sits in the wider US system. Read it before the deeper operational files (`ed-patient-flow.md`, `inpatient-flow-capacity.md`, `periop-ancillary-services.md`). All examples use the fictional Kestrel Valley Medical Center (KVMC) from `reference-hospital.md`.

## Contents
1. The 60-second mental model
2. Facility types and designations
3. Who runs it: governance, support functions, IT
4. Clinical roles and what they touch
5. Units, ratios and bed naming
6. The daily, weekly and seasonal rhythm
7. Capacity management
8. Flow science in plain language
9. Staffing
10. The money that drives behaviour
11. Regulators and accreditors
12. Emergency codes and alerts
13. What great looks like versus struggling
14. The wider system in one page
15. Data sources and logs
16. Metrics and benchmarks
17. Pitfalls and realism rules
18. Use-case seeds
19. Sources

## 1. The 60-second mental model

A hospital is a set of queues feeding a fixed stock of staffed beds. Patients arrive through four doors: the emergency department (ED, unscheduled, about half or more of admissions; 57% at KVMC), scheduled surgery and procedures, direct admissions from clinics, and transfers from other hospitals. They leave through one narrow door: discharge, which depends on a physician order, nursing teaching, medications, a ride, and often a post-acute bed somewhere else. Everything upstream backs up when that door is slow.

Three facts explain most hospital behaviour. First, a bed is only a bed when it is physically there, clean, and has a nurse: the binding limit is usually nursing staff, not furniture. Second, demand arrives in the morning and capacity appears in the afternoon, so the hospital is tightest between about 11:00 and 16:00 even when the midnight numbers look fine. Third, most inpatient payment is a fixed amount per stay, so every extra day is cost without revenue; that is why length of stay is the number executives watch most closely.

For a data person the key fact is that the hospital's systems emit events, not states. "The census is 371" exists nowhere as a fact; it is the result of replaying admit, transfer, discharge and cancel events from the electronic health record (EHR) and trusting that staff recorded them near the time they happened. Section 7 shows the replay and section 17 lists what breaks it.

## 2. Facility types and designations

| Type | What it is | What changes operationally |
|---|---|---|
| Academic medical center (AMC) | Teaching hospital tied to a medical school; quaternary services (transplant, Level I trauma) | Residents write most orders; July turnover; many inbound transfers; highest case mix; long lengths of stay |
| Community hospital | The general acute hospital, 50 to 500 beds | Hospitalist-run medicine; fewer subspecialists on site at night; transfers complex cases out |
| Critical access hospital (CAH) | Rural, at most 25 inpatient beds, annual average acute stay of 96 hours or less, 24x7 emergency care; Medicare pays on a cost basis | One nursing unit, generalist staff, "swing beds" that switch between acute and skilled-nursing level, heavy transfer-out; KVP is one |
| Rural emergency hospital (REH) | Medicare designation available since 2023: emergency and observation only, no inpatient beds | No inpatient admit, transfer and discharge stream at all |
| Children's hospital | Pediatric specialty | Weight-based dosing everywhere, parents rooming in, winter respiratory surges hit harder |
| Specialty hospital | Orthopedic, cardiac, surgical, cancer | Mostly elective, predictable flow, weekday rhythm |
| Long-term acute care hospital (LTACH) | Patients needing weeks of hospital-level care (ventilator weaning, complex wounds); Medicare expects an average stay above 25 days | A discharge destination for ICUs |
| Inpatient rehabilitation facility (IRF) | Intensive therapy, commonly described as three hours a day | Accepts by pre-admission screening; KVMC's `REHAB` unit is one |
| Skilled nursing facility (SNF) | Nursing and therapy after a hospital stay; not a hospital | The most common discharge bottleneck (acceptance, authorization, weekend intake) |
| Psychiatric hospital or unit | Locked units, voluntary and involuntary status | Bed search across a region; ED boarding of behavioral patients for days |
| Ambulatory surgery center (ASC) | Same-day surgery, no overnight stay | Pulls low-risk cases out of hospital operating rooms (ORs) |
| Freestanding ED | An ED with no inpatient beds, usually hospital-owned (an off-campus department); independent ones are allowed in only a few states | Every admission is an ambulance transfer |
| Urgent care, retail clinic | Walk-in low-acuity care | Diverts some low-acuity ED demand; refers up |
| Federally qualified health center (FQHC) | Federally funded primary care safety net | Referral source; receives discharge follow-ups |

An integrated delivery network (IDN) or health system owns several of these plus a medical group, as Kestrel Valley Health does. Operationally this means one enterprise master patient index, usually one EHR instance, a system transfer center, and "load balancing": moving patients from a full flagship to community hospitals with open beds.

Designations shape flow because ambulances and transfers route by them. They are verified by outside bodies and published, so they are safe to reference in scenarios.

| Designation | Tiers | Flow effect |
|---|---|---|
| Trauma center | Levels I (highest) to V; states designate, the American College of Surgeons verifies Levels I to III | Trauma activations pre-empt ED rooms, CT, OR and blood bank; Level I and II need surgeons promptly available around the clock |
| Stroke center | Acute stroke ready, primary, thrombectomy-capable, comprehensive | Stroke alerts take over the CT scanner; smaller sites ship thrombectomy candidates out ("drip and ship") |
| STEMI receiving center | Has a cardiac catheterization lab with 24x7 percutaneous coronary intervention | Emergency medical services (EMS) bypass closer hospitals; cath team is called in at night |
| Neonatal ICU (NICU) | Levels I (well newborn) to IV (surgical, regional) | Determines which births and newborns are transferred |
| Others | Burn center, pediatric trauma, maternal levels of care, Magnet (a nursing excellence recognition) | Mostly referral routing and recruiting |

## 3. Who runs it: governance, support functions, IT

A governing board appoints the chief executive and, on the recommendation of the medical executive committee (MEC), grants medical staff membership and privileges. The organized medical staff is a semi-independent body with its own bylaws, officers, the MEC and department chairs. Physicians are either employed, contracted through a group (ED physicians, anesthesiologists, radiologists, hospitalists and pathologists very often are), or independent with privileges. Credentialing checks who a clinician is (licence, training, history); privileging decides which procedures they may perform at this hospital. Both are renewed on a fixed cycle, commonly every two or three years depending on accreditor and state (unverified). The practical consequence for data: a physician in the EHR is not always an employee in the HR system, so identity joins between the two fail for a large minority of providers.

| Role | Accountable for | Numbers they watch |
|---|---|---|
| Chief executive officer (CEO) | Everything; board and community | Margin, growth, quality ratings |
| Chief operating officer (COO) | Daily operations, support services, throughput | Length of stay, boarding, OR utilization, labour productivity |
| Chief financial officer (CFO) | Revenue cycle, budget, payer contracts | Operating margin, days cash on hand, days in accounts receivable, denials, case mix index |
| Chief medical officer (CMO) | Medical staff, quality, physician performance | Mortality, readmissions, length-of-stay index, peer review |
| Chief nursing officer (CNO) | All nursing practice and usually the largest workforce | Staffing, turnover, falls, pressure injuries, patient experience |
| Chief information officer (CIO) | Technology, EHR, infrastructure | Uptime, project delivery, cost |
| Chief medical / nursing information officer (CMIO / CNIO) | Bridge between clinicians and IT; order sets, alerts, documentation burden | Alert override rates, time in the EHR |
| Chief information security officer (CISO) | Security programme, incident response, medical-device risk with clinical engineering | Covered in `cybersecurity-downtime.md` |
| Chief quality officer; patient safety officer | Measures, safety events, accreditation readiness | Infections, harm events, core measures |
| Chief experience officer | Patient experience | HCAHPS scores (section 10), complaints and grievances |
| Compliance officer; privacy officer | Billing compliance; HIPAA privacy, access audits | Covered in `audit-identity-privacy.md` |

The nursing chain is CNO, then directors (a service line or several units), then a nurse manager per unit (24x7 accountability, budget, hiring), then charge nurses (the shift leader on a unit, who makes assignments, takes bed calls and usually carries the unit phone), then staff registered nurses (RNs), licensed practical nurses (LPNs), and certified nursing assistants or patient care technicians (CNAs / PCTs).

The functions people forget are the ones that own flow data:

| Function | What it does | Its data |
|---|---|---|
| House supervisor (nursing supervisor, administrator on duty) | The senior nurse running the whole building off-hours: staffing moves, bed decisions, codes, complaints, deaths | Shift report, staffing sheet; often a spreadsheet |
| Patient placement (bed management, bed control) | Assigns every admission and transfer to a bed | Bed-management module of the EHR or a separate capacity system: bed requests, assignments, bed status |
| Transfer center | One phone number for other hospitals to send patients; records acceptances and declines | Transfer log with call time, accept time, arrival; recorded phone lines |
| Case management and social work | Discharge planning, post-acute referrals, barriers | Referral platform events, "avoidable day" codes |
| Utilization review (UR) | Nurses screen each stay for inpatient versus observation status against criteria sets (InterQual or MCG), escalate disagreements to a physician advisor, and talk to payers; the physician's order sets the status | Status orders, review outcomes, payer authorizations, denials |
| Clinical documentation improvement (CDI) | Queries physicians so the chart supports accurate coding | Query logs; affects case mix index |
| Health information management (HIM) | Coding, record completion, release of information, duplicate-record merges | Coding queue, merge events (HL7 `ADT^A40`) |
| Patient access | Registration, insurance verification, scheduling, the admitting desk | Registration events (HL7 `ADT^A04`, `A08`), eligibility transactions |
| Environmental services (EVS) | Cleaning; discharge ("terminal") cleans gate bed reuse | Bed status dirty, in progress, clean with timestamps |
| Patient transport | Moves patients to imaging, procedures, discharge | Transport job request, dispatch, start, complete |
| Clinical engineering (biomed, healthcare technology management) | Maintains medical devices | Computerized maintenance management system (CMMS); see `devices-nursecall-rtls.md` |
| Others | Respiratory therapy, rehabilitation therapies, pharmacy, laboratory, imaging, food service, facilities, security, supply chain | See `periop-ancillary-services.md` and `health-it-landscape.md` |

Hospital IT is organized around the EHR. Application analysts are assigned per module (registration and bed management, ED, inpatient clinical documentation, orders, pharmacy, laboratory, radiology, surgery, scheduling, billing); an integration team runs the interface engine (`KVIE` at Kestrel Valley); clinical informatics (nurses and physicians who work in IT) owns workflow design; then infrastructure, end-user devices, service desk, security and data/analytics. The person who can answer "what does this field mean here" is almost always the module analyst, not the database administrator. Vendor module names and topology are in `health-it-landscape.md`.

## 4. Clinical roles and what they touch

| Role | What they do | Documents | Devices and data trail |
|---|---|---|---|
| Attending physician | Legally responsible physician of record for the stay | Admission history and physical, daily progress notes, orders, discharge summary | Workstation and phone app; `PV1-7` attending in HL7 admit messages |
| Hospitalist | Attending who only does inpatient medicine, in blocks such as seven days on, seven off; typical load about 15 to 18 patients (rule of thumb) | As above; drives most discharges | Rounding list; secure messaging; attending changes generate `ADT^A08` updates |
| Intensivist | ICU attending | Procedures, ventilator orders | ICU monitors, sometimes a tele-ICU hub |
| Resident, fellow | Physicians in training (teaching sites); interns start around 1 July | Most orders and notes, co-signed | Pagers persist here; heavy overnight order volume |
| Advanced practice provider (APP) | Nurse practitioner or physician assistant | Orders and notes within scope | Same as physicians |
| Registered nurse (RN) | Assessment, medications, monitoring, teaching, coordination | Flowsheets (vital signs, intake and output, assessments), medication administration record (MAR), care plan, admission and discharge documentation | Badge tap sign-in, barcode scanner, workstation on wheels (WOW), clinical handheld, dispensing cabinet, nurse-call |
| Charge nurse | Runs the unit for the shift, often with a reduced or no patient assignment | Assignment sheet, staffing and acuity entries, bed-readiness updates | Unit phone; electronic bed board |
| CNA / PCT | Vital signs, hygiene, turning, mobility, glucose checks, sitter duty | Flowsheet rows, glucose meter results | Vital-signs machine, handheld |
| Health unit coordinator (HUC, unit clerk, unit secretary) | Phones, transport requests, sometimes the transfer and discharge keystrokes | The ADT transaction itself on many units | Desk workstation: a single login generating many patients' events |
| Monitor technician | Watches telemetry waveforms for many patients, on the unit or in a central "war room" | Rhythm strips, alarm escalation calls | Central station, phone log |
| Sitter / safety attendant | Continuous one-to-one observation (fall or self-harm risk) | Observation checks | A staffing cost with no bed revenue; virtual sitting replaces some |
| Respiratory therapist, pharmacist, physical / occupational / speech therapist, case manager | Consult services that cross units | Their own notes and charges | Their completion times are common discharge barriers |

A day-shift RN's clock: handoff 06:45 to 07:15, first assessments and the 09:00 medication pass, physician rounds mid-morning, discharges and admissions through the afternoon, a second documentation push before 19:00 handoff. Late charting is normal: a vital sign taken at 08:10 may be filed at 09:40, so every clinical record has both an observed time and a recorded time, and they differ.

## 5. Units, ratios and bed naming

| Unit type | Typical size | Typical RN-to-patient ratio (rule of thumb; varies by site and shift) | Notes |
|---|---|---|---|
| Emergency department | 1 space per 1,400 to 1,600 annual visits | 1:3 to 1:4; 1:1 for resuscitation | Outpatient by status; see `ed-patient-flow.md` |
| Observation / clinical decision unit | 10 to 30 | 1:4 to 1:5 | Outpatient status in an inpatient-looking bed |
| Medical-surgical (med-surg) | 24 to 36 | 1:4 to 1:6 days, up to 1:7 nights | The bulk of beds |
| Telemetry | 24 to 36 | 1:4 to 1:5 | Continuous cardiac monitoring by wearable transmitter |
| Step-down / progressive care unit (PCU, intermediate care) | 12 to 30 | 1:3 to 1:4 | Between ward and ICU; the level most often in short supply |
| Intensive care (medical, surgical, cardiovascular, neuro, pediatric, neonatal) | 8 to 24 | 1:1 to 1:2 | Ventilators, continuous infusions, hourly charting |
| Labor and delivery (L&D) | 8 to 20 rooms | 1:1 to 1:2 in active labor | Unscheduled, own triage and ORs; mother and newborn are two patients, two records |
| Mother-baby (postpartum) | 16 to 30 | 1:3 to 1:4 couplets | Short stays, high turnover |
| Pediatrics | 10 to 30 | 1:3 to 1:4 | Strongly seasonal |
| Oncology | 16 to 30 | 1:3 to 1:5 | Chemotherapy-certified nurses, protective isolation |
| Inpatient behavioral health | 12 to 30 | 1:5 to 1:8 plus technicians | Locked, ligature-resistant rooms, few devices |
| Inpatient rehabilitation | 12 to 30 | 1:5 to 1:7 | Therapy schedule drives the day |
| Perioperative (pre-op, OR, post-anesthesia care unit or PACU) | Varies | OR 1 circulating RN per room; PACU 1:1 to 1:2 | See `periop-ancillary-services.md` |
| Dialysis, infusion, endoscopy, cath lab, interventional radiology | Bays or rooms | Procedure-based | Patients visit from their inpatient bed, usually without an ADT transfer |

California is the only state that sets minimum ratios for every unit type by regulation (in force since 2004, applying at all times including breaks). Oregon comes closest: its 2023 statute (House Bill 2697) put ratios for many hospital unit types into law, hospitals had to comply through their unit staffing plans by 1 June 2024, and civil penalties could be issued from 1 June 2025 (Oregon's individual ratios are not reproduced here because they were not checked). Massachusetts mandates ratios for ICUs only (1:1 or 1:2 by patient stability, law passed 2014). Many other states instead require nurse staffing committees or public reporting of staffing plans. California's numbers are in section 9.

Naming: a location is a hierarchy of facility, unit (the HL7 "point of care"), room and bed. KVMC writes it `4W^4117^A^KVMC` in `PV1-3`. Realistic complications to keep in sample data:

- The nursing unit, the physical location, the cost center and the HL7 point-of-care code are four different lists that only mostly line up.
- Semi-private rooms have beds `A` and `B`; a bed can be blocked because the neighbour is on isolation or of the other sex.
- Virtual or pseudo-beds exist for patients who are not in a real bed: the ED waiting room (`KVED^WR^^KVMC`), hallway spaces (`H01` to `H10`), PACU holds, "ED boarder" beds, discharge lounge chairs, hospital-at-home "beds", and overflow beds opened in pre-op or PACU overnight.
- Licensed beds (465 at KVMC) are the regulatory maximum; staffed beds (420) are those with budgeted staff; available beds at any minute are staffed beds minus occupied, dirty, blocked and held. Occupancy figures are meaningless without saying which denominator was used.

## 6. The daily, weekly and seasonal rhythm

Times are typical for a US hospital on 12-hour nursing shifts; some units run 8-hour shifts changing at about 07:00, 15:00 and 23:00.

| Time | What happens on the floor | Data signature |
|---|---|---|
| 00:00 | Midnight census snapshot for finance and staffing; night medications | Census report; charges for room and board keyed to midnight |
| 04:00-06:00 | Phlebotomy sweep and portable chest X-rays so results are ready for rounds; daily weights | Spike in specimen collections and lab order status messages, then a results wave 05:30 to 07:30 |
| 06:45-07:30 | Nursing handoff (bedside report); night physicians sign out | Trough in charting and medication scans, burst of logins and badge taps on shared workstations |
| 07:00-07:30 | First OR cases "wheels in"; day-surgery arrivals from 05:30 | Registration and pre-op events; first-case on-time start is measured here |
| 08:00-10:00 | The 09:00 medication pass (the day's largest); vital signs; bed huddle around 08:30 | Peak barcode scans and dispensing-cabinet withdrawals; peak concurrent EHR sessions |
| 08:00-12:00 | Physician and multidisciplinary rounds; discharge orders written | Order entry peak; discharge orders cluster 10:00 to 13:00 |
| 10:00-13:00 | ED arrivals climb toward their late-morning-to-evening plateau; PACU starts filling | Rising `ADT^A04` registrations; bed requests accumulate |
| 11:00-16:00 | The crunch: admissions and post-op patients need beds, discharged patients have not yet left | Rising ED boarding hours, PACU holds, pending bed requests; occupancy peaks |
| 14:00-18:00 | Patients physically leave; EVS cleans; beds assigned in a rush | `ADT^A03` discharges peak mid to late afternoon; dirty-to-clean bed events; `ADT^A02` transfers peak 15:00 to 20:00 |
| 18:45-19:30 | Evening handoff, poorly timed because admissions are still arriving | Second charting trough; admissions held in the ED "until after shift change" |
| 21:00 | Evening medication pass | Second scan peak |
| 19:00-07:00 | Fewer physicians (cross-cover, nocturnists), reduced imaging and therapy, ED busy until about 01:00 | Rapid-response calls and transfers to ICU over-represented relative to staffing; ED census decays slowly |

Weekly: elective surgery is concentrated Monday to Thursday (often heaviest Tuesday to Wednesday), so surgical bed demand peaks mid-week. Discharges fall sharply at weekends (fewer consultants, therapy, imaging slots, and post-acute facilities that do not admit), so census builds from Friday and Monday starts full while the ED has its busiest day. Case management and many ancillary services run reduced weekend hours.

Seasonal: respiratory virus season (influenza, RSV, COVID-19) from roughly November to March raises medical census and staff sick calls together; summer brings trauma and fewer elective cases; new residents start around 1 July at teaching sites; elective surgery rises in November and December as patients use met insurance deductibles, then dips in January; holidays produce a discharge push before and a surge after.

## 7. Capacity management

**The daily arithmetic.** A bed huddle (bed meeting, capacity huddle) is a 10 to 15 minute stand-up, typically around 08:00 to 09:00 and again mid-afternoon, run by patient placement or the house supervisor with every charge nurse or manager. Each unit reports census, definite and possible discharges, and barriers. Illustrative KVMC 08:30 huddle:

```text
Staffed 420 | occupied 371 (88%) | blocked 6 (isolation 3, maintenance 2, sitter 1) | available now 43
Supply today:  discharges predicted 68 (41 definite, 27 possible)
Demand today:  ED boarders now 9 + ED admits expected 28 + post-op admits 22 + transfers accepted 4 + direct admits 3 = 66
End of day:    43 + 68 - 66 = +45 on paper
By 14:00:      43 + 15 discharged-and-cleaned - 38 demand arrived = +20, but only 2 telemetry and 0 step-down beds open
```

The lesson is in the last two lines: the day balances in total but not hour by hour, and not by level of care. The 43 also counts open beds in labor and delivery, NICU, pediatrics, behavioral health and rehabilitation that an adult medical patient cannot use, so a house supervisor works from the adult med-surg, telemetry, step-down and ICU lines and never from the house total. This is the Institute for Healthcare Improvement (IHI) Real-Time Demand Capacity (RTDC) method in miniature: predict capacity (discharges by a set time), predict demand, make a plan for the gap, then check the prediction afterwards to learn.

**Rebuilding the census from events.** The feed that tells you all this is HL7 v2 ADT (admit, discharge, transfer) from the EHR. A transfer from the ED to a telemetry bed looks like this:

```hl7
MSH|^~\&|EHR|KVMC|KVIE|KVH|20261207141255-0600||ADT^A02^ADT_A02|KVMC2612070048812|P|2.5.1
EVN|A02|20261207141255-0600||||20261207140900-0600
PID|1||40755182^^^KVH^MR||ALVAREZ^MARISOL^J||19580314|F||||||||||70023334419
PV1|1|I|5W^5121^A^KVMC|||KVED^ED14^A^KVMC|E120977^ABERNATHY^SAMUEL|||MED|||||||||3104472260|||||||||||||||||||||||||20261207100500-0600
```

Read it as: `MSH-9` event `A02` (transfer); `EVN-6` the move happened at 14:09 but `EVN-2` shows it was keyed at 14:12:55; `PID-3` MRN `40755182`; `PID-18` account `70023334419`; `PV1-2` patient class `I` (inpatient); `PV1-3` new location 5W room 5121 bed A; `PV1-6` prior location ED room 14; `PV1-7` attending; `PV1-10` hospital service `MED`; `PV1-19` visit number `3104472260`; `PV1-44` admit time 10:05, which at this site is the inpatient admission order time, not ED arrival at 07:42 (sites differ). Between 10:05 and 14:09 this patient was an inpatient physically in the ED: a boarder.

To hold a census, keep a table keyed by visit number with current class and location, and apply events in order of occurrence (`EVN-6` where it is populated, otherwise `EVN-2`; `MSH-7` is only when the message was sent): `A01` admit and `A04` register create or place; `A02` moves; `A03` removes; `A06` and `A07` change class (outpatient to inpatient and back; an ED or observation patient who is admitted arrives as `A06` at some sites and as `A01` at others); `A08` updates details and should not move the patient, though some feeds do carry a changed `PV1-3` on it, so compare locations instead of assuming; `A11`, `A12` and `A13` cancel an admit, a transfer and a discharge and must reverse the earlier event; `A17` swaps two patients' beds in one message; `A21` and `A22` start and end a leave of absence, during which the bed stays held; `A40` merges two records. Patient class in `PV1-2` is `E` (emergency), `I` (inpatient) or `O` (outpatient); the standard table has no observation value, so each site uses a local code or a separate patient-type field. Occupied beds are the distinct real beds in the table; free beds also need the bed-status feed (dirty, clean, blocked), which rarely travels in ADT (HL7 defines `A20`, bed status update, but most sites keep bed status in the bed-management system). Full state machines are in `hl7v2-workflows.md`; bed mechanics in `inpatient-flow-capacity.md`.

**The vocabulary of a full hospital.**

| Term | Meaning | Data trace |
|---|---|---|
| Midnight census | Patients in beds at 23:59; the finance and staffing denominator | Nightly report; understates midday peak by several percent of beds |
| Boarding | Admitted patients held in the ED (or PACU) for lack of a bed | Gap between admit order or bed request and `A02` out of the ED |
| Capacity alert levels | House-wide status, commonly green / yellow / orange / red (or numbered); names and thresholds vary by site | Usually a manual declaration: email, page, or a status in the capacity system |
| Surge plan, full-capacity protocol | Pre-agreed actions at each level: open overflow areas, hallway beds on inpatient units, cancel or delay electives, extra discharge rounds | Use of overflow or hallway location codes; elective case cancellations |
| Ambulance diversion | ED asks EMS to take patients elsewhere; some states and regions restrict or ban it | Regional EMS status board, not the EHR; diversion hours |
| Placement constraints | Level of care, telemetry, isolation type, sex in semi-private rooms, service cohorting (keeping orthopedics on 6W), behavioral or bariatric needs, proximity to the nurses' station | Bed request attributes; explains why "12 empty beds" can mean none usable |
| Pull versus push | Receiving unit pulls the patient when the bed is clean, versus the ED pushing until someone accepts | Time from bed clean to patient arrival |
| Discharge lounge | Chairs where discharged patients wait for rides so the bed frees sooner | A pseudo-location; discharge time may be stamped on entry or exit |
| Hospital at home | Acute-level care in the patient's home under Medicare's Acute Hospital Care at Home waiver (extended to 30 September 2030 by the Consolidated Appropriations Act, 2026); a virtual unit with its own "beds" | Virtual unit in ADT; remote monitoring feeds |
| Transfer center | Manages inbound requests; declines for capacity are lost revenue and a regional access problem | Transfer log: requests, acceptances, declines with reason, time to accept |

**Command centers.** A capacity command center co-locates patient placement, the transfer center, EVS and transport dispatch, staffing and sometimes EMS liaison in one room with wall displays driven by near-real-time ADT, bed status, OR schedule, ED tracking and staffing data. Typical tiles: census and occupancy by unit, ED boarders and longest wait, pending bed requests by level of care, predicted discharges versus actual, dirty beds and clean times, inbound transfers, OR and PACU holds, and delay alerts ("patient ready, no transport for 40 minutes"). The best-known published example is the Johns Hopkins Hospital Capacity Command Center (opened 2016, built with GE Healthcare); others described publicly include Humber River Hospital in Toronto, Tampa General Hospital and Oregon Health & Science University. The lesson their own accounts stress is that the room and the screens matter less than the authority to act on what they show.

## 8. Flow science in plain language

- **Input, throughput, output.** Asplin and colleagues' 2003 model of ED crowding: crowding is caused by what comes in (input), how fast the ED works (throughput) and, most of all, whether admitted patients can leave the ED (output). It is why ED leaders say crowding is a hospital problem, and why an ED dashboard needs inpatient data.
- **Why occupancy near 85 to 90 percent hurts.** In any queue with random arrivals, waiting time grows non-linearly as utilization approaches 100 percent: there is no slack to absorb a cluster of arrivals. 85 percent is a rule of thumb, not a law; a large pooled bed base tolerates higher occupancy than a 12-bed ICU, and midnight averages hide midday peaks. KVMC at 85 percent average is a hospital that is full most weekday afternoons.
- **Natural versus artificial variability.** ED arrivals vary but are predictable by hour and weekday. Eugene Litvak's work showed that scheduled admissions, especially the elective surgical schedule set by surgeons' block times, are often more variable day to day than emergency arrivals, and that smoothing the elective schedule across the week reduces peak census without adding beds.
- **Bottlenecks and batching.** The system moves at the pace of its tightest step (often step-down beds, the discharge process, or EVS at 16:00). Batching creates waves: physicians rounding on all patients before writing any discharge order, transport dispatching in groups, pharmacy verifying discharge prescriptions in a queue.
- **Lean as hospitals use it.** Daily tiered huddles (for example unit at 07:30, department at 08:00, executive at 09:00, so an issue raised at the bedside reaches an executive within hours), visual management boards, leader rounding on the floor (gemba), standard work, 5S for supply rooms, A3 problem solving and rapid improvement (kaizen) events.
- **High-reliability organization (HRO) principles.** Preoccupation with failure, reluctance to simplify, sensitivity to operations, commitment to resilience, deference to expertise. In practice: a daily safety huddle that asks "what almost went wrong in the last 24 hours".
- **Just Culture and event reporting.** Staff report errors, near misses and unsafe conditions into a safety event (incident) reporting system; Just Culture distinguishes human error (console), at-risk behaviour (coach) and reckless behaviour (discipline). Serious harm triggers a root cause analysis (RCA); The Joint Commission calls the worst events sentinel events. Report volume is a culture measure: a rising count of near-miss reports is good news.

## 9. Staffing

Nursing is budgeted in **hours per patient day (HPPD)**: productive nursing hours divided by patient days (census at midnight, sometimes adjusted). Rules of thumb for total nursing HPPD: med-surg roughly 8 to 10, step-down 10 to 13, ICU 16 to 24; targets are unit-specific budget numbers. A **staffing grid** (matrix) converts census into staff per shift, for example on 4W: census 28 to 32 on days means 6 RNs, 3 CNAs, 1 charge, 1 HUC. An **acuity tool** adjusts for how sick patients are, from EHR documentation or charge-nurse scoring.

The mechanics that produce data and conflict:

- The **staffing office** (central staffing) and the house supervisor rebalance before each shift and often every four hours: float-pool nurses, staff floated between units, per-diem staff, overtime and incentive shifts, agency and travel nurses (contracts commonly 13 weeks), and "low census" cancellations when a unit is over grid.
- **Call-offs** (sick calls) are meant to arrive a set notice period before the shift (commonly two hours or more, by policy) and in practice keep arriving until it starts. A unit short one RN closes beds in practice even though they still appear staffed in the system: the hidden "blocked for staffing" bed.
- **Churn is the hidden workload.** A unit with a midnight census of 28 may have 10 discharges and 10 admissions that day. Each admission takes an RN roughly an hour or more of assessment, reconciliation and teaching (rule of thumb), so midnight-census staffing understates work on high-turnover units. Count ADT events per unit per shift to show it.
- **Sitters** consume a staff member per patient; **virtual sitting** (one technician watching many rooms by camera) and **virtual nursing** (a remote RN doing admission history, discharge teaching and second-nurse checks by in-room video) are the main current responses.
- **Systems**: a scheduling and time-and-attendance system (for example UKG or symplr Workforce; QGenda is common for physician schedules) holds scheduled and worked shifts, usually exported nightly; the EHR holds nurse-to-patient assignments ("treatment team") in real time; badge-clock punches are real time but live in HR. Agency staff often sit outside the HR system, which breaks identity joins.

California's minimum ratios (California Code of Regulations, Title 22, section 70217), the set everyone else quotes. Each is one licensed nurse to that many patients "or fewer at all times". Medical-surgical has been 1:5 since 2005, and step-down, telemetry and specialty care have had their current values since 2008. "Licensed nurse" includes licensed vocational nurses within limits, but NICU and critical trauma assignments must be RNs:

| Unit | Nurse:patients | Unit | Nurse:patients |
|---|---|---|---|
| Critical care, NICU | 1:2 | Telemetry | 1:4 |
| OR | At least one circulating RN plus a scrub assistant per occupied room (not a ratio) | Medical-surgical | 1:5 |
| PACU | 1:2 | Pediatrics | 1:4 |
| Labor and delivery (active labor) | 1:2; antepartum 1:4 | Postpartum | Mothers only 1:6; mother-baby couplets 1:4 (eight patients) |
| Step-down | 1:3 | Psychiatric | 1:6 |
| ED | 1:4; critical care patients 1:2; critical trauma 1:1 (an RN) | Specialty care (such as oncology) | 1:4 |

## 10. The money that drives behaviour

Just enough to understand motives; claim mechanics are in `fhir-dicom-x12.md`.

- **Inpatient: fixed price per stay.** Medicare's Inpatient Prospective Payment System (IPPS) assigns each stay a Medicare Severity Diagnosis-Related Group (MS-DRG) from the coded diagnoses and procedures, and pays roughly a base rate times the DRG's relative weight, with adjustments for local wages, teaching, share of low-income patients, and outliers. Many Medicaid and commercial contracts copy the structure; others pay per day (per diem) or a percentage of charges. Consequence: a longer stay earns nothing extra, so hospitals track actual length of stay against the geometric mean length of stay (GMLOS) CMS publishes for each DRG.
- **Case mix index (CMI)** is the average DRG weight of a hospital's discharges, a measure of how sick and resource-intensive its patients are on paper. It depends on documentation, which is why CDI specialists query physicians about complications and comorbidities (CC and MCC, the secondary diagnoses that move a stay to a higher-weighted DRG).
- **Outpatient** care, including ED visits, same-day surgery and observation, is paid per service under the Outpatient Prospective Payment System (OPPS), generally much less than an inpatient stay.
- **Observation versus inpatient.** Observation is outpatient status in a hospital bed while clinicians decide whether to admit. Under Medicare's **two-midnight rule** (admissions on or after 1 October 2013), Part A generally pays for an inpatient admission when the admitting practitioner expects medically necessary hospital care crossing at least two midnights and the record supports that expectation; since 2016 a shorter expected stay can qualify case by case, and procedures on Medicare's inpatient-only list are inpatient regardless. Medicare Advantage plans have had to apply the same benchmark since 2024, which has not ended the disputes. The status is set by a physician order, reviewed by utilization review, and can change mid-stay (HL7 `ADT^A06` outpatient-to-inpatient, `A07` the reverse; on the claim, an inpatient stay changed to outpatient before discharge carries condition code 44). For data: an observation patient occupies a real bed but is excluded from inpatient census, inpatient discharges and readmission counts, and observation time does not count toward the three-day inpatient stay traditional Medicare requires before covering a SNF stay.
- **Payer mix.** Medicare and Medicaid typically pay near or below cost and commercial insurers above it (rule of thumb), so the share of commercially insured patients largely determines margin. Hospital margins are thin, commonly low single digits, and labour is the largest expense at roughly half or more of the total (rule of thumb).
- **Penalties and public scores.** The Hospital Readmissions Reduction Program (HRRP) cuts a hospital's Medicare fee-for-service base DRG payments by up to 3 percent for excess 30-day readmissions after heart attack, heart failure, pneumonia, chronic obstructive pulmonary disease, coronary bypass surgery, and elective hip or knee replacement. Hospital Value-Based Purchasing (VBP) withholds 2 percent and redistributes it by performance. The Hospital-Acquired Condition (HAC) Reduction Program cuts 1 percent from the worst-performing quarter of hospitals. HCAHPS (Hospital Consumer Assessment of Healthcare Providers and Systems) is the standard post-discharge patient survey, reported as "top-box" percentages. CMS publishes overall star ratings of one to five; the Leapfrog Group publishes A-to-F safety grades twice a year. Boards read these.

## 11. Regulators and accreditors

| Body | What it governs | Operational touchpoint |
|---|---|---|
| Centers for Medicare & Medicaid Services (CMS) | Conditions of Participation (CoPs, 42 CFR Part 482; Part 485 Subpart F for CAHs): the rules for being paid by Medicare | Surveys, usually by the state agency; an "immediate jeopardy" finding puts the hospital's Medicare provider agreement on a short termination clock |
| The Joint Commission (TJC) | Largest accreditor; accreditation gives "deemed status" for CMS | Unannounced survey about every three years using tracers (following a patient's path); its National Patient Safety Goals (two patient identifiers, alarm management, medication reconciliation, suicide-risk reduction) were replaced from 1 January 2026 by National Performance Goals as part of its "Accreditation 360" overhaul, and the new goals are reported to include nurse staffing (unverified: taken from search summaries, the source page could not be opened) |
| DNV, ACHC, CIHQ | Alternative accreditors with deemed status | DNV surveys annually and ties to ISO 9001 |
| State health department | Hospital licence, bed licences, complaint investigations, sometimes certificate of need | Licensed-bed counts; reportable events |
| EMTALA (Emergency Medical Treatment and Labor Act) | Anyone presenting to an ED gets a medical screening exam and stabilization regardless of ability to pay; rules for transfers | Central ED log of every presenter, including those who leave; registration must not delay screening |
| Occupational Safety and Health Administration (OSHA) | Worker safety | Sharps injuries, workplace violence, injury logs |
| Food and Drug Administration (FDA) | Drugs, devices, blood | Recalls, device adverse-event reports |
| Drug Enforcement Administration (DEA) | Controlled substances | Dispensing-cabinet counts, waste witnessing, theft or loss reports; see `periop-ancillary-services.md` |
| CLIA (Clinical Laboratory Improvement Amendments); College of American Pathologists (CAP) | Laboratory certification; laboratory accreditation | Quality control, proficiency testing, operator competency for point-of-care devices |
| Life Safety Code (NFPA 101) and NFPA 99, enforced through CMS and accreditors | Fire and building safety | Fire-door, generator and medical-gas testing records |
| HHS Office for Civil Rights | HIPAA privacy and security | See `audit-identity-privacy.md` |

"Survey readiness" is a permanent state: when surveyors arrive, a code word goes out and leaders round on units. Expect a visible burst of policy lookups and overdue-task completions in logs that week.

## 12. Emergency codes and alerts

Code names are not standardized nationally. Many hospital associations now promote plain language ("Medical emergency, adult, 5 West room 5114") because colour codes differed between neighbouring hospitals; "code blue" and "code red" survive almost everywhere.

| Alert | Meaning | Who responds | Data trace |
|---|---|---|---|
| Code blue | Cardiac or respiratory arrest | Code team: physician, ICU RN, respiratory therapist, pharmacist, anesthesia | Operator or paging-system log, overhead page, code record (paper scribed then scanned, or EHR code narrator), defibrillator device log, emergency drug withdrawals from the crash cart or cabinet override, then usually an `A02` to ICU or an `A03` with expired disposition |
| Rapid response team (RRT) | Deteriorating patient, called before arrest; anyone may call, often including family | ICU RN, respiratory therapist, sometimes a physician | Paging log, RRT note, early-warning score in flowsheets, unplanned ICU transfer |
| Stroke alert (code stroke) | Suspected acute stroke | ED physician, neurology (often tele-stroke), CT, pharmacy | Timestamps for door, CT start, CT read, thrombolytic bolus; widely used programme targets are door-to-CT within 20 to 25 minutes and door-to-needle within 60, with stretch goals below that (rule of thumb; sites set their own) |
| STEMI alert | ST-elevation heart attack, often activated from the ambulance ECG | Cath lab team, interventional cardiologist | ECG acquisition time (from the ECG device), activation page, cath lab arrival, balloon ("device") time; the usual target is door-to-balloon within 90 minutes (rule of thumb; registries define the exact start clock) |
| Sepsis alert | Screening criteria met | Bedside RN and physician, sometimes a sepsis nurse | EHR best-practice alert firing and acknowledgement, lactate order and result, blood cultures, antibiotic administration scan; the CMS sepsis bundle measure (SEP-1) is abstracted from these times |
| Trauma activation | Tiered (full, partial) by pre-hospital criteria | Trauma surgeon, ED, anesthesia, blood bank, CT | Activation page with EMS estimated arrival; resus bay (`RS1` to `RS4`) occupancy |
| Security and behavioral (often code gray, code silver for a weapon) | Combative person, active threat | Security, behavioral response team | Security incident system, panic-button and duress alarms, workplace-violence reports |
| Infant or child abduction (often code pink) | Infant security tag alarm | All staff watch exits | Infant-protection system alarm, door lock events |
| Fire (code red), hazardous spill, bomb threat, internal or external disaster | Facility emergencies | Facilities, incident command | Fire panel, building system and mass-notification logs; disaster activation opens the hospital incident command system (HICS) |

## 13. What great looks like versus struggling

| Dimension | Great | Struggling | Data signature |
|---|---|---|---|
| Discharge planning | Expected discharge date entered within 24 hours of admission and kept current | Discharge is a surprise on the day | Share of inpatients with an expected discharge date; its accuracy |
| Discharge timing | Orders written early, spread through the day; some patients leave before noon | Batch of discharges at 16:00 to 18:00 | Hourly histogram of `A03`; order-to-departure interval |
| Bed assignment | Pull: bed assigned before it is clean, patient moves within 30 to 60 minutes of ready | Push: ED calls repeatedly; units delay until after shift change | Bed-clean-to-occupied time; dip in `A02` arrivals 18:30 to 19:30 |
| Bed honesty | Bed status reflects reality | Hidden beds: discharged patients left in the system, clean beds marked dirty, unofficial holds | Long gaps between physical departure (transport, RTLS) and `A03`; beds dirty for hours with no clean in progress |
| EVS | Discharge clean turnaround around an hour from request, staffed to the afternoon peak | Day-shift-heavy EVS staffing, queues at 17:00 | Dirty-to-clean intervals by hour |
| Boarding | Few boarders, acted on at defined thresholds | Boarding normalized; hallway beds daily | Boarder hours per day; hallway location use |
| Coordination | Tiered huddles; command center or shared electronic bed board; one source of truth | Phone calls, whiteboards, a private spreadsheet per unit | Whether the huddle numbers can be reproduced from system data |
| Weekends | Discharges per day near the weekday rate | Friday census ramp, Monday gridlock | Discharges by weekday; Monday 08:00 census |
| Surgery | Elective schedule smoothed against bed capacity | Tuesday-Wednesday peaks; same-day cancellations for no bed | Daily variance in scheduled admissions; PACU hold minutes |
| Staffing | Stable core staff, small float pool, low turnover | Heavy agency use, mandatory overtime, beds closed for staffing | Agency hours share; staffed versus licensed gap |
| Safety culture | Many near-miss reports, daily safety huddle | Few reports, blame | Reports per 1,000 patient days |
| IT | Downtime procedures drilled; interface monitoring with clinical owners | Downtime improvised; interface backlog found by nurses | See `health-it-landscape.md`, `cybersecurity-downtime.md` |

## 14. The wider system in one page

**Who pays.** A hospital bills many payers under different rules, which is why registration captures insurance so carefully.

| Payer | Who it covers | How it behaves toward a hospital |
|---|---|---|
| Traditional Medicare (Part A inpatient, Part B outpatient) | People 65 and over and some with disabilities | Fixed published rates (IPPS, OPPS); little prior authorization; quality penalties |
| Medicare Advantage (Part C) | Medicare beneficiaries who choose a private plan; now more than half of them | Private insurers paid by Medicare; prior authorization, status disputes (inpatient versus observation) and denials make it the main payer friction point |
| Medicaid, mostly through managed-care plans | Low-income people; state-run with federal funding | Lowest rates; eligibility churn; supplemental payments matter to safety-net hospitals |
| Commercial (employer plans, many self-funded with an insurer as administrator; individual marketplace plans) | Working-age people and families | Negotiated rates above Medicare; the source of margin; authorization and denial workload |
| Uninsured / self-pay; others (Veterans Affairs, TRICARE, workers' compensation) | | Charity care and bad debt; emergency care is owed regardless under EMTALA |

**Post-acute care.** Where patients go next determines whether a bed frees up. Skilled nursing facilities take the most patients and cause the most delay (referral sent, clinical review, payer authorization, bed offer, transport); home health agencies send nurses and therapists to the home; inpatient rehabilitation takes patients who can tolerate intensive therapy; LTACHs take the long-stay complex; hospice provides end-of-life care at home or in a facility. A patient who is medically ready but waiting for placement generates "avoidable days", recorded by case managers with a reason code.

**Public health.** State and local health departments and the Centers for Disease Control and Prevention (CDC) receive automated feeds from hospitals: reportable laboratory results, case reports, ED visit data for syndromic surveillance, immunizations, and infection and capacity data through CDC's National Healthcare Safety Network (NHSN). Since 1 November 2024 CMS (through its fiscal year 2025 inpatient payment rule) again requires hospitals, including critical access hospitals, to report to NHSN their patients and new admissions with confirmed COVID-19, influenza and RSV by age group, and inpatient and ICU bed capacity and occupancy. Submission is weekly (cadence unverified). In a declared emergency the hospital activates its incident command system and reports bed availability to regional and state coordinators.

**Cross-sector data flows a hospital takes part in.**

| Exchange | Standard | Direction and freshness | Purpose |
|---|---|---|---|
| Eligibility check | X12 270 / 271 | Out and back, seconds, at registration | Is the patient covered |
| Prior authorization, admission notification | X12 278, payer portals, fax; FHIR-based APIs phasing in | Hours to days | Permission to treat or admit |
| Claim and remittance | X12 837 (institutional and professional) / 835 | Days after discharge; payment in weeks | Getting paid |
| E-prescribing | NCPDP SCRIPT | Real time to retail pharmacies | Discharge prescriptions |
| Reference laboratory | HL7 v2 orders (`OML` / `ORM`) and results (`ORU`) | Results hours to days | Send-out tests |
| Admission and discharge notifications | HL7 v2 ADT, often through a health information exchange (HIE) or notification vendor; required by the CMS CoPs since 2021 | Near real time | Tell primary care and post-acute providers their patient was admitted or discharged |
| Record exchange | Document query networks (Carequality, CommonWell, eHealth Exchange; TEFCA as the federal framework), FHIR APIs | On demand | Outside records at the point of care |
| Electronic laboratory reporting; electronic case reporting | HL7 v2.5.1 `ORU^R01`; CDA case report (eICR) | Automatic, minutes to a day | Reportable diseases |
| Syndromic surveillance | HL7 v2 ADT (`A04`, `A08`, `A03`, and `A01` for admissions) from the ED | Minutes to 24 hours | Outbreak and trend detection |
| Immunization registry | HL7 v2 `VXU^V04`, query `QBP` | Real time | State immunization records |
| Prescription drug monitoring programme (PDMP) | State-specific query, often embedded in the EHR | Real-time lookup | Controlled-substance history |
| EMS record | NEMSIS-based patient care report | At or after handover; often a PDF | Pre-hospital times and treatment |
| Quality and registries | QRDA files for electronic measures; abstracted registries (trauma, cancer, stroke, cardiac) | Quarterly; months behind | Public reporting, penalties, accreditation |
| Price transparency | Machine-readable files of standard charges on the hospital's website | Updated at least annually | Federal requirement since 2021 |

**Current pressures on hospitals (late 2026).** These explain what customers will and will not fund.

1. **Workforce and labour cost.** Nurse and technician shortages, turnover and contract labour keep staffing the first operational constraint; virtual nursing, flexible scheduling and workplace-violence prevention are live programmes.
2. **Payer friction.** Medicare Advantage growth has increased prior authorization, inpatient-versus-observation disputes and denials, pulling money and staff into utilization review and appeals.
3. **Coverage losses.** The enhanced Affordable Care Act premium subsidies expired at the end of 2025. Going into 2026 the Urban Institute projected more than 4 million newly uninsured people, and hospital groups expected more self-pay patients, delayed care and pressure on already thin margins, building through the year and hitting safety-net hospitals hardest (these are projections reported in January 2026; measured 2026 results were not checked). The 2025 federal budget reconciliation law also reduces federal Medicaid spending over the following years. The combined effect is more uncompensated care and a worse payer mix, felt most at rural and safety-net sites.
4. **Capacity strain and care moving out.** Mean US hospital occupancy rose from about 64 percent in the decade before the pandemic to about 75 percent afterwards (data to April 2024), mainly because staffed beds fell by about 16 percent while hospitalizations stayed roughly flat; the authors project about 85 percent for adult beds by 2032 if nothing changes (Leuchter and colleagues, JAMA Network Open, 2025). With post-acute placement slow, boarding persists even without a surge, while surgery and acute care shift to ASCs, outpatient settings and the home. Medicare's 2026 outpatient payment rule pushes the same way: it began phasing out the inpatient-only procedure list and extended lower "site-neutral" rates to drug administration at off-campus hospital outpatient departments (from search summaries of the rule, not the rule itself).
5. **Cybersecurity and third-party dependence.** Ransomware and vendor outages (the 2024 Change Healthcare attack stopped claims flow nationally) made downtime readiness a board topic; see `cybersecurity-downtime.md`.

International note: vocabulary and incentives change outside the US (UK: A&E for ED, theatre for OR, ward for unit, consultant for attending, a four-hour emergency standard, no per-stay insurance billing at the bedside). Do not export two-midnight, DRG-margin or payer-mix reasoning to a non-US audience without checking.

## 15. Data sources and logs

| Source | What it records | Message or event and key fields | Owner | Freshness |
|---|---|---|---|---|
| EHR ADT feed | Registration, admit, transfer, discharge, class change, cancel, merge | HL7 v2 `ADT^A01/A02/A03/A04/A06/A07/A08/A11/A12/A13/A40`; `PV1-2` class, `PV1-3` location, `PV1-6` prior location, `PV1-19` visit, `PV1-44/45` admit and discharge times, `EVN-2` recorded and `EVN-6` occurred | Patient access and bed-management analysts; integration team | Real time, but entered by people: minutes to hours late |
| Bed management / capacity system | Bed requests, assignments, bed status, EVS and transport jobs | Vendor events or database rows (*illustrative*): request time, level of care, assigned bed, dirty / in progress / clean times | Patient placement, EVS | Real time |
| Orders and results | Admission, discharge, status and transfer orders; lab and imaging | HL7 v2 `ORM^O01` / `OMG` / `OML`, `ORU^R01`; order control and status codes | Orders, lab and imaging analysts | Real time |
| Clinical documentation | Flowsheets, MAR, notes, expected discharge date, acuity | Mostly not on standard interfaces; EHR reporting database | Clinical documentation analysts | Reporting database typically refreshed nightly |
| EHR audit log | Who opened or changed what, from which workstation | See `audit-identity-privacy.md` | Privacy and security | Real time to daily export |
| Scheduling, time and attendance | Scheduled and worked shifts, floats, overtime, agency | Vendor export or API (*illustrative*) | Nursing administration, HR | Nightly; punches near real time |
| OR and procedural schedule | Cases, block, in-room times | HL7 v2 `SIU` scheduling messages; see `periop-ancillary-services.md` | Perioperative analysts | Real time |
| Paging, secure messaging, operator console | Codes, alerts, on-call contact | Vendor logs (*illustrative*): group, time sent, acknowledged | Telecom, clinical communications | Real time |
| Transfer center log | Requests, acceptances, declines | Application rows; call recordings | Transfer center | Real time |
| Safety event reporting | Incidents, near misses | Free text plus category and harm level | Quality and risk; protected and rarely shared | Days |
| Finance and decision support | Charges, cost, DRG, CMI, payer | Billing extracts | Finance | Days to weeks after discharge (coding lag) |
| Quality abstraction and registries | Core measures, readmissions, infections | Abstracted files; NHSN | Quality | Weeks to months |
| Nurse call, real-time location, building systems | Calls, staff presence, room occupancy | See `devices-nursecall-rtls.md` | Clinical engineering, facilities | Real time |

## 16. Metrics and benchmarks

| Metric | Precise definition | Computed from | Typical value or benchmark | Source |
|---|---|---|---|---|
| Average daily census (ADC) | Patient days in period divided by days | Midnight census | KVMC about 357 | Reference hospital |
| Occupancy | Census divided by staffed (or licensed) beds; say which, and at what hour | ADT replay or census report | US mean about 75% of staffed beds after the pandemic (data to April 2024), up from about 64% in the decade before it; 85% is the commonly quoted ceiling for smooth flow, and large urban hospitals often run above it | Leuchter 2025 for the national means; the 85% ceiling is a rule of thumb |
| Average length of stay (ALOS) | Inpatient days divided by inpatient discharges, excluding observation and usually newborns | `A01` or inpatient order to `A03` | About 4.5 to 5.5 days for general acute hospitals | Rule of thumb; KVMC 5.0 |
| Length-of-stay index (observed / expected) | Actual stay divided by expected stay (DRG geometric mean or a risk model) | Billing data | 1.0 is expected; below is better | Definition |
| Case mix index | Mean MS-DRG relative weight of discharges | Coded claims | Roughly 1.3 to 1.7 community, 1.8 to 2.2 or more academic; say whether it is Medicare-only or all-payer, because all-payer includes low-weight obstetric and newborn stays and runs lower | Rule of thumb |
| Discharges before noon | Share of discharges with departure time before 12:00 | `A03` event time | Often 10% to 25% achieved; common targets are 25% to 40% (see `inpatient-flow-capacity.md`), though some argue for spreading discharges across the day instead | Rule of thumb |
| Discharge order-to-departure | Departure minus discharge order time | Order message and `A03` | Commonly 2 to 4 hours | Rule of thumb |
| ED boarding time | Admit decision (or bed request) to departure from the ED | ED tracking and `A02` | See `ed-patient-flow.md`; KVMC median 148 min | Reference hospital |
| Bed turnaround | Patient out to bed clean and ready | Bed status events | About 45 to 90 minutes end to end, including response | Rule of thumb |
| 30-day readmission rate | Unplanned inpatient readmissions within 30 days of discharge divided by index discharges | Claims or ADT with merge handling; excludes observation returns | Mid-teens percent for Medicare patients | Rule of thumb |
| Nursing HPPD | Productive nursing hours divided by patient days | Time and attendance plus census | See section 9 | Rule of thumb |
| Agency share | Agency hours divided by total nursing hours | Staffing system | Low single digits in stable times; far higher during shortages | Rule of thumb |
| RN turnover | Separations divided by average RN headcount, annual | HR | Mid to high teens percent in recent industry surveys | Rule of thumb |
| Observation rate | Observation stays divided by observation plus inpatient stays | Patient class | Varies widely by payer mix and UR practice | Varies by site |
| Avoidable days | Days in hospital after medical readiness | Case-management codes | Site-defined | Varies by site |
| Transfer decline rate | Declined inbound requests divided by requests | Transfer log | Site-defined; "declined for capacity" is the one to watch | Varies by site |
| HCAHPS top-box | Share of respondents giving the most favourable answer | Survey vendor | Published per hospital by CMS | CMS |
| Operating margin | Operating income divided by operating revenue | Finance | Low single digits | Rule of thumb |

## 17. Pitfalls and realism rules

1. **Census is replayed, not read.** Out-of-order messages, late entry (`EVN-6` earlier than `EVN-2`), cancels (`A11`, `A12`, `A13`), merges (`A40`), duplicates after interface resends, and test patients (surname `ZZTEST`) all corrupt a naive count. Order by event time, apply cancels, de-duplicate on `MSH-10` (and on visit number, event type and `EVN-6` together, because a replay from the source can carry a new control ID), filter test patients.
2. **Discharge time is when someone clicked.** The patient may have left an hour earlier, or still be sitting in the room waiting for a ride. Only transport, real-time location or bed-status events show the physical truth.
3. **Three clocks for "admission".** ED arrival, inpatient admit order, and arrival on the unit. `PV1-44` may hold the first or second depending on site and EHR configuration. Ask before computing length of stay.
4. **Observation patients are in beds but not in inpatient statistics.** A dashboard built on inpatient class (`PV1-2` = `I`) shows free beds that are full of observation patients, and the observation class code itself is local to each site. ED boarders are the reverse: inpatients with no inpatient bed. Decide explicitly whether each counts.
5. **Empty is not available.** Dirty, blocked, held, wrong level of care, wrong sex for the room, or no nurse. Sample data should include blocked beds with reasons.
6. **Location codes are not units.** Pseudo-locations (waiting room, hallway, discharge lounge, PACU hold, virtual units) must be mapped before counting beds; departments visited for a test usually produce no transfer event.
7. **Midnight census hides the day.** Staffing, occupancy and finance run on midnight; operations hurt at 14:00. Show both.
8. **Averages hide the tail.** Use medians and 90th percentiles for any interval; a few multi-day boarders or 60-day stays dominate means.
9. **Ratios and code names are local.** Outside California, ratios are policy and grid, not law; code colours differ by hospital. Say "typically" and let the customer correct you.
10. **Roles are not people.** One nurse may be charge today and staff tomorrow; an agency nurse may share a generic account in a badly run site; a unit clerk's login produces the ADT events for a whole unit. Do not infer who moved the patient from who keyed the transfer.
11. **Do not blame a department from one interval.** A slow discharge is rarely nursing's or EVS's fault alone. Present flow metrics as system measures, or the workshop turns defensive.
12. **Money logic is payer-specific.** Two-midnight, HRRP and DRG payment are Medicare rules that others partly copy. Charges are list prices and are not payments.
13. **Weekends and holidays are different hospitals.** Synthetic data with flat weekday-like weekends is the fastest way to lose a charge nurse's trust.
14. **Synthetic only.** Use KVMC conventions for every identifier; never a real hospital's unit names, staff or patients.

## 18. Use-case seeds

1. Will we have enough beds at 14:00 today, by level of care? House supervisor: ADT replay, discharge orders, expected discharge dates, OR schedule, ED admit predictions.
2. Which discharged patients are still occupying beds, and what are they waiting for? Charge nurse, case manager: discharge order time versus `A03`, transport and pharmacy events.
3. Where is the hidden capacity? COO: beds dirty for more than 90 minutes, beds blocked with stale reasons, clean beds unassigned while requests are pending.
4. Is weekend discharge performance driving Monday gridlock? CNO, CMO: discharges by weekday, Monday 08:00 census, Monday boarding hours.
5. Does the elective surgical schedule create our mid-week peak? Perioperative director: scheduled post-op admissions by day against census by unit.
6. Are we staffing to midnight census or to workload? Nurse manager: ADT events per unit per shift against the staffing grid.
7. How much capacity are we declining? Transfer center director: requests, declines by reason, time to accept, by hour and service.
8. Which patients have no expected discharge date after 24 hours? Hospitalist lead: admission time versus first expected-discharge-date entry.
9. Is charting or ADT entry running late on some units? Informatics: gap between `EVN-6` and `EVN-2`, by unit and shift.
10. How fast do we respond to deterioration? Quality: rapid-response and code-blue pages, early-warning scores, unplanned ICU transfers by hour and unit.
11. Are observation stays drifting past two midnights? Utilization review: observation class duration, `A06` conversions, payer.
12. What did the capacity alert actually change? COO: discharges, EVS turnaround and boarding in the four hours after each declared alert level.

## 19. Sources

Pages opened for this file:

- [California Code of Regulations, Title 22, section 70217, Nursing Service Staff (Cornell Legal Information Institute)](https://www.law.cornell.edu/regulations/california/Cal-Code-Regs-Tit-22-SS-70217): the California ratio table and its 2005 and 2008 changes (section 9).
- [HL7 v2 chapter 3, Patient Administration (hl7.eu)](https://www.hl7.eu/refactored/ch03.html): names of ADT trigger events `A01` to `A22` and `A40` (section 7).
- [CMS, Hospital Readmissions Reduction Program](https://www.cms.gov/medicare/payment/prospective-payment-systems/acute-inpatient-pps/hospital-readmissions-reduction-program-hrrp): 3 percent cap, six conditions, payments affected (section 10).
- [CMS fact sheet, Two-Midnight Rule](https://www.cms.gov/newsroom/fact-sheets/fact-sheet-two-midnight-rule-0): 1 October 2013 start, the benchmark, the case-by-case exception (section 10).
- [UCLA newsroom on Leuchter et al., JAMA Network Open, February 2025](https://newsroom.ucla.edu/stories/us-facing-critical-hospital-bed-shortage-by-2032-ucla-research-suggests): national occupancy 64 to 75 percent, 16 percent fewer staffed beds, 85 percent projection (sections 14 and 16).
- [American Hospital Association fact sheet, The Hospital-at-Home Program](https://www.aha.org/fact-sheets/the-hospital-home-program): waiver extended to 30 September 2030 (section 7).
- [CDC NHSN Hospital Respiratory Data](https://www.cdc.gov/nhsn/psc/hospital-respiratory-reporting.html): reporting from 1 November 2024 and the data elements (section 14).
- [Chief Healthcare Executive, hospitals and the lapse of Affordable Care Act subsidies, January 2026](https://www.chiefhealthcareexecutive.com/view/hospitals-face-blow-with-lapse-of-affordable-care-act-subsidies): subsidy expiry and the projections for hospitals (section 14).

Not opened. From search-result summaries only: Oregon House Bill 2697 dates (Oregon Health Authority material); the Medicare 2026 outpatient rule (CMS fact sheet of 21 November 2025 and trade summaries); the Joint Commission's National Performance Goals; the Massachusetts ICU ratio law. From memory, to be treated as pointers: Asplin et al., "A conceptual model of emergency department crowding", Annals of Emergency Medicine, 2003; Litvak and Long on artificial variability; the IHI Real-Time Demand Capacity method; Weick and Sutcliffe's five high-reliability principles; Value-Based Purchasing and HAC Reduction Program percentages; the Medicare Advantage two-midnight requirement and condition code 44; facility definitions and designation tiers in section 2; the dates in the section 14 exchange table; stroke and STEMI time targets; published accounts of the capacity command centers named in section 7; staffing product names in section 9. All other figures are labelled rules of thumb in the text.
