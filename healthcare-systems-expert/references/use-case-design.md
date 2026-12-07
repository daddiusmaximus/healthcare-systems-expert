# Use-case design: from a hospital's problem to something someone can build

> **When to read this:** before you design a use case, a demo scenario, a workshop or a discovery conversation for a hospital. It gives the method (stakeholder, decision, question, signal, data source, logic, threshold, action, value), a fill-in template, how to judge feasibility from the feeds that exist, who buys and what each buyer cares about, honest value arithmetic, the pitfalls that destroy credibility, and a workshop agenda. It is tool-neutral; product-specific mapping lives in `splunk-mapping.md`.

## Contents
1. The 60-second mental model
2. What a use case is (and what it is not)
3. The method: nine links in a chain
4. The use-case template
5. Feasibility: which feeds exist and how fresh they are
6. The maturity ladder
7. Buyers and consumers: who cares about what
8. Value arithmetic done honestly
9. Pitfalls: alert fatigue, PHI, the regulated-CDS line, dead dashboards
10. Worked examples
11. Discovery questions and the data-request list
12. Objections and honest answers
13. Designing and running a workshop
14. Quality bar: run this before you present
15. Data sources and logs
16. Metrics and benchmarks
17. Use-case seeds
18. Sources

## 1. The 60-second mental model

A hospital is a set of interlocking flows: patients (arrive, wait, get treated, move, leave), orders and results, medications and supplies and equipment, staff, information, and money. Every step in those flows leaves digital exhaust in some system: a registration fires an ADT (admit, discharge, transfer) message, a lab result fires an ORU, a badge tap writes an authentication event, a pump writes an event log, a claim leaves as an X12 837. Systems emit *events*, not *states*: "how full is the waiting room" is never stored anywhere; it is rebuilt by replaying events, and it breaks on cancels, late entries, merges, test patients and clock skew (see `hl7v2-workflows.md` and the `adt_census.py` script).

The constraint moves. At 07:00 it is discharges not yet written; at 11:00 it is beds not yet cleaned; at 15:00 it is boarders in the emergency department (ED); at 02:00 it is one CT technologist. A use case that watches the wrong part of the day watches nothing.

```
  Floor problem          Decision            Data                 Delivery           Effect
  (a flow and its   ->   (who, what,    ->   (events, system  ->  (where, when,  ->   (action, owner,
   constraint)            how fast)           of record, fresh)    to whom)            measured change)
        ^                                                                                    |
        +------------------------- validate with the people who do the work ----------------+
```

The single most useful test: **name the person who will act, the action they will take, and how fast they need to know.** If you cannot, you are designing a dashboard nobody opens.

## 2. What a use case is (and what it is not)

A healthcare use case is a decision or question owned by a named role, answered from data the hospital already produces, delivered at the tempo the decision needs, leading to an action with a measurable effect.

| It is a use case when... | It is a dead dashboard when... |
|---|---|
| "The ED charge nurse sees when the waiting room is above its hour-of-week norm and opens fast track early" | "ED metrics overview" with 14 tiles and no owner |
| The threshold came from the site's own baseline | The threshold came from a vendor default or a national average |
| There is a playbook step and someone with authority to do it | It "raises awareness" |
| Freshness matches the decision (minutes for flow, days for quality) | A real-time label on a nightly extract |
| Effect is measurable in data the hospital already trusts | Value is "improved visibility" |

Tempo classes, because the tempo decides the data source:

| Tempo | Typical decision | Who | Data freshness needed |
|---|---|---|---|
| Minutes | Open surge space, call in the on-call tech, fix a stuck interface | Charge nurse, house supervisor, integration on-call | Real-time feed (seconds to a few minutes) |
| Shift / huddle | Bed plan, staffing moves, discharge priorities | Bed huddle, command center, unit managers | Within the hour |
| Daily | Escalate long-stay patients, review privacy alerts | Care management, privacy officer | Overnight is fine |
| Monthly / quarterly | Staffing model, block time reallocation, capital | Directors, chief officers, finance | Reporting warehouse, claims |

## 3. The method: nine links in a chain

Each link must hold, or the use case fails at that link. Work them in order; write each down in one or two lines.

**1. Stakeholder.** A role, not a department: "the KVMC house supervisor on nights", not "nursing". *Why:* only a person acts, and roles differ by shift (the day bed huddle and the night house supervisor make different calls on the same data). Start on the floor: pick a flow, walk it (or ask someone who does), and find where work queues up. That queue is the constraint.

**2. Decision.** What will the stakeholder do differently? Open a unit, call in staff, pull a discharge forward, page the interface analyst, refer a user to the privacy office. *Why:* a question without a decision is curiosity, and hospitals do not fund curiosity.

**3. Question.** The question that, answered, triggers the decision, phrased the way they say it: "Are we getting slammed?" becomes "Is the count of patients registered and not yet roomed above what is normal for a Monday at 14:00, and rising?" *Why:* the operational phrasing forces you to define every word.

**4. Signal.** The observable events that answer it, at the field level. Waiting-room count = patients whose current location is the waiting-room pseudo-location (PV1-3 point of care `KVED`, room `WR`), built from A04 registrations, rooming events (A02 at some sites, A08 with a changed PV1-3 at others), and departures (A03, A11 cancels). *Why:* this is where most designs fail: the signal the designer imagines is not the one the system emits.

**5. Data source.** The system of record for each signal, the access path (feed from the integration engine, database extract, API, log forwarder), the owner, and the freshness. See section 5. *Why:* the same fact exists in three places at three freshnesses; pick the one that matches the tempo.

**6. Logic.** The operational definition: numerator, denominator, inclusions, exclusions, time basis (event time EVN-6 then EVN-2, not message send time MSH-7), and how state is rebuilt (replay with a look-back longer than the longest stay, or seed from a snapshot). Exclusions to name every time: test patients (surname `ZZTEST` at KVMC), cancelled events, merged records, ambulance arrivals still on the stretcher awaiting offload (they are not waiting-room patients; an ambulance patient triaged to the lobby is), boarders (admitted patients holding an ED room: inpatient teams own their orders, but ED nurses usually still care for them, which is why they belong in a crowding measure and not in a waiting count), and downtime windows.

