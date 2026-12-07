# Health IT landscape: systems, ownership, freshness and the interface engine

> **When to read this:** when you need to know which system in a hospital owns a fact (where a patient is, whether a bed is clean, whether a drug was given), who in the hospital runs that system, how fresh its data is, and how the data gets out. Also for EHR vendor vocabulary, how the interface engine works and fails (channels, queues, acknowledgements, retries, logs), clinical workstation patterns, downtime, and where each kind of log physically lives.

## Contents
1. The 60-second mental model
2. Who owns which fact, and how fresh it is (the key table)
3. The system map: the EHR and the departmental systems around it
4. Inside the EHR: modules, environments and reporting tiers
5. Integration topology and patterns
6. The interface engine: how it works
7. The interface engine: logs, a backed-up queue, and failure modes
8. Clinical workstations and infrastructure patterns
9. Downtime in the data
10. Where each kind of log lives
11. Getting the data: who to ask and how long it takes
12. Data sources and logs
13. Metrics and benchmarks
14. Pitfalls and realism rules
15. Use-case seeds
16. Sources

## 1. The 60-second mental model

A hospital runs several hundred applications, but almost every clinical fact is born in one of three places: the electronic health record (EHR), a departmental system (lab, imaging, pharmacy cabinets, monitors, operating room, nurse call), or a device. Those systems talk through one hub, the **interface engine**, mostly in HL7 v2 messages, so the engine sees nearly every patient movement, order and result. Everything else (warehouses, dashboards, billing, quality reports) is a copy, and copies lag.

Four rules carry most of the weight:

1. **Every fact has an owner system, and the owner wins.** The lab system owns the lab result; the EHR holds a copy. The cabinet server owns "the drug left the drawer"; the EHR's medication administration record owns "the drug went into the patient". When two systems disagree, ask which one is the system of record for that fact.
2. **Freshness falls by tiers.** Device and badge events arrive in seconds; HL7 feeds in seconds to minutes; the EHR's own operational reports run against the live database; the relational reporting database and the warehouse are loaded **nightly**; billing, coding and survey data trail by days to months. A "real-time" dashboard built on the nightly warehouse is yesterday's hospital.
3. **The floor documents late.** The clock in the data is when someone clicked, not when it happened. Nurses chart vitals at the end of a round, transfers are completed in the system after the patient has arrived, and the circulating nurse corrects the "in room" time after the case. Fresh feeds still carry stale or back-dated events.
4. **Silence is a signal.** A stopped interface does not raise an error in the receiving system; results simply stop appearing. Watching for missing traffic is often more valuable than watching for errors.

KVMC (see `reference-hospital.md`) runs one enterprise EHR for all of Kestrel Valley Health, an engine cluster called `KVIE` with about 410 production interfaces, about 3.2 million HL7 v2 messages a day system-wide, badge-tap sign-in on shared workstations, and an EHR client delivered through virtual desktops.

## 2. Who owns which fact, and how fresh it is

This is the table to consult before designing any dashboard, detection or workshop scenario. "Owner team" is the team that runs the system, not the clinical department that uses it. Freshness is typical; it varies by site and build.

| Fact on the floor | System of record | Owner team (typical) | How it travels | Freshness in the feed | What makes it stale or wrong |
|---|---|---|---|---|---|
| Who the patient is (MRN, name, date of birth) | EHR registration, enterprise master patient index (EMPI) | Patient access; health information management (HIM) data integrity for merges | ADT A04/A01/A08 to every subscriber | Seconds | Merges (A40) and corrections rewrite history; temporary "trauma" or "Doe" identities later merged |
| Patient is in the ED waiting room | EHR ED tracking board | ED application analysts; ED leadership owns workflow | ADT A04 at quick registration; tracking events rarely leave the EHR | Seconds for arrival; rooming varies | Rooming sent as A02 at some sites, as A08 with changed PV1-3 at others; quick-registration patients with placeholder data |
| Patient's bed or unit | EHR ADT / bed management module | Patient access and the patient placement (bed management) center | ADT A01, A02, A03, A06/A07, A08 | Seconds after the click | Transfers clicked 10 to 60 minutes after the physical move (rule of thumb); "pending" assignments not sent at all |
| Bed is dirty, being cleaned, clean | Bed board in the EHR or a separate patient-flow system; environmental services (EVS) app | EVS and patient-flow team | Usually not in ADT (A20 exists but is seldom sent); vendor API or system-to-system feed | Seconds to minutes when used | Housekeepers mark "clean" in batches; status forgotten on rooms used for overflow |
| An order was placed | EHR order entry (CPOE) | EHR physician and orders analysts | ORM/OML to lab, imaging, dietary, respiratory and others | Seconds | Orders released later (signed and held, future orders, pre-op orders released at check-in) |
| Specimen collected and received | Laboratory information system (LIS), or the EHR's lab module | Lab information systems team (often reports to the lab, not IT) | Collection and receipt status in ORM/OML/ORU updates | Seconds to minutes | Collection times typed in after the fact; specimens collected on paper labels during downtime |
| Lab result value | LIS (system of record), copy in EHR | Lab IS team | ORU^R01 to EHR, and onward copies | Seconds to a few minutes after technologist verification | Corrected results (status C), cancelled tests, add-ons; autoverification rules change timing |
| Imaging exam scheduled, begun, completed | Radiology information system (RIS) or EHR radiology module | Radiology IS / PACS administrators | ORM in, status updates, modality worklist | Seconds to minutes | Technologist "ends exam" late; exams completed on the scanner but not in RIS |
| Images exist | PACS / vendor neutral archive (VNA) | PACS administrators (radiology or IT) | DICOM from the modality; not HL7 | Seconds to minutes | Images sent to the wrong accession, held in a "broken studies" queue awaiting reconciliation |
| Radiology report final | RIS or reporting/dictation system | Radiology IS | ORU (report text) to EHR | Minutes after the radiologist signs | Preliminary versus final versus addended; resident reads awaiting attending sign-off |
| Drug removed from a dispensing cabinet | Automated dispensing cabinet (ADC) server | Pharmacy informatics | Cabinet transactions to pharmacy and EHR (often HL7 out for charges); vendor reports | Seconds at the cabinet; reports often hourly or nightly | Overrides, returns and wastes recorded as separate transactions; cabinet offline mode queues and syncs later |
| Drug given to the patient | EHR medication administration record (MAR) with barcode scanning (BCMA) | EHR pharmacy and nursing analysts | Rarely sent out; read from EHR reporting | Real time in the EHR; next day in the reporting database | Late or back-timed documentation; scan overrides; administrations documented on paper in downtime |
| Infusion pump running a programmed rate | Pump server (vendor) | Clinical engineering and pharmacy (drug library) | Vendor server; auto-programming and documentation via interoperability where deployed | Seconds to minutes | Pumps off Wi-Fi sync later; pumps not associated to a patient |
| Vital signs | Physiologic monitor and central station; validated copy in EHR flowsheet | Clinical engineering owns monitors; EHR analysts own flowsheets; device-integration team owns the middleware | Device-integration middleware to EHR (ORU) | Raw: seconds; in the chart: when the nurse validates, often 15 to 60 minutes (rule of thumb) | Only validated values reach the chart; unvalidated artefacts excluded; manual vitals typed in later |
| Alarm fired and who was notified | Monitoring system plus alarm/secondary-notification middleware | Clinical engineering, nursing informatics | Middleware logs; ORU^R40 alerts where integrated | Seconds | Rarely stored in the EHR; middleware log retention can be short |
| Nurse call button pressed, answered | Nurse call system | Facilities or clinical engineering (varies) | Vendor database and logs; sometimes HL7 ADT in for patient names | Seconds | Reset at the console versus in the room; staff presence buttons forgotten |
| Where equipment or staff are | Real-time location system (RTLS) | Clinical engineering, facilities or IT | Vendor API/stream | Seconds | Tags with dead batteries; room-level versus bay-level accuracy |
| Surgical case times (in room, incision, out of room) | EHR surgery module or a standalone OR system | Periop analysts; OR business office | Internal events; sometimes SIU/ADT out | Minutes; corrected after the case | Circulators document times retroactively; cases rescheduled create new records |
| Who is on shift and assigned to whom | Workforce/scheduling system; treatment-team assignments in the EHR | Nursing administration, HR systems | Scheduling exports, time-clock punches | Schedule: published weeks ahead; punches: near real time; payroll: a pay period later | Swaps and agency staff missing from the schedule; assignments not updated in the EHR |
| Who opened which patient's chart | EHR audit trail | Privacy office (consumer); EHR technical team (owner) | Extract from the EHR, rarely a stream | In the EHR: seconds; extract to a privacy tool: often daily | Huge volume; vendor-specific action codes (see `audit-identity-privacy.md`) |
| Who signed in to which workstation | Single sign-on (SSO) server, Active Directory, virtual-desktop broker | IT identity and end-user computing teams | Syslog, Windows event logs, vendor databases | Seconds | Generic operating-system logins hide the person; badge-tap reconnects look like new sessions |
| Charge for a service | EHR billing/charge router | Revenue cycle applications team | DFT^P03 from ancillaries; internal charges | Charges post within a day; reconciled before billing | Late charges; charge holds; ancillaries batching charges |
| Final diagnosis and procedure codes | HIM coding | HIM | Abstract after discharge; claims (837) | Days to weeks after discharge | "Discharged not final billed" backlog; codes differ from working diagnoses in the chart |
| Payment received | Billing system; payer remittance (835) | Revenue cycle | X12 835 from the clearinghouse | Weeks after the claim | Denials, appeals, takebacks (see `fhir-dicom-x12.md`) |
| Patient experience | Survey vendor | Patient experience office | Vendor portal and exports | Weeks to months | Small samples per unit; mail and phone surveys lag |
| Quality measures | Quality reporting from the warehouse | Quality department, analytics | Warehouse extracts, registries | Monthly; public reporting trails by one to two years | Abstraction differences; measure definitions change by year |

