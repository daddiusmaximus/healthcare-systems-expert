# Splunk mapping: getting hospital data in, protecting it, and turning it into answers

> **When to read this:** the target platform is Splunk. This file says how each Kestrel Valley Medical Center (KVMC) data source lands in Splunk (ingestion path, sourcetype, index), how to break and extract HL7 v2, how to protect protected health information (PHI) inside Splunk, which Splunk products fit which use case, and gives working Search Processing Language (SPL) for the core hospital patterns. The rest of the skill is platform-neutral; the floor logic behind each recipe lives in `ed-patient-flow.md` (section 9) and `hl7v2-workflows.md` (sections 3 and 9).

Checked against pages opened in December 2026 (section 11): role-based field filters, the business associate agreement page, the AI Toolkit rename and the `EXTRACT ... in <field>` syntax. HEC timestamp behaviour and the Splunkbase HL7 apps rest on search summaries (official REST page, Splunk Community answers, Splunkbase listings). The other `props.conf`, `transforms.conf`, `macros.conf` keys and SPL commands are standard and widely used but were not re-checked line by line against the current spec, and none of the SPL has been run here: test it in a lab before anyone relies on it. Other product statements are marked *(unverified)*. Every sourcetype, index, lookup and vendor export layout invented for KVMC is a convention for examples, not a Splunk or vendor default.

## Contents
1. The 60-second mental model
2. Data sources and how they land in Splunk
3. HL7 v2 in Splunk: breaking, timestamps, extraction
4. Index design and PHI controls
5. Modelling: CIM, lookups, enrichment
6. Splunk products by use-case family
7. SPL recipes
8. Dashboards and workshops
9. Pitfalls and realism rules
10. Use-case seeds
11. Sources

## 1. The 60-second mental model

- **Hospitals emit events; Splunk stores events; the questions are about state.** "How many are in the waiting room" is rebuilt by replaying ADT (admit, discharge, transfer) events per visit in event-time order. That is a `stats latest(...) by visit` pattern over a look-back longer than the longest stay, not a counter.
- **The integration engine is the front door.** At KVMC every HL7 v2 message passes through the engine cluster `KVIE`. The right design is an extra outbound route on `KVIE` that forwards a copy of selected feeds to Splunk. Splunk never sits in the clinical path and never acknowledges a clinical message.
- **Three clocks per HL7 message.** EVN-6 (when it happened, then EVN-2), MSH-7 (when the sender built the message) and `_indextime` (when Splunk received it). Splunk's `_time` will normally be MSH-7. Hospital metrics must use EVN-6; pipeline health uses `_indextime` minus MSH-7.
- **Splunk becomes a PHI system.** Raw HL7, EHR audit logs, dispensing records and FHIR traffic all carry names, medical record numbers (MRNs) and diagnoses. Index design, roles, masking, retention and Splunk's own audit trail (`_audit`) are part of the design, not an afterthought.
- **No standard clinical data model exists in Splunk.** The Common Information Model (CIM) covers security and IT sources (authentication, network, endpoint, change and similar). For HL7 you bring your own field-naming convention (section 3.4). The HL7 apps on Splunkbase are not a foundation: the HL7 Add-On for Splunk (app 3283) is archived and unsupported, last updated in 2020, and the Conducive App for HL7 (app 1750) is a third-party product listed as not supported (both from search summaries of the Splunkbase listings, December 2026).

## 2. Data sources and how they land in Splunk

Suggested sourcetypes follow the colon-separated `vendor:product:format` style; the KVMC names below are conventions for examples. "Index" refers to the design in section 4.

