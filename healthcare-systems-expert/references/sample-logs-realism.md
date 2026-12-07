# Sample logs and the rules for realistic synthetic hospital data

> **When to read this:** before you write a sample log line, a demo dataset, a detection test fixture or a workshop handout. It gives one or two canonical synthetic samples per source type, all tied to the same two fictional patients at Kestrel Valley Medical Center (KVMC), and then the rules that make synthetic data believable: volume by hour and day, arrival patterns, identifier formats, timestamp habits, and the mess real feeds contain. Field-by-field meaning lives in the owning files named in each section; this file shows and connects.

## Contents
1. The 60-second mental model
2. The cast, the timeline and the join keys
3. HL7 v2: admission, transfer, order, result, acknowledgment
4. FHIR AuditEvent
5. EHR access log and workstation identity
6. Automated dispensing cabinet
7. Nurse call and real-time location
8. Infusion pump
9. Interface engine
10. Imaging archive: DICOM traffic and ATNA audit
11. Plain syslog
12. Data sources and logs
13. Volume by hour and day
14. Arrival patterns and durations
15. Identifier formats
16. Timestamps, time zones and clocks
17. Mess: what real data contains, and how much
18. What makes synthetic data look fake
19. Pre-flight checklist for a synthetic dataset
20. Use-case seeds
21. Sources

## 1. The 60-second mental model

- **Every source is an event stream about the same few things:** a patient (MRN), a visit (visit number), an order (placer number, accession), a person (employee number, login, badge), a device (pump, cabinet, monitor, workstation) and a place (unit, room, bed). Synthetic data is believable when those keys line up across sources and the times make physical sense.
- **Insiders check the story, not the syntax.** An interface analyst forgives a missing optional field; she does not forgive a result before its order, a nurse in two rooms at once, an ED with the same number of arrivals at 04:00 as at 11:00, or a transfer that never cancels.
- **Real data is dirty in specific ways.** Update chatter, duplicates, out-of-order delivery, back-timed entries, test patients, merges, corrected results, mixed clocks and downtime catch-up bursts. A clean dataset reads as fake to anyone who has worked a feed. Decide how much dirt to add (section 17) and say so.
- **Formats come in three grades.** Standard (HL7 v2, FHIR, DICOM, syslog): get every field position right. Publicly documented vendor formats: rare in this file. Vendor-proprietary (cabinets, pumps, nurse call, RTLS, EHR access logs, engine logs): the samples here are *illustrative* shapes, labelled as such; never present them as a vendor's export.
- **Everything below is synthetic.** People, identifiers and hosts follow `reference-hospital.md`. Never paste a real log line into a sample, even "anonymised".

## 2. The cast, the timeline and the join keys

Two fictional ED patients on Sunday 6 December 2026 (Central Standard Time, UTC-6). Dana Halvorsen is the standing example used across the skill (see `fhir-dicom-x12.md` section 2); Ruben Ashworth is introduced here for the admission story, with his own identifiers.

| Who | MRN | Visit | Account | Story |
|---|---|---|---|---|
| Dana Halvorsen, F, born 17 Mar 1984 | `40718265` | `3104458821` | `70023318845` | Walk-in 14:31 after fainting and striking her head; registrar types "Chest pain"; roomed `ED14` 14:44; CT head on `CT1`; discharged home 19:05 |
| Ruben Ashworth, M, born 11 Jun 1957 | `40733519` | `3104459342` | `70023320417` | Ambulance 16:18 with chest pain; `ED27`; troponin high; admit decision 18:02; heparin started while boarding; moves to telemetry `5W^5118^A` at 21:02 |

Staff (all invented): registrar Maya Okafor `E104532`; ED triage nurse with login `mokafor` (badge `B5501842`, as in `audit-identity-privacy.md` section 7); ED nurses Tomasz Reyes `E127744` (badge `B5503917`) and Lena Fairholm `E129903`; ED physician Hana Whitcombe `E133019`; hospitalist Kofi Mensah-Lund `E128860`; patient-access clerk Corey Banks `E119240`; telemetry nurse Priya Castellanos `E131582` (login `pcastellanos`, badge `B5504466`); radiologist Priya Nair `E141207` (PACS login `pnair`). Two M. Okafors share the login pattern: by the collision rule in section 15 the registrar's login would be `mokafor2`. The other reference files give these identifiers the same owners (see the cast in `reference-hospital.md` section 7); inside one dataset give each login and badge exactly one owner. Room numbers on `5W` follow the 51xx pattern used in `hl7v2-workflows.md`; room 5114 is already occupied by Grace Oyelaran from 16:54 that day, so Ruben goes to 5118.

Ruben's afternoon across sources (abbreviated; full samples follow):

| Time | System | Event | Join key that links it |
|---|---|---|---|
| 16:18 | EHR registration | ADT^A04, PV1-3 `KVED^ED27^A^KVMC` (ambulance patients skip `WR`) | PID-3, PV1-19 |
| 16:29 | Cabinet `ADC-ED-03` | REMOVE aspirin, non-profiled ED cabinet | patient MRN, visit |
| 16:31 | EHR then LIS | Troponin collected; ORM^O01 sent 16:27 | placer `ORD884215530` |
| 17:12 | LIS, engine | ORU^R01 final, high troponin; engine ACKs | accession `L2612062148` |
| 18:02 | EHR | ADT^A06 (variant A: class E to I, still in `ED27`) | PV1-19 |
| 18:41 | Pump `PMP-005132` | Auto-programmed heparin, care area `ADULT-ED` | order `ORD884215902` |
| 20:58 to 21:06 | Pump, RTLS | Pump on battery for transport; tag enters `5W-5118` | device ID, zone |
| 21:02 | EHR | ADT^A02 to `5W^5118^A^KVMC`, PV1-6 `KVED^ED27^A^KVMC` | PV1-19 |
| 23:41 | Nurse call, RTLS | Routine call; nurse badge enters room 2 min 53 s later | room, badge |

Join-key traps to build into realistic data: the cabinet and the pump know the order or the patient only through the EHR's feed at that time; nurse call and RTLS know only rooms and badges, so the patient comes from the ADT location at that moment; the EHR logs the virtual desktop, not the physical workstation (section 5); the lab knows the accession, the EHR the placer number, and only the ORC-2/ORC-3 pair links them; and the radiologist's PACS login (`pnair`) is not the employee number. Full treatment: `audit-identity-privacy.md`, `health-it-landscape.md`.

## 3. HL7 v2: admission, transfer, order, result, acknowledgment

