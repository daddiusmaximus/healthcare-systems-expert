# Perioperative, laboratory, imaging and pharmacy services

> **When to read this:** when a question, workshop or sample dataset involves the operating rooms or procedural areas, the clinical laboratory, imaging department operations, or the medication-use process (pharmacist verification, automated dispensing cabinets, barcode administration, smart-pump links, controlled-substance diversion). It explains how each service works on the floor, what timestamp or event each step leaves, which system records it, and what the data says about the hospital.

## Contents
1. The 60-second mental model
2. Perioperative services: how a surgical case flows
3. Periop timestamps, systems and messages
4. Periop metrics and the arguments about them
5. Sterile processing, supplies, implants and the OR environment
6. Procedural areas: cath lab, interventional radiology, endoscopy, obstetric ORs
7. Laboratory: organization and systems
8. The specimen lifecycle and its timestamps
9. Lab messages and instrument logs
10. Lab quality, blood bank, microbiology and point-of-care testing
11. Imaging operations
12. Pharmacy: the medication-use process and order verification
13. Automated dispensing cabinets
14. Barcode medication administration and the eMAR
15. Smart infusion pumps from the pharmacy side
16. Pharmacy messages and sample records
17. Controlled-substance diversion
18. Data sources and logs
19. Metrics and benchmarks
20. Pitfalls and realism rules
21. Use-case seeds
22. Sources

## 1. The 60-second mental model

Ancillary and procedural services are where the hospital's work gets done to the patient, and each one is a queue with its own clock. The operating rooms are often the largest single source of hospital revenue and margin (rule of thumb; it depends on payer mix and service lines) and a major driver of bed demand; the lab and imaging decide how fast the emergency department (ED) and the wards can make decisions; pharmacy runs the highest-volume clinical process in the building and has the richest transaction logs.

Four things to hold on to:

- **Every service leaves timestamps, but each timestamp is typed by a person or a machine at a different moment from the event it names.** A circulating nurse clicks "incision" when she has a free hand; a phlebotomist scans "collected" at the bedside or, under pressure, at the nurses' station afterwards; a nurse documents a dose at the end of a med pass. Read every time as "event time as recorded", and know which ones are machine-captured (instrument result time, scanner image time, cabinet drawer-open time) and which are keyed.
- **The join keys are the order number, the accession number and the visit number.** Placer order number (the EHR's, `ORD884213907`) and filler number (the lab's accession `L2612060187`, the imaging accession `CT2600041275`, the pharmacy order ID) tie orders to specimens, images, dispenses and results. The visit number (`3104458821`) ties all of it to the patient's stay. The surgical case ID is a fourth key that lives mostly inside the surgical module.
- **Most of these systems are either modules of the enterprise EHR (Epic-style: OpTime for surgery, Beaker for lab, Radiant for imaging, Willow for pharmacy) or separate ancillary systems behind the integration engine (`KVIE`).** Which one a site runs decides whether a timestamp is visible as an HL7 v2 message or only in the EHR's reporting database the next morning.
- **Pharmacy has three independent ledgers of the same dose**: the order (EHR), the physical removal (dispensing cabinet), and the administration (barcode scan on the electronic medication administration record, eMAR). Reconciling them is how hospitals find missing doses, workflow strain and diversion.

## 2. Perioperative services: how a surgical case flows

**Scheduling.** A surgeon's office requests a case (procedure, estimated duration, surgeon, equipment, implants, anesthesia type, post-op bed need). Elective cases go into the surgeon's or service's **block time**: a recurring reserved room-day (for example, orthopedics owns `OR07` every Tuesday 07:30-15:30). Unbooked block is **released** to the open pool at a fixed horizon (commonly 72 hours for most services, up to 1 to 2 weeks for low-use blocks; varies by site and is fought over at every OR committee). Non-elective cases are booked as **add-ons** with an urgency class; a common local scheme is emergent (to the OR within about 30 to 60 minutes), urgent (within a few hours), and add-on elective (same day or next day). Class names and time limits are local policy.

**Pre-admission testing (PAT).** Days to weeks before, a PAT clinic or phone screen gathers history, orders pre-op labs, ECG and imaging, and flags anesthesia risk (ASA physical status). Missing PAT work is a leading cause of day-of-surgery delays and cancellations.

**Day of surgery.** Patient checks in at surgical admitting (registration, an ADT event or an appointment arrival), moves to a pre-op bay (`PRE01`-`PRE20`): consent, site marking, IV start, anesthesia and surgeon visits, pre-op antibiotics are often ordered here. The case is "ready" when everything on the pre-op checklist is complete; a red item on the board (no consent, no H&P, missing lab, no blood available) holds the patient.

**In the OR.** Patient wheeled into the room, anesthesia induction, positioning, prep and drape, the **time-out** (Joint Commission Universal Protocol: pre-procedure verification, site marking, time-out immediately before incision; the Joint Commission reorganized and renumbered its hospital requirements from 1 January 2026, so check the current manual before quoting a standard number), incision, the procedure, closure with counts of sponges, sharps and instruments, dressing, emergence, patient out of room.

**Recovery.** The post-anesthesia care unit (PACU, `PACU01`-`PACU18`). Phase I is the intensive recovery period (airway, pain, hemodynamics) until discharge criteria are met (often a scored tool such as an Aldrete-type score); Phase II prepares ambulatory patients to go home. Inpatients go from Phase I to a floor bed or ICU. A **PACU hold** occurs when a patient is ready to leave but has no inpatient bed; when PACU fills, finished cases cannot leave their ORs, and the OR schedule backs up. That chain, from inpatient bed shortage to PACU hold to OR delay, is the main way bed capacity hits surgery (see `inpatient-flow-capacity.md`).

**Turnover.** After the patient leaves: environmental services clean, the scrub tech and circulator open the next case's instruments and supplies (picked from the **preference card**), anesthesia resets, and the next patient comes in.

**Roles.** Surgeon; anesthesiologist, often supervising certified registered nurse anesthetists (CRNAs) or residents (medical direction ratios such as 1:2 to 1:4 vary); circulating RN (documents the intraoperative record and most timestamps); scrub tech; first assistant (RN first assistant, physician assistant or resident); pre-op and PACU nurses; anesthesia tech; perfusionist (cardiac bypass); OR charge nurse or "board runner" (assigns staff, moves cases between rooms, sequences add-ons); vendor representatives (implant reps, often present for orthopedic and spine cases); sterile processing techs; schedulers; and a perioperative business manager who owns block reports.

**Schedule dynamics.** Elective volume peaks mid-week, and because elective surgical inpatients occupy beds for days, mid-week OR peaks become Thursday-Friday bed crunches. Heavy cardiac and complex days drive ICU demand. "Surgical smoothing" spreads elective admissions evenly across weekdays to flatten census. Outpatient cases move steadily to ambulatory surgery centers (KVH runs one with six ORs), leaving the hospital ORs with sicker, longer cases. Robotic programs (`OR13`-`OR14`) concentrate capital cost, so robot utilization is reported separately.

## 3. Periop timestamps, systems and messages

### Standard time points

The Association of Anesthesia Clinical Directors (AACD) procedural times glossary (first published in the 1990s, updated by Boggs and colleagues in the *Journal of Medical Systems*, 2018) is the common vocabulary. The meanings below are paraphrased, not the glossary's wording (only "procedure finish = counts complete" was cross-checked, through CDC's surgical-infection surveillance guidance, which cites the AACD). Expect each site to have bent one or two of them:

| Time point | Meaning | Who records it, where |
|---|---|---|
| Patient in room | Patient enters the operating room | Circulator, case-tracking screen in surgical module |
| Anesthesia start | Anesthesia provider begins preparing the patient for anesthesia; starts billable anesthesia time | Anesthesia provider, anesthesia record |
| Anesthesia ready / patient ready for procedure | Patient is anesthetized and positioned enough for prep to begin | Anesthesia provider or circulator; often not recorded |
| Procedure start (incision) | Incision or start of the procedure | Circulator |
| Procedure finish (closure) | Instrument and sponge counts complete and verified, dressing on, procedural activity done | Circulator |
| Patient out of room | Patient leaves the room | Circulator |
| Anesthesia end | Anesthesia provider hands over care (PACU or ICU); ends billable anesthesia time | Anesthesia provider |
| PACU in / Phase I complete / PACU out | Arrival, readiness, departure from recovery | PACU nurse |

Derived intervals (as most OR dashboards use them): **turnover time** is patient out of room to the next scheduled patient in room, same room, consecutive cases; **turnaround time** is procedure finish of one case to procedure start of the next, so it includes emergence and induction. Mixing the two is the most common definitional error in OR dashboards. Turnovers over a threshold (often 60 to 90 minutes) are usually excluded as "not a real turnover" (the room sat empty on purpose), which also flatters the average.

### Systems

- **Surgical case management / case tracking**: an EHR module (Epic OpTime, Oracle Health SurgiNet) or a standalone system. It holds the schedule, preference cards, case-tracking events, intraoperative nursing record, and supply and implant documentation.
- **Anesthesia information management system (AIMS)**: Epic Anesthesia or a standalone product; captures vitals automatically from monitors and the anesthesia machine every 15 to 60 seconds, and records drugs, events (induction, intubation, incision as seen by anesthesia), fluids and airway notes. Analysts use AIMS data for anesthesia billing (minutes), quality (hypotension, temperature, reversal), and drug reconciliation against the OR pharmacy satellite or anesthesia cabinets.
- **Status boards**: the OR board (charge-nurse view), the "family waiting" board showing de-identified case status by a tracking number, and big-screen PACU boards. All are views of the case-tracking events.
- **ADT**: the patient moves through `PERIOP` locations; at many sites each move produces an A02 transfer, at others the surgical module tracks location internally and ADT only sees admit and the final transfer to the floor.