Three consequences for anyone building on this table:

- **"Is the waiting room busy?"** needs the EHR tracking board or ADT (seconds), not the warehouse (tomorrow). The full answer is in `ed-patient-flow.md`.
- **Medication questions need three systems**: the order (EHR), the removal (cabinet server), the administration (MAR). Diversion analytics depend on joining them; see `periop-ancillary-services.md`.
- **Device data reaches the chart only through a nurse's validation**, so "time of measurement" and "time charted" differ, and the raw stream stays in the monitoring system. See `devices-nursecall-rtls.md`.

### One patient through the systems

Dana Halvorsen (MRN `40718265`, visit `3104458821`, account `70023318845`) arrives at the KVMC ED at 14:31 on 6 December 2026. The table shows where each step lands and when an analyst could first see it. Times after arrival are illustrative.

| Clock | What happens on the floor | System that records it | What leaves it | First visible in the engine | First visible in the nightly reporting database |
|---|---|---|---|---|---|
| 14:31 | Quick registration at the front desk, wristband printed | EHR registration; label printer | ADT^A04 with PV1-3 `KVED^WR^^KVMC`; print job | Seconds | Next morning |
| 14:38 | Triage in `TR2`, ESI assigned | EHR ED module | Usually nothing outbound; some sites send A08 | Often never | Next morning |
| 14:55 | Roomed in `ED14` | EHR tracking board | A02 or A08 with PV1-3 `KVED^ED14^A^KVMC` (site variant) | Seconds after the click | Next morning |
| 15:02 | Lab and CT ordered | EHR order entry | ORM/OML to LIS and RIS | Seconds | Next morning |
| 15:09 | Blood drawn, labels printed at the bedside | EHR or LIS collection; label printer | Collection status update | Seconds to minutes | Next morning |
| 15:31 | CT scan performed on `CT1` | Modality, PACS, RIS | DICOM to PACS (not via the HL7 engine); RIS status | Seconds (RIS status) | Next morning |
| 15:48 | Lab results verified | LIS | ORU^R01 to EHR | Seconds | Next morning |
| 16:20 | Radiologist signs CT report | RIS/dictation | ORU with report text | Seconds | Next morning |
| 17:05 | Admit decision, bed requested on 4W | EHR orders and bed management | Bed request rarely leaves the EHR; class change may or may not fire | Depends on build | Next morning |
| 18:40 | Bed `4117-A` assigned, cleaned at 18:52 | Bed board, EVS app | Assignment internal; cleaning status internal | Usually not | Next morning |
| 19:15 | Patient arrives on 4W | EHR ADT (clicked at 19:32) | A06 or a new A01 (site variant), carrying or followed by an A02, with PV1-3 `4W^4117^A^KVMC` | At the click, 17 minutes late | Next morning |
| 19:40 | First dose pulled from `ADC-4W-01`, scanned and given | Cabinet server; EHR MAR | Cabinet transaction; MAR internal | Cabinet charge message in seconds | Next morning |
| Days later | Discharge, coding, claim | EHR, HIM, billing | A03; 837 claim | A03 in seconds; claim days later | Claim and codes days to weeks |

The pattern to remember: the engine sees movements, orders and results within seconds, but not triage detail, bed requests, cleaning or medication administration; those live inside the EHR and appear for analysts only in live EHR reports or the next day's reporting database.

## 3. The system map: the EHR and the departmental systems around it

Products below are examples commonly found in US hospitals in 2026; ownership of vendors changes often, so check a name before saying it to a customer. "Get data via" is the usual route, not the only one.

