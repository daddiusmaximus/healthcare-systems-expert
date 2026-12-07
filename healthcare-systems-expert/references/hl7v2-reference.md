# HL7 v2 reference: message anatomy, fields, tables, parsing rules

> **When to read this:** you have an HL7 version 2 message (or have to write a synthetic one) and need to know what sits in which field, what a code means, how the message is framed and acknowledged, or how to parse it without the classic mistakes. For what messages mean in sequence (trigger events, admit-transfer-discharge state machines, order-to-result lifecycles, metric recipes) read `hl7v2-workflows.md`. For interface engines and their logs read `health-it-landscape.md`.

## Contents
1. The 60-second mental model
2. Message anatomy: segments, delimiters, counting, escapes, nulls
3. Data types an analyst meets
4. Transport and acknowledgment
5. One fully annotated example: ADT A04
6. Header and patient segments: MSH, EVN, PID
7. Visit segments: PV1, PV2 and the other ADT segments
8. Order and result segments: ORC, OBR, OBX, NTE, SPM, TQ1
9. Scheduling, documents, charges, pharmacy, acknowledgment and batch segments
10. Code tables
11. Timestamps and what each one means
12. Data sources and logs
13. Parsing checklist
14. PHI map and de-identification
15. Pitfalls and realism rules
16. Sources

## 1. The 60-second mental model

HL7 version 2 (v2) is the event log of the hospital. Each time someone registers a patient, moves a bed assignment, signs an order, verifies a lab result, books an appointment or posts a charge, the system of record emits one pipe-delimited text message, within seconds, to an interface engine that fans it out to every system that needs it. Volume is large: Kestrel Valley Health carries about 3.2 million messages a day system-wide. The message says what just happened, not what the state is: state (census, waiting-room count, pending orders) is rebuilt by replaying messages in order.

Versions in production are mostly 2.3, 2.3.1, 2.4, 2.5 and 2.5.1; later versions (2.6 through 2.9) exist but are rare on hospital interfaces. US regulation pinned several public-health and lab flows to 2.5.1, which is why it is the common "modern" version. The standard is backward compatible by design: new fields are appended to the end of segments, old fields are kept "for backward compatibility", and a receiver must ignore what it does not expect. So a 2.3 parser usually reads a 2.5.1 message, and MSH-12 is often a statement of intent rather than fact.

Why every interface differs ("if you have seen one interface, you have seen one interface"): most fields are optional, most code tables are user-defined, any site may add Z-segments, and each vendor fills the same field differently. The agreed local reading is written down in an interface specification or conformance profile, and the interface engine (at Kestrel Valley, `KVIE`) translates between dialects. Never assume a field's content from the standard alone when you have real samples: read twenty messages first.

Three rules that prevent most errors: (1) segments end with a carriage return, not a line feed; (2) in `MSH` the field separator itself is field 1, so everything in MSH is "one higher" than naive splitting suggests; (3) identifiers and locations are composites, so "the MRN" is one repetition of PID-3 selected by its type code, not "PID-3".

## 2. Message anatomy: segments, delimiters, counting, escapes, nulls

**Structure.** Message > segments > fields > repetitions > components > subcomponents. A segment is one line starting with a three-character ID (`PID`, `PV1`, `OBX`). The order and grouping of segments is defined per message structure (for example `ADT_A01`); a segment may repeat (many `OBX`), and groups repeat (each `ORC`+`OBR` with its own `OBX` set).

**Segment terminator.** Always carriage return, hex `0D`. Not line feed, not CR+LF, though some senders and many file exports add `0A`. Consequences for log ingestion: a tool that breaks events on line feed sees a whole message (or a whole file) as one line; a tool that breaks on every CR splits one message into unrelated one-segment events and loses the patient context. Break events at the start of `MSH|` (or on the MLLP frame, section 4) and keep CR as an in-event line break.

**Delimiters.** Declared by the message itself in bytes 4 to 8, straight after the segment ID: `MSH|^~\&|`.

| Character (default) | Role | Declared in |
|---|---|---|
| `\|` | Field separator | MSH-1 (the 4th byte of the message) |
| `^` | Component separator | MSH-2, 1st character |
| `~` | Repetition separator | MSH-2, 2nd character |
| `\` | Escape character | MSH-2, 3rd character |
| `&` | Subcomponent separator | MSH-2, 4th character |
| `#` | Truncation character (v2.7 and later only) | MSH-2, 5th character |

A correct parser reads the delimiters from MSH rather than hard-coding them. In practice more than 99% of traffic uses the defaults (rule of thumb), and a non-default set is more often a bug than a choice.

**The MSH counting rule.** In every other segment, field *n* is the text after the *n*th pipe. In `MSH` (and the batch headers `FHS`, `BHS`) the pipe after the segment ID *is* field 1 and `^~\&` is field 2. So after `split('|')` on an MSH line, array index *k* is MSH-(*k*+1): message type is index 8 and MSH-9; control ID is index 9 and MSH-10. For any other segment, index *k* is field *k*. Off-by-one MSH references are the most common error in vendor documentation, engine scripts and dashboards.

**Notation.** `PID-5.1` is the first component of PID-5 (family name); `PID-3.4.1` is the first subcomponent of the fourth component. `PID-3[2]` is the second repetition. Field numbers, components and repetitions are all 1-based.

**Message type.** MSH-9 has three components: message code, trigger event, message structure, for example `ADT^A04^ADT_A01`. The structure tells you the segment grammar; several events share one structure (A01, A04, A08 and A13 all use `ADT_A01`). The third component was added in 2.3.1 and is often absent in older feeds. An acknowledgment in 2.5.1 looks like `ACK^A04^ACK`.

**Escape sequences.** Delimiter characters inside data must be escaped. Decode after splitting, never before.