### Messages

Scheduling travels as HL7 v2 SIU messages (chapter 10): S12 new appointment, S13 reschedule, S14 modification, S15 cancellation, S16 discontinuation, S17 deletion, S26 no-show. Block templates and block releases are not appointments: they live in the surgical module's tables and do not travel in SIU. Downstream subscribers are anesthesia, the implant and supply system, the instrument-tracking system, sometimes the bed-management system and the family board. Sample S12 for a total-knee case booked into orthopedic block (synthetic):

```
MSH|^~\&|EHR|KVMC|KVIE|KVH|20261204101522-0600||SIU^S12^SIU_S12|M88120451|P|2.5.1
SCH|SC0041877^EHR|C2612080031^ORSCHED|||||ROUTINE|Normal|150|min|^^^20261208073000-0600^20261208094500-0600||||||||||||||Booked
PID|1||40922137^^^KVH^MR||Abernathy^Ruth^L||19580914|F||||||||||70023409912
RGS|1|A
AIS|1|A|ORP1043^TOTAL KNEE ARTHROPLASTY^KVORPROC|20261208073000-0600|||150|min
AIL|1|A|PERIOP^OR07^^KVMC
AIP|1|A|E204417^Lindqvist^Marta^^^^MD|SURG^Surgeon
```

SCH-1 is the placer appointment ID, SCH-2 the filler (surgical module) case ID, SCH-6 the event reason (empty here; on an S15 it is where a cancellation reason travels, if the site sends one at all), SCH-7 the appointment reason (table 0276), SCH-8 the appointment type (table 0277), SCH-9 and SCH-10 the duration and units, SCH-11 the timing (start and end in components 4 and 5; TQ1 is preferred from 2.5 but SCH-11 is still widely sent), SCH-25 the filler status (table 0278: `Booked`, `Started`, `Complete`, `Cancelled`, `Noshow` and others). AIS carries the procedure, AIL the room, AIP each person with a role. Codes here (`ORP1043`, `KVORPROC`) are local, as most surgical procedure masters are.

Case-tracking events are rarely sent as HL7; they live in the module and reach analytics through the reporting database or a vendor event feed. An illustrative event stream (vendor formats are proprietary; this shape is invented):

```
2026-12-08T07:31:12-06:00 case=C2612080031 room=OR07 event=PATIENT_IN_ROOM user=E331870 ws=KV-OR-WS007
2026-12-08T07:36:40-06:00 case=C2612080031 room=OR07 event=ANESTHESIA_START user=E218806 src=AIMS
2026-12-08T07:58:03-06:00 case=C2612080031 room=OR07 event=TIME_OUT_COMPLETE user=E331870 ws=KV-OR-WS007
2026-12-08T08:01:00-06:00 case=C2612080031 room=OR07 event=PROCEDURE_START user=E331870 ws=KV-OR-WS007
2026-12-08T09:42:00-06:00 case=C2612080031 room=OR07 event=PROCEDURE_FINISH user=E331870 ws=KV-OR-WS007
2026-12-08T09:55:27-06:00 case=C2612080031 room=OR07 event=PATIENT_OUT_OF_ROOM user=E331870 ws=KV-OR-WS007
```

### Rebuilding the OR board from events

Nobody sends "room 7 is in surgery" as a state. To rebuild the board at any moment, replay per room and per case:

1. Start from the day's schedule (latest SIU per case ID: apply S13 reschedules, S14 room or time changes, drop S15 and S17 cancels and deletions).
2. For each case, take the latest case-tracking event before the moment of interest: none means *scheduled*; `PATIENT_IN_ROOM` means *in room*; `PROCEDURE_START` means *in surgery*; `PROCEDURE_FINISH` means *closing*; `PATIENT_OUT_OF_ROOM` means room *turning over* until the next case's `PATIENT_IN_ROOM` or a cleaning-complete event (after the room's last case, it means *terminal clean*, then *closed*).
3. PACU occupancy is PACU-in events minus PACU-out events; patients past their Phase I ready time with no PACU-out and an inpatient bed request pending are *holds*.
4. Projected end of day per room: current case's scheduled remaining minutes plus the following cases' scheduled durations and turnovers. A room projected past the staffed end time is an overtime decision the charge nurse makes around 13:00 to 14:00.

What breaks it: events corrected after the fact (a circulator edits incision from 08:12 to 08:01, and the reporting database keeps only the last value), cases moved to a different room mid-day while the event stream still carries the old room, emergency cases created at the moment the patient enters the room (no prior SIU), and test cases on `ZZTEST` patients built by analysts in production.

Note the round minutes on `PROCEDURE_START` and `PROCEDURE_FINISH`: they were typed in, not clicked live. This first case was scheduled for 07:30 and the patient entered at 07:31, so it counts as on time under any grace period; incision at 08:01 is 31 minutes after the scheduled start, which is why "on time" must say which event is measured.

## 4. Periop metrics and the arguments about them