| System class | Purpose | Example products | Owner team (typical) | Get data via | Typical freshness |
|---|---|---|---|---|---|
| EHR | Registration, orders, documentation, MAR, billing in integrated suites | Epic; Oracle Health Millennium; MEDITECH Expanse; Altera Sunrise/Paragon; TruBridge | EHR applications team (dozens to hundreds of analysts) | HL7 out via engine; vendor APIs/FHIR; reporting database | Live inside; nightly in reporting |
| EMPI | Matches identities across systems | EHR-native; standalone EMPIs in multi-EHR systems | HIM data integrity | HL7 (A40 merges, A08 updates); duplicate work queues | Seconds |
| Interface engine | Routes and transforms messages | Rhapsody (incl. Corepoint), InterSystems HealthShare Health Connect, Infor Cloverleaf, NextGen Mirth Connect, Epic Bridges (EHR-side) | Integration team | Engine logs, message store, statistics, syslog | Seconds |
| Laboratory (LIS) | Specimens, instruments, results | Epic Beaker; Oracle Health PathNet; Clinisys (incl. former Sunquest); SCC Soft Computer | Lab IS | HL7 ORU; LIS reports | Seconds to minutes |
| Lab middleware | Between analyzers and LIS; autoverification | Instrument vendor and independent middleware | Lab IS | Middleware logs | Seconds |
| Blood bank | Units, crossmatch, transfusion | Specialized blood bank systems (often separate even in integrated EHRs) | Lab IS / transfusion service | HL7; vendor reports | Seconds to minutes |
| Anatomic pathology | Surgical pathology and cytology cases | LIS module or separate AP system | Lab IS | HL7 ORU (report text) | Hours to days (case turnaround) |
| Radiology (RIS) | Scheduling, exam tracking | Epic Radiant; Oracle Health RadNet; standalone RIS | Radiology IS | HL7 ORM/ORU; DICOM worklist | Seconds to minutes |
| PACS / VNA | Image storage and viewing | Sectra, Fujifilm Synapse, GE HealthCare, Philips, Visage, Intelerad, Merative (former IBM Merge) | PACS admins | DICOM; PACS audit logs | Seconds to minutes |
| Dictation / reporting | Radiology and clinical dictation; ambient documentation | Microsoft (Nuance) PowerScribe and Dragon; ambient scribes such as Abridge, Microsoft Dragon Copilot | Radiology IS; clinical applications | HL7 ORU or EHR integration | Minutes |
| Cardiology | ECG management, cath and echo reporting | GE HealthCare MUSE (ECG); Philips; Epic Cupid; Merative | Cardiology IS | HL7, DICOM, vendor reports | Minutes |
| Pharmacy | Verification, dispensing, inventory | EHR pharmacy module (Epic Willow, Oracle Health PharmNet) | Pharmacy informatics | HL7 RDE/RDS; EHR reporting | Seconds |
| Automated dispensing cabinets | Secured drawers on units | BD Pyxis, Omnicell | Pharmacy informatics | Vendor server reports and exports; HL7 to EHR and billing | Seconds at cabinet; reports often scheduled |
| Infusion pump server | Drug libraries, pump events, auto-programming | BD Alaris, Baxter, ICU Medical, B. Braun | Clinical engineering + pharmacy | Vendor server; interoperability feeds | Seconds to minutes |
| Physiologic monitoring | Bedside monitors, central stations, telemetry | Philips, GE HealthCare, Masimo, Mindray, Nihon Kohden, Dräger | Clinical engineering | Vendor gateway; HL7 ORU out | Seconds |
| Device-integration middleware | Monitor and device data to EHR flowsheets | Philips Capsule; vendor gateways | Device integration (IT or clinical engineering) | HL7 ORU; middleware logs | Seconds to minutes |
| Alarm / secondary notification | Routes alarms to phones and badges | Ascom, Spok, Stryker Vocera Engage | Clinical engineering, nursing informatics | Middleware logs, reports | Seconds |
| Clinical communication | Badges, handsets, secure messaging | Stryker Vocera; Epic Secure Chat; TigerConnect; Spok; Microsoft Teams in some sites | Telecom / end-user computing | Vendor logs, message archives | Seconds |
| Nurse call | Patient call buttons, staff presence | Baxter (former Hillrom line), Rauland, Ascom | Facilities or clinical engineering | Vendor database; integration to communication | Seconds |
| RTLS | Location of equipment, staff, patients | CenTrak, Midmark and others | Clinical engineering / facilities | Vendor API | Seconds |
| Bed management and patient flow | Bed board, transfer center, EVS and transport tasks | Epic Grand Central/Capacity Management; TeleTracking; EHR-native tools in other EHRs | Patient placement center; EVS | ADT plus vendor feeds | Seconds to minutes |
| Capacity command center | Hospital-wide capacity tiles and predictions | GE HealthCare Command Center; TeleTracking; EHR-native | Operations / command center | Vendor tiles, APIs | Minutes |
| Scheduling | Clinic, procedure and OR scheduling | EHR scheduling (Epic Cadence) | Access center / EHR analysts | HL7 SIU | Seconds |
| Patient portal | Messaging, results, appointments | Epic MyChart; Oracle Health portals | EHR/portal team | Portal audit; EHR reporting | Seconds |
| Telehealth | Video visits, virtual nursing | EHR-integrated video; Teladoc, Caregility and others | Virtual care team | Vendor logs | Seconds |
| Contact center | Scheduling and nurse advice lines | Genesys, Avaya, others | Telecom / access center | Telephony reports | Minutes |
| Identity and SSO | Badge-tap sign-in, fast user switching | Imprivata Enterprise Access Management (long called OneSign); Microsoft Entra ID / Active Directory | Identity team | Appliance logs, syslog, Windows events | Seconds |
| Virtual desktops | Deliver the EHR client | Citrix; Omnissa Horizon (formerly VMware Horizon) | End-user computing | Broker logs and monitoring databases | Seconds to minutes |
| Printing | Wristbands, specimen labels, medication labels, forms | Zebra label printers; EHR print services; print management | End-user computing | Print server logs; EHR print service logs | Seconds |
| Document management | Scanned documents, outside records | EHR media modules; enterprise content management (Hyland OnBase is common) | HIM | Vendor audit | Minutes to hours |
| Fax | Referrals, orders, records in and out | Fax servers and cloud fax | Telecom / HIM | Fax server logs | Minutes |
| Paging | Code teams, on-call | Spok and others | Telecom / operator services | Paging logs | Seconds |
| ERP and supply chain | Purchasing, inventory, finance | Workday, Oracle, Infor | Finance IT | Database extracts | Daily |
| Workforce management | Scheduling, time and attendance | UKG; symplr; others | HR / nursing administration | Exports, APIs | Punches near real time; schedules weekly |
| Clinical engineering asset management (CMMS) | Device inventory, maintenance | Several CMMS vendors | Clinical engineering | Database extracts | Daily |
| Medical-device security | Passive discovery and risk of devices | Claroty (Medigate), Armis (part of ServiceNow since 2026), Asimily, Ordr | Security / clinical engineering | APIs, syslog | Minutes |
| Infection surveillance | Surveillance and outbreak detection | Epic Bugsy; standalone surveillance tools | Infection prevention | HL7 lab/ADT in; reports | Minutes to daily |
| Perinatal, anesthesia, oncology, dialysis | Specialty documentation and device capture | EHR modules (Epic Stork, Anesthesia, Beacon) or specialty systems | Specialty application teams | HL7; vendor reports | Seconds to minutes |
| Dietary | Diet orders, tray tickets | Specialty food-service systems | Food and nutrition services | HL7 ADT and diet orders in | Seconds |
| Safety-event reporting | Incident reports | RLDatix and others | Quality / risk management | Vendor exports | Days |
| Credentialing | Medical staff privileges | Symplr and others | Medical staff office | Exports | Weeks |
| Patient experience | HCAHPS and other surveys | Press Ganey and others | Patient experience | Vendor portal | Weeks to months |
| Analytics platforms | Warehouses and BI | EHR warehouses (Epic Caboodle), cloud warehouses | Analytics / data team | SQL | Nightly |
| Health information exchange | Record sharing across organizations | Epic Care Everywhere; Carequality and CommonWell frameworks; TEFCA via QHINs; regional HIEs | Interoperability team | Query logs, transaction logs | Seconds per query |
| Public-health reporting | Immunizations, labs, syndromic surveillance, case reports | State registries; CDC syndromic surveillance; eCR | Interoperability team | HL7 VXU, ORU, ADT outbound | Near real time to daily batches |
| EMS records | Pre-hospital care reports | ePCR vendors | ED and EMS liaison | Fax/PDF or HIE; sometimes HL7 | Minutes to hours after handoff |
| Building systems | HVAC, access control, infant protection, refrigerator temperature, pneumatic tubes | Building management and security vendors | Facilities, security | BACnet/vendor logs, syslog | Seconds |

Building and device systems are detailed in `devices-nursecall-rtls.md`; audit logs in `audit-identity-privacy.md`.

## 4. Inside the EHR: modules, environments and reporting tiers

### Epic-style vocabulary (publicly documented names)

