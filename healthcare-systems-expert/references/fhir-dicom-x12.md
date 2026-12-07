# FHIR, DICOM and X12: reading guides for the formats beyond HL7 v2

> **When to read this:** you are handed a FHIR API log, an AuditEvent, a PACS or scanner log, DICOM traffic, or an X12 eligibility, claim or remittance file, and need to know what happened on the floor; or you are designing a use case or sample data that touches APIs, imaging or claims. It ends with a one-table cheat sheet of code systems for sample data. HL7 v2 lives in `hl7v2-reference.md` and `hl7v2-workflows.md`; EHR audit trails and ATNA privacy analytics in `audit-identity-privacy.md`; the radiology and lab floor in `periop-ancillary-services.md`.

## Contents
1. The 60-second mental model
2. One patient, three formats: Dana Halvorsen's afternoon
3. FHIR R4 for log readers
4. SMART, Bulk Data and Subscriptions as they appear in logs
5. FHIR API logs and AuditEvent
6. DICOM essentials
7. Imaging workflow in DICOM traffic, PACS and scanner logs
8. X12 essentials
9. X12 transactions annotated, the claim lifecycle and denials
10. Code systems cheat sheet
11. Data sources and logs
12. Metrics and benchmarks
13. Pitfalls and realism rules
14. Use-case seeds
15. Sources

## 1. The 60-second mental model

- **HL7 v2 is the hospital's internal nervous system** (events, pushed, real time). **FHIR** is the request-response API layer that apps, patients, payers and other organizations use to *pull* data; at most US hospitals in 2026 it is not where operational events originate (rule of thumb). **DICOM** is both the file format and the network protocol of imaging. **X12** is the batch-and-real-time EDI that moves money: eligibility, authorization, claims, remittance.
- Each has a different clock. ADT and DICOM move in seconds. FHIR reads are near real time against the EHR's operational database but bulk exports run for minutes to hours. X12 eligibility answers in seconds; a claim is born days after discharge and paid two weeks to two months later.
- Each has a different join key. HL7 v2 and FHIR share the MRN and visit number (but FHIR logical ids are opaque and are *not* the MRN). DICOM joins to the order through the **accession number** (0008,0050). X12 joins to the hospital account through the **patient control number** (CLM01 in the 837, echoed in CLP01 of the 835). If you cannot carry these three keys, you cannot connect the floor to the money.
- Logs are of two kinds: the **payload** (the message, the image header, the EDI file) and the **transport or audit trail** (gateway access logs, DICOM association logs, clearinghouse acknowledgments, AuditEvent and ATNA records). Operational questions are answered from the payload; security and availability questions from the trail.

## 2. One patient, three formats: Dana Halvorsen's afternoon

