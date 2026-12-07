# HL7 v2 in motion: trigger events, state machines, lifecycles and metric recipes

> **When to read this:** you have an HL7 v2 feed (or need to fake one) and must say what happened on the floor: who arrived, where each patient is, which bed is free, how long the lab took. `hl7v2-reference.md` says what each field is; this file says what sequences of messages mean, how to rebuild hospital state from them, and how to turn them into metrics. All examples use the fictional Kestrel Valley Medical Center (`reference-hospital.md`).

## Contents
1. The 60-second mental model
2. ADT trigger events
3. Patient movement as a state machine
4. Site variants that change the logic
5. The update flood and identity events
6. Order-to-result lifecycle
7. Other message families: scheduling, documents, charges, pharmacy, devices, master files
8. Annotated message sequences
9. Metric recipes (metrics and benchmarks)
10. Volumes and rhythm
11. Data sources and logs
12. Pitfalls and realism rules
13. Use-case seeds
14. Sources

## 1. The 60-second mental model

- **A message is an event plus a snapshot.** MSH-9 says why it was sent (the trigger event); the PID, PV1 and other segments carry the sender's full current picture of the patient and visit. Nobody sends "the census". You rebuild it by replaying events per visit.
- **Three clocks.** EVN-6 is when the event happened on the floor (as a human entered it, often back-timed), EVN-2 is when it was recorded, MSH-7 is when the message was built. Use EVN-6 for metrics, falling back to EVN-2 and then MSH-7; use MSH-7 minus EVN-2 for feed lag. Many feeds leave EVN-6 empty.
- **Three identifier levels.** Person (medical record number, PID-3), account (PID-18, the billing container) and visit or encounter (PV1-19). Census, length of stay and location are per visit; merges and readmissions are per person; charges are per account. Which of PID-18 and PV1-19 is the stable key varies by site (section 4).
- **Trust the snapshot over the trigger.** A site may room a patient with a transfer (A02) or with an update (A08) whose PV1-3 has changed. Code that only moves patients on A02 silently loses the second kind.
- **Cancels rewrite history.** A11, A12 and A13 mean an earlier event should not have been sent or has been undone. Metrics computed incrementally (counters) go wrong; metrics computed from rebuilt visit intervals stay right.
- **Every site is a dialect.** The standard fixes the vocabulary; the site's build decides which events fire, on which user action, with which codes. Profile a week of messages before writing logic (section 4 gives the checklist).

## 2. ADT trigger events

ADT (admit, discharge, transfer) messages come from the registration and bed-management module of the electronic health record (EHR), owned by the patient access and ADT application analysts, and are fanned out by the integration engine (`KVIE`) to every ancillary system within seconds. Names below are the standard's (version 2.5.1, chapter 3). "Read first" lists the fields that carry the meaning. Frequency is a rule of thumb across US acute-care feeds.

| Event | Standard name | What usually happened on the floor | Read first | How common |
|---|---|---|---|---|
| A01 | Admit/visit notification | Inpatient (or observation) stay begins in the ADT module: registration, the bed planner or the unit clerk completes the admission, or the build fires it when the admit order is signed (a direct admit is registered on arrival at the unit) | PV1-2 class, PV1-3 bed, PV1-44 admit time, PV1-19 | Universal |
| A02 | Transfer a patient | Patient physically moved, or the unit clerk or bed planner recorded a move: unit to unit, bed to bed, sometimes ED waiting room to ED room | PV1-3 new location, PV1-6 prior location, EVN-6 | Universal |
| A03 | Discharge/end visit | Inpatient left the building (discharge completed in the system, not the discharge order); ED or outpatient visit ended | PV1-45 discharge time, PV1-36 disposition, PV1-3 (location just before leaving) | Universal for inpatient and ED; often missing for clinic visits |
| A04 | Register a patient | Outpatient or emergency visit registered: ED quick-registration at the front desk or on ambulance arrival, clinic check-in | PV1-2, PV1-3, PV1-44, PV2-3 reason | Universal |
| A05 | Pre-admit a patient | Scheduled surgery or admission pre-registered days ahead; nobody has arrived | PV2-8 expected admit time, PV1-2 often `P` | Common |
| A06 | Change an outpatient to an inpatient | ED or observation patient gets an inpatient admit order on the same visit | PV1-2 new class, EVN-6, PV1-3 (often unchanged: still in the ED); an optional MRG carries only MRG-3, the prior account number, if the account changed | Common where one visit spans ED and inpatient |
| A07 | Change an inpatient to an outpatient | Inpatient reclassified to observation or outpatient (utilization review decision, sometimes retroactive) | PV1-2, EVN-6 | Uncommon but important for billing class |
| A08 | Update patient information | Anything on the patient or visit changed: demographics, insurance, attending, diagnosis, chief complaint, isolation, sometimes location | Diff against the previous snapshot | Dominant: half or more of ADT volume |
| A09 | Patient departing - tracking | Patient left for somewhere that is not a change of census bed: off the unit temporarily (imaging, the OR) with the bed kept, or a move between tracked non-census locations | PV1-11 temporary location (PV1-43 the prior one); for a non-temporary tracking move PV1-3 new and PV1-6 old; PV1-42 while in transit | Rare from EHRs; tracking usually lives in transport or real-time location (RTLS) systems |
| A10 | Patient arriving - tracking | Patient arrived at the temporary or tracked location; by definition not a census move | PV1-11, or PV1-3 with PV1-6 | Rare; a few sites use it for ED arrival or rooming |
| A11 | Cancel admit/visit notification | The A01 or A04 was wrong: wrong patient registered, duplicate registration, no-show direct admit | PV1-19 to void | Common (daily) |
| A12 | Cancel transfer | The A02 was wrong or the move did not happen | PV1-3 (the location before the original transfer, where the patient is again) | Common |
| A13 | Cancel discharge/end visit | Discharge recorded in error or reversed (wrong patient, transport fell through, patient returned) | PV1-3 (location after the cancel, may differ from before), PV1-45 now empty | Common (daily at a large site) |
| A14 | Pending admit | Admission planned or bed requested | PV2-8 expected admit time or EVN-3 planned time, PV1-42 pending location (which of these a site fills varies) | Varies; bed requests more often travel as orders |
| A15 | Pending transfer | Transfer ordered, bed not yet assigned or patient not yet moved | PV1-42 pending location, EVN-3 | Varies |
| A16 | Pending discharge | Expected discharge recorded (discharge order or anticipated date) | PV2-9 expected discharge time, EVN-3 | Varies; valuable when present |
| A17 | Swap patients | Two patients exchange beds; one message carries both PID and PV1 pairs | Both PV1-3 values | Rare; most sites send two A02s |
| A20 | Bed status update | A bed (not a patient) changed status: closed, housekeeping, unoccupied | NPU-1 bed, NPU-2 status (table 0116: `C` closed, `H` housekeeping, `O` occupied, `U` unoccupied, `K` contaminated, `I` isolated) | Rare from EHRs; bed status usually stays in the bed-management or environmental services system |
| A21 / A22 | Patient goes on, returns from, a "leave of absence" | Patient leaves with the bed held (pass from behavioral health or rehabilitation); returns | EVN-6 actual leave or return time, PV2-47 expected return | Rare in acute care; common in long-term and behavioral settings |
| A23 | Delete a patient record | Visit-level record removed (registered in error) | PV1-19 | Rare; most sites use A11 |
| A25 / A26 / A27 | Cancel pending discharge, pending transfer, pending admit | The plan signalled by A16, A15 or A14 was withdrawn | PV1-19 | As common as the pending events are |
| A28 | Add person information (chapter heading: "Add person or patient information") | Person created in the master index with no visit (new patient scheduled by phone, newborn pre-registration) | PID-3; PV1-2 is `N` | Common in enterprise index feeds |
| A29 | Delete person information | Person record removed | PID-3 | Rare |
| A31 | Update person information | Person-level demographics changed outside any visit | PID diff | Common; some sites use A08 for this |
| A32 / A33 | Cancel patient arriving, departing - tracking | Undo of A10, A09 | PV1-19 | Rare |
| A18 / A30 / A34 / A35 / A36 / A39 / A46 / A48 | Older merge and change events (A18 merge patient information, A30 merge person information, A34 patient ID only, A35 account number only, A36 patient ID and account number, A39 merge person - patient ID, A46 change patient ID, A48 change alternate patient ID) | Kept for backward compatibility only from version 2.3.1 and withdrawn in 2.7 in favour of A40 to A50; still seen from legacy systems | MRG | Legacy |
| A37 / A24 | Unlink, link patient information | Two identifiers are declared to be (or no longer to be) the same person without merging records | PID-3 in each of two PID segments | Rare outside enterprise index products |
| A38 | Cancel pre-admit | Scheduled admission cancelled | PV1-19 | Common where A05 is |
| A40 | Merge patient - patient identifier list | Health information management merged a duplicate medical record | PID-3 survivor, MRG-1 retired identifier | Universal; a few to a few dozen a day |
| A41 / A42 | Merge account - patient account number; merge visit - visit number | Two accounts or two visits of the same patient combined | A41: MRG-3 retired account, PID-18 survivor. A42: MRG-5 retired visit, PV1-19 survivor | Uncommon |
| A43 | Move patient information - patient identifier list | A patient identifier, with everything filed under it, is moved from one higher-level (enterprise or person) identifier to another | PID-3, MRG-1 | Rare |
| A44 / A45 | Move account information - patient account number; move visit information - visit number | A44: an account was filed on the wrong patient and is moved to the right one (overlay or wrong-patient repair). A45: a visit is moved from the wrong account to the right one | A44: MRG-3 the account moved, MRG-1 wrong patient, PID-3 correct patient. A45: MRG-5 the visit moved, MRG-3 wrong account, PID-18 correct account | Uncommon; high consequence |
| A47 | Change patient identifier list | An identifier was corrected (typo) with no merge | PID-3 new, MRG-1 old | Uncommon |
| A49 / A50 | Change patient account number; change visit number | Account or visit renumbered | PID-18 or PV1-19 new, MRG-3 or MRG-5 old | Uncommon |
| A52 / A53 | Cancel leave of absence for a patient; cancel patient returns from a leave of absence | Undo of A21, A22 | PV1-19 | Rare |
| A54 / A55, A61 / A62 | Change attending doctor (A54) and its cancel (A55); change consulting doctor (A61) and its cancel (A62) | Provider reassignment as its own event | PV1-7, PV1-9 | Rare; most sites send A08 |
| A60 | Update allergy information | Allergy list changed | IAM segments | Varies; many sites send AL1 in an A08 instead |