Conventions (`reference-hospital.md` section 8): version 2.5.1, sender `EHR`/`KVMC`, receiver `KVIE`/`KVH`, local time with offset, MRN in PID-3, account in PID-18, visit in PV1-19. One segment per line here; on the wire each segment ends with a carriage return. Field tables: `hl7v2-reference.md`. Message sequences and site variants: `hl7v2-workflows.md`.

### 3.1 Registration (A04): Dana enters the waiting room

The canonical message, unchanged from `hl7v2-reference.md` section 5:

```
MSH|^~\&|EHR|KVMC|KVIE|KVH|20261206143207-0600||ADT^A04^ADT_A01|KVMC2026120614320700441|P|2.5.1|||AL|NE
EVN|A04|20261206143207-0600|||E104532^Okafor^Maya^^^^^^KVH|20261206143112-0600|KVMC
PID|1||40718265^^^KVH^MR||Halvorsen^Dana^R^^^^L||19840317|F||2106-3^White^CDCREC|218 Larkspur Ln^^Kestrel Valley^MN^55012^USA^H||^PRN^CP^^^555^5550142|||M^Married^HL70002||70023318845^^^KVH^AN||||2186-5^Not Hispanic or Latino^CDCREC
PV1|1|E|KVED^WR^^KVMC|E||||||EMR||||1|||||3104458821^^^KVH^VN|||||||||||||||||||||||||20261206143112-0600
PV2|||^Chest pain
```

EVN-6 (14:31:12) is arrival, EVN-2 and MSH-7 (14:32:07) are when the registrar saved it. PV1-3.2 `WR` is the waiting-room pseudo-location. PV2-3 says "Chest pain" although Dana fainted: the registrar's free-text complaint often differs from triage's, which is realistic and is why chief-complaint analytics use the triage field, not PV2-3.

### 3.2 Rooming (A02): Dana leaves the waiting room

```
MSH|^~\&|EHR|KVMC|KVIE|KVH|20261206144431-0600||ADT^A02^ADT_A02|KVMC2026120614443100502|P|2.5.1|||AL|NE
EVN|A02|20261206144431-0600|||E127744^Reyes^Tomasz^^^^^^KVH|20261206144400-0600|KVMC
PID|1||40718265^^^KVH^MR||Halvorsen^Dana^R^^^^L||19840317|F||||||||||70023318845^^^KVH^AN
PV1|1|E|KVED^ED14^A^KVMC|E||KVED^WR^^KVMC||||EMR|||||||||3104458821^^^KVH^VN
```

PV1-3 is the new location, PV1-6 the old one. Wait time in the waiting room is EVN-6 of this message minus EVN-6 of the A04: 12 min 48 s. At sites that room by A08 instead, the same change arrives as an A08 with a new PV1-3 and no PV1-6 (`hl7v2-workflows.md` section 4). PID is trimmed here for brevity; most production ADT feeds repeat the full demographic snapshot on every message, which is why a generator that sends PID-3 alone on transfers looks thin.

### 3.3 Admission while in the ED (A06, site variant A): Ruben becomes an inpatient and starts boarding

```
MSH|^~\&|EHR|KVMC|KVIE|KVH|20261206180544-0600||ADT^A06^ADT_A06|KVMC2026120618054400871|P|2.5.1|||AL|NE
EVN|A06|20261206180544-0600|||E119240^Banks^Corey^^^^^^KVH|20261206180200-0600|KVMC
PID|1||40733519^^^KVH^MR||Ashworth^Ruben^J^^^^L||19570611|M||||||||||70023320417^^^KVH^AN
PV1|1|I|KVED^ED27^A^KVMC|E|||E128860^Mensah-Lund^Kofi^^^^MD|||MED|||||||||3104459342^^^KVH^VN|||||||||||||||||||||||||20261206161800-0600
```

PV1-2 changes from `E` to `I` while PV1-3 stays `KVED^ED27`: an inpatient located in the ED is a boarder. PV1-7 (attending) is now the hospitalist and PV1-10 the service; some builds also fill PV1-17 (admitting doctor). PV1-44 still holds the 16:18 ED arrival, as in the canonical variant-A sequence, so the admit moment is EVN-6 (18:02); other sites reset PV1-44 to the inpatient admit time, so profile it before computing stays. At variant-B sites the same moment is a new A01 with a new visit number, or nothing at all until the patient reaches the unit (`hl7v2-workflows.md` section 8.2).

### 3.4 Transfer to the unit (A02): boarding ends

```
MSH|^~\&|EHR|KVMC|KVIE|KVH|20261206210547-0600||ADT^A02^ADT_A02|KVMC2026120621054701044|P|2.5.1|||AL|NE
EVN|A02|20261206210547-0600|||E131582^Castellanos^Priya^^^^^^KVH|20261206210200-0600|KVMC
PID|1||40733519^^^KVH^MR||Ashworth^Ruben^J^^^^L||19570611|M||||||||||70023320417^^^KVH^AN
PV1|1|I|5W^5118^A^KVMC|E||KVED^ED27^A^KVMC|E128860^Mensah-Lund^Kofi^^^^MD|||MED|||||||||3104459342^^^KVH^VN
```

Boarding is 18:02 to 21:02, 180 minutes (KVMC baseline median about 148). The receiving nurse documented the arrival 3 min 47 s after it happened (EVN-6 versus EVN-2), a normal documentation lag.

### 3.5 Order (ORM^O01): Dana's CT head

```
MSH|^~\&|EHR|KVMC|KVIE|KVH|20261206145812-0600||ORM^O01^ORM_O01|KVMC2026120614581200533|P|2.5.1|||AL|NE
PID|1||40718265^^^KVH^MR||Halvorsen^Dana^R^^^^L||19840317|F||||||||||70023318845^^^KVH^AN
PV1|1|E|KVED^ED14^A^KVMC||||||||||||||||3104458821^^^KVH^VN
ORC|NW|ORD884213907|||||^^^^^S||20261206145812-0600|||E133019^Whitcombe^Hana^^^^MD
OBR|1|ORD884213907||CTHEADWO^CT HEAD WO CONTRAST^L||||||||||||E133019^Whitcombe^Hana^^^^MD|||||||||||||||^Syncope with head strike
```

ORC-1 `NW` new order, ORC-2 placer number, ORC-7.6 `S` stat priority, ORC-9 time signed, ORC-12 and OBR-16 ordering provider, OBR-4 a local procedure code (`^L`), OBR-31 reason for study. No filler number yet: the radiology information system assigns the accession `CT2600041275` and returns it in ORC-3/OBR-3 (and, in IHE-style imaging feeds, OBR-18).

