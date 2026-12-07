# Reference hospital: Kestrel Valley Medical Center (fictional)

> **When to read this:** whenever you need a concrete hospital to hang an example, scenario, workshop, sample log or dashboard on. Everything here is invented. Using one consistent fictional hospital keeps examples coherent across use cases, and guarantees no real organization or patient is ever implied.

Kestrel Valley Medical Center (KVMC) and its parent, Kestrel Valley Health (KVH), do not exist. The numbers were chosen to sit inside normal published ranges for a US tertiary community hospital, so anything you build on them will look plausible to hospital staff. Scale them (see "Scaling" at the end) when a scenario needs a smaller or larger site.

## Contents
1. The health system
2. KVMC at a glance
3. Emergency department layout and baseline
4. Inpatient units
5. Perioperative, imaging, lab, pharmacy
6. Workforce and technology footprint
7. Identifier and naming conventions (use these in every example)
8. HL7 conventions for examples
9. Rules for synthetic people and data
10. Scaling to other hospital sizes

## 1. The health system

Kestrel Valley Health (KVH): a not-for-profit integrated delivery network in the US Midwest. Time zone America/Chicago (UTC-6 standard, UTC-5 daylight).

| Code | Facility | Type | Staffed beds | ED visits / yr |
|---|---|---|---|---|
| KVMC | Kestrel Valley Medical Center | Flagship tertiary hospital, teaching affiliate, Level II trauma, thrombectomy-capable stroke center, STEMI receiving center, Level III NICU | 420 | 78,000 |
| KVN | Kestrel Valley North Hospital | Community hospital | 160 | 41,000 |
| KVL | Kestrel Valley Lakeside Hospital | Community hospital | 95 | 24,000 |
| KVP | Kestrel Valley Pine Ridge Hospital | Critical access hospital | 25 | 9,500 |

Also part of KVH: Kestrel Valley Medical Group (62 clinics, about 540 providers, about 1.9 million visits a year), six urgent care centers, one ambulatory surgery center (six ORs), home health and hospice.

One enterprise EHR instance serves all of KVH. The examples deliberately do not name the vendor; where vendor behaviour matters, a reference file says "Epic-style" or "Oracle Health-style" explicitly.

## 2. KVMC at a glance

| Measure | Value |
|---|---|
| Staffed beds (licensed) | 420 (465) |
| Average daily census / occupancy | about 357 / 85% (midday peaks above 92%) |
| Inpatient discharges per year | about 26,000 (average length of stay about 5.0 days) |
| Observation stays per year | about 7,500 |
| ED visits per year | 78,000 (about 214 a day, typical range 170 to 260) |
| Share of admissions that come through the ED | about 57% |
| Surgical cases per year | about 11,800 (about 46 per weekday) |
| Births per year | about 2,900 |
| Imaging exams per year | about 210,000 |
| Billable lab tests per year | about 2.6 million |

## 3. Emergency department layout and baseline

Point-of-care code `KVED`. 54 licensed treatment spaces plus surge hallway spaces.

| Area | Location codes | Count | Notes |
|---|---|---|---|
| Waiting room | `WR` | 64 chairs | A pseudo-location: patients registered and not yet roomed |
| Triage rooms | `TR1`-`TR3` | 3 | |
| Main ED rooms | `ED01`-`ED36` | 36 | Pod A 01-12, Pod B 13-24, Pod C 25-36 |
| Resuscitation / trauma bays | `RS1`-`RS4` | 4 | |
| Fast track | `FT1`-`FT8` | 8 | Low acuity; staffed 10:00-22:00 |
| Behavioral health rooms | `BH1`-`BH6` | 6 | |
| Hallway spaces | `H01`-`H10` | 10 | Only used when crowded; their use is itself a crowding signal |
| Results-pending lounge | `RP` | 12 recliners | Internal waiting for patients who no longer need a bed |

The observation unit (`CDU`, 16 beds) is a separate unit, not part of the ED count.

Baseline design parameters for the fictional ED (use these unless a scenario says otherwise):

