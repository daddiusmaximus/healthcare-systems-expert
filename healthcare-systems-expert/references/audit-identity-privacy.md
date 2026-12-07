# EHR audit logs, identity and the privacy rules for log data

> **When to read this:** when a task touches who looked at which patient's record (audit and access logs, break-the-glass, snooping detection), how a person is identified in hospital data (the patient index and merges, the clinician at a shared badge-tap workstation), or what the privacy rules let you log, keep, analyse and show (minimum necessary, accounting of disclosures, retention, de-identification, breach notification, 42 CFR Part 2, information blocking). This file informs design; it is not legal advice.

## Contents
1. The 60-second mental model
2. Why the logs exist: what the rules require
3. What an EHR audit trail records
4. Standard audit formats: ASTM E2147, IHE ATNA, FHIR AuditEvent
5. Break-the-glass and restricted records
6. Patient identity: the master patient index, matching and merges
7. User identity at the shared clinical workstation
8. What normal access looks like by role
9. Detecting inappropriate access
10. Investigation and breach notification
11. Privacy rules that bound log analytics
12. Data sources and logs
13. Metrics and benchmarks
14. Pitfalls and realism rules
15. Use-case seeds
16. Sources

## 1. The 60-second mental model

- **Every chart touch is logged.** An enterprise electronic health record (EHR) writes an audit row when a user opens a chart, views a section (results, notes, medications), signs an order, prints or exports. One clinician generates hundreds to thousands of rows per shift. This is the "access log" or "audit trail", and it is the largest and most sensitive log in the hospital: it is itself protected health information (PHI).
- **The law requires the trail and its review, not a format.** The HIPAA Security Rule requires audit controls and regular review of activity; it never says which fields or how long. Formats come from the vendor, with three public standards as reference points: ASTM E2147 (what an access and disclosure log should hold), IHE ATNA (an XML audit message over syslog, common in imaging and integration products) and FHIR AuditEvent (the API-era equivalent).
- **Identity is the hard part, twice over.** The *patient* in a log line is an MRN (medical record number) that can be merged away tomorrow. The *user* is often invisible to the operating system: clinicians badge-tap into a shared Windows session, and only the single sign-on (SSO) layer and the EHR know who is really at the keyboard.
- **Most access is legitimate and messy.** A nurse on 4W opens 5 to 15 charts a shift; a registrar or coder opens hundreds. Snooping detection works by explaining each access with a treatment or business relationship (an encounter, care-team assignment, order, schedule, department) and flagging what cannot be explained, then ranking it with known-bad patterns (same surname, co-worker, VIP, neighbour).
- **The privacy rules then bound what you can do with the logs**: use the minimum necessary, keep review documentation six years, notify a breach within 60 days of discovery, de-identify before showing anyone, and treat substance-use-disorder programme records (42 CFR Part 2) as a special class.

## 2. Why the logs exist: what the rules require

The Health Insurance Portability and Accountability Act (HIPAA) Security Rule (45 CFR Part 164 Subpart C) is the root. "Required" specifications must be implemented; "addressable" ones must be implemented or a documented reasonable alternative used (addressable never means optional).

| Requirement | Citation | What it means for logs | Typical evidence an auditor asks for |
|---|---|---|---|
| Audit controls (standard, no sub-specifications) | 45 CFR 164.312(b) | Hardware, software or procedures that record and examine activity in systems holding electronic PHI (ePHI) | Audit logging enabled in the EHR, ancillaries, databases; list of logged systems |
| Information system activity review (required) | 164.308(a)(1)(ii)(D) | Regularly review audit logs, access reports, security incident tracking | Monthly or continuous privacy-monitoring reports, reviewer sign-off, tickets |
| Log-in monitoring (addressable) | 164.308(a)(5)(ii)(C) | Monitor log-in attempts and report discrepancies | Failed log-in reports, lockout alerts |
| Unique user identification (required) | 164.312(a)(2)(i) | Every user has a unique ID so actions trace to a person | No shared accounts; generic accounts justified and restricted |
| Emergency access procedure (required) | 164.312(a)(2)(ii) | A way to get ePHI in an emergency | Break-glass accounts and break-the-glass record access, both logged |
| Automatic logoff (addressable) | 164.312(a)(2)(iii) | End sessions after inactivity | Workstation lock and EHR time-out settings |
| Integrity (standard) | 164.312(c)(1) | Protect ePHI, including logs, from improper alteration | Write-once storage, restricted admin rights on the log store |
| Person or entity authentication (standard) | 164.312(d) | Verify the user is who they claim | SSO, multi-factor authentication (MFA) records |
| Documentation retention (required) | 164.316(b)(2)(i) | Keep required *documentation* six years from creation or last effective date | Policies, risk analyses, activity-review records kept six years |
| Sanctions policy (required) | 164.308(a)(1)(ii)(C) | Apply sanctions to workforce members who violate policy | Sanction log tied to investigations |
| Accounting of disclosures (Privacy Rule) | 164.528 | Patient may request a list of certain disclosures over the prior six years | Release-of-information (ROI) disclosure log |
| Certified EHR: auditable events and tamper resistance | 45 CFR 170.315(d)(2), standard at 170.210(e) | The audit log must record the content of ASTM E2147-18 sections 7.1.1, 7.1.2 and 7.1.6 to 7.1.9 plus changes to user privileges; record when audit-log status or end-user-device encryption status changes; time synchronised per 170.210(g); detect alteration | Vendor certification; audit-status events |
| Certified EHR: audit reports | 170.315(d)(3) | Sort and report audit data by those fields | Built-in access-report tool |

**The Security Rule update is not law.** HHS proposed a major revision on 6 January 2025 (removing the required/addressable distinction, mandatory MFA and encryption, asset inventory and network map, among others). HHS's mid-2026 regulatory agenda moved the target date for a final rule from May 2026 to July 2027 and, per trade and law-firm reports, listed it among long-term actions; agenda dates are not binding, and the rule could also be revised or withdrawn. As of December 2026 the existing rule is what is in force. Do not present the proposals as requirements.

**The truth about retention.** HIPAA's six years applies to documentation the rules require (policies, risk analyses, records of reviews and incidents; the Privacy Rule's parallel is 164.530(j)). It does not explicitly say "keep raw audit logs six years". In practice organisations keep the EHR access log online for a period that varies by site (often one to several years) and archived for six years or longer, because (a) the activity-review and investigation records that must be kept six years are only defensible if the rows behind them still exist, (b) privacy investigations often reach back years ("my ex worked there in 2023"), and (c) state medical-record and litigation-hold rules apply. Security-tool logs in a SIEM (security information and event management platform) are often kept far shorter (90 days hot, a year cold is common). State the local policy, not a federal number.

**Enforcement themes worth knowing** (Office for Civil Rights, OCR, of the Department of Health and Human Services, HHS): OCR's settlements repeatedly cite failure to review audit logs and failure to terminate access, not just the snooping itself.

| Case | Year | Theme | Amount |
|---|---|---|---|
| UCLA Health System | 2011 | Employees repeatedly viewed celebrity patients' records | $865,500 |
| Memorial Healthcare System (Florida) | 2017 | A former affiliated-physician-office employee's log-in was used daily from April 2011 to April 2012 to reach about 80,000 patients' ePHI; 115,143 people affected in all; access policies not implemented and activity not reviewed | $5.5 million |
| Yakima Valley Memorial Hospital | 2023 | 23 ED security guards viewed 419 patients' records without a job-related purpose | $240,000 |
| Montefiore Medical Center | 2024 | An employee stole data on 12,517 patients and sold it to an identity-theft ring; police, not the hospital's own review, discovered it | $4.75 million |