Things the table hides:

- **A03 is not the discharge order.** The physician's discharge order is an order message (or an A16). The A03 fires when a nurse or unit clerk completes the discharge, usually as the patient leaves. The gap between the two is the discharge lag that capacity teams manage (`inpatient-flow-capacity.md`).
- **A04 versus A01 is about class, not importance.** ED arrivals are A04 with PV1-2 `E`. Some sites send A01 for observation stays, some A04; some send A01 for every hospital encounter. Never count admissions as "number of A01s" without filtering on PV1-2.
- **Observation has no code in the standard's patient-class table (0004, user-defined: `E` emergency, `I` inpatient, `O` outpatient, `P` preadmit, `R` recurring patient, `B` obstetrics, `C` commercial account, `N` not applicable, `U` unknown).** Sites send a local value such as `OBS` in PV1-2, or `O` with the distinction in PV1-18 patient type or PV1-10 hospital service. Find out which before computing observation hours.
- **A11 cancels both A01 and A04.** After it, the visit never happened.
- **Location semantics differ by event.** A02: PV1-3 is the new location and PV1-6 the old. A03: PV1-3 is where the patient was. A12 and A13: PV1-3 is where the patient is after the cancel. PV1-6 is reliable only on A02.
- **Tracking events are defined as non-census.** A09 and A10 exist for moves that are not a change of the official census bed. A site that rooms ED patients with A10 is using them as intended, but generic census code that ignores A09 and A10 will then never see ED rooming.
- **Public-health feeds are a subset.** The US syndromic surveillance messaging guide (CDC PHIN guide, release 2.0 of 2015, HL7 version 2.5.1) uses only A01, A03, A04 and A08, with chief complaint and diagnosis added; a hospital's syndromic feed is a filtered, re-shaped copy of its ADT feed.

## 3. Patient movement as a state machine

### 3.1 States and transitions

| State | Entered by | Left by | Counts in census? |
|---|---|---|---|
| Person only | A28 | A01, A04, A05 (a visit is created) | No |
| Pre-admitted / pending | A05, A14 | A01 or A04 (arrives), A38 or A27 (cancelled) | No |
| Active: emergency or outpatient | A04 | A03, A06 (becomes inpatient), A11 (void) | ED census, not inpatient census |
| Active: inpatient or observation | A01, A06, A13 (reopened) | A03, A07 (class change), A11 (void) | Yes |
| On leave | A21 | A22 (back), A52 (leave cancelled), A03 | Bed held; patient not in house |
| Discharged / ended | A03 | A13 (reopened) | No |
| Void | A11, A23 | (terminal) | Never, including retroactively |

Within "active", location is a sub-state: A02 changes it, A12 restores the previous one, A17 exchanges two, A09 and A10 set and clear a temporary location (PV1-11) or a tracked non-census location without releasing the bed, and at many sites an A08 changes it too. Pending events (A14, A15, A16 and their cancels A27, A26, A25) change nothing physical; store them as flags because they are the best forward-looking signal a feed offers (expected discharges today, beds about to be needed).