| Parameter | Baseline |
|---|---|
| Arrival mode | 21% by ambulance, 79% walk-in |
| Triage acuity mix (ESI 1 / 2 / 3 / 4 / 5) | 1% / 17% / 49% / 28% / 5% |
| Disposition mix | discharged 76%, admitted 16%, observation 3%, left without being seen 2.8%, left against medical advice or eloped 1.2%, transferred 0.8%, died 0.2% |
| Median door-to-provider | 22 min |
| Median length of stay, discharged patients | 178 min |
| Median length of stay, admitted patients | 372 min (of which boarding about 148 min) |
| Pediatric share (under 18) | 14% |

## 4. Inpatient units

| Code | Unit | Staffed beds |
|---|---|---|
| `4W` | Medical-surgical | 32 |
| `4E` | Medical-surgical | 32 |
| `5N` | Acute care for elders / medical-surgical | 20 (semi-private) |
| `5W` | Telemetry | 30 |
| `5E` | Telemetry | 30 |
| `6W` | Orthopedics and neuro | 28 |
| `6E` | Oncology | 24 |
| `3W` | Surgical | 28 |
| `3E` | Progressive care (step-down) | 24 |
| `MICU` | Medical ICU | 16 |
| `SICU` | Surgical / trauma ICU | 12 |
| `CVICU` | Cardiovascular ICU | 12 |
| `LD` | Labor and delivery | 12 (plus 4 OB triage rooms, 2 OB ORs) |
| `2W` | Mother-baby | 24 |
| `NICU` | Neonatal ICU, Level III | 20 |
| `2E` | Pediatrics | 16 |
| `7N` | Inpatient behavioral health | 24 |
| `CDU` | Observation / clinical decision unit | 16 |
| `REHAB` | Inpatient rehabilitation | 20 |
| | **Total** | **420** |

Room and bed convention: a four-digit room number (floor, wing digit, two-digit room) and a bed letter. Unit 4W is rooms 4101-4132, all private (bed `A`). Unit 5N is rooms 5301-5310 with beds `A` and `B`. ICU rooms use a unit letter: `M01`-`M16`, `S01`-`S12`, `CV01`-`CV12`.

## 5. Perioperative, imaging, lab, pharmacy

- Operating rooms `OR01`-`OR14` (13 and 14 are hybrid / robotic), pre-op bays `PRE01`-`PRE20`, PACU bays `PACU01`-`PACU18`.
- Procedural: cath labs `CATH1`-`CATH2`, one electrophysiology lab, two interventional radiology suites, four endoscopy rooms.
- Imaging: three CT scanners (`CT1` is inside the ED), two MRI, six X-ray rooms plus five portables, five ultrasound rooms, two nuclear medicine cameras, one PET/CT, three mammography units.
- Laboratory: automated core lab, microbiology, blood bank, anatomic pathology.
- Pharmacy: central pharmacy plus OR and oncology satellites; 86 automated dispensing cabinets.

## 6. Workforce and technology footprint

| Item | Approximate count at KVMC |
|---|---|
| Employees | 3,600 |
| Registered nurses | 1,250 |
| Medical staff (including about 140 residents and fellows) | 720 |
| Networked medical devices | 6,800 |
| Infusion pumps | 1,100 |
| Bedside physiologic monitors / telemetry transmitters | 420 / 180 |
| Clinical workstations (of which workstations on wheels) | 4,300 (310) |
| Clinical mobile handhelds | 1,900 |
| Production interfaces on the integration engine (system-wide) | about 410 |
| HL7 v2 messages per day (system-wide) | about 3.2 million |

Other standing facts: an integration engine cluster called `KVIE` sits between the EHR and every ancillary system; clinicians sign in to shared workstations with a badge tap; the EHR client is delivered through virtual desktops.

## 7. Identifier and naming conventions (use these in every example)