The standing example: Dana Halvorsen, MRN `40718265`, visit `3104458821`, account `70023318845`, arrives at the KVMC ED at 14:31 on 6 December 2026 after fainting and striking her head (the registrar's complaint text in the A04 reads "Chest pain"). She has a CT of the head on the ED scanner `CT1` and is discharged home at 19:05. Her insurer is the fictional Prairie Mutual Health Plan.

| Time | Floor event | System of record | Format and event | Key fields | Freshness |
|---|---|---|---|---|---|
| 14:31 | Quick registration at the ED front desk | EHR registration | HL7 v2 ADT^A04; later readable as FHIR `Encounter` status `arrived`, class `EMER` | PID-3, PV1-19; `Encounter.identifier`, `Encounter.location` = waiting room | Seconds |
| 14:36 | Insurance verified at the desk | EHR eligibility module via clearinghouse | X12 270 out, 271 back | NM1*IL member ID, EB segments (copay, deductible) | 2 to 20 seconds |
| 14:44 | Roomed to ED14 | EHR tracking board | ADT^A02 or A08 (site variant); FHIR `Encounter.location` gets a new entry | PV1-3 `KVED^ED14^A^KVMC` | Seconds |
| 14:58 | CT head ordered | EHR orders, then RIS | ORM^O01 or OMI^O23 to RIS; FHIR `ServiceRequest` | Placer order `ORD884213907`, accession `CT2600041275` | Seconds |
| 15:06 | Technologist opens the worklist on CT1 | Modality and RIS or broker | DICOM Modality Worklist C-FIND | Scheduled Station AE Title, accession | Seconds |
| 15:09 to 15:14 | Scan begins, images sent | Scanner, PACS | MPPS N-CREATE (IN PROGRESS), C-STORE of each image, MPPS N-SET (COMPLETED), storage commitment | Study Instance UID, SOP Instance UIDs, accession | Seconds |
| 15:15 | Study appears on the radiologist worklist | PACS or reading worklist | Internal; ORM or ORU "exam complete" status back to EHR at some sites | Accession | Seconds to minutes |
| 15:48 | Final report signed | Reporting system | ORU^R01 to EHR; FHIR `DiagnosticReport` status `final` | OBR-25 = F; `DiagnosticReport.status` | Seconds |
| 15:52 | ED physician's sepsis-screen app reads labs | SMART app via EHR FHIR API | Gateway access log line; FHIR `AuditEvent` | client_id, user, patient context, scopes | Real time (log); audit export may be daily |
| 19:05 | Discharged home | EHR | ADT^A03; `Encounter.status` = `finished`, `period.end` set | PV1-45, PV1-36 | Seconds |
| Dec 8 to 10 | Coded, claim built and scrubbed | EHR billing, coding, claim scrubber | X12 837I to clearinghouse; 999 and 277CA back | CLM01 = account, type of bill 0131, revenue codes | Days |
| Dec 22 | Payer pays, one line denied | Payer, clearinghouse, EHR posting | X12 835 with CAS adjustments | CLP status, CARC and RARC codes | Weeks |
| Jan 2027 | Denial worked and appealed | EHR denial work queue | Corrected claim (frequency 7) or appeal letter | CLM05-3 = 7, REF*F8 original claim number | Weeks to months |

The lesson for a use-case designer: anything on this timeline after 19:05 is not real time, and nothing in X12 tells you about the waiting room.

## 3. FHIR R4 for log readers

### 3.1 Shape of the API

FHIR R4 (4.0.1, 2019) is the version US regulation points to and what Epic, Oracle Health and the cloud FHIR services expose; R4B is a minor update, R5 (2023) is little used in US production, and R6 is in ballot (status varies by date: check hl7.org). The reader needs five ideas:

- **Interactions** map to HTTP: `read` = `GET [base]/Encounter/[id]`, `search` = `GET [base]/Encounter?patient=...`, `create` = `POST`, `update` = `PUT`, `delete` = `DELETE`, operations start with `$` (`$export`, `$everything`). `GET [base]/metadata` returns the CapabilityStatement (what the server supports); probes of it are normal health checks.
- **Search results come in a Bundle** of type `searchset` with `link` entries `self` and `next`. Paging means a sequence of GETs with a server-generated cursor in the URL (often an opaque `_getpages` or session token). One clinician screen can produce 5 to 40 API calls (rule of thumb).
- **Logical id versus identifier.** `Patient/eKV7Qm3xT0aZ1` is the server's opaque id. The MRN lives in `Patient.identifier` with a `system` URI. Joining API logs to ADT needs a lookup from logical id to MRN; logs usually only carry the logical id.
- **References** (`"subject": {"reference": "Patient/eKV7Qm3xT0aZ1"}`) connect resources. A request of the form `?patient=` scopes a search to one patient's compartment; a search with no patient parameter is a population query and should be rare outside backend services.
- **Status elements** carry the workflow. Almost every resource has one; `entered-in-error` is the FHIR equivalent of a v2 cancel or delete and must be filtered out of counts.

### 3.2 Resources that carry operations

| Resource | Answers | Key elements | Status vocabulary (R4) |
|---|---|---|---|
| `Encounter` | Who is here, since when, where, in what class | `status`, `statusHistory` (each status with a period), `class`, `period`, `location[]` (each with `location`, `status`, `period`), `hospitalization` (admitSource, dischargeDisposition), `serviceProvider` | planned, arrived, triaged, in-progress, onleave, finished, cancelled, entered-in-error, unknown |
| `Encounter.class` | Patient class | Coding from v3 ActCode: `EMER` emergency, `IMP` inpatient, `AMB` ambulatory, `OBSENC` observation, `SS` short stay, `HH` home health, `VR` virtual | (one Coding in R4; `classHistory` keeps changes) |
| `Encounter.location[].status` | Where the patient is now versus was | `status` plus `period` | planned, active, reserved, completed |
| `Location` | Units, rooms, beds | `status`, `operationalStatus`, `physicalType`, `partOf`, `mode` | status: active, suspended, inactive; operationalStatus uses v2 table 0116 bed status: C closed, H housekeeping, I isolated, K contaminated, O occupied, U unoccupied |
| `Location.physicalType` | Level in the hierarchy | `si` site, `bu` building, `wi` wing, `lvl` level, `wa` ward, `ro` room, `bd` bed, `area`, `ve` vehicle | |
| `Appointment` | Scheduled visits, procedures, no-shows | `status`, `start`, `end`, `participant[]`, `serviceType`, `cancelationReason` | proposed, pending, booked, arrived, fulfilled, cancelled, noshow, entered-in-error, checked-in, waitlist |
| `Slot` / `Schedule` | Open capacity | `Slot.status` | busy, free, busy-unavailable, busy-tentative, entered-in-error |
| `ServiceRequest` | Orders (lab, imaging, consults) | `status`, `intent`, `code`, `authoredOn`, `requester`, `identifier` (placer and filler numbers) | draft, active, on-hold, revoked, completed, entered-in-error, unknown |
| `Observation` / `DiagnosticReport` | Results and reports | `status`, `code` (LOINC), `effective[x]`, `issued`, `value[x]` | Observation: registered, preliminary, final, amended, corrected, cancelled, entered-in-error, unknown |
| `ImagingStudy` | A DICOM study summarized | `identifier` (Study Instance UID as `urn:oid:`), `started`, `modality`, `numberOfSeries`, `numberOfInstances`, `endpoint` | registered, available, cancelled, entered-in-error, unknown |
| `AuditEvent` | Who did what to which record | see section 5 | `outcome` 0, 4, 8, 12 |
| `Subscription` | Push notification set-up | `status`, `criteria`, `channel.type` (rest-hook, websocket, email, sms, message), `channel.endpoint` | requested, active, error, off |
| `Coverage`, `Claim`, `ExplanationOfBenefit` | Insurance and payment, mostly in payer APIs | `Coverage.payor`, `EOB.outcome`, `EOB.adjudication` | EOB built from 835 or payer adjudication data |

**R5 is different; check the version before parsing.** In R5 `Encounter.status` is planned, in-progress, on-hold, discharged, completed, cancelled, discontinued, entered-in-error, unknown: `arrived`, `triaged` and `onleave` are gone and `finished` became `completed`. `class` became a repeating CodeableConcept, `statusHistory` and `classHistory` moved to a separate `EncounterHistory` resource, and `hospitalization` became `admission`. A filter written for R4 status codes (for example `status=finished`) silently misses R5 encounters.

The floor question "who is in the ED waiting room?" in FHIR is `GET [base]/Encounter?class=EMER&status=arrived,triaged,in-progress&location=Location/kved-wr`. It works on paper, but even on a server that supports it, the `location` search parameter matches any entry in the encounter's location history, so patients who were roomed hours ago still match; the client must keep only results whose waiting-room entry has `status` `active` and no `period.end`. In practice: many EHR FHIR servers require a `patient` parameter for Encounter search by user-facing apps, do not support search by location, and may keep `status` at `in-progress` for the whole ED stay. For census and waiting-room state, the HL7 v2 ADT feed replayed per `ed-patient-flow.md` and `hl7v2-workflows.md` remains the practical source (rule of thumb, varies by vendor and version).

### 3.3 A synthetic Encounter, annotated

```json
{
  "resourceType": "Encounter",
  "id": "eRb4Nw8LcQ2yV",
  "identifier": [{ "system": "https://kvhealth.example/fhir/sid/visit", "value": "3104458821" }],
  "status": "in-progress",
  "class": { "system": "http://terminology.hl7.org/CodeSystem/v3-ActCode", "code": "EMER", "display": "emergency" },
  "subject": { "reference": "Patient/eKV7Qm3xT0aZ1" },
  "period": { "start": "2026-12-06T14:31:00-06:00" },
  "location": [
    { "location": { "reference": "Location/kved-wr", "display": "KVED waiting room" },
      "status": "completed", "period": { "start": "2026-12-06T14:31:00-06:00", "end": "2026-12-06T14:44:00-06:00" } },
    { "location": { "reference": "Location/kved-ed14", "display": "KVED ED14" },
      "status": "active", "period": { "start": "2026-12-06T14:44:00-06:00" } }
  ],
  "serviceProvider": { "reference": "Organization/kvmc" }
}
```

What it tells a log reader: the visit number from PV1-19 sits in `identifier`; the location history replaces the A02 or A08 sequence (the `completed` entry is the waiting-room stay, 13 minutes); the open `period.end` means not yet discharged. Whether a server returns location history at all varies by vendor; some return only the current location.

### 3.4 HL7 v2 to FHIR: the mappings that come up constantly

| HL7 v2 | FHIR R4 | Note |
|---|---|---|
| PID-3 (MRN, assigning authority `KVH`) | `Patient.identifier` (system + value) | Logical id is separate and opaque |
| PV1-2 patient class `E`, `I`, `O` | `Encounter.class` `EMER`, `IMP`, `AMB` | No v2 standard for observation; FHIR has `OBSENC` but many servers send `IMP` or `AMB` plus an extension |
| PV1-3 assigned location | `Encounter.location[]` with `status` `active` | Prior location (PV1-6) becomes a `completed` entry |
| PV1-19 visit number | `Encounter.identifier` | |
| PV1-36 discharge disposition | `Encounter.hospitalization.dischargeDisposition` | Locally coded in both |
| A01 or A04 / A03 / A11 / A13 | Encounter created (`arrived` or `in-progress`) / `finished` with `period.end` / `cancelled` / back to `in-progress` with `period.end` removed | A cancel in v2 often becomes `entered-in-error`; servers differ |
| ORM or OMG order, ORC-2 and ORC-3 | `ServiceRequest.identifier` (placer, filler) | |
| ORU^R01 OBR + OBX | `DiagnosticReport` + `Observation` | OBX-11 `F` maps to `final`, `C` to `corrected` |
| SIU^S12 to S26 | `Appointment` (S12 booked, S15 cancelled, S26 no-show) | |
| MDM^T02 | `DocumentReference` | |

HL7 publishes an official v2-to-FHIR mapping implementation guide (build.fhir.org/ig/HL7/v2-to-fhir); interface engines and cloud FHIR services ship converters built on it or on their own templates.

### 3.5 US Core and what servers really expose

- **US Core** is the set of US profiles that certified EHR APIs must support. Versions track the US Core Data for Interoperability (USCDI): US Core 3.1.1 for USCDI v1, 6.1.0 for USCDI v3, 7.0.0 for v4, 8.0.1 for v5. The ONC (now ASTP/ONC) HTI-1 rule made USCDI v3 with US Core 6.1.0 the certification baseline from 1 January 2026; newer pairs (USCDI v4 and later) are voluntary through the Standards Version Advancement Process, so expect most production servers on 6.1.0 in late 2026. ASTP/ONC's deregulatory HTI-5 proposed rule would remove or revise certification criteria (CMS's FY 2027 inpatient rule already aligns the Promoting Interoperability program to it); check its final status before stating what certification requires.
- **Mostly read-only.** Certified APIs must support read and search for patient data. Writes (create a document, an appointment, a vitals observation) exist on some vendor endpoints but are vendor-specific and often require separate approval.
- **Patient context is the norm.** Patient-facing and EHR-launched apps see one patient at a time; population access comes through Bulk Data or vendor-specific backend APIs.
- **Rate limits and app vetting** are vendor-specific and not uniformly published; treat any number as site-specific.
- **US federal rules that keep these APIs busy:** the 21st Century Cures Act information-blocking provisions, the CMS Interoperability and Prior Authorization final rule (CMS-0057-F, January 2024: from 1 January 2026 impacted payers must decide prior authorizations within 72 hours for expedited and 7 calendar days for standard requests, give a specific denial reason, and publish metrics; from 1 January 2027 they must run FHIR Patient Access, Provider Access, Payer-to-Payer and Prior Authorization APIs. Impacted payers are Medicare Advantage, Medicaid and CHIP fee-for-service and managed care, and qualified health plans on the federally facilitated Exchanges (which are exempt from the decision deadlines); drugs are excluded; commercial employer plans are not covered), and the Medicare Condition of Participation that hospitals send electronic admission, discharge and transfer notifications (often fulfilled from HL7 v2 ADT, not FHIR).

## 4. SMART, Bulk Data and Subscriptions as they appear in logs

### 4.1 SMART App Launch (OAuth 2.0 plus OpenID Connect)

An EHR-launched app produces this sequence; each line is a separate entry in the authorization server or gateway log.