| Source (owner) | What it records | Practical ingestion path | Suggested sourcetype | Index | Freshness |
|---|---|---|---|---|---|
| HL7 v2 copies from `KVIE`: ADT, orders (ORM/OML), results (ORU), scheduling (SIU), pharmacy (RDE/RAS), charges (DFT) (integration team) | Every registration, move, order, result | Engine HTTP destination posting each message to the HTTP Event Collector (HEC) raw endpoint; or engine writes rolling files read by a universal forwarder (UF); or engine sends over plain TCP to a forwarder TCP input. Not MLLP into Splunk (3.2) | `hl7:v2`, with `source` = engine channel, e.g. `KVIE:ADT_OUT_SPLUNK` | `kv_phi_hl7` | Seconds |
| Engine logs and statistics: queue depth, errors, ACK/NAK, connection state (integration team) | Interface health | UF on engine hosts for log files; scripted or modular input polling the engine's statistics API (engine-specific) | `kvie:engine:log`, `kvie:engine:stats` | `kv_ops_integration` (still restricted: error logs quote message fragments) | Seconds to minutes |
| ED tracking-board events (ED informatics, EHR analysts) | Arrival, triage, provider assigned, rooming, departure, with acuity | Vendor-dependent: event export or reporting query via DB Connect; layout *illustrative* (7.4) | `kvh:edtrack:json` | `kv_phi_ed` | Near real time to minutes, by build |
| EHR audit / access log (EHR analysts, privacy office) | Who opened which chart, which action | Vendor-dependent: scheduled export file, reporting-database query through Splunk DB Connect, or syslog. Layout is vendor-proprietary *(illustrative here)* | `ehr:audit` | `kv_phi_audit` | Minutes to daily, by vendor and build |
| Single sign-on and badge tap at shared workstations, directory, Windows security events, virtual desktop brokers (identity and EUC teams) | Who was at which workstation when | Syslog via Splunk Connect for Syslog (SC4S) or a syslog server plus UF; Windows events via UF with the Splunk Add-on for Microsoft Windows | per add-on (e.g. `XmlWinEventLog`) | `kv_sec` | Seconds |
| FHIR server and API gateway logs, FHIR AuditEvent (integration, app teams) | API calls, app access to patient data | Gateway access logs (JSON) via UF or HEC event endpoint; AuditEvent resources pulled by a modular input or pushed by HEC | `kvh:fhir:gateway`, `fhir:auditevent:json` | `kv_phi_api` | Seconds |
| DICOM and PACS logs, IHE ATNA audit (imaging IT) | Study access, transfers, modality worklist | ATNA syslog (RFC 5424, DICOM audit XML payload) to SC4S; PACS application logs via UF | `kvh:pacs:log`, `dicom:atna:xml` | `kv_phi_imaging` | Seconds |
| Dispensing cabinets (pharmacy) | Withdrawals, wastes, returns, overrides, discrepancies | DB Connect against the cabinet vendor's reporting database, or a scheduled CSV export to a UF-monitored drop *(layout illustrative)* | `adc:txn` | `kv_phi_meds` | 5 minutes to nightly |
| Barcode medication administration / eMAR (EHR) | Administrations and scans | HL7 RAS from `KVIE` (same path as HL7 above) or EHR reporting export | `hl7:v2` or `kvh:bcma` | `kv_phi_meds` | Seconds to nightly |
| Device gateways, alarms, device-security platforms (clinical engineering, security) | Alarms (ORU^R40), pump events, device inventory and risk | Device gateway HL7 copy via `KVIE`; device-security platforms by their own Splunk app or API *(check Splunkbase per vendor)* | `hl7:v2`, vendor sourcetypes | `kv_ops_devices` (alarms carry patient context: restrict) | Seconds |
| Nurse call and real-time location (RTLS) (facilities, nursing informatics) | Calls, response, staff presence | Vendor syslog, database or API; often via the engine as HL7 *(illustrative)* | `kvh:nursecall`, `kvh:rtls` | `kv_ops_floor` | Seconds |
| Network and location: wireless controllers, network access control (network team) | Client associations, device profiling, network access | Syslog to SC4S, or the vendor's add-on (section 6) | per add-on | `kv_net` | Seconds to minutes |
| Building and environmental: building management, refrigerators, pressure rooms (facilities) | Temperatures, pressure, alarms | Operational-technology gateway or OPC UA/Modbus collector to HEC; Edge Processor near the source (section 6) | `kvh:bms` | `kv_ops_facility` | Seconds to minutes |
| X12 claims and remittances, clearinghouse logs (revenue cycle) | 837/835/277 batches, rejections | File drop read by UF; clearinghouse portal reports | `kvh:x12:log` | `kv_phi_rev` | Daily |
| Reporting database / data warehouse (EHR reporting team) | Nightly truth: visits, locations, orders | DB Connect scheduled inputs into lookups or a summary index | `kvh:report:<table>` (an Epic-style site's reporting database is Clarity) | `kv_phi_report` | Nightly |
| Contact center, telehealth, patient portal (digital team) | Calls, sessions, logins | Platform logs through APIs or add-ons into the platform; application metrics and traces via OpenTelemetry to Splunk Observability Cloud, which does not use indexes | per product | `kv_ops_digital` (logs only) | Seconds |

## 3. HL7 v2 in Splunk: breaking, timestamps, extraction

### 3.1 Event breaking

An HL7 v2 message is one event. Segments end in a carriage return (`\r`, hex 0D), not a newline. Files written by engines may use `\r`, `\r\n` or `\n`, and files that keep MLLP framing contain `\x0b` (start block) and `\x1c\r` (end block). Break before every `MSH|`, never on line ends:

```
# props.conf on the first full Splunk instance that parses (heavy forwarder or indexer tier; Splunk Cloud: deploy in an app)
[hl7:v2]
SHOULD_LINEMERGE = false
LINE_BREAKER = ([\r\n\x0b\x1c]+)(?=MSH\|)
TRUNCATE = 200000
TIME_PREFIX = ^MSH\|(?:[^|]*\|){5}
TIME_FORMAT = %Y%m%d%H%M%S%z
MAX_TIMESTAMP_LOOKAHEAD = 19
# set CHARSET to the feed's real encoding (MSH-18); many feeds are ASCII or Windows-1252.
# .conf files have no inline comments: keep comments on their own lines.
CHARSET = UTF-8

# props.conf on the universal forwarder, so load balancing does not split a message
[hl7:v2]
EVENT_BREAKER_ENABLE = true
EVENT_BREAKER = ([\r\n\x0b\x1c]+)(?=MSH\|)
```

Why each line: `LINE_BREAKER`'s first capture group is the text thrown away between events, and the lookahead keeps `MSH|` in the next event. `SHOULD_LINEMERGE = false` stops Splunk from re-joining lines. `TRUNCATE` defaults to 10,000 bytes, and an ORU carrying an embedded report or a base64 PDF (OBX-5, type ED) is far bigger: truncation silently cuts the tail segments. Two file traps: the very first message of an MLLP-framed file still starts with `\x0b` (nothing precedes it for the breaker to consume), so `^MSH` fails on it; strip framing at the engine instead. Batch files wrapped in `FHS`/`BHS` ... `BTS`/`FTS` leave the header glued to the first message and the trailer to the last. Over HEC, the raw endpoint (`/services/collector/raw`) applies these line-breaking and timestamp rules. The event endpoint (`/services/collector/event`) takes one event per JSON object and skips line breaking, so the engine must send one message per event. It also ignores the timestamp inside the event unless the JSON carries `time` (epoch seconds) or the URL adds `?auto_extract_timestamp=true` (from about 8.0); without either, `_time` is receipt time. This rests on search summaries of the HEC REST endpoint documentation and Splunk Community answers, not on the page itself: test it on the site's version.

The `TIME_PREFIX` skips MSH-2 to MSH-6 (five fields after `MSH|`) and lands on MSH-7. `MAX_TIMESTAMP_LOOKAHEAD = 19` fits `20261206143207-0600`. Senders that send minutes only (`202612061432`) or fractional seconds will not match this format: test every feed, and if one feed differs, give it its own sourcetype.

### 3.2 Why not let Splunk speak MLLP

MLLP (minimal lower layer protocol) is a TCP framing with an application acknowledgment: the sender waits for an ACK before sending the next message. A Splunk TCP input does not send HL7 ACKs, so a sender pointed at it would stall or resend. The engine already holds the connection, retries, queues and archives; adding a Splunk route there costs one channel and gives a store-and-forward buffer when Splunk is down. Ask the integration team for: a filtered copy (only the triggers needed), MSH-10 preserved, no transformation of the copy, and the channel name in the HEC `source` field.

### 3.3 Which time is `_time`

- `_time` = MSH-7 (props above) is simple and nearly always present, but it is send time. A queued message keeps its original MSH-7 and shows up late; a back-entered event has an MSH-7 later than the event.
- Using EVN-6 as `_time` at index time is tempting but fragile: EVN-6 is often empty, and a failed timestamp falls back to another time (the previous event's, or receipt time) with only a `DateParserVerbose` warning in `splunkd.log` that nobody reads.
- Recommendation: keep `_time` = MSH-7, extract EVN-6 and EVN-2 at search time as `event_time`, and in state and metric searches set `| eval _time=event_time` after filtering. Measure two lags: MSH-7 minus EVN-6 (back-entry) and `_indextime` minus `_time` (pipeline and queue flush). Annotate both with a downtime calendar lookup.
- Search time ranges filter on `_time` (MSH-7), so look back further than the longest stay (48 hours for the ED, longer for inpatient census) and then filter on `event_time`.

### 3.4 Field-naming convention

There is no standard. Use lower-case `segment_field_component`, one-based like the standard: `msh_9`, `msh_10`, `evn_6`, `pid_3_1`, `pid_5_1`, `pv1_2`, `pv1_3`, `pv1_3_1` (point of care), `pv1_3_2` (room), `pv1_3_3` (bed), `pv1_19`. Add a few semantic aliases with FIELDALIAS for dashboards: `visit_id` = `pv1_19`, `patient_class` = `pv1_2`. Do not extract every field of every segment: dozens of mostly empty fields slow searches and clutter the field picker.

### 3.5 Search-time extraction (recommended)

Index-time extraction (`INDEXED_EXTRACTIONS`, `WRITE_META`) adds indexed fields per event and cannot be fixed after the fact; HL7 field use varies by feed and changes with EHR upgrades. Extract at search time with `props.conf` so the fields appear in every search:

```
# props.conf, search tier
[hl7:v2]
EXTRACT-msh = ^MSH\|(?:[^|\r\n]*\|){7}(?<msh_9>[^|\r\n]*)\|(?<msh_10>[^|\r\n]*)\|(?<msh_11>[^|\r\n]*)
EXTRACT-evn2 = (?:^|[\r\n])EVN\|[^|\r\n]*\|(?<evn_2>[^|\r\n]*)
EXTRACT-evn6 = (?:^|[\r\n])EVN\|(?:[^|\r\n]*\|){5}(?<evn_6>[^|\r\n]*)
EXTRACT-pid3 = (?:^|[\r\n])PID\|(?:[^|\r\n]*\|){2}(?<pid_3_1>[^|^~\r\n]*)
EXTRACT-pid5 = (?:^|[\r\n])PID\|(?:[^|\r\n]*\|){4}(?<pid_5_1>[^|^~\r\n]*)
EXTRACT-pv1a = (?:^|[\r\n])PV1\|[^|\r\n]*\|(?<pv1_2>[^|\r\n]*)\|(?<pv1_3>[^|\r\n]*)
EXTRACT-pv1_19 = (?:^|[\r\n])PV1\|(?:[^|\r\n]*\|){18}(?<pv1_19>[^|^\r\n]*)
EXTRACT-pv1_36 = (?:^|[\r\n])PV1\|(?:[^|\r\n]*\|){35}(?<pv1_36>[^|\r\n]*)
EXTRACT-pv1loc = (?:^|[\r\n])PV1\|[^|\r\n]*\|[^|\r\n]*\|(?<pv1_3_1>[^|^\r\n]*)(?:\^(?<pv1_3_2>[^|^\r\n]*))?(?:\^(?<pv1_3_3>[^|^\r\n]*))?(?:\^(?<pv1_3_4>[^|^\r\n]*))?
EVAL-msg_type = mvindex(split(msh_9,"^"),0)
EVAL-trigger = mvindex(split(msh_9,"^"),1)
EVAL-event_time = strptime(coalesce(if(len(evn_6)>0,evn_6,null()), evn_2), "%Y%m%d%H%M%S%z")
FIELDALIAS-semantic = pv1_19 AS visit_id pv1_2 AS patient_class
LOOKUP-loc = kv_location_master poc AS pv1_3_1 room AS pv1_3_2 OUTPUT loc_class
```

Notes for the props author: `[^|\r\n]` keeps a pattern inside one segment (a bare `[^|]` runs across `\r` into the next segment when a segment is short). `{n}` counts the fields skipped after the segment name, so PV1-19 skips 18. The location components are read straight from `_raw` rather than with the `EXTRACT-x = <regex> in pv1_3` form: that form is valid, but the documentation does not state the order in which `EXTRACT-` classes run, so a source field produced by a sibling `EXTRACT-` is not guaranteed to exist yet. `LOOKUP-loc` needs a lookup definition named `kv_location_master` in `transforms.conf`. Calculated fields (`EVAL-`) cannot use each other's output, which is why `event_time` reads `evn_6` and `evn_2` directly. Repeated segments (OBX, NTE, AL1, DG1) need `rex max_match=0`, which returns multivalue fields whose positions line up only if every repeat has the field: for OBX, capture whole segments with `max_match=0` and parse each with `mvexpand` or `mvmap`. Field repetitions (`~`, e.g. several identifiers in PID-3) need the right repetition: the MRN is the one whose PID-3.5 is `MR`.

The same extraction inline, for an ad-hoc search on a raw message (KVMC conventions; the sample is Dana Halvorsen's arrival):

```
| makeresults
| eval _raw="MSH|^~\&|EHR|KVMC|KVIE|KVH|20261206143207-0600||ADT^A04^ADT_A01|KV2612060051873|P|2.5.1".urldecode("%0D")."EVN|A04|20261206143207-0600||||20261206143100-0600".urldecode("%0D")."PID|1||40718265^^^KVH^MR||HALVORSEN^DANA^R||19840317|F||||||||||70023318845".urldecode("%0D")."PV1|1|E|KVED^WR^^KVMC|E||||||EMR|||||||||3104458821"
| rex "^MSH\|(?:[^|\r\n]*\|){7}(?<msh_9>[^|\r\n]*)\|(?<msh_10>[^|\r\n]*)\|(?<msh_11>[^|\r\n]*)"
| rex "(?:^|[\r\n])EVN\|(?:[^|\r\n]*\|){5}(?<evn_6>[^|\r\n]*)"
| rex "(?:^|[\r\n])PV1\|[^|\r\n]*\|(?<pv1_2>[^|\r\n]*)\|(?<pv1_3>[^|\r\n]*)"
| rex "(?:^|[\r\n])PV1\|(?:[^|\r\n]*\|){18}(?<pv1_19>[^|^\r\n]*)"
| rex field=pv1_3 "^(?<pv1_3_1>[^^]*)(?:\^(?<pv1_3_2>[^^]*))?(?:\^(?<pv1_3_3>[^^]*))?(?:\^(?<pv1_3_4>[^^]*))?"
| eval msg_type=mvindex(split(msh_9,"^"),0), trigger=mvindex(split(msh_9,"^"),1), event_time=strptime(evn_6,"%Y%m%d%H%M%S%z")
| table msg_type trigger msh_10 msh_11 pv1_2 pv1_3_1 pv1_3_2 pv1_19 event_time
```

Expected: `ADT`, `A04`, `KV2612060051873`, `P`, `E`, `KVED`, `WR`, `3104458821`, and the epoch for 14:31:00 local. In that PV1, `EMR` is PV1-10 (hospital service) and the visit number sits after nine more pipes in PV1-19. `urldecode("%0D")` is used only to put a real carriage return into the test string. The backslash in `^~\&` sits inside an SPL quoted string and may come out dropped or doubled *(SPL string-escape behaviour not re-checked)*; either way MSH-2 is the only field it touches, and no pipe moves, so every expected value above still holds.

### 3.6 Performance

- Filter on indexed fields before extracting: `index`, `sourcetype` and `source` (one engine channel per feed family) are cheap; filtering on `msg_type` or `trigger` happens only after every event is read and extracted. Raw-text terms such as `ADT^A04` help only if they survive segmentation as tokens: Splunk matches whole tokens, so `"ADT^A0"` without a wildcard finds nothing, and whether `^` is a breaker decides whether `ADT^A04` is a token at all. Test a term (or `TERM()`) with `| tstats count` before relying on it.
- At 3.2 million messages a day system-wide (KVH, all facilities), raw HL7 is several GB a day (rule of thumb: 1 to 2 KB per ADT message, far more for reports); most use cases need ADT plus a few result feeds, not everything. Agree the filter on the engine.
- Long-running state searches (census) should run on a schedule and write small, de-identified results to a summary index (`kv_ops_summary`) that dashboards read, rather than every viewer replaying 48 hours of ADT.
- `transaction` on visit IDs over days of ADT is memory-bound and slow; `stats ... by pv1_19` does the same job.

## 4. Index design and PHI controls

### 4.1 Indexes and roles

Split indexes by sensitivity and retention, because index is the unit Splunk restricts access by (`srchIndexesAllowed` per role in `authorize.conf` or the roles UI) and the unit retention is set on (`frozenTimePeriodInSecs` in `indexes.conf` on Splunk Enterprise; per-index searchable retention in Splunk Cloud Platform).

| Index | Contents | Roles that search it | Retention (site policy) |
|---|---|---|---|
| `kv_phi_hl7` | Raw HL7 copies | `kv_integration_analyst`, `kv_phi_analyst` | Short searchable (e.g. 90 days); the engine archive is the record |
| `kv_phi_ed` | ED tracking-board event exports | `kv_phi_analyst`, ED operations analysts | Medium |
| `kv_phi_audit` | EHR audit, FHIR AuditEvent | `kv_privacy_officer` | Long (privacy investigations look back years) |
| `kv_phi_meds` | Dispensing, administration | `kv_pharmacy_diversion` | Long, per diversion program policy |
| `kv_phi_api`, `kv_phi_imaging`, `kv_phi_rev`, `kv_phi_report` | FHIR and gateway logs, PACS and ATNA audit, X12 logs, reporting extracts | The owning team's analyst role, plus `kv_privacy_officer` for the audit content | Per source; audit content long |
| `kv_ops_integration`, `kv_ops_devices`, `kv_ops_floor`, `kv_ops_facility`, `kv_ops_digital` | Engine, device, nurse-call, building and digital-platform logs | `kv_ops_viewer` plus the teams (engine and device logs quote patient data: restrict) | Medium |
| `kv_sec`, `kv_net` | CIM security sources | SOC roles | Per security policy |
| `kv_ops_summary` | Aggregates with no identifiers | `kv_ops_viewer`, wall boards | Long |

HIPAA requires retaining the documentation of security policies and activities for six years (45 CFR 164.316(b)(2)(i)); many organizations apply six years to access logs too. That is a policy choice: say so rather than claiming the rule names Splunk logs.

### 4.2 Masking and pseudonymizing at ingest

Mechanisms Splunk offers, in order of how early they act (Edge Processor and Ingest Processor details come from search summaries of Lantern and the documentation: confirm licensing and availability for the site's stack):

| Mechanism | Where it runs | Use in a hospital |
|---|---|---|
| Edge Processor (SPL2 pipelines on customer-hosted nodes, managed from Splunk Cloud Platform; can also send to Splunk Enterprise) | Before data reaches Splunk | Drop or mask PID segments for feeds sent to ops indexes; route full copies to PHI indexes |
| Ingest Processor (SPL2 pipelines, Splunk-hosted, for Splunk Cloud Platform; activated on request) | In the cloud ingest path | Same, without customer-hosted nodes |
| Ingest actions (rulesets built in the UI: mask with regex, filter, set index, route; 9.0 and later) | Heavy forwarder, indexer, or Splunk Cloud Platform | Mask SSN-like strings, drop test-patient messages |
| `SEDCMD-<class>` in `props.conf` | Parsing pipeline | Regex replace in `_raw`, e.g. blank PID-19 |
| `INGEST_EVAL` in `transforms.conf` | Parsing pipeline | Compute `_raw` or indexed fields with eval functions, including `sha256()` |

Example: blank PID-19 (patient SSN) in place, leaving every other field position intact.

```
# props.conf
[hl7:v2]
SEDCMD-pid19 = s/([\r\n]PID\|(?:[^|\r\n]*\|){18})[^|\r\n]*/\1/g
```

PID-19 is not the only place an SSN travels: it also appears as a PID-3 repetition with identifier type `SS`, in GT1-12 (guarantor) and in IN2-2 (insured). Cheaper than masking each one: have the engine drop GT1, IN1 and IN2 from the copy sent to Splunk, since no operational use case needs them.

Hashing traps an insider will raise: an 8-digit MRN has only 100 million values, so an unsalted `sha256(mrn)` is reversed by brute force in minutes. Use a secret salt or key held outside general reach, and remember that a salt written into `transforms.conf` is visible to Splunk admins. Pseudonyms must stay stable across sources (ADT, audit, dispensing) or the joins that make the use cases work break.

### 4.3 Search-time protection and its limits

- Masking in a dashboard's SPL, or a `rex mode=sed` in a saved search, hides values from that view only: any user with access to the index can run a raw search. Real protection is index access, ingest masking, or role-based field filters. Field filters act at search time, per role: for a named field they remove the value (`NULL`), replace it with a fixed string, or replace it with a SHA-256 or SHA-512 hash; for `_raw` they apply a sed-style expression (`s/<regex>/<replacement>/<flags>` or `y/.../.../`), so the raw text can be masked too. Splunk's own documentation uses `patient_name` and `patient_account` as examples. In the 9.2 documentation they are `fieldFilter-<fieldname>` settings on the role in `authorize.conf`, with `fieldFilterLimit` to scope them by sourcetype, host or source, configuring them needs the `edit_field_filter` capability, and the page carries a preview-feature disclaimer; a `field_filters.conf` appears in the 10.2 configuration reference (from a search summary; the release that moved them, and whether `authorize.conf` settings still apply, not confirmed). No wildcards in field names. Whether a filtered role is barred from commands that read indexed data directly (`tstats`, `mstats`, `mpreview`) is not stated on the page opened *(unverified)*: test it before promising anything. A field filter is only as good as the extraction under it: a value the field extraction misses is not filtered, so pair a `_raw` filter or ingest masking with any field filter on PHI.
- `srchFilter` on a role (for example restricting `kv_phi_audit` to a department's events) is a search-time filter appended to every search; it is a useful partition, not a substitute for separate indexes.
- PHI leaks into copies: summary indexes, lookups and KV store collections built from PHI searches, data model and report acceleration summaries, search job artifacts (the dispatch directory and job results shared by link), alert e-mails and Slack or ticket actions, and exported CSVs. Write aggregates without identifiers, and treat lookups like `kv_patient_surname` as PHI indexes.
- Splunk's own `_audit` index records who ran which search; the privacy office will ask for it, because the Splunk deployment is now a place where PHI can be browsed.

### 4.4 Splunk Cloud Platform and business associate agreements

A cloud service that stores PHI for a covered entity is a business associate and needs a business associate agreement (BAA). Splunk's published BAA covers what it calls "HIPAA-certified Hosted Services" and is invalid for trials, evaluations, beta releases and free licenses. HHS certifies nothing under HIPAA, so read that phrase as "the services this BAA names", not as a government certification. The BAA page itself does not list which offerings qualify; for Splunk Cloud Platform this is a HIPAA-eligible environment chosen when the stack is ordered, not every standard stack *(unverified: confirm with Splunk)*. Splunk Enterprise run on the hospital's own infrastructure involves no Splunk BAA, because Splunk does not hold the data (support bundles and diagnostic uploads sent to Splunk can still carry PHI: scrub them). Whether other services (Observability Cloud, Ingest Processor, Edge Processor control plane, AI features) are in scope must be checked in the current BAA text with Splunk *(third-party sources say Observability Cloud is included and On-Call is not: unverified)*. A BAA does not make a deployment compliant: index design, roles, masking and retention stay the hospital's job.

## 5. Modelling: CIM, lookups, enrichment

**CIM** data models normalise security and IT sources: Authentication (badge-tap sign-on, Active Directory, VPN, virtual desktops), Change, Network Traffic, Network Sessions, Endpoint, Intrusion Detection, Web, Alerts, Inventory and others. Map identity sources to Authentication so Enterprise Security correlation and risk rules work. EHR audit logs fit no CIM model well; keep their own fields (`user`, `mrn`, `action`, `workstation`, `reason`) and map only the sign-in events.

**There is no clinical CIM.** Use the section 3.4 convention for HL7 and a small set of semantic names for everything else (`visit_id`, `mrn`, `unit`, `room`, `bed`, `user`, `role`, `workstation`).

**Lookups that make or break hospital use cases:**

| Lookup | Columns | Why |
|---|---|---|
| `kv_location_master` | `poc`, `room`, `loc_class` (waiting, triage, treatment, hallway, internal_waiting, off_dept), `unit`, `staffed` | Waiting-room and boarding logic depends on classifying every code; missing `H03` breaks the census |
| `kv_staff_directory` | `login`, `employee_id`, `badge`, `surname`, `role`, `department`, `home_unit` | Access audits, diversion peer groups. Sourced from HR or identity management nightly |
| `kv_restricted_patients` | `mrn`, `restriction` (VIP, employee, confidential), `employee_department` (employee-patients only, from HR) | Restricted-record and co-worker review. PHI: KV store with restricted permissions |
| `kv_device_inventory` | `device_id`, `type`, `unit`, `ip`, `mac` | Device alarms, network access control and network joins (Asset and Identity framework in ES) |
| `kv_interface_inventory` | `source`, `system`, `owner`, `criticality`, `clinical_impact` | Turns "channel down" into "ED lab results not arriving" |
| `kv_hourofweek_baseline` | `metric`, `how` (`%w-%H`), `p50`, `p90`, `p99` | Baselines for arrivals, census, silence |
| `kv_downtime_calendar` | `system`, `start`, `end`, `type` | Excludes or annotates outage windows (diversion overrides, back-entered events) |

## 6. Splunk products by use-case family

The products are real and current. Only the items flagged "verified" were checked against documentation; for the rest, the descriptions are the common positioning, not checked against current documentation, so confirm current feature names in the current documentation before relying on them.

- **Splunk Enterprise / Splunk Cloud Platform.** Core search and indexing for every recipe here: ADT state, metrics, audit analytics. Dashboard Studio for wall boards and huddle views.
- **Splunk IT Service Intelligence (ITSI).** Service trees that model clinical services as services: "ED patient flow" depending on ADT feed health, registration application, `KVIE` channels, lab and imaging result interfaces; key performance indicators (KPIs) such as waiting-room census against an adaptive threshold or minutes since last ADT; episodes that group related alerts (Event Analytics); glass tables for a command-center view. The value is impact: "radiology results to the ED delayed" instead of "channel 212 queue depth 4,000".
- **Splunk Enterprise Security (ES).** Security operations over CIM data; risk-based alerting (RBA) accumulates risk on users and assets from many weak signals, which suits privacy snooping and diversion scoring (many small anomalies per user over weeks). Assets and identities enrichment from `kv_staff_directory` and `kv_device_inventory`.
- **Splunk SOAR.** Playbooks: on a confirmed snooping alert, open the privacy case and gather the user's access history; on an interface-silence alert, page the on-call integration analyst with the channel's owner and clinical impact. Never auto-act on clinical systems.
- **Splunk Observability Cloud and Splunk AppDynamics.** Application performance for the patient portal, telehealth, mobile apps and in-house clinician apps; Real User Monitoring for portal sign-in; synthetic checks. Hosted EHR clients are usually opaque to code-level monitoring; monitor what you own.
- **Network path monitoring.** Path and availability tests to a vendor-hosted EHR, a cloud PACS, e-prescribing and clearinghouse endpoints, telehealth platforms: distinguishes "our network" from "the vendor's" during a slowdown.
- **Wireless network and location sources.** Concurrent client counts at waiting-room access points as a corroborating occupancy trend (never a headcount, MAC randomization; see `ed-patient-flow.md` 9.5). They arrive through the wireless vendor's add-on or API.
- **Network access control.** Profiling and network access for medical devices; joins device identity to network behaviour and to the device inventory. It arrives by syslog or through the vendor's add-on.
- **Edge collection for operational technology and facilities.** Edge Processor near sources, and OpenTelemetry collectors. **Splunk Edge Hub** is a hardware device for OT sensor and protocol data; its current availability is *(unverified)*.
- **Machine learning.** The **Splunk AI Toolkit**, the Machine Learning Toolkit (MLTK) renamed at version 5.6.3 (rename verified; that the ML-SPL commands `fit` and `apply` carry over is from experience, not from the release note), for forecasting arrivals and census and outlier detection on dispensing. Plain SPL percentiles by hour of week are usually enough, and far easier to explain to a charge nurse.

## 7. SPL recipes

Shared assumptions: fields from section 3.5; KVMC build (arrival A04, rooming A02, waiting room `KVED^WR^^KVMC`); test patients have surname `ZZTEST`; only production messages (MSH-11 `P`). The macro below holds the common filter.

```
# macros.conf
[kv_adt_clean]
definition = sourcetype=hl7:v2 msg_type=ADT msh_11=P NOT pid_5_1=ZZTEST | dedup msh_10 | where isnotnull(event_time) | eval _time=event_time
iseval = 0
```

`NOT pid_5_1=ZZTEST` rather than `pid_5_1!=ZZTEST`: the second form also drops every event where the field failed to extract. `msg_type` is a calculated field: it works in the base search but cannot narrow what is read from disk, which is why every recipe also names the `source`. All times in hour-of-day and hour-of-week logic come from `strftime`, which renders in the searching user's (for a scheduled search, the owner's) time-zone preference: set it to America/Chicago for KVMC.

**Every search names its own index.** The macro supplies no index, so each search must begin with `index=...` plus a `source=` or `sourcetype=` term, as every recipe below does. A search that starts with only a time range and the macro runs against the user's default indexes and usually returns nothing, without an error. When you adapt a recipe for another site, keep that first line and replace the index, source, sourcetype and location codes (`kv_phi_hl7`, `KVIE:ADT_OUT_SPLUNK`, `hl7:v2`, `KVED`, `WR`) with the site's own: the names here belong to the fictional reference hospital.

### 7.1 Current location per visit and the waiting-room census now

```
index=kv_phi_hl7 source="KVIE:ADT_OUT_SPLUNK" earliest=-48h `kv_adt_clean`
| eval is_move=if(in(trigger,"A01","A02","A04","A06","A12","A13"),1,0)
| eval cur_class=if(is_move=1, loc_class, null()), cur_loc=if(is_move=1, pv1_3_1.":".pv1_3_2, null())
| eval state=case(trigger="A03","DEPARTED", trigger="A11","CANCELLED", is_move=1,"ACTIVE")
| eval arrival=if(trigger="A04", _time, null()), is_cancel=if(trigger="A11",1,0)
| stats latest(cur_class) as loc_class latest(cur_loc) as loc latest(state) as state min(arrival) as arrived max(is_cancel) as cancelled by pv1_19
| where cancelled=0 AND state="ACTIVE" AND loc_class="waiting" AND like(loc,"KVED:%")
| eval wait_min=round((now()-arrived)/60,0), stale=if(isnull(arrived) OR wait_min>=1440,1,0), live_wait=if(stale=0,wait_min,null())
| stats count(eval(stale=0)) as waiting count(eval(stale=1)) as stale_flagged max(live_wait) as longest_wait_min
```

Returns the census, stale records to chase, and the longest wait. Why it works: `latest()` follows `_time`, now event time, so a delayed A08 or an out-of-order message cannot move anyone; A08 sets neither location nor state (an A08 after A03 cannot reopen a visit); A12 and A13 carry the location to apply. Traps: visits that arrived before the 48-hour window have no `arrived` and are counted as stale, not live (seed from a tracking-board or reporting snapshot); the 24-hour stale cut is the outer end of the 12-to-24-hour rule in `ed-patient-flow.md` 9.3; acuity is not in these fields (KVMC sends it in an OBX on the triage A08: extract it separately or join tracking-board events); sites that count triage rooms as waiting must test `in(loc_class,"waiting","triage")`; sites that room by A08 must let A08 set `cur_class` and `cur_loc` but not `state`, so that an A08 after A03 still cannot reopen the visit. Validate visit by visit against the tracking board, never on totals alone.

### 7.2 Census over time (every 15 minutes)

```
index=kv_phi_hl7 source="KVIE:ADT_OUT_SPLUNK" earliest=-8d `kv_adt_clean`
| search trigger IN (A01, A02, A03, A04, A06, A11, A12, A13)
| eval is_cancel=if(trigger="A11",1,0)
| eventstats max(is_cancel) as cancelled by pv1_19
| where cancelled=0
| eval cls=if(trigger="A03","departed", loc_class)
| sort 0 pv1_19 -_time
| streamstats current=f window=1 last(_time) as next_time by pv1_19
| where cls="waiting" AND pv1_3_1="KVED"
| eval end_time=min(coalesce(next_time, now()), _time+86400)
| eval t=mvrange(ceiling(_time/900)*900, end_time, 900)
| where mvcount(t)>0
| mvexpand t
| eval _time=t
| timechart span=15m dc(pv1_19) as waiting_census
| where _time>=relative_time(now(),"-7d@h")
```

Each waiting interval runs from the event that put the visit in `WR` to its next event; `mvrange` samples it at every quarter hour, so the chart is a point-in-time census. Intervals shorter than 15 minutes that do not cross a boundary are not counted, which is correct for a census and wrong if you wanted throughput. The 24-hour cap stops unclosed visits from inflating the line. The search reads eight days and shows the last seven: the first day is a warm-up, because visits already waiting when the window opens are invisible. `mvexpand` is memory-limited: run it over days, not months, and summarize results to `kv_ops_summary`.

### 7.3 Arrivals per hour against the hour-of-week baseline

```
index=kv_phi_hl7 source="KVIE:ADT_OUT_SPLUNK" earliest=-91d@h latest=@h `kv_adt_clean`
| search trigger=A04 patient_class=E
| timechart span=1h count as arrivals
| eval how=strftime(_time,"%w-%H"), period=if(_time>=relative_time(now(),"-7d@h"),"recent","baseline")
| eval base=if(period="baseline", arrivals, null())
| eventstats median(base) as p50 perc90(base) as p90 by how
| where period="recent"
| eval flag=if(arrivals>p90,"above p90","")
| table _time arrivals p50 p90 flag
```

`timechart` fills empty hours with zero, which `stats by _time` would not. Thirteen weeks are read: the last one is "recent" and the twelve before it give twelve samples per hour of week; holidays (the Monday after Thanksgiving) sit in the tails. Replaying 13 weeks of raw ADT on every run is expensive: in production, write hourly arrivals to `kv_ops_summary` and baseline from there. A11 voids are not removed here (a known small overcount; join cancels as in 7.2 if it matters). Daylight-saving transition days have 23 or 25 hours, so one hour-of-week sample is missing or doubled.

### 7.4 Door-to-room (ADT) and door-to-provider (tracking board)

```
index=kv_phi_hl7 source="KVIE:ADT_OUT_SPLUNK" earliest=-31d@d latest=@d `kv_adt_clean`
| search (trigger IN (A02, A04) pv1_3_1=KVED) OR trigger=A11
| eval arr=if(trigger="A04", _time, null()), arr_wr=if(trigger="A04" AND loc_class="waiting",1,0)
| eval roomed=if(trigger="A02" AND in(loc_class,"treatment","hallway"), _time, null()), is_cancel=if(trigger="A11",1,0)
| stats min(arr) as arrived max(arr_wr) as via_wr min(roomed) as roomed max(is_cancel) as cancelled by pv1_19
| where cancelled=0 AND isnotnull(arrived) AND via_wr=1
| eval door_to_room_min=round((roomed-arrived)/60,1)
| stats count as arrivals_via_wr count(door_to_room_min) as roomed_visits median(door_to_room_min) as median_min perc90(door_to_room_min) as p90_min
```

The A11 is kept outside the location filter because a cancel often carries no location (the worked example in `ed-patient-flow.md` 9.8 has none). Visits registered straight into a room (ambulance to `RS2`) are excluded rather than counted as zero; report them separately. Visits that left without being roomed have no `roomed` and drop out of the median (the gap between `arrivals_via_wr` and `roomed_visits`): report LWBS (PV1-36 local code) beside it. A patient roomed after midnight on the last day falls outside `latest=@d` and also drops out; extend `latest` by a few hours for the rooming events if that matters. Arrival as PV1-44 is better where the site back-times it.

Door-to-provider needs the provider-assignment event, which ADT rarely carries. With a tracking-board event export (*illustrative* layout: JSON with `visit_id`, `event_type` values `ARRIVED`, `PROVIDER_ASSIGNED`, `ROOMED`, `DEPARTED`):

```
index=kv_phi_ed sourcetype=kvh:edtrack:json earliest=-31d@d latest=@d
| eval arr=if(event_type="ARRIVED",_time,null()), prov=if(event_type="PROVIDER_ASSIGNED",_time,null())
| stats min(arr) as arrived min(prov) as provider by visit_id
| where isnotnull(arrived) AND isnotnull(provider)
| eval d2p_min=round((provider-arrived)/60,1)
| stats median(d2p_min) as median_min perc90(d2p_min) as p90_min count as visits
```

KVMC's design median is 22 minutes (`reference-hospital.md`). Provider-in-triage models make door-to-provider short while door-to-room grows: show both.

### 7.5 Boarding hours (variant A: A06 at the admit decision)

```
index=kv_phi_hl7 source="KVIE:ADT_OUT_SPLUNK" earliest=-31d@d `kv_adt_clean`
| search trigger IN (A02, A03, A06, A11)
| eval adm=if(trigger="A06" AND pv1_3_1="KVED", _time, null())
| eval left_ed=if((trigger="A02" AND pv1_3_1!="KVED") OR trigger="A03", _time, null()), is_cancel=if(trigger="A11",1,0)
| stats min(adm) as admit_decision min(left_ed) as left_ed max(is_cancel) as cancelled by pv1_19
| where cancelled=0 AND isnotnull(admit_decision)
| eval board_end=coalesce(left_ed, now()), boarding_min=round((board_end-admit_decision)/60,0), still_boarding=if(isnull(left_ed),1,0)
| where board_end>=admit_decision
| eval board_h=boarding_min/60, over=if(boarding_min>240,1,0)
| stats count as boarders sum(still_boarding) as boarding_now median(boarding_min) as median_min perc90(boarding_min) as p90_min sum(board_h) as boarder_hours sum(over) as over_240
```

The over-240 count corresponds to the boarding element of the new CMS emergency care access measure (see `ed-patient-flow.md`); it is an operational screen, not the measure's official specification. The median and p90 mix finished stays with patients still boarding (their duration so far), which biases them low: report `boarding_now` separately, or add `where still_boarding=0` for a closed-stay median. Where the class changes only on arrival to the unit, A06 never marks the decision: take the admit or bed-request order from the order feed instead. Variant B (a new inpatient visit opened by A01): the decision is that A01, on a different PV1-19, and the end is the ED visit's A02 out or A03, so join the two visits on the MRN (PID-3, through merges) within a time window rather than `by pv1_19`. A `left_ed` that predates the decision (back-timed entries) drops the visit at the last `where`; count those drops as a data-quality figure.

### 7.6 Interface silence and "what went quiet"

```
| tstats max(_indextime) as last_seen latest(_time) as last_event where index=kv_phi_hl7 earliest=-24h by source
| eval silent_min=round((now()-last_seen)/60,1), behind_min=round((last_seen-last_event)/60,1), how=strftime(now(),"%w-%H")
| lookup kv_interface_inventory source OUTPUT owner criticality clinical_impact
| lookup kv_hourofweek_baseline metric AS source how OUTPUT p99 AS p99_gap_min
| where silent_min > coalesce(p99_gap_min, 15)
| table source silent_min behind_min p99_gap_min owner criticality clinical_impact
```

`tstats` reads indexed metadata, so it is cheap enough to run every five minutes. Silence is measured on `_indextime` (when Splunk last received anything), because `_time` here is MSH-7 and a queue flushing a backlog delivers messages with old MSH-7 values; `behind_min` shows that backlog. `max(_indextime)` inside `tstats` is a widely used community pattern rather than a documented one: test it on the site's version. A silent `source` can mean the upstream interface stopped or that the `KVIE` route to Splunk itself broke (then every source goes quiet at once); to see which upstream system went quiet, split HL7 by sending application (MSH-3) in a scheduled search, and use the engine's own statistics (`kvie:engine:stats`) for the authoritative per-interface view. A night-time gap is normal for a clinic feed and never for the ED or lab. Swap `by source` for `by index sourcetype` across all indexes for the cross-source "what went quiet" view. Build the baseline lookup weekly from the largest gap per source per hour of week.

### 7.7 Dispensing-cabinet anomalies

Assumptions (*illustrative* export layout): `adc:txn` events with `user`, `cabinet` (e.g. `ADC-4W-01`), `unit`, `txn_type` (`WITHDRAW`, `WASTE`, `RETURN`, `OVERRIDE`, `CANCEL`, `DISCREPANCY`), `controlled` (1 or 0), `med_id`, `qty`, `visit_id`.

Peer comparison by unit, shift and role. Outage windows are excluded at day granularity through `kv_downtime_days` (one row per affected `day`, `YYYY-MM-DD`); matching exact windows needs a time-based lookup.

```
index=kv_phi_meds sourcetype=adc:txn controlled=1 earliest=-30d@d latest=@d
| eval day=strftime(_time,"%Y-%m-%d")
| lookup kv_downtime_days day OUTPUT type AS downtime
| where isnull(downtime)
| lookup kv_staff_directory login AS user OUTPUT role
| fillnull value="unmatched" role
| eval hr=tonumber(strftime(_time,"%H")), shift=if(hr>=7 AND hr<19,"day","night")
| eval w=if(txn_type="WITHDRAW",1,0), o=if(txn_type="OVERRIDE",1,0), c=if(txn_type="CANCEL",1,0)
| stats sum(w) as withdrawals sum(o) as overrides sum(c) as cancels dc(visit_id) as patients by user unit shift role
| eval per_patient=round(withdrawals/patients,2)
| eventstats avg(per_patient) as peer_avg stdev(per_patient) as peer_sd count as peers by unit shift role
| eval z=round((per_patient-peer_avg)/peer_sd,2)
| where peers>=5 AND z>=3
| sort - z
```

`fillnull` matters: `stats ... by role` silently drops every row whose `role` is null, so users missing from the directory (agency and travel nurses, new hires) would vanish from the review instead of standing out. Normalize by patients or shifts worked, never by raw counts (a full-time night nurse is not a part-timer). Compare within unit and role: oncology and PACU withdraw far more opioids than 4W. During an ADT outage, "temporary patient" and override transactions rise for everybody; exclude those windows. A z-score is a reason to review, not a finding; feed it as risk to ES rather than alerting a manager.

Dispense without documented administration, waste or return:

```
(index=kv_phi_meds sourcetype=adc:txn controlled=1 txn_type IN (WITHDRAW, WASTE, RETURN)) OR (index=kv_phi_meds sourcetype=kvh:bcma action=ADMINISTERED controlled=1) earliest=-7d@d latest=-1d@d
| eval out=if(txn_type="WITHDRAW", qty, 0), back=case(sourcetype="kvh:bcma", qty, txn_type="WASTE" OR txn_type="RETURN", qty, true(), 0)
| stats sum(out) as dispensed sum(back) as accounted values(user) as users by visit_id med_id
| where dispensed > accounted
```

The latest day is excluded because documentation lags. Units must match (`qty` in dose units, not tablets on one side and mg on the other), and BCMA `med_id` must map to the cabinet's item ID through a formulary lookup; that mapping is usually the hardest part of the project.

### 7.8 Access audits

Same-surname access with a treatment-relationship exclusion (*illustrative* audit layout: `user`, `mrn`, `action`, `workstation`). `kv_patient_surname` and `kv_treatment_rel` are PHI KV store collections built from ADT (PID-5, PV1-7/8/17 clinicians, unit of stay) and care-team data:

```
index=kv_phi_audit sourcetype=ehr:audit earliest=-24h
| lookup kv_staff_directory login AS user OUTPUT surname AS user_surname department
| lookup kv_patient_surname mrn OUTPUT surname AS patient_surname
| where upper(user_surname)=upper(patient_surname)
| lookup kv_treatment_rel mrn user OUTPUT rel_type
| where isnull(rel_type)
| stats count as accesses min(_time) as first max(_time) as last values(action) as actions values(workstation) as workstations by user mrn department
```

Common surnames produce noise: weight by surname frequency, and combine with other signals (no relationship, after-hours, own department's co-workers) in ES risk scoring. Co-worker access: replace the surname match with a `kv_restricted_patients` lookup (`OUTPUT restriction employee_department`) and keep rows where `restriction="employee"` and `employee_department` equals the user's `department`. Restricted-record review: every access to `restriction="VIP"` charts in a daily report to the privacy officer, with break-the-glass reasons attached.

## 8. Dashboards and workshops

**Audiences.** A wall board (ED, bed management) shows the census, longest wait, boarders, arrivals against p90, refreshed every one to five minutes, with no names, initials or MRNs: shared displays are visible to patients and visitors, so show counts and waits by area, not by patient. A huddle view (charge nurses, house supervisor, every two to four hours) adds trends since the last huddle and pending discharges. An executive view is daily and weekly: medians and p90s, boarder hours, LWBS. Match refresh to the source: a nightly feed on a one-minute refresh misleads.

**Workshop on hospital data.** Package sample data, props, macros, lookups and dashboards in one app. Load synthetic HL7 files with `splunk add oneshot <file> -sourcetype hl7:v2 -index kv_phi_hl7` (on an instance that holds the section 3.1 props), or post them to the HEC raw endpoint; build KVMC-conformant data by the rules in `sample-logs-realism.md`, check it with `scripts/hl7_explain.py`, and use `scripts/adt_census.py`, which replays the same ADT file outside Splunk to give participants a truth table for the census. Shift timestamps to "today" when replaying, or participants' relative time ranges find nothing. Exercise ladder: break events correctly; extract MSH, EVN, PID, PV1 fields; rebuild the current location per visit; compute the census and compare with a provided truth table; baseline by hour of week; alert on silence; build the wall board. Common stumbling blocks: events broken on newlines; `_time` taken from the wrong field; counting A08 as arrivals; forgetting cancels and test patients; a location code missing from the lookup.

## 9. Pitfalls and realism rules

1. Breaking HL7 on newlines: one segment per event, and nothing joins back up.
2. Trusting `_time` as event time: queued and back-entered messages land in the wrong hour.
3. Counting messages instead of visits: A08 floods and engine resends (dedup MSH-10).
4. Short look-backs: a 4-hour search for a census misses everyone who arrived earlier.
5. Per-patient fields as dashboard dimensions: cardinality explodes and PHI lands on screens.
6. PHI in summary indexes, lookups, KV store, acceleration summaries and alert e-mails.
7. `transaction` over large ADT volumes; use `stats` by visit.
8. Alerting clinicians directly from Splunk: clinical alerts go through the EHR or the clinical communication platform under clinical governance; Splunk alerts go to operations, IT and privacy.
9. Assuming a Splunkbase add-on exists for an EHR, cabinet or nurse-call vendor. Check Splunkbase for a current, supported version before naming one; otherwise describe the generic path.
10. Unsalted hashes of MRNs.
11. Treating vendor export layouts in this file as real: they are illustrative.
12. Time zones: KVMC sends `-0600`/`-0500` offsets; a sender without offsets is parsed in the sourcetype's `TZ` if set, otherwise the forwarder's or the parsing instance's zone. The repeated 01:00 hour in November duplicates or reorders events. Hour-of-day buckets follow the searching user's time-zone preference, so a search head user set to UTC shifts every baseline by five or six hours.
13. Inline comments in `.conf` files: text after a value on the same line becomes part of the value.

## 10. Use-case seeds

- Is the ED waiting room busier than usual for this hour? Charge nurse. ADT census (7.1, 7.2) against `kv_hourofweek_baseline`.
- Are boarders choking the ED? House supervisor. 7.5 boarder count and hours, over-240 count.
- Did the lab results feed to the ED stop? Integration on-call. 7.6 silence on the result channel, ITSI KPI.
- Who opened a colleague's chart? Privacy officer. 7.8 co-worker access, ES risk.
- Which nurse's controlled-substance pattern stands out from peers? Diversion committee. 7.7 peer z-score, outage-annotated.
- Is our hosted EHR slow, or is it our network? Infrastructure lead. Network path tests plus virtual-desktop logon times.
- Are waiting-room Wi-Fi counts tracking the census? ED director. Wireless client counts against 7.2.
- Which interfaces back-time or queue the most? Interface analyst. MSH-7 minus EVN-6, `_indextime` minus `_time`, by source.

## 11. Sources

Checked through web search result summaries in December 2026 (pages not opened in full; confirm against the live page before quoting):

Pages opened in December 2026:

- Splunk documentation, [Setting role-based field filters with the Splunk platform (9.2)](https://help.splunk.com/en/splunk-enterprise/administer/manage-users-and-security/9.2/use-role-based-field-filtering-to-protect-sensitive-data/setting-role-based-field-filters-with-the-splunk-platform)
- Splunk documentation, [Configure inline extractions (10.2)](https://help.splunk.com/en/splunk-enterprise/manage-knowledge-objects/knowledge-management-manual/10.2/use-the-configuration-files-to-configure-field-extractions/configure-inline-extractions)
- Splunk legal, [Splunk's Business Associate Agreement](https://www.splunk.com/en_us/legal/splunk-baa.html)
- Splunk documentation, [AI Toolkit 5.6.3 release notes](https://help.splunk.com/en/splunk-cloud-platform/apply-machine-learning/use-ai-toolkit/5.6.3/release-notes)

Known only from search-result summaries, not opened (treat as unverified until checked): HEC endpoint timestamp behaviour (HEC REST endpoint documentation and Splunk Community threads); the `field_filters.conf` 10.2 configuration reference; Edge Processor and Ingest Processor details (Splunk Lantern and documentation); the Splunkbase listings of the HL7 Add-On for Splunk (3283) and the Conducive App for HL7 (1750); `tstats max(_indextime)` (Splunk Community threads).

- Health and HIPAA background is owned by `audit-identity-privacy.md`; ED logic by `ed-patient-flow.md` section 9; metric definitions by `hl7v2-workflows.md` section 9.
