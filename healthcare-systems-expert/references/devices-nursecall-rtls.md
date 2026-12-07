# Devices, alarms, nurse call, real-time location and building signals

> **When to read this:** when a question touches the physical floor rather than the chart: bedside monitors, telemetry, infusion pumps, ventilators, alarms and alarm fatigue, nurse call lights, location badges and asset tags, isolation-room pressure, medical gas, refrigerator temperatures, elevators, the pneumatic tube, or Wi-Fi and people counts as busyness signals. It tells you what each system emits, what a sample log line looks like, and what that line says about the unit.

## Contents
1. The 60-second mental model
2. Connected devices and how their data reaches the record
3. Physiologic monitoring and telemetry
4. Alarms and alarm fatigue
5. Infusion pumps
6. Ventilators, smart beds and other bedside devices
7. Clinical engineering and device security basics
8. Nurse call
9. Real-time location systems (RTLS)
10. Building and environmental systems that matter to care
11. Occupancy and busyness signals from the building
12. Data sources and logs
13. Metrics and benchmarks
14. Pitfalls and realism rules
15. Use-case seeds
16. Sources

## 1. The 60-second mental model

Every bed sits inside three rings of machines. The inner ring is the **medical devices** attached to the patient: monitor, pumps, ventilator, smart bed. The middle ring is the **unit's coordination systems**: nurse call, alarm-routing middleware, staff handsets, location badges. The outer ring is the **building**: air handling and room pressure, medical gas, power, refrigerators, elevators, the tube system. None of them is the electronic health record (EHR), yet together they show what is happening on the floor more truthfully and with less delay than the chart does, because a nurse charts after the fact while a call light or an alarm is stamped when it happens.

Four facts govern every analysis in this file:

1. **These systems emit events, not states.** "Room 4117 has an active bathroom call" is rebuilt by pairing a call-placed event with a call-cancelled event. "Pump PMP-004417 is running heparin" is rebuilt from program, start, pause and stop events. Lost cancels, duplicate events and clock drift break the rebuild.
2. **Patient identity is borrowed, not native.** A monitor knows a bed or a device ID; it learns *who* is in the bed from an admission, discharge and transfer (ADT) feed or from a nurse associating the device. Association errors put one patient's data in another's chart.
3. **Most of the volume is noise by design.** Monitors and pumps alarm generously because a missed alarm is worse than a false one. The bulk of alarm data is non-actionable, which is itself the alarm-fatigue story.
4. **Clocks disagree.** Device clocks drift, some are set by hand, and many systems log in local time without an offset. Align clocks before you correlate a pump event with a nurse-call cancel or a badge entering a room.

Ownership is split, and it matters when you ask for data: clinical engineering (also called biomedical engineering or healthcare technology management) owns the devices, nursing informatics usually owns nurse call and alarm-routing rules, IT owns the network and the integration engine, and facilities (plant operations) owns the building management system (BMS), medical gas and elevators. Security owns duress and door badges.

## 2. Connected devices and how their data reaches the record

### 2.1 Landscape at a glance

| Device family | What it does or measures | Typical data path | Who looks at it |
|---|---|---|---|
| Bedside physiologic monitor | ECG, heart rate, SpO2 (pulse oximetry), non-invasive and invasive blood pressure, respiratory rate, temperature, end-tidal CO2 | Monitoring network to central station and vendor gateway, then HL7 v2 to the EHR | Bedside nurse, central station, monitor technician |
| Telemetry transmitter | Ambulatory ECG and often SpO2 | Wireless (often the dedicated medical telemetry band) to receivers and central station | Monitor technicians, often in a central monitoring room |
| Infusion pump (large-volume, syringe, patient-controlled analgesia, enteral) | Delivers fluids and drugs at programmed rates | Wi-Fi to the pump vendor's server; optionally EHR auto-programming and documentation | Nurse, pharmacy, clinical engineering |
| Ventilator | Breathing support; modes, set and measured values | Serial or network to a device-integration gateway, then EHR | Respiratory therapist, ICU nurse |
| Smart bed | Bed exit, head-of-bed angle, rail position, brake, weight | Bed to nurse call and sometimes to EHR | Nurse, falls programme |
| Spot vital-signs monitor | Intermittent vitals on med-surg units | Wi-Fi to EHR via gateway after scanning the patient wristband | Nursing assistant |
| Defibrillator, ECG cart, point-of-care analyzer, glucometer | Readiness self-tests, 12-lead ECGs, bedside test results | Docking or Wi-Fi to their own management systems | Clinical engineering, cardiology, lab point-of-care team |

A rule of thumb you can defend: a tertiary hospital has roughly 10 to 20 networked medical devices per staffed bed. The reference hospital has about 6,800 for 420 beds, about 16 per bed (`reference-hospital.md`). The ICU bed carries the most; a med-surg bed may have a pump, a spot monitor share and a smart bed.

### 2.2 The plumbing

Devices rarely talk to the EHR directly. The common pattern:

```
device -> (serial bridge or Wi-Fi or monitoring LAN) -> vendor gateway / device-integration middleware -> HL7 v2 over MLLP -> integration engine (KVIE) -> EHR flowsheet
```