```text
15:52:03.102  GET  /.well-known/smart-configuration                       200   (discovery: endpoints, supported scopes)
15:52:03.240  GET  /oauth2/authorize?response_type=code&client_id=kv-ed-sepsis-app&launch=xyz...&scope=launch%20openid%20fhirUser%20patient%2FObservation.rs&aud=https%3A%2F%2Ffhir.kvhealth.example%2FR4&state=...&code_challenge_method=S256   302
15:52:03.611  POST /oauth2/token  grant_type=authorization_code             200   (returns access_token, expires_in, scope, patient, encounter, id_token)
15:52:03.790  GET  /R4/Observation?patient=eKV7Qm3xT0aZ1&category=laboratory&_count=100   200
```

- **Launch types:** EHR launch (`launch` parameter present; context comes from the clinician's open chart), standalone launch (patient or clinician starts the app; `launch/patient` scope asks the server to pick a patient), backend services (no user; `grant_type=client_credentials` with a signed JWT `client_assertion`).
- **Scopes:** v1 syntax `patient/Observation.read`; v2 syntax (SMART 2.0, 2021) `patient/Observation.rs` where letters are c, r, u, d, s (create, read, update, delete, search), optionally narrowed with a query such as `?category=laboratory`. `user/` scopes follow the user's EHR access; `system/` scopes are for backend services. `offline_access` grants a refresh token.
- **Tokens:** access tokens for user-facing apps typically last about an hour (site-specific); for backend services the SMART specification recommends `expires_in` of 300 seconds and says it should not exceed that, so a healthy bulk client requests a new token every few minutes. A burst of `invalid_grant` or `invalid_client` at the token endpoint is the first sign of an expired key or clock skew in the JWT.

### 4.2 Bulk Data ($export)

```text
GET  /R4/Group/kv-aco-attributed/$export?_type=Patient,Encounter,Condition&_since=2026-12-01T00:00:00-06:00
     Accept: application/fhir+json   Prefer: respond-async                 -> 202, Content-Location: /R4/bulkstatus/8812
GET  /R4/bulkstatus/8812                                                    -> 202, X-Progress: "in progress", Retry-After: 120
GET  /R4/bulkstatus/8812  (repeated)                                       -> 200, JSON manifest: transactionTime, output[{type,url}], error[]
GET  /R4/bulkfiles/8812/Encounter-1.ndjson                                 -> 200, application/fhir+ndjson (one resource per line)
DELETE /R4/bulkstatus/8812                                                 -> 202 (client cleans up, or server expires files)
```

Normal pattern: one kick-off from a known backend client, polling at the `Retry-After` interval, file downloads in a burst, nightly or weekly. Polling faster than `Retry-After` earns 429. Export of the whole `Patient` level (`/Patient/$export`) by an unfamiliar client, or downloads from a new network, is the exfiltration signature to watch.

### 4.3 Subscriptions

- **R4 Subscription** (`criteria` is a search string such as `Encounter?class=EMER`, `channel.type` `rest-hook`, `websocket`, `email`, `sms` or `message`). Few US EHRs offered R4 Subscriptions broadly in production (vendor reality from experience, not a surveyed figure); event push from EHRs is usually HL7 v2, vendor event APIs or CDS Hooks.
- **Topic-based subscriptions** (R5 design, backported to R4 by the Subscriptions R5 Backport guide): the server publishes `SubscriptionTopic` URLs; notifications arrive as a `Bundle` of type `history` whose first entry is a `Parameters` resource (SubscriptionStatus) with a `type` of `handshake`, `heartbeat`, `event-notification`, `query-status` or `query-event` and an `events-since-subscription-start` counter. A gap in that counter means a missed notification: replay with `$events` where supported.
- **CDS Hooks** (not a subscription but often confused with one): the EHR calls an external service at `patient-view`, `order-select`, `order-sign`, `encounter-start`, `encounter-discharge` and returns cards; the log shows a discovery GET of `/cds-services` and then POSTs to `/cds-services/{id}`; services aim for well under a second because the clinician is waiting, and the EHR's timeout (site-configured) drops slow cards silently (rule of thumb).

## 5. FHIR API logs and AuditEvent

### 5.1 A gateway access log line (illustrative; field names vary by product)

```json
{"ts":"2026-12-06T15:52:03.790-06:00","req_id":"9f1c2a7e-41d0","src_ip":"10.40.12.77","method":"GET",
 "path":"/R4/Observation","query":"patient=eKV7Qm3xT0aZ1&category=laboratory&_count=100","status":200,
 "latency_ms":184,"resp_bytes":48211,"client_id":"kv-ed-sepsis-app","fhir_user":"Practitioner/eP7wq2Lk0dXs",
 "patient_ctx":"eKV7Qm3xT0aZ1","scope":"launch openid fhirUser patient/Observation.rs","ua":"KV-ED-Sepsis/2.3"}
```

Read it as: workstation subnet, EHR-launched app, one patient, lab search, 184 ms. Join `fhir_user` to the login (`mokafor`, the ED triage nurse) through a Practitioner-id lookup, since the id is opaque, and `patient_ctx` to the MRN through a patient-id lookup.

| Status | Meaning in a FHIR setting | What a spike usually means |
|---|---|---|
| 200, 201 | OK, created | |
| 400 | Bad search parameter or malformed resource | New app version or unsupported parameter |
| 401 | Token missing, expired or invalid | Clock skew, expired client key, token replay |
| 403 | Authenticated but scope or policy forbids | App asking outside its scopes, or patient outside compartment: investigate |
| 404 | Resource not found | Stale id after a patient merge, or enumeration of ids |
| 409 / 412 | Version conflict / If-Match precondition failed | Concurrent writes |
| 422 | Valid syntax, fails profile or business rule | Write rejected by validation |
| 429 | Rate limited | Runaway poller, bulk polling too fast, or abuse |
| 5xx | Server or upstream EHR fault | Outage or downtime: correlate with the EHR status |

**PHI in URLs.** `GET /R4/Patient?family=halvorsen&birthdate=1984-03-17` writes name and birth date into every proxy, load balancer and SIEM log that stores the query string. `POST /R4/Patient/_search` with a form body avoids it; mask query strings at ingestion when the client cannot change.

**Anomaly patterns worth a detection:** sequential or high-cardinality `Patient/{id}` reads (enumeration); searches without a `patient` parameter from a user-facing client; a backend client exporting at an unusual hour or from a new IP; the same refresh token used from two networks; many 401s across many patient-portal usernames from few IPs (credential stuffing); a sudden jump in `resp_bytes` per call.

### 5.2 FHIR AuditEvent (R4)

The R4 AuditEvent is the FHIR form of the DICOM audit message (same coded vocabulary). The IHE Basic Audit Log Patterns (BALP) guide profiles it for REST reads, searches and exports. Elements a reader needs:

| Element | Content |
|---|---|
| `type` | What kind of event: DICOM code (system `http://dicom.nema.org/resources/ontology/DCM`) such as `110110` Patient Record, `110112` Query, `110106` Export, `110114` User Authentication; or `rest` from the audit-event-type system for API calls |
| `subtype` | For `rest`: the interaction (`read`, `vread`, `search-type`, `create`, `update`, `delete`) |
| `action` | `C` create, `R` read or view, `U` update, `D` delete, `E` execute (search, operation) |
| `recorded` | When the audit record was written (not necessarily when the access happened) |
| `outcome` | `0` success, `4` minor failure, `8` serious failure, `12` major failure |
| `agent[]` | Who: user (`requestor: true`), the app or client, the server; `network.address` |
| `source` | Which system recorded it (`observer`) |
| `entity[]` | What: the patient (`what` = Patient reference), the resource, the query (base64 in `entity.query`) |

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
      "role": { "system": "http://terminology.hl7.org/CodeSystem/object-role", "code": "1" } },
    { "type": { "system": "http://terminology.hl7.org/CodeSystem/audit-entity-type", "code": "2" },
      "role": { "system": "http://terminology.hl7.org/CodeSystem/object-role", "code": "24" },
      "query": "T2JzZXJ2YXRpb24/cGF0aWVudD1lS1Y3UW0zeFQwYVoxJmNhdGVnb3J5PWxhYm9yYXRvcnk=" }
  ]
}
```

Annotations: `entity.query` is the base64 of `Observation?patient=eKV7Qm3xT0aZ1&category=laboratory`; entity type `1` is a person and `2` a system object; role `1` is patient and `24` query; network type `2` is an IP address. The element choices follow the BALP pattern but are shaped for illustration. R5 changed AuditEvent substantially (`type` was renamed `category` and `subtype` renamed `code`, `outcome` became a structure with `code` and `detail`, and agents and entities were reworked), so check the version before parsing.

Reality check: most EHRs keep their primary access audit in a proprietary table (see `audit-identity-privacy.md`), and expose AuditEvent only for API activity or not at all. Cloud FHIR services write their own platform audit logs (for example to the cloud provider's logging service) with the caller, operation and resource type, rarely the patient.

## 6. DICOM essentials

### 6.1 The object model

**Patient > Study > Series > Instance.** A study is one exam (one accession, usually); a series is one acquisition or reconstruction (a CT head typically has 3 to 8 series: scout, axial brain, axial bone, coronal and sagittal reformats); an instance is one image or object (one CT series can hold 30 to 600 images). Each level has a globally unique **UID**: dot-separated digits, at most 64 characters, starting with an organization root. For synthetic data use the `2.25.` root followed by a UUID written as a decimal integer, so no real organization's root is implied.

### 6.2 Tags an analyst needs

| Tag | Keyword | Example (Dana's CT) | Why it matters |
|---|---|---|---|
| (0008,0050) | AccessionNumber | `CT2600041275` | Join to the order, RIS and report |
| (0010,0020) | PatientID | `40718265` | MRN at the acquiring site; may be a temporary or outside ID |
| (0010,0010) | PatientName | `HALVORSEN^DANA` | PN type: family^given^middle^prefix^suffix |
| (0010,0030) / (0010,0040) | PatientBirthDate / PatientSex | `19840317` / `F` | |
| (0020,000D) | StudyInstanceUID | `2.25.1958...` | The study's global key |
| (0020,000E) | SeriesInstanceUID | | |
| (0008,0018) | SOPInstanceUID | | Duplicate detection |
| (0008,0016) | SOPClassUID | `1.2.840.10008.5.1.4.1.1.2` (CT Image Storage) | What kind of object |
| (0008,0060) | Modality | `CT` | CR, DX, CT, MR, US, NM, PT, MG, XA, RF, SR, OT |
| (0008,0020) / (0008,0030) | StudyDate / StudyTime | `20261206` / `150912` | Scanner clock, usually local time without offset |
| (0008,1030) | StudyDescription | `CT HEAD WO CONTRAST` | Free text; varies by protocol build |
| (0008,103E) | SeriesDescription | `AXIAL BRAIN 5MM` | |
| (0008,1010) | StationName | `KVCT1` | Which scanner |
| (0008,0080) | InstitutionName | `KESTREL VALLEY MEDICAL CENTER` | |
| (0008,0090) | ReferringPhysicianName | | |
| (0018,0015) | BodyPartExamined | `HEAD` | |
| (0008,0070) / (0008,1090) | Manufacturer / ManufacturerModelName | | Fleet and vulnerability inventory |
| (0018,1000) / (0018,1020) | DeviceSerialNumber / SoftwareVersions | | |
| (0028,0301) | BurnedInAnnotation | `YES` / `NO` | PHI may be in the pixels |
| (0040,0244) / (0040,0245) | PerformedProcedureStepStartDate / Time | | Exam begin time from MPPS |
| (0040,0252) | PerformedProcedureStepStatus | `IN PROGRESS`, `COMPLETED`, `DISCONTINUED` | |
| (0040,0100) | ScheduledProcedureStepSequence | | Worklist item container |
| (0040,0001) | ScheduledStationAETitle | `KVMC_CT1` | Which modality the worklist item is for |
| (0040,0002) / (0040,0003) | ScheduledProcedureStepStartDate / Time | | |

Values to recognize: dates `YYYYMMDD`, times `HHMMSS.FFFFFF`; DICOM does not require a time zone ((0008,0201) TimezoneOffsetFromUTC is optional and usually absent).

### 6.3 Network services

DICOM nodes are **Application Entities (AEs)**, identified by an **AE title** (up to 16 characters, case-sensitive in practice, often upper case), IP and port. Ports: 104 (classic), 11112 (IANA-registered DICOM), 2762 (DICOM over TLS); many sites use vendor-chosen ports. Before any service, the caller opens an **association**: A-ASSOCIATE-RQ proposing presentation contexts (an abstract syntax, the SOP class, plus transfer syntaxes), answered by A-ASSOCIATE-AC (each context accepted or rejected) or A-ASSOCIATE-RJ; it ends with A-RELEASE-RQ and RP, or A-ABORT.

| Service | DIMSE | Used for | Typical log signature |
|---|---|---|---|
| Verification | C-ECHO | "DICOM ping" | Health checks every few minutes from monitoring |
| Storage | C-STORE | Send each image (modality to PACS, PACS to AI, to VNA) | One association, hundreds of C-STORE-RQ/RSP pairs |
| Query | C-FIND | Search studies (Patient, Study, Series, Image levels) | Query keys in the log; returns pending (FF00) per match |
| Retrieve | C-MOVE / C-GET | Pull studies to a workstation or prior study to the reading station | C-MOVE names a destination AE that must be configured |
| Modality Worklist | C-FIND on the worklist SOP class | Scanner fetches scheduled exams | Query by Scheduled Station AE Title and date |
| MPPS | N-CREATE, N-SET | Scanner says exam started, then completed or discontinued | N-CREATE with IN PROGRESS, N-SET with COMPLETED |
| Storage Commitment | N-ACTION, N-EVENT-REPORT | Scanner asks archive to confirm safe storage before deleting locally | Commit failures leave images only on the scanner |

Status codes in the response (verify the class-specific meaning in PS3.4 before alerting on them):

| Code | Meaning |
|---|---|
| `0000` | Success |
| `FF00` / `FF01` | Pending (more matches or sub-operations coming); FF01 = pending, optional keys not supported |
| `FE00` | Cancelled |
| `B000`, `B006`, `B007` | Warnings on store: coercion of data elements, elements discarded, data set does not match SOP class |
| `A7xx` | Refused, out of resources (disk full or archive busy) |
| `A801` | C-MOVE refused: move destination unknown |
| `A9xx` | Error: data set does not match SOP class |
| `Cxxx` | Error: cannot understand or unable to process |
| `0122` / `0124` | SOP class not supported / not authorized |

Association rejection reasons in A-ASSOCIATE-RJ (result 1 permanent, 2 transient): calling AE title not recognized (3) and called AE title not recognized (7) are the classic signs of a mis-typed or unconfigured AE.

### 6.4 DICOMweb

The HTTP form of DICOM, used by web viewers, AI platforms, cloud archives and FHIR `ImagingStudy.endpoint`:

```text
QIDO-RS  GET  /dicom-web/studies?PatientID=40718265&StudyDate=20261206        Accept: application/dicom+json
WADO-RS  GET  /dicom-web/studies/{StudyUID}/series/{SeriesUID}/instances/{SOPUID}
WADO-RS  GET  /dicom-web/studies/{StudyUID}/metadata                          (headers only, no pixels)
STOW-RS  POST /dicom-web/studies      Content-Type: multipart/related; type="application/dicom"
UPS-RS   worklist over HTTP (Unified Procedure Step), still uncommon in US radiology
```

DICOM JSON keys are tag numbers without the comma: `{"00080050": {"vr": "SH", "Value": ["CT2600041275"]}}`. Access logs look like any web log; the patient ID in the query string is PHI.

## 7. Imaging workflow in DICOM traffic, PACS and scanner logs

### 7.1 How an order becomes images (IHE Scheduled Workflow, in plain terms)

1. The EHR sends the order to the radiology information system (RIS) or to the EHR's own radiology module (HL7 ORM^O01 or OMI^O23). The accession number is created here, by whichever system owns radiology scheduling (the EHR's radiology module at most integrated-EHR sites, a separate RIS elsewhere). In IHE Scheduled Workflow it travels in OBR-18 (Placer Field 1) of the ORM, with the Requested Procedure ID in OBR-19 and the Scheduled Procedure Step ID in OBR-20; OMI^O23 carries them in the IPC segment. DICOM limits the accession number to 16 characters, so longer EHR order numbers cannot be used as accessions.
2. The RIS or a **worklist broker** turns the order into a worklist item with Scheduled Station AE Title, modality, accession, Requested Procedure ID and a Study Instance UID it may pre-assign.
3. The scanner queries the worklist (C-FIND), the technologist picks the patient, the scanner sends MPPS N-CREATE (IN PROGRESS), scans, sends images by C-STORE, sends MPPS N-SET (COMPLETED) with the list of series and, on CT and other ionizing modalities, sends a radiation dose structured report (RDSR) as a separate C-STORE object.
4. The PACS matches the study to the order by accession, marks it ready for reading; the radiologist reports in the reporting system; ORU^R01 sends the report to the EHR and RIS.

The accession number is the thread through all four steps. When it breaks, the study is "unverified" or "broken" and sits in a PACS quality-control queue until a PACS administrator reconciles it.

### 7.2 Sample logs (illustrative)

dcm4che-style archive log (open-source dcm4chee-arc; formats change with version and configuration):

```text
2026-12-06 15:06:41,203 INFO  [org.dcm4che3.net.Association] KVMC_CT1->KVPACS(5521) << A-ASSOCIATE-RQ
2026-12-06 15:06:41,207 INFO  [org.dcm4che3.net.Association] KVMC_CT1->KVPACS(5521) >> A-ASSOCIATE-AC
2026-12-06 15:06:41,219 INFO  [org.dcm4che3.net.Dimse] KVMC_CT1->KVPACS(5521) << 1:C-FIND-RQ[pcid=1, prior=0, cuid=1.2.840.10008.5.1.4.31 - Modality Worklist Information Model - FIND]
2026-12-06 15:06:41,388 INFO  [org.dcm4che3.net.Dimse] KVMC_CT1->KVPACS(5521) >> 1:C-FIND-RSP[pcid=1, status=0H]
2026-12-06 15:09:02,550 INFO  [org.dcm4che3.net.Dimse] KVMC_CT1->KVPACS(5530) << 1:N-CREATE-RQ[pcid=1, cuid=1.2.840.10008.3.1.2.3.3 - Modality Performed Procedure Step SOP Class]
2026-12-06 15:12:17,904 INFO  [org.dcm4che3.net.Dimse] KVMC_CT1->KVPACS(5534) << 37:C-STORE-RQ[pcid=3, prior=0, cuid=1.2.840.10008.5.1.4.1.1.2 - CT Image Storage, iuid=2.25.3307...]
2026-12-06 15:12:17,911 INFO  [org.dcm4che3.net.Dimse] KVMC_CT1->KVPACS(5534) >> 37:C-STORE-RSP[pcid=3, status=0H]
```

DCMTK `storescp` with verbose logging (a common test receiver):

```text
I: Association Received
I: Association Acknowledged (Max Send PDV: 16372)
I: Received Store Request (MsgID 37, CT)
I: Sending Store Response (Success)
I: Association Release
```

Orthanc (open-source mini-PACS) logs in a glog-style format with a severity letter, date, time, source file and message, for example lines reporting an incoming C-STORE from AET `KVMC_CT1` and a new study being stable. Commercial PACS and VNAs log the same events in their own formats; most also emit DICOM audit messages (ATNA) over syslog: see `audit-identity-privacy.md`.

### 7.3 Failure modes and their signatures

| Floor symptom | Log signature | Who fixes it |
|---|---|---|
| New portable X-ray unit cannot send | A-ASSOCIATE-RJ reason 3, calling AE not recognized | PACS administrator (add AE) |
| Patient missing from scanner worklist | C-FIND returns 0 matches for that AE; order exists in RIS with a different Scheduled Station AE, or the ADT/order message failed at the interface engine | RIS analyst, interface analyst |
| Technologist hand-keys the patient | Study arrives with no accession or a mistyped MRN; it lands in the PACS QC queue; later a reconciliation or "study merge" event | PACS administrator |
| Images on scanner but not in PACS | C-STORE status A7xx (out of resources) or association aborts; storage commitment N-EVENT-REPORT with failures | PACS or storage team |
| Radiologist sees half a study | Series count in MPPS N-SET exceeds series received; slow or failed C-STORE for later series | PACS |
| Slow prior-study load | C-MOVE from VNA with long sub-operation times, or WADO-RS latency up | PACS or VNA |
| Scanner offline | C-ECHO from monitoring fails; no associations from that AE for longer than its usual gap (CT1 in the ED is rarely idle more than 30 to 60 minutes in daytime, rule of thumb) | Clinical engineering, vendor |

A CT outage in the ED is an operational emergency: stroke alerts and trauma divert to another scanner or another hospital, and the 2026 AHA/ASA guideline's 25-minute door-to-imaging target becomes hard to meet (see `periop-ancillary-services.md`).

**Security signals.** A C-FIND at Study level with an empty or wildcard PatientID from an AE that normally only stores; C-MOVE of many studies to an unfamiliar destination AE; an AE title seen from a new IP; DICOM ports exposed to the internet (security researchers, Greenbone among them in 2019, have repeatedly reported large numbers of internet-reachable archives; counts not verified here, so do not quote a figure). Modalities often run older operating systems under vendor control; treat them as unpatchable endpoints (see `devices-nursecall-rtls.md` and `cybersecurity-downtime.md`).

## 8. X12 essentials

### 8.1 Envelope and delimiters

An X12 file is a stream of segments. The `ISA` interchange header is fixed-length: 106 characters including the segment terminator. Character 4 is the element separator, ISA11 the repetition separator, ISA16 the component (sub-element) separator, and the character after ISA16 the segment terminator. Typical values: `*`, `^`, `:` and `~`, but a parser must read them from the ISA, never assume.

```text
ISA*00*          *00*          *ZZ*KVMC001        *ZZ*PRAIRIEMUT     *261206*1436*^*00501*000004521*0*P*:~
GS*HS*KVMC001*PRAIRIEMUT*20261206*1436*4521*X*005010X279A1~
ST*270*0001*005010X279A1~
...
SE*13*0001~
GE*1*4521~
IEA*1*000004521~
```

ISA13 is the interchange control number (matched by IEA02); GS06 the group control number (GE02); ST02 the transaction control number (SE02). ISA15 `P` is production, `T` test: a test file sent to production is a classic incident. GS08 and ST03 carry the implementation guide version.

### 8.2 The transactions

| Set | GS01 | Guide (5010) | Purpose | Timing |
|---|---|---|---|---|
| 270 / 271 | HS / HB | 005010X279A1 | Eligibility and benefits inquiry and response | Real time: seconds (CAQH CORE rule: 20 seconds maximum) |
| 278 | HI | 005010X217 | Prior authorization request and response | Real time or batch; many payers still via portal or fax |
| 837P / 837I | HC | 005010X222A1 / 005010X223A2 | Professional / institutional claim | Batch, daily |
| 999 | FA | 005010X231A1 | Implementation acknowledgment: syntax accepted or rejected | Minutes to hours |
| 277CA | HN | 005010X214 | Claim acknowledgment: accepted into adjudication or rejected | Hours to 2 days |
| 276 / 277 | HR / HN | 005010X212 | Claim status inquiry and response | Real time or batch |
| 835 | HP | 005010X221A1 | Remittance advice (payment and adjustments) | Weekly or more often; 14 or more days after the claim |

Most hospitals send and receive through a **clearinghouse**, which adds its own front-end edits and reports (often proprietary, in addition to the 999 and 277CA). The February 2024 Change Healthcare cyberattack showed the dependency: claims, eligibility and remittance stopped for weeks at many providers.

## 9. X12 transactions annotated, the claim lifecycle and denials

### 9.1 Eligibility: 270 and 271

```text
ST*270*0001*005010X279A1~
BHT*0022*13*KV2612061436A*20261206*1436~
HL*1**20*1~
NM1*PR*2*PRAIRIE MUTUAL HEALTH PLAN*****PI*PMHP1~
HL*2*1*21*1~
NM1*1P*2*KESTREL VALLEY MEDICAL CENTER*****XX*1999999985~
HL*3*2*22*0~
TRN*1*KV2612061436A*9KESTRELVH~
NM1*IL*1*HALVORSEN*DANA****MI*PMH448120937~
DMG*D8*19840317*F~
DTP*291*D8*20261206~
EQ*30~
SE*13*0001~
```

HL levels: `20` information source (payer), `21` information receiver (provider), `22` subscriber. NM1*IL carries the member ID after `MI`. EQ*30 asks for general health-benefit coverage. The NPI is invented and fails the check digit.

The 271 answers with EB (eligibility or benefit) segments: EB01 `1` active coverage, `6` inactive, `C` deductible, `B` co-payment, `A` co-insurance, `G` out-of-pocket; EB03 service type (`30` plan coverage, `86` emergency services, `50` hospital outpatient); EB04 insurance type (`PR` preferred provider organization); EB06 time period (`23` calendar year, `29` remaining, `27` visit); EB07 amount.

```text
EB*1*IND*30*PR*PRAIRIE GOLD PPO~
EB*B*IND*86*PR**27*250~
EB*C*IND*30*PR**23*3000~
EB*C*IND*30*PR**29*1840~
```

Active PPO coverage; 250 dollars ED copay per visit; 3,000 deductible with 1,840 remaining. A rejection uses `AAA` instead: `AAA*Y**75*C~` means subscriber not found (75), correct and resubmit (C). Other AAA03 codes seen daily: `72` invalid member ID, `73` invalid subscriber name, `42` payer unable to respond now. A rising rate of `42` across payers is a clearinghouse or payer outage signal; a rising rate of `72` or `75` at one desk is a registration-quality signal.

### 9.2 Prior authorization: 278

The 278 request carries the service (UM segment), the patient and the requesting provider; the response's `HCR` segment holds the decision: `A1` certified in total, `A2` certified partial, `A3` not certified, `A4` pended, `A6` modified, `CT` contact payer, with the authorization number in HCR02. Adoption of the 278 is low; portals, phone and fax still dominate. CMS-0057-F requires impacted payers to offer a FHIR Prior Authorization API from 1 January 2027, and HHS announced enforcement discretion so that a FHIR-only API that skips the X12 278 is not penalized under HIPAA; the hospital-side audit trail is then FHIR (Da Vinci guides: Coverage Requirements Discovery, Documentation Templates and Rules, Prior Authorization Support). On the hospital side, the Medicare Promoting Interoperability "Electronic Prior Authorization" attestation measure is an optional bonus for the CY 2027 reporting period and mandatory from CY 2028 (as modified by the FY 2027 inpatient rule). Detail belongs to the published `prior-auth` skill; for logs, the authorization number reappears on the claim in `REF*G1`.

### 9.3 Institutional claim: an 837I fragment

```text
CLM*70023318845*2180***13:A:1**A*Y*Y~
DTP*434*RD8*20261206-20261206~
CL1*1*1*01~
HI*ABK:R55~
HI*APR:R55~
HI*ABF:S0990XA~
NM1*71*1*WHITCOMBE*HANA****XX*1700456123~
LX*1~
SV2*0450*HC:99284*890*UN*1~
DTP*472*D8*20261206~
LX*2~
SV2*0350*HC:70450*1050*UN*1~
DTP*472*D8*20261206~
LX*3~
SV2*0300*HC:80053*240*UN*1~
DTP*472*D8*20261206~
```

| Segment | Read it as |
|---|---|
| `CLM01` | Patient control number = hospital account `70023318845`; the join key back to the EHR |
| `CLM02` | Total charge, 2,180.00 = sum of SV203 |
| `CLM05` `13:A:1` | Facility type 13 (hospital outpatient) : qualifier A : frequency 1 (original). Together, type of bill 0131. Frequency `7` = replacement, `8` = void |
| `DTP*434` | Statement period |
| `CL1` | Admission type 1 (emergency), point of origin 1 (non-health-care facility), patient status 01 (discharged home) |
| `HI*ABK` / `HI*APR` / `HI*ABF` | Principal diagnosis R55 (syncope), patient's reason for visit, other diagnosis S09.90XA (head injury, initial encounter). ICD-10 codes travel **without the decimal point** |
| `NM1*71` | Attending provider (invented NPI that fails the check digit) |
| `SV2` | Revenue code, HCPCS or CPT (`HC:`), charge, unit `UN`, quantity. 0450 emergency room with 99284; 0350 CT with 70450; 0300 laboratory with 80053 |

In an 837P (the physician's professional claim, billed separately), lines are `SV1` with CPT and modifiers (`HC:99284:25`) and place of service in CLM05 (`23:B:1`, 23 = emergency room hospital). An inpatient 837I has type of bill 0111, an admitting diagnosis (`HI*ABJ`), ICD-10-PCS procedures (`HI*BBR` principal, `HI*BBQ` other), and the payer assigns the MS-DRG.

### 9.4 Acknowledgments: 999 and 277CA

A 999 rejecting the transaction because the subscriber member ID is missing:

```text
ST*999*0001*005010X231A1~
AK1*HC*4630*005010X223A2~
AK2*837*0001*005010X223A2~
IK3*NM1*13*2010BA*8~
IK4*9*67*1~
IK5*R*5~
AK9*R*1*1*0~
SE*8*0001~
```

AK1 names the functional group (HC, group control 4630, matching GS06 of the 837). IK3: segment NM1 at position 13 in loop 2010BA (subscriber) has data element errors (8); the position counts segments from ST = 1 (ST, BHT, two 1000-loop NM1s with PER, the billing-provider HL, NM1, N3, N4, REF, then the subscriber HL and SBR put the subscriber NM1 at 13 at the earliest; real files vary). IK4: element 9 of that segment, data element 67 (identification code), error 1 (required data element missing; translators sometimes report a situationally required element as `I9` instead, a known point of confusion). IK5 `R` rejected, reason 5 (one or more segments in error); AK9 `R`, 1 set included, 1 received, 0 accepted. Codes for IK5 and AK9: `A` accepted, `E` accepted with errors, `R` rejected, `P` partially accepted (AK9 only; others exist).

A 277CA reports each claim's fate in `STC`: category code `A1` acknowledged receipt, `A2` accepted into adjudication, `A3` returned as unprocessable, `A6` and `A7` rejected for missing or invalid information, `A8` rejected for a relational field in error; followed by a status code (for example `20` accepted for processing, `21` missing or invalid information, which must be accompanied by a second status code naming what) and sometimes an entity code. STC03 is the action code, `WQ` accept or `U` reject; STC04 is the charge amount acknowledged (for one claim, its CLM02). A 277CA can come from the clearinghouse and again from the payer, so one claim may collect two. A 277CA rejection means the payer never adjudicated the claim: it is not a denial, will not appear on an 835, and the timely-filing clock keeps running.

```text
STC*A2:20*20261209*WQ*2180~
```

### 9.5 Remittance: 835 with a line denial

```text
ST*835*0001*005010X221A1~
BPR*I*48215.37*C*CHK************20261222~
TRN*1*0049912877*1999999999~
DTM*405*20261221~
N1*PR*PRAIRIE MUTUAL HEALTH PLAN~
N1*PE*KESTREL VALLEY MEDICAL CENTER*XX*1999999985~
LX*1~
CLP*70023318845*1*2180*512.40*250*CI*2634001234567*13*1~
NM1*QC*1*HALVORSEN*DANA****MI*PMH448120937~
SVC*HC:99284*890*470*0450*1~
CAS*CO*45*170~
CAS*PR*3*250~
SVC*HC:70450*1050*0*0350*1~
CAS*CO*11*1050~
LQ*HE*M76~
SVC*HC:80053*240*42.40*0300*1~
CAS*CO*45*197.60~
```

| Element | Read it as |
|---|---|
| `BPR02` | Total of the whole payment (many claims), 48,215.37; paid by check here, more often by electronic funds transfer |
| `TRN02` | Check or EFT trace number: used to match ("reassociate") the 835 with the bank deposit |
| `CLP01` | Patient control number = account `70023318845` |
| `CLP02` | Claim status: `1` processed as primary. `2` secondary, `3` tertiary, `4` denied (whole claim), `22` reversal of a previous payment, `19` primary and forwarded to another payer |
| `CLP03` to `CLP05` | Charge 2,180; paid 512.40; patient responsibility 250 |
| `CLP06` / `CLP07` | Claim filing indicator (`CI` commercial, `MA` Medicare Part A, `MB` Part B, `MC` Medicaid) / payer's claim control number (needed for a corrected claim in `REF*F8`) |
| `SVC` | Line: procedure, charge, paid, revenue code, units |
| `CAS` | Adjustment: group code, reason code (CARC), amount |
| `LQ*HE` | Remittance advice remark code (RARC), here M76: missing or invalid diagnosis |

Balancing: 2,180 minus contractual 170 and 197.60, minus denial 1,050, minus patient copay 250 equals 512.40. Every 835 must balance like this; posting systems reject files that do not. Note that one line was denied (`CO*11`, diagnosis inconsistent with procedure: the CT line needed the head-injury code linked) but the claim status is still `1`: counting denials by CLP02 = 4 alone misses line-level denials. `PLB` segments at the end carry provider-level adjustments (interest, recoupments of older overpayments) that belong to no single claim.

### 9.6 Claim lifecycle at a glance

```text
Discharge -> coding (DNFB queue) -> claim built -> scrubber edits -> 837 to clearinghouse
  -> clearinghouse edits (reject: back to work queue)
  -> 999 (syntax)  -> 277CA (accepted A2 / rejected A3, A6, A7, A8)
  -> adjudication (Medicare: no payment before day 14 for a clean electronic claim)
  -> 835 + EFT -> payment posting -> denial work queue -> corrected claim (freq 7) or appeal
  -> patient statement for PR amounts