Market position: KLAS's *US Acute Care EHR Market Share 2026* report (published 14 May 2026, covering 2025 purchase decisions) has Epic adding 77 hospitals in 2025 and Oracle Health losing 56, its third straight year of the largest net loss. The share percentages as reported by trade press (second-hand: the KLAS report is paywalled and the press pages were not opened) are Epic 43.7% of US acute care hospitals and 56.9% of beds; Oracle Health 21.9% and 20.4%; MEDITECH 14.7% and 12.5%; TruBridge 7.6% of hospitals; Altera 2.9%. KLAS credits a hospital to the vendor it has contracted with, so these shares run ahead of what is live today: a hospital that has signed with Epic may still be on its old system for a year or two. Epic is the largest by both measures; its bed share runs ahead of its hospital share because large systems and academic centers favour it. Its database, **Chronicles**, runs on InterSystems technology. Clinicians use the **Hyperdrive** client (web-based, replacing the older Hyperspace client), often delivered through Citrix or Omnissa virtual desktops. Using module names correctly signals insider fluency.

| Function | Epic module name |
|---|---|
| Emergency department | ASAP |
| Registration | Prelude |
| ADT, bed management, transfer center | Grand Central (with Capacity Management tools) |
| Scheduling | Cadence |
| Surgery and procedural areas | OpTime (with Anesthesia) |
| Inpatient pharmacy | Willow |
| Laboratory | Beaker |
| Radiology | Radiant |
| Cardiology | Cupid |
| Obstetrics | Stork |
| Oncology | Beacon |
| Hospital and professional billing | Resolute |
| Managed care | Tapestry |
| Infection control | Bugsy |
| Population health | Healthy Planet |
| Patient portal | MyChart |
| Mobile apps for clinicians | Haiku (phone), Canto (tablet), Rover (nursing and handheld scanning) |
| Interoperability between organizations | Care Everywhere |
| Portal for community providers | EpicCare Link |
| Interfaces | Bridges |
| Web services | Interconnect |
| Downtime read-only access | Business Continuity Access (BCA) |
| Performance monitoring | System Pulse |

Epic identifiers you will see: the MRN, the **contact serial number (CSN)** for each encounter, and the **hospital account (HAR)** for billing. At KVMC these map to the 8-digit MRN, the 10-digit visit number in PV1-19, and the 11-digit account number in PID-18.

**Environments.** Sites run production plus several non-production copies. Common local names include PRD (production), TST (testing), POC (build and proof of concept), REL (release), SUP (support, refreshed from production for troubleshooting) and PLY (playground for training); naming varies by site. A **reporting shadow** (a read-only copy of production) takes report load off production, and a shadow read-only environment is used during downtime.

**Reporting tiers and why latency matters:**

| Tier | Epic name | Data as of | Use for |
|---|---|---|---|
| Live operational database | Chronicles, queried through Reporting Workbench and Radar dashboards | Seconds | Tracking boards, work lists, "right now" dashboards |
| Relational reporting database | Clarity (nightly extract into SQL Server or Oracle) | End of the previous day | Operational reports, most analyst SQL |
| Dimensional warehouse | Caboodle (loaded from Clarity and other sources) | End of the previous day or later | Trends, enterprise analytics |
| Self-service exploration | SlicerDicer (on Caboodle data) | Same as Caboodle | Ad hoc counts by clinicians and leaders |

Cogito is Epic's umbrella name for its analytics tools. Radar dashboards mix sources: a component can show live Reporting Workbench results or a metric computed overnight from Clarity, so check each tile's source before calling it real time. The practical rule: if a use case needs minutes, it must use the live database, an HL7 or FHIR feed, or an engine tap; Clarity and Caboodle will not do.

**Hosting.** Self-hosted in the customer's data center, hosted by Epic, or hosted on a public cloud. Smaller hospitals often run on a larger system's instance under **Community Connect**, which means the larger system's IT team owns their EHR. Developer material lives at open.epic.com and fhir.epic.com. Epic ships quarterly releases, typically in February, May, August and November, and sites refer to them by month and year ("the May 2026 version"). Sites install them on their own schedule: some quarterly, many twice a year by combining two releases, often one or two releases behind. Each upgrade brings a planned downtime window and a burst of post-upgrade interface and workflow issues.

### Oracle Health-style vocabulary (formerly Cerner)

The platform is **Millennium**, on an Oracle database, usually remote-hosted by Oracle Health and moving onto Oracle Cloud Infrastructure. Each client has **domains**: production plus certification (CERT) and build (BUILD) domains; domain naming varies.

| Function | Oracle Health solution name |
|---|---|
| Clinician chart | PowerChart |
| Emergency department | FirstNet |
| Surgery | SurgiNet |
| Radiology | RadNet |
| Laboratory | PathNet |
| Pharmacy | PharmNet |
| Device connectivity | CareAware family |
| Population health and data platform | Oracle Health Data Intelligence (formerly HealtheIntent) |
| Audit | P2Sentinel |
| Query language | Cerner Command Language (CCL) |

Identifiers: the person (with MRN), the encounter, and the **financial number (FIN)**, which is the billing account for an encounter. Interfaces run through Millennium's own interface layer (the Open Engine and foreign system interfaces, FSI), usually behind the site's enterprise engine. Federal deployments: the US Department of Defense (MHS GENESIS) and the Department of Veterans Affairs, which calls the same system the Federal EHR. VA resumed deployments in 2026 with 13 medical centers scheduled for the year, starting with Michigan sites in April and including Cleveland and Anchorage, and has 26 scheduled for 2027. Oracle's next-generation EHR, built on Oracle Cloud Infrastructure, received ONC certification on 18 November 2025 while available only to ambulatory providers; Oracle planned acute care functionality for 2026, and whether any hospital is live on it for inpatient care as of December 2026 is (unverified). Do not assume a Millennium hospital is on the new platform.

### MEDITECH and others

- **MEDITECH**: generations MAGIC, Client/Server, 6.x and the current **Expanse**. Common in community and critical access hospitals. Reporting usually comes from the **Data Repository**, a SQL Server copy of the operational data.
- **Altera Digital Health** (formerly Allscripts hospital business): Sunrise and Paragon.
- **TruBridge** (formerly CPSI): small and rural hospitals.
- **athenahealth, eClinicalWorks, NextGen**: mostly ambulatory practices, often connected to a hospital EHR through interfaces or HIE.
- **Behavioral health and post-acute** systems (for example Netsmart, PointClickCare, WellSky) sit outside the hospital EHR and exchange data through HIE, fax and interfaces.
- Outside the US the map changes: national systems, different vendors and record-sharing rules. Default to US unless asked.

## 5. Integration topology and patterns

### Hub and spoke

Every ancillary system connects to the engine, and the engine connects to the EHR. Point-to-point links survive (an ADC vendor talking directly to the EHR, a lab middleware talking to analyzers), but the engine carries most traffic because it gives one place to transform, monitor, archive and replay.

```
                 +-------- LIS (orders in, results out)
                 +-------- RIS / PACS (orders in, reports out)
EHR <--> KVIE ---+-------- Pharmacy cabinets (ADT and orders in, transactions out)
 (ADT, orders,   +-------- Dietary, nurse call, bed board, RTLS (ADT in)
  results,       +-------- Device middleware (vitals in)
  charges)       +-------- Billing / clearinghouse (charges, claims)
                 +-------- Public health (immunizations, labs, syndromic)
                 +-------- HIE, reference labs, affiliated practices (VPN, SFTP)
```

### Canonical flows