**7. Threshold.** Relative, not absolute: compare to the same hour of the same weekday over the last 8 to 12 weeks, and normalise to capacity (staffed rooms, staffed nurses) where you can. Use two levels (watch and act) and require the condition to persist (for example 15 minutes) before acting. *Why:* hospital demand has a strong weekly rhythm; a fixed threshold fires every Monday afternoon and never at 03:00 when a smaller surge is just as dangerous for a thinner staff.

**8. Action.** The owner, the playbook step, and where the signal arrives: a wall board, a huddle report, a page to a handset, a command-center tile, a ticket. Name what the person does in the first five minutes. Where an escalation policy already exists (surge plan, capacity levels, diversion criteria), tie the threshold to it rather than inventing a new one. *Why:* hospitals already have surge plans; analytics that ignore them create a second, competing alarm.

**9. Value.** What changes, how it will be measured, the baseline, and the conservative arithmetic (section 8). Also name the risks and guardrails: privacy, alert fatigue, gaming, unintended consequences, equity, the clinical-safety boundary (section 9).

Then **validate** with people who do the work (the charge nurse, the interface analyst, the privacy analyst), run it silently in shadow mode for two to four weeks, compare alerts to what actually happened, and only then turn on notifications.

## 4. The use-case template

Copy this block and fill every line. A blank line is a finding: either fill it or say why it does not apply.

```
Title:                 <verb + object, e.g. "Detect waiting-room surge above hour-of-week norm">
Stakeholder:           <role, shift, site>          Consumers: <others who see it>
Decision:              <what they will do differently>
Question:              <in their words> -> <operational restatement>
Why it matters:        <the floor problem, the constraint, the harm of not knowing>
Signals and sources:   <event | system of record | message/log and fields | owner | freshness>
Logic sketch:          <state rebuild or metric; numerator; denominator; inclusions; exclusions; time basis>
Baseline and threshold:<hour-of-week norm, capacity normalisation, watch / act levels, persistence>
Delivery:              <where, to whom, how often; what is NOT shown (PHI)>
Action and owner:      <playbook step, first 5 minutes, escalation path>
Value and measurement: <metric that should move; baseline; conservative arithmetic; who signs off>
Maturity rung:         <visibility | detection | diagnosis | prediction | automation>
Feasibility tier:      <1-4, prerequisites, time to first data>
Privacy handling:      <minimum necessary, de-identified display, role-based access, retention>
Regulatory boundary:   <operational / administrative, or does it inform a clinical decision?>
Pitfalls:              <site variants, cancels, test patients, downtime, clock skew, gaming>
Demo needs:            <synthetic dataset, which events, story beats, what the audience must see>
```

## 5. Feasibility: which feeds exist and how fresh they are

Rate a source on five things: **access path** (is there already a feed or must someone build one), **freshness**, **data quality** (who corrects it, how late), **PHI sensitivity**, and **owner** (who must say yes, and how busy they are). The ratings below are rules of thumb from integration practice, not published benchmarks; every site varies.