- **First-case on-time start (FCOTS)**: share of first cases of the day where patient-in-room is at or before the scheduled start plus a grace period (0, 5 or 10 minutes, local). Some sites measure incision instead. Targets are commonly 80 to 90 percent (rule of thumb). First-case delays cascade through the day, which is why leaders watch this one.
- **Turnover time**: median, by service; commonly 25 to 35 minutes for routine cases and much longer for complex orthopedic, spine and cardiac rooms (rule of thumb).
- **Block utilization**: in-block case minutes (often including a standard turnover credit per case) divided by allocated block minutes. "Raw" counts only the block owner's cases in the block; "adjusted" adds turnover credit and sometimes credit for released time. Targets around 75 to 85 percent (rule of thumb). Disputes: whether add-ons by other surgeons count, whether cases that overrun the block end count, whether released time is excluded from the denominator.
- **Prime-time utilization**: room minutes in use during staffed hours (for example 07:30-15:30) over available room minutes, all rooms, regardless of block.
- **Case duration accuracy**: actual (in-room to out-of-room) versus scheduled duration; surgeons' estimates and history-based estimates both drift. Overruns drive overtime; underruns leave gaps.
- **Add-on rate, day-of-surgery cancellation rate** (by reason: patient, medical, facility, surgeon; facility-caused cancellations are the ones operations can fix), **PACU holds** (minutes from Phase I ready to PACU out, by reason "no bed"), **PACU length of stay**, **cases per room per day**, **staffed overtime minutes** (rooms running past the scheduled end).
- **Safety and quality**: time-out compliance (documented time-out before incision), prophylactic antibiotic given within 60 minutes before incision (120 minutes for vancomycin and fluoroquinolones; this was the old SCIP measure and is still common internal practice), perioperative normothermia, surgical site infection rates (reported to CDC's National Healthcare Safety Network, NHSN), and retained surgical items (a sentinel event).
- **Cost of OR time**: a widely cited analysis of California hospital financial filings (fiscal year 2014) put the mean cost of OR time at 36 to 37 dollars per minute (37.45 inpatient, 36.14 ambulatory), of which only about 20 to 21 dollars is direct cost (Childers and Maggard-Gibbons, JAMA Surgery 2018). The authors themselves warn that much of that cost is fixed, so saving minutes does not save dollars one for one; a 10-minute turnover gain is a business case only if the freed time is filled with cases or removes paid overtime. Finance teams who know this will challenge "minutes saved times 37 dollars" slides.

## 5. Sterile processing, supplies, implants and the OR environment

**Preference cards** list each surgeon's instruments, supplies and set-up for each procedure. They drive case picking in the supply room and they are notoriously out of date; unused opened items are waste, and missing items cause mid-case delays. **Point-of-use charge capture**: supplies and implants are scanned or documented in the intraoperative record, which feeds both billing and inventory. **Implant logs** record manufacturer, lot, serial, expiration and the Unique Device Identifier (UDI) from the barcode; they exist so a recall can find the patient. Vendor representatives often bring consigned implants, generating a bill-only purchase order afterwards; mismatches between implant log and vendor bill are a classic revenue-integrity finding.

**Sterile processing department (SPD)** workflow: soiled instruments go to **decontamination** (manual cleaning, ultrasonic, washer-disinfector), then **assembly and inspection** (tray built to a count sheet), **sterilization** (steam autoclave most; low-temperature hydrogen peroxide or ethylene oxide for heat-sensitive devices), then **sterile storage** and dispatch to the case cart. AAMI ST79 is the governing US guidance for steam sterilization. Records that matter:

- **Sterilizer cycle records**: each load has a load number, sterilizer ID, cycle type, exposure time and temperature, pass or fail, operator. Printouts or electronic records are kept as quality records.
- **Biological indicators (BIs)**: spore tests run routinely and with every load containing an implant; implant loads should be quarantined until the BI result unless an emergency is documented. Early release of implants is a tracked exception.
- **Immediate-use steam sterilization (IUSS)**, formerly "flash": sterilizing an item for immediate use without full packaging. High IUSS rates mean too few instrument sets or poor turnaround, and are a surveyor and infection-prevention concern.
- **Instrument-tracking systems** (for example Censis CensiTrac and similar products) scan trays at each station, giving per-tray timestamps, which tray went to which case (and so to which patient), and missing-instrument reports. They usually take SIU schedule feeds to know which trays each case needs.

**Endoscope reprocessing** is a separate, heavily logged chain: bedside pre-clean, leak test, manual clean, high-level disinfection in an automated endoscope reprocessor (AER) with cycle logs, drying and storage with hang-time tracking. Linking scope serial number to patient is required for any infection lookback.

**OR environment.** ASHRAE/ASHE Standard 170 (adopted through the FGI Guidelines) sets operating-room design parameters: temperature about 68 to 75 F (20 to 24 C), relative humidity 20 to 60 percent, positive pressure to adjoining spaces, and at least 20 total air changes per hour (4 of them outdoor air); these are the values in the operating-room row of the current table (170-2025). A recent addendum notes the 20 air-change figure is not firmly evidence-based and asks for a risk assessment before any operational change, so expect facilities teams to debate setbacks for unoccupied ORs. The building management system (BMS) records these per room, often every 1 to 15 minutes. A humidity excursion above 60 percent can cancel cases (risk to sterile supplies), and a pressure reversal is an infection-prevention event. See `devices-nursecall-rtls.md` for BMS data in general.

## 6. Procedural areas: cath lab, interventional radiology, endoscopy, obstetric ORs

**Cardiac catheterization lab** (`CATH1`-`CATH2`). Scheduled diagnostic caths and percutaneous coronary interventions (PCI), plus emergencies. For ST-elevation myocardial infarction (STEMI), the target is door-to-device (balloon) within 90 minutes for patients presenting directly, and first-medical-contact-to-device within 120 minutes for transfers (ACC/AHA guidance). Where each timestamp comes from: ED arrival (ADT A04 or registration time, or EMS first medical contact from the ambulance record), first ECG (ECG management system), cath lab activation (often a paging-system or call-center log, frequently hand-entered later), team arrival, patient in lab, arterial access, device time (the first device to the culprit lesion; recorded in the hemodynamic monitoring system and the cath lab documentation system). The National Cardiovascular Data Registry (NCDR) abstraction is done by hand from these sources, which is why registry times and system times disagree.

**Electrophysiology** (ablations, device implants): long cases, heavy implant logging. **Interventional radiology** (IR): scheduled through the radiology information system (RIS) and also tracked as procedural cases; stroke thrombectomy sits here at KVMC (thrombectomy-capable center), with its own door-to-groin-puncture timeline. **Endoscopy** (four rooms): high-volume short cases, where turnover and scope availability, not room count, set throughput. **Bronchoscopy** shares scope reprocessing logistics.

**Obstetric ORs** (two in `LD`): cesarean deliveries, documented in the labor and delivery module. Urgency is classed (emergent "crash" cesarean versus scheduled), and decision-to-incision time is the operational metric for emergent cases (local targets; 30 minutes is a long-standing rule of thumb).

## 7. Laboratory: organization and systems

**Sections.** The automated core lab (chemistry, immunoassay, hematology, coagulation, urinalysis) runs 24x7. Microbiology, molecular, anatomic pathology (histology, cytology) and parts of the blood bank have day-shift specialty work; some tests are sent out to reference laboratories. Point-of-care testing (POCT) is overseen by the lab but performed by nurses. **People**: medical laboratory scientists (MLS) and technicians, phlebotomists, specimen processors (accessioning and centrifuging), pathologists (anatomic pathology and medical direction), a POCT coordinator, an LIS analyst.

**Systems.**

- **Laboratory information system (LIS)**: Epic Beaker, Oracle Health PathNet, Clinisys (which absorbed Sunquest), SCC Soft Computer, MEDITECH, and others. It owns accessioning, worklists, result verification and the filler order number.
- **Instrument middleware**: between analyzers and LIS (for example Data Innovations Instrument Manager, or vendor products such as Roche cobas infinity and Abbott AlinIQ). Middleware runs **autoverification** rules (results within range, no instrument flags, delta check passed, QC in control) so most normal results release without a human. It holds the richest event log in the lab.
- **Automation lines**: track systems that decap, centrifuge, aliquot and route tubes; each tube scan is a timestamp.
- **Blood bank system**: often a separate transfusion system or an LIS module; either way it is blood establishment computer software (BECS), which the FDA regulates as a medical device, so its changes go through formal validation and it is upgraded far less often than the LIS.
- **Anatomic pathology system**: case-based, with gross, histology and sign-out steps over days.
- **POCT data manager**: collects results from docked or wireless meters (CLSI POCT1-A connectivity standard), enforces operator certification and QC lockouts, and forwards results to the EHR.
- **Specimen-collection apps** on handheld devices: positive patient ID by wristband scan, label print at the bedside, collection timestamp.

Orders flow EHR to LIS through `KVIE` (or internally if the LIS is an EHR module); results flow back the same way.

## 8. The specimen lifecycle and its timestamps

| Step | Timestamp | Where it is recorded | Notes |
|---|---|---|---|
| Order | Order time | EHR order (ORC-9 transaction time) | Priority STAT, routine, timed; "future" orders for the morning draw |
| Label print | Label time | EHR or collection app | Pre-printed labels at the nurses' station are a mislabel risk |
| Collection | Collection time | Collection app scan, or manually entered | OBR-7 and SPM-17 in results; manual entries skew earlier |
| Transport | Tube send and receive | Pneumatic tube system log, courier log | See `devices-nursecall-rtls.md` for tube systems |
| Receipt / accessioning | Received time | LIS | OBR-14 or SPM-18; the lab's clock starts here |
| Loading / analysis | Instrument timestamps | Middleware, instrument | OBX-19 date/time of analysis when sent |
| Result and verification | Verified time | LIS / middleware | Auto or manual; OBR-22 status-change time |
| Filing to EHR | Message time | Interface engine, EHR inbound log | MSH-7 and engine logs; seconds after verification if healthy |
| Clinician acknowledgment | Viewed / acknowledged | EHR audit trail | Rarely analysed, very revealing |

**Priorities and patterns.** STAT is meant for results that will change management now; in many EDs a large share of orders are STAT, which defeats the purpose. The **early-morning draw** (phlebotomy rounds around 03:00 to 06:00) loads the core lab with hundreds of inpatient specimens so results are back before physician rounds. **Add-on tests** reuse a specimen already in the lab (time-limited by analyte stability); they show up as a new order pointing at an existing accession. **Recollects** follow a rejection and restart the clock.

**Turnaround time (TAT) has three competing definitions**: order-to-result (what the ED feels), collect-to-result, and receive-to-result (what the lab controls). The pre-analytic phase (order to receipt) is frequently the largest and is owned by nursing, phlebotomy and transport, not the lab; a lab dashboard showing excellent receive-to-result can coexist with an ED complaining of slow labs. Compute each from: order time (ORC-9 on the new order, or the EHR order table), collection (OBR-7 or SPM-17), receipt (SPM-18, or OBR-14, which 2.5.1 keeps only for backward compatibility), result (OBR-22 on the first ORU with status final; OBX-19 is the analysis time, earlier than release, and the gap between them is manual review or a held autoverification). Always state which. Use the median and the 90th percentile; means are dominated by a few lost specimens.

**Pending work as a state.** "How many specimens are in the lab right now, and how old are they?" is rebuilt by replaying events per accession: received (OBR-14 or SPM-18, or the LIS receipt event) opens it; a final result (OBR-25 `F`), a rejection, or a cancel (an ORC-1 `CA` request confirmed by the LIS with `CR`, canceled as requested) closes it. Specimens collected but not received are the transport gap (a tube stuck in the pneumatic system or a bag left at the nurses' station). An open specimen past the 90th-percentile TAT for its test is a "lost or stuck" candidate; labs run exactly this as a pending list. It breaks when a panel closes some components and not others (count at the test level, not the order level), when add-ons reopen an accession, and when the LIS sends results without a separate receipt event (then receipt time only arrives with the result).

**Hour-of-day shape.** At a hospital like KVMC the core lab sees a sharp peak from the early-morning draw (receipts climbing from about 04:00, results due before about 07:00 rounds), a second, broader daytime load driven by the ED and outpatient clinics, and an ED-dominated evening. A morning-draw result that lands at 09:00 means rounds happened without it, which delays discharge decisions (see `inpatient-flow-capacity.md`).

## 9. Lab messages and instrument logs

Orders go EHR to LIS as ORM^O01 or OML^O21 (order control `NW` new, `CA` cancel; the LIS answers with its filler number). Results come back as ORU^R01. Generic anatomy is in `hl7v2-reference.md`, the order-to-result lifecycle in `hl7v2-workflows.md`. A STAT basic metabolic panel for the reference ED patient (synthetic):

```
MSH|^~\&|LAB|KVMC|KVIE|KVH|20261206153345-0600||ORU^R01^ORU_R01|L88214055|P|2.5.1
PID|1||40718265^^^KVH^MR||Halvorsen^Dana||19840317|F||||||||||70023318845
PV1|1|E|KVED^ED14^A^KVMC||||||||||||||||3104458821
ORC|RE|ORD884213655^EHR|L2612060187^LAB||CM
OBR|1|ORD884213655^EHR|L2612060187^LAB|BMP^Basic metabolic panel^L|||20261206145200-0600|||||||20261206150912-0600||E310558^Varga^Tomas^^^^MD||||||20261206153344-0600||CH|F
TQ1|1||||||||S
OBX|1|NM|2823-3^Potassium [Moles/volume] in Serum or Plasma^LN||6.9|mmol/L|3.5-5.1|HH|||F|||20261206145200-0600|KVMCLAB|||CHEM-A2|20261206153130-0600
NTE|1|L|Specimen moderately hemolyzed. Potassium may be falsely elevated.
NTE|2|L|Critical value called to and read back by RN K Osei 20261206153310 by E512204.
SPM|1|L2612060187||SER^Serum^HL70487|||||||||||||20261206145200-0600|20261206150912-0600
```

Where the values sit: ORC-2 and OBR-2 placer number, ORC-3 and OBR-3 filler (accession), OBR-7 collection time 14:52, OBR-14 received 15:09, OBR-16 ordering provider, OBR-22 result status-change time 15:33, OBR-24 section `CH`, OBR-25 order-level status `F`, TQ1-9 priority `S` (STAT), OBX-8 abnormal flag `HH` (critical high), OBX-11 observation status `F`, OBX-14 time of the observation (collection time for lab), OBX-15 producer `KVMCLAB`, OBX-18 equipment instance `CHEM-A2`, OBX-19 analysis time 15:31, SPM-17 and SPM-18 collection and receipt. Only the potassium OBX is shown; a real BMP carries one OBX per component. Patient arrived 14:31; arrival-to-result here is 63 minutes, collect-to-result 42, receive-to-result 25. Order-to-result cannot be computed from this message: the order time is on the original order (ORC-9 of the `NW` message, or the EHR order table), and ORC-9 on a result message, when filled, is the result transaction time. The analysis-to-verification gap (OBX-19 15:31:30 to OBR-22 15:33:44) is the technologist holding the result to phone it: the read-back at 15:33 comes before release here, while other labs release first and the call documentation follows in a second ORU with an appended comment. The hemolysis comment is the realistic part: a hemolyzed ED draw with a high potassium usually triggers a recollect (some labs suppress the potassium instead of reporting it), and the recollected value is often normal.

**Status values.** OBX-11: `P` preliminary, `F` final, `C` corrected (replaces a previously final result), `X` cannot be obtained, `D` delete. OBR-25: `P`, `F`, `C`, `X`, `I` (specimen in lab, no results), `R` (results stored, not verified). Corrected results are a reportable quality event at most labs; a downstream system that ignores `C` keeps showing the wrong value. Abnormal flags in OBX-8: `L`, `H`, `LL`, `HH` (critical), `A`, `AA`, `N`. Many labs mark critical values in a local way too (a comment, or a local flag), so do not rely on `HH`/`LL` alone.

**Instrument protocols.** Older analyzers talk to middleware with ASTM E1381/E1394, now CLSI LIS1-A (low-level transfer) and LIS2-A2 (records). Record types: `H` header, `P` patient, `O` order, `R` result, `C` comment, `Q` request (query), `L` terminator, plus `M` manufacturer and `S` scientific. Newer instruments use HL7-based interfaces under the IHE Laboratory Analytical Workflow (LAW) profile. An illustrative, simplified LIS2 exchange (positions vary by instrument; read the vendor's interface spec):

```
H|\^&|||CHEM-A2|||||MIDDLEWARE||P|1|20261206153130
P|1||40718265
O|1|L2612060187||^^^K|S|||||||||||||||||||F
R|1|^^^K|6.9|mmol/L|3.5 to 5.1|HH||F||||20261206153130
C|1|I|HEMOLYSIS INDEX 3|G
L|1|N
```

**Lab logs and what they reveal.** Middleware logs: every result received, rules fired, autoverified or held, QC results, delta-check failures, instrument flags (clot detected, short sample, reagent low). Instrument event logs: errors, maintenance, calibration, downtime. Automation-line logs: tube-level location timestamps (a tube "stuck" between centrifuge and analyzer is visible here before anyone notices). Interface queue logs in `KVIE`: orders in, results out, NAKs. Specimen-tracking audit trail in the LIS: who received, relabelled, rejected, re-accessioned.

**What a results-interface outage looks like.** From the lab: results verified normally, outbound queue to the EHR grows, no ACKs. From the floor: results stop appearing, nurses call the lab, the lab starts phoning critical values and printing or faxing results, and clinicians re-order "missing" tests (duplicate orders spike). After recovery, a burst of hundreds of ORU messages files with MSH-7 hours after OBR-22, and TAT computed from message time looks catastrophic while true TAT was fine. Downtime procedures are in `cybersecurity-downtime.md`.

## 10. Lab quality, blood bank, microbiology and point-of-care testing

**Quality processes that leave data.** Quality control (QC) runs at least as often as required for each test (CLIA minimum is two levels per day for most quantitative tests, unless an approved alternative plan is used), evaluated by multi-rule criteria (Westgard rules); a QC failure blocks autoverification for that analyzer and test until resolved. Calibration events reset drift. **Delta checks** compare a result with the patient's previous one and hold improbable jumps (often catching wrong-blood-in-tube errors). **Critical values** must be communicated to a responsible clinician within a time the lab defines, with read-back documented. For years this was Joint Commission National Patient Safety Goal NPSG.02.03.01; from 1 January 2026 the Joint Commission replaced the NPSG chapter with National Performance Goals, and the critical-results requirement appears to sit at NPG.01.02.01 (numbering seen only in search summaries, unverified). CAP checklists also require a documented critical-value policy. **Specimen rejection** reasons are coded in SPM-21 (HL7 table 0490, for example `RH` hemolysis, `RC` clotting, `QS` quantity not sufficient, `RM` labeling, `RI` identification problem); rejections and mislabels are tracked by collecting unit. **Blood culture contamination** drives unnecessary antibiotics and longer stays. CDC's quality tool defines the rate as blood culture sets growing a skin commensal in only one of the sets collected within 24 hours, divided by all eligible sets, computed at least monthly. The long-standing ceiling is 3 percent (usually attributed to CLSI and the American Society for Microbiology), and CDC material says 1 percent is achievable with best practices (both figures seen in CDC summaries, not on the page opened); sites define "contaminant" differently, so compare across hospitals with care. **Proficiency testing**: external samples graded by an outside program. Regulation in one paragraph: the Clinical Laboratory Improvement Amendments (CLIA) set federal requirements by test complexity; many hospital labs are inspected by the College of American Pathologists (CAP) under deemed status (others by the Joint Commission or COLA), against CAP checklists, every two years.

**Blood bank (transfusion service).** Type and screen (ABO/Rh and antibody screen; the sample is good for 3 days when the patient was transfused or pregnant in the past 3 months, and many hospitals simply apply 72 hours to everyone, which makes "type and screen expired" a common pre-op hold), crossmatch (serologic or electronic), product issue (unit number, product code in ISBT 128, issued-to, time), bedside verification (two-person check or barcode), transfusion start and end with vital signs in the eMAR or a transfusion module, product return (accepted back only if storage conditions are documented), and **massive transfusion protocol** (MTP) activation, which issues coolers of products in fixed ratios and is audited afterwards for time-to-first-cooler. Transfusion reaction workups generate a cluster of new orders on one patient. Every unit must be traceable from donor to recipient (vein-to-vein), which is why blood bank records are among the most safety-critical in the hospital. Refrigerator and freezer temperatures are continuously monitored (see `devices-nursecall-rtls.md`).

**Microbiology** results arrive in stages over days: a Gram stain (hours), "no growth to date" preliminaries, organism identification (often by MALDI-TOF mass spectrometry within a day of growth), then susceptibilities (another day or more). In HL7 this shows up as repeated ORU messages on the same order with OBR-25 `P` until final, and as **parent-child** results: the susceptibility panel is a child OBR whose OBR-26 points to the parent's organism OBX (OBX-3 and OBX-4 sub-ID) and whose OBR-29 carries the parent's placer and filler numbers. Blood culture instruments log bottle-positive times, which is the clock for "time to positivity". Notifiable results go to public health as electronic laboratory reporting (ELR), HL7 v2.5.1 ORU^R01.

**Point-of-care testing.** Glucose meters are by far the largest volume; also blood gas, coagulation (INR), urine and pregnancy tests, and some troponin and influenza/COVID tests. The data manager enforces operator lockout (uncertified user cannot test) and QC lockout. Failure modes visible in data: results stranded on undocked meters (the result time is hours before the EHR filing time), patient ID typed instead of scanned (results land on the wrong or an unknown patient and sit in an "unmatched" queue), and repeated tests to get a "better" number.

## 11. Imaging operations

The DICOM protocol, PACS logs and their security belong in `fhir-dicom-x12.md`. This section covers how the department runs and what its timestamps say.

**Department.** At KVMC: three CT scanners (`CT1` inside the ED), two MRI, six X-ray rooms plus five portables, five ultrasound rooms, two nuclear medicine cameras, one PET/CT, three mammography units, about 210,000 exams a year. Roles: radiologists (on site by day; nights often a resident, a night-hawk radiologist or a teleradiology group), technologists by modality, sonographers, radiology nurses (contrast, sedation, IR), schedulers, a PACS administrator. Demand comes in three streams with different rules: ED (immediate), inpatient (same day, competing with each other), outpatient (scheduled, revenue-driven, no-shows).

**Systems.** Radiology information system (RIS: Epic Radiant, Oracle Health RadNet, or standalone) for orders, protocols, scheduling, exam status; picture archiving and communication system (PACS) and often a vendor-neutral archive for images; dictation and reporting (for example Nuance PowerScribe, Nuance now being part of Microsoft); critical-results communication tools; radiation dose monitoring; AI triage tools (for example Aidoc, Viz.ai, RapidAI) that flag suspected strokes or bleeds and reorder the reading worklist.

**Workflow and timestamps.**

| Step | Timestamp | Source |
|---|---|---|
| Order | Order time | EHR order, ORM/OMI to RIS |
| Protocol | Protocoled by radiologist or per rule | RIS (CT and MRI mostly) |
| Schedule | Appointment | RIS, SIU for outpatients |
| Arrival / check-in | Arrived | RIS or ADT |
| Safety screening | Contrast and kidney function check, MRI safety questionnaire | RIS / EHR; adds delay for inpatients with no recent creatinine |
| Exam begin | Technologist "begin" | RIS; modality worklist query and modality performed procedure step (MPPS) "in progress" if used |
| Exam end | Technologist "end" / complete | RIS; MPPS "completed"; ORM status update |
| Images in PACS | First and last image received | PACS log, study-complete |
| On worklist | Unread | Reading worklist |
| Preliminary report | Prelim signed | Reporting system; ORU with `P` |
| Final report | Signed | ORU with `F` to EHR |
| Critical finding communicated | Time and recipient | Critical-results tool or report text |

In HL7 terms: when the RIS is separate, exam status usually returns to the EHR as an order message with ORC-1 `SC` (status changed) and ORC-5 `IP` (in process) or `CM` (completed), and the report as ORU^R01 with OBR-25 `P` (preliminary) or `F` (final), OBR-22 the report status time and OBR-32 the interpreting radiologist; an addendum arrives as a corrected result (`C`). Where the RIS is an EHR module, these steps are internal status changes visible only in the reporting database.

The **accession number** (for example `CT2600041275`) is created at order or scheduling and ties order, worklist entry, images and report together. When the worklist fails to return a scheduled exam, a technologist keys the patient at the scanner; the images arrive without a valid accession and sit in a reconciliation queue, which is one of the most common PACS administrator tasks and a classic patient-safety risk.

**Metrics.** Order-to-exam-complete and exam-complete-to-final-report, split by ED, inpatient and outpatient; unread backlog by age; scanner utilization (exams per scanner per day, or occupied minutes from first-to-last image time plus set-up over staffed minutes); outpatient no-show rate; repeat and reject rate (X-ray); dose indices against reference levels; critical-result communication time. For acute stroke, the AHA/ASA 2026 acute ischemic stroke guideline (published in *Stroke* on 26 January 2026, replacing the 2018 guideline and its 2019 update) says hospitals should complete the initial brain scan within 25 minutes of arrival; older dashboards and certification programs may still use a 20-minute door-to-imaging target, so ask which one the stroke coordinator reports. That makes `CT1`'s status a stroke-program concern: a CT outage in the ED means diverting stroke and trauma ambulances or moving unstable patients to the main department. An exam-end time keyed late by a technologist makes order-to-complete look worse and report TAT look better than reality; first- and last-image times from PACS are more trustworthy.

## 12. Pharmacy: the medication-use process and order verification

**The process.** Prescribing (order entry with clinical decision support), pharmacist verification, dispensing (from central pharmacy, a satellite, or a cabinet on the unit), administration (nurse, at the bedside, with barcode scanning), and monitoring (effect, adverse events, levels). Errors arise at every stage; classic studies found prescribing to be the commonest origin, but administration errors are the least often intercepted because nothing stands between the nurse and the patient. That is why barcode administration exists. **Closed-loop medication administration** means every step is electronic and linked: computerized order, electronic verification, barcoded dispensing, barcode administration on the eMAR, ideally with pump integration, so one order ID follows the dose all the way.

**Ordering and decision support.** Order sets, dose-range, allergy, duplicate and interaction alerts. Alert fatigue is real: published studies have long reported that clinicians override the large majority of drug alerts (rule of thumb: often well over half, and for some alert types above 90 percent). Alert override events with reasons are logged and are the raw material for alert-tuning projects. **Medication reconciliation** happens at admission, transfer and discharge. Discharge prescriptions go out electronically to retail pharmacies (NCPDP SCRIPT), including controlled substances under the Drug Enforcement Administration (DEA) electronic-prescribing rules (21 CFR Part 1311: identity proofing and two-factor signing); many states require a prescription drug monitoring program (PDMP) check before opioid prescribing, often launched from inside the EHR with the query logged.

**Pharmacist verification.** In the US most inpatient orders must be reviewed by a pharmacist before the first dose is given, except in emergencies or when a licensed independent practitioner controls the dose (OR, ED resuscitation, procedural areas). The **verification queue** is a work list; its turnaround is a core pharmacy metric. Typical internal targets are verification within 15 to 30 minutes for routine orders and within 5 to 15 for STAT and first doses (rule of thumb, local policy). Overnight, small hospitals use remote (tele-)pharmacists. A long queue shows up on the floor as nurses pulling **overrides** from the cabinet and as "late first dose" for antibiotics.

**Pharmacy operations.** Central pharmacy with carousels and robots, unit-dose packaging, the controlled-substance vault (perpetual inventory, Schedule II orders on DEA Form 222 or the electronic equivalent CSOS), and satellites (KVMC has OR and oncology satellites). **Sterile compounding** of IVs, chemotherapy and syringes happens in cleanrooms governed by USP General Chapter 797 (revised version official since 1 November 2023) and, for hazardous drugs, USP 800. Cleanroom monitoring produces continuous data: pressure differentials (positive for non-hazardous buffer rooms, negative for hazardous-drug rooms), temperature, humidity, and periodic particle counts and viable air and surface sampling. IV workflow systems photograph, barcode-check and often weigh each compounded dose; they log each step with the compounder and verifying pharmacist. **Distribution** is either cart-fill (a daily supply delivered in patient drawers) or cabinet-based (most US hospitals now stock most doses in automated dispensing cabinets on the units), with central pharmacy filling patient-specific and non-stocked items. Clinical pharmacists round with teams and run stewardship programs (antimicrobial, anticoagulation, opioid).

## 13. Automated dispensing cabinets

**Vendors.** The US market is dominated by BD Pyxis (MedStation ES and successor models) and Omnicell (XT series and successors); KVMC has 86 cabinets named `ADC-<unit>-<nn>`. A central server (vendor console) holds every transaction and feeds reports and diversion analytics.

**How it works on the floor.** A nurse authenticates (badge plus PIN or fingerprint), picks a patient (from the ADT feed), picks the medication from that patient's **profile** (the pharmacist-verified orders received from the EHR), and a drawer or lidded pocket opens. For controlled substances there is usually a **blind count** (the nurse counts what is in the pocket before taking; the cabinet compares with its expected count). **Profiled** cabinets only allow drugs on verified orders; **non-profiled** cabinets (ED, OR, procedural areas) allow any stocked drug because a provider is present. An **override** removes a drug before pharmacist verification; it is allowed only for drugs on the site's override list (emergency drugs, first doses for defined situations) and requires a reason. Override rates are a pharmacy quality metric and a diversion signal.

**Transaction types and fields.**

| Type | What happens | Notes |
|---|---|---|
| Remove (issue) | Drug taken for a patient | The main event; linked to an order if profiled |
| Return | Unused drug returned to a return bin or pocket | Controlled returns usually go to a locked return bin, not back to stock |
| Waste | Part or all of a dose discarded | Controlled waste requires a witness (second user authenticates) |
| Refill / load | Pharmacy tech restocks | Driven by par levels and the cabinet's restock report |
| Inventory / count | Scheduled or on-demand count | Generates discrepancies |
| Discrepancy | Count does not match expected | Must be resolved (usually by end of shift) with a reason and a witness |
| Cancel | Transaction cancelled after drawer opened | Frequent cancels on controlled drugs are a signal |
| Expired / outdate removal | Pharmacy removes expired stock | |

A transaction record carries timestamp, cabinet, drawer and pocket, user, witness (if any), patient and visit, order ID, medication ID and description, quantity and units, beginning and ending (expected and counted) inventory, override flag and reason, and transaction ID. Interfaces: ADT in (patient list per unit), verified orders in (from EHR pharmacy, RDE^O11), dispense and charge out (DFT^P03 charges or dispense messages; some sites charge at removal, others at administration from the eMAR), and item master updates. Transaction-type names, field names and codes are vendor-specific: the shape below is an example, not a Pyxis or Omnicell export format.

Illustrative transaction log (synthetic):

```
2026-12-07T03:24:41-06:00 station=ADC-4W-01 txn_id=88120455 type=REMOVE user=E415520 auth=FINGER patient_mrn=40655902 visit=3104498310 order=ORD884270115 med_id=HYDR1 med="HYDROmorphone 1 mg/mL 1 mL vial" qty=1 unit=EA drawer=3 pocket=C4 expected_before=12 blind_count=12 after=11 override=N
2026-12-07T05:58:10-06:00 station=ADC-4W-01 txn_id=88120931 type=WASTE user=E415520 witness=E402288 patient_mrn=40655902 visit=3104498310 order=ORD884270115 med_id=HYDR1 waste_qty=0.5 waste_unit=mg linked_txn=88120455
2026-12-07T06:40:02-06:00 station=ADC-4W-01 txn_id=88121107 type=REMOVE user=E415520 auth=FINGER patient_mrn=40655902 visit=3104498310 order=NONE med_id=ONDA4 med="ondansetron 4 mg/2 mL vial" qty=1 unit=EA override=Y override_reason="ORDER NOT YET VERIFIED"
2026-12-07T07:05:33-06:00 station=ADC-4W-01 txn_id=88121290 type=DISCREPANCY user=E388019 med_id=OXYC5 drawer=2 pocket=A1 expected=24 counted=23 status=OPEN
```

The waste at 05:58 belongs to a 0.5 mg dose given at 03:30 from a 1 mg vial: the vial was removed at 03:24 but the remaining 0.5 mg was not wasted for two and a half hours. One late waste means nothing; a pattern of them for one nurse, with the same witness, is a diversion signal (section 17).

**Reconciling one dose across three ledgers.** For each controlled-substance removal, look for (a) a verified order active at the removal time (order ledger, or `override=Y`), (b) an administration documented for the same patient and order within a window (eMAR), and (c) for any amount removed but not given, a waste or return linked to the removal. In milligrams: removed = administered + wasted + returned. A removal that balances within an hour is normal; one that balances only hours later, or never, goes on the discrepancy or diversion worklist. Doing this needs the order ID in both cabinet and eMAR records; where the cabinet only stores patient and drug, match on patient, drug and nearest administration, and expect some false links.

**Floor signals in cabinet data.** Stock-outs (a pocket empty when a nurse needs it: refill timing or par levels wrong), long queues at one cabinet at 09:00 and 21:00 med passes, high override rates on a unit (pharmacy verification is slow, or a unit habit), many returns (dispensing too early), and anesthesia workstations in the OR that behave differently (anesthesia providers pull many drugs per case with less documentation granularity).

## 14. Barcode medication administration and the eMAR

**At the bedside.** The nurse scans the patient's wristband, then each medication's barcode. The eMAR checks the "rights": right patient, drug, dose, route and time (plus documentation of reason and response in many schemes). A mismatch raises a warning (wrong patient, drug not ordered, dose exceeds order, too early). The nurse then documents the action.

**MAR actions.** Given, held (clinically, for example a blood pressure drug held for low pressure), refused by patient, not given (with reason), missed, patient unavailable (off the unit, in imaging or OR), plus partial doses, rate changes for infusions, and PRN (as needed) doses with a required reassessment (for pain medication, a pain score typically within 30 to 60 minutes after; local policy). High-alert drugs (insulin, heparin, opioid infusions, chemotherapy) may require an independent double check, documented as a second user.

**Timeliness.** Following the ISMP guidelines for timely administration of scheduled medications (2011), which CMS's revised hospital interpretive guidance of the same period lets hospitals adopt as policy: time-critical scheduled medications within 30 minutes of the scheduled time; non-time-critical medications given more often than daily (but not more often than every 4 hours) within 1 hour; daily, weekly or monthly medications within 2 hours. Each hospital lists its own time-critical drugs (antibiotic first doses, insulin with meals, Parkinson's drugs, anti-seizure drugs and others). The eMAR knows the scheduled time and the documented time, so "late dose" rates by unit and hour are a direct read of nursing workload.

**Scan compliance** is the share of administrations where both wristband and medication were scanned. Leapfrog's hospital survey standard requires both the patient and the medication to be scanned in at least 95 percent of bedside administrations on the unit types it covers (ICUs and medical and surgical units, with further areas such as labor and delivery, pre-op and PACU added in recent survey years; check the current year's fact sheet for scope), with a BCMA system linked to the eMAR and a set of decision-support checks; the scanning threshold is the part hospitals most often miss. Well-documented **workarounds** that defeat it: scanning copies of wristbands taped to the door or a clipboard, scanning a medication barcode from a cheat sheet, overriding the scan with "barcode unreadable", documenting from the workstation in batch at the end of a pass. In the data these look like: many administrations with patient scan and the documenting workstation outside the room, scan-override reasons concentrated in one user, many administrations documented within seconds of each other for different patients, and administration timestamps clustered at shift end.

Illustrative BCMA audit record (shape and event names invented; each EHR has its own):

```
2026-12-07T03:29:48-06:00 bcma event=PATIENT_SCAN user=E415520 device=KV-4W-HH0231 patient_mrn=40655902 visit=3104498310 location=4W^4117^A result=MATCH
2026-12-07T03:30:05-06:00 bcma event=MED_SCAN user=E415520 device=KV-4W-HH0231 order=ORD884270115 scan_type=NDC scan_result=MATCH med_id=HYDR1 dose_ordered=0.5mg dose_documented=0.5mg warnings=NONE
2026-12-07T03:30:15-06:00 bcma event=ADMIN_DOCUMENTED user=E415520 order=ORD884270115 action=GIVEN admin_time=2026-12-07T03:30:15-06:00 pain_score=5 reassess_due=2026-12-07T04:30:15-06:00
```

## 15. Smart infusion pumps from the pharmacy side

Pump hardware, alarms and device logs are in `devices-nursecall-rtls.md`; pharmacy owns the **drug library**. The library (dose-error-reduction software) lists each drug by care area (profile), with concentration, dosing units and limits: **soft limits** that warn and can be overridden, **hard limits** that block. Library events are logged per programming: drug selected, limit alert, override, reprogram (edit after alert), cancel. Library compliance is the share of infusions programmed using the library instead of "basic" or "no drug selected" mode; basic mode bypasses all limits, so it is the number pharmacy and nursing watch most. Libraries are updated centrally and pushed to pumps over the wireless network; pumps not yet on the new version are a common audit finding.

**EHR integration (interoperability).** With auto-programming, the nurse scans patient, medication and pump channel, and the EHR sends the verified order's parameters to the pump, removing keystroke errors. With auto-documentation, the pump sends start, stop, rate changes and volumes back to the eMAR. The relevant IHE profiles are Point-of-care Infusion Verification (PIV, order to pump) and Infusion Pump Event Communication (IPEC, pump events to EHR), now in the IHE Devices technical framework (see `devices-nursecall-rtls.md`). Adoption is still partial and many sites have integration on some pump types only. Compliance with auto-programming (share of eligible infusions actually auto-programmed) is a distinct metric from library compliance.

## 16. Pharmacy messages and sample records

HL7 v2 chapter 4A defines the pharmacy and treatment messages. The main ones a log reader meets:

| Message | Use | Key segments |
|---|---|---|
| OMP^O09 / ORM^O01 | Pharmacy order from prescriber system | ORC, RXO, RXR, RXC (compound components) |
| RDE^O11 | Encoded (pharmacist-verified) order, for example EHR to cabinets, IV workflow, pumps | ORC, RXE, RXR, RXC |
| RDS^O13 | Dispense | ORC, RXD, RXR |
| RGV^O15 | Give (scheduled administration instance) | ORC, RXG |
| RAS^O17 | Administration | ORC, RXA, RXR |

Order control in ORC-1 (`NW` new, `XO` change, `DC` discontinue, `CA` cancel, `RE` observations or results to follow) tells subscribers what happened. A cabinet's profile is only as good as its RDE feed: a discontinued order whose `DC` message fails leaves a drug available on the profile, and a stuck RDE queue turns every removal on the unit into an override.

Verified order for an inpatient PRN opioid (synthetic):

```
MSH|^~\&|EHR|KVMC|KVIE|KVH|20261207021544-0600||RDE^O11^RDE_O11|M90018330|P|2.5.1
PID|1||40655902^^^KVH^MR||Castellano^Peter||19610522|M||||||||||70023391178
PV1|1|I|4W^4117^A^KVMC||||||||||||||||3104498310
ORC|NW|ORD884270115^EHR|RX5510934^PHARM||||||20261207020812-0600|||E310772^Haddad^Leila^^^^MD
RXE|^Q4H^^20261207021500-0600|HYDR1^HYDROmorphone 1 mg/mL inj^KVFORM|0.5||mg|INJ^Injection|PRN moderate pain (4-6)|||||||E220917^Brandt^Owen^^^^RPH
RXR|IV^Intravenous^HL70162
```

ORC-2 placer order, ORC-3 pharmacy order, ORC-9 transaction time, ORC-12 ordering provider; RXE-1 timing (interval Q4H, start time), RXE-2 give code (local formulary ID), RXE-3 give amount, RXE-5 units, RXE-6 dosage form, RXE-7 administration instructions, RXE-14 verifying pharmacist; RXR-1 route. Sites sending 2.5.1 increasingly put timing in TQ1 instead of RXE-1.

Administration (synthetic):

```
MSH|^~\&|EHR|KVMC|KVIE|KVH|20261207033108-0600||RAS^O17^RAS_O17|M90022701|P|2.5.1
PID|1||40655902^^^KVH^MR||Castellano^Peter||19610522|M||||||||||70023391178
PV1|1|I|4W^4117^A^KVMC||||||||||||||||3104498310
ORC|RE|ORD884270115^EHR|RX5510934^PHARM
RXA|0|1|20261207033015-0600|20261207033015-0600|HYDR1^HYDROmorphone 1 mg/mL inj^KVFORM|0.5|mg|||E415520^Moreau^Jenna^^^^RN|4W^4117^A^KVMC|||||||||CP|A
RXR|IV^Intravenous^HL70162
```

RXA-1 give sub-ID counter (0 when not tied to an RGV give instance), RXA-2 administration sub-ID counter, RXA-3 and RXA-4 administration start and end, RXA-5 drug, RXA-6 and RXA-7 amount and units, RXA-9 administration notes (a coded field, empty here; the pain score that justified the PRN dose is a flowsheet row, sent as OBX if at all), RXA-10 administering nurse, RXA-11 location, RXA-20 completion status (`CP` complete, `RE` refused, `NA` not administered, `PA` partial), RXA-21 action (`A` add, `U` update, `D` delete). Many EHRs do not send RAS at all; administration data then comes from the EHR reporting database, typically the next day.

## 17. Controlled-substance diversion

**What it is.** Diversion is any transfer of a controlled substance from its legitimate path: for self-use (most common among clinicians) or for sale. It harms patients (pain left untreated, drugs substituted with saline, infections from tampered syringes), staff (impaired clinicians), and the hospital (DEA registration, fines, lawsuits). The best-known US harm case: a traveling cardiac catheterization technician who injected patients' fentanyl and refilled the syringes with saline infected more than 40 patients in several states with hepatitis C (32 at the New Hampshire hospital where the outbreak was traced in 2012); he had worked in at least eight states and was sentenced to 39 years in federal prison in December 2013 (US Department of Justice and DEA press releases, seen in search results; reported victim counts vary from 45 to 46). The lesson usually drawn: a traveling worker kept moving between hospitals because earlier employers' concerns were not reported onward.

**How it is done.**

- **Nurses**: removing a dose for a patient who did not need it (or was discharged or transferred), documenting "given" and keeping it; keeping the waste portion (partial doses are the classic opportunity) with a careless or complicit witness, or wasting later "when no one is looking"; substituting saline in a returned or wasted syringe; removing for patients assigned to others; using overrides; cancel-after-open on the cabinet.
- **Anesthesia providers**: high access, many drugs per case, waste often done at case end or not witnessed; anesthesia is overrepresented in diversion cases relative to headcount.
- **Pharmacy staff**: vault and refill access, theft during restocking or from returns and waste bins, altering counts, compounding manipulation.
- **Others**: technicians, respiratory therapists, environmental services (from waste containers).

**Analytics that detect it.** The strongest single approach is **peer comparison**: compare each user's controlled-substance activity with peers on the same unit, shift and role, normalized per patient or per shift, and flag statistical outliers. Signals:

| Signal | What it means | Data needed |
|---|---|---|
| Removes per patient or per shift above peers | Pulling more than colleagues for similar patients | Cabinet + staffing |
| Remove with no documented administration | Dose unaccounted for | Cabinet + eMAR |
| Remove-to-administration gap (for example over 30 to 60 minutes) | Time to tamper, or documentation lag | Cabinet + eMAR |
| Delayed waste or waste at end of shift | Waste not done at the time of use | Cabinet |
| Whole-dose waste, or waste larger than usual | Pulling and "wasting" entire doses | Cabinet |
| Same witness repeatedly | Collusion or careless witnessing | Cabinet |
| Removals for discharged, transferred or another nurse's patients | Access outside assignment | Cabinet + ADT + assignment |
| Activity outside worked hours | Badge or time-clock mismatch | Cabinet + time and attendance |
| Cancelled transactions and discrepancies | Drawer opened, nothing recorded | Cabinet |
| High override rate on controlled drugs | Bypassing pharmacist verification | Cabinet + orders |
| Pain-score mismatch | High opioid use but low documented pain, or PRN maximum every interval only on one nurse's shifts | eMAR + flowsheets |
| Choice of higher-strength product or vial when a smaller one is stocked | Maximizing waste | Cabinet |

Reconciliation of four ledgers (order, cabinet, eMAR, time clock) is the core. **Dedicated surveillance products** do this automatically, for example BD HealthSight Diversion Management (for Pyxis data) and Bluesight ControlCheck; Bluesight acquired Protenus, another diversion and privacy-analytics vendor, in 2025. Other cabinet, identity and analytics vendors (Imprivata among them) also sell diversion monitoring. Most hospitals have a **diversion prevention program** with a committee, a diversion specialist (often a pharmacist or nurse), and policies aligned with ASHP guidelines on preventing diversion of controlled substances.

**Investigation.** A flag leads to a record review (did the patient need it, was it documented, was waste witnessed), then a manager and pharmacy review, interview, often a for-cause drug test, and if confirmed, reports to the state board, the DEA and sometimes law enforcement. False positives are common: high-acuity patients, a nurse who always takes the sickest assignments, documentation lag on busy shifts. Never present an analytics flag as proof.

**Regulatory duties.** Hospitals register with the DEA. A theft or significant loss of a controlled substance must be reported to the local DEA Field Division Office in writing within one business day of discovery, and then documented on a complete DEA Form 106, filed electronically through DEA's Diversion Control Division secure network application within 45 days after discovery (21 CFR 1301.76(b) as amended by the final rule of 22 June 2023, effective 24 July 2023). "Significant" is judged on factors such as quantity, pattern and the drug's diversion risk, so a single unexplained vial may or may not qualify; the diversion committee makes that call. Minor inventory discrepancies not attributable to theft are not reported on Form 106; they are resolved and documented internally. A complete inventory of controlled substances is required at least every two years (biennial inventory, 21 CFR 1304.11). Records of receipt and dispensing must be kept and available (21 CFR Part 1304). States add their own rules, including on witnessed waste.

## 18. Data sources and logs

| Source | What it records | Message or event, key fields | Owner | Freshness |
|---|---|---|---|---|
| Surgical scheduling | Cases, blocks, resources | SIU S12-S26: SCH-1/2, SCH-11, SCH-25, AIS, AIL, AIP | Periop scheduling / EHR analysts | Real time |
| Case tracking | In room, incision, closure, out of room, PACU events | Module events (proprietary); reporting tables | Periop services | Real time on boards; reporting next day |
| AIMS | Vitals every 15 to 60 s, drugs, anesthesia events | Device-captured flowsheet; anesthesia start and end | Anesthesia department | Real time in case; reporting next day |
| Periop ADT | Moves through pre-op, OR, PACU | A02 with PV1-3 `PERIOP^...` (site variant) | Patient access / EHR | Real time |
| Instrument tracking / sterilizers | Tray scans, loads, BIs | Vendor database, cycle records | Sterile processing | Minutes |
| Implant and supply capture | UDI, lot, serial, charges | Intraop record, materials system | Periop / supply chain | At case close |
| BMS for ORs and cleanrooms | Temperature, humidity, pressure, air changes | BMS trend points | Facilities | 1 to 15 minutes |
| LIS | Accessioning, verification, rejections | ORM/OML in, ORU out: ORC-2/3, OBR-7/14/22/25, OBX-8/11, SPM-17/18/21 | Laboratory / LIS analyst | Real time |
| Middleware and instruments | Results, rules, QC, errors | ASTM/LIS2 or HL7 (LAW); middleware logs | Laboratory | Seconds |
| POCT data manager | Bedside tests, operator, QC | POCT1-A from devices, ORU to EHR | POCT coordinator | On dock or wireless: minutes to hours |
| RIS / PACS | Exam status, images, reports | ORM/OMI, ORU; PACS and DICOM logs (see `fhir-dicom-x12.md`) | Radiology / PACS admin | Real time |
| EHR pharmacy | Orders, verification queue, alerts | RDE, RAS where sent; reporting tables | Pharmacy informatics | Real time / next day |
| Dispensing cabinets | Remove, return, waste, discrepancy, override | Vendor console export, fields in section 13 | Pharmacy | Minutes (console); daily extracts common |
| eMAR / BCMA | Scans, administrations, overrides | Audit trail; RAS where sent | Nursing / pharmacy informatics | Real time; reporting next day |
| Pump server | Library use, alerts, overrides, infusions | Vendor server logs; IPEC to EHR | Pharmacy (library) / clinical engineering | Minutes, or on wireless sync |
| Time and attendance | Worked shifts | Time-clock punches | HR / staffing | Hours to daily |

## 19. Metrics and benchmarks

| Metric | Precise definition | Computed from | Typical value or benchmark | Source |
|---|---|---|---|---|
| First-case on-time start | First cases with patient-in-room at or before scheduled start plus grace / first cases | Case tracking + schedule | 80 to 90% targets | Rule of thumb |
| Turnover time | Patient out to next patient in, same room, consecutive, excluding gaps over a threshold | Case tracking | Median 25 to 35 min routine; longer complex | Rule of thumb |
| Block utilization | In-block case minutes (+ turnover credit) / allocated block minutes | Schedule + case tracking | Targets 75 to 85% | Rule of thumb |
| Day-of-surgery cancellation | Cases cancelled on the day / scheduled cases | SIU S15 time versus case date; reason from SCH-6 if sent, else module tables | Low single digits percent | Rule of thumb |
| PACU hold | Minutes from Phase I ready to PACU out when reason is no bed | PACU events + bed board | Any sustained holds are a capacity alarm | Rule of thumb |
| Antibiotic timing | Prophylactic antibiotic start within 60 min before incision (120 vancomycin, fluoroquinolones) | AIMS / eMAR + incision time | Near 100% goal | Former SCIP measure |
| OR cost per minute | Total OR cost / OR minutes | Finance | 36 to 37 USD mean, about 20 to 21 USD of it direct (California, FY2014); largely fixed | Childers and Maggard-Gibbons, JAMA Surgery 2018 (abstract figures via search summaries) |
| Door-to-device (STEMI) | ED arrival to first device | ADT + cath lab record | 90 min or less | ACC/AHA |
| Lab TAT | Order-, collect- or receive-to-verified result, median and 90th percentile, by priority and location | ORC-9 (order message), OBR-7 or SPM-17, SPM-18 or OBR-14, OBR-22 | ED STAT order-to-result about 60 min target | Rule of thumb |
| Autoverification rate | Results released without manual review / all results | Middleware | Often 70 to 90% in chemistry | Rule of thumb |
| Critical-value notification | Result verified to documented read-back | LIS call log | Within local policy (often 30 to 60 min; rule of thumb) | Joint Commission requires timely reporting (NPSG.02.03.01 until 2025; NPG chapter from 2026) |
| Specimen rejection / hemolysis rate | Rejected specimens by reason / specimens, by collecting unit | SPM-21, LIS | ED hemolysis notably higher than inpatient | Rule of thumb |
| Blood culture contamination | Sets with a skin commensal in only one of the sets drawn within 24 h / eligible sets, monthly | Micro results | Under 3% ceiling; 1% achievable | [CDC definition](https://www.cdc.gov/lab-quality/php/prevent-adult-blood-culture-contamination/primary-measure.html); 3% and 1% from CDC summaries (not opened) |
| Imaging report TAT | Exam end to final signed, by setting | RIS + reporting | ED CT often under 60 min | Rule of thumb |
| Stroke door-to-imaging | ED arrival to first brain image | ADT + PACS | Initial scan within 25 min of arrival | [AHA/ASA 2026 guideline release](https://www.eurekalert.org/news-releases/1113946) |
| Verification turnaround | Order signed to pharmacist verified | EHR pharmacy | Routine 15 to 30 min; STAT under 15 | Rule of thumb |
| Cabinet override rate | Override removes / all removes, by unit | Cabinet | Low single digits on profiled units | Rule of thumb |
| BCMA scan compliance | Administrations with patient and medication scanned / administrations | eMAR audit | 95% or more of administrations, patient and medication | Leapfrog Hospital Survey BCMA standard (fact sheet not readable when fetched; seen in search summaries) |
| Late doses | Scheduled doses documented outside the window / scheduled doses | eMAR | Local; time-critical within 30 min | ISMP |
| Pump library compliance | Infusions programmed with library / all infusions | Pump server | Often targeted above 90% | Rule of thumb |
| Discrepancy resolution time | Discrepancy opened to resolved | Cabinet | Within the shift | Rule of thumb (policy) |

## 20. Pitfalls and realism rules

- **Retrospective entry.** OR timestamps entered after the fact cluster on round minutes and on the scheduled time; a first-case "patient in room" exactly equal to the scheduled start across a whole service is documentation, not punctuality.
- **The definition decides the number.** FCOTS with a 5-minute grace measured at patient-in-room and FCOTS with no grace measured at incision can differ by tens of percentage points, because incision typically comes 20 to 40 minutes after patient-in-room (rule of thumb; longer for complex anesthesia). Turnover and turnaround are different intervals. Block utilization with and without turnover credit differs by several points.
- **Add-ons distort utilization.** Add-on cases placed in another service's released block raise prime-time utilization while the block owner's utilization looks low.
- **Cancelled, rescheduled and duplicated cases.** Replay SIU S13 and S15 properly; a case moved to another day keeps its ID at most sites, and a naive count double-counts it.
- **Lab TAT from message time is wrong after any interface backlog.** Use OBR-22 (release) or OBX-19 (analysis), not MSH-7, and say which.
- **Collection time is often keyed.** Manual collection times bunch on the hour and before the order time sometimes (collected first, ordered after, typical in ED trauma and code situations).
- **Corrected results** (`C`) replace earlier finals; counting all ORU messages double-counts results.
- **Add-on and recollect orders** create new orders for one specimen or one patient need; do not count them as new demand.
- **Test patients** (`ZZTEST`) and instrument QC "patients" exist in every lab and pharmacy feed; filter them.
- **Cabinet clocks drift** and cabinets queue transactions locally when the server is unreachable, then upload them in a burst; time gaps between cabinet and eMAR may be clock skew, not behaviour.
- **One removal, several administrations, or the reverse.** A 1 mg vial for a 0.5 mg dose, a PCA syringe for hours of infusion, a multi-dose vial: dose units rarely match one-to-one, so diversion logic must convert to mg and allow for waste.
- **Do not present diversion analytics as accusations.** Peer outliers often have the sickest patients or the most shifts; any sample dataset or demo must use invented staff and say so.
- **Anesthesia and ED behave differently.** Non-profiled cabinets and provider-administered drugs make "no order" and "no eMAR administration" normal there; compare within role and unit.
- **Pumps not integrated** mean infusion start and stop in the eMAR are nurse-typed; auto-documented sites show second-level precision.
- **Product names and modules** differ by EHR vendor; say "Epic-style" or "Oracle Health-style" when vendor behaviour matters, as `reference-hospital.md` requires.

## 21. Use-case seeds

- Is today's OR schedule going to back up into PACU? Asked by the OR charge nurse; signals: case-tracking events versus schedule, PACU occupancy, pending inpatient bed requests for post-op patients.
- Which services release block too late? Asked by the perioperative business manager; signals: block-release events and their lead time from the surgical module's block tables (not in SIU), late S15 cancellations relative to case date, block utilization.
- Are turnovers slow because of cleaning, instruments or anesthesia? Asked by the periop director; signals: patient-out, environmental services cleaning events, tray scans, patient-in.
- Why does the ED think labs are slow? Asked by the ED medical director; signal: order-to-collect versus receive-to-result split by hour.
- Which units send the most hemolyzed or mislabeled specimens? Asked by the core lab manager; signal: SPM-21 rejection codes by collecting unit and collector.
- Is a results interface stalled right now? Asked by the integration team; signal: outbound ORU rate from LIS versus inbound rate at the EHR, ACK latency.
- Which unread imaging studies are aging past target? Asked by the radiology operations director; signal: exam-end and report-status events by priority.
- Is a unit's override rate a pharmacy staffing problem? Asked by the director of pharmacy; signal: overrides by hour joined with verification queue length.
- Which nurses' controlled-substance patterns are outliers among peers? Asked by the diversion specialist; signals: cabinet, eMAR, ADT and time-clock reconciliation.
- Where is barcode scanning being worked around? Asked by the medication safety officer; signals: scan overrides by user, administrations clustered at shift end, workstation-only documentation.
- Are pumps running outside the drug library? Asked by the pharmacy informatics lead; signal: pump server library-compliance by unit and pump model.

## 22. Sources

Pages actually opened while writing or reviewing this file (December 2026):

- [HL7 v2 SCH segment (hl7.eu)](https://www.hl7.eu/refactored/segSCH.html): SCH field positions, table 0278 for SCH-25.
- [HL7 v2 RXA segment (hl7.eu)](https://www.hl7.eu/refactored/segRXA.html): RXA field positions.
- [HL7 v2 SPM segment (hl7.eu)](https://www.hl7.eu/refactored/segSPM.html): SPM-17, SPM-18, SPM-21 (table 0490).
- [Federal Register, 22 June 2023, theft or loss reporting final rule](https://www.govinfo.gov/content/pkg/FR-2023-06-22/html/2023-13085.htm): one-business-day notice unchanged; DEA Form 106 filed electronically within 45 days of discovery; effective 24 July 2023.
- [CDC, blood culture contamination rate (primary measure)](https://www.cdc.gov/lab-quality/php/prevent-adult-blood-culture-contamination/primary-measure.html): numerator, denominator, monthly calculation.
- [AHA/ASA news release on the 2026 acute ischemic stroke guideline (EurekAlert)](https://www.eurekalert.org/news-releases/1113946): initial brain scan within 25 minutes of arrival; *Stroke*, 26 January 2026.

Known only from search-result summaries (pages not opened; treat as secondary): the Joint Commission's replacement of the NPSG chapter by National Performance Goals from 1 January 2026 and the NPG.01.02.01 numbering for critical results; Childers and Maggard-Gibbons, JAMA Surgery 2018 (OR cost figures); CDC fact sheets attributing the 3 percent ceiling to CLSI and ASM and calling 1 percent achievable; US Department of Justice and DEA press releases on the 2013 Exeter Hospital hepatitis C sentencing; Boggs et al. 2018 AACD glossary update and CDC NHSN's use of the AACD procedure-finish definition; Leapfrog's BCMA standard (95 percent scanning, unit scope); ASHRAE Standard 170 operating-room parameters and addendum; Bluesight's 2025 acquisition of Protenus and BD's diversion product name. The 21 CFR 1301.76 eCFR page and the Leapfrog 2026 fact sheet were requested but could not be read.

Not checked against a source and labelled rule of thumb, paraphrase or (unverified) in the text: AACD glossary wording, ISMP timeliness windows and USP 797 date (well established, stated from memory), STEMI targets, HL7 table 0276/0277/0322 values, the ASTM/LIS2 sample layout, vendor and module names, and all values labelled rule of thumb.