## 3. What an EHR audit trail records

### 3.1 Event types

| Category | Examples | Why it matters |
|---|---|---|
| Authentication | Log-in, log-out, failed log-in, password change, secure re-authentication for signing | Ties a session to a person; failed log-ins feed account-attack detections |
| Context | Department or log-in location chosen at sign-in (for example "KVMC ED"), workstation ID, patient-context switch | The department explains why a user sees a patient list |
| Patient lookup | Search by name, MRN, date of birth; patient list open; "recent patients" | Name search for a patient with no relationship is the classic snooping signal |
| Chart access | Open chart, view encounter, view a specific activity (results, notes, medications, imaging, demographics) | The core access row |
| Clinical actions | Order entry and signing, documentation, medication administration, result acknowledgment | Strong evidence of a care relationship |
| Output | Print, export, download, fax, report run, copy to clipboard (where logged) | Exfiltration and bulk-disclosure signals |
| Release and disclosure | Release-of-information request fulfilled, disclosure logged for accounting | Feeds the 164.528 accounting |
| Restricted access | Break-the-glass prompt shown, reason given, access granted or abandoned | Reviewed by privacy, usually daily |
| Demographic and identity | Address, phone, guarantor, insurance changes; merges; new MRN created | Medical identity theft and duplicate-record signals |
| Security administration | Role or template changes, new user, access granted, audit setting changed | Privilege escalation; ONC requires logging audit disablement |
| Messaging | In-basket and secure chat messages opened or sent | Workload studies; occasionally evidence in investigations |

### 3.2 Common fields

Whatever the vendor, an access row reduces to the same eight things. Use this as the canonical schema when building sample data or a detection.

| Field | Meaning | Gotchas |
|---|---|---|
| Event time | When the action happened | Vendor store may be local time without offset; SIEM feeds may be UTC; daylight-saving duplicates the 01:00 hour in November |
| User ID | EHR user record, usually mapped to network login | EHR user ID and Active Directory login may differ; the mapping table is its own data source |
| User role or template | Security class, job code, provider type | Role at the time of access, not today's role: keep history |
| Log-in department / context | Department or location chosen at log-in | Float staff log in to their home department and work elsewhere |
| Workstation / device | Hostname or IP of the client; for virtual desktops, the *endpoint* name may be separate from the virtual machine | Virtual desktop logs often show the server, not the device the clinician touched |
| Patient | MRN (sometimes an internal patient ID) | Merged MRNs: resolve before joining (section 6) |
| Encounter | Visit or contact number, if the action was in an encounter | Chart-level views may have no encounter |
| Action and object | Activity name or metric, plus the item touched (note ID, order ID) | Vendor-specific vocabulary; hundreds of distinct action names |

**Epic-style and Oracle Health-style specifics.** Epic records chart activity in its access log and exposes it through built-in access-log reports and its reporting database; it also offers a syslog security-event feed for SIEM products, whose event names and fields vary by version and configuration (any event names you show should be labelled *illustrative* unless taken from a public integration guide). Epic's efficiency reporting (Signal) is built on a separate user-action log of clicks and time. Oracle Health (Cerner) has an audit service whose data has historically been reviewed through its P2Sentinel product, and uses patient-provider relationships ("PPR") as its treatment-relationship signal (section 5). Research papers on EHR audit logs describe both vendors' logs as event streams of user, patient, action, time and workstation, which matches the canonical schema above.

### 3.3 Audit logs as a workload lens

Researchers measure EHR time, after-hours work ("work outside work"), documentation time and inbox burden from these logs (for example the work of Sinsky, Adler-Milstein and Kannampallil and colleagues), and vendors sell efficiency dashboards built on them. Caution: events are points, not durations. Time is inferred by summing gaps between events and cutting gaps longer than an idle threshold that each study or vendor chooses (there is no standard; a few minutes is common), so the result swings with the threshold, and vendor dashboards and research papers on the same clinicians disagree. Never present a per-clinician time figure without stating the method.

### 3.4 Scale

Rule of thumb, varies widely with what the vendor logs: a 400-bed hospital on an enterprise EHR produces millions of access rows a day, and the full system (Kestrel Valley Health) tens of millions. A single physician chart review can emit 50 to 200 rows. Plan storage and joins accordingly, and remember the volume is itself PHI: the analytics platform holding it needs the same access control and its own audit trail.

## 4. Standard audit formats: ASTM E2147, IHE ATNA, FHIR AuditEvent

### 4.1 ASTM E2147