### 3.6 Results (ORU^R01): Dana's CT report and Ruben's troponin

```
MSH|^~\&|RAD|KVMC|KVIE|KVH|20261206154822-0600||ORU^R01^ORU_R01|RAD2612060004417|P|2.5.1
PID|1||40718265^^^KVH^MR||Halvorsen^Dana^R^^^^L||19840317|F||||||||||70023318845^^^KVH^AN
PV1|1|E|KVED^ED14^A^KVMC||||||||||||||||3104458821^^^KVH^VN
ORC|RE|ORD884213907|CT2600041275
OBR|1|ORD884213907|CT2600041275|CTHEADWO^CT HEAD WO CONTRAST^L|||20261206150902-0600|20261206151217-0600||||||||||CT2600041275||||20261206154815-0600||CT|F|||||||E141207&Nair&Priya
OBX|1|TX|IMP^Impression^L||No acute intracranial abnormality.||||||F|||20261206154815-0600
```

OBR-7 and OBR-8 are exam start and end (they match the scanner's DICOM traffic in section 10), OBR-18 the accession, OBR-22 report signed (15:48:15), OBR-24 `CT`, OBR-25 `F` final, OBR-32 the reading radiologist. Report text travels as `TX` or `FT` lines and is full of PHI risk; codes in OBX-3 for report sections are usually local.

```
MSH|^~\&|LIS|KVMC|KVIE|KVH|20261206171204-0600||ORU^R01^ORU_R01|LB2612060021407|P|2.5.1
PID|1||40733519^^^KVH^MR||Ashworth^Ruben^J^^^^L||19570611|M||||||||||70023320417^^^KVH^AN
PV1|1|E|KVED^ED27^A^KVMC||||||||||||||||3104459342^^^KVH^VN
ORC|RE|ORD884215530|L2612062148
OBR|1|ORD884215530|L2612062148|TROPHS^TROPONIN I HS^L|||20261206163100-0600|||||||20261206164400-0600||E133019^Whitcombe^Hana^^^^MD||||||20261206171158-0600||CH|F
OBX|1|NM|89579-7^Troponin I.cardiac [Mass/volume] in Serum or Plasma by High sensitivity method^LN||212|ng/L|0-16|H|||F|||20261206163100-0600
```

OBR-7 collection 16:31, OBR-14 received in lab 16:44, OBR-22 released 17:11:58: collection-to-receipt 13 minutes (transport), receipt-to-result 28 minutes. OBX-3 carries LOINC `89579-7`, high-sensitivity cardiac troponin I mass concentration, example unit ng/L (system `LN`); OBX-5 the value; OBX-7 a reference range that is assay-specific and often sex-specific (the `0-16` here is illustrative, not a particular assay's cut-off; male limits are usually higher than female ones); OBX-8 `H`. Many sites send a local code in OBX-3 and the LOINC only in a second component triplet, or not at all. Whether an elevated troponin is flagged critical (`HH`) and phoned is local policy. Preliminary, critical and corrected sequences: `hl7v2-workflows.md` section 8.4.

### 3.7 Acknowledgment

```
MSH|^~\&|KVIE|KVH|LIS|KVMC|20261206171204-0600||ACK^R01^ACK|KVIE0000931876|P|2.5.1
MSA|AA|LB2612060021407
```

MSA-1 `AA` accepted (`AE` error, `AR` reject), MSA-2 echoes the original MSH-10. The sender and receiver swap places in MSH-3 to MSH-6. If an ACK is lost, the sender resends the same MSH-10: that is where most duplicates come from.

## 4. FHIR AuditEvent

R4 shape for an API search by a SMART app, trimmed from `fhir-dicom-x12.md` section 5.2 (read that section for every element):

```json
{
  "resourceType": "AuditEvent",
  "type": { "system": "http://terminology.hl7.org/CodeSystem/audit-event-type", "code": "rest" },
  "subtype": [{ "system": "http://hl7.org/fhir/restful-interaction", "code": "search-type" }],
  "action": "E",
  "recorded": "2026-12-06T15:52:03.802-06:00",
  "outcome": "0",
  "agent": [
    { "who": { "reference": "Practitioner/eP7wq2Lk0dXs" }, "altId": "mokafor", "requestor": true },
    { "who": { "display": "kv-ed-sepsis-app" }, "requestor": false,
      "network": { "address": "10.40.12.77", "type": "2" } }
  ],
  "source": { "observer": { "display": "fhir.kvhealth.example" } },
  "entity": [
    { "what": { "reference": "Patient/eKV7Qm3xT0aZ1" },
      "type": { "system": "http://terminology.hl7.org/CodeSystem/audit-entity-type", "code": "1" },
      "role": { "system": "http://terminology.hl7.org/CodeSystem/object-role", "code": "1" } }
  ]
}
```

Realism rules: FHIR logical ids are opaque (`eKV7Qm3xT0aZ1`) and never embed the MRN or a login; `recorded` has milliseconds and an offset; R5 renamed `type` and `subtype` to `category` and `code` and restructured `outcome`, so say which release a sample uses. Most EHRs write AuditEvent only for API traffic; chart access by clinicians lives in the proprietary access log (next section).

## 5. EHR access log and workstation identity

One clinician's tap-in, from `audit-identity-privacy.md` section 7 (illustrative shapes; vendor fields differ):

```
2026-12-06T14:52:17-06:00 kv-sso01 SSO: event=badge_tap result=success user=mokafor badge=B5501842 host=KV-ED-WS014 method=prox+pin action=fast_user_switch prev_user=jlindgren
2026-12-06T14:52:19-06:00 kv-vdi-ctl02 VDI: event=session_reconnect user=mokafor session=EHR-PRD-1188 client_name=KV-ED-WS014 vm=KVVDI-EHR-0412
2026-12-06T14:52:31-06:00 kv-ehr-sec EHR-SEC: event=LOGIN result=success user=mokafor dept=KVMC_ED workstation=KVVDI-EHR-0412 client=KV-ED-WS014
2026-12-06T14:53:02-06:00 kv-ehr-sec EHR-SEC: event=CHART_OPEN user=mokafor mrn=40718265 enc=3104458821 activity=Triage workstation=KVVDI-EHR-0412
```

A reporting-database extract of the same access log usually looks tabular (illustrative column names):

```
ACCESS_INSTANT,USER_ID,USER_ROLE,LOGIN_DEPT,WORKSTATION,PAT_MRN,ENC_ID,ACTION,OBJECT_ID
2026-12-06 14:53:02,mokafor,RN-ED,KVMC_ED,KVVDI-EHR-0412,40718265,3104458821,Chart Opened,
2026-12-06 14:53:40,mokafor,RN-ED,KVMC_ED,KVVDI-EHR-0412,40718265,3104458821,Flowsheet Viewed,FS-TRIAGE
2026-12-06 14:55:11,mokafor,RN-ED,KVMC_ED,KVVDI-EHR-0412,40718265,3104458821,Flowsheet Edited,FS-TRIAGE
2026-12-06 21:04:58,pcastellanos,RN-TELE,KVMC_5W,KVVDI-EHR-0388,40733519,3104459342,Chart Opened,
```

Note the extract's timestamp has no offset (local time assumed), the workstation is the virtual machine, and one triage produces several rows. The telemetry nurse opens Ruben's chart at 21:04:58, before her arrival entry is committed at 21:05:47 (the A02's EVN-2 in section 3.4): access rows must precede the documentation they produce. Dana's triage is charted at 14:53, after she was roomed at 14:44: when a room is free the triage nurse often completes triage at the bedside, so triage time can follow rooming time (`ed-patient-flow.md` section 2). Realistic density: a single physician chart review emits 50 to 200 rows; a hospital this size writes millions a day (`audit-identity-privacy.md` section 3.4, rule of thumb). Normal charts per shift by role are in that file's section 8; use them to size each user's day.

## 6. Automated dispensing cabinet

Illustrative transaction shape from `periop-ancillary-services.md` section 13, applied to Ruben at a non-profiled ED cabinet (the ED allows removal before pharmacist verification because a provider is present):

```
2026-12-06T16:29:12-06:00 station=ADC-ED-03 txn_id=88119702 type=REMOVE user=E129903 auth=FINGER patient_mrn=40733519 visit=3104459342 order=NONE med_id=ASA81C med="aspirin 81 mg chewable tab" qty=4 unit=EA drawer=1 pocket=B2 override=N
2026-12-06T16:52:40-06:00 station=ADC-ED-03 txn_id=88119788 type=REMOVE user=E129903 auth=FINGER patient_mrn=40733519 visit=3104459342 order=ORD884215561 med_id=FENT100 med="fentaNYL 100 mcg/2 mL vial" qty=1 unit=EA drawer=4 pocket=A3 expected_before=9 blind_count=9 after=8 override=N
2026-12-06T16:55:06-06:00 station=ADC-ED-03 txn_id=88119801 type=WASTE user=E129903 witness=E127744 patient_mrn=40733519 visit=3104459342 order=ORD884215561 med_id=FENT100 waste_qty=50 waste_unit=mcg linked_txn=88119788
```

Reading: the controlled-substance removal carries a blind count; 50 mcg given, 50 mcg wasted within three minutes with a second nurse as witness, so removed = given + wasted balances. The reconciliation against the eMAR and the diversion patterns (late wastes, same witness, removals for patients just discharged) are in `periop-ancillary-services.md` sections 13 and 17. Transaction-type names are vendor-specific: never present this as a Pyxis or Omnicell export.

Realism: cabinet activity peaks around the scheduled medication passes (09:00 and 21:00 at most sites) and around shift change; during an ADT or order-interface outage, temporary-patient and override transactions rise and must not be read as diversion (`health-it-landscape.md` section 7).

## 7. Nurse call and real-time location

Illustrative shapes from `devices-nursecall-rtls.md` sections 8.3 and 9.3. Ruben presses the call button on 5W just before midnight; his nurse's badge is seen entering the room:

```
call_id=NC-5W-2612060377 unit=5W room=5118 bed=A type=NORMAL prio=ROUTINE placed=2026-12-06T23:41:09-06:00 routed_to=E131582(RN)
call_id=NC-5W-2612060377 event=PRESENCE badge=B5504466 at=2026-12-06T23:44:02-06:00 source=RTLS
call_id=NC-5W-2612060377 event=CANCELLED at=2026-12-06T23:44:02-06:00 by=PRESENCE duration_s=173
```

```
2026-12-06T21:03:40-06:00 tag=AT-PMP-005132 type=ASSET zone=5W-5118 event=ENTER conf=HIGH src=IR batt=71
2026-12-06T23:44:02-06:00 tag=B5504466 type=STAFF zone=5W-5118 event=ENTER conf=HIGH src=IR batt=81
2026-12-06T23:49:37-06:00 tag=B5504466 type=STAFF zone=5W-5118 event=EXIT dwell_s=335
```

Response time here is placed-to-presence, 173 seconds; always state which definition you use. The patient's identity is never in these streams: it comes from the ADT location at 23:41 (Ruben has been in `5W^5118^A` since 21:02). Realism: routine calls should not all escalate; badges sometimes miss presence (line of sight), so some calls are cancelled at the station with no badge event; nurse calls run roughly 5 to 20 patient calls per patient-day on medical-surgical units, fewer in ICUs (rule of thumb, `devices-nursecall-rtls.md` section 14).

## 8. Infusion pump

Illustrative pump event history (shape from `devices-nursecall-rtls.md` section 5.1). Heparin auto-programmed for Ruben while boarding, then carried to 5W:

```
2026-12-06T18:41:05-06:00 PMP-005132 ch=A evt=AUTOPROG_RECEIVED order=ORD884215902 drug="heparin 25,000 units/250 mL" dose=12 units/kg/h wt=80.0kg rate=9.6mL/h
2026-12-06T18:41:31-06:00 PMP-005132 ch=A evt=AUTOPROG_ACCEPTED by=E129903 lib=KVH-2026.11 care_area=ADULT-ED
2026-12-06T18:41:36-06:00 PMP-005132 ch=A evt=START rate=9.6mL/h vtbi=250mL
2026-12-06T20:58:12-06:00 PMP-005132 evt=POWER source=BATTERY batt=96
2026-12-06T21:06:47-06:00 PMP-005132 evt=POWER source=AC batt=95
```

The arithmetic is checkable and must be: 25,000 units in 250 mL is 100 units/mL; 12 units/kg/h for 80 kg is 960 units/h, so 9.6 mL/h. The battery interval (20:58 to 21:06) is the transport, and it brackets the A02 time of 21:02: a nice cross-check between device and ADT data. The care area stays `ADULT-ED` after the move unless a nurse changes it, a real-world finding (wrong care area, wrong limits). The clinician on an auto-program comes from the EHR scan; manual programs usually carry no user at all. Dosing here is a data example, not clinical guidance.

## 9. Interface engine

Illustrative engine log for Ruben's troponin result (format generic; every engine product differs). The outbound copy to the EHR times out once and is resent, which produces a duplicate downstream:

```
2026-12-06 17:12:04.311 INFO  [LIS_ORU_IN] Received ctrlId=LB2612060021407 type=ORU^R01 bytes=1874 from=10.40.14.22:52344
2026-12-06 17:12:04.316 INFO  [LIS_ORU_IN] Sent ACK AA ctrlId=KVIE0000931876 for=LB2612060021407
2026-12-06 17:12:04.402 INFO  [LIS_ORU_OUT_EHR] Sent ctrlId=LB2612060021407 awaiting ACK
2026-12-06 17:13:04.405 WARN  [LIS_ORU_OUT_EHR] ACK timeout after 60000 ms ctrlId=LB2612060021407 attempt=1
2026-12-06 17:13:04.690 INFO  [LIS_ORU_OUT_EHR] Resending ctrlId=LB2612060021407 attempt=2
2026-12-06 17:13:05.012 INFO  [LIS_ORU_OUT_EHR] ACK AA received ctrlId=LB2612060021407
```

Whether the engine keeps the original MSH-10 on the outbound copy or stamps its own is a per-channel setting; here it passes the original through. The EHR may have filed the first copy before its ACK was lost, so de-duplicate on MSH-10 plus sender, then on content. Outage signatures (queue depth climbing, oldest-message age growing, errored count staying at zero) and the channel statistics table are in `health-it-landscape.md` section 7.

## 10. Imaging archive: DICOM traffic and ATNA audit

Dana's CT on the ED scanner, in the style of the open-source dcm4chee archive log (illustrative; abridged from `fhir-dicom-x12.md` section 7.2):

```
2026-12-06 15:06:41,219 INFO  [org.dcm4che3.net.Dimse] KVMC_CT1->KVPACS(5521) << 1:C-FIND-RQ[pcid=1, prior=0, cuid=1.2.840.10008.5.1.4.31 - Modality Worklist Information Model - FIND]
2026-12-06 15:06:41,388 INFO  [org.dcm4che3.net.Dimse] KVMC_CT1->KVPACS(5521) >> 1:C-FIND-RSP[pcid=1, status=0H]
2026-12-06 15:09:02,550 INFO  [org.dcm4che3.net.Dimse] KVMC_CT1->KVPACS(5530) << 1:N-CREATE-RQ[pcid=1, cuid=1.2.840.10008.3.1.2.3.3 - Modality Performed Procedure Step SOP Class]
2026-12-06 15:12:17,904 INFO  [org.dcm4che3.net.Dimse] KVMC_CT1->KVPACS(5534) << 37:C-STORE-RQ[pcid=3, prior=0, cuid=1.2.840.10008.5.1.4.1.1.2 - CT Image Storage, iuid=2.25.3307...]
2026-12-06 15:12:17,911 INFO  [org.dcm4che3.net.Dimse] KVMC_CT1->KVPACS(5534) >> 37:C-STORE-RSP[pcid=3, status=0H]
```

Worklist query at 15:06, procedure step started 15:09:02 (the OBR-7 of the report in section 3.6), images stored from about 15:09 to 15:14 (the line shown is the 37th C-STORE on its association, at the 15:12:17 exam end in OBR-8; the last images can land after the exam end). Realism: a CT study produces hundreds to thousands of C-STORE operations, one per image, so DICOM traffic dwarfs HL7 traffic in line count; the archive's ATNA audit record of the radiologist opening the study (syslog over TLS, XML payload) is shown in full in `audit-identity-privacy.md` section 4.2, at 15:42:09 by `pnair` from `KV-RAD-WS022`. The DICOM date and time tags carry local time with no offset unless the optional Timezone Offset From UTC attribute is filled.

## 11. Plain syslog

Infrastructure under the clinical systems speaks ordinary syslog. Two dialects coexist, and the difference matters for parsing:

```
<86>1 2026-12-06T22:14:03.418-06:00 kvie-node02 sshd 30117 - - Accepted publickey for kvieadm from 10.40.8.15 port 52211 ssh2
<131>1 2026-12-06T22:14:09.002-06:00 kvie-node02 kvie-engine 4412 - - channel=EHR_ADT_OUT_ADC state=STOPPED reason="connection refused 10.40.12.31:6661"
Dec  6 22:15:40 kv-pacs01 kernel: XFS (sdb1): metadata I/O error in "xfs_trans_read_buf_map" at daddr 0x1d40 len 8 error 5
```

The first two are RFC 5424: `<PRI>` is facility times 8 plus severity (`<86>` = authpriv, informational; `<131>` = local0, error), then version `1`, an ISO timestamp with offset, host, app name, process ID, message ID and structured data (`-` when absent). The third is the older BSD style (RFC 3164) as it lands in a file (on the wire it starts with a `<PRI>` too), which many appliances and older hosts still send: no year, no time zone, single-digit day padded with a space. A collector that assumes UTC for it shifts the event six hours; one that assumes the current year breaks every New Year's Eve. Realism: syslog volume is dominated by network gear, Windows event forwarding and authentication, not by clinical applications; a hospital SOC's view of clinical systems is mostly this layer (`cybersecurity-downtime.md` section 15).

## 12. Data sources and logs

| Source | What it records | Format and key fields | Owner | Freshness | Format grade |
|---|---|---|---|---|---|
| ADT feed | Registration, admit, transfer, discharge, updates | HL7 v2 ADT; PID-3, PV1-2, PV1-3, PV1-19, EVN-2, EVN-6 | EHR team, interface team | Seconds | Standard |
| Orders and results | Order lifecycle, results, reports | HL7 v2 ORM/OML/ORU; ORC-1, ORC-2, ORC-3, OBR-7, OBR-22, OBR-25, OBX-3/5/8/11 | Interface team, lab and radiology systems | Seconds to minutes | Standard |
| FHIR API audit | API reads, searches, exports | AuditEvent; agent, entity, action, outcome, recorded | EHR or API platform team | Real time to daily export | Standard |
| EHR access log | Every chart access by every user | Proprietary; user, role, department, workstation, MRN, encounter, action | Privacy office, EHR security | Near real time (security feed) to next day (reporting database) | Illustrative |
| SSO and virtual desktop | Badge taps, session roaming | Proprietary; user, badge, host, client name, session | Identity and end-user computing teams | Real time | Illustrative |
| Dispensing cabinet | Removes, wastes, returns, counts, overrides | Proprietary; station, user, witness, patient, order, med, quantities | Pharmacy | Real time at console; reports often next day | Illustrative |
| Nurse call | Calls, escalations, presence, cancels | Proprietary; call ID, room, bed, type, priority, times, staff | Nursing, clinical engineering or facilities | Real time | Illustrative |
| RTLS | Tag zone enter and exit, buttons | Proprietary; tag, zone, event, confidence, battery | Facilities or clinical engineering | Seconds; last-seen can be minutes old | Illustrative |
| Infusion pump server | Programs, alarms, limit events, power, network | Proprietary (IHE IPEC as HL7 v2 where integrated); pump, channel, drug, rate | Clinical engineering, pharmacy (library) | Minutes; offline pumps upload later | Illustrative |
| Interface engine | Receipt, routing, ACKs, queues, errors | Engine log and statistics; channel, control ID, status, queue depth | Interface team | Real time | Illustrative |
| PACS / archive | Associations, queries, stores, audit | DICOM operation logs; ATNA XML over syslog | Imaging informatics | Real time | Standard (ATNA, DICOM) plus illustrative (product logs) |
| Syslog | Host, network, authentication | RFC 5424 or RFC 3164 | Infrastructure, security | Real time | Standard |

## 13. Volume by hour and day

Daily sizes for KVMC (420 staffed beds, 214 ED visits a day). Rows marked "design" are choices for the fictional hospital, derived from the reference numbers; they are not benchmarks.

| Stream | Per day at KVMC | Derivation or source |
|---|---|---|
| ED registrations | about 214 (170 to 260) | `reference-hospital.md` |
| ADT messages from ED visits | about 2,100 to 6,400 | 10 to 30 per ED visit (`hl7v2-workflows.md` section 10) |
| ADT messages from inpatient and observation stays | roughly 3,000 to 9,000 | about 90 stays end a day (26,000 discharges plus 7,500 observation stays a year), several dozen to over a hundred messages each; design |
| Laboratory billable tests | about 7,100 | 2.6 million a year divided by 365 |
| Imaging exams | about 575 (more on weekdays) | 210,000 a year divided by 365 |
| Surgical cases | about 46 per weekday; only add-on and emergency cases at weekends | `reference-hospital.md` |
| Monitor numerics to the EHR | about 104,000 messages at a 5-minute interval, 520,000 at 1 minute | `devices-nursecall-rtls.md` section 14 (rule of thumb) |
| Nurse calls | about 5 to 20 per patient-day on medical-surgical units | `devices-nursecall-rtls.md` (rule of thumb) |
| EHR access rows | millions | `audit-identity-privacy.md` (rule of thumb) |
| HL7 v2 messages, whole system | about 3.2 million (all of Kestrel Valley Health, not KVMC alone) | `reference-hospital.md` |

**Hour of day.** ED arrivals follow the weights in `ed-patient-flow.md` section 8 (percent of the day per hour, 00:00 to 23:00): 2.7, 2.3, 2.0, 1.8, 1.7, 1.8, 2.2, 3.0, 4.1, 5.1, 5.8, 6.0, 5.9, 5.8, 5.6, 5.6, 5.6, 5.7, 5.7, 5.5, 5.0, 4.4, 3.7, 3.0. At 214 a day that is about 3.6 an hour at 04:00 and 12.8 at 11:00. Other streams (rules of thumb from `hl7v2-workflows.md` section 10 unless marked):

| Stream | Shape |
|---|---|
| Laboratory results | Surge about 05:00 to 08:00 after the early-morning inpatient draw; design: ED-driven load tracks ED arrivals with a 30 to 90 minute lag |
| ADT A08 updates | Bursts at the 07:00 and 19:00 shift changes |
| Discharges (A03) | Cluster late morning to about 18:00; bed-filling A02s follow in the afternoon and evening |
| Dispensing cabinets | Peaks at the scheduled medication passes (commonly 09:00 and 21:00) and shift change |
| EHR access rows | Follow staffing; spikes at shift change as nurses review their new assignments |
| Scheduling (SIU) and clinic traffic | Office hours, weekdays |
| Charges and master files | Batches after midnight |
| Operating rooms | Design: first cases start around 07:30 on weekdays (start times vary by site); nothing elective at weekends |

**Day of week.** ED multipliers (approximation from `ed-patient-flow.md`): Monday 1.07, Tuesday 1.02, Wednesday 1.00, Thursday 0.99, Friday 0.99, Saturday 0.96, Sunday 0.97. Elective surgery, clinics, scheduling, outpatient imaging and lab outreach collapse at weekends; ED, inpatient and device traffic barely change. 6 December 2026 is a Sunday: no elective first cases that day.

**Season and specials.** Respiratory season (about December to February) adds roughly 5 to 10 percent to ED volume and raises admissions (rule of thumb). Holidays are quiet; the day after is heavy. Daylight-saving change days have 23 or 25 hours (section 16).

## 14. Arrival patterns and durations

- **Arrivals are a non-homogeneous Poisson process.** Draw the day's total, then each hour's count from the hour weight, then exponential gaps within the hour. Real arrivals cluster: a quiet ten minutes followed by six registrations is normal. Do not space arrivals evenly.
- **Days vary more than Poisson.** KVMC's typical range of 170 to 260 a day is wider than Poisson noise around 214 would give (about plus or minus 30 at two standard deviations), so multiply each day by a random day factor (design: standard deviation about 8 percent, which with Poisson noise gives a combined standard deviation of about 23 and so reproduces the 170 to 260 range) before drawing hours. Surge days come from a cause (respiratory season, a Monday after a holiday, a bus crash) and should be modelled as such.
- **Arrival mode and acuity.** 21 percent ambulance; ambulance patients skip the waiting room and go straight to a room or resuscitation bay. ESI mix 1/17/49/28/5 percent. Overnight arrivals are fewer but sicker and more often by ambulance. Fast track (`FT1`-`FT8`) only exists 10:00 to 22:00.
- **Durations are right-skewed.** Waits, treatment times, boarding and length of stay have a long tail because a minority of patients wait for a bed, a consult or a test. Use a lognormal (design choices fitted to KVMC medians): door-to-provider median 22 minutes, sigma about 0.8; ED length of stay for discharged patients median 178 minutes, sigma about 0.5; for admitted patients median 372 minutes with boarding median about 148 minutes and a heavier tail (sigma about 0.9); inpatient length of stay mean 5.0 days, which a lognormal with median about 3.6 days and sigma about 0.8 reproduces. Means sit above medians: report both.
- **Durations depend on load.** Waits should lengthen when the department is full, not be drawn independently of census. A generator that draws each patient's wait from a fixed distribution produces a calm waiting room on a surge day, which an ED director spots at once.
- **Exits.** Discharged 76 percent, admitted 16, observation 3, left without being seen 2.8 (concentrated in the afternoon and evening peaks, after long waits), against medical advice or eloped 1.2, transferred 0.8, died 0.2 (`reference-hospital.md`).
- **People keep shifts.** Day shift 07:00 to 19:30, night 19:00 to 07:30 for nurses (with overlap for handover); registration 24/7 in the ED; schedulers and coders business hours. A user who appears in the logs for 30 hours straight is a shared or service account, or a generator bug.

## 15. Identifier formats

KVMC conventions (`reference-hospital.md` section 7) and how to make them behave like real identifiers:

| Thing | Format | Example | Behaviour that makes it real |
|---|---|---|---|
| MRN | 8 digits, authority `KVH` | `40718265` | Assigned at first contact, possibly years ago: returning patients have scattered values; only new patients get recent, higher numbers. Never sequential by arrival |
| Visit | 10 digits starting `31` | `3104458821` | Allocated system-wide in time order (clinics, all four hospitals), so two consecutive ED arrivals have visit numbers dozens or hundreds apart. The standing examples in this skill's files were numbered independently: do not read spacing or order from them |
| Account | 11 digits starting `7` | `70023318845` | Usually one per encounter; recurring outpatient accounts span many visits |
| Placer order | `ORD` + 9 digits | `ORD884213907` | Increases with time; an order set produces a run of close numbers signed in the same second. Never reuse one number for two patients: `ORD884213907` is Dana's CT here and in `fhir-dicom-x12.md`, but another patient's panel in `hl7v2-workflows.md` section 8.4 |
| Lab accession | `L` + YYMMDD + 4-digit sequence | `L2612062148` | Sequence restarts each day; one accession can cover several tests (one tube, several panels). Design: KVMC's about 7,100 tests a day arrive on roughly 2,000 to 3,000 accessions, most of them in the early-morning draw, so by mid-afternoon the sequence is in the low thousands, not the hundreds |
| Imaging accession | modality + 10 digits | `CT2600041275` | Read here as year `26` plus a running count per modality (about 41,000 CT exams by early December fits KVMC's volume); a design choice for the fictional hospital |
| Message control ID (MSH-10) | Per sender | `KVMC2026120614320700441`, `LB2612060021407`, `KVIE0000931876` | Every system has its own scheme; unique per sender, not across senders |
| Employee number, login, badge | `E` + 6, first initial + surname, `B` + 7 | `E131582`, `pcastellanos`, `B5504466` | Logins collide (two J. Smiths become `jsmith` and `jsmith2`); badges are reissued, so keep badge history |
| Devices and hosts | `PMP-` + 6, `ADC-<unit>-<nn>`, `KV-<unit>-WS<nnn>` | `PMP-005132`, `ADC-ED-03`, `KV-ED-WS014` | Pumps move between units daily; workstations do not |
| FHIR logical id | Opaque string | `eKV7Qm3xT0aZ1` | Never embeds an MRN or login |
| DICOM UID | `2.25.` followed by the decimal form of a random UUID (up to 39 digits) | `2.25.195820465197012983712490534455871032169` | Collision-free without owning a root, and the convention in `fhir-dicom-x12.md`. Never copy a vendor root, and do not invent one under `1.2.840`, which is the registered US arc where a made-up number may belong to a real organization |

Rules: use the reserved phone range 555-0100 to 555-0199; invent clinician identifiers that fail real check digits; mark test patients with the surname `ZZTEST`; label every dataset synthetic in its name or header. Detailed privacy rules for synthetic data are in `audit-identity-privacy.md`.

## 16. Timestamps, time zones and clocks

| Source | Typical timestamp habit | Trap |
|---|---|---|
| HL7 v2 (KVMC) | Local with offset, seconds: `20261206143207-0600` | Many real feeds omit the offset, and some send only minutes; MSH-7 is send time, EVN-6 is event time |
| FHIR | ISO 8601 with offset and milliseconds | `recorded` is when the audit was written, not when the access happened |
| EHR reporting extracts | Local, no offset | The fall-back hour repeats with nothing to tell the two apart |
| Device, nurse call, building systems | Local, often no offset, device clock | Drift of seconds to minutes; an unmanaged device can be hours off or on the wrong daylight-saving rule |
| DICOM tags | Separate date and time, local, no offset unless the optional offset attribute is filled | Studies that span midnight; modality clocks drift |
| Syslog RFC 5424 | ISO with offset or `Z` | Collectors index by receipt time |
| Syslog RFC 3164 | `Dec  6 22:15:40`, no year, no zone | Wrong year at New Year, wrong zone everywhere |
| Cloud and SIEM platforms | UTC | Mixing UTC index time with local event time shifts every chart by six hours (five in summer) |

**Daylight saving in America/Chicago.** 2026: clocks went forward on 8 March (02:00 to 02:59 does not exist) and back on 1 November (01:00 to 01:59 happens twice). 2027: 14 March and 7 November. Realistic consequences to put in data: a night shift of 11 or 13 hours, durations that come out negative or one hour long when computed on local times without offsets, and HL7 messages in the repeated hour distinguishable only by `-0500` versus `-0600`. 6 December is standard time (`-0600`).

**Three clocks per event.** Event time (EVN-6, OBR-7, the pump's own clock), record or send time (EVN-2, MSH-7), and receipt or index time. Real data has small positive gaps between them (seconds), occasional large ones (back-entry after downtime: hours, with current MSH-7 and old EVN-6), and occasional negative ones (clock skew). Synthetic data with identical event, send and index times is a tell.

## 17. Mess: what real data contains, and how much

Rates are rules of thumb or design choices unless a file is named; tune them to the audience.

| Imperfection | What it looks like | Realistic amount |
|---|---|---|
| Update chatter | A08s that change nothing an analyst cares about | 40 to 70 percent of all ADT messages; A08s of every kind are 50 to 80 percent (`hl7v2-workflows.md` sections 5.1 and 9, rule of thumb) |
| Cancels and redos | A11 cancel admit or visit, A12 cancel transfer, A13 cancel discharge, then the corrected event | Low single-digit percent of the events they cancel (`hl7v2-workflows.md`); spikes for one desk or user point to training problems |
| Duplicates | Same MSH-10 twice after an ACK timeout; the same event re-sent with a new MSH-10 after a manual resend | Design: well under 1 percent when healthy; bursts after any outage |
| Out-of-order delivery | A result received before the ADT that created its visit, or before the order's status message, because they travel on different interfaces; within one MLLP interface order holds unless a message is pulled from an error queue and resent later | Design: a few per thousand, seconds apart; whole sequences after a queue drains or an error queue is replayed |
| Late and back-timed entries | EVN-2 or MSH-7 hours after EVN-6; vitals and administrations documented at shift end | Design: a few percent over 30 minutes on busy units; nearly everything entered during a downtime |
| Corrected and cancelled results | OBR-25 `C` with a note naming the old value; the filler's ORC-1 `OC` (order cancelled by the filler) after a specimen is rejected (`CA` is the placer's cancel request) | Design: a few per thousand results; hemolysis (SPM-21 `RH`) is a frequent reason a specimen is rejected and redrawn |
| Test patients | Surname `ZZTEST`, MSH-11 `T` leaking from test environments, odd birth dates | Design: a handful a day in production, many more on upgrade or go-live weekends |
| Merges | A40 re-keys an old MRN to a survivor | Design: a few a day; hundreds during a master-index clean-up |
| Missing optional fields | PV1-7 empty at registration, OBR-14 absent, PV2-38 empty, no PID-29 for months | Common; required fields (MSH-9, PID-3, PV1-2) are nearly always present |
| Free-text variation | "CP", "chest pain", "CHEST PAIN L SIDED", "c/o cp x2d" | Every free-text field; registrars and triage nurses disagree |
| Code-set variation | Local lab codes in one feed, LOINC in another; different unit codes for the same location in ADT, nurse call and RTLS | Always, between systems |
| Device and test noise | Clinical engineering test alarms, nurse-call technician tests, infant-tag drills | Daytime weekday bursts on one corridor |
| Downtime gaps and catch-up | Silence on a channel, then a burst at many times the normal rate with old event times | Design: one planned downtime a quarter, overnight (frequency varies by site and EHR upgrade cycle) |

**A dirt dial.** State the level in the dataset header.

| Level | Use for | Contents |
|---|---|---|
| 0 Clean | Teaching field positions | Correct, complete, in order, no noise |
| 1 Plausible | Most demos | Realistic volumes and skew, A08 chatter, a few cancels, one test patient, small clock gaps |
| 2 Realistic | Detection and dashboard testing | Level 1 plus duplicates, out-of-order pairs, back-entry, a merge, a corrected result, a short interface stall with catch-up, a daylight-saving boundary if the dates include one |
| 3 Hostile | Parser and pipeline hardening | Level 2 plus missing offsets, RFC 3164 lines, mixed local codes, truncated messages, a downtime window, devices hours off |

## 18. What makes synthetic data look fake

- Timestamps on round minutes, evenly spaced, or with identical event, send and index times.
- The same duration for everyone, or normally distributed durations with no long tail.
- Flat arrivals across the day, or the same volume on Sunday as Monday for clinics and surgery.
- One acuity level, one disposition, no one leaving without being seen.
- MRNs or visit numbers that count up from 1, or that run consecutively in arrival order.
- No cancels, no A08s, no corrections, no duplicates, no test patients.
- Results before orders, collection after receipt, discharge before arrival, a pump running on a patient who has been discharged.
- Every optional field filled, every name perfectly cased, every chief complaint spelled the same.
- A nurse with 40 inpatients, in two rooms at once, or working 30 hours straight.
- Ambulance patients registered into the waiting room; fast-track rooms used at 03:00.
- Elective first cases on a Sunday.
- Device logs with perfect clocks that match the EHR to the second.
- A real vendor's name on an invented log format, or a real person's name anywhere.

## 19. Pre-flight checklist for a synthetic dataset

1. Every MRN, visit, account, order and accession joins across the sources that should share it; no orphan results.
2. Per visit, times are ordered: arrival, triage, rooming, orders, collection, receipt, result, disposition, departure; per order, ORC-9 before OBR-7 before OBR-14 before OBR-22.
3. The ADT state machine closes: every visit ends in discharge or is still open at the end of the window by design; cancels have something to cancel; no patient in two beds.
4. Volumes by hour and weekday match section 13 within reason; durations are right-skewed and lengthen with load.
5. Staff workloads fit their role and shift (`audit-identity-privacy.md` section 8); device and room joins use the ADT location at the event time.
6. HL7 samples parse with the field positions claimed (the skill's `scripts/hl7_explain.py` prints them); FHIR resources state their release.
7. Time zone and offset handling is stated; any daylight-saving day in range is handled on purpose.
8. The dirt level is stated and present.
9. No real names, identifiers, hosts or IP ranges; phones in 555-0100 to 555-0199; the dataset is labelled synthetic.

## 20. Use-case seeds

- "Does our new waiting-room dashboard break on real data?" (ED director, analytics team): replay a level-2 ADT day with cancels, A08 rooming and duplicates; compare to the known answer.
- "Can the SOC tell an interface stall from a ransomware precursor?" (CISO): engine queue age, silence by channel against hour-of-week norms, catch-up bursts with old EVN-6.
- "Would we catch a slow-burn diversion pattern?" (pharmacy director): cabinet wastes with long removal-to-waste gaps and a repeated witness, seeded into normal cabinet traffic, with outage windows annotated.
- "Is our snooping model fooled by coders and pharmacists?" (privacy officer): access log with role-appropriate volumes and one same-surname access.
- "Do device and ADT timelines agree?" (clinical engineering): pump power events around transfers versus A02 times; drift per device.
- "Workshop dataset for a telemetry unit night" (nurse manager): nurse calls, presence events and alarms per patient-day at realistic rates.
- "Parser hardening before go-live" (interface analyst): level-3 feeds with RFC 3164 lines, missing offsets, a daylight-saving boundary.

## 21. Sources

Web pages opened while writing or reviewing this file:

- [FindACode: LOINC 89579-7](https://www.findacode.com/loinc/89579-7--troponin-i-serpl-hs-mcnc.html) (component Troponin I.cardiac, property mass concentration, serum or plasma, quantitative, example unit ng/L; loinc.org refused the fetch)
- [HL7 v2.5.1 event A06, hl7.eu](https://www.hl7.eu/HL7v2x/v251/hl7v251eventA06.htm) (A06 "change an outpatient to an inpatient", message structure `ADT_A06`, acknowledgment structure `ACK`)

Internal references (finished files in this skill): `reference-hospital.md`, `hl7v2-reference.md`, `hl7v2-workflows.md`, `ed-patient-flow.md`, `audit-identity-privacy.md`, `fhir-dicom-x12.md`, `periop-ancillary-services.md`, `devices-nursecall-rtls.md`, `health-it-landscape.md`, `inpatient-flow-capacity.md`.