| Sequence | Means |
|---|---|
| `\F\` | field separator `\|` |
| `\S\` | component separator `^` |
| `\T\` | subcomponent separator `&` |
| `\R\` | repetition separator `~` |
| `\E\` | escape character `\` |
| `\.br\` | line break inside formatted text (FT); `\.sp\`, `\.in\`, `\.ce\` and friends are other formatting commands |
| `\H\` and `\N\` | start and stop highlighting |
| `\Xhh..\` | hexadecimal bytes (`\Cxxyy\` and `\Mxxyyzz\` switch character sets; rare) |
| `\Zxx..\` | locally defined |

Real-world failure: an unescaped `&` in free text ("Johnson & Sons", "R&R") silently truncates the value in parsers that honour subcomponents. Radiology and pathology report text in `OBX-5` is where `\.br\` and stray `~` (repetition, used by some senders as a line break) appear most.

**Empty versus null.** An empty field (`||`) means "no value sent; keep what you have". Two double quotes (`|""|`) is the explicit null: "delete the stored value". The difference matters on update messages such as A08: an empty PID-13 leaves the phone number alone, `""` removes it. That is the standard; in practice few senders emit `""` and many receivers treat an A08 as a full snapshot and blank whatever arrives empty, so confirm the behaviour per interface. Do not render `""` as a literal value in a dashboard, and do not treat it as missing data when the question is "was this field cleared".

**Trailing delimiters** are optional: `PV1|1|E` and `PV1|1|E|||` are equivalent. Never index past the end of the split array without a guard.

**Z-segments.** Any segment whose ID starts with `Z` (`ZPD`, `ZPV`, `ZBX`) is local. They carry what the standard had no room for, and frequently the most operationally interesting data (ED tracking-board status, isolation flags, bed-request details). Their layout is defined only in the site's interface specification. A parser must skip unknown segments without failing; any Z-segment layout shown in this skill is *illustrative*.

**Character sets.** MSH-18 declares the encoding (`ASCII` default, `8859/1`, `UNICODE UTF-8`). It is commonly empty or wrong: Windows-1252 bytes in a feed declared ASCII is the usual cause of corrupted accented names.

## 3. Data types an analyst meets

Components are listed in order; only the leading, commonly populated ones are shown. Version drift to know: from 2.6 `TS` is replaced by `DTM` and many `CE` fields become `CWE`; the shapes are compatible for reading.

| Type | Name | Components in order | Example and notes |
|---|---|---|---|
| ST / TX / FT | String / text / formatted text | none | FT allows `\.br\` formatting; TX and FT can be very long |
| ID / IS | Coded value from an HL7-defined (ID) or user-defined (IS) table | none | `E` in PV1-2. IS tables are where sites differ |
| NM / SI | Numeric / sequence ID | none | `7.4`; `OBX\|3\|` |
| DT / TM / DTM | Date / time / date-time | `YYYY[MM[DD[HH[MM[SS[.S[S[S[S]]]]]]]]][+/-ZZZZ]` | Precision is whatever was sent: `2026`, `20261206`, `202612061432` are all legal |
| TS | Time stamp | 1 time (DTM), 2 degree of precision (deprecated) | `20261206143207-0600` |
| DR | Date range | 1 start, 2 end | SPM-17 collection time |
| HD | Hierarchic designator | 1 namespace ID, 2 universal ID, 3 universal ID type | `KVH`, or `KVH&2.16.840.1.113883.3.9999&ISO` when nested as subcomponents (the OID is invented) |
| EI | Entity identifier | 1 identifier, 2 namespace ID, 3 universal ID, 4 universal ID type | `ORD884213907^EHR` |
| EIP | Entity identifier pair | 1 placer-assigned EI, 2 filler-assigned EI | ORC-8 parent, SPM-2 |
| CE | Coded element | 1 identifier, 2 text, 3 coding system, 4 alternate identifier, 5 alternate text, 6 alternate coding system | `2951-2^Sodium^LN^NA^Sodium^L`: the standard code then the local code |
| CWE / CNE | Coded with / with no exceptions | CE's six, then 7 coding system version, 8 alternate version, 9 original text | CWE may carry text only; CNE must be from the table |
| CX | Extended composite ID | 1 ID number, 2 check digit, 3 check digit scheme, 4 assigning authority (HD), 5 identifier type code (table 0203), 6 assigning facility (HD), 7 effective date, 8 expiration date | `40718265^^^KVH^MR` |
| XPN | Extended person name | 1 family name, 2 given, 3 second and further given names or initials, 4 suffix, 5 prefix, 6 degree, 7 name type code (table 0200: `L` legal, `A` alias, `D` display, `M` maiden, `B` birth) | `Halvorsen^Dana^R^^^^L` |
| XCN | Extended composite ID and name for persons | 1 ID number, 2 family name, 3 given, 4 second, 5 suffix, 6 prefix, 7 degree, 8 source table, 9 assigning authority, 10 name type code, 11 check digit, 12 check digit scheme, 13 identifier type code, 14 assigning facility | `1999900014^Lindqvist^Arun^^^^MD^^NPI^^^^NPI` (invented NPI) |
| PL | Person location | 1 point of care, 2 room, 3 bed, 4 facility (HD), 5 location status, 6 person location type, 7 building, 8 floor, 9 location description | `4W^4117^A^KVMC`. Point of care is the nursing unit or department |
| XAD | Extended address | 1 street address, 2 other designation, 3 city, 4 state or province, 5 postal code, 6 country, 7 address type (table 0190: `H` home, `M` mailing, `B` business, `C` current or temporary, `P` permanent), 8 other geographic designation, 9 county code | `218 Larkspur Ln^^Kestrel Valley^MN^55012^USA^H` |
| XTN | Extended telecom number | 1 telephone number as text (deprecated but still the most used), 2 use code (table 0201: `PRN` primary residence, `WPN` work, `ORN` other residence, `NET` e-mail, `EMR` emergency), 3 equipment type (table 0202: `PH`, `CP` mobile, `FX`, `Internet`), 4 e-mail address, 5 country code, 6 area code, 7 local number, 8 extension | `^PRN^CP^^^555^5550142` |
| XON | Extended organization name | 1 name, 2 type code, 3 ID (deprecated), 6 assigning authority, 7 identifier type, 10 organization identifier | ORC-21 ordering facility |
| SN | Structured numeric | 1 comparator, 2 number, 3 separator or suffix, 4 second number | `>^500`, `^1^:^128` (a titer), `^2^-^4` (a range) |
| ED | Encapsulated data | 1 source application, 2 type of data, 3 data subtype, 4 encoding, 5 data | `^application^pdf^Base64^JVBERi0x...`: an embedded PDF, often megabytes |
| RP | Reference pointer | 1 pointer, 2 application ID, 3 type of data, 4 subtype | A link to a document or image instead of the content |
| TQ | Timing / quantity (deprecated from 2.5 in favour of segments TQ1 and TQ2) | 1 quantity, 2 interval (repeat pattern such as `Q6H`), 3 duration, 4 start date-time, 5 end date-time, 6 priority | `^^^20261207073000-0600^^S`. Priority in TQ.6 is where older feeds carry "stat" |
| MSG / PT / VID | Message type / processing type / version | MSG: code, trigger, structure. PT: processing ID, processing mode. VID: version, internationalization code | `ADT^A04^ADT_A01`, `P`, `2.5.1` |
| DLD / FC | Discharge to location / financial class | 1 code, 2 effective date | PV1-37, PV1-20 |
| ERL | Error location | 1 segment ID, 2 segment sequence, 3 field position, 4 field repetition, 5 component, 6 subcomponent | `PID^1^3` in ERR-2 |

**Identifier type codes (table 0203, the ones you meet).** `MR` medical record number; `AN` account number; `VN` visit number; `PI` patient internal identifier; `PT` patient external identifier; `SS` Social Security number; `DL` driver's licence; `MA` Medicaid number; `MC` Medicare number; `MB` member number; `SN` subscriber number; `NPI` National Provider Identifier; `DN` doctor number; `PRN` provider number; `EI` employee number; `MD` medical licence number; `DEA` Drug Enforcement Administration registration; `XX` organization identifier; `U` unspecified. Many feeds leave CX.5 empty and rely on the assigning authority (CX.4) alone, and some leave both empty: then position in the repetition list is the only (fragile) clue.

## 4. Transport and acknowledgment

**MLLP.** Nearly all real-time v2 travels over a long-lived TCP connection using the Minimal Lower Layer Protocol (MLLP, sometimes written LLP): one start byte, the message, two end bytes.

```
<VT 0x0B> MSH|^~\&|... <CR 0x0D> EVN|... <CR 0x0D> PID|... <CR 0x0D> <FS 0x1C> <CR 0x0D>
```

One connection carries one message at a time: send, wait for the acknowledgment on the same socket, send the next. That makes each interface a strictly ordered queue, and it is why one stuck message blocks everything behind it (head-of-line blocking) and why queue depth on an interface engine is the primary health signal. MLLP itself has no encryption or authentication; it runs inside the hospital network or over VPN or TLS tunnels. Other transports you will see: files dropped over SFTP (batch), HTTPS or web services (public health, labs), vendor message queues.

**Acknowledgment modes.**

| Mode | How to recognise it | What happens |
|---|---|---|
| Original | MSH-15 and MSH-16 both empty | Receiver processes the message and returns one application acknowledgment with MSA-1 = `AA`, `AE` or `AR` |
| Enhanced | MSH-15 and/or MSH-16 populated (table 0155: `AL` always, `NE` never, `ER` error or reject only, `SU` successful completion only) | Receiver first returns an accept (commit) acknowledgment `CA`, `CE` or `CR` meaning "stored safely" or not; an application acknowledgment `AA`/`AE`/`AR` may follow later as a separate message, as MSH-16 dictates |

| MSA-1 (table 0008) | Meaning | What a sender or engine typically does |
|---|---|---|
| `AA` / `CA` | Application accept / commit accept | Dequeue, send next |
| `AE` / `CE` | Application error / commit error: the message content or format is the problem (details in `ERR`) | Resending the same bytes will fail again. Site policy: log and skip, or stop the queue for a human |
| `AR` / `CR` | Application reject / commit reject: wrong message type, version or processing ID (MSH-9, MSH-12, MSH-11), or a problem unrelated to content such as the receiver being down | May succeed later; engines commonly retry N times, then pause the interface and alert |

Insider notes. Many receivers return `AA` as soon as the bytes arrive, before any real processing, so an `AA` proves delivery and not that the bed board or lab system applied the event. Some engines generate the acknowledgment themselves on behalf of a downstream system. A missing acknowledgment (timeout) leads to a resend, which is the main source of duplicate messages. Vendors differ on whether `AE` or `AR` means "retry"; the interface specification decides.

**Control IDs and duplicates.** MSH-10 (message control ID) is unique per sender per message. The acknowledgment echoes it in MSA-2; that pairing is how you join outbound to inbound in engine logs. A resend carries the same MSH-10, so (MSH-3, MSH-4, MSH-10) is the de-duplication key. Engines that transform a message usually keep MSH-10 but may regenerate it: check before joining across hops.

**ERR.** In 2.5 and later: ERR-2 error location (ERL), ERR-3 HL7 error code (table 0357), ERR-4 severity (table 0516: `E` error, `W` warning, `I` information), ERR-5 application error code, ERR-7 diagnostic information, ERR-8 user message. Before 2.5 only ERR-1 existed (error code and location), and many systems put the human-readable reason in MSA-3 (deprecated but everywhere). Table 0357: `0` accepted, `100` segment sequence error, `101` required field missing, `102` data type error, `103` table value not found, `200` unsupported message type, `201` unsupported event code, `202` unsupported processing ID, `203` unsupported version, `204` unknown key identifier, `205` duplicate key identifier, `206` application record locked, `207` application internal error.

An application error returned by a downstream bed-management system on an original-mode interface (MSA-2 echoes the control ID of the message the engine sent it; ERR-2 points at PV1-3; ERR-7 carries the diagnostic text):

```
MSH|^~\&|BEDMGMT|KVMC|KVIE|KVH|20261206143209-0600||ACK^A04^ACK|BM0004471902|P|2.5.1
MSA|AE|KVIE00088123377
ERR||PV1^1^3|103^Table value not found^HL70357|E|||Location KVED/WR9 not in location master
```

**Batch.** Files wrap messages as `FHS` (file header), `BHS` (batch header), messages, `BTS` (batch trailer), `FTS` (file trailer). `FHS` and `BHS` mirror MSH-1 to MSH-7 (separator, encoding characters, sending and receiving application and facility, creation time); BHS-11 is the batch control ID; BTS-1 is the message count in the batch and FTS-1 the batch count in the file, which give a completeness check. Typical batch flows: nightly charges, immunization registry uploads, reference-lab results, historical conversions. A file may also simply contain many messages back to back with no batch segments.

## 5. One fully annotated example: ADT A04

A walk-in patient is registered at the Kestrel Valley Medical Center emergency department front desk and placed in the waiting room. Shown one segment per line; on the wire each line ends with hex `0D`. Synthetic data.

```
MSH|^~\&|EHR|KVMC|KVIE|KVH|20261206143207-0600||ADT^A04^ADT_A01|KVMC2026120614320700441|P|2.5.1|||AL|NE
EVN|A04|20261206143207-0600|||E104532^Okafor^Maya^^^^^^KVH|20261206143112-0600|KVMC
PID|1||40718265^^^KVH^MR||Halvorsen^Dana^R^^^^L||19840317|F||2106-3^White^CDCREC|218 Larkspur Ln^^Kestrel Valley^MN^55012^USA^H||^PRN^CP^^^555^5550142|||M^Married^HL70002||70023318845^^^KVH^AN||||2186-5^Not Hispanic or Latino^CDCREC
PV1|1|E|KVED^WR^^KVMC|E||||||EMR||||1|||||3104458821^^^KVH^VN|||||||||||||||||||||||||20261206143112-0600
PV2|||^Chest pain
```

| Field | Value | Reading |
|---|---|---|
| MSH-1 | `\|` | Field separator (it is itself field 1) |
| MSH-2 | `^~\&` | Component, repetition, escape, subcomponent |
| MSH-3 / MSH-4 | `EHR` / `KVMC` | Sending application and facility |
| MSH-5 / MSH-6 | `KVIE` / `KVH` | Receiving application (the integration engine) and facility |
| MSH-7 | `20261206143207-0600` | Message built at 14:32:07 Central Standard Time |
| MSH-8 | empty | Security, almost never used |
| MSH-9 | `ADT^A04^ADT_A01` | ADT message, trigger A04 (register a patient), structure ADT_A01 |
| MSH-10 | `KVMC2026120614320700441` | Message control ID, echoed in the acknowledgment's MSA-2 |
| MSH-11 | `P` | Production |
| MSH-12 | `2.5.1` | Version |
| MSH-13, MSH-14 | empty | Sequence number, continuation pointer |
| MSH-15 / MSH-16 | `AL` / `NE` | Enhanced mode: always send a commit acknowledgment, never an application acknowledgment |
| EVN-1 | `A04` | Event code repeated (backward compatibility only from 2.5; trust MSH-9.2) |
| EVN-2 | `20261206143207-0600` | When the registrar's entry was recorded |
| EVN-3, EVN-4 | empty | Planned event time, event reason |
| EVN-5 | `E104532^Okafor^Maya^^^^^^KVH` | Operator: the registrar. XCN.1 employee number, XCN.2 family, XCN.3 given, XCN.9 assigning authority |
| EVN-6 | `20261206143112-0600` | When the event actually occurred: arrival at 14:31:12, 55 seconds before it was recorded |
| EVN-7 | `KVMC` | Event facility |
| PID-1 | `1` | Set ID |
| PID-2 | empty | Old external patient ID, unused |
| PID-3 | `40718265^^^KVH^MR` | Identifier list, one repetition: CX.1 number, CX.4 assigning authority `KVH`, CX.5 type `MR` |
| PID-4 | empty | Alternate ID, unused |
| PID-5 | `Halvorsen^Dana^R^^^^L` | Family, given, middle initial; XPN.7 `L` = legal name |
| PID-7 | `19840317` | Date of birth (PID-6 mother's maiden name is empty) |
| PID-8 | `F` | Administrative sex |
| PID-10 | `2106-3^White^CDCREC` | Race, CDC Race and Ethnicity code set (PID-9 alias is empty) |
| PID-11 | `218 Larkspur Ln^^Kestrel Valley^MN^55012^USA^H` | Home address |
| PID-13 | `^PRN^CP^^^555^5550142` | The "home phone" field: XTN.2 use code `PRN` (primary residence number), XTN.3 equipment type `CP` (a mobile), XTN.6 area code, XTN.7 local number |
| PID-16 | `M^Married^HL70002` | Marital status (PID-14, PID-15 empty) |
| PID-18 | `70023318845^^^KVH^AN` | Patient account number (PID-17 empty) |
| PID-22 | `2186-5^Not Hispanic or Latino^CDCREC` | Ethnic group (PID-19 to PID-21 empty) |
| PV1-1 | `1` | Set ID |
| PV1-2 | `E` | Patient class: emergency |
| PV1-3 | `KVED^WR^^KVMC` | Assigned location: PL.1 point of care `KVED`, PL.2 room `WR` (waiting room pseudo-location), PL.3 bed empty, PL.4 facility |
| PV1-4 | `E` | Admission type: emergency |
| PV1-7 | empty | No attending yet: nobody has picked the patient up. Its later appearance on an A08 is a door-to-provider proxy at some sites |
| PV1-10 | `EMR` | Hospital service (local code for emergency medicine) |
| PV1-14 | `1` | Admit source (local use of the UB-04 point-of-origin code 1, non-health-care facility) |
| PV1-19 | `3104458821^^^KVH^VN` | Visit number: the join key for everything that happens in this encounter |
| PV1-44 | `20261206143112-0600` | Admit date-time: for an ED visit, the arrival time |
| PV1-45 | absent | No discharge time: the visit is open |
| PV2-3 | `^Chest pain` | Admit reason, free text in CE.2: the registrar's version of the chief complaint |

What to notice: no bed, no provider, no acuity (triage has not happened, and acuity usually travels in an `OBX` or Z-segment anyway). The patient "enters the waiting room" in the data because PV1-3.2 is `WR`; they will "leave" it when an A02 or A08 changes PV1-3 to a treatment room, or when an A03 closes the visit, or when an A11 cancels this registration.

## 6. Header and patient segments: MSH, EVN, PID

### MSH: message header (all fields, v2.5.1)

| # | Name | Type | What an analyst uses it for |
|---|---|---|---|
| 1 | Field separator | ST | Always `\|` |
| 2 | Encoding characters | ST | Always `^~\&` in practice |
| 3 | Sending application | HD | Which system emitted the event; with MSH-4 identifies the feed |
| 4 | Sending facility | HD | Which hospital or campus; the first split for any multi-site analysis |
| 5 | Receiving application | HD | Intended destination; shows the fan-out when read from engine logs |
| 6 | Receiving facility | HD | As above |
| 7 | Date/time of message | TS | When the sender built the message. Baseline for interface lag |
| 8 | Security | ST | Rarely used |
| 9 | Message type | MSG | Code ^ trigger ^ structure. The primary routing and filtering key |
| 10 | Message control ID | ST | Unique ID; de-duplication and acknowledgment correlation |
| 11 | Processing ID | PT | `P` production, `T` training, `D` debugging (table 0103). Filter on it |
| 12 | Version ID | VID | Claimed version |
| 13 | Sequence number | NM | Sequence-number protocol, rare |
| 14 | Continuation pointer | ST | Message continuation, rare |
| 15 | Accept acknowledgment type | ID | Enhanced mode switch (table 0155) |
| 16 | Application acknowledgment type | ID | As above |
| 17 | Country code | ID | `USA`, often empty |
| 18 | Character set | ID, repeating | Declared encoding (table 0211); do not fully trust |
| 19 | Principal language of message | CE | Rare |
| 20 | Alternate character set handling scheme | ID | Rare |
| 21 | Message profile identifier | EI, repeating | Conformance profile claimed; common on public-health and lab messages. Last field in 2.5.1 (later versions append MSH-22 to MSH-28) |

### EVN: event type (all fields)

| # | Name | Type | What an analyst uses it for |
|---|---|---|---|
| 1 | Event type code | ID | Duplicate of MSH-9.2. Backward compatibility only from 2.5 and withdrawn in 2.7; often empty in newer feeds |
| 2 | Recorded date/time | TS | When the user's entry was committed |
| 3 | Date/time planned event | TS | For pending events (A14 pending admit, A15 pending transfer, A16 pending discharge) |
| 4 | Event reason code | IS | Table 0062: `01` patient request, `02` physician order, `03` census management, `O` other, `U` unknown; mostly local |
| 5 | Operator ID | XCN, repeating | The user who triggered the event: registrar, unit clerk, bed manager. Interface or batch accounts appear here too |
| 6 | Event occurred | TS | When it really happened. EVN-2 minus EVN-6 is the documentation delay; a large gap flags a back-dated entry |
| 7 | Event facility | HD | Added in 2.4 |

### PID: patient identification (fields 1 to 30; 31 to 39 exist in 2.5.1 and are rarely used in hospitals)

| # | Name | Type | What an analyst uses it for |
|---|---|---|---|
| 1 | Set ID | SI | `1` |
| 2 | Patient ID | CX | Backward compatibility only (old "external ID"); some legacy feeds still put the MRN or an enterprise ID here |
| 3 | Patient identifier list | CX, repeating | The identifiers. Pick the repetition by CX.5 (`MR`) and CX.4 (assigning authority), never by position alone |
| 4 | Alternate patient ID | CX | Backward compatibility only; legacy feeds use it for a second MRN |
| 5 | Patient name | XPN, repeating | Legal name first; aliases may follow. `ZZTEST` family name marks test patients at Kestrel Valley |
| 6 | Mother's maiden name | XPN | Identity matching; newborn linkage |
| 7 | Date/time of birth | TS | Age bands (pediatric, geriatric). Newborns carry a time |
| 8 | Administrative sex | IS | Table 0001. Named "Sex" before 2.4 |
| 9 | Patient alias | XPN | Deprecated in favour of repeating PID-5 |
| 10 | Race | CE, repeating | Equity stratification. Was a simple IS code in 2.3 |
| 11 | Patient address | XAD, repeating | ZIP code for catchment analysis |
| 12 | County code | IS | Deprecated in favour of XAD.9 |
| 13 | Phone number, home | XTN, repeating | Also where mobile and e-mail usually sit. Later versions (2.7 on) add PID-40 for all telecom and keep 13 and 14 for backward compatibility |
| 14 | Phone number, business | XTN, repeating | |
| 15 | Primary language | CE | Interpreter demand |
| 16 | Marital status | CE | |
| 17 | Religion | CE | Chaplaincy lists |
| 18 | Patient account number | CX | The billing account. Often one account per encounter, but recurring accounts span many visits: do not assume it equals the visit |
| 19 | SSN number, patient | ST | Backward compatibility only in 2.5.1 (the number belongs in PID-3 with type `SS`); still populated in many feeds. Mask it |
| 20 | Driver's license number | DLN | Rare; backward compatibility |
| 21 | Mother's identifier | CX, repeating | Links a newborn to the mother's record |
| 22 | Ethnic group | CE, repeating | |
| 23 | Birth place | ST | |
| 24 | Multiple birth indicator | ID | `Y` for twins and more: a classic patient-matching trap (same birth date, address, surname) |
| 25 | Birth order | NM | |
| 26 | Citizenship | CE | |
| 27 | Veterans military status | CE | |
| 28 | Nationality | CE | Deprecated |
| 29 | Patient death date and time | TS | Often arrives on an A08 well after the event |
| 30 | Patient death indicator | ID | `Y` / `N` |

## 7. Visit segments: PV1, PV2 and the other ADT segments

### PV1: patient visit (all 52 fields)

PV1 is the single most useful segment for operations: who is where, in what status, under whom, since when. Types shown are v2.5.1; in the newest versions the IS fields become CWE, TS becomes DTM, and two fields are appended (PV1-53 service episode description, PV1-54 service episode identifier) that hospital feeds do not use.

| # | Name | Type | What an analyst uses it for |
|---|---|---|---|
| 1 | Set ID | SI | `1` |
| 2 | Patient class | IS | Table 0004: `E`, `I`, `O` and so on. The coarse census split. Required. Observation has no code in the standard table: sites send `O` plus a patient type, or a local class such as `OBS` |
| 3 | Assigned patient location | PL | Where the patient is now: unit ^ room ^ bed ^ facility. The basis of census, bed occupancy and the ED tracking picture |
| 4 | Admission type | IS | Table 0007, or the UB-04 type-of-admission digits. Emergency versus elective mix |
| 5 | Preadmit number | CX | Links a pre-registration to the eventual visit |
| 6 | Prior patient location | PL | Where the patient was before this transfer (A02). With PV1-3 gives the from-to pair; often empty, so keep your own last-known location |
| 7 | Attending doctor | XCN, repeating | Responsible physician; service-line and team attribution |
| 8 | Referring doctor | XCN, repeating | Referral patterns |
| 9 | Consulting doctor | XCN, repeating | Consult load (unreliable: many sites do not maintain it; the standard prefers `ROL`) |
| 10 | Hospital service | IS | Table 0069, local: `MED`, `SUR`, `CAR`. Service-line census |
| 11 | Temporary location | PL | A patient away from the assigned bed (in imaging, dialysis, the operating room) while keeping the bed; set by A09/A10 tracking events where used |
| 12 | Preadmit test indicator | IS | Rare |
| 13 | Re-admission indicator | IS | `R` where populated; do not rely on it for readmission rates |
| 14 | Admit source | IS | Table 0023, usually the UB-04 point-of-origin code. Transfers in, clinic referrals |
| 15 | Ambulatory status | IS | Table 0009; rare |
| 16 | VIP indicator | IS | Local. Drives restricted-access ("break the glass") handling |
| 17 | Admitting doctor | XCN, repeating | Who admitted; for ED admissions often the hospitalist |
| 18 | Patient type | IS | Table 0018, entirely local: the finer class (`OBS`, `SDS` same-day surgery, `ER`, `NB` newborn). Often more useful than PV1-2 |
| 19 | Visit number | CX | The encounter identifier. Primary join key across ADT, orders, results, charges |
| 20 | Financial class | FC, repeating | Payer category (Medicare, Medicaid, commercial, self-pay), local codes |
| 21 to 24 | Charge price indicator; courtesy code; credit rating; contract code | IS each | Billing, rarely populated |
| 25 to 27 | Contract effective date; contract amount; contract period | DT, NM, NM | Billing, rarely populated |
| 28 to 31 | Interest code; transfer to bad debt code; transfer to bad debt date; bad debt agency code | IS, IS, DT, IS | Billing, rarely populated |
| 32 to 35 | Bad debt transfer amount; bad debt recovery amount; delete account indicator; delete account date | NM, NM, IS, DT | Billing, rarely populated |
| 36 | Discharge disposition | IS | Table 0112, usually the UB-04 patient status code: home, skilled nursing, against medical advice, expired. ED sites add local codes for left-without-being-seen and eloped |
| 37 | Discharged to location | DLD | The receiving facility, when recorded |
| 38 | Diet type | CE | Feeds the food-service system |
| 39 | Servicing facility | IS | Campus within a multi-facility organization |
| 40 | Bed status | IS | Table 0116. Backward compatibility only since 2.3 (withdrawn in 2.7); bed status properly travels in `NPU` or in PL.5 of a location |
| 41 | Account status | IS | Table 0117, local: pre-admitted, active, discharged, final-billed |
| 42 | Pending location | PL | Where the patient is going to go: the bed request target on A15 (pending transfer). The boarding signal where sites populate it |
| 43 | Prior temporary location | PL | Counterpart of PV1-11 |
| 44 | Admit date/time | TS | Start of the visit. For ED visits, arrival. For inpatients admitted through the ED, either the ED arrival or the inpatient admission time: varies by site and must be confirmed |
| 45 | Discharge date/time | TS | End of the visit; present from the A03 on, and emptied again by an A13 (cancel discharge) |
| 46 to 49 | Current patient balance; total charges; total adjustments; total payments | NM each | Billing |
| 50 | Alternate visit ID | CX | A second encounter number (legacy system, or the ED system's own number) |
| 51 | Visit indicator | IS | Table 0326: `A` account level, `V` visit level. Tells you whether the PV1 data describes the account or one visit |
| 52 | Other healthcare provider | XCN, repeating | Backward compatibility only since 2.4 (withdrawn in 2.7); use the `ROL` segment |

Reading PV1 by event: on A01/A04, PV1-3 is the first location; on A02, PV1-3 is the new and PV1-6 the old location; on A03, PV1-3 usually still holds the last location and PV1-45 and PV1-36 are filled; on A08, any field may have changed and the message does not say which. An update message normally carries a full snapshot of PID and PV1, so "the latest message wins" is right for attributes but wrong for location if messages arrive out of order: order by EVN-6 or EVN-2, not by receipt.

### PV2 and the other ADT segments (operationally important fields)

| Segment | Purpose | Fields that matter |
|---|---|---|
| PV2 | Visit, additional information | 1 prior pending location; 3 admit reason (CE, often text only: the chief complaint proxy); 4 transfer reason; 8 expected admit date/time; 9 expected discharge date/time (the planned-discharge signal for capacity forecasting, where maintained); 10 estimated length of inpatient stay; 12 visit description; 22 visit protection indicator; 24 patient status code; 38 mode of arrival code (table 0430: `A` ambulance, `C` car, `F` on foot, `H` helicopter, `P` public transport, `O` other, `U` unknown); 40 admission level of care code; 47 expected leave-of-absence return |
| PD1 | Patient additional demographics | 3 patient primary facility; 4 primary care provider (deprecated in favour of ROL, still common); 11 publicity code; 12 protection indicator (`Y` = restrict access to this patient's information; some sites use it for the facility-directory opt-out, others a Z-segment) |
| NK1 | Next of kin and contacts (repeats) | 1 set ID; 2 name; 3 relationship (table 0063); 4 address; 5 phone; 7 contact role (table 0131, for example emergency contact) |
| MRG | Merge information | 1 prior patient identifier list (the identifier that is going away; the survivor is in PID-3); 3 prior account number; 5 prior visit number; 7 prior patient name. Used by A40 (merge patient) and its relatives; in 2.3 feeds also A34/A35/A36. A merge silently re-keys history: every stored event under the old MRN must be re-pointed |
| AL1 | Allergy (repeats) | 2 allergen type (table 0127: `DA` drug, `FA` food, `EA` environmental, `MA` miscellaneous); 3 allergen code and description; 4 severity (table 0128: `SV`, `MO`, `MI`, `U`); 5 reaction; 6 identification date |
| DG1 | Diagnosis (repeats) | 1 set ID; 3 diagnosis code (ICD-10-CM in CE); 4 description (deprecated, still filled); 5 diagnosis date/time; 6 diagnosis type (table 0052: `A` admitting, `W` working, `F` final); 15 diagnosis priority (1 = principal); 16 diagnosing clinician. In real-time ADT expect admitting or working diagnoses or free text; final coded diagnoses arrive days after discharge |
| PR1 | Procedure (repeats) | 3 procedure code; 5 procedure date/time; 6 functional type; 7 procedure minutes; 8 anesthesiologist; 11 surgeon (8 and 11 deprecated for ROL in later versions); 16 procedure code modifier |
| GT1 | Guarantor | 2 guarantor number; 3 name; 5 address; 6 phone; 8 date of birth; 11 relationship; 12 SSN. Pure PHI, little operational value |
| IN1 | Insurance (repeats, one per coverage) | 1 set ID (1 = primary); 2 insurance plan ID; 3 insurance company ID; 4 company name; 8 group number; 12/13 plan effective and expiration dates; 15 plan type; 16 name of insured; 17 insured's relationship to patient; 22 coordination of benefits priority; 36 policy number; 49 insured's ID number. `IN2` and `IN3` extend it (IN3 carries authorization and certification) |
| ROL | Role (repeats) | 1 role instance ID; 2 action code (`AD` add, `UP` update, `DE` delete); 3 role (table 0443: `AT` attending, `AD` admitting, `CP` consulting, `RP` referring, `PP` primary care, `FHCP` family health care professional); 4 role person (XCN); 5 and 6 role begin and end date/time. The modern way to carry the care team with start and stop times |
| NPU | Bed status update (in A20) | 1 bed location (PL); 2 bed status (table 0116). Housekeeping and bed-management systems emit these; the turn-around of a bed from `H` or `K` to `U` is the bed-cleaning interval |

## 8. Order and result segments: ORC, OBR, OBX, NTE, SPM, TQ1

Vocabulary: the **placer** is the system where the order was written (usually the EHR); the **filler** is the department system that performs it (laboratory information system, radiology information system, pharmacy). Each assigns its own number. Order messages are `ORM^O01` (all order types, up to 2.5) or `OML^O21` (lab) and `OMG`/`OMI` (imaging) in newer feeds; results are `ORU^R01`; pharmacy uses `RDE`, `RDS`, `RAS`.

### ORC: common order (all fields, v2.5.1)

| # | Name | Type | What an analyst uses it for |
|---|---|---|---|
| 1 | Order control | ID | Table 0119: what this message does to the order (`NW` new, `CA` cancel, `SC` status change, `RE` results). Required. The order-lifecycle verb |
| 2 | Placer order number | EI | The EHR's order ID (`ORD884213907`). Join key order to result |
| 3 | Filler order number | EI | The department's ID; for lab usually the accession or derived from it |
| 4 | Placer group number | EI | Groups orders signed together (an order set, a requisition) |
| 5 | Order status | ID | Table 0038: `IP`, `SC`, `CM`, `CA`, `DC`, `HD` |
| 6 | Response flag | ID | Rare |
| 7 | Quantity/timing | TQ | Deprecated in 2.5 for TQ1 but still the usual home of priority (TQ.6) and start time (TQ.4) |
| 8 | Parent | EIP | Links child orders to a parent (for example each dose or each timed draw). "Parent order" in later versions |
| 9 | Date/time of transaction | TS | When this order action was entered. The "order signed" clock on an `NW`. "Date/time of order event" in later versions |
| 10 | Entered by | XCN | The person who keyed it (a nurse or unit clerk for verbal orders) |
| 11 | Verified by | XCN | Co-signer or verifier |
| 12 | Ordering provider | XCN | The clinician responsible for the order |
| 13 | Enterer's location | PL | Where it was entered |
| 14 | Call back phone number | XTN | Critical-result call-back |
| 15 | Order effective date/time | TS | When the action takes effect (a future discontinue, for example) |
| 16 | Order control code reason | CE | Why: cancel reasons live here |
| 17, 18 | Entering organization; entering device | CE each | |
| 19 | Action by | XCN | Who performed the action in ORC-1, if not the enterer |
| 20 | Advanced beneficiary notice code | CE | Medicare billing notice |
| 21 | Ordering facility name | XON | Outreach and reference-lab clients |
| 22 to 24 | Ordering facility address; ordering facility phone number; ordering provider address | XAD, XTN, XAD | |
| 25 | Order status modifier | CWE | |
| 26 | Advanced beneficiary notice override reason | CWE | |
| 27 | Filler's expected availability date/time | TS | Promised result time, where sent |
| 28 | Confidentiality code | CWE | |
| 29 | Order type | CWE | Inpatient versus outpatient order (table 0482: `I`, `O`) |
| 30 | Enterer authorization mode | CNE | How the order reached the enterer (table 0483: `EL` electronic, `VO` voice, `PH` phone, `PA` paper, `FX` fax, `IP` in person, `EM` e-mail, `MA` mail, `RE` reflexive, `VC` video-conference). Where populated, `VO` and `PH` identify verbal and telephone orders |
| 31 | Parent universal service identifier | CWE | Added in 2.5.1 |

### OBR: observation request (all fields, v2.5.1)

In an order message OBR describes what was asked for; in a result message it is the report header above its `OBX` lines.

| # | Name | Type | What an analyst uses it for |
|---|---|---|---|
| 1 | Set ID | SI | Sequence of OBR within the message |
| 2 | Placer order number | EI | Same as ORC-2 |
| 3 | Filler order number | EI | Same as ORC-3 |
| 4 | Universal service identifier | CE | What was ordered: the test, panel or exam code (local codes are the norm; LOINC or CPT sometimes). Required |
| 5 | Priority | ID | Backward compatibility only since 2.4; older feeds put `S` (stat) or `R` (routine) here |
| 6 | Requested date/time | TS | Backward compatibility only since 2.4 |
| 7 | Observation date/time | TS | The clinically relevant time: specimen collection for lab, exam start for imaging |
| 8 | Observation end date/time | TS | End of a timed collection or of the exam |
| 9 | Collection volume | CQ | |
| 10 | Collector identifier | XCN | Who drew the specimen (phlebotomist or nurse) |
| 11 | Specimen action code | ID | Table 0065: `A` add-on to existing specimen, `G` generated (reflex) order, `L` lab to collect, `O` collected by other than lab |
| 12 | Danger code | CE | |
| 13 | Relevant clinical information | ST | Free text for the performer |
| 14 | Specimen received date/time | TS | Receipt in the lab: collection-to-receipt is the transport interval. Deprecated in 2.5 for SPM-18; still very common |
| 15 | Specimen source | SPS | Deprecated in 2.5 for SPM; still very common |
| 16 | Ordering provider | XCN | Same as ORC-12 |
| 17 | Order callback phone number | XTN | |
| 18 to 21 | Placer field 1; placer field 2; filler field 1; filler field 2 | ST each | Free for local use. Imaging feeds that follow the IHE radiology profiles carry the accession number in OBR-18 and the requested procedure ID in OBR-19; otherwise read the interface specification |
| 22 | Results report/status change date/time | TS | When the result was released or its status changed: the end of the turnaround clock |
| 23 | Charge to practice | MOC | |
| 24 | Diagnostic service section ID | ID | Table 0074: `LAB`, `CH` chemistry, `HM` hematology, `MB` microbiology, `BLB` blood bank, `SP` surgical pathology, `RAD`, `CT`, `NMR` (MRI), `RUS` (ultrasound), `NMS` nuclear medicine, `EC` electrocardiography |
| 25 | Result status | ID | Table 0123: status of the whole report (`P` preliminary, `F` final, `C` corrected, `X` cancelled) |
| 26 | Parent result | PRL | Links a susceptibility panel to the organism `OBX` in the parent culture |
| 27 | Quantity/timing | TQ | Deprecated in 2.5 for TQ1; priority in TQ.6 |
| 28 | Result copies to | XCN, repeating | |
| 29 | Parent | EIP | Parent order numbers (reflex tests, microbiology children) |
| 30 | Transportation mode | ID | Table 0124: `PORT` portable, `WHLC` wheelchair, `CART` stretcher, `WALK`. Useful for imaging and transport analysis |
| 31 | Reason for study | CE, repeating | Indication for the exam |
| 32 | Principal result interpreter | NDL | The reading radiologist or pathologist |
| 33 | Assistant result interpreter | NDL | Resident or fellow |
| 34 | Technician | NDL | Technologist who performed the exam |
| 35 | Transcriptionist | NDL | |
| 36 | Scheduled date/time | TS | When the exam is scheduled |
| 37 to 40 | Number of sample containers; transport logistics of collected sample; collector's comment; transport arrangement responsibility | NM, CE, CE, CE | Rarely populated |
| 41 to 43 | Transport arranged; escort required; planned patient transport comment | ID, ID, CE | Rarely populated |
| 44 | Procedure code | CE | The billable procedure (CPT) |
| 45 | Procedure code modifier | CE | |
| 46 | Placer supplemental service information | CE | Laterality and similar qualifiers |
| 47 | Filler supplemental service information | CE | |
| 48 | Medically necessary duplicate procedure reason | CWE | |
| 49 | Result handling | IS | |
| 50 | Parent universal service identifier | CWE | Added in 2.5.1 |

### OBX: observation/result (all fields, v2.5.1)

One OBX per observed value. OBX is also the general-purpose "name = value" carrier: vital signs, triage acuity, height and weight in ADT messages, device data, and report text all use it.

| # | Name | Type | What an analyst uses it for |
|---|---|---|---|
| 1 | Set ID | SI | Line number within the OBR |
| 2 | Value type | ID | Table 0125: the data type of OBX-5 (`NM`, `ST`, `TX`, `FT`, `CE`, `CWE`, `SN`, `TS`, `DT`, `ED`, `RP`). Parse OBX-5 according to this |
| 3 | Observation identifier | CE | What was measured: LOINC and/or a local code. Required |
| 4 | Observation sub-ID | ST | Groups related OBX lines (organism 1, organism 2; lines of one report section) |
| 5 | Observation value | varies | The value. May repeat. Numeric results are often sent as `ST` or `SN` because of values like `<0.01` |
| 6 | Units | CE | Unit of measure (UCUM or local) |
| 7 | References range | ST | Text such as `136-145` or `<5.0` |
| 8 | Abnormal flags | IS, repeating | Table 0078: `H`, `L`, `HH`, `LL`, `A`, `AA`. `HH`/`LL`/`AA` mark critical (panic) values. Renamed "Interpretation codes" in 2.7 |
| 9 | Probability | NM | Rare |
| 10 | Nature of abnormal test | ID | Table 0080; rare |
| 11 | Observation result status | ID | Table 0085: `P`, `F`, `C` and others. Required. Status of this one value |
| 12 | Effective date of reference range | TS | Rare |
| 13 | User defined access checks | ST | Rare |
| 14 | Date/time of the observation | TS | When the value was true of the patient (collection time for lab; reading time for vitals). Falls back to OBR-7 when empty |
| 15 | Producer's ID | CE | The performing lab (reference lab identification) |
| 16 | Responsible observer | XCN | Who verified or documented the value |
| 17 | Observation method | CE | |
| 18 | Equipment instance identifier | EI | The analyzer or device that produced the value. Added in 2.5 |
| 19 | Date/time of the analysis | TS | When the instrument ran it. Added in 2.5 |
| 20 to 22 | Reserved in 2.5.1 | | Later versions use them for observation site, observation instance identifier and mood code |
| 23 | Performing organization name | XON | Added in 2.5.1 (US lab reporting rules require it) |
| 24 | Performing organization address | XAD | Added in 2.5.1 |
| 25 | Performing organization medical director | XCN | Added in 2.5.1 |

```
OBX|1|NM|2951-2^Sodium^LN||128|mmol/L|136-145|L|||F|||20261206150500-0600
OBX|2|NM|2823-3^Potassium^LN||6.4|mmol/L|3.5-5.1|HH|||F|||20261206150500-0600
```

Here OBX-2 = `NM`, OBX-3 = the LOINC code, OBX-5 = the value, OBX-6 units, OBX-7 range, OBX-8 flag (`HH` = critical high), OBX-11 = `F` final, OBX-14 = collection time.

### NTE, SPM, TQ1

| Segment | Purpose | Fields that matter |
|---|---|---|
| NTE | Notes and comments; attaches to whatever segment precedes it (PID, ORC/OBR, or an OBX) | 1 set ID; 2 source of comment (table 0105: `L` filler, `P` placer, `O` other); 3 comment (FT, repeating); 4 comment type. Holds things like "specimen hemolyzed" and "critical result called to RN at 15:22, read back": free text, so PHI risk |
| SPM | Specimen (2.5 and later) | 2 specimen ID (EIP); 4 specimen type (table 0487); 8 specimen source site; 17 specimen collection date/time (DR); 18 specimen received date/time; 21 specimen reject reason (table 0490: `RH` hemolysis, `RC` clotting, `QS` quantity not sufficient, `RB` broken container, and others); 24 specimen condition (table 0493) |
| TQ1 | Timing/quantity (2.5 and later) | 2 quantity; 3 repeat pattern (`Q6H`, `BID`); 7 start date/time; 8 end date/time; 9 priority (table 0485: `S` stat, `A` as soon as possible, `R` routine, `P` pre-op, `T` timing critical) |

## 9. Scheduling, documents, charges, pharmacy, acknowledgment and batch segments

Only the operationally important fields are listed.

| Segment | Purpose | Fields that matter |
|---|---|---|
| SCH | Scheduling activity information (SIU messages, S12 onward) | 1 placer appointment ID; 2 filler appointment ID (the scheduling system's appointment number: the key); 5 schedule ID; 6 event reason (why booked, rescheduled, cancelled); 7 appointment reason; 8 appointment type; 9 and 10 duration and units; 11 appointment timing quantity (TQ; start in TQ.4, end in TQ.5; deprecated in 2.5 for TQ1 yet nearly universal); 16 filler contact person; 20 entered by person; 25 filler status code (table 0278) |
| RGS | Resource group: opens each group of resources in an SIU | 1 set ID; 2 segment action code (`A` add, `D` delete, `U` update); 3 resource group ID |
| AIS | Appointment information, service | 3 universal service identifier (what is being done); 4 start date/time; 7 and 8 duration and units; 10 filler status code |
| AIG | Appointment information, general resource (equipment) | 3 resource ID; 4 resource type; 8 start date/time; 11 and 12 duration and units; 14 filler status code |
| AIL | Appointment information, location resource (room, operating room, clinic) | 3 location resource ID (PL); 4 location type; 6 start date/time; 9 and 10 duration and units; 12 filler status code |
| AIP | Appointment information, personnel resource | 3 personnel resource ID (XCN); 4 resource type or role; 6 start date/time; 9 and 10 duration and units; 12 filler status code |
| TXA | Transcription document header (MDM messages, T01 to T11) | 2 document type (table 0270: `HP` history and physical, `DS` discharge summary, `OP` operative report, `CN` consultation, `PN` procedure note); 4 activity date/time; 5 primary activity provider; 6 origination date/time; 7 transcription date/time; 9 originator; 12 unique document number; 13 parent document number (addenda, replacements); 14 and 15 placer and filler order numbers; 17 document completion status (table 0271); 18 confidentiality status; 19 availability status (`AV` available, `CA` deleted, `OB` obsolete, `UN` unavailable); 22 authentication person and time stamp. The body follows in `OBX` segments |
| FT1 | Financial transaction (DFT^P03 charge messages) | 2 transaction ID; 4 transaction date (the service date); 5 transaction posting date (gap to FT1-4 = charge lag); 6 transaction type (table 0017); 7 transaction code (the charge-master item); 10 quantity; 11 and 12 extended and unit amount; 13 department code; 16 assigned patient location; 19 diagnosis code; 20 performed by; 21 ordered by; 23 filler order number; 25 procedure code (CPT/HCPCS); 26 modifier |
| RXO | Pharmacy order as the prescriber wrote it | 1 requested give code; 2 and 3 requested give amount minimum and maximum; 4 units; 5 dosage form; 7 provider's administration instructions |
| RXE | Pharmacy encoded order: the pharmacist-verified version (RDE messages) | 1 quantity/timing (deprecated for TQ1); 2 give code (the drug; NDC, RxNorm or formulary code); 3 and 4 give amount minimum and maximum; 5 give units; 6 dosage form; 10 and 11 dispense amount and units; 15 prescription number; 23 and 24 give rate amount and units (infusions) |
| RXD | Pharmacy dispense (RDS messages) | 1 dispense sub-ID counter; 2 dispense/give code; 3 date/time dispensed; 4 and 5 actual dispense amount and units; 7 prescription number; 10 dispensing provider; 13 dispense-to location |
| RXG | Pharmacy give: a scheduled dose (RGV messages) | 1 give sub-ID counter; 3 quantity/timing; 4 give code; 5 and 6 give amount; 7 give units |
| RXA | Pharmacy administration: a dose actually given (RAS messages; also VXU immunization messages) | 1 give sub-ID counter; 2 administration sub-ID counter; 3 and 4 date/time start and end of administration; 5 administered code; 6 and 7 administered amount and units; 10 administering provider; 11 administered-at location; 15 lot number; 16 expiration date; 17 manufacturer; 18 refusal reason; 20 completion status (`CP` complete, `RE` refused, `NA` not administered, `PA` partially administered); 21 action code |
| RXR | Route (follows RXO, RXE, RXD, RXG or RXA) | 1 route (table 0162: `IV`, `PO`, `IM`, `SC`); 2 administration site; 3 administration device (`IVP` IV pump and others); 4 administration method |
| MSA | Message acknowledgment | 1 acknowledgment code (table 0008); 2 message control ID of the message being acknowledged; 3 text message (deprecated, widely used for the error text) |
| ERR | Error | See section 4 |
| FHS / BHS | File / batch header | 1 and 2 separators; 3 to 6 sending and receiving application and facility; 7 creation date/time; 9 name/ID; 11 control ID; 12 reference control ID |
| BTS / FTS | Batch / file trailer | BTS-1 batch message count; FTS-1 file batch count |

Floor-to-data note on medication: bedside barcode administration is recorded in the EHR and only reaches v2 as `RAS` with `RXA` where a downstream consumer needs it; many hospitals never emit it on an interface. Do not promise administration data from a v2 feed without checking the interface inventory. See `periop-ancillary-services.md`.

## 10. Code tables

"HL7" tables have values fixed by the standard; "User" tables carry only suggested values and each site defines its own. Always profile the actual values in the feed before building logic.

| Table | Name (where used) | Kind | Values |
|---|---|---|---|
| 0001 | Administrative sex (PID-8) | User | `F` female, `M` male, `O` other, `U` unknown, `A` ambiguous, `N` not applicable |
| 0003 | Event type (MSH-9.2, EVN-1) | HL7 | A01 to A62 and the rest: see `hl7v2-workflows.md` |
| 0004 | Patient class (PV1-2) | User | `E` emergency, `I` inpatient, `O` outpatient, `P` preadmit, `R` recurring patient, `B` obstetrics, `C` commercial account, `N` not applicable, `U` unknown |
| 0007 | Admission type (PV1-4) | User | `A` accident, `C` elective, `E` emergency, `L` labor and delivery, `N` newborn, `R` routine, `U` urgent. Many US sites send the UB-04 type-of-admission code instead: `1` emergency, `2` urgent, `3` elective, `4` newborn, `5` trauma, `9` information not available (UB-04 values unverified here) |
| 0008 | Acknowledgment code (MSA-1) | HL7 | `AA`, `AE`, `AR`, `CA`, `CE`, `CR` |
| 0017 | Transaction type (FT1-6) | User | `CG` charge, `CD` credit, `PY` payment, `AJ` adjustment |
| 0023 | Admit source (PV1-14) | User | Suggested in 2.5.1 (unverified here; the newest edition lists no values): `1` physician referral, `2` clinic referral, `3` HMO referral, `4` transfer from a hospital, `5` transfer from a skilled nursing facility, `6` transfer from another health care facility, `7` emergency room, `8` court/law enforcement, `9` information not available. US sites normally send the UB-04 point-of-origin codes maintained by the National Uniform Billing Committee (NUBC), which reuse the digits with different meanings: `1` is "non-health-care facility point of origin", `7` (emergency room) was discontinued, and letter codes exist such as `D` (transfer between distinct units of the same hospital), `E` (ambulatory surgery center) and `F` (hospice). UB-04 values unverified here: check the current NUBC manual |
| 0038 | Order status (ORC-5) | HL7 | `A` some results available, `CA` cancelled, `CM` completed, `DC` discontinued, `ER` error, `HD` on hold, `IP` in process, `RP` replaced, `SC` in process and scheduled |
| 0052 | Diagnosis type (DG1-6) | User | `A` admitting, `W` working, `F` final |
| 0069 | Hospital service (PV1-10) | User | Suggested `CAR` cardiac, `MED` medical, `PUL` pulmonary, `SUR` surgical, `URO` urology; in reality a local list of dozens |
| 0078 | Abnormal flags (OBX-8) | User | `L` low, `H` high, `LL` critical low, `HH` critical high, `<` and `>` off-scale, `N` normal, `A` abnormal, `AA` critical abnormal, `U` and `D` significant change up and down, `B` better, `W` worse; microbiology susceptibility `S` susceptible, `R` resistant, `I` intermediate, `MS`, `VS` |
| 0085 | Observation result status (OBX-11) | HL7 | `F` final, `P` preliminary, `C` correction replacing a final, `R` entered but not verified, `I` specimen in lab, results pending, `S` partial, `X` cannot be obtained, `D` delete this observation, `W` post original as wrong (wrong patient), `U` change status to final without resending, `N` not asked, `O` order detail only. Later versions add `A` amended, `B` appended and `V` verified |
| 0103 | Processing ID (MSH-11) | HL7 | `P` production, `T` training, `D` debugging |
| 0112 | Discharge disposition (PV1-36) | User | The standard lists no values and tells US senders to use the UB-04 patient discharge status codes (NUBC). The common ones (unverified here: check the current NUBC manual): `01` home or self-care, `02` short-term general hospital, `03` skilled nursing facility, `04` intermediate care facility, `05` designated cancer center or children's hospital, `06` home health service, `07` left against medical advice, `20` expired, `21` court/law enforcement, `30` still a patient, `43` federal health care facility, `50` hospice at home, `51` hospice in a medical facility, `61` swing bed, `62` inpatient rehabilitation facility, `63` long-term care hospital, `65` psychiatric hospital, `66` critical access hospital, `70` other institution. Real feeds add local codes (left without being seen, eloped), and the EHR often emits its own internal codes and maps to UB-04 only on the claim |
| 0116 | Bed status (NPU-2, PV1-40) | User | `C` closed, `H` housekeeping, `O` occupied, `U` unoccupied, `K` contaminated, `I` isolated |
| 0119 | Order control (ORC-1) | HL7 | From the placer: `NW` new order, `CA` cancel request, `DC` discontinue request, `HD` hold request, `RL` release hold, `XO` change request, `SS` send status. From the filler: `OK` accepted, `UA` unable to accept, `OC` order cancelled, `CR` cancelled as requested, `UC` unable to cancel, `OD` order discontinued, `DR` discontinued as requested, `OH` order held, `XX` order changed unsolicited, `XR` changed as requested, `SC` status changed, `RE` observations to follow, `SN` send order number, `NA` number assigned. Hierarchy: `PA` parent, `CH` child, `RO` replacement, `RP` replace request, `RU` replaced unsolicited, `RF` refill request |
| 0123 | Result status (OBR-25) | HL7 | `O` order received, specimen not yet received; `I` specimen received, procedure incomplete; `S` scheduled, not done; `A` some results available; `P` preliminary; `R` results stored, not verified; `F` final; `C` correction to results; `X` no results, order cancelled; `Y` no order on record; `Z` no record of this patient. Later versions add `M` corrected, not final, and `N` procedure completed, results pending |
| 0125 | Value type (OBX-2) | HL7 | The data-type codes of section 3: `NM`, `ST`, `TX`, `FT`, `CE`, `CWE`, `SN`, `TS`, `DT`, `TM`, `ED`, `RP`, `CX`, `XCN` and others |
| 0155 | Accept/application acknowledgment conditions (MSH-15, MSH-16) | HL7 | `AL` always, `NE` never, `ER` error or reject only, `SU` successful completion only |
| 0203 | Identifier type (CX.5) | HL7, extensible | See section 3 |
| 0271 | Document completion status (TXA-17) | HL7 | `DI` dictated, `DO` documented, `IP` in progress, `IN` incomplete, `PA` pre-authenticated, `AU` authenticated, `LA` legally authenticated |
| 0278 | Filler status code (SCH-25 and the AI* segments) | HL7, extended locally | `Pending`, `Waitlist`, `Booked`, `Started`, `Complete`, `Cancelled`, `Dc` (discontinued while in progress; `Discontinued` in the newest versions), `Deleted`, `Blocked`, `Overbook`, `Noshow`: spelled-out words, capitalisation varies by sender |

Specimen tables: 0487 specimen type and the older 0070 specimen source (in OBR-15), 0490 reject reason, 0493 specimen condition. Sites use local codes heavily in all of them.

## 11. Timestamps and what each one means

| Field | Clock | Typical use |
|---|---|---|
| MSH-7 | Sender built the message | Interface lag = receiver's receipt time minus MSH-7 |
| EVN-2 | User's entry was recorded | Documentation delay = EVN-2 minus EVN-6 |
| EVN-6 | Event actually occurred | The time to use for flow intervals when populated; otherwise fall back to EVN-2, then MSH-7 |
| EVN-3 | Planned time of a pending event | Planned admissions, transfers, discharges |
| PV1-44 / PV1-45 | Visit start / end | Length of stay; arrivals and departures by hour |
| PV2-8 / PV2-9 | Expected admit / expected discharge | Capacity forecasting |
| ORC-9 | Order action entered | Start of order-to-result turnaround |
| OBR-7 (and SPM-17) | Specimen collected or exam performed | Collect-to-result; clinically relevant time |
| OBR-14 (and SPM-18) | Specimen received in the lab | Transport interval; in-lab turnaround starts here |
| OBX-19 | Instrument analysis time | Analyzer-level timing |
| OBR-22 | Result released or status changed | End of the turnaround clock |
| OBX-14 | Observation time per value | Vitals and point-of-care timing |
| TXA-4, TXA-6, TXA-7, TXA-22 | Activity, origination, transcription, authentication | Documentation timeliness (for example operative note within 24 hours) |
| FT1-4 / FT1-5 | Service date / posting date | Charge lag |
| RXA-3 | Dose given | Medication timing |

Realities. Most feeds send local time with no offset (`20261206143207`): you must know the sender's time zone, and a multi-time-zone health system needs it per facility (MSH-4). Kestrel Valley examples always carry the offset; real ones mostly do not. Precision varies by field and system: minute-level (`202612061432`) is common in ADT, and date-only in birth dates. At the autumn clock change (in the US, the first Sunday of November: 1 November 2026) local times from 01:00 to 01:59 occur twice, so without offsets events appear out of order and intervals can go negative; at the spring change (second Sunday of March) 02:00 to 02:59 does not exist and intervals are an hour off. Some EHRs schedule a short downtime during the repeated hour for exactly this reason. Clocks drift on departmental systems: a result "released" before the specimen was "received" usually means two unsynchronised servers, not time travel. A user may enter EVN-6 retrospectively (a discharge entered at 15:10 for a patient who left at 13:40), so real-time views and retrospective reports legitimately disagree.

## 12. Data sources and logs

| Source | What it records | Messages and key fields | Owner | Freshness |
|---|---|---|---|---|
| EHR registration and bed-management feed | Registration, admission, transfer, discharge, updates, merges | ADT A01 to A62; EVN, PID, PV1, PV2, MRG | Patient access; IT integration team | Seconds |
| EHR order feed | Orders and status changes to ancillaries | ORM^O01, OML, OMG, RDE; ORC, OBR, TQ1 | Clinical informatics; integration team | Seconds |
| Laboratory information system | Results, corrections, specimen status | ORU^R01; OBR, OBX, NTE, SPM | Laboratory | Seconds after verification |
| Radiology information system and reporting | Exam status and reports | ORM/OMI status updates (`SC`), ORU^R01 with report text, MDM | Imaging | Seconds |
| Scheduling | Appointments and surgical cases | SIU S12 to S26; SCH, RGS, AIS, AIL, AIP | Ambulatory or perioperative scheduling | Seconds |
| Transcription and document systems | Notes and their status | MDM T01 to T11; TXA, OBX | Health information management | Seconds to minutes |
| Charge capture | Charges and credits | DFT^P03; FT1 | Revenue cycle | Real time or nightly batch |
| Pharmacy | Verified orders, dispenses, administrations | RDE, RDS, RAS; RXE, RXD, RXA, RXR | Pharmacy | Seconds |
| Interface engine message store and logs | Every message in and out per interface, acknowledgments, errors, queue depth | Raw messages plus engine metadata (interface name, receive and send time, status) | Integration team | Real time; retention often days to weeks for full messages |

The interface engine's message store is usually the only place where all of these can be read together, and its retention is short because the messages are full of PHI. Details of engine logs: `health-it-landscape.md`.

## 13. Parsing checklist

1. Split messages on the MLLP frame or at `MSH|` at the start of a segment; then split segments on CR (tolerate CR+LF and bare LF from file exports).
2. Read the delimiters from MSH-1 and MSH-2. Apply the MSH offset rule.
3. A file may hold many messages, with or without `FHS`/`BHS` wrappers.
4. Segments repeat and nest. Attach each `OBX` and `NTE` to the nearest preceding `OBR`; attach each `OBR` to its `ORC`. An `OBX` directly after `PV1` in an ADT message belongs to the patient or visit, not to an order. Use set IDs as hints only: senders restart or omit them.
5. Fields repeat (`~`). For identifiers, choose the repetition by type code and assigning authority; for names prefer type `L`; for phones use the use code.
6. Address components and subcomponents explicitly, and guard every index: trailing empties are routinely omitted.
7. Treat `""` as "delete", empty as "no information".
8. Decode escape sequences after splitting. Expect unescaped delimiters in free text and decide how tolerant to be.
9. Skip unknown and Z-segments without failing; log their IDs, because they are often worth mapping later.
10. Do not trust MSH-12 or MSH-18. Detect encoding problems by looking for the Unicode replacement character or invalid byte sequences.
11. De-duplicate on sending application, sending facility and MSH-10. Expect resends after acknowledgment timeouts and replays after downtime (hours of traffic arriving in a burst with old EVN times).
12. Exclude test traffic: MSH-11 not `P`, plus test patients living in production (surname `ZZTEST` at Kestrel Valley; real sites use `ZZZ`, `TEST`, `XXX` prefixes and dedicated test units or beds). Test patients in production are normal: they are how analysts validate a build.
13. Order events by event time (EVN-6, else EVN-2), not arrival order, and handle cancellations (A11, A12, A13 undo A01/A04, A02, A03) before computing state.
14. Size limits: an `ORU` or `MDM` with an embedded PDF in an `ED` value can be many megabytes on one logical line. Truncation by the log pipeline corrupts the message; strip or hash OBX-5 for `ED` values before indexing.
15. One message can describe several orders or several visits; never assume one `OBR` or one `PV1` per message without checking the structure.

## 14. PHI map and de-identification

| Carries direct identifiers (drop, mask or tokenise) | Usually safe and operationally valuable |
|---|---|
| PID-3, PID-2, PID-4 (identifiers); PID-5, PID-6, PID-9 (names); PID-7 (birth date); PID-11 (address); PID-13, PID-14 (phone, e-mail); PID-18 (account); PID-19 (SSN); PID-20, PID-21 | MSH-3 to MSH-7, MSH-9 to MSH-12 |
| All of NK1, GT1, IN1/IN2 (other people's identities and policy numbers) | EVN-1, EVN-2, EVN-4, EVN-6, EVN-7 |
| PV1-19, PV1-50, PV1-5 (encounter numbers: identifiers under HIPAA) | PV1-2, PV1-3, PV1-4, PV1-6, PV1-10, PV1-11, PV1-14, PV1-18, PV1-36, PV1-41 to PV1-45 |
| MRG-1 to MRG-7 | ORC-1, ORC-5, ORC-9; OBR-4, OBR-7, OBR-14, OBR-22, OBR-24, OBR-25 |
| ORC-2/3, OBR-2/3, accession numbers; SPM-2 | OBX-2, OBX-3, OBX-8, OBX-11, OBX-14 (the value itself is health information about someone once linked) |
| Free text anywhere: NTE-3, OBX-5 of type TX/FT/ED, OBR-13, PV2-3, DG1-4: names and dates hide in prose | SCH-25, AIL-3, AIS-3 and the appointment times |
| Staff identities (EVN-5, PV1-7/8/9/17, ORC-10/12, OBX-16): not patient PHI, but personal data about the workforce | |

Practical strategies and limits. Dropping PID content while keeping a keyed hash (HMAC with a secret key) of the MRN and visit number preserves joins across feeds without exposing the numbers; a plain unsalted hash of an 8-digit MRN is reversible by brute force in seconds. Dates are identifiers under the HIPAA Safe Harbor method (anything more specific than the year), so a truly de-identified set needs date shifting by a per-patient offset, which preserves intervals but destroys hour-of-day and day-of-week patterns unless the shift is in whole weeks and time of day is kept. Locations and timestamps together can re-identify (one patient in `NICU` bed 7 on a given night). Operational analytics inside the hospital normally runs on identified data under minimum-necessary access controls rather than on de-identified data; the choice and the rules are covered in `audit-identity-privacy.md`.

## 15. Pitfalls and realism rules

- **Miscounting MSH.** Message type is MSH-9, control ID MSH-10, processing ID MSH-11, version MSH-12. If a document says "MSH-8 message type", it counted from the array index.
- **Assuming "the MRN is PID-3".** PID-3 is a list. Legacy feeds use PID-2 or PID-4. After a merge the MRN changes.
- **Treating PV1-2 as the level of care.** Patient class is a registration and billing category. An ED boarder already admitted may be class `I` while still physically in `KVED`; an observation patient is class `O` (or local) while lying in an inpatient bed. Combine class, PV1-18 and PV1-3.
- **Treating PV1-3 as physical position.** It is the assigned bed in the bed-management sense. A patient in imaging, the operating room or dialysis still shows the unit bed unless the site uses temporary locations (PV1-11). Physical location needs real-time location data (`devices-nursecall-rtls.md`).
- **Reading A08 as an event.** An A08 says "something changed" with a full snapshot. Diff against the previous state to learn what. A08 volume is high (often half of all ADT, rule of thumb) and most are irrelevant to flow.
- **Trusting user-defined tables to be standard.** Tables 0004, 0007, 0018, 0023, 0069, 0112, 0116 and all Z content are local. Synthetic data that uses only the suggested values looks like a textbook, not a hospital; real feeds mix UB-04 codes, EHR-internal codes and mnemonics.
- **Believing `AA` means processed.** It often means only "received".
- **Ignoring result corrections.** A `C` in OBX-11 replaces a final value; a `W` or `D` retracts it. Analytics that keep the first final value report a number the lab has withdrawn.
- **Counting messages as events.** One clinical event can produce several messages (an admission may emit A01 plus A08s within seconds; a panel result may be resent whole for each added component, statuses `P` then `F`). Count distinct visits or orders in a state, not messages.
- **Free-text numeric results.** `<0.01`, `>500`, `POSITIVE`, `See note`, `TNP` (test not performed) all appear in OBX-5 of tests you expect to be numeric.
- **Realistic synthetic messages** have: minute- or second-precision times that respect the workflow order (EVN-6 no later than EVN-2, EVN-2 no later than MSH-7); empty optional fields rather than every field filled; consistent identifiers across the PID and PV1 of all messages of one visit; unit-appropriate rooms and beds from `reference-hospital.md`; a sprinkling of A08s, cancels and the occasional duplicate.
- **Version labels in examples.** If the example says 2.5.1, do not use segments or fields that arrived later (for example `PRT`, or MSH-22 onward) and do use `CE` rather than `CWE` where 2.5.1 does.

## 16. Sources

Checked on 7 December 2026 against the HL7 Europe "refactored" v2 pages listed below. Those pages show the newest (v2+) edition, so they carry later data types (CWE and DTM where this file shows the v2.5.1 IS, CE and TS), a few renamed fields, and fields appended after v2.5.1; the positions of the fields in this file are the same in both.

- **Confirmed there:** every field number and name in the MSH, EVN, PID, PV1, ORC, OBR and OBX tables (this file keeps the v2.5.1 name where the newest edition renames a field, for example ORC-4, ORC-8, ORC-9, OBR-29 and OBX-8); the listed fields of PV2, SPM, SCH, TXA, FT1, PR1, RXA, RXE and RXD; the values quoted from tables 0004, 0007, 0038, 0065, 0074, 0085, 0116, 0119, 0123, 0203, 0271, 0278, 0322, 0443, 0483 and 0490; and the backward-compatibility notes on EVN-1, PV1-40, PV1-52, ORC-7, OBR-5, OBR-6, OBR-14, OBR-15 and OBR-27.
- **Not confirmed by lookup** (written from working knowledge of v2.5.1; treat as reliable but check before quoting to a standards audience): data-type component orders in section 3; the field positions given for NK1, MRG, PD1, AL1, DG1, GT1, IN1, ROL, NPU, NTE, TQ1, RGS, AIS, AIG, AIL, AIP, RXO, RXG, RXR, MSA, ERR and the batch segments; tables 0001, 0008, 0017, 0052, 0062, 0069, 0078, 0103, 0124, 0125, 0155, 0357, 0430, 0485 and the small tables quoted inside data-type and segment rows; the 2.5.1 suggested values of table 0023; statements about which version added a field or component (MSH-9.3, EVN-7, PID-8, PID-10, OBX-18 and 19, OBX-23 to 25, ORC-31, OBR-50, the truncation character, the OBX-8 rename); MLLP framing and acknowledgment rules; the IHE use of OBR-18 and OBR-19.
- **UB-04 codes** (type of admission, point of origin, patient discharge status) are maintained and licensed by the National Uniform Billing Committee and could not be opened; they are marked unverified where they appear.
- **Rules of thumb**, labelled as such in the text: the share of traffic using default delimiters and the share of ADT volume that is A08.

- HL7 v2 segment pages: [MSH](https://www.hl7.eu/refactored/segMSH.html), [EVN](https://www.hl7.eu/refactored/segEVN.html), [PID](https://www.hl7.eu/refactored/segPID.html), [PV1](https://www.hl7.eu/refactored/segPV1.html), [PV2](https://www.hl7.eu/refactored/segPV2.html), [ORC](https://www.hl7.eu/refactored/segORC.html), [OBR](https://www.hl7.eu/refactored/segOBR.html), [OBX](https://www.hl7.eu/refactored/segOBX.html), [SPM](https://www.hl7.eu/refactored/segSPM.html), [SCH](https://www.hl7.eu/refactored/segSCH.html), [TXA](https://www.hl7.eu/refactored/segTXA.html), [FT1](https://www.hl7.eu/refactored/segFT1.html), [PR1](https://www.hl7.eu/refactored/segPR1.html), [RXA](https://www.hl7.eu/refactored/segRXA.html), [RXE](https://www.hl7.eu/refactored/segRXE.html), [RXD](https://www.hl7.eu/refactored/segRXD.html)
- HL7 v2 table pages: [0004](https://www.hl7.eu/refactored/tab0004.html), [0007](https://www.hl7.eu/refactored/tab0007.html), [0023](https://www.hl7.eu/refactored/tab0023.html), [0038](https://www.hl7.eu/refactored/tab0038.html), [0065](https://www.hl7.eu/refactored/tab0065.html), [0074](https://www.hl7.eu/refactored/tab0074.html), [0085](https://www.hl7.eu/refactored/tab0085.html), [0112](https://www.hl7.eu/refactored/tab0112.html), [0116](https://www.hl7.eu/refactored/tab0116.html), [0119](https://www.hl7.eu/refactored/tab0119.html), [0123](https://www.hl7.eu/refactored/tab0123.html), [0203](https://www.hl7.eu/refactored/tab0203.html), [0271](https://www.hl7.eu/refactored/tab0271.html), [0278](https://www.hl7.eu/refactored/tab0278.html), [0322](https://www.hl7.eu/refactored/tab0322.html), [0443](https://www.hl7.eu/refactored/tab0443.html), [0483](https://www.hl7.eu/refactored/tab0483.html), [0490](https://www.hl7.eu/refactored/tab0490.html) (0023 and 0112 list no values in this edition; 0112 points US senders to UB-04)