ASTM E2147 (Standard Specification for Audit and Disclosure Logs for Use in Health Information Systems; the edition ONC references is E2147-18) defines two logs: an **access log** (who accessed which patient's information, when, from where, and what was done) and a **disclosure log** (what was released outside the organisation, to whom, why, and under what authority). The ONC (Office of the National Coordinator for Health IT, now ASTP/ONC) certification standard at 45 CFR 170.210(e) references it by section number (7.1.1, 7.1.2, 7.1.6 to 7.1.9), so certified EHRs must capture at least those elements; the standard's own text is paywalled, so describe its content at the level above rather than quoting field lists. A disclosure log is what you need to answer an accounting-of-disclosures request; an access log is what you need for snooping review. Most EHRs implement both, in different places (the ROI module holds disclosures).

### 4.2 IHE ATNA

IHE (Integrating the Healthcare Enterprise) Audit Trail and Node Authentication (ATNA) has three parts: authenticate nodes with mutual TLS (transaction ITI-19), keep clocks consistent (Consistent Time, ITI-1, NTP) and send audit records to an audit record repository (Record Audit Event, ITI-20). The message is XML in the DICOM (Digital Imaging and Communications in Medicine) PS3.15 Annex A.5 schema, which descends from RFC 3881, carried in syslog (RFC 5424 over TLS per RFC 5425, or UDP per RFC 5426). You meet it in PACS (picture archiving and communication systems), vendor-neutral archives, health information exchange (HIE) gateways, and integration products.

| Element | Key attributes | Values to know |
|---|---|---|
| `EventIdentification` | `EventID`, `EventActionCode`, `EventDateTime`, `EventOutcomeIndicator`, `EventTypeCode` | Action: C create, R read, U update, D delete, E execute. Outcome: 0 success, 4 minor failure, 8 serious failure, 12 major failure |
| `ActiveParticipant` (one or more) | `UserID`, `AlternativeUserID`, `UserName`, `UserIsRequestor`, `RoleIDCode`, `NetworkAccessPointID`, `NetworkAccessPointTypeCode` | Access point type 1 machine name, 2 IP address |
| `AuditSourceIdentification` | `AuditSourceID`, `AuditEnterpriseSiteID`, `AuditSourceTypeCode` | Which system wrote the record |
| `ParticipantObjectIdentification` (zero or more) | `ParticipantObjectID`, `ParticipantObjectTypeCode`, `ParticipantObjectTypeCodeRole`, `ParticipantObjectIDTypeCode`, `ParticipantObjectQuery`, `ParticipantObjectDetail` | Type 1 person, 2 system object; role 1 patient, 3 report (used for studies), 24 query |

Common `EventID` codes (DICOM code system "DCM"): 110100 Application Activity, 110103 DICOM Instances Accessed, 110104 DICOM Instances Transferred, 110106 Export, 110107 Import, 110110 Patient Record, 110112 Query, 110113 Security Alert, 110114 User Authentication. `EventTypeCode` refines them: 110122 Login and 110123 Logout under User Authentication; under Security Alert, 110127 Emergency Override Started and 110138 Emergency Override Stopped (Security Alert type codes, DICOM CID 403). Products differ in what they map to these: one open-source archive uses them for an administrator's super-user log-in and log-out, others for a patient-record override, so read the vendor's audit documentation before building a break-the-glass rule on them.

A radiologist's workstation opens Dana Halvorsen's ED head CT study in PACS (abridged; shape per DICOM PS3.15 A.5, values synthetic):

```xml
<85>1 2026-12-06T15:42:09.311-06:00 kv-pacs01 PACS 2210 IHE+RFC-3881 - <?xml version="1.0" encoding="UTF-8"?>
<AuditMessage>
  <EventIdentification EventActionCode="R" EventDateTime="2026-12-06T15:42:09.311-06:00" EventOutcomeIndicator="0">
    <EventID csd-code="110103" codeSystemName="DCM" originalText="DICOM Instances Accessed"/>
  </EventIdentification>
  <ActiveParticipant UserID="pnair" UserIsRequestor="true" NetworkAccessPointID="KV-RAD-WS022" NetworkAccessPointTypeCode="1"/>
  <AuditSourceIdentification AuditSourceID="KVPACS01" AuditEnterpriseSiteID="KVMC"/>
  <ParticipantObjectIdentification ParticipantObjectID="40718265^^^KVH^MR" ParticipantObjectTypeCode="1" ParticipantObjectTypeCodeRole="1">
    <ParticipantObjectIDTypeCode csd-code="2" codeSystemName="RFC-3881" originalText="Patient Number"/>
  </ParticipantObjectIdentification>
  <ParticipantObjectIdentification ParticipantObjectID="2.25.195820465197012983712490534455871032169" ParticipantObjectTypeCode="2" ParticipantObjectTypeCodeRole="3">
    <ParticipantObjectIDTypeCode csd-code="110180" codeSystemName="DCM" originalText="Study Instance UID"/>
    <ParticipantObjectDescription>
      <Accession Number="CT2600041275"/>
    </ParticipantObjectDescription>
  </ParticipantObjectIdentification>
</AuditMessage>
```

Reading it: `<85>` is syslog facility 10 (security/authorization) severity 5 (notice); the MSGID `IHE+RFC-3881` marks an ATNA payload; user `pnair` read (R) successfully (0) the study whose accession (in the `Accession` child of `ParticipantObjectDescription`) is `CT2600041275` for MRN 40718265, sent as an HL7 CX string with its assigning authority. The study UID uses the `2.25` root (a UUID written as a decimal number), this skill's convention for invented UIDs. Real products often send an ISO OID as the assigning authority, and the exact schema version varies by product. Patient name is often included in `ParticipantObjectName`; it is omitted here, and should be masked in any shared sample.

### 4.3 FHIR AuditEvent

FHIR (Fast Healthcare Interoperability Resources) R4 `AuditEvent` keeps the ATNA model: `type` and `subtype` (codings; for REST calls type `rest` with subtype the interaction such as `read` or `search-type`), `action` (C R U D E), `recorded`, `outcome` (0, 4, 8, 12), `purposeOfEvent`, `agent[]` (`who`, `type`, `requestor`, `network.address`, `purposeOfUse`), `source` (`observer`), `entity[]` (`what`, `role`, `query`, `securityLabel`). R4 has no `patient` element: the patient is an entity. R5 added `patient`, `encounter`, `authorization` and `severity` and made `outcome` a structure. IHE's Basic Audit Log Patterns (BALP) profile tells servers how to fill it for FHIR API calls. For how API and FHIR logs are read in general, see `fhir-dicom-x12.md`.

A patient-access app (third-party, via the portal's SMART on FHIR authorisation) reads Dana's lab results:

```json
{
  "resourceType": "AuditEvent",
  "type": {"system": "http://terminology.hl7.org/CodeSystem/audit-event-type", "code": "rest"},
  "subtype": [{"system": "http://hl7.org/fhir/restful-interaction", "code": "search-type"}],
  "action": "E",
  "recorded": "2026-12-07T08:15:44-06:00",
  "outcome": "0",
  "agent": [
    {"who": {"display": "Patient 40718265 (portal account)"}, "requestor": true,
     "purposeOfUse": [{"coding": [{"system": "http://terminology.hl7.org/CodeSystem/v3-ActReason", "code": "PATRQT"}]}]},
    {"who": {"display": "client_id kv-fhir-app-0193"}, "requestor": false,
     "network": {"address": "198.51.100.24", "type": "2"}}
  ],
  "source": {"observer": {"display": "KVH FHIR server"}},
  "entity": [
    {"what": {"reference": "Patient/kvh-40718265"},
     "type": {"system": "http://terminology.hl7.org/CodeSystem/audit-entity-type", "code": "1"},
     "role": {"system": "http://terminology.hl7.org/CodeSystem/object-role", "code": "1"}},
    {"type": {"system": "http://terminology.hl7.org/CodeSystem/audit-entity-type", "code": "2"},
     "role": {"system": "http://terminology.hl7.org/CodeSystem/object-role", "code": "24"},
     "query": "T2JzZXJ2YXRpb24/cGF0aWVudD1rdmgtNDA3MTgyNjUmY2F0ZWdvcnk9bGFib3JhdG9yeQ=="}
  ]
}
```

Entity type 1 is a person and 2 a system object; role 1 is patient and 24 query, the same codes as ATNA. The `query` is base64 of `Observation?patient=kvh-40718265&category=laboratory`; 198.51.100.24 is a documentation-reserved address. `PATRQT` (patient requested) is a v3 purpose-of-use code; treatment is `TREAT`, emergency treatment (the break-the-glass purpose) is `ETREAT`, operations `HOPERAT`, payment `HPAYMT`.

### 4.4 One schema across three formats

| Canonical field | ASTM E2147 access log | IHE ATNA | FHIR R4 AuditEvent | Typical EHR-native |
|---|---|---|---|---|
| Time | Date and time | `EventDateTime` | `recorded` | Access instant |
| User | User identification | `ActiveParticipant@UserID` (requestor) | `agent.who` (requestor true) | User ID |
| Role | (implementation) | `RoleIDCode` | `agent.type` / `agent.role` | Security class, job code |
| Device | Access location / device | `NetworkAccessPointID` | `agent.network.address` | Workstation ID |
| Patient | Patient identification | `ParticipantObjectID` (role 1) | `entity.what` (Patient) | MRN / patient ID |
| Action | Type of action | `EventActionCode` + `EventID` | `action` + `type`/`subtype` | Activity or metric name |
| Data touched | Patient data accessed | other `ParticipantObject`s | other `entity` | Note, order, report ID |
| Outcome | (implementation) | `EventOutcomeIndicator` | `outcome` | Often absent: failures may not be logged |
| Reason | Disclosure purpose (disclosure log) | Usually absent; some IHE profiles and products add a purpose-of-use element (check the product's schema version) | `purposeOfEvent` / `agent.purposeOfUse` | Break-the-glass reason only |

## 5. Break-the-glass and restricted records

Two different things share the name. Keep them apart in every use case.

| | Break-the-glass (patient record) | Break-glass account (system administration) |
|---|---|---|
| What | A user without routine access to a *restricted chart* asserts a reason and proceeds | A sealed privileged account (domain admin, EHR admin, firewall admin) used when normal admin paths fail |
| Who uses it | Clinicians, registrars, coders, many times a day | IT, rarely (should be near zero) |
| Logged where | EHR access log, restricted-access report | Directory, privileged-access vault, the target system |
| Normal rate | Tens to hundreds of times a day in a large hospital (rule of thumb; depends on how much is restricted) | A few times a year; every use is an incident review |
| HIPAA anchor | Emergency access and minimum necessary | Emergency access procedure, 164.312(a)(2)(ii) |

**What triggers a patient break-the-glass prompt** (configuration varies by site): records flagged confidential or VIP (executives, celebrities, public officials); employee-patients; behavioural health, substance-use treatment, HIV, reproductive or genetic records; patients with a protective order or "no information" status; and sometimes any chart outside the user's department or without a care relationship. Epic-style: the user sees a warning, chooses a reason (for example direct patient care, scheduling, billing), may type a comment, re-enters a password, and gets time-limited access (often hours); each step is logged and a daily report goes to the privacy office. Oracle Health-style: the user is asked to declare a relationship to the patient (the patient-provider relationship prompt) before the chart opens; the declared relationship and its reason are logged, and declared-but-unsupported relationships are the review target. Abandoning the prompt is itself a useful signal (curiosity that thought better of it).

**Where restriction lives in feeds.** In HL7 v2 ADT, PV1-16 is the VIP indicator (user-defined table 0099) and PD1-12 the protection indicator; some sites use them, many keep restriction only inside the EHR. The same pseudo-location rules apply as elsewhere (see `hl7v2-reference.md`). An ED registration for a flagged employee-patient, with PV1-16 set:

```
PV1|1|E|KVED^WR^^KVMC|||||||||||||Y|||3104462207
```

PV1-2 `E` (emergency), PV1-3 the waiting-room pseudo-location, PV1-16 `Y`, PV1-19 the visit number. In FHIR, restriction travels as `meta.security` labels: confidentiality `R` (restricted) or `V` (very restricted) from the v3 Confidentiality code system, and policy codes such as `42CFRPart2`.

**Detection note.** Break-the-glass is not misconduct; it is the designed path. The useful questions are: is this user's break-the-glass rate far above peers; were the reasons generic; was there a later clinical action that corroborates the reason; and did the user break the glass on a co-worker.

## 6. Patient identity: the master patient index, matching and merges

**Floor to data.** A registrar (patient access representative) searches before creating a patient; in the ED the quick-registration path favours speed, so duplicates are born there and in urgent care. The enterprise master patient index (EMPI) links MRNs across facilities and systems; the health information management (HIM) department's data-integrity team works the duplicate queue and performs merges, typically within days.

| Concept | Meaning | Data footprint |
|---|---|---|
| Duplicate | One person with two MRNs | Two MRNs later merged; history split until then |
| Overlay | Two people in one MRN (wrong patient chosen) | Most dangerous; correction is a manual unmerge and record move |
| Overlap | Same person with different MRNs across facilities or systems | Linked (not merged) in the EMPI |
| Merge | Non-surviving MRN retired into the survivor | HL7 ADT A40 (merge patient, patient identifier list) with an MRG segment; older A18 and A34 are deprecated |
| Link / unlink | Records associated without merging | A24 / A37 |
| Identifier change | Change an MRN without merging | A47 |

Matching: deterministic rules (exact on a set of fields) and probabilistic scoring (Fellegi-Sunter style weights on name, date of birth, sex, address, phone, last four of the Social Security number), with two thresholds: auto-link above, human review between, new record below. Real-world friction: twins, juniors and seniors, transposed dates of birth, hyphenated and changing surnames, and newborns. The Joint Commission has required a distinct naming method for newborns since 2019 (its example builds the name from the mother's first name, in a form like "Halvorsen, Danasgirl") because generic "Baby Girl" names collide in the same nursery; unidentified trauma patients get alias names under a site convention. IHE profiles for this: PIX (Patient Identifier Cross-referencing) and PDQ (Patient Demographics Query).

The day after her ED visit, HIM merges a duplicate MRN created by quick registration into Dana's record:

```
MSH|^~\&|EHR|KVMC|KVIE|KVH|20261207091502-0600||ADT^A40^ADT_A39|MSG00093321|P|2.5.1
EVN|A40|20261207091500-0600|||rbeck^Beck^Rhonda
PID|1||40718265^^^KVH^MR||HALVORSEN^DANA||19840317|F
MRG|40991502^^^KVH^MR
```

MSH-9 is `ADT^A40^ADT_A39`; EVN-5 is the operator (`rbeck`); PID-3 is the surviving MRN; MRG-1 the retired MRN 40991502.

**Why it matters for audit analytics.**
- Audit rows written before the merge carry the old MRN. Resolve every MRN through the merge history before joining access to encounters, or the treatment relationship will be missed and a legitimate ED nurse will look like a snooper.
- An overlay corrupts both directions: one patient's accesses explain another's chart.
- Test patients (surname `ZZTEST` at Kestrel Valley) and training environments generate access that must be excluded, and training users sometimes open production charts by mistake.
- Demographic edits clustered on one MRN (address, phone and insurance changed within minutes, then a new portal account) are a medical-identity-theft pattern; so is one person's insurance used under several MRNs.

## 7. User identity at the shared clinical workstation

At Kestrel Valley, clinicians tap a badge at a shared workstation; the EHR runs in a virtual desktop. That pattern is common in large US hospitals (smaller sites often run a local EHR client with only an SSO agent) and it splits identity across layers.

| Layer | Who it sees | Typical log source | Events that matter |
|---|---|---|---|
| Endpoint operating system | Often a generic or kiosk account (for example a per-unit Windows account), not the clinician | Windows Security event log | 4624 logon (type 2 interactive, 7 unlock, 10 remote interactive, 11 cached), 4625 failure, 4634/4647 logoff, 4800/4801 lock/unlock, 4778/4779 session reconnect/disconnect (4800/4801 and 4778/4779 appear only if "Other Logon/Logoff Events" auditing is enabled) |
| Badge and SSO agent | The clinician, by badge and PIN or fingerprint | SSO server (Imprivata's product, long called OneSign and now marketed as Imprivata Enterprise Access Management, is the most common in hospitals) | Badge tap, proximity-card enrolment, authentication success or failure, fast user switch, application password injected, walk-away lock |
| Directory | The clinician's domain account, as authenticated by SSO | Active Directory domain controllers, cloud identity provider | 4768/4769 Kerberos tickets, 4771 pre-authentication failure, 4740 lockout, MFA prompts |
| Virtual desktop | The clinician's session, roaming between devices | Citrix Virtual Apps and Desktops, Omnissa (formerly VMware) Horizon | Session launch, disconnect, reconnect from a different client name |
| EHR | The EHR user, log-in department, workstation | EHR access log and security feed | Log-in, context, chart access (section 3) |

**The attribution trap.** On a shared workstation the Windows logon may be `KVED-KIOSK` for every nurse who touched it all day, or the SSO product may switch Windows users quickly. A SOC (security operations centre) analyst who attributes a USB copy or web visit by Windows account will blame the wrong person or nobody. Join the endpoint event to the SSO tap that preceded it on the same host, and the EHR log-in on the same host, by time window. Expect gaps: tap-outs are missed when a clinician walks away, so the session belongs to the previous user until walk-away lock fires or the next tap arrives.

**Roaming.** A physician taps on `KV-5W-WS003`, walks to `KV-5W-WOW04`, taps again, and the same virtual-desktop session reconnects there. The virtual desktop log shows one session with two client names; the EHR may log the virtual machine name for both. Device-level attribution needs the virtual desktop's client-name field.

Illustrative event shapes (vendor formats vary; field names here are not a vendor's published schema):

```
2026-12-06T14:52:17-06:00 kv-sso01 SSO: event=badge_tap result=success user=mokafor badge=B5501842 host=KV-ED-WS014 method=prox+pin action=fast_user_switch prev_user=jlindgren
2026-12-06T14:52:19-06:00 kv-vdi-ctl02 VDI: event=session_reconnect user=mokafor session=EHR-PRD-1188 client_name=KV-ED-WS014 vm=KVVDI-EHR-0412
2026-12-06T14:52:31-06:00 kv-ehr-sec EHR-SEC: event=LOGIN result=success user=mokafor dept=KVMC_ED workstation=KVVDI-EHR-0412 client=KV-ED-WS014
2026-12-06T14:53:02-06:00 kv-ehr-sec EHR-SEC: event=CHART_OPEN user=mokafor mrn=40718265 enc=3104458821 activity=Triage workstation=KVVDI-EHR-0412
```

Read as one story: a nurse (`mokafor`) taps her badge at ED workstation 14 at 14:52, taking over from `jlindgren`; her virtual desktop session reconnects; she logs in to the ED context and opens Dana Halvorsen's chart in the triage activity 22 minutes after Dana's 14:31 arrival. The EHR records the virtual machine as the workstation; only the `client` value ties the access to the physical device in the ED. Every value follows the reference-hospital conventions.

**Other identity cases.**
- **Electronic prescribing of controlled substances (EPCS):** the Drug Enforcement Administration (DEA) requires two-factor authentication at signing (21 CFR Part 1311), identity proofing, and two-person logical access control to grant the right. Signing events show a second factor (token, biometric).
- **Remote access:** clinicians reading from home through a gateway; the EHR log shows an external or gateway workstation. After-hours remote chart access by non-clinical staff is a scenario worth scoring.
- **Mobile devices:** shared handhelds (KVMC has about 1,900) are checked out per shift; the device log shows the device, the app log shows the user.
- **Vendor and service accounts:** interface, reporting and integration accounts touch thousands of patients by design; exclude them from snooping baselines but monitor them for interactive use. Vendor support accounts should be time-boxed.
- **Terminated users:** human-resources termination time versus account disable time is a classic audit metric; any EHR activity after termination is a top-priority alert (the Memorial Healthcare case).

## 8. What normal access looks like by role

Orders of magnitude per shift, rules of thumb that vary by site and build. They exist so that sample data looks right and so baselines start sensible.

| Role | Which patients | Charts per shift | Typical activities | When |
|---|---|---|---|---|
| Staff nurse (inpatient) | Assigned patients on own unit, plus a few covered at breaks | 5 to 15 | Flowsheets, medication administration, notes, orders view | Shift-aligned (07:00-19:30, 19:00-07:30) |
| ED nurse | Assigned rooms and triage queue | 15 to 40 | Triage, flowsheets, medication administration | 24/7, bursts with arrivals |
| Charge nurse | Whole unit | 20 to 60 | Census board, assignments, brief views | Shift-aligned |
| Float / resource nurse | Different unit each shift | 5 to 15 | As staff nurse | Log-in department may not match the unit |
| Hospitalist / attending | Own list, consults, cross-cover at night | 15 to 40 | Notes, orders, results review | Day plus evening charting from home |
| Resident | Team list, overnight cross-cover of many | 15 to 60 | Notes, orders | Long and overnight shifts |
| Consultant | Patients with a consult order | 5 to 20 | Notes, results | Daytime |
| Registrar | Arriving and scheduled patients, by name search | 30 to 150 | Demographics, insurance, consent | ED 24/7; clinics daytime |
| Scheduler | Scheduled patients | 50 to 200 | Appointments, demographics | Business hours |
| Coder / biller | Discharged accounts: inpatient coding usually within days of discharge, denials, audits and rebills weeks to months later | 20 to 100 | Notes, results, charges | Business hours, often remote |
| HIM / ROI specialist | Requested records, any patient | 20 to 100 | Print, export, disclosure entries | Business hours |
| Case manager / social worker | Unit or service caseload | 10 to 30 | Notes, payer details | Daytime |
| Pharmacist | Verification queue, all units | 100 to 300 (brief) | Order verification, medication history | 24/7 |
| Lab, imaging, therapy staff | Patients with an order in their department | 20 to 100 | Orders, results entry | 24/7 for core services |
| Student | Patients assigned by preceptor | 1 to 5 | Read-mostly | Rotation days |
| Researcher / study coordinator | Study cohort under an approved protocol | Few to tens | Reports, approved chart review | Daytime; charts outside the protocol's cohort are the flag, so the cohort list is a join source |
| EHR analyst / IT | Test patients; production charts only on tickets | Few | Build, troubleshooting | Any; production access should link to a ticket |

What makes the baseline work: most legitimate access is explained by an encounter on the user's unit or service, an order the user's department fulfils, a schedule entry, a care-team or treatment-team assignment, a consult, or a work queue item (coding, ROI). Coding and billing look alarming without the account work queue; pharmacists look alarming without the verification queue.

## 9. Detecting inappropriate access

### 9.1 The scenario library

| Scenario | Signal | Joins needed | False-positive traps |
|---|---|---|---|
| Self-access | User opens own chart | User to employee to patient identity (name, date of birth, address) | Some sites allow viewing own record via the portal only; policy-dependent |
| Family member (same surname, same address) | Surname plus address or phone match | Employee demographics from HR | Common surnames; household of the patient is a real caregiver |
| Co-worker | Patient is an employee | HR roster | Occupational health staff; employee clinics |
| VIP / newsworthy | Access to flagged or media-reported patient | VIP flag, news list | Large legitimate care teams |
| Neighbour | Address within a radius or same street | Geocoding | Rural towns where everyone lives nearby |
| Former spouse, ex-partner | Surname and past-address history | HR history, sometimes complaint-driven | Hard to automate; usually complaint-triggered |
| No treatment relationship | No encounter, order, schedule, team or queue item ties user to patient | All operational joins | Missing joins (merges, other facility, upstream systems not loaded) |
| Access long after care | Access months after last encounter | Encounter history | Coders, quality abstraction, litigation, research with approval |
| Deceased patient | Access after date of death | Death date | Autopsy, HIM completion, billing |
| High-volume browsing | Patients per shift far above peer group | Peer baselines by role and department | Charge nurses, pharmacists, registrars |
| Name search without relationship | Search by name, then open, no work context | Search events | Registrars legitimately search by name |
| Restricted-record overuse | Break-the-glass rate above peers | Restricted-access log | Behavioural health and employee-health staff |
| Terminated or on-leave user | Any activity after HR end date or during leave | HR feed | HR date errors; contractor end dates |
| Shared or generic account | Same account on many hosts at once, or patterns of different people | SSO and EHR log-ins | Legitimate kiosk accounts for non-PHI functions |
| Unusual place or time | Remote at 02:00 by a day-shift registrar | Network, VPN, workstation location | Night coders, travellers |
| Bulk print or export | Many prints or exports in a short window | Print and export events | Discharge packets, ROI batch jobs |
| Identity-theft edits | Demographics, insurance, address changed then reverted | Demographic audit | Normal registration correction |

### 9.2 How the inference works

1. **Normalise** access rows to the canonical schema; resolve MRNs through merge history; map EHR user to HR employee to SSO identity; drop service accounts and test patients.
2. **Explain** each user-patient-day pair: does a treatment, payment or operations reason exist? Join to encounters at the user's department, care-team assignments, orders placed or fulfilled, scheduling, consult orders, work queues, and the same-encounter co-access of colleagues (if the rest of the team opened the chart, the float nurse probably did too). This is the idea behind explanation-based auditing in the research literature (Fabbri and LeFevre): most accesses can be explained by a path through hospital data, and the unexplained remainder is small enough to review.
3. **Score** unexplained access with scenario weights (relationship to the patient beats volume), peer-group deviation (role, department, shift), and history (previous sanctions, recent resignation notice).
4. **Review** a ranked queue, not a stream. The volume problem is real: raw rules flood reviewers, and a programme that cannot keep up is itself an audit finding ("failure to review").

Commercial patient-privacy monitoring tools do this as a product, among them Imprivata (which acquired FairWarning; its product is now marketed as Imprivata Patient Privacy Intelligence), Protenus (acquired by Bluesight, the drug-diversion analytics company, in early 2025) and Iatric Systems' Haystack (current status unverified). KLAS Research publishes a periodic patient-privacy-monitoring report that tracks this consolidating market. Check current product names before naming them to a customer.

### 9.3 Detection logic (SQL-like pseudo-code)

Co-worker access without a relationship:

```sql
SELECT a.user_id, a.mrn_resolved, MIN(a.event_time) AS first_access, COUNT(*) AS n_rows
FROM access a
JOIN hr_employee e_pat ON e_pat.patient_mrn = a.mrn_resolved      -- patient is an employee
JOIN hr_employee e_usr ON e_usr.ehr_user_id = a.user_id
LEFT JOIN relationship r ON r.user_id = a.user_id AND r.mrn = a.mrn_resolved
     AND a.event_time BETWEEN r.valid_from AND r.valid_to + INTERVAL '30' DAY
WHERE r.user_id IS NULL
  AND e_usr.employee_id <> e_pat.employee_id                        -- self-access is a separate rule
  AND (e_usr.department_id = e_pat.department_id OR e_usr.manager_id = e_pat.manager_id)
GROUP BY a.user_id, a.mrn_resolved;
```

Activity after termination:

```sql
SELECT a.user_id, h.termination_time, MIN(a.event_time) AS first_after, COUNT(DISTINCT a.mrn_resolved) AS patients
FROM access a
JOIN hr_employee h ON h.ehr_user_id = a.user_id
WHERE h.termination_time IS NOT NULL AND a.event_time > h.termination_time
GROUP BY a.user_id, h.termination_time;
```

Peer-relative volume outlier:

```sql
WITH daily AS (
  SELECT user_id, role, login_dept, CAST(event_time AS DATE) AS d, COUNT(DISTINCT mrn_resolved) AS pts
  FROM access WHERE user_type = 'human' GROUP BY 1,2,3,4),
peer AS (
  SELECT role, login_dept, PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY pts) AS med,
         PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY pts) AS p99
  FROM daily GROUP BY 1,2)
SELECT d.* FROM daily d JOIN peer p USING (role, login_dept)
WHERE d.pts > GREATEST(p.p99, 3 * p.med);
```

## 10. Investigation and breach notification

**Who and how.** The privacy office (privacy officer and analysts) owns access investigations; the security office owns account compromise; HR and the manager own sanctions; legal is involved for law enforcement or litigation. Steps: alert or complaint, pull the user's full activity for the period, establish whether a work reason existed (talk to the manager, check assignments), interview the user, decide, document, apply the sanction tier (from education to termination), and run the breach risk assessment. Complaint-driven cases often start with a patient asking "who looked at my record?": HIPAA gives no right to an access list (an "access report" was proposed in 2011 and never finalised), but many hospitals provide one or investigate on request, and some state laws go further.

**Is it a breach?** Under 45 CFR 164.402 an impermissible use or disclosure of unsecured PHI is presumed a breach unless a documented risk assessment shows a low probability of compromise, considering four factors: (1) the nature and extent of the PHI, including identifiers and likelihood of re-identification; (2) the unauthorised person who used it or received it; (3) whether the PHI was actually acquired or viewed; (4) the extent of mitigation. Exceptions cover unintentional, good-faith access by a workforce member acting within scope, inadvertent disclosure between authorised people at the same organisation, and cases where the recipient could not reasonably have retained the information. Deliberate snooping is not good faith; the audit log usually answers factor 3 ("actually viewed") directly.

**Deadlines.**
- Individuals: without unreasonable delay and no later than 60 calendar days after discovery (164.404).
- Media: if more than 500 residents of a state or jurisdiction are affected, prominent media outlets in that area, same deadline (164.406).
- HHS: for 500 or more, at the same time as individuals; for fewer than 500, a log submitted within 60 days after the end of the calendar year (164.408).
- **Discovery** is the first day the breach is known, or by exercising reasonable diligence would have been known, to any workforce member other than the person committing it. An alert sitting unreviewed in a queue can start the clock; this is why alert backlogs are a compliance risk, not just an efficiency one.
- States add their own breach laws and sometimes shorter deadlines; business associates must notify the covered entity (164.410).

## 11. Privacy rules that bound log analytics

**Minimum necessary** (164.502(b), 164.514(d)): uses, disclosures and requests of PHI must be limited to the minimum necessary, and that includes privacy monitoring and security analytics (health care operations). The exceptions are narrow: disclosures to or requests by a provider for treatment, disclosures to the patient, under authorisation, to HHS, or required by law. Internal *uses* for treatment are still governed by role-based access policies (164.514(d)(2)), which is exactly what the access log polices. For log analytics this means: role-based access to the audit data set, masking names and free text the analysis does not need, and dashboards that show counts by default with drill-down restricted to investigators.

**Accounting of disclosures** (164.528): on request, a list of disclosures over the previous six years, delivered within 60 days (one 30-day extension), the first in any 12 months free. It excludes disclosures for treatment, payment and operations, to the patient, under authorisation, for the facility directory, of limited data sets, and several others; it includes, for example, public health reports, disclosures to law enforcement, court orders and impermissible disclosures (a confirmed snooping breach is an impermissible *use* within the organisation, so local counsel decides how it is recorded). The HITECH Act's extension to treatment-payment-operations disclosures through an EHR was proposed in 2011 and not finalised. The data needed comes from the ROI system and from interface logs for automated public-health feeds.

**Retention**: see section 2. Rules of the analytics platform should say how long the platform keeps raw access rows versus derived alerts and case files.

**De-identification** (164.514(b)): two methods. Expert determination (a qualified statistician documents very small re-identification risk) or Safe Harbor: remove all 18 identifier types for the individual and relatives, employers and household members, and have no actual knowledge the rest could identify the person.

| # | Safe Harbor identifier | Where it hides in logs |
|---|---|---|
| 1 | Names | PID-5, audit `UserName` (staff names are not patient PHI, but patient names are) |
| 2 | Geographic subdivisions smaller than a state; first three ZIP digits allowed only if that three-digit area holds more than 20,000 people, otherwise 000 | PID-11, geocoded neighbour analytics |
| 3 | All date elements except year directly related to the individual (birth, admission, discharge, death), and all ages over 89 (aggregate as 90 or older) | Access timestamps place the patient in care on that date, so treat them as dates related to the individual; encounter dates in the same row certainly are |
| 4 | Telephone numbers | PID-13, SSO enrolment |
| 5 | Fax numbers | ROI logs |
| 6 | E-mail addresses | Portal logs |
| 7 | Social Security numbers | PID-19, matching logs |
| 8 | Medical record numbers | Every audit row |
| 9 | Health plan beneficiary numbers | IN1, eligibility logs |
| 10 | Account numbers | PID-18 |
| 11 | Certificate and license numbers | Driver's licence in registration |
| 12 | Vehicle identifiers and serial numbers, including licence plates | Parking, security logs |
| 13 | Device identifiers and serial numbers | Implant and pump logs tied to a patient |
| 14 | Web URLs | Portal URLs with patient IDs in the path |
| 15 | IP addresses | Portal and FHIR API logs (patient's home IP) |
| 16 | Biometric identifiers, including finger and voice prints | Biometric sign-in at the portal |
| 17 | Full-face photographs and comparable images | Registration photos, DICOM secondary captures |
| 18 | Any other unique identifying number, characteristic or code | Visit numbers, accession numbers, FHIR resource IDs |

A **limited data set** (164.514(e)) may keep dates, city, state, five-digit ZIP and ages, with the 16 direct identifiers removed, for research, public health or operations under a data use agreement. Practical consequence: an audit log is very hard to Safe-Harbor de-identify (its timestamps are dates of care for the patient), so privacy-analytics data usually stays identified inside the covered entity, and anything shown outside it (a vendor workshop, a demo) should be synthetic.

**Hashing is not de-identification.** An 8-digit MRN space has 100 million values; an unkeyed hash of an MRN is reversed by hashing all of them in seconds. Use keyed tokenisation (HMAC with a secret held by the covered entity) and still treat the result as PHI if the key exists inside the same organisation. A re-identification code is allowed under 164.514(c) only if it is not derived from identifiers and the mechanism is not disclosed.

**42 CFR Part 2** (substance-use-disorder records): applies to federally assisted programmes that hold themselves out as providing substance-use-disorder diagnosis, treatment or referral, for example an addiction-medicine unit or a specialist clinic; a general ED or medical unit is usually not a "programme" unless that is its primary function. The February 2024 final rule aligned Part 2 with HIPAA (a single consent can cover future treatment, payment and operations; HIPAA-style breach notification applies; penalties follow HIPAA's), with compliance required by 16 February 2026, the date from which HHS OCR also began taking Part 2 complaints and breach reports. What stays special: records cannot be used against the patient in legal proceedings without consent or a court order, disclosures carry a notice prohibiting redisclosure, and many EHRs segment Part 2 notes behind break-the-glass and flag them with security labels. For analytics: keep Part 2 sources tagged, exclude their content from general dashboards, and expect stricter review of any access.

**Information blocking** (21st Century Cures Act; 45 CFR Part 171): providers, health IT developers and health information networks must not unreasonably interfere with access, exchange or use of electronic health information (EHI). Effects on this topic: results and notes are released to the patient portal promptly by default, and a delay must fit an exception (preventing harm, privacy, security, infeasibility and others); the privacy and security exceptions are the documented basis for withholding a restricted record, so the restriction decision should be logged. Developers and networks face civil money penalties; providers face "appropriate disincentives" through CMS (Centers for Medicare and Medicaid Services) programmes, set by a 2024 final rule. Portal and API access logs are the evidence of what was released when.

**PHI in machine data** (for designers of log pipelines and demos):

| Source | PHI inside | Treat by |
|---|---|---|
| EHR access log | MRN, encounter, often patient name, timestamps | Restrict; tokenise MRN for analytics; no export outside |
| HL7 v2 messages and interface-engine logs | Full demographics, results, notes in OBX-5 | Mask PID, NK1, IN1, OBX-5 before indexing broadly |
| ATNA and FHIR audit | Patient IDs, queries (decode base64), names | As access log |
| URLs, query strings, web proxy logs | Patient IDs, names in search parameters | Strip query strings or tokenise |
| Application error logs and stack traces | Whatever object was being processed | Scrub at source; restrict |
| File names and print-queue logs | "Halvorsen_Dana_discharge.pdf" | Mask document names |
| DICOM headers | Name, MRN, birth date, accession | De-identify per the DICOM PS3.15 Annex E confidentiality profiles; burned-in pixel text needs separate handling |
| Device logs | Patient ID entered at pump or monitor | Restrict |

## 12. Data sources and logs

| Source | What it records | Message or event and key fields | Owner | Freshness |
|---|---|---|---|---|
| EHR access log | Every chart view and action | User, role, department, workstation, MRN, encounter, activity, time | EHR security / privacy office | Real time in the EHR; reporting database nightly |
| EHR security-event feed | Log-ins, failures, break-the-glass, admin changes | Syslog, vendor event names (illustrative), user, host, result | EHR technical team to SOC | Near real time |
| Restricted-access (break-the-glass) report | Prompt, reason, comment, outcome | User, patient, reason code, time | Privacy office | Daily review |
| Release-of-information system | Disclosures for accounting | Patient, recipient, purpose, date, authority | HIM | Real time; often an outsourced vendor |
| EMPI / merge log | Matches, merges, unmerges | ADT A40 with MRG-1; EMPI task queue | HIM data integrity | Real time (ADT); merges days after duplicates |
| SSO server | Badge taps, fast user switch, authentication | User, badge, host, method, result | Identity / end-user computing | Real time |
| Directory (Active Directory, cloud identity) | Authentication, lockouts, group changes | Event IDs 4624, 4625, 4740, 4768, 4769, 4771; group changes | Identity team | Real time |
| Virtual desktop broker | Sessions, reconnects, client names | User, session, client name, virtual machine | End-user computing | Real time |
| Endpoint OS logs | Local logons, unlocks, USB, processes | Windows Security events; generic accounts | Desktop / SOC | Real time to minutes |
| PACS and ancillary audit | Study access, export | ATNA ITI-20 records | Imaging informatics | Real time |
| Patient portal and FHIR API | Patient and proxy log-ins, downloads, app access | Portal events; FHIR AuditEvent; client ID, IP | Digital / interoperability team | Real time |
| HR system | Hire, transfer, leave, termination, manager | Employee ID, dates, department | HR | Daily feed; terminations sometimes late |
| Privacy-monitoring tool | Alerts, cases, dispositions | Scenario, score, reviewer, outcome | Privacy office | Daily batch typical |

## 13. Metrics and benchmarks

| Metric | Precise definition | Computed from | Typical value or benchmark | Source |
|---|---|---|---|---|
| Explained-access rate | Share of user-patient-day pairs with a treatment, payment or operations explanation | Access log plus relationship joins | Most accesses are explainable; the exact share depends on how many sources are joined (rule of thumb: aim to explain the large majority before tuning rules) | Rule of thumb |
| Alerts per 1,000 users per month | Alerts entering the review queue | Monitoring tool | Site-specific; tune so reviewers can clear the queue | Rule of thumb |
| Confirmed-violation rate | Confirmed violations divided by reviewed alerts | Case dispositions | Site-specific | — |
| Time to investigate | Alert creation to disposition, median | Case system | Must leave room inside the 60-day breach clock | 164.404 bounds it |
| Break-the-glass events per day | Count, and per user versus peer | Restricted-access log | Depends on restriction policy | — |
| Terminated-account lag | HR termination time to EHR and directory disable, median and 95th percentile | HR feed plus account logs | Same day is the common internal target | Rule of thumb |
| Post-termination activity | Count of accounts with any activity after termination | As above | Target zero | — |
| Duplicate-record rate | Duplicate MRNs divided by total MRNs | EMPI | Secondary sources commonly quote about 8 to 12 percent (or about 10 percent, attributed to AHIMA); AHIMA has promoted a target of 1 percent or less. There is no standard definition of the rate, so compare only within one site's method | (unverified; secondary sources only) |
| Merge backlog | Open potential-duplicate tasks older than N days | EMPI queue | Site-specific | — |
| Accounting request turnaround | Request to delivery | ROI system | Within 60 days, one 30-day extension | 164.528 |

## 14. Pitfalls and realism rules

1. **Do not attribute by Windows account on shared workstations.** Join to SSO and EHR log-ins on the same host and time.
2. **Resolve merges before joining.** Old MRNs in audit rows break treatment-relationship inference and create false snooping alerts.
3. **"Break-the-glass" is two things.** Patient-record override versus emergency admin account; never mix them in one metric.
4. **HIPAA does not set a log format or a raw-log retention period.** Say "six years for required documentation; raw-log retention is local policy".
5. **Patients have no HIPAA right to an access report.** The 2011 proposal was never finalised; hospitals may still provide one.
6. **Snooping is usually a breach.** Deliberate viewing without a work reason is not the good-faith exception; run the four-factor assessment.
7. **The breach clock starts at discovery, including constructive discovery.** An ignored alert can start it.
8. **Hashing an MRN is not de-identification.** Small identifier spaces are reversible without a secret key.
9. **Timestamps are PHI.** Audit logs cannot meet Safe Harbor with dates intact.
10. **Time zones and daylight saving.** Kestrel Valley is UTC-6 in December; access logs in the EHR may be local without offset, SIEM copies in UTC. The November fall-back hour duplicates timestamps.
11. **Service accounts dominate volume.** Exclude interface and reporting accounts from human baselines, then monitor them separately.
12. **Realistic sample data:** nurses touch tens of charts, registrars and pharmacists hundreds; night shift is quieter but not silent; coders access days after discharge and again weeks or months later for denials; most break-the-glass reasons are "direct patient care"; every person and identifier follows `reference-hospital.md`, test patients are `ZZTEST`, and every vendor event name you invent is labelled illustrative.
13. **Never show real audit data in a workshop.** It is PHI about patients and personnel data about staff. Build synthetic logs.
14. **Part 2 is not "all addiction data".** It attaches to qualifying programmes, not to every opioid-use diagnosis in the ED.

## 15. Use-case seeds

1. "Who looked at our employee-patients' charts without a care reason this week?" Privacy officer. Access log plus HR roster plus relationship joins.
2. "Did any terminated user touch a chart?" CISO and HR. HR termination time versus EHR and directory activity.
3. "Which break-the-glass users are far above their peers?" Privacy officer. Restricted-access log by role and department.
4. "Who was really at `KV-ED-WS014` when that USB copy happened?" SOC analyst. Endpoint event joined to SSO tap and EHR log-in.
5. "Is our duplicate-record problem getting worse, and where are duplicates born?" HIM director. EMPI tasks and A40 merges by registration area.
6. "Can we answer an accounting-of-disclosures request in a day?" HIM and compliance. ROI log plus public-health interface logs.
7. "Show the VIP admitted last night: who opened the chart and why?" Privacy officer. VIP flag (PV1-16 or EHR flag) and access log.
8. "How much after-hours charting are our hospitalists doing?" Chief medical information officer. Access-log event gaps after shift end.
9. "Are third-party apps pulling patient data, and how much?" Interoperability lead. FHIR AuditEvent by client ID.
10. "Is our alert backlog putting us at risk on the 60-day clock?" Chief privacy officer. Case-system ages.
11. "Spot medical identity theft at registration." Revenue cycle and privacy. Demographic-change bursts and insurance reuse across MRNs.

## 16. Sources

Pages opened or checked during verification:

- [45 CFR 170.210, certification standards including (e) audit content (Cornell LII)](https://www.law.cornell.edu/cfr/text/45/170.210)
- [HHS: Snooping by hospital security guards leads to $240,000 HIPAA settlement (Yakima Valley Memorial, June 2023)](https://www.hhs.gov/about/news/2023/06/15/snooping-medical-records-by-hospital-security-guards-leads-240-000-hipaa-settlement.html)
- [HHS: OCR settles malicious insider cybersecurity investigation for $4.75 million (Montefiore, February 2024)](https://www.hhs.gov/about/news/2024/02/06/hhs-office-civil-rights-settles-malicious-insider-cybersecurity-investigation.html)
- [Fierce Healthcare: Feds push back HIPAA Security Rule overhaul to July 2027](https://www.fiercehealthcare.com/health-tech/feds-push-back-hipaa-security-rule-overhaul-july-2027)
- [Thoma Bravo: Bluesight acquisition of Protenus](https://www.thomabravo.com/press-releases/bluesight-expands-compliance-capabilities-and-strengthens-platform-through-acquisition-of-protenus)
- [DICOM PS3.16 CID 403 Security Alert Type](https://dicom.nema.org/medical/dicom/current/output/chtml/part16/sect_CID_403.html)
- [dcm4chee archive documentation: Security Alert audit message](https://dcm4chee-arc-cs.readthedocs.io/en/latest/security/audit/security-alert.html)
- [DICOM PS3.15 Section A.5, Audit Trail Message Format Profile](https://dicom.nema.org/medical/dicom/current/output/chtml/part15/sect_A.5.html)
- [HIPAA Journal: OCR's record settlement with Memorial Healthcare System (2017)](https://www.hipaajournal.com/ocr-record-hipaa-settlement-memorial-healthcare-system-8695/)
- [Alston & Bird: HHS delays HIPAA Security Rule to 2027 (July 2026)](https://www.alston.com/en/insights/publications/2026/07/hhs-delays-hipaa-security-rule-2027)
- [HIPAA Journal: 16 February 2026 compliance deadline for the Part 2 final rule](https://www.hipaajournal.com/february-16-2026-compliance-deadline-part-2-final-rule/)

Also cited by section from the regulation text, without a page opened in verification: 45 CFR 164.308, 164.312, 164.316, 164.402 to 164.410, 164.502(b), 164.514, 164.528; 42 CFR Part 2; 45 CFR Part 171; 21 CFR Part 1311; FHIR R4 AuditEvent.