- **Serial bridges.** Older ventilators and many anesthesia machines only have an RS-232 port. A small bridge box per bed reads it and forwards to middleware. Unplugged bridges are a classic source of "the vent data stopped".
- **Monitoring networks are kept apart.** Physiologic monitors usually sit on a vendor-designed, isolated or tightly segmented network, because waveform and alarm delivery is life-critical. Data leaves through the vendor's gateway server.
- **The output is standardised by IHE.** The Integrating the Healthcare Enterprise (IHE) device profiles (now in the IHE Devices technical framework, whose volume 2 revision 11.0 was published in November 2026) define the HL7 v2 messages: device enterprise communication (DEC, transaction PCD-01, `ORU^R01`), alert communication management (ACM, PCD-04, `ORU^R40`), point-of-care infusion verification (PIV, PCD-03, `RGV^O15`) and infusion pump event communication (IPEC, PCD-10, `ORU^R42`, which reuses the `ORU_R01` message structure). The observation and alert transactions are built on HL7 v2.6 (the framework's PIV examples use later versions, 2.8 and 2.8.1), so device feeds differ from the reference hospital's 2.5.1 EHR feeds. Delivery of an alert from the alarm middleware to a handset (PCD-06) and the handset's response (PCD-07) use the Wireless Communications Transfer Protocol (WCTP), not HL7 v2.
- **Codes come from IEEE 11073.** Observations are named with the ISO/IEEE 11073-10101 nomenclature, written `code^MDC_NAME^MDC` in OBX-3, with units from the same nomenclature in OBX-6.
- **Newer options.** Service-oriented device connectivity (IEEE 11073 SDC) and FHIR `Device`, `DeviceMetric` and `Observation` resources exist; adoption in US hospitals is still limited, so expect HL7 v2 in practice.

### 2.3 A device observation message (DEC, PCD-01)

Synthetic, for a medical ICU patient. Field notes follow.

```
MSH|^~\&|DOC_GW|KVMC|KVIE|KVH|20261206153015-0600||ORU^R01^ORU_R01|DG0000418877|P|2.6|||AL|NE
PID|||40733912^^^KVH^MR||Benitez^Arturo||19570802|M
PV1||I|MICU^M08^A^KVMC||||||||||||||||3104461207
OBR|1||DG0000418877^DOC_GW|182777000^monitoring of patient^SCT|||20261206153000-0600
OBX|1|NM|147842^MDC_ECG_HEART_RATE^MDC|1.1.1.1|112|264864^MDC_DIM_BEAT_PER_MIN^MDC|50-120||||R|||20261206153000-0600||||MON-MICU-08
OBX|2|NM|150456^MDC_PULS_OXIM_SAT_O2^MDC|1.2.1.1|91|262688^MDC_DIM_PERCENT^MDC|90-100||||R|||20261206153000-0600||||MON-MICU-08
OBX|3|NM|150021^MDC_PRESS_BLD_NONINV_SYS^MDC|1.3.1.1|98|266016^MDC_DIM_MMHG^MDC|90-160||||R|||20261206152812-0600||||MON-MICU-08
OBX|4|NM|151562^MDC_RESP_RATE^MDC|1.4.1.1|24|264928^MDC_DIM_RESP_PER_MIN^MDC|8-30||||R|||20261206153000-0600||||MON-MICU-08
```

- MSH-3 `DOC_GW` is the device-observation gateway; MSH-12 is `2.6`; MSH-15 `AL` (always send an accept acknowledgment) and MSH-16 `NE` (no application acknowledgment) are the settings the IHE examples use for observation and alert reports. MSH-21 normally carries the IHE profile identifier (for example `IHE_PCD_001` for DEC, `IHE_PCD_ACM_001` for ACM); it is omitted here for brevity.
- Real gateways also send container rows before the metrics: an OBX for the monitor itself (for example `69965^MDC_DEV_MON_PHYSIO_MULTI_PARAM_MDS^MDC` with sub-ID `1.0.0.0`) and one per virtual device. They carry no value; skip them when counting vitals.
- PID-3 is the MRN, PV1-3 the bed, PV1-19 the visit number. These came from the gateway's own copy of ADT plus the device-to-patient association, not from the monitor.
- OBX-3 is the IEEE 11073 code, OBX-4 the containment path (medical device system . virtual medical device . channel . metric), OBX-5 the value, OBX-6 the unit, OBX-7 the alarm limits in force, OBX-11 `R` (result not yet validated by a nurse), OBX-14 the observation time, OBX-18 the device. IHE expects OBX-18 (Equipment Instance Identifier) to hold a registered identifier, preferably an EUI-64 written as `<16 hex digits>^EUI-64`. The KVMC asset name is used here for readability; real feeds usually carry the EUI-64, so joining device data to the CMMS asset tag needs a device map from clinical engineering.
- The blood pressure row (OBX-1 = 3) has an older OBX-14 (15:28:12) than the others: non-invasive pressure is a measurement taken at intervals, so its time is the cuff cycle, not the message time. Always use OBX-14, not MSH-7.

Common codes you will meet (verify any not listed against the NIST Rosetta Terminology Mapping Management System before using them in a demo):

| Code | Reference ID | Meaning | Unit code |
|---|---|---|---|
| 147842 | MDC_ECG_HEART_RATE (IHE examples also use the synonym MDC_ECG_CARD_BEAT_RATE) | Heart rate from ECG | 264864 MDC_DIM_BEAT_PER_MIN |
| 150456 | MDC_PULS_OXIM_SAT_O2 | SpO2 | 262688 MDC_DIM_PERCENT |
| 149530 | MDC_PULS_OXIM_PULS_RATE | Pulse rate from oximeter | 264864 MDC_DIM_BEAT_PER_MIN |
| 150021 / 150022 / 150023 | MDC_PRESS_BLD_NONINV_SYS / _DIA / _MEAN | Non-invasive blood pressure | 266016 MDC_DIM_MMHG |
| 151562 | MDC_RESP_RATE | Respiratory rate | 264928 MDC_DIM_RESP_PER_MIN |

### 2.4 Patient-to-device association, and how it fails

The monitor must know who is in the bed. Three patterns, often mixed on the same campus:

| Pattern | How it works | Typical failure |
|---|---|---|
| ADT-driven at the central station | Nurse or monitor tech "admits" the patient to the bed on the central station, picking from an ADT census list | Patient moved but not discharged from the old bed: the next patient's vitals file to the previous patient, or data stops |
| Barcode association | Nurse scans the patient wristband and the device barcode at the bedside or on the EHR's device-association screen | Scan skipped; a telemetry transmitter swapped between patients without re-association |
| Location-implied | Device bound to a bed; whoever ADT says is in that bed owns the data | Late or wrong ADT transfer (see `hl7v2-workflows.md`) moves data to the wrong chart |

In the data, a failed association shows as: observations with no PID-3 or a gateway placeholder identifier, vital signs on a patient whose encounter is discharged, two patients showing the same device in OBX-18 within one hour, or a heart rate trend that jumps from one person's baseline to another's at a transfer time.

### 2.5 Validated versus unvalidated data

Monitors send numerics every minute or so (the interval is configurable; 1 to 5 minutes is common for the EHR feed, while the central station keeps seconds-level numerics and full waveforms). The EHR holds these as unvalidated rows. A nurse then **validates** a subset into the legal record: often hourly in an ICU and every four hours on a med-surg or telemetry unit. Consequences:

- The charted vital sign is a nurse-selected value, sometimes a re-measurement after an artefact. Analytics built on validated vitals only see a smoothed patient.
- Unvalidated rows may be purged after a retention window (varies by site, often days). Ask before promising an analysis that needs them.
- Waveforms almost never reach the EHR; they stay in the monitoring vendor's full-disclosure storage (typically days, configurable) and are exported only on request, for example after an event review.

### 2.6 Device clocks

Device clock drift is a top analytic trap. Monitors on a vendor network usually sync to the vendor's time server; pumps sync when they check in; ventilators, beds, older analyzers and standalone devices may be set by hand and drift by minutes, and some miss daylight-saving changes. Before correlating events across systems, compare each source's timestamps against a known shared event (for example the pump's "start" against the nurse's EHR administration time) and estimate the offset per device.

## 3. Physiologic monitoring and telemetry

**Bedside monitors** sit in ICU, step-down, ED, PACU and procedure rooms (`MON-<unit>-<bed>`, for example `MON-MICU-08`). They network to a **central station** at the nurses' station that shows every bed on the unit and repeats alarms.

**Telemetry** is ambulatory ECG monitoring: the patient wears a small transmitter (KVMC has about 180) and can walk around. In the US, many systems use the Wireless Medical Telemetry Service (WMTS) bands set aside by the Federal Communications Commission (FCC) in 2000: 608 to 614 MHz, 1395 to 1400 MHz and 1427 to 1432 MHz; others run over the hospital Wi-Fi. Signals reach antennas in the ceiling of the covered area only, so a patient who walks off the unit, to the bathroom in a dead spot or down to imaging loses coverage.

**Who watches.** Many hospitals have a **central monitoring unit** (a "monitor room" or "tele room") where monitor technicians watch dozens of telemetry patients across several units and call the bedside nurse when an alarm needs attention. In the data this adds a hop: the alarm, then a phone call or a secure message from the tech, then the nurse's response.

**Events that say something about the floor:**

| Event | Meaning on the floor |
|---|---|
| Patient admitted / discharged on monitor | Bed is now monitored; compare with ADT for association drift |
| Leads off / no telemetry / signal loss | Patient detached, showering, off unit, or the battery died. Clusters at shift change and morning baths |
| Battery low on transmitter | Battery practice; a predictor of later signal loss |
| Monitoring paused ("standby") | Patient off the unit (procedure, imaging); a pause without a matching ADT transfer suggests travel |
| Arrhythmia alarm | See section 4 |

**Telemetry utilisation** is a capacity question: telemetry orders often stay active after the indication has ended, which ties up transmitters and the step-down beds that carry them. A useful signal is "days on telemetry with no actionable arrhythmia alarm".

## 4. Alarms and alarm fatigue

### 4.1 Categories and priorities

| Kind | Examples | Notes |
|---|---|---|
| Physiological, limit | Heart rate high or low, SpO2 low, blood pressure high or low, respiratory rate, apnea | Limits are set per patient or by a unit default profile |
| Physiological, arrhythmia | Asystole, ventricular fibrillation, ventricular tachycardia, extreme bradycardia or tachycardia, pause | The "lethal" arrhythmias are usually not configurable off |
| Technical | Leads off, SpO2 probe off, artefact, low battery, no signal, cuff failure, equipment malfunction | The majority of telemetry alarm counts at many sites |

The general international alarm standard for medical electrical equipment is **IEC 60601-1-8**. It defines three priorities (high, medium, low) with distinct audible patterns and colours (high is flashing red, medium flashing yellow, low a constant, non-flashing yellow or cyan), plus information signals that are not alarms. Alarms may be **latching** (stay on screen after the condition ends until acknowledged) or non-latching. Manufacturers map their own alarm names to these priorities, so "high" on one vendor's monitor is not exactly "high" on another's.

### 4.2 Why alarm fatigue is a safety topic

- **Volume.** The best-known study (Drew and colleagues, UCSF, PLOS ONE 2014) recorded 2,558,760 unique alarms in 31 days across five adult ICUs with 77 beds: 1,154,201 arrhythmia, 612,927 parameter and 791,632 technical alarms, and an audible alarm burden of 187 per bed per day. Of 12,671 annotated arrhythmia alarms, 88.8 percent were false positives. A widely quoted range across studies is 72 to 99 percent false alarms, depending on setting and definition (often attributed to Cvach's 2012 integrative review in *Biomedical Instrumentation & Technology*; that attribution is unverified here), and The Joint Commission's 2013 alert quoted 85 to 99 percent of alarm signals as not needing clinical intervention.
- **Consequence.** Clinicians exposed to constant alarms become desensitised, turn down volumes, widen limits or silence alarms, and miss the real one.
- **Regulation.** The Joint Commission issued Sentinel Event Alert 50 on medical device alarm safety in 2013 and then made alarm safety a hospital goal (formerly numbered NPSG.06.01.01); since 1 January 2026 the National Patient Safety Goals have been replaced by National Performance Goals, so describe the requirement rather than cite the old number. The requirement as it stood under the old goal: make alarm system safety an organisational priority; identify the most important alarm signals to manage (using the hospital's own data, staff input and published guidance); write policies on clinically appropriate settings, when alarms may be disabled or limits changed, who may set, change or turn off alarm parameters, and how alarms are monitored and responded to; and educate staff on alarm systems. Where this requirement sits in the 2026 National Performance Goals chapter, and its new number, were not confirmed (unverified): check the current manual before citing it.
- **Hazard lists.** ECRI Institute has repeatedly placed alarm hazards at or near the top of its annual health technology hazard list.

### 4.3 The usual nuisance alarms and the usual fixes

| Nuisance | Cause | Common fix |
|---|---|---|
| SpO2 low that self-resolves | Motion, poor perfusion, probe position | Short alarm delay (often 10 to 30 s), lower default threshold where clinically agreed, better probe sites |
| Leads off | Dried electrodes, patient movement, bathing | Daily electrode change, skin prep (Cvach and colleagues, Johns Hopkins, *J Nurs Care Qual* 2013: average alarms per bed per day fell 46 percent on two units; figure from an abstract seen via search summary) |
| False ventricular tachycardia | Artefact read as a run of wide beats | Lead selection, arrhythmia relearn, multi-lead algorithms |
| Duplicate alarms | Same condition from monitor and pulse oximeter on one patient | Remove redundant monitoring |
| Alarms on patients who no longer need monitoring | Monitoring order never discontinued | Order expiry and daily review of indication |

**Escalation.** Alarm-routing middleware sends selected alarms to the assigned nurse's handset; if not accepted within a set time (commonly 30 to 120 seconds, a local rule) it escalates to a buddy nurse, then the charge nurse. **Monitor watchers** (technicians) filter telemetry alarms before they reach nurses.

### 4.4 Where alarm data lives

| Source | What it holds | Freshness | Notes |
|---|---|---|---|
| Monitor and central station event log | Every alarm with start, end, priority, label, acknowledgement or silence | Real time on the device; exported in batches | Vendor-proprietary export format; often the best for burden studies |
| Alarm HL7 feed (IHE ACM, `ORU^R40`) | Alarm start, continue and end, priority, source parameter and value | Real time | Only the alarms the site chose to send |
| Alarm-routing middleware log | For each alarm: received, dispatched to device, delivered, accepted, rejected, escalated, cancelled | Real time | Shows the human response; the best data for response-time metrics |
| EHR | Usually nothing about alarms, except alarm limit documentation flowsheets | Charted | Do not look for alarm burden here |

### 4.5 An alarm message (ACM, PCD-04)

Synthetic, modelled on the SpO2-low example in the IHE Devices technical framework (volume 2, appendix E.3.1). The alert is described by a group of OBX rows sharing a sub-ID stem (here `1.2.1.150456`: the SpO2 channel from the DEC example plus the metric code): what kind of alert, the parameter and its value, the phase and the state.

```
MSH|^~\&|ACM_AR|KVMC|ALARM_MW|KVH|20261206154211-0600||ORU^R40^ORU_R40|AR0000992311|P|2.6|||AL|NE
PID|||40733912^^^KVH^MR||Benitez^Arturo||19570802|M
PV1||I|MICU^M08^A^KVMC||||||||||||||||3104461207
OBR|1||AR0000992311^ACM_AR|196616^MDC_EVT_ALARM^MDC|||20261206154209-0600
OBX|1|CWE|196616^MDC_EVT_ALARM^MDC|1.2.1.150456|196670^MDC_EVT_LO^MDC|||L~PM~SP|||F|||20261206154209-0600||||MON-MICU-08
OBX|2|NM|150456^MDC_PULS_OXIM_SAT_O2^MDC|1.2.1.150456.2|84|262688^MDC_DIM_PERCENT^MDC|90-100||||F|||20261206154209-0600
OBX|3|ST|68481^MDC_ATTR_EVENT_PHASE^MDC|1.2.1.150456.3|start||||||F
OBX|4|ST|68482^MDC_ATTR_ALARM_STATE^MDC|1.2.1.150456.4|active||||||F
```

- OBX-3 `196616^MDC_EVT_ALARM` marks the alert row; its OBX-5 says what happened (`196670^MDC_EVT_LO`, below the low limit).
- OBX-8 carries three repeats: the abnormality (`L`), the **priority** (`PH` high, `PM` medium, `PL` low, `PN` no alarm) and the **source** (`SP` physiological alarm, `ST` technical alarm, `SA` advisory). `H~PH~SP` would be a high-priority physiological alarm on a high value.
- Row 2 gives the value that triggered (84 percent) and the limits in force (OBX-7). Rows 3 and 4 give the phase (`start`, later `end`; the framework also defines `start_only`, `continue`, `present`, `update`, `escalate`, `inactivate` and others) and the alarm state (`active`, later `inactive`). The framework's own example also carries a `.1` row with the alert text (`Low SpO2`) and a `.5` row with `68483^MDC_ATTR_ALARM_INACTIVATION_STATE` (`enabled`, `audio-paused`, `audio-off`, `alarm-paused`, `alarm-off`); they are omitted here for brevity, and the inactivation row is where an audio pause or alarm-off shows up.
- Every message carries its own OBR-3 (Filler Order Number). The `start` (or `start_only` / `present`) message leaves OBR-29 (Parent) empty; every later message for the same alert carries the start message's OBR-3 in OBR-29.2. So the alert key is OBR-3 of the start message, and OBR-29.2 of everything after it: group on that, not on OBR-3 alone. Decide which is which from the phase row, not from whether OBR-29 is empty: the framework says so explicitly, and one of its own examples fills OBR-29 on a start message. Duration is end minus start. A missing `end` means a lost message or an alert still active when the patient was disconnected.
- The reply direction, alert status from the Alert Manager (the alarm middleware) back to the Alert Reporter (PCD-05), is `ORA^R41`. Infusion pump events (IPEC, PCD-10) arrive as `ORU^R42`.

### 4.6 An alarm-routing middleware delivery log (illustrative)

Middleware products include Ascom Unite, Stryker's Vocera Engage, Spok and the Baxter (Hillrom) Voalte platform; their logs are proprietary. Typical shape:

```
2026-12-06T15:42:11.402-06:00 alarm_id=AR0000992311 src=MON-MICU-08 bed=MICU-M08 type=SPO2_LOW prio=MEDIUM state=RECEIVED
2026-12-06T15:42:11.655-06:00 alarm_id=AR0000992311 state=DISPATCHED target=E109273 device=HS-MICU-021 tier=1
2026-12-06T15:42:12.010-06:00 alarm_id=AR0000992311 state=DELIVERED device=HS-MICU-021
2026-12-06T15:43:12.020-06:00 alarm_id=AR0000992311 state=ESCALATED reason=NO_ACCEPT_60S target=E118207 device=HS-MICU-004 tier=2
2026-12-06T15:43:19.871-06:00 alarm_id=AR0000992311 state=ACCEPTED by=E118207 device=HS-MICU-004
2026-12-06T15:43:51.300-06:00 alarm_id=AR0000992311 state=CLEARED reason=SOURCE_END
```

What it tells you: the primary nurse (E109273) did not accept within 60 seconds, perhaps because she was in another room with gloves on; the buddy accepted 68 seconds after dispatch; the condition cleared about 30 seconds after that. Across a month, the share of escalations by nurse and by hour is a workload map, not a performance ranking, and should be presented that way.

### 4.7 Alarm metrics

Alarms per bed per day (by unit and type), top ten alarm labels, share technical, share cleared within 10 seconds without acceptance (a proxy for self-resolving nuisance), median time to accept, escalation rate, alarms per patient for the top 5 percent of patients (a few patients drive much of the load), and before-and-after comparisons when a default limit or delay changes.

## 5. Infusion pumps

### 5.1 What a pump records

A networked "smart" pump carries a drug library with dose-error-reduction limits and logs almost everything. A typical event history contains:

| Event | Fields | What it tells you |
|---|---|---|
| Power on / off, battery level, docked or on battery | time, battery percent | Pumps on battery during transport; battery health |
| Care area selected | care area (for example ADULT-ICU, PEDS, ONCOLOGY) | Pump moved between units; wrong care area means wrong limits |
| Drug selected / basic infusion | drug, concentration, or "basic mode" with no drug | "Basic" (library bypass) loses all safety limits; a compliance metric |
| Program, start, pause, restart, stop, titrate | rate, dose, volume to be infused, channel | The actual infusion timeline |
| Bolus or loading dose | amount, duration | |
| Limit alert | soft or hard limit, value entered, limit, response (re-programmed, overridden, cancelled) | Soft-limit overrides are reviewed by pharmacy; hard limits cannot be overridden |
| Alarm | occlusion upstream or downstream, air in line, infusion complete, door open, channel error | Occlusion clusters suggest line or kink problems; "infusion complete" alarms reflect bag timing |
| Network | association, check-in, library version received | Pumps not checking in carry stale libraries |
| Auto-programming | order received from EHR, accepted, edited, rejected | Pump-EHR interoperability rate |

```
2026-12-06T16:02:11-06:00 PMP-004417 ch=B evt=AUTOPROG_RECEIVED order=ORD884221346 drug="heparin 25,000 units/250 mL" dose=18 units/kg/h wt=82.0kg rate=14.8mL/h
2026-12-06T16:02:39-06:00 PMP-004417 ch=B evt=AUTOPROG_ACCEPTED by=E109273 lib=KVH-2026.11 care_area=ADULT-ICU
2026-12-06T16:02:44-06:00 PMP-004417 ch=B evt=START rate=14.8mL/h vtbi=250mL
2026-12-06T16:47:05-06:00 PMP-004417 ch=B evt=ALARM type=OCCLUSION_DOWNSTREAM
2026-12-06T16:48:30-06:00 PMP-004417 ch=B evt=RESTART rate=14.8mL/h
```

Illustrative format; vendor logs differ. The arithmetic is real: 25,000 units in 250 mL is 100 units/mL, and 18 units/kg/h for 82 kg is 1,476 units/h, or 14.8 mL/h. The clinician ID on an auto-program comes from the EHR scan that sent the order; most pumps do not know who pressed their keys on a manual program. In IHE IPEC (`ORU^R42`) the same events go to the EHR or a data warehouse as HL7 v2.

### 5.2 Auto-programming and verification

With **auto-programming** (pump-EHR interoperability), the nurse scans patient, drug and pump in the EHR barcode medication administration screen, the EHR sends the order parameters to the pump (IHE PIV, `RGV^O15`), the nurse confirms on the pump, and the pump sends back what actually ran (IPEC) so the EHR can document rates and volumes. Benefits: fewer keying errors, automatic documentation of rate changes. Failure modes: rejected programs (weight or concentration mismatch, drug not in library), and nurses who give up and program manually. The auto-programming rate (programs initiated from the EHR divided by all programs) is the standard adoption metric. Drug libraries and dose-error analytics belong with pharmacy (`periop-ancillary-services.md`).

### 5.3 Platforms (check status before naming in a customer setting)

| Manufacturer | Platform | Notes |
|---|---|---|
| BD | Alaris system with Alaris Systems Manager | Large 2020 recall and remediation; FDA 510(k) clearance of the updated system in 2023 |
| Baxter | Spectrum IQ; Novum IQ syringe and large-volume pumps | Baxter also owns Hillrom (acquired 2021) |
| ICU Medical | Plum 360; Plum Duo (cleared 2023) and Plum Solo (cleared 2025); Medfusion syringe and CADD ambulatory pumps (from the 2022 Smiths Medical acquisition) | Plum 360 fleets use ICU Medical MedNet (formerly Hospira MedNet); Plum Duo and Solo use the cloud-based LifeShield infusion safety software |
| B. Braun | Space and Outlook families | |
| Fresenius Kabi | Ivenix infusion system | Fresenius Kabi acquired Ivenix in 2022 |

Recalls and field corrections are routine in this market: FDA's recall listings for late 2025 and 2026 include entries for Alaris infusion sets, Baxter's Sigma Spectrum platform, the Ivenix large-volume pump and ICU Medical's Plum Duo and Plum Solo (from a search summary; check the FDA recall database before naming one). For a log reader, a recall means a cohort of pump serial numbers to locate (CMMS plus RTLS) and sometimes a software version to track in the pump server.

### 5.4 Fleet questions clinical engineering asks

How many pumps are actually in use at peak (from pump power and infusion events, not from the asset list)? Which units hoard pumps (pumps in a unit's clean utility room above their par level, visible via RTLS)? Which pumps have not checked in for 30 days (lost, broken, or in a closet)? Which pumps carry an old library version? Pump shortages on a unit show up as delayed first doses and as staff "borrowing" between units, which RTLS makes visible.

## 6. Ventilators, smart beds and other bedside devices

- **Ventilators** report mode, set and measured tidal volume, respiratory rate, positive end-expiratory pressure (PEEP), fraction of inspired oxygen (FiO2), peak and plateau pressures, and alarms (high pressure, low minute volume, disconnect, apnea). Data reaches the EHR through a serial bridge and device-integration middleware; respiratory therapists validate the settings. A ventilator disconnect alarm with no clinician presence in the room is a classic RTLS-plus-alarm safety use case.
- **Smart beds** report bed exit (with sensitivity zones), head-of-bed angle (30 degrees or more is a common target for ventilated patients), side rails, brake, low position and patient weight. Bed exit usually travels into the **nurse call system** as a distinct call type and lights the dome light; some sites also chart bed status in the EHR. Falls reviews pull bed-exit arming state ("was the alarm on?") and the call log.
- **Spot vital-signs monitors** on med-surg units send vitals to the EHR after scanning the wristband; timestamps cluster on the round (for example 04:00, 08:00), which is why ward vital signs look periodic.
- **Defibrillators** run daily self-tests and log pass or fail; code-cart readiness checks are a joint record. **ECG carts** send 12-leads to an ECG management system, not directly to the EHR.

## 7. Clinical engineering and device security basics

**Clinical engineering** keeps a computerized maintenance management system (CMMS) with one record per asset: asset tag, manufacturer, model, serial number, location or department, risk class, preventive maintenance (PM) schedule, work-order history, recall status, and for networked devices the MAC address, IP address and operating system. Under The Joint Commission's medical equipment maintenance standard (numbered EC.02.04.03 until 2025), high-risk equipment (all life-support devices, plus any device whose failure could seriously injure or kill a patient or staff member) must have its scheduled maintenance completed 100 percent on time; hospitals may run an alternative equipment maintenance (AEM) programme that sets their own frequencies for eligible devices, and AEM inventory items carry the same 100 percent expectation. Since 1 January 2026 the Environment of Care and Life Safety chapters have been merged into a single Physical Environment chapter, so quote the requirement, not the old number; the new number was not checked here. The AEM option comes from the Centers for Medicare & Medicaid Services (CMS), which since a 2013 survey memo (S&C 14-07; not re-checked) has excluded imaging and radiologic equipment, medical lasers and new equipment without enough maintenance history: those follow the manufacturer's schedule. Because the target is 100 percent, clinical engineering schedules high-risk PMs early in their window, so a missing part or a device that cannot be found does not turn into a missed PM, and the monthly PM completion report is a standing agenda item at the environment-of-care committee. Recalls are worked by searching the CMMS for affected model and serial numbers, then finding the units, which is where RTLS asset tags save hours. After a device-related adverse event, the device is **sequestered** (removed, untouched, logs preserved) for investigation.

**Why devices are hard to secure.** Devices live 7 to 15 years (rule of thumb), run embedded or legacy operating systems, and can only be patched with the manufacturer's validated update, so a vulnerable version may legitimately stay in service for years. Agentless discovery is the norm.

- **Regulation.** Section 524B of the Federal Food, Drug, and Cosmetic Act was added by section 3305 of the Consolidated Appropriations Act, 2023 (enacted December 2022). It applies to "cyber devices": devices that include software, can connect to the internet, and could be vulnerable to cybersecurity threats. Manufacturers must include in premarket submissions a plan to monitor, identify and address postmarket vulnerabilities (including coordinated vulnerability disclosure), show processes that give reasonable assurance the device and related systems are secure, provide updates and patches, and supply a software bill of materials (SBOM). FDA said it expected 524B content in submissions from 1 October 2023. Its premarket cybersecurity guidance was finalised in September 2023 and revised in June 2025 (adding a section on 524B); a further revision dated February 2026 appears in FDA's guidance listing (seen via search summary; check the current version before quoting). These are obligations on manufacturers, not hospitals. Hospitals ask vendors for the Manufacturer Disclosure Statement for Medical Device Security (MDS2) form. IEC 80001-1 covers risk management of medical devices on IT networks.
- **Notable advisories** worth knowing by name: URGENT/11 (2019, a TCP/IP stack used in many embedded devices), Ripple20 (2020, another TCP/IP stack), and the Contec CMS8000 patient monitor (January 2025: a CISA advisory and an FDA safety communication issued the same day), which had a backdoor and sent patient data to a hard-coded external IP address.
- **Medical-device security platforms** (for example Claroty, which acquired Medigate in 2022; Armis, acquired by ServiceNow in 2026; Axonius, which bought Cynerio in 2025; Ordr; Asimily; Forescout) passively watch traffic, identify devices by protocol, score risk, flag unusual connections and feed segmentation and network access control (NAC) policy. Ownership in this market changes often: check before naming. Their events (new device seen, device talking to the internet, outdated OS, policy violation) and NAC authentication events (MAC authentication bypass for devices that cannot do 802.1X) are the device-security data sources; broader threat context is in `cybersecurity-downtime.md`.

## 8. Nurse call

### 8.1 Components and call types

A nurse call system has a **patient station** in each room with a **pillow speaker** (call button, TV and light controls on a cord), **pull cords** in the bathroom and shower, **staff-assist** and **code blue** buttons on the wall, **dome lights** over each door in the corridor, a **unit console** at the nurses' station (staffed by a unit secretary or answered by any nurse), and integration to staff **handsets** so calls reach the assigned caregiver directly. In the US, nurse call equipment is listed to UL 1069 (Hospital Signaling and Nurse Call Equipment).

| Call type | Raised by | Typical priority | Floor meaning |
|---|---|---|---|
| Routine / normal | Pillow speaker | Lowest | Patient wants something |
| Workflow request | Dedicated buttons: pain, toilet, water, repositioning | Low, routed by role (for example toilet to nursing assistant) | Lets the right person go first time |
| Bathroom / shower | Pull cord | High | Patient in the bathroom needs help; falls happen here |
| Bed exit | Connected smart bed | High | Fall-risk patient leaving bed |
| Staff assist | Staff wall button | High | Nurse needs help in the room now |
| Code blue | Staff wall button | Highest | Cardiac or respiratory arrest; usually also triggers overhead page or code team paging |
| Cord out / equipment | System fault | Technical | Pillow speaker unplugged; a room that cannot call |
| Device alarm | Some sites route monitor or pump alarms through nurse call | Varies | Overlaps with alarm middleware |

Dome-light colours and tones vary by vendor and site; never state a colour as universal.

### 8.2 The call lifecycle

1. **Placed.** Patient presses; the dome light lights, the console shows the room, and the call is routed to the assigned nurse's or nursing assistant's handset (assignment comes from a staff-assignment screen or the EHR).
2. **Answered** (optional). Console or handset speaks to the patient ("How can I help?"). Some reports call this "answer time".
3. **Staff presence.** A caregiver enters the room and presses the presence (or "nurse in room") button, or an RTLS badge registers in the room automatically. Presence often changes the dome light and may suppress escalation.
4. **Cancelled / cleared.** Staff cancel at the patient station, or the system cancels on presence. Bathroom and code calls must be cancelled at the point where they were raised (in the bathroom), so their clear time is a reliable "someone was there" time.
5. **Escalation.** Unanswered calls escalate after a timer (a local rule, commonly 2 to 5 minutes for routine calls) to a second caregiver, then the charge nurse.

### 8.3 A nurse call record (illustrative)

```
call_id=NC-4W-2612060418 unit=4W room=4117 bed=A type=BATH prio=HIGH placed=2026-12-06T21:14:02-06:00 routed_to=E122918(NA),E104611(RN)
call_id=NC-4W-2612060418 event=ESCALATED tier=2 at=2026-12-06T21:16:02-06:00 to=E109330(CHARGE)
call_id=NC-4W-2612060418 event=PRESENCE badge=B5506152 at=2026-12-06T21:16:41-06:00 source=RTLS
call_id=NC-4W-2612060418 event=CANCELLED at=2026-12-06T21:18:55-06:00 by=STATION_BATH duration_s=293
```

Reading it: a bathroom call in 4117 sat 2 minutes without response, escalated to the charge nurse, someone with badge B5506152 arrived at 2 min 39 s, and the call was cleared in the bathroom at 4 min 53 s. **Response time** here is placed-to-presence (159 seconds), not placed-to-cancel. State the definition every time you quote one.

### 8.4 Integrations

Nurse call takes ADT (to show patient names and fall-risk flags on the console), staff assignment (to route), RTLS (for automatic presence), smart beds (bed exit), handsets and secure messaging (via middleware), and sometimes sends events to the EHR (for example documenting rounding). Vendors include Rauland (part of AMETEK; Responder), Baxter's Hillrom (Voalte Nurse Call), Ascom (Telligence), Jeron (Provider), Critical Alert and TekTone; check product names before quoting.

### 8.5 What nurse call tells you about the floor

- **Workload.** Calls per patient-day by unit and hour; a unit with twice the calls per patient at the same staffing is understaffed or has a sicker or more dependent population.
- **Responsiveness.** Response time distribution by call type and hour. Night shift and shift change (around 07:00 and 19:00) are typical slow points.
- **Patient experience.** The HCAHPS (Hospital Consumer Assessment of Healthcare Providers and Systems) survey used to ask how often patients got help as soon as they wanted "after you pressed the call button". The updated survey used from January 2025 **removed that item** and added one asking how often, when the patient asked for help right away, they got help as soon as they needed; the bathroom-help items remain. Do not cite the call-button question as current. Hospitals still pair the responsiveness items with the call log, and many keep the old question in their own vendor surveys.
- **Falls.** Every fall review pulls the nurse call and bed-exit history for that room in the prior hour.
- **Rounding.** Purposeful hourly rounding is often recorded by a presence button or RTLS dwell; fewer patient calls after rounding is the intended effect.

## 9. Real-time location systems (RTLS)

### 9.1 Technologies and their true accuracy

| Technology | Realistic resolution | Strengths | Limits |
|---|---|---|---|
| Wi-Fi (access-point based) | Several metres; floor and zone, not room | Uses existing network, cheap tags | Cannot reliably tell which side of a wall |
| Bluetooth Low Energy (BLE) beacons | 1 to 3 m with dense beacons; room-level needs good design | Cheap, long battery life | Signals cross walls; tuning matters |
| Infrared (IR) | Room and often bed or bay | Light does not pass through walls: "certain" room-level | Needs line of sight; tags in pockets fail |
| Ultrasound | Room-level | Sound does not pass walls | Needs receivers per room |
| Ultra-wideband (UWB) | 10 to 50 cm | Precise | Cost and infrastructure |
| Passive RFID | Only at a chokepoint reader | Cheap tags (linen, supplies) | Tells you an item passed a door, not where it is now |
| Low-frequency "exciter" chokepoints | Doorway | Detects crossing an exit | Used in infant and wander protection |

Resolution figures are rules of thumb; vendors publish their own. "Clinical-grade" RTLS (needed for automatic nurse-call presence, patient flow timestamps and hand hygiene) usually means room-level certainty from IR or ultrasound combined with an RF backbone. Tags beacon frequently when moving and rarely when still (to save battery), so the "last seen" time can be minutes old.

### 9.2 Tags and vendors

Asset tags (pumps, wheelchairs, beds, monitors), staff badges (often with a **duress button** and nurse-call integration), patient tags (clinics, periop, ED), infant tags (strap tamper and exit detection, for example Securitas Healthcare's Hugs), wander-management tags for confused patients, and sensor tags (temperature, humidity). Vendors include CenTrak, Sonitor (ultrasound), Midmark RTLS, Securitas Healthcare (formerly Stanley Healthcare, including AeroScout), Zebra and Kontakt.io, plus network vendors' location services (for example HPE Aruba).

### 9.3 Location events

```
2026-12-06T21:16:41-06:00 tag=B5506152 type=STAFF zone=4W-4117 event=ENTER conf=HIGH src=IR batt=78
2026-12-06T21:24:10-06:00 tag=B5506152 type=STAFF zone=4W-4117 event=EXIT dwell_s=449
2026-12-06T21:25:02-06:00 tag=AT-PMP-004417 type=ASSET zone=4W-CLEANUTIL event=ENTER conf=HIGH src=IR batt=64
2026-12-06T22:03:18-06:00 tag=B5502210 type=STAFF zone=KVED-TR2 event=BUTTON button=DURESS
```

Illustrative format. Delivery is usually a vendor API, message queue or a push into nurse call, middleware or a data warehouse; some vendors offer HL7 v2 for patient-flow milestones.

### 9.4 Use cases and their data

| Use case | Event signal | Watch out |
|---|---|---|
| Asset location and recall search | Last-seen zone per asset | Stale last-seen; tags removed during cleaning |
| Utilisation and par levels | Dwell in clean utility versus patient rooms | Pumps in rooms may be idle; combine with pump power or infusion events |
| Patient flow (clinics, periop, ED) | Patient tag enters exam room, provider badge enters same room | Patient-tag issuance compliance is rarely 100 percent |
| Automatic nurse-call presence | Staff badge enters the calling room | Badge not worn, room accuracy |
| Staff duress | Button press with location | False presses; security response time is the metric |
| Hand hygiene | Dispenser sensor near room entry and exit | Directly observed compliance is inflated by the Hawthorne effect compared with electronic monitoring |
| Infant protection and wander management | Tamper, exit chokepoint, door lock events | Must work during downtime; tests generate events |
| Contact tracing | Overlap of staff and patient tags in a zone | Proximity is not exposure |

### 9.5 Limits on tracking staff

Staff badges record where nurses are all shift. Many hospitals agree written limits (often with unions) that location data is not used for individual discipline or productivity ranking; check local policy before proposing a staff-level dashboard. Aggregate views (time at bedside by unit, steps walked per shift, time to respond) are the usual acceptable form.

## 10. Building and environmental systems that matter to care

The **building management system** (BMS, also building automation system) is run by facilities, uses protocols such as BACnet, Modbus and LonWorks, stores **trend logs** (a point sampled every few minutes or on change of value) and raises **alarms** to a facilities workstation and often to an on-call engineer. Many BMS and controller networks are flat, old and remotely supported by contractors: an operational-technology security problem that sits outside the clinical security team's usual view.

### 10.1 Isolation-room pressure

Airborne infection isolation rooms (AIIR, "negative-pressure rooms") must pull air in from the corridor. ASHRAE/ASHE Standard 170 (ventilation of health care facilities) sets, for design: negative pressure to the corridor with at least 12 total air changes per hour (2 of them outdoor air), and a minimum differential of 0.01 inch of water gauge (2.5 Pa), the same figure CDC's 2003 environmental infection-control guideline uses (the 0.01 figure is not re-checked here). Values are design criteria for the edition the jurisdiction adopted (2021 and 2025 editions are both in use), not running setpoints. Protective environment rooms (for immunocompromised patients) are positive. Rooms have a **room pressure monitor** at the door showing green or red, with an alarm after a short delay so that opening the door does not alarm. CDC guidance calls for daily checks of pressure while an AIIR is occupied (visual indicators such as smoke or flutter strips, or the continuous monitor), and infection prevention usually owns that log.

```
2026-12-06T23:41:00-06:00 point=4W.4130.AIIR.DP value=-0.0142 unit=inWC status=NORMAL
2026-12-06T23:46:00-06:00 point=4W.4130.AIIR.DP value=-0.0031 unit=inWC status=ALARM_LOW_DIFF alarm_delay_s=60
2026-12-06T23:46:00-06:00 point=AHU-07.EF-3.STATUS value=OFF status=ALARM
```

Reading it (illustrative): room 4130 lost its negative pressure at the same time exhaust fan EF-3 stopped. If ADT shows a patient on airborne precautions in 4130, this is an infection-prevention event, not a facilities ticket. Joining BMS points to rooms needs a point-to-room map that facilities usually keeps in a spreadsheet.

### 10.2 Operating rooms

ASHRAE 170 (2021 edition table, carried into 2025) sets operating rooms as positive pressure with at least 20 total air changes per hour (4 of them outdoor air), design temperature 68 to 75 F (20 to 24 C) and design relative humidity 20 to 60 percent. An addendum to the 2025 edition (approved September 2026, seen via search summary) keeps 20 air changes but notes the value is not scientifically settled and points to risk assessment before changing it, so expect "can we set back OR air changes overnight?" questions from facilities. Out-of-range humidity or temperature can delay or cancel cases (sterile supply packaging and some equipment have humidity limits), so the BMS trend for each OR is a valid explanation for first-case delays (`periop-ancillary-services.md`).

### 10.3 Medical gas

Oxygen, medical air, nitrous oxide, nitrogen, carbon dioxide and medical vacuum are piped from central sources. NFPA 99 (the Health Care Facilities Code) requires **master alarm panels** in at least two separate locations, one of them continuously staffed such as the switchboard or security office, for source conditions (changeover to reserve, low reserve or liquid level, main-line pressure 20 percent above or below normal operating pressure, medical-surgical vacuum at or below 12 inches of mercury), and **area alarm panels** at critical care units, ORs and similar areas for local line pressure. Check the edition the jurisdiction has adopted before quoting thresholds to a facilities audience. Zone valves let staff shut a section off in a fire.

```
2026-12-07T02:12:44-06:00 panel=MGA-MICU-01 gas=O2 signal=LOW_PRESSURE value=38psig normal=50-55 state=ALARM
2026-12-07T02:13:30-06:00 panel=MGM-ENG-01 gas=O2 signal=AREA_ALARM_MICU state=ALARM ack=FAC-ONCALL
```

Illustrative. During respiratory surges (as in 2020 to 2021) high oxygen flow strained some hospitals' bulk supply and vaporizers; bulk tank level telemetry and line pressure trends become capacity signals.

### 10.4 Refrigerators, freezers and storage temperatures

| Item | Required range | Authority |
|---|---|---|
| Refrigerated vaccines | 2 to 8 C (36 to 46 F) | CDC Vaccine Storage and Handling Toolkit |
| Frozen vaccines | -50 to -15 C (-58 to +5 F) | CDC toolkit (some vaccines have their own ultra-cold ranges) |
| Red blood cells | 1 to 6 C in storage | AABB standards, FDA |
| Platelets | 20 to 24 C with continuous gentle agitation | AABB |
| Frozen plasma | -18 C or colder | AABB, FDA |
| Medication refrigerators | 2 to 8 C | USP and manufacturer labelling |

CDC requires vaccine-for-children (VFC) providers to use digital data loggers with continuous monitoring, minimum and maximum display, and alarms. Hospitals use wireless temperature-monitoring systems across pharmacy, blood bank, lab, nutrition and unit medication refrigerators, logging every few minutes.

```
2026-12-07T03:20:00-06:00 sensor=TMP-5W-MEDFRIDGE-01 value=4.6C status=OK
2026-12-07T03:25:00-06:00 sensor=TMP-5W-MEDFRIDGE-01 value=8.4C status=HIGH
2026-12-07T03:55:00-06:00 sensor=TMP-5W-MEDFRIDGE-01 value=10.7C status=ALARM excursion_start=2026-12-07T03:25:00-06:00 alarm_delay_min=30 notified=PHARM-ONCALL
2026-12-07T05:10:00-06:00 sensor=TMP-5W-MEDFRIDGE-01 value=5.1C status=OK excursion_end=2026-12-07T04:45:00-06:00 peak=11.2C ack=E131004 note="door ajar, stock quarantined pending pharmacist review"
```

Illustrative format, readings every 5 minutes with most lines omitted. The excursion ran 80 minutes with a peak of 11.2 C; the pharmacist needs those two numbers, not the alarm time.

An excursion matters by **duration and peak**, not by one reading: pharmacy decides product by product whether stock is usable. Door-open spikes during morning medication passes are normal and are why alarms carry a delay (commonly 15 to 30 minutes, a local rule).

### 10.5 Emergency power

NFPA 99 and NFPA 110 require essential electrical systems to restore life-safety and critical branches within 10 seconds of a utility failure. Generators are load-tested monthly for at least 30 continuous minutes (The Joint Commission asks for 12 tests a year, 20 to 40 days apart), automatic transfer switches are exercised monthly, and at least once every 36 months each generator runs for at least 4 continuous hours (NFPA 110 for Level 1 systems, also a Joint Commission requirement). Values from memory, not re-checked against a specific edition. Monthly tests show up as a burst of transfer-switch events in the BMS and as brief device reboots on poorly protected circuits, which can create puzzling gaps in device data at the same time each month.

### 10.6 Elevators

Patient transport depends on elevators. Controllers and elevator monitoring systems log hall-call wait times, car out-of-service, door faults and **hospital emergency service** (a key-switch mode that captures a car for a code team or a critical transfer; distinct from fire service). A bed elevator out of service lengthens every transfer on its route; transport-request systems (`inpatient-flow-capacity.md`) show longer task times without saying why. Elevator data is often available only from the elevator contractor's portal.

### 10.7 Pneumatic tube

A pneumatic tube system (for example Swisslog TransLogic or Pevco) moves specimens, medications and blood products in carriers between stations. Each transaction logs carrier, from station, to station, send and arrival times, priority (STAT can jump the queue) and, for secure sends, who sent and who received by badge or PIN.

```
2026-12-06T14:52:07-06:00 txn=TT-88412093 from=ST-KVED-01 to=ST-LAB-CORE-02 prio=STAT carrier=C-0418 sent_by=B5502210 state=SENT
2026-12-06T14:53:41-06:00 txn=TT-88412093 state=ARRIVED transit_s=94
2026-12-06T15:20:12-06:00 system=TUBE zone=Z3 state=FAULT code=CARRIER_STUCK diverter=D-3-07
```

Illustrative. A tube fault in a zone serving the ED or ICU shows up minutes later as longer lab receipt times (collected-to-received intervals in `periop-ancillary-services.md`) and as runners. Some sites restrict blood bank products or certain specimens from the tube; tube speed can cause haemolysis in some systems, which shows up as rising haemolysed-specimen rates by sending station.

### 10.8 From building failure to clinical event

| Building event | First clinical effect | Where you see it |
|---|---|---|
| OR humidity or temperature out of range | First cases delayed or cancelled | BMS trend, OR case delay codes |
| Chiller failure | Imaging (MRI, CT) and data rooms overheat; scanners go down | BMS alarms, radiology downtime, imaging order backlog |
| Steam outage | Sterile processing cannot sterilise; tray shortages | BMS, sterile processing records, OR delays |
| Tube system zone fault | STAT lab results later | Tube log, lab receipt times |
| AIIR exhaust fan failure | Isolation patients unprotected | BMS plus ADT isolation status |
| Medical gas area alarm | Bedside oxygen at risk on a unit | Medical gas panel, respiratory therapy response |
| Elevator out of service | Slower transfers, longer boarding | Elevator log, transport task times |

## 11. Occupancy and busyness signals from the building

These help answer "is it busy?" where clinical systems are late or blind. Fuller treatment for the ED waiting room is in `ed-patient-flow.md`.

| Signal | What it counts | Caveats |
|---|---|---|
| Wi-Fi client counts by zone | Associated devices near access points | Randomised MAC addresses, staff devices, one person with several devices, people without phones; trend is useful, absolute counts are not |
| People counters and camera analytics | Entries and exits at doors | Privacy review; bidirectional counting errors at busy doors |
| Queue and kiosk systems | Tickets taken, called, served | Only where the site uses them (lab draw, pharmacy pickup, registration) |
| Parking counts | Cars in visitor lots | Lags arrivals; affected by events and weather |
| Elevator and tube activity | Transport and specimen volume | Proxies for hospital-wide activity |
| Cafeteria transactions | Visitors and staff on site | Shift-change and mealtime patterns dominate |

| Area | Best signal for "busy now?" | Useful second signal |
|---|---|---|
| ED waiting room | EHR tracking board (registered, not roomed) | Wi-Fi count in waiting zone, people counter at walk-in door |
| Clinic waiting room | Check-in and rooming events | RTLS patient tags if used |
| Lobby and main entrance | People counter | Wi-Fi counts |
| Outpatient pharmacy pickup | Queue system | Prescriptions ready but not picked up |
| Lab draw station | Queue tickets and specimen collection times | Wi-Fi |
| Imaging waiting | Exam check-in and start times | Wi-Fi |
| Cafeteria | Point-of-sale transactions | Wi-Fi |
| Parking | Gate or sensor counts | None better |

## 12. Data sources and logs

| Source | What it records | Message or event, key fields | Owner | Freshness |
|---|---|---|---|---|
| Monitor gateway (IHE DEC) | Numeric vitals | `ORU^R01`: PID-3, PV1-3, OBX-3 MDC code, OBX-5, OBX-6, OBX-14, OBX-18 device | Clinical engineering, IT | Every 1 to 5 min |
| Alarm feed (IHE ACM) | Alarm start, end, priority | `ORU^R40`: OBR-3 and OBR-29.2 (alert key), parameter, value, limits, OBX-8 priority and source, phase, inactivation state | Clinical engineering; nursing informatics owns what is routed | Real time |
| Central station export | All monitor alarms, full disclosure | Proprietary: bed, label, priority, start, end, ack | Clinical engineering, nursing | Batch export |
| Alarm-routing middleware | Delivery and response | Received, dispatched, delivered, accepted, escalated, cleared; staff ID, handset | Nursing informatics | Real time |
| Pump server | Pump events, library compliance | Program, start, stop, alarm, limit alert, auto-programming; pump ID, drug, care area, library version | Pharmacy, clinical engineering | Near real time when pumps are connected |
| Pump-EHR interoperability | Orders to pump, pump status back | `RGV^O15` (PIV), `ORU^R42` (IPEC) | IT, pharmacy | Real time |
| Nurse call | Calls, presence, cancels, escalations | Call ID, room, bed, type, priority, times, staff | Nursing informatics, facilities | Real time; reports often daily |
| RTLS | Tag location, buttons, battery | Tag, type, zone, enter, exit, confidence, button | RTLS programme (IT, facilities or nursing) | Seconds to minutes |
| CMMS | Assets, PM, work orders, recalls | Asset tag, model, serial, location, PM due and done | Clinical engineering | Updated on work |
| Device security platform and NAC | Inventory, risk, alerts, authentication | Device type, IP, MAC, OS, risk score, policy event | IT security | Near real time |
| BMS | Air handling, room pressure, temperature, humidity, power | Point name, value, unit, status, alarm | Facilities | Trend every few minutes; alarms real time |
| Medical gas panels | Source and line conditions | Panel, gas, signal, state | Facilities | Real time (often only on the panel) |
| Temperature monitoring | Fridge, freezer, room readings | Sensor, value, status, excursion, acknowledgement | Pharmacy, lab, facilities | Every few minutes |
| Tube system | Transactions and faults | Transaction, from, to, priority, sent, arrived, sender | Facilities, lab | Real time |
| Elevator monitoring | Calls, wait, out of service | Car, call, wait, fault, service mode | Facilities, contractor | Varies |
| Wi-Fi controller | Client counts by access point | AP, zone, client count | IT network | Minutes |

## 13. Metrics and benchmarks

| Metric | Precise definition | Computed from | Typical value or benchmark | Source |
|---|---|---|---|---|
| Alarms per bed per day | Alarm start events divided by monitored bed-days (state whether audible only) | Central export or ACM feed | 187 audible alarms per bed per day in five adult ICUs (published 2014) | Drew 2014 |
| False arrhythmia alarm share | False positives divided by annotated arrhythmia alarms | Annotated sample | 88.8 percent of 12,671 | Drew 2014 |
| Non-actionable alarm share | Alarms needing no intervention divided by all reviewed alarms | Annotated sample | About 72 to 99 percent false across studies; 85 to 99 percent not needing intervention | Literature range (attribution to Cvach 2012 unverified); Joint Commission Sentinel Event Alert 50 (2013) |
| Median time to accept alarm | Accepted minus dispatched | Middleware log | Local target, often under 60 s | Rule of thumb |
| Alarm escalation rate | Alarms escalated beyond tier 1 divided by dispatched | Middleware log | Varies widely | Local |
| Library compliance | Infusions programmed with the drug library divided by all infusions | Pump server | High-performing sites above 90 percent | Rule of thumb |
| Auto-programming rate | Infusions started from an EHR auto-program divided by all eligible infusions | Pump server, IPEC | Varies; adoption still growing | Rule of thumb |
| Pumps not checked in | Pumps with no server contact in 30 days divided by fleet | Pump server, CMMS | Should be low single digits | Rule of thumb |
| Pump utilisation at peak | Pumps infusing at the daily peak divided by fleet | Pump events | Often well under 50 percent of fleet | Rule of thumb |
| PM completion, high-risk | High-risk PMs done on time divided by due | CMMS | 100 percent required | The Joint Commission medical equipment FAQ (pre-2026 numbering EC.02.04.03) |
| Nurse call response time | Presence (or cancel, if no presence) minus placed, by call type | Nurse call log | Local targets; often a few minutes for routine | Rule of thumb |
| Calls per patient-day | Patient-originated calls divided by patient-days | Nurse call, ADT census | Varies by unit type | Local |
| Unanswered or escalated calls | Escalated beyond tier 1 divided by calls | Nurse call log | Local | Local |
| Asset search time | Time to locate a requested asset | RTLS, work orders | Minutes with RTLS | Rule of thumb |
| AIIR pressure compliance | Minutes with differential at or beyond the setpoint divided by occupied minutes | BMS, ADT isolation status | 100 percent target | ASHRAE 170; CDC |
| Temperature excursions | Count and duration of out-of-range periods per unit | Temperature monitoring | Zero unreported excursions | CDC, AABB |
| Tube transit time | Arrived minus sent, by route and priority | Tube log | About 1 to 3 minutes for a typical route | Rule of thumb |

## 14. Pitfalls and realism rules

1. **Never quote a response time without its definition.** Placed-to-answer, placed-to-presence and placed-to-cancel can differ by minutes.
2. **Presence by badge is not presence by person.** Badges left on lanyards at the station, shared, or not worn; IR needs line of sight.
3. **Missing end events.** Alarms and calls without a clear event must be closed by a rule (for example at patient discharge or after a timeout) and flagged, not dropped.
4. **Test and maintenance events.** Clinical engineering, nurse call technicians and infant-protection drills generate real-looking alarms, calls and tag events. Filter by test flags, service mode or known technician badges; a burst of code blue calls on one corridor at 10:00 is probably a test.
5. **Unit changes.** Temperatures in C versus F, pressures in inches of water versus pascals, gas pressures in psig and vacuum in inches of mercury. Mixed units in one sensor family are common after a system upgrade.
6. **Time zones and clocks.** Many device and BMS logs carry local time without an offset; the fall daylight-saving change duplicates an hour. KVMC examples use explicit `-0600`.
7. **Patient identity is joined, not native.** Device, nurse call and RTLS data reach a patient only through ADT at that time. Use the location at the event time, not today's location.
8. **Device data in the chart is the validated subset.** Unvalidated data may be gone.
9. **Alarm counts depend on configuration.** A unit that changes default limits or delays will show a step change; mark configuration changes on every trend.
10. **Do not rank individual staff.** Staff location and response data are sensitive and often limited by agreement; aggregate by unit and hour.
11. **Realistic volumes for synthetic data at KVMC (rule of thumb).** Monitor numerics to the EHR: one `ORU^R01` per associated bed per feed interval, each with 4 to 8 metric OBX rows plus container rows. With about 360 of the 420 monitors associated to a patient, a 1-minute feed is about 520,000 messages a day and a 5-minute feed about 104,000; check either against the 3.2 million system-wide HL7 messages a day in `reference-hospital.md` before you generate. Telemetry transmitters (180) often feed the EHR through the same gateway. Nurse calls: roughly 5 to 20 patient calls per patient-day on med-surg, fewer in ICU where staff are already in the room. RTLS: tens of thousands of zone changes per hour hospital-wide. Temperature: one reading per sensor every 5 to 15 minutes.
12. **Building data is often not in any central log.** Medical gas alarms may exist only on the panel, elevator data only in a contractor portal; ask before promising.

## 15. Use-case seeds

- Which monitors are sending data for patients ADT says are discharged? (Clinical engineering, nursing informatics; DEC feed joined to ADT.)
- Which ten alarm labels drive half of the alarm load on 5W telemetry, and what changed after the default SpO2 delay went to 15 seconds? (Alarm committee; central export or ACM.)
- How long do alarms wait before a nurse accepts them, by hour and unit? (Nurse manager; middleware log.)
- Are pumps running outside the drug library, and on which units? (Pharmacy; pump server.)
- Where are the 1,100 pumps right now, and which units are hoarding? (Clinical engineering, supply chain; RTLS plus pump events.)
- How quickly are bathroom and bed-exit calls answered at night, and does it relate to falls? (Chief nursing officer, falls committee; nurse call, bed exit, incident reports.)
- Did room 4130 hold negative pressure for the whole time an airborne-isolation patient was there? (Infection prevention; BMS joined with ADT isolation flags.)
- Which refrigerators had excursions this month and how long did they last? (Pharmacy, lab; temperature monitoring.)
- Did tube-system faults explain this morning's late STAT results from the ED? (Lab director; tube log and lab timestamps.)
- How busy is the main lobby and ED walk-in entrance right now compared with a typical Monday? (Operations; Wi-Fi counts, people counters.)
- Which networked devices run unsupported operating systems, and where are they? (CISO, clinical engineering; device security platform, CMMS.)
- How fast does security reach a staff duress press, by zone? (Security director; RTLS duress events and security dispatch.)

## 16. Sources

Opened for this file:

- [IHE Devices Technical Framework, Volume 2 (Rev. 11.0, 12 November 2026)](https://www.ihe.net/uploadedFiles/Documents/DEV/IHE_DEV_TF_Vol2.pdf): PCD-03 `RGV^O15`, PCD-04 `ORU^R40`, PCD-05 `ORA^R41`, PCD-06 and PCD-07 over WCTP, PCD-10 `ORU^R42^ORU_R01`; OBR-3 and OBR-29.2 alert identity; OBX-8 priority and source flags; event phase and inactivation-state values; ACM example E.3.1; MSH-21 profile identifiers.
- [NRC Health, 2025 Updated HCAHPS survey changes and crosswalk](https://nrchealth.com/wp-content/uploads/2024/08/2025-Updated-HCAHPS-Finalized-Survey-Changes-Overview-and-Crosswalk.pdf): call-button item removed, "help right away" item added.
- [Brightly (Siemens) note: Joint Commission Accreditation 360, 2026](https://www.assetmanagement.siemens.com/sites/default/files/file/2026-07/AMS_DS_HC_Accreditation360_2607-v2.pdf): Environment of Care and Life Safety merged into a Physical Environment chapter; NPSGs consolidated into National Performance Goals.

Seen only through search-result summaries (not opened; treat as second-hand):

- [Drew et al., PLOS ONE 2014 (PMC)](https://pmc.ncbi.nlm.nih.gov/articles/PMC4206416/) and [UCSF news release](https://www.ucsf.edu/news/2014/10/119601/hospital-logs-staggering-25-million-alarms-just-month).
- [FDA, Medical device recalls and early alerts](https://www.fda.gov/medical-devices/medical-device-safety/medical-device-recalls-and-early-alerts) and [FDA, Ivenix large-volume pump correction](https://www.fda.gov/medical-devices/medical-device-recalls-and-early-alerts/infusion-pump-correction-fresenius-kabi-issues-correction-ivenix-large-volume-infusion-pump).
- [NFPA 99 2023-cycle committee input report](https://docinfofiles.nfpa.org/files/AboutTheCodes/99/99_A2023_HEA_PIP_CIReport.pdf): master alarm thresholds and locations.
- [The Joint Commission FAQ: high-risk equipment maintenance](https://jointcommission.org/standards/standard-faqs/ambulatory/environment-of-care-ec/000001244).
- [FDA, Cybersecurity resources and guidance for manufacturers](https://www.fda.gov/medical-devices/medical-device-cybersecurity/cybersecurity-resources-medical-device-manufacturers-guidance-resources-and-faqs) and [Federal Register notice, 27 June 2025](https://www.govinfo.gov/content/pkg/FR-2025-06-27/html/2025-11669.htm): guidance revisions and section 524B.
- [ICU Medical: Plum Duo and LifeShield clearance (2023)](https://www.icumed.com/about-us/news/2023/icu-medical-receives-fda-clearance-for-plum-duo-infusion-pump-and-lifeshield-infusion-safety-software/) and [Plum Solo clearance (2025)](https://www.icumed.com/about-us/news/2025/icu-medical-introduces-its-new-category-of-infusion-devices-with-fda-clearances-of-plum-solo-and-plum-duo-precision-iv-pumps/).
- [ServiceNow completes Armis acquisition (2026)](https://newsroom.servicenow.com/press-releases/details/2026/ServiceNow-completes-Armis-acquisition-closing-the-gap-between-asset-visibility-and-cyber-risk/default.aspx) and [Axonius acquires Cynerio (2025)](https://www.axonius.com/newsroom/press-release/axonius-acquires-medical-device-security-specialist-cynerio).
- [ASHRAE 170-2021 addendum s](https://www.ashrae.org/file%20library/technical%20resources/standards%20and%20guidelines/standards%20addenda/170_2021_s_20250731.pdf) and [170-2025 addendum y](https://www.ashrae.org/file%20library/technical%20resources/standards%20and%20guidelines/standards%20addenda/170_2025_y_20260923.pdf): operating room and AII room rows.
- Cvach et al., Daily electrode change and effect on cardiac monitor alarms, *J Nurs Care Qual* 2013;28:265-271 (abstract via [scite.ai](https://scite.ai/authors/maria-cvach-1ZVw1W)).
- Nurse call product names via [Ascom Telligence 7 launch](https://www.ascom.com/north-america/news/region-news/us-news/ascom-launches-telligence-7-nurse-call-system-elevating-the-clinical-workflow-experience-with-new-capabilities/) and [Hillrom Voalte Nurse Call](https://www.hillrom.com/en/products/care-comms-nurse-call).

Not checked against a source, stated from working knowledge: WMTS bands, IEC 60601-1-8 priorities and colours, the ASHRAE 0.01 in. w.g. AIIR differential, CDC daily AIIR checks, CDC, AABB and USP temperature ranges, NFPA 110 generator testing, the Joint Commission 85 to 99 percent figure, BD Alaris and Baxter dates, RTLS vendor names. Verify before quoting any of these in front of the specialist who owns them.