| Flow | Direction | Typical messages | Clinical dependency |
|---|---|---|---|
| ADT fan-out | EHR to 30 to 80 subscribers | A01, A02, A03, A04, A08, A11, A13, A40 | Every downstream system needs to know the patient exists and where they are |
| Orders out | EHR to departmental systems | ORM^O01 / OML^O21, RDE for pharmacy | Lab labels, imaging worklists, dietary tickets |
| Results back | Departmental systems to EHR | ORU^R01 | Clinicians see results in the chart |
| Charges | Ancillaries to billing | DFT^P03 | Revenue |
| Scheduling | EHR to ancillaries | SIU^S12 and others | Procedure areas, interpreters |
| Documents | Transcription and outside systems to EHR | MDM^T02, ORU with text | Reports and notes |
| Device data | Middleware to EHR | ORU^R01 (and R40 alerts where used) | Flowsheet vitals |
| Public health | EHR to registries and agencies | VXU^V04, ORU (lab reporting), ADT (syndromic surveillance), eICR via FHIR/CDA | Legal reporting duties |
| APIs | Apps and partners to EHR | FHIR R4 over HTTPS | Patient apps, partner apps, payer exchange |
| Files | Batch | Flat files over SFTP, CSV extracts | Payroll, rosters, reference lab billing, claims |

Message structure and trigger events are in `hl7v2-reference.md` and `hl7v2-workflows.md`; FHIR and X12 in `fhir-dicom-x12.md`.

### Patterns that matter to a log reader

- **One event, many copies.** A single A08 can produce 40 outbound copies. Count events at the engine's inbound connection from the EHR, not across outbound channels, or volume is overstated many times over.
- **Filtering per destination.** Dietary gets inpatients only; the ED tracking feed gets ED patients only. A destination's volume therefore reflects its filter, not hospital activity.
- **Transformation.** Locations, codes and identifiers are rewritten per receiver (local lab codes to receiver's codes, location codes to the nurse call's room numbers). Mapping tables are a common failure point.
- **Identity keys.** MRN with an assigning authority links systems inside the organization; visit and account numbers link episodes; accession numbers link orders, specimens, images and reports; device serial numbers and badge IDs link to people only through association tables.
- **Persistent oddities.** Flat files and SFTP drops for batch work; site-to-site VPN tunnels to reference labs, vendors and HIEs; MLLP over plain TCP inside the network, usually unencrypted.
- **Time.** Each system stamps its own clock. HL7 carries event time (EVN-6, then EVN-2) separately from send time (MSH-7). Systems that do not synchronize to the network time source drift by seconds to minutes; devices are the worst offenders.

## 6. The interface engine: how it works

### What it does

An engine receives a message on a connection (usually a TCP port speaking MLLP, the Minimal Lower Layer Protocol, which wraps each message in a start byte `0x0B` and the end bytes `0x1C 0x0D`), parses it, filters it, transforms it, routes it to one or more destinations, queues it, delivers it, waits for an acknowledgement, retries on failure, archives a copy, and alerts. Integration teams typically give each inbound interface its own listening port and name it by source, destination and message type, for example `EHR_ADT_OUT_ADC` or `LIS_ORU_IN`. KVH runs about 410 production interfaces; large health systems run several hundred to a few thousand (rule of thumb). Test engines mirror production with test feeds, and an integration analyst is on call 24x7 in most hospitals of KVMC's size.

### The vocabulary in each product

| Concept | Mirth Connect (NextGen) | Rhapsody | Infor Cloverleaf | InterSystems Health Connect / IRIS for Health |
|---|---|---|---|---|
| One interface | Channel | Route (with communication points) | Thread (in a process, in a site) | Business service, process, operation inside a production |
| Inbound endpoint | Source connector | Input communication point | Inbound thread | Business service |
| Outbound endpoint | Destination connector | Output communication point | Outbound thread | Business operation |
| Logic | Filters and transformers (JavaScript) | Filters, mappers, JavaScript | Xlate (translation), Tcl procs (TPS) | Business process, data transformation (DTL) |
| Message history | Message browser with statuses | Message tracking | SMAT saved-message files; recovery and error databases | Message viewer; event log |
| Stuck message | ERROR or QUEUED status | Error queue (messages reviewed and reprocessed from it) | Error database (dumped with `hcidbdump -e`); messages waiting in the recovery database | Suspended messages; queue count |
| Monitoring | Dashboard statistics: Received, Filtered, Queued, Sent, Errored | Management console, notifications | NetMonitor and Global Monitor, alerts (for example on error-database growth) | Production monitor, alerts |

Epic sites still run an engine; Epic's interface module (Bridges) handles the EHR side, with its own interface error queues worked by Bridges analysts. Other engines include Iguana (iNTERFACEWARE) and Qvera; cloud platforms offer HL7 and FHIR ingestion services.

Vendor notes as of late 2026: the Rhapsody and Corepoint engines belong to one company, called Lyniate until it renamed itself Rhapsody in April 2023; the Corepoint Integration Engine kept its name, so "Rhapsody" can mean the company or its original engine. NextGen announced in March 2025 that Mirth Connect is commercial-only from version 4.6; 4.5.2 was the last open-source release, and community forks of it appeared, notably Open Integration Engine and BridgeLink. The screen and queue names in the vocabulary table are from working knowledge and shift between versions; check the site's version before quoting one to its integration team. Sites still running open-source 4.x are common and are a patching concern (see `cybersecurity-downtime.md` for the Mirth vulnerabilities).

### Acknowledgements, queues and retries

Each HL7 v2 message carries a control ID (MSH-10). The receiver answers with an ACK whose MSA-1 is **AA** (application accept), **AE** (application error) or **AR** (application reject), and whose MSA-2 echoes the original control ID. The engine decides what to do based on the code:

| Outcome | Typical engine behaviour | Risk |
|---|---|---|
| AA within timeout | Mark sent, move to next message | None |
| AE | Configurable: retry, move to error queue, or treat as sent and alert | Data silently not filed if treated as sent |
| AR | Usually error queue, alert | Same message will reject again if retried unchanged |
| No ACK before timeout (often 30 to 60 s, rule of thumb) | Resend the same message, then retry on an interval | Receiver may have filed it already: **duplicates** |
| Connection refused or dropped | Reconnect and retry on an interval, message stays at the head of the queue | Queue builds behind it |

Most clinical interfaces deliver **in order** (first in, first out), because an A03 discharge must not overtake the A01 admit. The price is that one message that keeps failing blocks everything behind it: the **poison message**. Analysts fix it, skip it, or move it to an error queue, and then the backlog drains.