```

### 9.7 Denial codes at a glance

Group codes: `CO` contractual obligation (provider writes off), `PR` patient responsibility (bill the patient), `OA` other adjustment, `PI` payer-initiated reduction.

| CARC | Meaning (paraphrased) | Usual root cause at the hospital |
|---|---|---|
| 1 / 2 / 3 | Deductible / coinsurance / copay | Not a denial: patient owes it (group PR) |
| 4 | Modifier inconsistent or missing | Coding |
| 11 | Diagnosis inconsistent with procedure | Coding or documentation |
| 16 | Claim lacks information (paired with a RARC saying what) | Registration or billing edit |
| 18 | Exact duplicate claim | Resubmission without frequency code 7 |
| 22 | Care may be covered by another payer (coordination of benefits) | Registration |
| 27 | Expenses incurred after coverage terminated | Eligibility not rechecked |
| 29 | Time limit for filing has expired | Claim stuck in a work queue |
| 45 | Charge exceeds fee schedule or contracted amount | Not a denial: contractual write-off |
| 50 | Not medically necessary | Clinical documentation, utilization review |
| 96 | Non-covered charge | Benefit design |
| 97 | Payment included in another service (bundled) | Coding |
| 197 | Precertification or authorization absent | Front-end authorization process |

Analysts who count every CAS as a denial overstate denials hugely: exclude group PR and CARC 45 (and other contractual adjustments) before computing a denial rate. CARCs are maintained by a code committee hosted by X12 and RARCs by CMS; both lists are published on x12.org and updated three times a year, so a code can be added, reworded or retired between your sample data and the customer's; claims analytics and denial work-up are covered in depth by other published skills. RARC pairings vary by payer: M76 with CARC 11 above is a plausible pairing, not a rule.

## 10. Code systems cheat sheet

Use real codes with your own short descriptions in sample data; CPT descriptors are AMA copyright and SNOMED CT is licensed (free in the US through NLM's UMLS licence). All examples below are real codes.

| System | Used for | Shape | Owner, cadence | Examples | Where it appears |
|---|---|---|---|---|---|
| ICD-10-CM | Diagnoses, all settings | Letter, digit, then a digit or letter (C4A, M1A exist); then optional decimal and up to 4 more characters (3 to 7 characters; `X` is a placeholder) | CDC NCHS and CMS; 1 October (and some April) | R55 syncope; R07.9 chest pain unspecified; A41.9 sepsis unspecified organism; J18.9 pneumonia unspecified organism; I21.4 NSTEMI; N39.0 urinary tract infection; S09.90XA head injury, initial encounter | v2 DG1-3; FHIR `Condition.code`, system `http://hl7.org/fhir/sid/icd-10-cm`; X12 HI (no decimal) |
| ICD-10-PCS | Inpatient hospital procedures | Exactly 7 alphanumeric characters, no letters I or O | CMS; 1 October | (look up before use) | 837I `HI*BBR` / `BBQ`; FHIR `Procedure.code` |
| CPT | Procedures and visits, outpatient and professional | 5 digits (Category II: 4 digits + F; Category III: 4 digits + T) | AMA; annual on 1 January | 99281 to 99285 ED visits; 70450 CT head without contrast; 71046 chest X-ray 2 views; 80053 comprehensive metabolic panel; 85025 CBC with differential; 93010 ECG interpretation | v2 OBR-4 or FT1-25; 837 SV1 or SV2 `HC:`; FHIR system `http://www.ama-assn.org/go/cpt` |
| HCPCS Level II | Drugs, supplies, services not in CPT | Letter + 4 digits | CMS; quarterly | J2405 ondansetron injection per 1 mg; G0378 hospital observation per hour | 837 `HC:`; drug lines with NDC in `LIN` |
| LOINC | Lab tests, vitals, document types | 1 to 7 digits, hyphen, check digit | Regenstrief; twice a year | 2345-7 glucose; 2160-0 creatinine; 718-7 hemoglobin; 2524-7 lactate; 8867-4 heart rate; 59408-5 SpO2 by pulse oximetry | v2 OBX-3 with `LN`; FHIR `Observation.code`, `http://loinc.org` |
| SNOMED CT | Clinical problems, findings | 6 to 18 digits, Verhoeff check digit | SNOMED International; US Edition from NLM twice a year | 22298006 myocardial infarction; 91302008 sepsis; 233604007 pneumonia; 29857009 chest pain | FHIR `Condition.code`, `http://snomed.info/sct`; v2 `SCT` |
| RxNorm | Medications (clinical drug concepts) | Numeric RXCUI | NLM; monthly | 1191 aspirin; 161 acetaminophen; 7052 morphine; 4337 fentanyl; 26225 ondansetron (ingredient level) | FHIR `MedicationRequest`, `http://www.nlm.nih.gov/research/umls/rxnorm` |
| NDC | Packaged drug products | 10 digits in 4-4-2, 5-3-2 or 5-4-1; billed as 11 digits 5-4-2 with a padding zero | FDA; continuous | (use the FDA directory; do not invent) | Dispensing and pharmacy systems; 837 `LIN*N4`; FHIR `http://hl7.org/fhir/sid/ndc` |
| MS-DRG | Inpatient payment group (Medicare) | 3 digits | CMS; fiscal year from 1 October (FY 2027 = grouper version 44, which added 14 and deleted 18 MS-DRGs, reportedly mostly in MDC 05 circulatory, MDC 08 musculoskeletal and MDC 13 female reproductive) | Long-standing numbers, (unverified) for v44: 871 / 872 septicemia or severe sepsis without ventilation over 96 hours, with / without MCC; 291 heart failure and shock with MCC; 470 major hip and knee joint replacement without MCC; 795 normal newborn. 291 and 470 sit in the MDCs that v44 reworked: confirm them in the v44 table before use | Grouper output; 837I `HI*DR` (situational); 835 `CLP11` |
| Revenue code (NUBC) | Department or type of charge on facility claims | 4 digits with leading zero | NUBC; as needed | 0450 emergency room; 0762 observation room; 0350 CT; 0320 diagnostic X-ray; 0300 laboratory; 0250 pharmacy; 0360 operating room; 0200 intensive care; 0120 semi-private room | Chargemaster; v2 FT1; 837I `SV201`; 835 `SVC04` |
| Type of bill | Facility type + care type + frequency | 4 characters with leading zero | NUBC | 0111 inpatient admit-through-discharge; 0131 outpatient; 0137 replacement of prior claim | UB-04 form locator 4; 837I CLM05 |