| Thing | Convention | Example |
|---|---|---|
| Medical record number (MRN) | 8 digits, enterprise-wide, assigning authority `KVH` | `40718265` |
| Encounter / visit number | 10 digits beginning `31` | `3104458821` |
| Hospital account number | 11 digits beginning `7` | `70023318845` |
| Placer order number | `ORD` + 9 digits | `ORD884213907` |
| Lab accession | `L` + YYMMDD + 4-digit sequence | `L2612060187` |
| Imaging accession | modality + 10 digits | `CT2600041275` |
| Employee number | `E` + 6 digits | `E104532` |
| Network login | first initial + surname, lower case | `mokafor` |
| Clinical workstation | `KV-<unit>-WS<nnn>` | `KV-ED-WS014` |
| Workstation on wheels | `KV-<unit>-WOW<nn>` | `KV-4W-WOW07` |
| Automated dispensing cabinet | `ADC-<unit>-<nn>` | `ADC-4W-01` |
| Infusion pump | `PMP-` + 6 digits | `PMP-004417` |
| Bedside monitor | `MON-<unit>-<bed>` | `MON-MICU-08` |
| Staff badge | `B` + 7 digits | `B5501842` |

**Recurring cast (all invented).** These people keep the same identifiers in every reference file:

| Who | Identifiers | Role in the examples |
|---|---|---|
| Dana Halvorsen, female, born 17 March 1984 | MRN `40718265`, visit `3104458821`, account `70023318845` | The standing example patient: walks into the KVMC ED at 14:31 on Sunday 6 December 2026 |
| Grace Oyelaran, female, born 7 February 1951 | MRN `40925531`, visit `3104459107` | ED patient admitted to telemetry bed `5W^5114^A` on 6 December (`hl7v2-workflows.md`) |
| Maya Okafor | employee `E104532` | ED registrar (patient access) |
| ED triage nurse | login `mokafor`, badge `B5501842` | Signs in at ED workstations by badge tap |
| Irene Velasquez, RN | employee `E131406` | ED nurse |
| Ellen Nakashima, MD | employee `E118204` | ED physician |
| Samuel Abernathy, MD | employee `E120977` | Hospitalist |
| Priya Nair, MD | employee `E141207`, login `pnair` | Radiologist |

**One patient, several tellings.** Dana Halvorsen's identity and her 14:31 arrival are the same everywhere. What happens next differs from file to file, because each file tells the version that shows its own formats: `hl7v2-workflows.md` rooms her at 14:58 and discharges her at 17:28; `fhir-dicom-x12.md` and `sample-logs-realism.md` room her at 14:44, add a head CT and discharge her at 19:05; `health-it-landscape.md` follows an admission to 4W that evening. Treat each file's story as self-contained and do not merge timelines across files. The same holds for the format examples in the table above (order number, lab accession, imaging accession): a file may attach them to its own sample. When you build one dataset, pick one story and give every identifier exactly one owner (see `sample-logs-realism.md`).

## 8. HL7 conventions for examples

- Version 2.5.1; sending application and facility `EHR` and `KVMC`; receiving application and facility `KVIE` and `KVH`.
- Patient identifier: `40718265^^^KVH^MR`. Visit number in PV1-19, account number in PID-18.
- Assigned location (PV1-3) is unit, room, bed, facility: `4W^4117^A^KVMC`, `MICU^M08^A^KVMC`, `KVED^ED14^A^KVMC`, and for the waiting room `KVED^WR^^KVMC`.
- Timestamps are local time with an explicit offset, for example `20261206143207-0600`.
- Test patients carry the surname `ZZTEST`.

## 9. Rules for synthetic people and data

Real patient data never belongs in a workshop, demo or example. Make data that is realistic in shape and obviously fictional in identity:

- Invent names from a varied, ordinary pool. Never use a real public figure, and never copy a name out of a real log.
- Phone numbers use the reserved fictional range 555-0100 to 555-0199.
- Addresses use invented street names in the fictional city of Kestrel Valley. `MN` and a `55xxx` ZIP appear only as placeholders; no state law is implied.
- Clinician identifiers such as NPIs are invented and should fail the real check-digit test, so they can never collide with a real clinician.
- Label datasets as synthetic in their file name or header.

## 10. Scaling to other hospital sizes

Rules of thumb for resizing a scenario (they are approximations for building examples, not benchmarks):

- ED treatment spaces: about one per 1,400 to 1,600 annual visits.
- Daily ED arrivals: annual visits divided by 365, then varied by hour of day and day of week (see `ed-patient-flow.md`).
- Average daily census: staffed beds times occupancy; discharges per year are roughly census times 365 divided by average length of stay.
- Devices, workstations, staff and message volumes scale roughly with staffed beds; a critical access hospital has a far simpler footprint (often one unit, a small ED, no ICU).