Special populations: **newborns** get their own medical record number and visit by A01 (PV1-4 admission type `N` at many sites) minutes after birth, linked to the mother by PID-21 (mother's identifier); a census that excludes well babies must filter on unit and class. **Recurring outpatients** (PV1-2 `R`: dialysis, infusion, therapy series) have one visit or account spanning weeks, registered once, so A04 counts understate attendances. **Clinic visits** often never receive an A03; the EHR closes them in a nightly job, so outpatient "length of stay" from ADT is meaningless.

### 3.2 Census state machine (pseudo-code)

Keep the full event log and rebuild intervals from it, so a cancel or a late message can change the past. The mutable-dictionary version below is the same logic in compact form.

```python
visits = {}      # key: (assigning authority, PV1-19)  -> Visit
seen_ids = set() # (MSH-3, MSH-4, MSH-10) already processed (drop engine resends)

def apply(m):
    if m.MSH_11 != "P" or m.PID_5.family.startswith("ZZTEST"): return  # training, debug, test patients
    msg_id = (m.MSH_3, m.MSH_4, m.MSH_10)
    if msg_id in seen_ids: return
    seen_ids.add(msg_id)
    ev  = m.MSH_9.trigger                      # "A01", "A08", ...
    t   = m.EVN_6 or m.EVN_2 or m.MSH_7        # floor time, with fallbacks
    key = (m.PV1_19.authority, m.PV1_19.id)    # PID-18 instead, if the site keys visits by account
    v   = visits.get(key)                      # None if this visit has never been seen

    if ev in ("A05", "A14"):                   # planned, not here yet
        v = visits.setdefault(key, Visit(status="PENDING")); v.expected = m.PV2_8 or m.EVN_3
    elif ev in ("A01", "A04"):                 # stay or visit begins
        v = visits.setdefault(key, Visit())
        v.status, v.start = "ACTIVE", (m.PV1_44 or t)
        set_class(v, m.PV1_2, t); move(v, m.PV1_3, t, why=ev)
    elif ev in ("A06", "A07"):                 # class change on the same visit
        v = ensure(key, m, t); set_class(v, m.PV1_2, t)
        if m.PV1_3 != v.loc: move(v, m.PV1_3, t, why=ev)
    elif ev == "A02":                          # transfer
        v = ensure(key, m, t)
        if m.PV1_6 and m.PV1_6 != v.loc: flag(v, "prior-location mismatch: missed a message?")
        move(v, m.PV1_3, t, why="A02")
    elif ev in ("A08", "A31", "A60", "A54", "A61"):
        if not m.PV1_19: return                # person-level update, no visit state
        v = ensure(key, m, t)                  # late join: first sight of an open visit
        if v.status == "ACTIVE":
            if m.PV1_2 != v.cls:  set_class(v, m.PV1_2, t)        # silent class change
            if m.PV1_3 != v.loc:  move(v, m.PV1_3, t, why="A08")  # silent transfer
    elif ev == "A03":                          # discharge / end of visit
        v = ensure(key, m, t)
        v.status, v.end, v.dispo = "DISCHARGED", (m.PV1_45 or t), m.PV1_36
        close_location(v, v.end)
    elif ev == "A13":                          # cancel discharge: reopen as if never closed
        v = ensure(key, m, t)
        v.status, v.end, v.dispo = "ACTIVE", None, None
        reopen_location(v, m.PV1_3)            # may differ from the old bed; check for a new occupant
    elif ev == "A17":                          # swap: two PID/PV1 groups in one message
        for grp in m.patient_groups: move(ensure(grp.key, grp, t), grp.PV1_3, t, why="A17")
    elif ev in ("A40", "A47"):  rekey_patient(old=m.MRG_1, new=m.PID_3)      # visits follow the survivor
    elif ev in ("A42", "A50"):  rekey_visit(old=m.MRG_5, new=m.PV1_19)
    elif ev in ("A41", "A49"):  rekey_account(old=m.MRG_3, new=m.PID_18)
    elif ev == "A44":           move_account(account=m.MRG_3, from_patient=m.MRG_1, to_patient=m.PID_3)
    elif ev == "A45":           move_visit(visit=m.MRG_5, from_account=m.MRG_3, to_account=m.PID_18)
    elif ev == "A20":           bed_status[m.NPU_1] = m.NPU_2                # bed, not patient
    elif v is None:             return         # cancel, leave, tracking or pending event for a visit never seen: nothing to undo
    elif ev in ("A11", "A23"):  v.status = "VOID"   # cancelled or deleted: the visit never happened; drop it from every count, past and present
    elif ev == "A12":           undo_last_move(v, restore_to=m.PV1_3)        # cancel transfer
    elif ev in ("A21", "A22", "A52", "A53"):   # leave of absence: bed held, patient out
        v.on_leave = ev in ("A21", "A53")
    elif ev in ("A09", "A10", "A32", "A33"):   # tracking: never a census move; take the temporary location from the snapshot
        v.temp_loc = m.PV1_11 or None          # a site that rooms ED patients with A10 puts the room in PV1-3: treat as move()
    elif ev in ("A15", "A16"):  v.pending[ev] = (m.PV1_42, m.PV2_9 or m.EVN_3)
    elif ev in ("A25", "A26", "A27", "A38"):   # cancel pending X / cancel pre-admit
        clear_pending(v, ev)

def ensure(key, m, t):             # create a visit first seen mid-stay (feed started late, or a lost A01)
    if key not in visits:
        visits[key] = Visit(status="DISCHARGED" if m.PV1_45 else "ACTIVE",
                            start=m.PV1_44 or t, cls=m.PV1_2, loc=m.PV1_3, inferred=True)
    return visits[key]

def census(unit, at):              # who is in the unit at time `at`
    return [v for v in visits.values() if v.status != "VOID" and not v.on_leave
            and any(seg.unit == unit and seg.start <= at < (seg.end or FOREVER) for seg in v.location_history)]
```

Design notes that matter in practice:

- **Order by event time, not arrival time.** Engines queue and replay; a back-timed A02 can arrive after the A03. Sort by EVN-6 with MSH-7 and MSH-10 as tie-breakers, or re-derive the visit from its whole log on every new message.
- **`move()` appends to a location history** (unit, room, bed, start, end). Unit census, transfers per hour, boarding and bed turnover all read from that history, never from the "current location" alone.
- **Bed conflicts are information.** Two active visits in one bed means a missed A03 or A02, a swap sent as two A02s (transient, seconds), a mother-baby convention, or a virtual bed (hallway, `WR`, "overflow"). Whitelist the virtual locations and alert on the rest.
- **Reconcile daily.** State machines drift. Compare against an authoritative snapshot (the EHR's midnight census report or a census query) and count the differences as a feed-health metric. Close "zombie" visits that have had no message for longer than a plausible stay for their class (rule of thumb: ED over 72 hours, clinic over 24 hours).

## 4. Site variants that change the logic

| Question | Variant A | Variant B | How to tell from a sample |
|---|---|---|---|
| How is ED rooming sent? | A02 from `KVED^WR` to `KVED^ED14^A` | A08 with changed PV1-3; or nothing, because the ED tracking board is not the ADT bed (location stays at the department) | Group ED visits by sequence of distinct PV1-3 values and the event that introduced each |
| How does an ED patient become an inpatient? | Same visit: A06 changes PV1-2 from `E` to `I`, PV1-19 unchanged (typical of single-encounter, Epic-style builds; field experience, not vendor documentation) | Two visits: A03 ends the ED visit (disposition "admitted"), A01 opens a new inpatient visit, usually on the same account (common where ED and inpatient are separate encounters or separate systems) | For patients with class `I`, check whether the same PV1-19 ever had class `E`; look for A03 and A01 pairs for one PID-3 within minutes |
| When does the A06 (or the inpatient A01) fire? | When the admit order is signed or the bed request filed: the patient shows as class `I` located in `KVED`, so boarding is visible | Only when the patient reaches the inpatient bed: the class change and the A02 arrive together and boarding is invisible in ADT; the admit decision must then come from the admit or bed-request order | Minutes between the A06 (or inpatient A01) and the A02 out of the ED, per visit: a spike at zero means the class changes only on arrival upstairs |
| What is the stable visit key? | PV1-19 per encounter, PID-18 account spans one or more encounters | PID-18 is the per-stay key and PV1-19 is empty, equal to it, or a sequence within it | Cardinality: count distinct PV1-19 per PID-18 and the reverse |
| Where is the inpatient admit time? | PV1-44 stays at ED arrival for the whole visit; the admit moment is EVN-6 of the A06 | PV1-44 is reset to the inpatient admit time | Compare PV1-44 before and after the class change |
| Observation | Local class in PV1-2 (`OBS`) | Class `O` or `E` plus PV1-18 or PV1-10 | Frequency table of PV1-2, PV1-18, PV1-10 by unit (`CDU` is the tell at KVMC) |
| Discharge disposition codes in PV1-36 | The national billing "patient status" codes (`01` home, `03` skilled nursing, `06` home health, `07` left against medical advice, `20` expired) | EHR-local codes, especially for ED outcomes such as left without being seen, which has no national code | Frequency table of PV1-36 by class |
| Pending events | A14, A15, A16 sent | Not sent; bed requests and discharge orders travel only as orders | Presence in a week of data |

Profiling checklist for a new feed (one week is enough): count messages by MSH-9 trigger; frequency tables for PV1-2, PV1-18, PV1-36 and the first component of PV1-3; share of messages with EVN-6 populated; distribution of MSH-7 minus EVN-6 (back-timing and lag); A08 share; cancel rate; how many visits change PV1-3 without an A02; how many PID-3 values have overlapping active visits; presence of `ZZTEST` or other test conventions; whether MSH-11 is ever `T` or `D`.

Account versus visit in other messages: orders and results carry PV1-19 when the sender is the EHR, but laboratory and imaging systems often echo only PID-3 and PID-18, or nothing but the order numbers. Charges (DFT) always carry the account. Join results to visits through the placer order number first, the visit number second, and patient plus time window last.

## 5. The update flood and identity events

### 5.1 Why A08 dominates

An A08 fires whenever any field in the outbound ADT snapshot changes, and at most sites on many saves that change nothing visible. Typical triggers: registration completing the full demographic and insurance interview after the ED quick-reg; insurance verification responses; attending or treatment-team change (bursts at 07:00 and 19:00 shift changes and on resident rotation days); admitting or working diagnosis; chief complaint and acuity at triage; code status, isolation or allergy updates; expected discharge date edits; bed requests; and coding or billing edits days after discharge (an A08 for a visit that ended last week is normal). Rule of thumb: A08 is 50 to 80% of ADT messages, and an inpatient stay produces tens of them.

To find the updates that matter, diff each A08 against the visit's previous snapshot on a short list of operational fields: PV1-2 class, PV1-3 location, PV1-7 attending, PV1-10 service, PV1-36 and PV1-45 (a discharge delivered as an update), PV2-3 reason, PID-3 and PID-18. An A08 with no operational diff is chatter; the chatter ratio is itself a feed-health measure (section 9). Never treat an A08 as an arrival or as proof the patient is still present: post-discharge A08s are routine.

### 5.2 Person-level versus visit-level

A28 and A31 are about the person and carry a placeholder PV1 (class `N`, not applicable); A04 and A08 are about a visit. A consumer that upserts visits on every ADT message will create phantom visits from A28 and A31 unless it checks for a real PV1-19.

### 5.3 Merges, moves and identifier changes

- **A40 merge:** two medical record numbers were the same person. PID-3 holds the surviving identifier, MRG-1 the retired one. Re-point every visit, order and result keyed on the retired number. Health information management (HIM) works the duplicate queue in business hours, so merges cluster on weekday daytime; hundreds at once means a clean-up project or a conversion.
- **A44 / A45 move:** A44 moves an account (MRG-3) that was filed on the wrong person (an overlay or wrong-patient registration) from the patient in MRG-1 to the correct patient in PID-3. A45 moves a visit (MRG-5) from the wrong account (MRG-3) to the correct one (PID-18). Downstream systems that ignore an A44 keep showing another person's results on the wrong chart, which is a patient-safety and privacy problem; interface analysts watch these closely.
- **A47, A49, A50 changes:** an identifier was renumbered; new value in PID-3, PID-18 or PV1-19, old value in MRG-1, MRG-3 or MRG-5.
- **There is no standard "unmerge".** A wrong merge is repaired by hand (new registration plus moves) or with a vendor-specific message. Derived data should therefore keep the original identifier alongside the current one.
- **Keeping derived state right:** maintain an alias table (retired identifier to survivor, with the time of the merge) and resolve through it at query time rather than rewriting history; readmission and frequent-visitor metrics computed before and after a merge will otherwise disagree.

## 6. Order-to-result lifecycle

### 6.1 Messages

| Message | Standard name | Typical use and sender |
|---|---|---|
| ORM^O01 | General order message | The workhorse in the field for laboratory, imaging and everything else, in both directions (new orders from the EHR, status updates from the department system). The standard has kept it "for backwards compatibility only" since version 2.4 and withdrew it in 2.7, steering new interfaces to the specialized messages below; it remains the most common order message in US hospitals |
| OMG^O19 / OML^O21 / OMI^O23 / OMP^O09 | General clinical order / laboratory order / imaging order / pharmacy-treatment order | Specialized replacements; OML and OMI appear in IHE laboratory and radiology profiles and newer builds |
| ORR^O02, ORG^O20, ORL^O22, ORI^O24, ORP^O10 | Application-level order acknowledgments and responses | Rare in practice; most fillers reply with a plain ACK and send status later |
| ORU^R01 | Unsolicited transmission of an observation | Results: laboratory values, radiology and pathology reports, transcriptions, vital signs, device data |
| ORU^R30 / R31 / R32 | Unsolicited point-of-care observation: no existing order (place one) / search for an order / pre-ordered | Glucose meters and blood-gas analysers through point-of-care middleware; many sites use plain R01 instead |
| OUL^R22 | Unsolicited specimen-oriented observation | Analyser and laboratory-automation traffic inside the lab; seldom reaches the EHR |

### 6.2 Order control codes in sequence (ORC-1, table 0119)

| Scenario | Placer (EHR) sends | Filler (lab, radiology, pharmacy system) sends |
|---|---|---|
| Normal order | `NW` new order | (ACK), optionally `OK` accepted or `UA` unable to accept; `SC` status changes (collected, in process, exam started); results with `RE` |
| Placer cancels before it is done | `CA` cancel request | `CR` cancelled as requested, or `UC` unable to cancel (already in process or resulted) |
| Filler cancels | | `OC` order cancelled: specimen hemolyzed, quantity not sufficient, duplicate, patient refused |
| Discontinue a running order (recurring labs, medications) | `DC` discontinue request | `DR` discontinued as requested, `UD` unable to discontinue; `OD` when the filler discontinues |
| Change | `XO` change request (many EHRs send `CA` plus a new `NW` instead) | `XR` changed as requested, `UX` unable to change; `XX` when the filler changes it unsolicited |
| Filler-originated order (reflex test, add-on, walk-in) | `NA` number assigned (the reply, if the filler asked) | `SN` send order number (the filler asks the placer for a number), or far more often simply a result whose placer number is empty |
| Hold and release | `HD` hold request, `RL` release previous hold | `HR` on hold as requested, `OR` released as requested; `OH` and `OE` when the filler holds or releases on its own |

Identifiers: the placer order number (ORC-2 and OBR-2, `ORD884207716`) is the EHR's; the filler order number (ORC-3 and OBR-3) is the department's, for the laboratory usually the accession (`L2612060842`). One accession can cover several orders drawn together; one order (a panel) yields many OBX results. Imaging accession numbers travel in OBR-3, OBR-18 or OBR-20 depending on the build: profile it.

Status fields that progress: ORC-5 order status (table 0038: `IP` in process, `SC` in process and scheduled, `A` some but not all results available, `CM` completed, `CA` cancelled, `DC` discontinued, `HD` on hold, `RP` replaced, `ER` error, order not found); OBR-25 result status of the whole report (table 0123: `O` order received, specimen not yet received; `I` specimen received, procedure incomplete; `S` scheduled, not done; `A` some but not all results; `P` preliminary; `R` stored, not yet verified; `F` final; `C` correction to a final report; `X` no results, order cancelled; `Y` no order on record; `Z` no record of this patient; newer versions add `M` corrected, not final and `N` procedure completed, results pending); OBX-11 status of each observation (table 0085: `P` preliminary, `F` final, `C` correction replacing a final result, `R` entered, not verified, `I` specimen in lab, results pending, `X` cannot be obtained, `D` delete this observation, `W` post original as wrong, for example sent for the wrong patient, `U` change to final without resending the value, `N` not asked, `O` order detail only). ORC-5 is filled unevenly: many fillers leave it empty and rely on ORC-1 and OBR-25. A panel can be `P` at OBR level while some OBX rows are already `F`. Each new ORU for the same filler number replaces the earlier picture; keep the latest per OBX-3 (plus OBX-4) and keep the history for audit.

### 6.3 The timestamps behind turnaround time

| Step on the floor | Field | Recorded by |
|---|---|---|
| Order signed | ORC-9 on the `NW` (or MSH-7) | EHR order entry |
| Specimen collected | OBR-7 observation date/time (SPM-17 in newer messages) | Nurse or phlebotomist scanning the label at the bedside; hand-entered times are rounded |
| Received in the laboratory | OBR-14 specimen received (kept for backward compatibility from 2.5 and withdrawn in 2.7 in favour of SPM-18, yet still the usual place in hospital feeds) | Laboratory information system (LIS) at accessioning |
| Result verified and released | OBR-22 results reported / status changed; OBX-19 analysis time where sent | LIS on auto-verification or technologist release |
| Result reached the chart | MSH-7 of the ORU plus engine delivery lag | Integration engine log |

Order-to-collect belongs to nursing or phlebotomy, collect-to-receive to transport (the pneumatic tube or a courier), receive-to-result to the laboratory. Reporting one "lab turnaround" number without splitting it starts arguments; the laboratory's own definition is usually receive-to-verify.

### 6.4 Discipline-specific behaviour

- **Critical values.** OBX-8 `HH` or `LL` (`AA` for non-numeric results) marks a result beyond the site's critical limits. The laboratory must phone it and document the read-back; that documentation usually appears as an NTE comment after the OBX, not as a field. Time from result to documented call is a quality measure, computable only if the comment has a parseable time.
- **Corrections.** A corrected result arrives as a new ORU with OBX-11 `C` (and OBR-25 `C`), the new value in OBX-5 and normally a comment naming the previous value. Consumers that only insert rows show both; consumers that only keep finals miss the correction. A result withdrawn because the specimen was bad (hemolyzed, mislabelled) usually arrives differently: the old value is replaced by a comment or cancelled, and the redraw is a new order under a new accession.
- **Microbiology** reports in stages over days: Gram stain within hours, "no growth at 24 hours" preliminaries, organism identification, then susceptibilities, often as child OBR groups linked to the parent by OBR-29 (parent order numbers) and OBR-26 (which points at the organism's OBX in the parent by identifier and OBX-4 sub-ID). A blood culture finalizes negative after about five days. Compute culture turnaround separately and expect many ORUs per order.
- **Imaging.** The radiology system sends ORM `SC` updates as the patient arrives, the exam begins and ends; the report follows as ORU with OBR-25 `P` (preliminary, often a resident's read), `F` (attending signed) and `C`, or a second `F`, for an addendum. Report text is in OBX-5 as text. Order-to-exam, exam-to-preliminary and exam-to-final are separate metrics (`periop-ancillary-services.md`).
- **Embedded documents.** A PDF or scanned report rides in an OBX with OBX-2 `ED` and base64 content in the fifth component of OBX-5, or as a pointer with OBX-2 `RP`. These messages are tens of kilobytes to megabytes; truncate before indexing.
- **Charges follow results.** A completed order typically triggers a DFT^P03 charge from the department system the same day or in the nightly batch (section 7).

## 7. Other message families: scheduling, documents, charges, pharmacy, devices, master files

**Scheduling (SIU, chapter 10).** Sent by the scheduling module of the EHR, the surgical scheduling system and the radiology system. S12 new appointment booking, S13 rescheduling, S14 modification, S15 cancellation, S16 discontinuation (stop a series already begun), S17 deletion (booked in error), S18 to S22 add, modify, cancel, discontinue or delete a service or resource on an appointment, S23 and S24 block and unblock time slots, S26 patient did not show up. Read SCH-1 and SCH-2 (placer and filler appointment IDs), SCH-25 filler status code (table 0278, spelled-out words: `Pending`, `Waitlist`, `Booked`, `Started`, `Complete`, `Cancelled`, `Deleted`, `Blocked`, `Overbook`, `Noshow`; capitalisation varies by sender and the field is often empty), the appointment start time (the fourth component of SCH-11 in older messages; TQ1, or the start-time fields AIS-4, AIG-8, AIL-6 and AIP-6 of the resource segments, in newer ones), and the resource segments: AIS service, AIG general resource, AIL location (the room, for example `OR07`), AIP personnel (the surgeon). Lifecycle metrics: lead time is booking to appointment start; no-show rate is S26 over appointments that reached their start time uncancelled; arrivals are confirmed by pairing with the A04 at check-in. Trap: a reschedule may be an S13 on the same appointment ID or an S15 plus a fresh S12, and same-day cancellations, which hurt operating-room utilization most, are only distinguishable by comparing the event time with the appointment start.

**Documents (MDM, chapter 9).** Sent by transcription, dictation and the EHR's notes module. T01 and T02 original document notification (T02 with content), T03 and T04 status change, T05 and T06 addendum, T07 and T08 edit, T09 and T10 replacement, T11 cancel. Even-numbered events carry the text in OBX; odd-numbered ones are notifications only. Read TXA-2 document type, TXA-12 unique document number, TXA-17 document completion status (dictated `DI`, in progress `IP`, incomplete `IN`, documented `DO`, pre-authenticated `PA`, authenticated `AU`, legally authenticated `LA`; table 0271) and the activity and authentication times. Use: time from discharge to signed discharge summary, unsigned-note backlogs, operative-note timeliness.

**Charges (DFT and BAR, chapter 6).** DFT^P03 post detail financial transaction (P11 is a newer variant) carries FT1 segments: FT1-4 transaction date (the service date), FT1-5 posting date, FT1-6 type (table 0017: `CG` charge, `CD` credit, `PY` payment, `AJ` adjustment, `CO` co-payment), FT1-7 transaction code (the charge-master item), FT1-10 quantity. BAR^P01, P05 and P06 add, update and end accounts. Department systems commonly hold charges and release them in an end-of-day or after-midnight batch, so a DFT spike at 00:00 to 03:00 is normal and "charge lag" is FT1-5 (or MSH-7 where FT1-5 is empty) minus FT1-4. A late-charge report is a revenue-cycle staple.

**Pharmacy (chapter 4; split out as chapter 4A from version 2.6).** OMP^O09 pharmacy/treatment order and RDE^O11 pharmacy/treatment encoded order (the pharmacist-verified order, sent to dispensing cabinets and downstream systems), RDS^O13 dispense, RGV^O15 give, RAS^O17 administration. The RXE, RXD, RXG and RXA segments carry drug, dose and times. Order-verification time (RDE time minus order time) and dispense-to-administration gaps are the usual metrics; see `periop-ancillary-services.md`.

**Devices and flowsheets as results.** Vital signs and monitor data usually reach the EHR as ORU^R01 in the Integrating the Healthcare Enterprise (IHE) Device Enterprise Communication style (transaction PCD-01, built on version 2.6): each parameter is an OBX with a coded identifier in OBX-3 (ISO/IEEE 11073 "MDC" nomenclature), a dotted OBX-4 (for example `1.1.1.3`) that places the metric in the device's containment tree (device, virtual device, channel, metric), units in OBX-6, the time in OBX-14 and the device's unique identifier in OBX-18 (equipment instance identifier; the profile now prefers a PRT segment borrowed from version 2.7). Many gateways instead send a simpler vendor dialect with local codes. Alarms travel in the related alert profile (Alert Communication Management, transaction PCD-04) as ORU^R40. These feeds are high-volume (one message per patient per minute is common) and are usually validated by a nurse before becoming chart data. Detail lives in `devices-nursecall-rtls.md`.

**Immunization, master files, queries, referrals.** VXU^V04 unsolicited vaccination record update goes to the state immunization registry. MFN master file notifications (M02 staff and practitioner, M05 patient location and others) synchronize dictionaries, typically at night; a location master file change explains a "new unit" that suddenly appears in PV1-3. Queries (QBP with RSP replies, older QRY) are request-and-response rather than event streams and are rare in operational feeds. Referral messages (REF^I12 and responses) exist in the standard and are rarely implemented in US hospitals.

## 8. Annotated message sequences

All data is synthetic. Segments are trimmed to the fields discussed; real messages carry far more (next of kin, insurance, diagnoses, vendor Z-segments). Result messages come from the laboratory system (`LIS`) through the same engine.

### 8.1 ED visit ending in discharge

Dana Halvorsen walks in with chest pain on Sunday 6 December 2026 (`hl7v2-reference.md` dissects the A04 of a visit like this field by field). Rooming is sent as a transfer at this site.

```
MSH|^~\&|EHR|KVMC|KVIE|KVH|20261206143207-0600||ADT^A04^ADT_A01|KV2612060004417|P|2.5.1
EVN|A04|20261206143207-0600|||E104532^OKAFOR^MAYA|20261206143112-0600
PID|1||40718265^^^KVH^MR||HALVORSEN^DANA^R||19840317|F||||||||||70023318845
PV1|1|E|KVED^WR^^KVMC|E||||||EMR|||||||||3104458821|||||||||||||||||||||||||20261206143112-0600
```

Quick registration at the front desk at 14:31 (EVN-6; the message was built 55 seconds later, MSH-7). Class `E` in PV1-2, location is the waiting-room pseudo-location in PV1-3, visit number in PV1-19, account in PID-18, arrival time in PV1-44. She now counts in the waiting room.

```
MSH|^~\&|EHR|KVMC|KVIE|KVH|20261206143948-0600||ADT^A08^ADT_A01|KV2612060004452|P|2.5.1
EVN|A08|20261206143948-0600|||E131406^VELASQUEZ^IRENE|20261206143900-0600
PID|1||40718265^^^KVH^MR||HALVORSEN^DANA^R||19840317|F||||||||||70023318845
PV1|1|E|KVED^WR^^KVMC|E||||||EMR|||||||||3104458821|||||||||||||||||||||||||20261206143112-0600
PV2|||^CHEST PAIN
```

Triage finished at 14:39 and the chief complaint was filed (PV2-3). Nothing else operational changed: same class, same location. This is the typical "meaningful A08"; a dozen more with no operational diff (insurance, address, phone) would follow in a real feed.

```
MSH|^~\&|EHR|KVMC|KVIE|KVH|20261206145821-0600||ADT^A02^ADT_A02|KV2612060004533|P|2.5.1
EVN|A02|20261206145821-0600|||E131406^VELASQUEZ^IRENE|20261206145800-0600
PID|1||40718265^^^KVH^MR||HALVORSEN^DANA^R||19840317|F||||||||||70023318845
PV1|1|E|KVED^ED14^A^KVMC|E||KVED^WR^^KVMC||||EMR|||||||||3104458821|||||||||||||||||||||||||20261206143112-0600
```

Roomed by the nurse at 14:58: PV1-3 is now room `ED14` and PV1-6 holds the waiting room she left. PV1-7 is still empty; the ED physician appears there on a later A08 when she assigns herself to the patient, which some sites use as a door-to-provider proxy. Waiting time for this patient is 14:31 to 14:58, 27 minutes. At a variant site this same fact arrives as an A08 with the new PV1-3 and an empty PV1-6.

```
MSH|^~\&|EHR|KVMC|KVIE|KVH|20261206150610-0600||ORM^O01^ORM_O01|KV2612060019864|P|2.5.1
PID|1||40718265^^^KVH^MR||HALVORSEN^DANA^R||19840317|F||||||||||70023318845
PV1|1|E|KVED^ED14^A^KVMC||||||||||||||||3104458821
ORC|NW|ORD884214655|||||^^^^^S||20261206150610-0600|||E118204^NAKASHIMA^ELLEN
OBR|1|ORD884214655||CBCD^CBC WITH DIFFERENTIAL^L||||||||||||E118204^NAKASHIMA^ELLEN
```

The physician signs a stat blood count at 15:06 (ORC-9): order control `NW` in ORC-1, placer number in ORC-2 and OBR-2, priority `S` in the sixth component of ORC-7. Door-to-first-order is 35 minutes, a usable proxy for door-to-provider when no provider-seen timestamp is fed (exclude nurse-initiated protocol orders, which precede the provider: compare ORC-10 entered by with ORC-12 ordering provider).

```
MSH|^~\&|LIS|KVMC|KVIE|KVH|20261206155240-0600||ORU^R01^ORU_R01|LB2612060031177|P|2.5.1
PID|1||40718265^^^KVH^MR||HALVORSEN^DANA^R||19840317|F||||||||||70023318845
PV1|1|E|KVED^ED14^A^KVMC||||||||||||||||3104458821
ORC|RE|ORD884214655|L2612060412
OBR|1|ORD884214655|L2612060412|CBCD^CBC WITH DIFFERENTIAL^L|||20261206151400-0600|||||||20261206152200-0600||E118204^NAKASHIMA^ELLEN||||||20261206155230-0600||HM|F
OBX|1|NM|6690-2^Leukocytes^LN||8.4|10*3/uL|4.0-11.0|N|||F|||20261206151400-0600
OBX|2|NM|718-7^Hemoglobin^LN||13.2|g/dL|12.0-15.5|N|||F|||20261206151400-0600
```

Final result at 15:52. `RE` in ORC-1; the laboratory's accession is the filler number in ORC-3 and OBR-3; collected 15:14 (OBR-7), received 15:22 (OBR-14), released 15:52 (OBR-22), report status `F` in OBR-25; each OBX has its value in OBX-5, units in OBX-6, range in OBX-7, flag in OBX-8 and status in OBX-11. Order-to-result 46 minutes, of which the laboratory's receive-to-result is 30.

```
MSH|^~\&|EHR|KVMC|KVIE|KVH|20261206172905-0600||ADT^A03^ADT_A03|KV2612060005390|P|2.5.1
EVN|A03|20261206172905-0600|||E131406^VELASQUEZ^IRENE|20261206172800-0600
PID|1||40718265^^^KVH^MR||HALVORSEN^DANA^R||19840317|F||||||||||70023318845
PV1|1|E|KVED^ED14^A^KVMC|E|||E118204^NAKASHIMA^ELLEN|||EMR|||||||||3104458821|||||||||||||||||01||||||||20261206143112-0600|20261206172800-0600
```

Discharged home at 17:28 (PV1-45 and EVN-6), disposition `01` in PV1-36; PV1-3 still shows the room she left, which is now free for cleaning. ED length of stay is 14:31 to 17:28, 177 minutes.

### 8.2 ED visit ending in admission, in both site variants

Grace Oyelaran arrives by ambulance at 09:11 and goes straight to room `ED22`; at 13:39 the hospitalist's admit order is signed; a telemetry bed on 5W is ready and she moves at 16:54.

**Variant A: one visit, class change.**

```
MSH|^~\&|EHR|KVMC|KVIE|KVH|20261206091244-0600||ADT^A04^ADT_A01|KV2612060002108|P|2.5.1
EVN|A04|20261206091244-0600|||E104532^OKAFOR^MAYA|20261206091100-0600
PID|1||40925531^^^KVH^MR||OYELARAN^GRACE^T||19510207|F||||||||||70023319216
PV1|1|E|KVED^ED22^A^KVMC|E||||||EMR|||||||||3104459107|||||||||||||||||||||||||20261206091100-0600
```

Arrival and registration: class `E`, already in a room (ambulance arrivals often never touch `WR`, so they must not be counted as zero-minute waits in a waiting-time average).

```
MSH|^~\&|EHR|KVMC|KVIE|KVH|20261206134015-0600||ADT^A06^ADT_A06|KV2612060003961|P|2.5.1
EVN|A06|20261206134015-0600|||E104532^OKAFOR^MAYA|20261206133900-0600
PID|1||40925531^^^KVH^MR||OYELARAN^GRACE^T||19510207|F||||||||||70023319216
PV1|1|I|KVED^ED22^A^KVMC|E|||E120977^ABERNATHY^SAMUEL|||MED|||||||||3104459107|||||||||||||||||||||||||20261206091100-0600
```

The admit order takes effect at 13:39 (EVN-6). PV1-2 becomes `I`, the hospitalist is attending in PV1-7, service `MED` in PV1-10, but PV1-3 is still `ED22`: she is now an inpatient boarding in the ED. The visit number is unchanged. PV1-44 still shows the 09:11 arrival at this site, so the inpatient admit time must come from EVN-6 of this message.

```
MSH|^~\&|EHR|KVMC|KVIE|KVH|20261206165532-0600||ADT^A02^ADT_A02|KV2612060005211|P|2.5.1
EVN|A02|20261206165532-0600|||E131406^VELASQUEZ^IRENE|20261206165400-0600
PID|1||40925531^^^KVH^MR||OYELARAN^GRACE^T||19510207|F||||||||||70023319216
PV1|1|I|5W^5114^A^KVMC|E||KVED^ED22^A^KVMC|E120977^ABERNATHY^SAMUEL|||MED|||||||||3104459107|||||||||||||||||||||||||20261206091100-0600
```

She leaves the ED at 16:54: PV1-3 is `5W^5114^A`, PV1-6 is the ED room. Boarding time is 13:39 to 16:54, 195 minutes; ED length of stay is 09:11 to 16:54, 463 minutes. `ED22` is free, and the 5W census rises by one.

```
MSH|^~\&|EHR|KVMC|KVIE|KVH|20261210131226-0600||ADT^A03^ADT_A03|KV2612100003377|P|2.5.1
EVN|A03|20261210131226-0600|||E109915^TREMBLAY^JOSIE|20261210131000-0600
PID|1||40925531^^^KVH^MR||OYELARAN^GRACE^T||19510207|F||||||||||70023319216
PV1|1|I|5W^5114^A^KVMC|E|||E120977^ABERNATHY^SAMUEL|||MED|||||||||3104459107|||||||||||||||||06||||||||20261206091100-0600|20261210131000-0600
```

Discharged four days later at 13:10 with home health (`06` in PV1-36). Hospital length of stay is counted from 09:11 or from 13:39 depending on the definition; say which.

**Variant B: two visits.** The same story from a site where the ED and inpatient stays are separate encounters on one account.

```
MSH|^~\&|EHR|KVMC|KVIE|KVH|20261206134015-0600||ADT^A01^ADT_A01|KV2612060003961|P|2.5.1
EVN|A01|20261206134015-0600|||E104532^OKAFOR^MAYA|20261206133900-0600
PID|1||40925531^^^KVH^MR||OYELARAN^GRACE^T||19510207|F||||||||||70023319216
PV1|1|I|KVED^ED22^A^KVMC|E|||E120977^ABERNATHY^SAMUEL|||MED|||||||||3104459388|||||||||||||||||||||||||20261206133900-0600
```

At 13:39 a new inpatient visit (`3104459388`, PV1-19) is opened on the same account (PID-18) while the patient is still in `ED22`. For the next three hours the patient has two active visits in one bed: a naive census counts her twice, and a naive ED census drops her if it filters on class `E` only.

```
MSH|^~\&|EHR|KVMC|KVIE|KVH|20261206165510-0600||ADT^A03^ADT_A03|KV2612060005209|P|2.5.1
EVN|A03|20261206165510-0600|||E131406^VELASQUEZ^IRENE|20261206165400-0600
PID|1||40925531^^^KVH^MR||OYELARAN^GRACE^T||19510207|F||||||||||70023319216
PV1|1|E|KVED^ED22^A^KVMC|E|||E118204^NAKASHIMA^ELLEN|||EMR|||||||||3104459107|||||||||||||||||09||||||||20261206091100-0600|20261206165400-0600
```

The ED visit (`3104459107`) ends at 16:54 when she leaves the department, with disposition `09` in PV1-36 (in the billing code set, admitted as an inpatient to this hospital; many EHRs send a local "admitted" code instead). This A03 is not a discharge from the hospital; counting it as one inflates discharges and, worse, makes the inpatient stay look like a readmission.

```
MSH|^~\&|EHR|KVMC|KVIE|KVH|20261206165532-0600||ADT^A02^ADT_A02|KV2612060005211|P|2.5.1
EVN|A02|20261206165532-0600|||E131406^VELASQUEZ^IRENE|20261206165400-0600
PID|1||40925531^^^KVH^MR||OYELARAN^GRACE^T||19510207|F||||||||||70023319216
PV1|1|I|5W^5114^A^KVMC|E||KVED^ED22^A^KVMC|E120977^ABERNATHY^SAMUEL|||MED|||||||||3104459388|||||||||||||||||||||||||20261206133900-0600
```

The inpatient visit transfers to 5W. Boarding is A01 time to this A02 (or to the ED A03), the same 195 minutes. To report ED-to-discharge as one episode at a variant B site, link the two visits by account number, or by same patient with the A01 falling inside the ED visit.

### 8.3 A discharge cancelled and redone

Harold Lindqvist, on unit 4W since 2 December, is discharged in the system before his ride to the skilled nursing facility is confirmed.

```
MSH|^~\&|EHR|KVMC|KVIE|KVH|20261206114210-0600||ADT^A03^ADT_A03|KV2612060003102|P|2.5.1
EVN|A03|20261206114210-0600|||E109915^TREMBLAY^JOSIE|20261206114100-0600
PID|1||40533872^^^KVH^MR||LINDQVIST^HAROLD^J||19440618|M||||||||||70023290417
PV1|1|I|4W^4117^A^KVMC||||E120977^ABERNATHY^SAMUEL|||MED|||||||||3104431650|||||||||||||||||01||||||||20261202201500-0600|20261206114100-0600
```

At 11:41 the unit clerk records discharge to home. Bed `4117` shows as vacated; environmental services may be dispatched and the bed planner may assign the bed.

```
MSH|^~\&|EHR|KVMC|KVIE|KVH|20261206115805-0600||ADT^A13^ADT_A01|KV2612060003188|P|2.5.1
EVN|A13|20261206115805-0600|||E109915^TREMBLAY^JOSIE|20261206115700-0600
PID|1||40533872^^^KVH^MR||LINDQVIST^HAROLD^J||19440618|M||||||||||70023290417
PV1|1|I|4W^4117^A^KVMC||||E120977^ABERNATHY^SAMUEL|||MED|||||||||3104431650|||||||||||||||||||||||||20261202201500-0600
```

Sixteen minutes later the discharge is cancelled: the visit is active again in the same bed (PV1-3), and PV1-36 and PV1-45 are empty. If the bed was assigned to someone else in the gap, the feed now shows two patients in one bed and the bed planner has a problem to unwind. Any "discharge before noon" counter already incremented is wrong.

```
MSH|^~\&|EHR|KVMC|KVIE|KVH|20261206152044-0600||ADT^A03^ADT_A03|KV2612060004702|P|2.5.1
EVN|A03|20261206152044-0600|||E109915^TREMBLAY^JOSIE|20261206151800-0600
PID|1||40533872^^^KVH^MR||LINDQVIST^HAROLD^J||19440618|M||||||||||70023290417
PV1|1|I|4W^4117^A^KVMC||||E120977^ABERNATHY^SAMUEL|||MED|||||||||3104431650|||||||||||||||||03||||||||20261202201500-0600|20261206151800-0600
```

The real discharge at 15:18, to a skilled nursing facility (`03`). Length of stay ends here. Rule: the discharge that counts is the last A03 not followed by an A13; a state machine that rebuilds from the log gets this right automatically.

### 8.4 Laboratory order with preliminary, critical final and corrected results

Grace Oyelaran's basic metabolic panel in the ED (variant A visit).

```
MSH|^~\&|EHR|KVMC|KVIE|KVH|20261206093102-0600||ORM^O01^ORM_O01|KV2612060011420|P|2.5.1
PID|1||40925531^^^KVH^MR||OYELARAN^GRACE^T||19510207|F||||||||||70023319216
PV1|1|E|KVED^ED22^A^KVMC||||||||||||||||3104459107
ORC|NW|ORD884207716|||||^^^^^S||20261206093102-0600|||E118204^NAKASHIMA^ELLEN
OBR|1|ORD884207716||BMP^BASIC METABOLIC PANEL^L||||||||||||E118204^NAKASHIMA^ELLEN
```

New stat order at 09:31 with placer number `ORD884207716`.

```
MSH|^~\&|LIS|KVMC|KVIE|KVH|20261206100447-0600||ORU^R01^ORU_R01|LB2612060018806|P|2.5.1
PID|1||40925531^^^KVH^MR||OYELARAN^GRACE^T||19510207|F||||||||||70023319216
PV1|1|E|KVED^ED22^A^KVMC||||||||||||||||3104459107
ORC|RE|ORD884207716|L2612060842
OBR|1|ORD884207716|L2612060842|BMP^BASIC METABOLIC PANEL^L|||20261206093800-0600|||||||20261206094900-0600||E118204^NAKASHIMA^ELLEN||||||20261206100440-0600||CH|P
OBX|1|NM|2823-3^Potassium^LN||6.8|mmol/L|3.5-5.1|HH|||P|||20261206093800-0600
OBX|2|NM|2160-0^Creatinine^LN||1.9|mg/dL|0.6-1.1|H|||F|||20261206093800-0600
```

At 10:04 the laboratory releases a preliminary report (OBR-25 `P`) under accession `L2612060842`: creatinine is already final (OBX-11 `F`), potassium is `P` with flag `HH` in OBX-8 while the technologist repeats it. Mixed statuses inside one panel are normal.

```
MSH|^~\&|LIS|KVMC|KVIE|KVH|20261206101322-0600||ORU^R01^ORU_R01|LB2612060019034|P|2.5.1
PID|1||40925531^^^KVH^MR||OYELARAN^GRACE^T||19510207|F||||||||||70023319216
PV1|1|E|KVED^ED22^A^KVMC||||||||||||||||3104459107
ORC|RE|ORD884207716|L2612060842
OBR|1|ORD884207716|L2612060842|BMP^BASIC METABOLIC PANEL^L|||20261206093800-0600|||||||20261206094900-0600||E118204^NAKASHIMA^ELLEN||||||20261206101315-0600||CH|F
OBX|1|NM|2823-3^Potassium^LN||6.8|mmol/L|3.5-5.1|HH|||F|||20261206093800-0600
NTE|1|L|CRITICAL RESULT CALLED TO AND READ BACK BY I VELASQUEZ RN (E131406) 12/06/2026 10:11
OBX|2|NM|2160-0^Creatinine^LN||1.9|mg/dL|0.6-1.1|H|||F|||20261206093800-0600
```

At 10:13 the panel is final and the potassium stays critical. The NTE after the OBX documents the phone call and read-back at 10:11; that free-text line is the only evidence of critical-value notification in most feeds. Order-to-final is 42 minutes; received-to-final is 24.

```
MSH|^~\&|LIS|KVMC|KVIE|KVH|20261206112609-0600||ORU^R01^ORU_R01|LB2612060023551|P|2.5.1
PID|1||40925531^^^KVH^MR||OYELARAN^GRACE^T||19510207|F||||||||||70023319216
PV1|1|E|KVED^ED22^A^KVMC||||||||||||||||3104459107
ORC|RE|ORD884207716|L2612060842
OBR|1|ORD884207716|L2612060842|BMP^BASIC METABOLIC PANEL^L|||20261206093800-0600|||||||20261206094900-0600||E118204^NAKASHIMA^ELLEN||||||20261206112600-0600||CH|C
OBX|1|NM|2823-3^Potassium^LN||5.6|mmol/L|3.5-5.1|H|||C|||20261206093800-0600
NTE|1|L|CORRECTED RESULT. PREVIOUSLY REPORTED AS 6.8 mmol/L ON 12/06/2026 10:13. SPECIMEN RE-ANALYZED.
OBX|2|NM|2160-0^Creatinine^LN||1.9|mg/dL|0.6-1.1|H|||F|||20261206093800-0600
```

At 11:26 a corrected report: OBR-25 `C`, potassium OBX-11 `C`, new value 5.6 flagged `H`, comment naming the earlier value. The same placer and filler numbers tie it to the earlier messages. A dashboard of "critical results today" must drop this one after the correction; an audit of critical-call compliance must keep it.

### 8.5 Other sequences in one line each

- **Patient merge:** ADT^A40 with PID-3 `40718265^^^KVH^MR` (survivor) and MRG-1 `40960412^^^KVH^MR` (retired); everything keyed on the retired number is re-pointed, and later messages never use it again.
- **Surgical appointment:** SIU^S12 books a case in `OR07` for 10 December (SCH and AIL segments), SIU^S13 moves it to 11 December, SIU^S15 cancels it on 10 December at 16:00: a cancellation inside 24 hours, the kind that leaves an unfilled block.
- **Rejected message:** the receiver answers with an ACK whose MSA-1 is `AE` (error, may be resent after a fix) or `AR` (reject), MSA-2 echoing the original MSH-10 and an ERR segment naming the segment and field at fault; on the floor this means a stopped or skipping interface queue until an analyst acts (`hl7v2-reference.md`, `health-it-landscape.md`).
- **Transfer cancelled:** A02 to the wrong bed, then A12 with PV1-3 showing the original bed, then the correct A02; unit transfer counts must net the first pair out.
- **Pre-admit to admit:** A05 a week before surgery (class `P`, PV2-8 expected date), then A01 on the day with the same visit number at most sites, or A38 if the case is cancelled.

## 9. Metric recipes (metrics and benchmarks)

Build every metric from rebuilt visit intervals and location histories (section 3), exclude void visits and test patients, and state the clock used. "KVMC baseline" values are the fictional hospital's design parameters, chosen inside normal ranges; they are not benchmarks. For published targets see the owning file named in each row.

| Metric | Precise definition | Computed from | Traps | Typical value |
|---|---|---|---|---|
| ED arrivals per hour | Count of ED visits by hour of arrival | A04 with PV1-2 `E`; time is PV1-44 or EVN-6 | A11 voids; variant sites that open ED visits with A01; registration lags arrival by minutes for ambulance patients | KVMC baseline about 214 a day, peaking late morning to evening |
| ED census by status | Active ED visits split into waiting, roomed, boarding | Location history plus class or admit-order time | Variant B double visits; hallway and `RP` pseudo-locations | See `ed-patient-flow.md` |
| Waiting-room count | Active class `E` visits whose current location is `WR` (or which have no room yet) | A04, then first A02 or A08 that sets a room; A03 for those who leave unseen | Ambulance arrivals never enter `WR`; rooming not fed at some sites; patients who walk out stay "waiting" until someone discharges them | Full treatment in `ed-patient-flow.md` |
| Boarding (count and hours) | Admitted patients still located in the ED; time from admit decision to ED departure | Variant A: A06 EVN-6 to A02 out of `KVED`. Variant B: A01 to A02 or ED A03 | Admit decision may only exist as a bed-request order; PV1-44 semantics | KVMC baseline median about 148 minutes |
| Unit census, midnight census | Visits located in the unit at time T; at 23:59 for the official daily count | Location history | Leave of absence; newborns; observation patients counted or not by policy; reconcile to the EHR's own midnight report | KVMC average daily census about 357 |
| Bed turnover | Admissions (or discharges) per staffed bed per period; also bed-empty interval between occupants | Location history per bed | ADT shows vacated and reoccupied, not "clean"; cleaning status needs the bed-management feed | See `inpatient-flow-capacity.md` |
| Length of stay | Discharge time minus admit time per stay | PV1-44 or A01/A06 time to last valid A03 PV1-45 | Cancelled discharges; ED time included or not; average is skewed, report median as well | KVMC baseline about 5.0 days average |
| Transfers per hour | Completed moves between units | A02 where unit component of PV1-3 differs from PV1-6, net of A12 | Bed-to-bed moves within a unit; A08-borne moves | Rule of thumb: afternoon and evening peak |
| Discharges before noon | Share of inpatient discharges with PV1-45 before 12:00 local | Last valid A03 | Back-timed entries; time zone and daylight-saving handling; deaths and transfers in or out of the denominator | Rule of thumb: often 10 to 25%; targets vary and are debated |
| Observation hours | Time in observation status per stay | Class history (local observation code) from A01/A04/A06/A07/A08 | Class encoded in PV1-18; retroactive class changes; billing counts from the order, not the bed | Site policy usually targets under 24 to 48 hours |
| 30-day readmissions | Inpatient discharge followed by a new inpatient admission of the same person within 30 days | A03 and A01/A06 joined on PID-3 through the merge alias table | Variant B pairs; transfers between facilities; planned readmissions; other hospitals are invisible; not the official risk-adjusted measure | Operational screen only |
| Left without being seen | ED visits ended before a provider evaluation | A03 with the site's local disposition code in PV1-36 | No national code; some sites file these as "eloped" or discharge them hours later in a clean-up | KVMC baseline 2.8% |
| Order-to-result turnaround | Segments from ORC-9 to OBR-7, OBR-14 and OBR-22 | `NW` order joined to first final ORU on placer number | Preliminary versus final; corrected results; add-ons and reflex tests with no placer order; hand-entered collect times | Rule of thumb: stat chemistry receive-to-result under an hour |
| No-show rate | S26 (or status noshow) over appointments reaching start time uncancelled | SIU S12 to S26 on appointment ID | Reschedules as cancel plus new; no-shows filed days later | Rule of thumb: 5 to 30% by clinic type |
| Feed lag | MSH-7 minus EVN-2 (sender delay); index time minus MSH-7 (pipeline delay) | Every message | Clock skew between systems; back-timed events are not lag | Seconds when healthy |
| Update chatter ratio | A08 with no operational diff over all ADT | Section 5.1 diff | A change in ratio after an EHR upgrade is a build change, not a floor change | Rule of thumb: 40 to 70% |
| Cancel rate | A11 + A12 + A13 over A01/A04 + A02 + A03 | Counts by trigger | Spikes by user or desk point to training or workflow problems | Rule of thumb: low single digits percent |
| Duplicate rate and silence | Repeated MSH-10; minutes since the last message per interface against its hour-of-week norm | Every message | Night-time silence is normal for clinics, never for the ED or the laboratory | Alert on deviation, not on a fixed threshold |

## 10. Volumes and rhythm

All figures here are rules of thumb for sizing and anomaly-spotting; every site differs, and counts double when the engine logs both inbound and outbound copies.

- **Scale.** Kestrel Valley Health moves about 3.2 million v2 messages a day system-wide across about 410 interfaces. Results are the largest family (commonly a third to a half of volume once device and laboratory traffic is included), then orders, ADT, pharmacy, charges, scheduling and documents.
- **Per patient.** An ED visit produces roughly 10 to 30 ADT messages, an inpatient stay several dozen to over a hundred, mostly A08; each laboratory order produces one order message, a few status messages and one to several result messages.
- **Sizes.** ADT 1 to 3 kilobytes; laboratory ORU 1 to 5; text reports 2 to 20; anything with an embedded PDF tens of kilobytes to megabytes.
- **Daily rhythm.** Laboratory results surge from about 05:00 to 08:00 after the early-morning inpatient draw. ED registrations climb from mid-morning and stay high into the evening. Discharge A03s cluster from late morning to about 18:00, and the A02s that refill those beds follow in the afternoon and evening. A08s burst at the 07:00 and 19:00 shift changes. Scheduling traffic follows office hours. Charge batches and master-file updates run after midnight. Weekends carry fewer elective events and nearly the same ED traffic.
- **What an anomaly looks like.** Silence on one interface with normal traffic on others is an interface or downstream system problem; silence on all of them is the engine, the network or an EHR downtime, usually followed by a catch-up burst whose MSH-7 values are current while EVN-6 values are hours old (`cybersecurity-downtime.md`). A flood of A08s for old visits is a batch job or conversion. Hundreds of A40s are a master-index clean-up.

## 11. Data sources and logs

| Source | What it records | Message or event and key fields | Owner | Freshness |
|---|---|---|---|---|
| EHR registration and ADT | Arrivals, class, location, discharge, identity | ADT A01 to A60; PID-3, PID-18, PV1-2, PV1-3, PV1-6, PV1-19, PV1-36, PV1-44, PV1-45, EVN-6, MRG | Patient access; ADT application analysts | Seconds after the user saves; the user may save late |
| EHR order entry | Orders and their changes | ORM or OMx; ORC-1, ORC-2, ORC-9, OBR-4 | Clinical application analysts | Seconds |
| Laboratory information system | Specimen status and results | ORM `SC`, ORU^R01; OBR-3, OBR-7, OBR-14, OBR-22, OBR-25, OBX | Laboratory informatics | Seconds after verification |
| Radiology information system | Exam status and reports | ORM `SC`, ORU^R01; accession, OBR-25 | Imaging informatics | Seconds for status; reports minutes to hours after the exam |
| Pharmacy system and dispensing cabinets | Verification, dispense, administration | RDE, RDS, RAS | Pharmacy informatics | Seconds |
| Scheduling systems | Bookings, changes, no-shows | SIU S12 to S26; SCH, AIL, AIP | Access and perioperative analysts | Seconds; no-shows often filed later |
| Transcription and notes | Document lifecycle | MDM T01 to T11; TXA-12, TXA-17 | Health information management | Minutes to days |
| Department charge capture | Charges | DFT^P03; FT1-4, FT1-7 | Revenue cycle | Nightly batch is common |
| Device integration gateway | Vital signs, device data | ORU^R01 (PCD-01 style); OBX-3, OBX-4, OBX-18 | Clinical engineering with nursing informatics | Seconds to a minute |
| Integration engine (`KVIE`) | Every message, acknowledgment, queue depth and error | Engine message log keyed by MSH-10; ACK MSA-1 | Integration team | Real time; the best single tap for all of the above |

## 12. Pitfalls and realism rules

1. **Do not count triggers; count visits.** "Admissions = A01 count" is wrong wherever A06 conversions, A11 cancels, observation A01s or variant B pairs exist.
2. **An A08 is not presence.** Late A08s arrive for discharged visits; do not reopen a visit on one unless PV1-45 has been cleared and the site is known to cancel discharges that way.
3. **Use event time, and say so.** Back-timing of 5 to 60 minutes is ordinary for discharges and transfers because staff chart after the patient moves. Dashboards on MSH-7 look late; dashboards on EVN-6 change retroactively.
4. **PV1-3 formats drift.** The same bed can appear as `4W^4117^A`, `4W^4117^A^KVMC` or with a description in later components; normalize on the first three components plus facility.
5. **Pseudo-locations are not beds.** `WR`, `RP`, hallway spaces, "discharge lounge", "OR holding" and virtual overflow units hold many patients at once and must be excluded from bed-conflict checks and bed-occupancy denominators.
6. **Midnight and daylight saving.** Timestamps often lack an offset in real feeds (the KVMC examples include one); the autumn clock change yields a repeated hour and negative durations.
7. **Test and training traffic.** Filter MSH-11 other than `P`, and the site's test-patient convention (`ZZTEST` surname at KVMC), before any count. Go-lives and upgrades send bursts of test patients through production.
8. **Deaths, transfers out and "discharged to self" are all A03.** Only PV1-36 separates them, and its code set is site-defined.
9. **One patient, several concurrent visits is normal:** an inpatient with a recurring therapy account, a pre-admit for next week, a laboratory-only outreach visit. Census logic must be per visit and filter on class and location.
10. **Results replace, they do not append.** Latest status per filler number and OBX-3 wins; keep history.
11. **Engines transform.** The message in the receiving system is not the message the EHR sent: the engine may have re-mapped codes, dropped segments or split one message into several. Know which side of the engine a sample came from.
12. **Realism rules for synthetic feeds.** Make A08 the majority; include a few percent cancels; give each visit a handful of post-discharge A08s; put the quick-reg A04 before the full-demographics A08; let EVN-6 trail MSH-7 by seconds to tens of minutes; make night traffic thin but never zero in the ED and laboratory; reuse placer and filler numbers consistently across the order, status and result messages; include one merge and one corrected result per day of data.

Data-quality checklist before trusting a metric: share of messages with EVN-6; visits with A03 but no opening event (feed started mid-stay); visits open far longer than plausible; beds with two occupants; visits whose first location is an inpatient bed with class `E`; PV1-36 values not in the code list; results with no matching order; orders with no result after a plausible window; gaps in MSH-10 sequence where the sender uses a counter; ACK error rate per interface.

## 13. Use-case seeds

- **Is the waiting room busy right now?** ED charge nurse, ED director: active class `E` visits located in `WR`, longest current wait, arrivals in the last hour against the hour-of-week norm.
- **How many admitted patients are boarding in the ED, and for how long?** House supervisor, bed planner: A06 (or A01) without a subsequent A02 out of `KVED`.
- **Which units will have beds this afternoon?** Bed planner: A16 pending discharges and expected discharge times against current unit census and pending A14 and A15 demand.
- **Are discharges getting recorded when they happen?** Nurse manager: distribution of MSH-7 minus EVN-6 on A03 by unit and shift; A13 rate by unit.
- **Where is laboratory turnaround lost?** Laboratory director, ED director: order-to-collect, collect-to-receive, receive-to-result by hour and unit.
- **Were critical results called in time?** Laboratory quality lead: `HH` and `LL` finals against the read-back time in the comment.
- **Is an interface quietly down?** Integration team: message rate per interface against its hour-of-week baseline, ACK error rate, feed lag.
- **Is registration creating duplicates?** HIM director: A40 merges, A11 cancels and A44/A45 moves by registering desk and user (EVN-5).
- **Which clinics and surgeons lose the most time to late cancellations and no-shows?** Access and perioperative leaders: SIU S15 inside 24 hours and S26 by resource.
- **How late are charges?** Revenue-cycle director: DFT posting time minus FT1-4 by department.
- **Did the downtime end cleanly?** Clinical informatics: catch-up burst volume, EVN-6 back-dating, missing A03s after recovery.

## 14. Sources

Pages opened on 7 December 2026. The HL7 pages are from the refactored v2 standard published by HL7 Europe, which shows the newest definitions; event names, field positions and the table values used here are the same in 2.5.1 unless the text says otherwise.

- [HL7 v2 chapter 3, Patient Administration](https://www.hl7.eu/refactored/ch03.html): PV1-3 rules for A03, A12 and A13; MRG use in A06, A07 and A40 to A50; tracking and leave-of-absence fields; withdrawal of the older merge events.
- [HL7 table 0003, Event type](https://www.hl7.eu/refactored/tab0003.html): every ADT, order, result, scheduling, document, charge, vaccination, master-file and referral event name used in this file.
- [HL7 table 0354, Message structure](https://www.hl7.eu/refactored/tab0354.html): which events share ADT_A01, ADT_A02, ADT_A03, ADT_A06 and the other structures in MSH-9.
- [HL7 v2 chapter 4, Order Entry](https://www.hl7.eu/refactored/ch04.html): status of ORM^O01, names of OMG, OML, OMI and their responses.
- [HL7 v2 chapter 4A, Pharmacy/Treatment, Vaccination](https://www.hl7.eu/refactored/ch04a.html): pharmacy message names; split from chapter 4 in version 2.6.
- [HL7 v2 chapter 7, Observation Reporting](https://www.hl7.eu/refactored/ch07.html), [chapter 9, Medical Records](https://www.hl7.eu/refactored/ch09.html) and [chapter 10, Scheduling](https://www.hl7.eu/refactored/ch10.html): message descriptions, TXA fields.
- Segments: [PV2](https://www.hl7.eu/refactored/segPV2.html), [OBR](https://www.hl7.eu/refactored/segOBR.html), [OBX](https://www.hl7.eu/refactored/segOBX.html), [NPU](https://www.hl7.eu/refactored/segNPU.html).
- [IHE Devices Technical Framework, Volume 2, revision 11.0 (November 2026)](https://www.ihe.net/uploadedFiles/Documents/DEV/IHE_DEV_TF_Vol2.pdf): PCD-01 on version 2.6, OBX-4 dotted containment notation, OBX-18 and the PRT segment, PCD-04 Report Alert as ORU^R40.
- Tables: [0004 patient class](https://www.hl7.eu/refactored/tab0004.html), [0017 transaction type](https://www.hl7.eu/refactored/tab0017.html), [0038 order status](https://www.hl7.eu/refactored/tab0038.html), [0085 observation result status](https://www.hl7.eu/refactored/tab0085.html), [0116 bed status](https://www.hl7.eu/refactored/tab0116.html), [0119 order control](https://www.hl7.eu/refactored/tab0119.html), [0123 result status](https://www.hl7.eu/refactored/tab0123.html), [0271 document completion status](https://www.hl7.eu/refactored/tab0271.html), [0278 filler status](https://www.hl7.eu/refactored/tab0278.html).

Not opened, so treat as recalled rather than checked: the FT1, SCH, TXA, MRG and PID field positions (they agree with `hl7v2-reference.md`, whose author opened those segment pages); the billing patient-status codes in PV1-36; the abnormal-flag table 0078; and the syndromic surveillance statement in section 2, which rests on search-result summaries of the CDC PHIN messaging guide (release 2.0, 2015), not on the guide itself. Vendor behaviour (which events an Epic-style or two-encounter build sends) is field knowledge and is not publicly documented. Volumes, shares and rhythms are rules of thumb from field experience, not published benchmarks.