Shape gotchas: spreadsheets strip leading zeros (0450 becomes 450, NDC 0 padding vanishes); ICD-10 decimals are dropped on claims but kept in EHR displays; a lab's local test code is not LOINC until mapped; code sets change each 1 October (ICD-10, MS-DRG) and 1 January (CPT), so sample data must carry a plausible version for its date. Deeper coding work belongs to the published `icd10-cm` and `procedure-coding` skills.

## 11. Data sources and logs

| Source | What it records | Message or event and key fields | Owner | Freshness |
|---|---|---|---|---|
| FHIR API gateway or EHR web server | Every API request | Method, path, query, status, latency, client_id, user, patient context, scope | EHR integration or API team | Real time |
| OAuth / SMART authorization server | Launches, token grants and failures | client_id, grant_type, scope, error (`invalid_grant`, `invalid_client`) | Identity or EHR team | Real time |
| FHIR AuditEvent store | Audit of API access | type, subtype, action, outcome, agent, entity | EHR or cloud platform | Real time to daily export |
| Bulk Data job logs | Exports | Kick-off, status polls, file downloads, transactionTime | Data platform team | Per job |
| Cloud FHIR service platform logs | Operations on a managed FHIR store | Caller identity, operation, resource type | Cloud team | Minutes |
| PACS / VNA application log | Associations, DIMSE operations, QC actions | AE titles, IP, SOP class, status, accession | PACS administrator | Real time |
| Modality (scanner) log | Worklist queries, sends, errors | Local, vendor-specific, often only on the device | Clinical engineering, vendor | On request |
| DICOM audit (ATNA) syslog | Study access, queries, exports | Event ID, user, AE, study UID, accession | PACS administrator, security | Real time |
| DICOMweb access log | QIDO, WADO, STOW calls | URL, status, bytes, client | PACS or cloud team | Real time |
| Clearinghouse portal and reports | Front-end edits, rejections | Proprietary reports, 999, 277CA | Revenue cycle (patient financial services) | Hours |
| EDI files (270/271, 837, 835, 277CA) | Eligibility, claims, payments | ISA/GS/ST control numbers, CLM01, CLP, CAS | Revenue cycle, EDI analyst | Seconds (271) to weeks (835) |
| EHR billing work queues | Holds, edits, denials being worked | Account, queue, age, owner | Revenue cycle | Daily |