A synthetic application error acknowledgement from the lab to the engine (MSH-9 `ACK^A01^ACK`, MSA-1 `AE`, MSA-2 the engine's original control ID, ERR-2 locating the bad field PV1-3, ERR-3 HL7 table 0357 code `103` "Table value not found", ERR-4 severity `E`):

```
MSH|^~\&|LIS|KVMC|KVIE|KVH|20261206143512-0600||ACK^A01^ACK|LIS0077120931|P|2.5.1
MSA|AE|KVIE0000918274
ERR||PV1^1^3|103^Table value not found^HL70357|E
```

In that message, MSH-3 is `LIS`, MSH-4 `KVMC`, MSH-5 `KVIE`, MSH-6 `KVH`, MSH-7 the send time, MSH-8 empty, MSH-9 `ACK^A01^ACK`, MSH-10 `LIS0077120931`, MSH-11 `P`, MSH-12 `2.5.1`. In `ERR`, the first field (ERR-1, the pre-2.5 error code and location) is left empty, so `PV1^1^3` (segment, segment sequence, field position) is ERR-2. The full acknowledgement rules (original versus enhanced mode, accept-level CA/CE/CR codes) are in `hl7v2-reference.md`.

## 7. The interface engine: logs, a backed-up queue, and failure modes

### What the engine records

| Record | Where it lives | What is in it | PHI? |
|---|---|---|---|
| Server/process log | Engine host filesystem or engine database | Connection opens and drops, ACK timeouts, exceptions, restarts | Sometimes (error text can quote segments) |
| Message store / archive | Engine database or saved-message files | Full raw messages, status per destination, ACK received | Yes, full PHI |
| Statistics | Engine dashboard, database | Counts per channel: received, filtered, queued, sent, errored; queue depth | No |
| Event/alert log | Engine; email, paging or ticketing integration | Alert fired, acknowledged, cleared | Rarely |
| Audit of engine users | Engine | Who viewed, edited, resent or deleted messages | Yes, by implication |
| Host and OS | Syslog, Windows event log | CPU, disk, service restarts, logins | No |

Message stores often keep 7 to 90 days of full messages (rule of thumb), which makes the engine one of the largest PHI repositories in the hospital and a high-value target. The engine is also the best place to tap a copy of the ADT and results stream for operational analytics without touching the EHR.

### An illustrative server log during an outage

Formats are vendor-specific; this is illustrative and generic. The pharmacy cabinet server stops answering at 14:32.

```
2026-12-06 14:32:04.117 INFO  [EHR_ADT_OUT_ADC] Sent msg ctrlId=KVIE0000918301 awaiting ACK
2026-12-06 14:33:04.120 WARN  [EHR_ADT_OUT_ADC] ACK timeout after 60000 ms ctrlId=KVIE0000918301 attempt=1
2026-12-06 14:33:04.402 INFO  [EHR_ADT_OUT_ADC] Resending ctrlId=KVIE0000918301 attempt=2
2026-12-06 14:34:04.405 WARN  [EHR_ADT_OUT_ADC] ACK timeout after 60000 ms ctrlId=KVIE0000918301 attempt=2
2026-12-06 14:34:04.410 ERROR [EHR_ADT_OUT_ADC] Connection reset by peer 10.40.12.31:6661
2026-12-06 14:34:34.412 INFO  [EHR_ADT_OUT_ADC] Reconnect attempt 1 to 10.40.12.31:6661 failed: Connection refused
2026-12-06 14:35:04.415 INFO  [EHR_ADT_OUT_ADC] Reconnect attempt 2 to 10.40.12.31:6661 failed: Connection refused
2026-12-06 14:45:00.003 ALERT [EHR_ADT_OUT_ADC] Queue depth 212 exceeds threshold 100; oldest message age 00:12:56
```

### What a backed-up queue looks like

```
Channel           Status        Received  Filtered  Queued  Sent    Errored  Oldest queued
EHR_ADT_IN        Started       41,882    0         0       41,882  0        -
EHR_ADT_OUT_ADC   Reconnecting  41,882    28,940    212     12,730  0        00:12:56
EHR_ADT_OUT_DIET  Started       41,882    35,104    0       6,778   0        -
EHR_ORM_OUT_LIS   Started       18,215    0         0       18,214  1        -
LIS_ORU_IN        Started       52,407    0         0       52,407  0        -
```

The signature of a stuck destination: **inbound keeps counting, Sent stops, Queued climbs at the arrival rate, oldest-message age grows minute by minute, and the connection state flips between reconnecting and refused.** Errored often stays at zero, which is why error-only monitoring misses outages. When the receiver returns, the queue drains in a burst at many times the normal rate; the receiver processes old events in order, so its view of the hospital is stale until the drain finishes, and any messages resent after a timeout may arrive twice.

What staff on 4W feel during those 13 minutes: a patient admitted at 14:35 does not appear on `ADC-4W-01`, so no pharmacist-verified orders can be pulled for them. The nurse waits, calls pharmacy, or, for an urgent dose on the site's override list, adds a temporary patient at the cabinet and removes the drug on override. Both surface later in cabinet reports as temporary-patient and override transactions that pharmacy has to reconcile against the real patient, and they look like diversion noise unless someone joins them to the engine's queue-age timeline.

### Failure modes, their log signature and clinical consequence

| Failure | Log signature | What staff experience |
|---|---|---|
| Receiver down | Connection refused, queue grows, Sent flat | Depends on interface (see the impact map below) |
| ACK timeout / slow receiver | Repeated timeouts, resends, rising ACK latency | Delays; duplicates in the receiver |
| Reject storm | Many AR/AE with the same error text, error queue grows | Specific patients or orders missing; workarounds by phone |
| Poison message | Same control ID retried over and over at the head of a queue | Everything behind it delayed |
| Transformation error | Script exception in the engine, message errored | That message type silently missing for some patients |
| Unmapped code | Receiver AE "table value not found", or a default code applied | New test or location not recognised; results land in the wrong place or not at all |
| Duplicates and replays | Same control ID or same content twice; bursts after recovery | Double charges, duplicate orders, repeated pages |
| Out-of-order delivery | Discharge before admit at the receiver; parallel threads | Ghost patients in bed boards and nurse call |
| Certificate expiry, VPN tunnel drop, DNS failure | TLS handshake errors; timeouts on a partner link only | External lab or HIE results stop |
| Disk or message-store exhaustion | Write errors, engine slows then stops | Everything stops at once |
| Post-upgrade drift | New error texts the day after an upgrade on either side | New fields or codes rejected |
| Message storms | Volume spike, usually A08 from a bulk update or a merge job | Downstream slowdowns; queues build everywhere |
| Silent failure | Nothing: inbound volume drops to zero | Results quietly stop; noticed when a clinician calls |

### Clinical impact map

| Interface stops | What the floor sees |
|---|---|
| ADT to pharmacy cabinets | New patients missing from cabinets; nurses override or wait; first doses delayed |
| ADT to lab or imaging | Specimens and exams cannot be ordered or labelled for new patients; downtime labels |
| Orders to the lab | Lab does not know about draws; phone calls; specimens arrive "unordered" |
| Results to the EHR | Results not filing; lab phones ring; critical values phoned (as they should be anyway) |
| Imaging reports to the EHR | Clinicians see images in PACS but no report |
| ADT to nurse call, bed board, RTLS | Wrong or missing names on consoles and boards; bed board out of date |
| Charges to billing | No floor impact; revenue delayed, found at reconciliation |
| Device data to flowsheets | Nurses type vitals by hand |
| ADT to dietary | Wrong or missing trays at mealtime |
| Public-health feeds | No floor impact; reporting obligations missed until noticed |
| Paging and alert routes | Missed pages and alarms: the most dangerous silent failure |

### Monitoring that works

- **Silence detection per interface**, compared with the same hour of the week. ADT at 03:00 is quiet but never zero at a hospital KVMC's size; thresholds must be set by hour, because a fixed "no messages in 10 minutes" rule pages all night for small interfaces and misses daytime stalls on big ones.
- **Queue depth and age of the oldest message**, not just depth: a queue of 50 that is moving is healthy; a queue of 5 that has not moved in 20 minutes is not.
- **Error and reject ratios** per interface, and new error texts.
- **ACK latency** trend per destination.
- **End-to-end latency**: EVN-6 (event time) or OBR-22 (result report time) compared with engine receipt and with filing time in the EHR.
- **Engine health**: CPU, memory, disk, database, failover events.
- **Recovery tracking**: time for a queue to drain after an outage or a planned downtime.

### Rebuilding hospital state from an engine tap

A copy of the inbound ADT stream lets you rebuild a live census, but only if the replay handles what the floor does to the data:

- **Order by event time** (EVN-6, then EVN-2), not by arrival at the engine, and accept late events that rewrite the past.
- **Apply cancels**: A11 cancels an admit, A12 a transfer, A13 a discharge. A patient "discharged" at 10:00 and un-discharged at 10:20 was never gone.
- **Apply merges** (A40 and related events) so one person is not counted twice, and drop `ZZTEST` patients and MSH-11 `T` messages.
- **Deduplicate** after outages, because resends repeat messages: on control ID (MSH-10) where the engine resends with the same ID, and on a content hash where it assigns a new one.
- **Expect gaps** during downtime and then a burst of back-entered events; mark the window rather than trusting counts inside it.
- **Reconcile nightly** against the EHR census report; drift of more than a few patients means a missed event type.

Event-by-event rules are in `hl7v2-workflows.md`.

Integration teams typically measure themselves on time to detect and time to restore per interface, with stricter targets for results, ADT and alerting routes than for billing and batch feeds (rule of thumb).

## 8. Clinical workstations and infrastructure patterns

- **Shared workstations with a generic operating-system login.** The PC is signed in as a device account; the clinician taps a badge to open their own EHR session (Imprivata is the dominant vendor). Endpoint logs show the generic account; only the SSO and EHR logs show the person. Badge tap, walk away, tap elsewhere: sessions roam with the user.
- **Virtual desktops and published EHR clients** (Citrix, Omnissa Horizon). A slow broker or storage problem looks to clinicians like "Epic is slow". Broker logs record logon duration, which is a direct measure of clinician experience.
- **Workstations on wheels (WOWs)** with barcode scanners, roaming on Wi-Fi; battery and roaming problems show up as session drops.
- **Printers are clinical equipment.** Wristband, specimen label and medication label printers are mapped per location; a mapping error prints a specimen label two floors away. Print failures delay draws and admissions.
- **Clinical Wi-Fi and spectrum.** Voice badges, phones, pumps and some monitors rely on Wi-Fi; wireless telemetry often uses the Wireless Medical Telemetry Service (WMTS) bands reserved by the FCC.
- **Network segmentation** for medical devices, which often run old operating systems and cannot be patched or run endpoint agents; passive discovery tools watch them instead.
- **Vendor remote access.** Many vendors maintain VPN or remote-support access to their systems (cabinets, PACS, monitors). This is both a support lifeline and a security concern; see `cybersecurity-downtime.md`.
- **Change control.** Maintenance windows are usually overnight and early in the week; EHR upgrades are planned months ahead with "go-live" command centers. Interface changes go through test, then production, usually with analyst monitoring the first hours.
- **Hospital clocks matter.** Code documentation, medication times and device data all depend on synchronized time; devices not on network time are a known source of mismatched timelines.

## 9. Downtime in the data

**Planned downtime** (upgrades, maintenance) is announced, short (often under an hour of full outage, sometimes with a longer read-only period), scheduled overnight. **Unplanned downtime** (failures, cyberattacks) can last minutes to weeks.

What clinicians do: switch to downtime procedures; read recent information from downtime computers and pre-printed reports (Epic BCA, which refreshes reports on a schedule); register patients with pre-assigned downtime MRNs and visit numbers; write orders and documentation on paper; send specimens with handwritten or pre-printed labels; and afterwards **back-enter** key events (often a subset: orders, results, medications, admissions) into the EHR.

How downtime appears in other data:

| Source | During downtime | After recovery |
|---|---|---|
| EHR inbound volume at the engine | Collapses to near zero | Burst of back-entered events with event times hours earlier |
| Outbound queues to ancillaries | Build if the EHR is up but a receiver is down; flat if the EHR is down | Flood and drain |
| SSO and EHR logins | Stop or drop sharply | Spike as everyone signs back in |
| Cabinet overrides | Rise (patients not loaded) | Return to baseline |
| Print volume | Downtime report printing spikes before planned downtime | Normal |
| Lab and imaging | Departmental systems may continue locally if only the EHR is down | Results sent in a batch |
| Timestamps | Back-entered events carry real event times but late entry times | Metrics calculated on entry time look terrible; on event time look normal |

Use-case rule: exclude or flag downtime windows in any metric baseline, and use event time, not entry time, for clinical intervals. Ransomware-driven downtime is covered in `cybersecurity-downtime.md`.

## 10. Where each kind of log lives

| Log | Lives in | Format | Typical retention | Read guide |
|---|---|---|---|---|
| HL7 v2 messages | Interface engine message store; receiver inbound logs | Pipe-delimited text | Engine: days to months | `hl7v2-reference.md` |
| Engine server and statistics | Engine host, engine database | Vendor text logs, dashboards | Weeks | This file, section 7 |
| EHR audit trail | Inside the EHR database; extracts to privacy tools | Vendor-specific | Years (policy-driven) | `audit-identity-privacy.md` |
| EHR performance and client logs | EHR monitoring tools, virtual desktop broker | Vendor dashboards | Weeks | This file, section 8 |
| FHIR / API logs | API gateway, EHR web-services layer | JSON, HTTP access logs | Varies | `fhir-dicom-x12.md` |
| DICOM / PACS logs | PACS and modality logs, audit messages | DICOM, syslog | Varies | `fhir-dicom-x12.md` |
| Claims and remittances | Clearinghouse and billing system | X12 837 / 835 | Years | `fhir-dicom-x12.md` |
| Cabinet transactions | ADC vendor server | Vendor reports and exports | Years | `periop-ancillary-services.md` |
| Device, pump, alarm, nurse call, RTLS | Vendor servers and gateways | Vendor-specific, HL7 ORU for some | Days to years | `devices-nursecall-rtls.md` |
| SSO, Active Directory, workstation | SSO appliances, domain controllers | Syslog, Windows event logs | Per security policy | `audit-identity-privacy.md` |
| Network and security | Firewalls, VPN, device-security platforms | Syslog, vendor formats | Per security policy | `cybersecurity-downtime.md` |
| Building and facilities | Building management, access control | Vendor formats | Varies | `devices-nursecall-rtls.md` |

## 11. Getting the data: who to ask and how long it takes

| Source | Team to ask | Usual obstacles | Rough time to first data (rule of thumb) |
|---|---|---|---|
| Copy of an HL7 feed from the engine | Integration team | New outbound channel needs a request, testing and PHI approval | 2 to 8 weeks |
| Engine logs and statistics (no PHI) | Integration team | Agent or syslog forwarding approval | 1 to 4 weeks |
| EHR reporting database | Analytics / EHR reporting team | Data governance and PHI sign-off; report request queues | Weeks to months |
| EHR live database | EHR technical team | Vendors and sites restrict direct queries against production; use the vendor's reporting tools or APIs | Rarely granted |
| EHR audit trail | Privacy office and EHR team | Vendor-specific extracts; volume | 1 to 3 months |
| Vendor APIs (FHIR) | Interoperability team | App registration, security review, vendor approval | 1 to 3 months |
| Cabinet, pump, monitor servers | Pharmacy informatics, clinical engineering | Vendor-controlled servers; contracts may limit database access; validation rules for devices | 1 to 6 months |
| SSO, virtual desktop, Windows logs | Identity and end-user computing | Usually already in the security team's log platform | Days |
| Building systems | Facilities | Separate networks and vendors; low familiarity with IT processes | Months |
| Survey and quality data | Patient experience and quality | Vendor portals, aggregated only | Weeks |

## 12. Data sources and logs

| Source | What it records | Message or event and key fields | Owner | Freshness |
|---|---|---|---|---|
| Engine inbound ADT | Every registration, admit, transfer, discharge, update, merge | ADT^Axx; MSH-10, EVN-6, PID-3, PV1-2, PV1-3, PV1-19 | Integration team | Seconds |
| Engine outbound statistics | Delivery to each subscriber | Channel name, received, filtered, queued, sent, errored, oldest-queued age | Integration team | Seconds to a minute |
| Engine server log | Connections, ACKs, retries, exceptions | Channel, control ID, peer address, error text | Integration team | Seconds |
| ACKs | Receiver verdict per message | MSA-1, MSA-2, ERR-2, ERR-3 | Integration team | Seconds |
| EHR live reports | Tracking boards, census, work lists | Vendor-specific | EHR analysts | Seconds |
| EHR reporting database | Encounters, orders, results, MAR, flowsheets | Vendor tables | Analytics | Nightly |
| Warehouse | Curated facts and dimensions | Vendor or local models | Analytics | Nightly or slower |
| SSO and virtual desktop logs | Badge taps, logons, logon duration | User, workstation (`KV-ED-WS014`), timestamps | Identity / end-user computing | Seconds |
| Print service logs | Label and wristband jobs | Printer, job type, status | End-user computing | Seconds |
| Downtime tool logs | Report refreshes, downtime PC health | Last refresh time per PC | EHR technical team | Per refresh cycle |

## 13. Metrics and benchmarks

| Metric | Precise definition | Computed from | Typical value or benchmark | Source |
|---|---|---|---|---|
| Interface backlog | Messages queued per outbound interface, and age of oldest | Engine statistics | Healthy: near zero and moving; age under 1 to 2 minutes for clinical feeds | Rule of thumb |
| Silent interface count | Interfaces with zero inbound traffic for longer than their hour-of-week baseline allows | Engine statistics | Zero unexpected | Rule of thumb |
| Error/reject ratio | AE plus AR divided by messages sent, per interface per day | ACKs | Well under 1% for mature interfaces | Rule of thumb |
| End-to-end result latency | EHR filing time minus result verification time | ORU timestamps plus EHR filing time | Seconds to a couple of minutes | Rule of thumb |
| Queue drain time | Minutes from receiver recovery until backlog is zero | Engine statistics | Minutes for most feeds; longer after long outages | Rule of thumb |
| EHR logon time | Badge tap to usable EHR session | SSO and virtual desktop logs | Single-digit seconds is the aim for badge-tap reconnect | Rule of thumb |
| Application response time | Time for common actions in the EHR client | Vendor performance tools | Tracked against vendor and site targets | Vendor-specific |
| Print failure rate | Failed or reprinted label jobs divided by total | Print logs | Low single-digit percent or less | Rule of thumb |
| Device connectivity | Share of devices reporting to their server in the last N minutes | Device servers | Near 100% for monitors; lower for pumps | Rule of thumb |
| Downtime minutes | Minutes of full outage and read-only per month, planned and unplanned | Change records, engine volume | Planned: scheduled and announced; unplanned: as near zero as possible | Rule of thumb |
| Clarity freshness | Time of last successful nightly load | ETL job logs | Loaded before the working day starts | Rule of thumb |

The HIMSS maturity models, scored in stages 0 to 7 (EMRAM for EHR adoption, INFRAM for infrastructure, AMAM for analytics, and others), are the common external yardstick for "great"; see `hospital-operations.md` for what great looks like operationally.

## 14. Pitfalls and realism rules

- **Do not build a "real-time" use case on the warehouse.** Clarity, Caboodle and most data warehouses are nightly. Real-time means the engine, the live EHR reports, a FHIR subscription, or device streams.
- **Do not assume direct database access to the EHR or vendor systems.** It is usually restricted by contract and by the site; the path is reporting databases, interfaces or APIs.
- **Count events once.** Count at the engine's inbound connection, not by summing outbound channels.
- **Do not trust Errored = 0.** A down receiver often shows as queued, not errored. Watch age of the oldest message and silence.
- **Use event time for clinical intervals and entry time for documentation timeliness.** Mixing them makes downtime days look like disasters.
- **Duplicates follow outages.** After an ACK timeout and resend, receivers may hold two copies; dedupe on control ID plus content.
- **Test patients and test feeds leak.** Filter `ZZTEST` patients and processing ID `T` (MSH-11) messages.
- **Module names are a credibility test.** ASAP is Epic's ED module; FirstNet is Oracle Health's. Grand Central is Epic ADT and bed management; Clarity is a database, not a dashboard. Do not call Oracle Health "Cerner" in current-tense customer material except as "formerly Cerner".
- **Owners are not users.** The lab uses the LIS but the lab IS team owns it; nursing uses monitors but clinical engineering owns them; facilities owns building systems. Use-case designs must name the right owner.
- **Bed status rarely travels in ADT.** Cleaning status comes from EVS or the bed-board system.
- **Downtime MRNs and merges change history.** Rebuild state with merges applied, or one person appears as two.
- **Vendor log formats are proprietary.** Label any sample log for a commercial product as illustrative.
- **Message stores are PHI.** Any design that pulls from the engine must address PHI handling; prefer statistics and metadata where possible.

## 15. Use-case seeds

1. Which interfaces have gone silent compared with this hour last week? (Integration manager; engine inbound counts by hour of week.)
2. How long did it take each queue to drain after Sunday night's planned downtime? (Integration team; queue depth time series.)
3. Did the cabinet ADT outage drive overrides on 4W? (Pharmacy informatics; engine queue age joined to cabinet override counts.)
4. How stale is the data behind each executive dashboard? (CIO; ETL load times and source freshness.)
5. Which units have the longest gap between a physical transfer and the transfer in the EHR? (Patient flow director; ADT A02 times compared with RTLS arrival.)
6. Are clinicians waiting at login? (CMIO, end-user computing; SSO tap to session times by workstation and hour.)
7. Which label printers fail most, and does it delay specimen collection? (Lab IS, nursing; print logs joined to collection times.)
8. Which error texts are new since the upgrade? (Integration team; ACK error text frequency before and after.)
9. Are results filing late in the ED? (ED director; ORU verification time compared with EHR filing time.)
10. Is device data reaching flowsheets? (Device integration team; device middleware output versus validated flowsheet entries.)
11. Who resent or deleted messages in the engine, and were they patients they had a reason to see? (Privacy office; engine user audit.)

## 16. Sources

- [KLAS: Uncertainty on multiple fronts slowed EHR purchases, insights from the 2026 acute care EHR market share report (14 May 2026)](https://engage.klasresearch.com/blog/uncertainty-on-multiple-fronts-slowed-ehr-purchases-insights-from-klass-2026-acute-care-ehr-market-share-report/)
- [HIT Consultant: KLAS 2026 EHR market share report (Epic +77 hospitals, Oracle Health -56)](https://hitconsultant.net/2026/05/14/klas-2026-ehr-market-share-report/)
- [NextGen Healthcare: A new era for Mirth Connect (19 March 2025)](https://www.nextgen.com/blog/a-new-era-for-mirth-connect-by-nextgen-healthcare)
- [HIT Consultant: Lyniate rebrands as Rhapsody (3 April 2023)](https://hitconsultant.net/2023/04/03/lyniate-rebrands-as-rhapsody)
- [Advisory Board: Oracle's new EHR receives ONC certification (20 November 2025)](https://www.advisory.com/daily-briefing/2025/11/20/oracle-ehr)
- [VA: Federal EHR deployment schedule](https://digital.va.gov/ehr-modernization/ehr-deployment-schedule/)
- [VA: VA deploys electronic health record system to hospitals in Cleveland, Anchorage](https://news.va.gov/press-room/va-deploys-electronic-health-record-system-to-hospitals-in-cleveland-anchorage/)

Pages opened in December 2026. The KLAS share percentages come from search-result summaries of Fierce Healthcare and Becker's coverage, whose pages refused automated access; the Oracle Health Data Intelligence rename and the Cloverleaf monitor and database names were confirmed only through search-result summaries. Everything else in this file is from working knowledge and is labelled a rule of thumb, illustrative, or (unverified) where it is a number or a vendor-specific detail.