| Tier | Source | Access path | Freshness | PHI | Typical owner | Time to first data (rule of thumb) |
|---|---|---|---|---|---|---|
| 1 | ADT feed (HL7 v2) from the integration engine | New outbound route on an existing engine; copy of an existing feed | Seconds | High (names, MRN, DOB) | Integration team | Weeks |
| 1 | Integration engine logs and queue metrics | Log forwarding, engine API | Seconds to minutes | Low to high (message bodies in logs carry PHI) | Integration team | Days to weeks |
| 1 | Infrastructure, network, Citrix/VDI, identity logs | Already collected by IT or security | Seconds | Low to moderate (user names, workstation; sometimes patient context) | Infrastructure, security | Days |
| 2 | Orders and results (ORM/OML, ORU) | Engine route | Seconds | High, includes clinical detail | Integration plus ancillary owner | Weeks |
| 2 | EHR audit / access logs | Vendor export or reporting table; often batch | Minutes to daily, varies by vendor | High | EHR application team, privacy | Weeks to months |
| 2 | Nurse call, real-time location (RTLS), bed-cleaning (EVS) and transport systems | Vendor API, database, syslog | Seconds to minutes | Low to moderate | Facilities, nursing informatics, vendor | Weeks to months |
| 2 | Dispensing cabinets, pumps, monitors (device gateways) | Vendor server exports, gateway feeds | Minutes to daily | Moderate to high | Pharmacy, clinical engineering | Months |
| 3 | EHR reporting database (Epic's Clarity and Caboodle, or an Oracle Health-style data warehouse) | Extract or query against a reporting copy | Daily (overnight ETL) | High | EHR reporting / analytics team | Months (queue for analyst time) |
| 3 | Staffing and scheduling, time and attendance | Export, API | Shift to daily | Low (staff data; labour-relations sensitive) | HR, nursing administration | Months |
| 4 | Claims and remittance (X12 837/835) | Revenue-cycle systems, clearinghouse | Days to weeks | High | Revenue cycle | Months |
| 4 | Quality registries, chart-abstracted measures, patient-experience surveys | Abstraction, vendor | Weeks to months | High / survey data | Quality, patient experience | Months |

How to rate a source not listed:

- **Freshness follows the path, not the system.** The same EHR fact is seconds old on an HL7 feed, minutes old on an API, a day old in the reporting database. Ask "how does it leave the system?" before "what does it contain?".
- **An existing feed beats a better new one.** A hospital that already sends ADT to ten ancillary systems can build an eleventh route in days of analyst effort, though change control, testing and the request queue usually stretch that to weeks of elapsed time (hence "weeks" in the table); a new vendor API needs a contract, a security review and a project slot.
- **The owner's backlog is the real lead time.** Integration and EHR reporting teams typically carry long request queues. Name the owner and ask how long requests wait.
- **PHI raises the bar, never the impossibility.** Sources with PHI need a business associate agreement (BAA) if a vendor touches them, a security review, and minimum-necessary design; logs without PHI (infrastructure, engine metrics) are the fastest start.
- **Quality degrades with distance from the floor.** ADT location is right within minutes because staff fix it to find patients; diagnosis codes in ADT are often missing or provisional; reporting-database data is cleaned but late.
- **Downtime is part of the data.** During EHR or interface downtime, events stop and then arrive in a burst with back-dated event times. Any live use case needs a "feed silent" check (see worked example B).

## 6. The maturity ladder

| Rung | What it does | Needs | Example at KVMC |
|---|---|---|---|
| 1. Visibility | Shows current state accurately | Reliable state rebuild, agreed definitions | Waiting-room count and longest wait on the ED board |
| 2. Detection | Flags when state departs from normal | Baseline by hour of week, thresholds, owner | Alert when waiting room exceeds norm for 15 minutes |
| 3. Diagnosis | Explains why | Joined sources (staffing, beds, ancillary turnaround) | "Surge driven by 9 boarders and CT turnaround of 70 minutes" |
| 4. Prediction | Forecasts hours ahead | History, validated model, monitoring for drift | Arrivals and admissions forecast for the next 8 hours |
| 5. Automation | Triggers a workflow without a human pull | Trust earned on rungs 2-4, governance, rollback | Auto-page the on-call fast-track provider when the act threshold holds |

Start at rung 1 or 2. Rung 1 is where definitions get argued out ("does a patient in the results-pending lounge count as waiting?"), and skipping it means the prediction model inherits a definition nobody agreed. Prediction of *clinical* events (deterioration, sepsis) sits on the regulatory line in section 9; prediction of *operational* load (arrivals, discharges, census) does not.

## 7. Buyers and consumers: who cares about what

Sponsors fund; consumers act. A use case needs both, and they are rarely the same person.

| Role | Accountable for | Measured on | Decision tempo | Says | Finds naive |
|---|---|---|---|---|---|
| ED medical director | Physician throughput, safety | Door-to-provider, LWBS, length of stay | Shift, monthly | "Door-to-doc", "boarding", "LWBS" | Treating ambulance patients as waiting-room patients |
| ED nurse manager / charge nurse | Staffing, rooming, flow on the shift | Waits, rooming time, staff overtime | Minutes | "We're holding 12", "pull to full", "hallway beds" | A new alert on top of the tracking board they already watch |
| Chief nursing officer (CNO) | Nursing workforce, quality | Turnover, agency spend, falls, pressure injuries, HCAHPS | Monthly | "Premium pay", "ratios", "float pool" | Staff tracking without union or nurse buy-in |
| Unit nurse manager | One unit's staffing and quality | Overtime, sitters, falls, discharge by noon | Shift, daily | "Acuity", "sitter", "DC by noon" | Metrics that ignore acuity |
| House supervisor / patient-placement lead | Beds and staff tonight | Boarders, transfers declined, diversion hours | Minutes | "Bed ahead", "dirty beds", "pending DCs" | Bed status pulled from ADT (rarely there) |
| COO / VP patient flow | Capacity, throughput, operating cost | Occupancy, length of stay versus expected, boarding hours, transfer declines, labour productivity (worked hours per adjusted patient day) | Daily, monthly | "Capacity", "LOS index", "avoidable days" | Value claims multiplying hours saved by cost per day |
| Command-center director | Real-time operations | Time to bed assignment, tile accuracy | Minutes | "Tiles", "huddle", "escalation" | Duplicating their existing tiles |
| Perioperative director | OR utilisation | First-case on-time starts, turnover time, block utilisation | Daily, monthly | "Block", "turnover", "wheels in" | Cost-per-minute savings |
| Lab / imaging / pharmacy directors | Turnaround, safety, cost | Turnaround times, critical-result call time, waste, diversion | Shift, monthly | "TAT", "STAT", "crits" | Ignoring order-to-collect versus collect-to-result |
| Medication safety officer | Medication errors, diversion | Override rates, smart-pump compliance | Daily, monthly | "Overrides", "BCMA compliance" | Treating every override as diversion |
| CMIO / CNIO | Clinical informatics, EHR usability | Alert burden, documentation time | Monthly | "Build", "BPA", "alert burden" | Any new interruptive alert |
| CIO | IT portfolio, cost, risk | Uptime, project delivery | Monthly | "Roadmap", "TCO", "vendor consolidation" | A tool that duplicates the EHR vendor's analytics |
| Infrastructure / integration leaders | Interfaces, servers, network | Interface uptime, queue depth, incidents | Minutes | "Channel", "queued", "ACK", "NAK" | Not knowing what an ACK is |
| EHR application director | EHR build and change | Change success, ticket backlog | Weekly | "Build", "upgrade", "change control" | Asking for vendor-database access without a plan |
| CISO | Security risk | Incidents, detection coverage, audit findings | Minutes to monthly | "Ransomware", "segmentation", "downtime procedures" | Generic IT detections with no clinical-impact view |
| Privacy officer | HIPAA privacy, access monitoring | Investigations closed, breaches reported | Daily | "Minimum necessary", "snooping", "accounting of disclosures" | Real-time alerts on every family-name match |
| Clinical engineering (HTM) director | Medical devices | Device uptime, preventive maintenance completion, recalls | Daily, monthly | "PM", "recall", "utilisation" | Assuming devices can run agents |
| CFO / revenue-cycle leader | Margin, cash | Denials, days in A/R, cost per case | Monthly | "Denial rate", "DNFB", "A/R days" | Soft savings presented as cash |
| Chief quality / patient-safety officer | Harm, reporting | Hospital-acquired conditions, readmissions, mortality index | Monthly | "HAC", "PSI", "O/E" | Claiming harm reduction from a dashboard |
| Patient-experience leader | Survey scores, complaints | HCAHPS, complaints | Monthly | "Top box" | Ignoring wait communication |
| Facilities / support services (EVS, transport) | Cleaning, transport | Bed turnaround, transport response | Minutes, daily | "Dirty to clean", "STAT clean" | Assuming EVS status flows in ADT |
| Emergency manager | Surge, disasters, downtime | Exercises, incident command readiness | Event-driven | "HICS", "surge plan" | Plans without downtime fallbacks |
| Ambulatory operations leader | Clinics | No-shows, access (third next available), cycle time | Daily | "Template", "no-show", "3NA" | Inpatient metrics applied to clinics |
| CEO / board | Strategy, risk, margin | Operating margin, quality ratings, reputation | Quarterly | "Strategic", "risk" | Technical detail |

Acronyms in the table: LWBS (left without being seen), HCAHPS (Hospital Consumer Assessment of Healthcare Providers and Systems survey), BPA (best-practice advisory, Epic term for an interruptive alert; recent Epic versions call them OurPractice Advisories, but staff still say BPA), BCMA (barcode medication administration), TAT (turnaround time), HTM (healthcare technology management), DNFB (discharged not final billed), A/R (accounts receivable), HAC (hospital-acquired condition), PSI (patient safety indicator), O/E (observed to expected), HICS (Hospital Incident Command System), 3NA (third next available appointment). Role and workflow detail is in `hospital-operations.md`.

Natural consumers of flow analytics already exist: tiered daily huddles and the Institute for Healthcare Improvement (IHI) Real-Time Demand Capacity (RTDC) method, whose steps (predict capacity, predict demand, develop a plan, evaluate the plan) consume exactly the counts and forecasts of rungs 1 and 4: today's expected discharges and expected admissions by unit. Feed those meetings rather than creating a new one.

## 8. Value arithmetic done honestly

Hospital finance leaders have seen many vendor ROI slides. They will challenge any claim that turns *time* or *capacity* into *cash* without showing who stops being paid or what new revenue arrives. Rules:

1. **Separate cash, capacity and quality.** Cash: agency or overtime spend that stops, rental equipment returned, denials recovered. Capacity: beds or OR time freed, valuable only if demand fills it (a hospital with boarders and transfer declines has that demand; a half-empty one does not). Quality: harm avoided; cite it, but do not book it as cash.
2. **Fixed cost is not saved.** Cost per inpatient day and cost per OR minute are mostly fixed (buildings, salaried staff). One avoided day saves the variable portion only, often cited as a minority of the average (rule of thumb; ask the site's finance team for their variable-cost ratio). Never multiply OR minutes saved by cost per minute.
3. **Use contribution margin for throughput.** The value of an avoided walkout (LWBS) is the contribution margin of the visits you keep plus the admissions some of them generate, net of the cost of serving them. Use the site's own payer mix; give a range.
4. **Attribute conservatively.** If the threshold alert is one of five changes made that quarter, claim a share or claim none and report the metric.
5. **Measure before and after, with seasonality.** Compare the same months year over year, or use a control unit. Respiratory season and holidays move ED volume and acuity enough to swamp a small effect; check the site's own monthly history for the size of the swing.
6. **Let the hospital's finance team own the number.** Offer the formula and their inputs; never publish a dollar figure they did not agree.

Unit economics cheat sheet (always with the year; ask for local figures first):

| Item | Figure | Source and caveat |
|---|---|---|
| OR cost per minute | About USD 37 (California, 2014 data) | Childers and Maggard-Gibbons, JAMA Surgery 2018. Mostly fixed: do not multiply minutes saved by it |
| Readmissions penalty | Up to 3% of base operating DRG (diagnosis-related group) payments | CMS Hospital Readmissions Reduction Program (HRRP); most penalised hospitals pay far less than the cap |
| Hospital-acquired conditions, added inpatient cost per case | CLABSI (central line-associated bloodstream infection) USD 48,108; CAUTI (catheter-associated urinary tract infection) 13,793; pressure ulcer 14,506; fall with injury 6,694 (2017 estimates, wide intervals; the fall interval includes zero) | AHRQ HAC cost estimates (NORC for AHRQ, 2017). Use as "published estimates", not site savings |
| Registered-nurse turnover cost | USD 61,110 per bedside RN (2025 report, 2024 data); USD 60,090 (2026 report, 2025 data, from secondary reporting) | NSI Nursing Solutions, National Health Care Retention and RN Staffing Report. Replacement cost, partly overtime and agency spend: real cash, but only if turnover actually falls |
| Healthcare data breach cost | USD 6.64 million average (2026 report, July 2026), down from 7.42 million (2025 report) and 9.77 million (2024 report); healthcare is still the costliest industry | IBM Cost of a Data Breach, via trade-press summaries (HIPAA Journal for 2026; Managed Healthcare Executive for 2025), not the report itself. An average over a skewed distribution and an expected-loss figure, not a saving: do not claim it as ROI |
| Cost to rework a denied claim | No figure given here: published estimates vary widely by setting and year | Ask revenue cycle for their own cost per reworked claim (staff time per touch times touches); denial work-up itself is covered by other skills |
| Expense per inpatient day | Several thousand dollars, varies by state and ownership | KFF State Health Facts (from AHA Annual Survey); quote the state and year you use |

For anything else (rental pumps, sitter hours, agency nurse premium, ambulance diversion hours), use the hospital's own invoices and rates. A use case whose value depends on a national average is weaker than one whose value the hospital can see in its own general ledger.

## 9. Pitfalls: alert fatigue, PHI, the regulated-CDS line, dead dashboards

**Alert fatigue.** Clinicians already ignore most of what interrupts them: drug safety alerts are overridden in 49% to 96% of cases (review by van der Sijs and colleagues, JAMIA 2006), and most physiologic monitor alarms are false or non-actionable (a review by Sendelbach and Funk, 2013, is often cited for 72% to 99%; unverified here). The Joint Commission made alarm system management an accreditation requirement after its 2013 sentinel event alert on medical device alarm safety (formerly numbered NPSG.06.01.01; describe it as the alarm safety requirement). Design rules: aim new alerts at coordinators (charge nurse, house supervisor, command center, on-call analyst), not at bedside clinicians; prefer a huddle list or a board over an interruption; require persistence; measure the alert's positive predictive value in shadow mode before turning it on; and remove an alert that nobody acts on.

**Protected health information (PHI).** Under HIPAA, a hospital's own operational analytics is usually treatment (care coordination) or "health care operations" (quality assessment and improvement, case management, business management; defined in 45 CFR 164.501), so it needs no patient authorisation (164.506). Minimum necessary applies to operations uses, not to disclosures to a provider for treatment, so design operations views to show the least that works. Practical rules: wall displays in public or semi-public areas show counts, rooms and wait bands, never names (initials plus room is common on internal boards, but a lobby screen shows nothing identifying); logs and search indexes that hold HL7 bodies hold PHI and need access control, audit and retention; vendors touching PHI need a BAA; workshops and demos use synthetic data only (see `reference-hospital.md` and `audit-identity-privacy.md`). Staff data (badge, staff RTLS tags, login times) is not PHI, though patient RTLS tags and logins tied to a patient record are; staff data is labour-relations sensitive: tracking individual nurses without agreement can trigger grievances where staff are unionised.

**The line where analytics becomes regulated clinical decision support (CDS).** In the US, the 21st Century Cures Act (section 3060, amending section 520(o) of the Federal Food, Drug, and Cosmetic Act) excludes from the device definition software for the administrative support of a health care facility (scheduling, bed management, operations) and certain CDS that meets four criteria: it does not acquire, process or analyse medical images or signals (from devices or in vitro diagnostics), it displays or analyses medical information, it supports or provides recommendations to a health care professional about prevention, diagnosis or treatment, and the professional can independently review the basis so as not to rely primarily on it. FDA's CDS guidance (final September 2022, replaced by a revised guidance dated January 2026) treats software that analyses medical images or physiological signals as a device function, and in 2022 also treated time-critical alerts that leave no room for independent review as outside the exclusion. Law-firm summaries date the revision 6 January 2026 and say it did not change FDA's reading of the statute but extends enforcement discretion to software that gives a single recommendation when only one is clinically appropriate, and drops most of the "time-critical" language; FDA's page shows "content current as of 29 January 2026" (whether that was a substantive reissue is unverified). Read the current text before relying on any boundary case. Practical line for designers:

| Clearly operational (not a device) | Approaching or across the line (needs regulatory review) |
|---|---|
| Waiting-room surge, bed demand, discharge forecasting, OR scheduling | Predicting sepsis or deterioration for an individual patient |
| Interface and infrastructure monitoring | Analysing monitor waveforms or pump data to recommend treatment |
| Privacy and security detections | Time-critical patient-specific alerts to clinicians |
| Turnaround-time and staffing analytics | Risk scores whose basis the clinician cannot inspect |

When a use case starts naming individual patients' clinical risk, stop and say so: the hospital's CMIO, clinical-decision-support committee and regulatory counsel decide, not the analytics designer. Outside the US, software that informs clinical decisions is regulated differently (for example under the EU Medical Device Regulation), often more strictly.

**Dashboards nobody acts on.** Symptoms: no named owner, no threshold, no playbook, refreshed nightly for a minute-scale decision, 20 tiles. Cure: one decision per view, owner in the title, action in the legend, and a review after 30 days of whether anyone acted.

**Other credibility killers** (each has burned a vendor in front of a hospital audience):

- Calling a nightly reporting-database extract "real time".
- Assuming diagnoses, acuity or clinical detail are in ADT (diagnosis segments are often absent or provisional; ESI acuity is usually in the EHR, not the feed).
- Counting ambulance patients awaiting offload as waiting-room patients, or ignoring boarders (they occupy ED rooms while being inpatients in all but location).
- Reading bed status (clean, dirty, blocked) from ADT; it lives in the bed-management or EVS system.
- Wrong vendor module names (say "Epic-style" or "Oracle Health-style" unless sure; see `health-it-landscape.md`).
- Trusting device or workstation clocks (they drift; prefer server receipt time with a skew check).
- Ignoring site variation (A02 versus A08 rooming; A06 versus A01 admissions) and downtime.
- Presenting national benchmarks as targets for a site with a different case mix.
- Equity blind spots: thresholds or models that, for example, flag language-interpreter delays as "slow patients", or risk scores that use past cost as a proxy for need (the pattern Obermeyer and colleagues found in a widely used commercial algorithm, Science 2019).
- Gaming: a metric with a target gets managed (rooming a patient in a hallway to stop the door-to-room clock). Pair every target metric with a balancing metric.

## 10. Worked examples

### A. Waiting-room surge (ED flow, rungs 1 and 2)

```
Title:                 Detect ED waiting-room surge above the hour-of-week norm
Stakeholder:           KVMC ED charge nurse (day and evening)   Consumers: ED nurse manager, house supervisor
Decision:              Open fast track early or extend it past 22:00; start provider-in-triage; call the on-call nurse
Question:              "Are we getting slammed?" -> Is the count of patients registered and not yet roomed above
                       the 90th percentile for this hour of week for 15 minutes, and is the longest wait over 60 min?
Why it matters:        Long waits drive walkouts (LWBS) and delay recognition of high-risk patients in the lobby
Signals and sources:   Registration A04 (PV1-3 KVED^WR, EVN-6 event time) | EHR via KVIE ADT feed | integration team | seconds
                       Rooming A02, or A08 with changed PV1-3 (site variant) | same
                       Departure from WR: A03 (discharged / LWBS; disposition in PV1-36, site-defined codes), A11 (cancel visit) | same
                       Arrival mode PV2-38 (Mode of Arrival Code, HL7 table 0430) where sent; else ED tracking-board export
Logic sketch:          Replay ADT per visit (PV1-19) ordered by EVN-6, then EVN-2; current location == WR -> waiting.
                       Exclude ZZTEST patients, cancelled visits, ambulance arrivals awaiting offload.
                       Longest wait = now - arrival event time (EVN-6 of the A04) for patients still in WR.
Baseline and threshold:Rolling 10-week hour-of-week percentiles, pooled from 5-minute snapshots (10 weeks x 12 snapshots
                       = 120 points per hour-of-week; 10 hourly points cannot support a p90); drop holidays and downtime;
                       watch at p75, act at p90 held 15 min; normalise by staffed rooms when staffing feed exists (rung 3)
Delivery:              ED tracking board tile (count, longest wait band, trend arrow, no names); text to charge nurse at act level
Action and owner:      Charge nurse follows the ED surge plan step 1; escalates to house supervisor at step 2
Value and measurement: LWBS rate (baseline 2.8%) and median door-to-provider (baseline 22 min), same months year over year;
                       finance applies contribution margin per retained visit
Maturity rung:         Visibility, then detection
Feasibility tier:      1 (ADT copy from KVIE); weeks
Privacy handling:      Counts and wait bands only on displays; patient-level view only in the EHR
Regulatory boundary:   Operational; no clinical recommendation
Pitfalls:              A08-rooming sites; registration done late (quick-reg then full reg); downtime bursts; results-pending
                       lounge (RP) is not the waiting room; LWBS often recorded hours later as an A03
Demo needs:            Synthetic day at KVMC: about 214 arrivals (the daily average; make a Monday busier), an afternoon
                       surge, one downtime gap, one ZZTEST patient
```

The registration event for the example patient (MRN in PID-3, account in PID-18, waiting-room location in PV1-3, visit number in PV1-19, event time in EVN-6):

```
MSH|^~\&|EHR|KVMC|KVIE|KVH|20261206143207-0600||ADT^A04^ADT_A01|KV2612061432070001|P|2.5.1
EVN|A04|20261206143207-0600||||20261206143100-0600
PID|1||40718265^^^KVH^MR||HALVORSEN^DANA||19840317|F||||||||||70023318845
PV1|1|E|KVED^WR^^KVMC||||||||||||||||3104458821
```

She arrives at 14:31 (EVN-6), the registrar files at 14:32 (EVN-2 and MSH-7). If she is roomed to `KVED^ED14^A^KVMC` at 15:02, a site that sends A02 emits a transfer with that PV1-3; a site that does not emits an A08 with the new PV1-3. The state rebuild must handle both.

### B. Silent interface (IT / integration, rung 2)

```
Title:                 Detect a silent or backed-up clinical interface before the floor does
Stakeholder:           Integration on-call analyst   Consumers: IT service desk, lab and pharmacy directors, CISO during incidents
Decision:              Restart or fail over a channel; call the downstream vendor; declare interface downtime
Question:              "Is anything stuck?" -> For each KVIE channel, is time since the last message, or outbound
                       queue depth, outside its hour-of-week norm, or is the negative-acknowledgment (NAK) rate rising?
Why it matters:        A stalled results interface means clinicians do not see lab results; a stalled ADT route to the
                       dispensing cabinets produces "temporary patient" overrides that look like diversion
Signals and sources:   Engine channel statistics and logs (received, sent, queued, errored; ACK codes MSA-1 AA/AE/AR) |
                       KVIE | integration team | seconds
Logic sketch:          Per channel: minutes since last message; queue depth; error and NAK share over 15 min
Baseline and threshold:Hour-of-week norms per channel (lab results never stop at 10:00 on a weekday; a clinic feed is quiet
                       at 03:00); act when silence exceeds 3x the normal maximum gap, or queue grows for 10 min (starting
                       values, rule of thumb; tune in shadow mode)
Delivery:              Page to on-call; channel health board in the IT operations center
Action and owner:      Integration runbook per channel; notify affected departments to start downtime procedures at the
                       time limit in the site's downtime policy
Value and measurement: Minutes from failure to detection (from incident tickets), before and after; count of floor-reported outages
Maturity rung:         Detection
Feasibility tier:      1; days (engine logs, no PHI needed for counters)
Privacy handling:      Collect counters and headers; mask or exclude message bodies (they carry PHI)
Regulatory boundary:   Operational
Pitfalls:              Maintenance windows; batch interfaces that are meant to be quiet; engine logs that include full message bodies
Demo needs:            Synthetic channel metrics for ~410 interfaces, one lab results channel going silent at 10:14
```

Annotate outage windows for downstream analytics (diversion, census): when the ADT route was down, the derived states are wrong. Engine behaviour and failure modes are in `health-it-landscape.md`.

### C. Inappropriate record access (privacy, rung 2 with human review)

```
Title:                 Surface likely inappropriate access to patient records for privacy review
Stakeholder:           Privacy officer and privacy analysts   Consumers: HR, compliance, CISO (for credential misuse)
Decision:              Open an investigation, or close as appropriate (treating relationship, covering a colleague)
Question:              "Who looked at records they had no reason to see?" -> Accesses where the user has no treatment,
                       payment or operations relationship with the patient and a risk pattern applies
Why it matters:        Snooping on coworkers, family, neighbours and VIPs is a common source of HIPAA violations
Signals and sources:   EHR access audit log (user, patient, action, time, workstation) | EHR | EHR application team, privacy |
                       minutes to daily (vendor-dependent); HR roster (department, address, manager); ADT (care team, unit)
Logic sketch:          Flag: same surname or address as the user; patient is an employee; patient flagged VIP; user's
                       department has no encounter with the patient; access long after discharge; volume outliers
Baseline and threshold:Per-role peer baselines for volume; rule patterns scored, daily review queue capped to what analysts can work
Delivery:              Daily case list in the privacy tool; never a real-time alert to managers
Action and owner:      Privacy analyst reviews context, interviews if needed, follows sanction policy with HR
Value and measurement: Cases found per analyst hour; time to close; breach notifications avoided cannot be proven, so do not claim them
Maturity rung:         Detection with human review
Feasibility tier:      2; months (audit export and HR data agreements)
Privacy handling:      The use case itself processes PHI and employee data: restrict to the privacy team, log their access too
Regulatory boundary:   Operational / compliance
Pitfalls:              Shared workstations and badge-tap sessions attribute access to the wrong user; family-name rules produce
                       many false positives in small towns; unions must know the monitoring exists
Demo needs:            Synthetic audit events for user mokafor and peers; one same-surname access; one VIP chart opened from KV-ED-WS014
```

Audit-log formats, identity at shared workstations and detection patterns are in `audit-identity-privacy.md`.

## 11. Discovery questions and the data-request list

Ask these to find the real constraint and the data that exists. Listen for the queue, the workaround and the spreadsheet someone keeps by hand: each is a use case.

**Flow and capacity (ED, inpatient, command center)**
- Where do patients wait longest, and at what hours? What does the charge nurse do when it gets bad?
- How many ED boarders at 07:00 and 15:00 on a typical weekday? When does the admit decision become visible in the data?
- What time do most discharges leave? What holds them (orders, transport, rides, pharmacy, placement)?
- Do you have a surge or capacity escalation plan with levels? Who declares a level?
- Who places patients in beds, in what system, and is bed cleaning status there?

**Perioperative and ancillary**
- What percentage of first cases start on time, and what is the most common reason they do not?
- Which turnaround time do clinicians complain about most (lab, CT, MRI, pharmacy verification)?

**IT and integration**
- How many interfaces run on your engine, and how do you find out one has stopped? Who finds out first, you or the floor?
- When was your last unplanned EHR or interface downtime, and how long did recovery and back-entry take?
- Do engine logs contain full message bodies?

**Security and privacy**
- How do you review EHR access today, how many cases a month, and what is the backlog?
- Which clinical systems can you not patch or put an agent on? How are medical devices segmented?
- What would tell you, in the first hour, that a ransomware event is affecting clinical operations?

**Ownership and readiness**
- Which decisions do you already make in a daily huddle, and from what report?
- Who owns the integration engine, the EHR reporting database, the bed board, the audit logs? How long do requests to them wait?
- What has been tried before and why did it stop?

**Data-request list** (send to each owning team, with a one-paragraph purpose and the minimum-necessary justification):

| Team | Ask for |
|---|---|
| Integration | List of ADT, order and result feeds and their trigger events; sample de-identified messages; site conventions (A02 or A08 rooming, A06 or A01 admits, use of PV2-38); engine log format and channel statistics |
| EHR reporting | ED and inpatient event timestamps definitions; location master (units, rooms, beds, pseudo-locations such as WR and RP); test-patient convention |
| Bed management / EVS | Bed status events and their timestamps (dirty, in progress, clean, blocked) |
| Nursing administration | Staffing grids, shift times, surge plan document, union agreements relevant to monitoring |
| Privacy | Current access-monitoring rules, case volumes, policy on employee and VIP records |
| Security / infrastructure | Log sources already collected; workstation naming; authentication and VDI logs |
| Finance | Their accepted variable-cost ratio, contribution margin per ED visit and admission, agency rates |

## 12. Objections and honest answers

| Objection | The legitimate concern | Honest response |
|---|---|---|
| "We cannot share PHI." | They are right not to share it casually. | Start with sources that carry none (engine metrics, infrastructure logs); design with counts and de-identified views; data stays in their environment under a BAA; the workshop uses synthetic data |
| "The EHR vendor will not allow it." | Contracts and support terms do constrain direct database access. | Use the hospital's own feeds (HL7 copies from their engine) and reporting extracts that they already own. The federal information-blocking rule (45 CFR Part 171) bars certified EHR developers from unreasonably interfering with a customer's access to and use of its electronic health information, subject to exceptions (licensing, infeasibility, content and manner); it does not oblige a vendor to grant direct database access or free help, so do not promise cooperation |
| "We already have EHR dashboards, a command center, or a flow product." | Duplication wastes money and creates competing numbers. | Ask what decision it does not serve; often the gaps are cross-system (interfaces, devices, security) or tempo. If the existing tool covers it, say so and do not pitch |
| "Our data is not clean." | True everywhere. | Rung 1 exposes the mess (duplicates, late entries, test patients) and makes it fixable; define exclusions explicitly; ADT location is usually cleaner than people fear because staff fix it to find patients |
| "Clinicians have alert fatigue." | Correct, and new alerts make it worse. | Aim at coordinators and boards, not bedside clinicians; shadow-mode first; retire alerts nobody acts on. If the only consumer is an overloaded bedside nurse, do not build it |
| "We have no staff for this." | Analytics teams are small and queued. | Pick a tier-1 source and one decision; time-box to weeks; name the hours needed from each team. If no one can own the action, the honest answer is "not yet" |

## 13. Designing and running a workshop

**Choose scenarios for the audience.**

| Audience | Lead scenario | Second scenario | Avoid |
|---|---|---|---|
| Clinical operations | Waiting-room surge (example A) | Discharge-by-noon and bed turnaround | Security detail |
| IT operations / integration | Silent interface (example B) | Downtime detection and back-entry burst | Clinical prediction |
| Security | Ransomware affecting clinical operations; credential misuse | Inappropriate access (example C) | Generic IT-only detections |
| Executives | One day at KVMC told through the data, with value framed honestly | Capacity freed by boarding reduction | Raw messages |
| Mixed | A single incident seen by all: an interface failure that causes ED delays and dispensing-cabinet overrides | | Long technical exercises |

**Narrative arc.** Build on one day at KVMC (Sunday 6 December 2026, the day of the example patient's visit): the 07:00 bed huddle, the weekend discharge lag (fewer consultants, therapists and case managers on duty), the afternoon ED surge (Dana Halvorsen arriving at 14:31 is a good thread to follow), an interface stall, and the night house supervisor. A Sunday has no elective first cases, so set any operating-room exercise on a weekday with its own invented identifiers. One story keeps every exercise connected.

**Progressive exercises** (each builds on the last):

1. Read the raw events: annotate an A04 and an A08; find the location, visit and event time.
2. Reconstruct state: replay a shift of ADT into a waiting-room count; break it with a cancel, a test patient and a late entry, then fix it.
3. Compute a metric: door-to-room, with explicit inclusions and exclusions.
4. Baseline it: hour-of-week percentiles over ten weeks.
5. Alert on it: watch and act thresholds with persistence; count how often it would have fired.
6. Present it: design the board tile and decide what must not be shown.
7. Decide the action: write the playbook step and the owner; state the value conservatively.

**Realism versus teaching clarity.** Keep realistic shapes (hour-of-day arrival curve, site-variant events, a few duplicates and a downtime gap) because insiders notice their absence; keep volumes small enough to read (one ED, one day, a few hundred messages) and label every dataset synthetic. Generation rules are in `sample-logs-realism.md`.

**Agenda (half day, about 4 hours)**

| Time | Block |
|---|---|
| 0:00-0:20 | Introductions; each participant names one decision they make and how they know it is time |
| 0:20-0:50 | How the hospital leaves data behind: flows, events, states (section 1) on the KVMC day |
| 0:50-1:40 | Exercises 1-3 in small groups |
| 1:40-1:55 | Break |
| 1:55-2:45 | Exercises 4-6 |
| 2:45-3:30 | Exercise 7, then use-case design: each group fills the template for their own problem (section 4) |
| 3:30-4:00 | Readout, feasibility tiering, and next steps with named owners |

For a full day, add a discovery block (section 11) in the morning and a value and objections block in the afternoon. For executives, compress to 90 minutes: the day in data, two use cases, value, and the decision you want from them.

**What participants usually ask.** "Is this real time?" (say exactly which feed and its lag). "Where does this run and who sees the PHI?" (their environment, role-based access, synthetic data in the workshop). "How is this different from our EHR's reports?" (tempo and cross-system joins; concede overlap). "Who maintains the thresholds?" (named owner, quarterly review).

**Adapting to size.** A critical access hospital (KVP, 25 beds) has one small ED, no ICU, often no command center and a small IT team that is probably the same person for interfaces and security: pick one use case, tier-1 source, and a weekly review rather than real-time alerts. A clinic network cares about no-shows, template utilisation and access (third next available appointment), with HL7 scheduling messages (SIU, scheduling information unsolicited) as the main feed.

## 14. Quality bar: run this before you present

- Would a charge nurse (or interface analyst, or privacy analyst) nod at the question and the action?
- Is there a named owner and a first-five-minutes action?
- Does the freshness of the source match the tempo of the decision?
- Is every signal named at the event and field level, with the site variants?
- Are test patients, cancels, merges, boarders, ambulance offloads and downtime handled?
- Is the threshold relative to the site's own hour-of-week baseline?
- Is PHI kept off displays and minimised in logs?
- Is the use case on the operational side of the CDS line, or explicitly referred for review?
- Is the value stated as cash, capacity or quality, with the hospital's own inputs and a balancing metric?
- Are vendor names hedged ("Epic-style") unless certain?

## 15. Data sources and logs

| Source | What it records | Message or event and key fields | Owner | Freshness |
|---|---|---|---|---|
| ADT feed | Registrations, admissions, moves, discharges | A01, A02, A03, A04, A06, A08, A11, A12, A13; PV1-3, PV1-19, PID-3, EVN-2, EVN-6 | Integration team | Seconds |
| Orders and results | Lab, imaging, pharmacy orders and results | ORM/OML, ORU; ORC-1, OBR-7 (observation time), OBR-22 (results status change), OBX | Integration plus ancillary | Seconds |
| Integration engine | Channel throughput, queues, errors, acknowledgments | Channel counters; MSA-1 AA/AE/AR | Integration team | Seconds |
| EHR access audit | Who viewed or changed what record | Vendor-specific (illustrative): user, patient, action, timestamp, workstation | EHR team, privacy | Minutes to daily |
| Bed management / EVS | Bed status, cleaning requests | Vendor API or database | Facilities, patient placement | Seconds to minutes |
| Workstation and VDI logs | Logons, badge taps, sessions | Windows security events, SSO and VDI logs | Infrastructure, security | Seconds |
| EHR reporting database | Cleaned history of encounters, orders, flowsheets | Tables (vendor-specific) | EHR reporting | Daily |
| Claims and remittance | Billed and paid services | X12 837, 835 | Revenue cycle | Days to weeks |

## 16. Metrics and benchmarks

| Metric | Precise definition | Computed from | Typical value or benchmark | Source |
|---|---|---|---|---|
| Waiting-room count | Patients registered, current location WR, excluding test and cancelled, at time t | ADT replay | KVMC design: varies by hour; compare to own hour-of-week norm | Reference hospital |
| LWBS rate | Visits leaving before provider evaluation / all ED visits, per period | ADT A03 with LWBS disposition in PV1-36 (site-defined code), or EHR | KVMC baseline 2.8% | Reference hospital |
| Alert positive predictive value | Alerts followed by the intended action / all alerts, in shadow mode | Alert log plus action log | Set a floor with the owner before go-live (rule of thumb) | — |
| Time to detect interface failure | First alert time minus failure start | Engine logs, tickets | Site baseline | — |
| Privacy cases per analyst hour | Cases worked / analyst hours | Privacy tool | Site baseline | — |

Domain KPIs (door-to-provider, boarding hours, length of stay, turnaround times) are defined in `glossary-kpis.md` and the domain files.

## 17. Use-case seeds

- Is the waiting room above normal for this hour? (charge nurse; ADT location WR)
- How many boarders will we have at 15:00? (house supervisor; admit orders and ADT class changes)
- Which interfaces have gone quiet? (integration on-call; engine channel counters)
- Are dispensing-cabinet overrides rising because ADT is down, or for another reason? (medication safety officer; cabinet transactions plus interface status)
- Which beds have been dirty for over an hour? (EVS supervisor; bed-management events)
- Who opened a coworker's chart? (privacy officer; EHR access audit plus HR roster)
- Is a ransomware event starting to affect clinical systems? (CISO; endpoint, authentication and interface signals)
- Which first cases will start late tomorrow? (perioperative director; scheduling and pre-op checklist events)
- Where are rental pumps idle? (clinical engineering; RTLS or pump server check-ins)

## 18. Sources

- [AHRQ: Estimating the Additional Hospital Inpatient Cost and Mortality Associated With Selected Hospital-Acquired Conditions (2017), results](https://www.ahrq.gov/hai/pfp/haccost2017-results.html)
- [NSI Nursing Solutions: National Health Care Retention and RN Staffing Report](https://www.nsinursingsolutions.com/Documents/Library/NSI_National_Health_Care_Retention_Report.pdf); 2026 edition figure via [Becker's Hospital Review](https://www.beckershospitalreview.com/workforce/the-cost-of-nurse-turnover-in-10-points-2026/)
- [IBM newsroom, Cost of a Data Breach 2025 (30 July 2025)](https://newsroom.ibm.com/2025-07-30-ibm-report-13-of-organizations-reported-breaches-of-ai-models-or-applications,-97-of-which-reported-lacking-proper-ai-access-controls); 2025 healthcare figure via [Managed Healthcare Executive](https://www.managedhealthcareexecutive.com/view/healthcare-data-breach-costs-7-42-million-ai-vulnerabilities); 2026 healthcare figure via [HIPAA Journal (29 July 2026)](https://www.hipaajournal.com/2026-cost-data-breach-study-ibm/)
- [FDA: Clinical Decision Support Software guidance (January 2026; page content current as of 29 January 2026)](https://www.fda.gov/regulatory-information/search-fda-guidance-documents/clinical-decision-support-software); summary of the 2026 revision by [Covington](https://www.cov.com/en/news-and-insights/insights/2026/01/5-key-takeaways-from-fdas-revised-clinical-decision-support-cds-software-guidance)
- [HL7 v2 PV2 segment (hl7.eu)](https://www.hl7.eu/refactored/segPV2.html): PV2-38 Mode of Arrival Code, table 0430
- Facts settled earlier in this skill and not re-checked here: OR cost per minute (Childers and Maggard-Gibbons, JAMA Surgery 2018), ADT site variants, Joint Commission National Performance Goals.
- Not opened (treat as citations to confirm): van der Sijs et al., J Am Med Inform Assoc 2006;13:138-147 (the 49% to 96% range was confirmed only from a search-result summary of the abstract); Sendelbach and Funk, AACN Advanced Critical Care 2013 (alarm fatigue); Obermeyer et al., Science 2019 (cost as a proxy for need); IHI Real-Time Demand Capacity Management white paper; CMS HRRP 3% cap; HIPAA definitions in 45 CFR 164.501 and 164.506; information-blocking rule, 45 CFR Part 171.