## 12. Metrics and benchmarks

| Metric | Definition | Computed from | Typical value | Source |
|---|---|---|---|---|
| API availability | Share of minutes with successful health checks or non-5xx responses | Gateway log | 99.5 to 99.9% monthly (site SLOs) | Rule of thumb |
| API latency p95 | 95th percentile of request latency by endpoint | Gateway log | Patient-context reads well under 1 s; searches 0.5 to 3 s | Rule of thumb |
| Token failure rate | Failed token requests divided by all token requests | Authorization server | Under 1% outside incidents | Rule of thumb |
| Bulk export duration | Kick-off to complete manifest | Bulk job log | Minutes for a small group, hours for large populations | Rule of thumb |
| Worklist miss rate | Exams acquired without a worklist match divided by all exams | PACS QC queue, MPPS | Low single-digit percent; higher with portables | Rule of thumb |
| Image store latency | MPPS COMPLETED to last image stored in PACS | PACS log | Seconds to a few minutes | Rule of thumb |
| Exam-end to final report | MPPS completed or exam end to ORU final | MPPS or RIS, ORU | ED CT often under 30 to 60 minutes; site targets vary | Rule of thumb (see `periop-ancillary-services.md`) |
| Eligibility response time | 270 sent to 271 received | Clearinghouse or EHR log | Under 20 s required by CAQH CORE; most in a few seconds | CAQH CORE rule |
| Eligibility error rate | 271s with AAA segments divided by all 271s | 271 files | A few percent; spikes on payer outages | Rule of thumb |
| Clearinghouse rejection rate | Claims rejected by 999 or 277CA divided by claims sent | 999, 277CA | Low single digits; target under 2% | Rule of thumb |
| Initial denial rate | Claims or dollars with a denial CARC (excluding PR and contractual) on first adjudication divided by all adjudicated | 835 | Roughly 10 to 15% of claims in recent industry surveys | Rule of thumb; varies by survey and payer mix |
| Days to payment | 837 sent to 835 posted | 837, 835 | Medicare about 14 to 30 days; commercial 20 to 45 | Rule of thumb |

## 13. Pitfalls and realism rules

- **FHIR logical ids are not MRNs**, differ between FHIR servers for the same patient, and can change after a merge. Never put an MRN where a logical id goes in sample data, and never join API logs to ADT on the id alone.
- **`entered-in-error` and `cancelled`** must be removed from FHIR counts, exactly as A11, A12 and A13 are handled in v2.
- **FHIR `recorded` versus event time.** AuditEvent `recorded` and gateway timestamps are the access time; `Encounter.period` and `Observation.effective` are clinical times. Do not compute waits from API log times.
- **Search results are paged.** Counting one request as one patient's full chart is wrong; follow `next` links or count by `req_id` chain.
- **PHI sits in query strings** of FHIR and DICOMweb logs; mask before indexing or label the index as PHI.
- **DICOM times have no time zone** and modality clocks drift. Use PACS receive time or MPPS time for turnaround metrics, and check skew per station before trusting StudyTime.
- **One accession can map to several studies** (a CT chest, abdomen and pelvis split by protocol) and one study to several accessions (a combined exam). Model it as many-to-many.
- **Study counts are not image counts.** A CT study is hundreds of C-STORE operations; alert on study-level or association-level rates, not raw store counts.
- **Synthetic DICOM UIDs** use the `2.25.` root; synthetic AE titles use the site convention (`KVMC_CT1`, `KVPACS`).
- **X12 delimiters are declared in the ISA**; read them from the file. Segment terminators are often followed by a newline, sometimes not.
- **ISA must be exactly 106 characters.** Synthetic files with unpadded ISA06 or ISA08 will not parse in real tools.
- **A 277CA rejection is not a denial**, and a CAS row is not a denial. Line-level denials sit under a claim with CLP02 = 1.
- **835s arrive in batches that cover many claims and dates of service**; they say nothing about the day the care happened. Revenue-cycle data is days to weeks old: never design a "real-time denial" use case from ADT.
- **Duplicates and reversals.** A corrected claim produces a CLP02 = 22 reversal and a new payment on the same 835 or a later one; net them before summing.
- **Test traffic.** ISA15 `T` files, `ZZTEST` patients, C-ECHO health checks and SMART sandbox clients all inflate volumes; filter them.
- **Invented identifiers** must look real but fail real checks: NPIs that fail the Luhn check, payer IDs and member IDs in local formats, no real bank routing numbers in BPR.

## 14. Use-case seeds

1. Is the ED CT scanner up and keeping pace? Imaging manager; associations and MPPS from `KVMC_CT1`, gaps longer than its usual idle time, image store latency.
2. Which studies are stuck in the PACS QC queue and why? PACS administrator; stores without accession, worklist C-FIND with zero matches, hand-keyed patient IDs.
3. Is someone harvesting images? Security operations; C-FIND with wildcard keys or C-MOVE to unknown AEs, DICOMweb bulk WADO from a new client.
4. Which SMART apps touch the most patients, and does that match their purpose? Privacy officer; gateway log grouped by client_id, distinct patient contexts per user per shift.
5. Is the bulk export to the accountable care partner running on time and only once? Data platform lead; kick-off, poll, download, 429s, transactionTime.
6. Are our FHIR APIs meeting certification and information-blocking expectations? Interoperability lead; availability and p95 latency per endpoint, 5xx during EHR downtime.
7. Which registration desk generates eligibility errors? Patient access manager; 271 AAA codes 72 and 75 by user and location.
8. Is a payer or the clearinghouse down? Revenue cycle director; 271 AAA 42 rate and 270 latency by payer, 999 volume missing for a day.
9. What is our true initial denial rate by root cause? Denials manager; 835 CAS excluding PR and contractual, mapped to front-end, middle and back-end causes.
10. Where does a claim lose time between discharge and payment? Chief financial officer; ADT A03 time, 837 send time, 277CA, 835 date, by payer.

## 15. Sources

Pages opened for verification (everything else is from working knowledge of the standards named in the text):

- [DICOM PS3.4 B.2.3, C-STORE status codes](https://dicom.nema.org/medical/dicom/current/output/chtml/part04/sect_B.2.3.html)
- [HL7 SMART App Launch, Backend Services](https://hl7.org/fhir/smart-app-launch/backend-services.html)
- [HL7 US Core roadmap (US Core to USCDI version mapping)](https://www.hl7.org/fhir/us/core/us-core-roadmap.html)
- [FHIR R5 Encounter (status codes, class, EncounterHistory, admission)](https://hl7.org/fhir/R5/encounter.html)
- [FHIR R5 AuditEvent (changes from R4: category, code, outcome)](https://hl7.org/fhir/R5/auditevent.html)
- [CMS fact sheet, Interoperability and Prior Authorization final rule CMS-0057-F (PDF)](https://www.cms.gov/files/document/fact-sheet-cms-interoperability-and-prior-authorization-final-rule-cms-0057-f.pdf)
- [AHIMA fact sheet, FY 2027 IPPS final rule (PDF)](https://my-live.ahima.org/media/zv2cqkiy/ahima-fact-sheet-cms-fy-2027-ipps-final-rule.pdf)
- [HFMA, FY 2027 final IPPS MS-DRG rate comparison (14 MS-DRGs added, 18 deleted)](https://www.hfma.org/payment-reimbursement-and-managed-care/fy-2027-final-ipps-ms-drg-rate-comparison-to-fy-2026-rates/)
- [X12 RFI 2105, STC03 and STC04 in the 277CA](https://x12.org/resources/requests-for-interpretation/rfi-2105-stc03-and-stc04-277ca)
- [Microsoft Learn, X12 997 acknowledgment error codes (same AK3/AK4/AK5/AK9 code values the 999 IK segments use)](https://learn.microsoft.com/en-us/azure/logic-apps/logic-apps-enterprise-integration-x12-997-acknowledgment)

Further reading (not opened for this file): [FHIR R4](https://hl7.org/fhir/R4/), [Bulk Data](https://hl7.org/fhir/uv/bulkdata/), [Subscriptions R5 Backport](https://hl7.org/fhir/uv/subscriptions-backport/), [HL7 v2-to-FHIR](https://build.fhir.org/ig/HL7/v2-to-fhir/), [DICOM standard](https://dicom.nema.org/medical/dicom/current/output/html/), [X12](https://x12.org), [CAQH CORE](https://www.caqh.org/core).
