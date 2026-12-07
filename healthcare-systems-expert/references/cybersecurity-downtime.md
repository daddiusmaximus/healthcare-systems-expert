# Cybersecurity, downtime and resilience in hospitals

> **When to read this:** you need to explain or design anything about hospital security or outages: the ransomware threat, why a hospital is not an office network, what a multi-week EHR (electronic health record) downtime does on the floor, how recovery and back-entry distort timestamps and metrics, which logs a healthcare SOC (security operations centre) watches, medical device security, the main rules, and hospital incident command. Defensive and descriptive only.

## Contents
1. The 60-second mental model
2. Why hospitals are different
3. The threat picture and how attackers get in
4. Incident casebook
5. The evidence on harm
6. An outage on the floor, hour by hour
7. Downtime tools and procedures
8. Recovery and back-entry: what it does to the data
9. What goes quiet: reading an outage in every data source
10. Incident command
11. Medical device security
12. Rules and frameworks
13. Detection ideas by data source
14. Resilience and clinical-impact framing
15. Data sources and logs
16. Metrics and benchmarks
17. Pitfalls and realism rules
18. Use-case seeds
19. Sources

## 1. The 60-second mental model

- **Availability is safety.** In a bank, a breach is about confidentiality. In a hospital, the worst outcome is that a nurse cannot see which drug is due, a lab result never reaches the ED (emergency department), or a stroke patient is diverted 40 minutes further away. Security leaders frame risk as diversion hours, cancelled cases and delayed results, not records lost.
- **Ransomware is the dominant threat.** Modern groups steal data first, then encrypt, then extort twice. Recovery of a large system typically takes two to six weeks for the EHR and months for everything else (see the casebook).
- **Third parties are the soft underbelly.** The 2024 Change Healthcare attack did not touch most hospitals' networks, yet it stopped claims, eligibility checks and pharmacy transactions for weeks across the US. Hospitals lost cash flow, not charts.
- **Downtime is an operating mode, not an absence.** Hospitals run on paper, printed reports and runners. Every action is still taken, just recorded late. When systems return, staff back-enter days or weeks of activity, and the timestamps of that activity become unreliable.
- **For a log reader, an outage leaves three fingerprints:** a gap (sources go silent), a flood (queued messages and back-entry arrive at once), and a lag (recorded time far behind event time). Any metric or detection that ignores those three will be wrong for weeks around an incident.

## 2. Why hospitals are different

| Trait | What it means in practice | Consequence for security and for data |
|---|---|---|
| Care cannot pause | 24/7 operation; no maintenance window that suits every unit; ICU (intensive care unit), ED and labour ward never close | Patching and reboots are negotiated unit by unit; "isolate the network" is a clinical decision, made with the incident commander |
| Old and unpatchable devices | Imaging modalities, lab analysers and monitors run embedded or old Windows for 10 to 15 years; changes may need the manufacturer's validation | No EDR (endpoint detection and response) agent possible; network controls and passive monitoring substitute |
| Flat networks | Decades of growth, mergers and "just make it work" VLANs (virtual LANs); a KVMC-sized site has about 6,800 networked devices | Lateral movement is easy; segmentation projects take years |
| Shared workstations | 4,300 clinical workstations at KVMC, badge tap-in, virtual desktops, generic kiosk logins on some devices | Weak attribution of user to action; session roaming confuses identity analytics (see `audit-identity-privacy.md`) |
| Friction intolerance | A clinician who needs MFA (multi-factor authentication) 40 times a shift will find a workaround | Controls must be fast (badge plus PIN, proximity) or they are bypassed; security alerts must never page a clinician |
| Huge vendor ecosystem | Hundreds of vendors with remote support access; about 410 interfaces at KVH | Third-party remote access is a leading intrusion route; a vendor outage is your outage |
| Valuable data and leverage | Full identities plus insurance plus clinical detail; patients' lives as leverage | Extortion pays; data is resold and used for fraud |
| Thin staffing | Small and rural hospitals often have one or two security staff or none (rule of thumb) | Managed services and shared regional SOCs are common; critical access hospitals like KVP depend on the parent system |

## 3. The threat picture and how attackers get in

**Ransomware and data extortion.** Groups named in government advisories and incident disclosures about healthcare over 2020 to 2025 include Ryuk and its successor Conti, LockBit (disrupted by the international Operation Cronos in February 2024), ALPHV/BlackCat (which vanished in March 2024 after the Change Healthcare ransom in what affiliates called an exit scam), Black Basta, Rhysida, Qilin and Interlock. Brands rebrand and splinter constantly: name the group only with the advisory or disclosure that attributes it, and date it.

**Entry routes seen in major healthcare incidents:**

| Route | Typical example | What the logs show first |
|---|---|---|
| Remote access without MFA | Change Healthcare 2024: compromised credentials used on a Citrix remote-access portal that had no MFA (CEO testimony to Congress, May 2024) | VPN or gateway logon from new geography or ASN (autonomous system), for an account that never uses remote access |
| Stolen or reused credentials | Infostealer logs sold on criminal markets | Successful logon with no prior failures, new device, odd hour |
| Edge-device vulnerabilities | Citrix Bleed (CVE-2023-4966) session hijacking, VPN appliance flaws | Session reuse from two IPs, appliance crash or odd process; often no authentication event at all |
| Phishing | Payload or credential harvesting; payroll and vendor-payment diversion | Mail gateway click, then new inbox rules, then MFA registration of a new device |
| Help-desk social engineering | Caller impersonates a clinician or IT employee to reset password and enrol a new MFA device; HHS warned the sector in 2024 | Help-desk ticket, password reset and MFA enrolment within minutes, then logon from new location |
| Third-party compromise | Vendor remote-support tool, managed service provider, file-transfer product (MOVEit 2023) | Activity from a vendor account outside its contracted window or scope |
| Insider | Snooping, theft of records for identity fraud, sabotage by departing staff | EHR audit anomalies (owned by `audit-identity-privacy.md`) |

**Nation-state interest** is mostly espionage (research data, vaccine work during COVID-19) and pre-positioning in critical infrastructure; some state-linked actors have also run ransomware against hospitals (for example North Korean "Maui" ransomware, per a 2022 CISA/FBI/Treasury advisory). Keep this descriptive.

**Ransomware precursors, in descriptive terms:** new remote-management tools installed on servers; reconnaissance of the directory and file shares; privileged accounts used from workstations they never touch; security tools disabled; volume shadow copies and backup catalogues deleted; large outbound transfers to cloud storage, often at night; then mass file modification. The gap between first access and encryption ranges from hours to weeks.

## 4. Incident casebook

Figures are as publicly reported; ranges and dates drift as disclosures are updated.

| Incident | When | What happened | Operational impact | Scale and cost | Lesson |
|---|---|---|---|---|---|
| WannaCry and the UK NHS (National Health Service) | May 2017 | Self-spreading worm exploiting unpatched Windows SMB | Ambulance diversions from five A&E departments; about 19,000 appointments cancelled (UK National Audit Office) | Not targeted at the NHS; a third of trusts disrupted | Patch hygiene and legacy Windows; collateral damage is enough |
| Universal Health Services | September 2020 | Ryuk ransomware across a national hospital operator | US facilities on paper for weeks; ambulance diversion at some | About USD 67 million pre-tax impact (company filing) | Enterprise-wide single domain means enterprise-wide outage |
| University of Vermont Health Network | October 2020 | Ransomware; reported entry: an employee opened personal email on a work laptop while away, then connected to the network (accounts differ in detail) | EHR down for weeks; chemotherapy and imaging delayed; National Guard cyber team assisted | Reported estimates range from about USD 50 to 65 million, depending on source and date | Academic centres in rural states have no neighbouring capacity to divert to |
| HSE, Ireland (Health Service Executive) | May 2021 (encryption 14 May) | Conti ransomware; the malicious email attachment was opened on 18 March, about eight weeks earlier | Nationwide shutdown of health IT; months to full restoration | PwC post-incident review published December 2021 | Alerts were seen and not acted on; the review is the best public case study |
| Scripps Health, San Diego | May 2021 | Ransomware | About four weeks on downtime procedures; neighbouring EDs absorbed diversions | Nearly USD 113 million in lost revenue and extra costs (reported) | Spill-over to nearby EDs is measurable (see Dameff 2023) |
| CommonSpirit Health | October 2022 | Ransomware | EHR outages at many hospitals for about two weeks | About USD 160 million (raised from 150 million) in lost revenue and remediation, before insurance recoveries (company quarterly report, 2023, as reported) | Large systems with one EHR instance fail together |
| Change Healthcare (UnitedHealth Group) | February 2024 (access 12 February, encryption 21 February, per CEO testimony) | ALPHV/BlackCat; compromised credentials on a Citrix remote-access portal without MFA; ransom paid | Claims, eligibility, prior-authorisation and pharmacy transactions stopped nationally for weeks; providers lost cash flow | 192.7 million individuals per the July 2025 filing on the OCR portal, up from 190 million in January 2025 (largest US health breach; not fully deduplicated); USD 22 million ransom; total 2024 cyberattack costs reported at about USD 3.1 billion (against an early estimate of up to 1.6 billion) | Concentration risk: one clearinghouse is a single point of failure for the sector |
| Synnovis (pathology for south-east London) | June 2024 | Qilin ransomware at a lab services provider | Over 11,000 outpatient appointments and elective procedures delayed, concentrated at King's College Hospital and Guy's and St Thomas'; blood matching by phone; national appeal for O-negative donors; services fully restored by December 2024 (NHS England) | Data published by the attackers | Lab is a single point of failure; blood bank cannot go to paper quickly |
| Ascension | May 2024 (detected 8 May) | Ransomware; Black Basta widely reported (CNN sources), not confirmed by the company; an employee accidentally downloaded a malicious file they thought legitimate (company update, 12 June 2024); files taken from seven of about 25,000 servers | About five weeks on downtime procedures: EHR access restored across all markets on 14 June; ambulances diverted at some sites | About 5.6 million patients and employees | Paper downtime at scale for weeks; nurses publicly reported safety concerns |
| Kettering Health, Ohio | May 2025 (20 May) | Interlock ransomware (the system's own attribution); no ransom paid (executive quoted by TechCrunch) | System-wide outage; core EHR back on 2 June, normal operations about three weeks after the attack | Attackers claimed about 941 GB stolen | Two weeks to EHR, three to normal, is now the realistic best case for a large system |

Costs are as reported in company filings and press; CommonSpirit, Scripps, UVM and Change Healthcare were rechecked against press coverage (December 2026), UHS (company filing) was not. They mix lost revenue with response cost and usually exclude insurance recoveries: quote them as "about" and "reported", and never add them up.

**The Change Healthcare lesson: third-party dependence.** Most hospitals were never breached, yet for weeks in early 2024 they could not do the business half of their work. How it read inside a hospital:

| Function | Normal flow | What stopped | Workaround and its cost |
|---|---|---|---|
| Claims | X12 837 batches to the clearinghouse nightly | Outbound batches had nowhere to go; accounts receivable grew daily | Switch clearinghouse: new enrolment with each payer for claims and for 835 electronic remittance took weeks; paper claims for some payers |
| Eligibility | X12 270/271 real-time checks at registration | Registration could not confirm coverage | Payer portals by hand; more registration staff time; later denials |
| Prior authorisation | X12 278 or payer portals via the vendor | Delays for scheduled procedures | Phone and fax |
| Retail and outpatient pharmacy | Pharmacy claims through the switch | Patients could not have prescriptions adjudicated | Cash pricing, manual overrides |
| Cash | Remittances (835) and payments | Weeks without cash for small practices and some hospitals | UnitedHealth's temporary funding programme (more than USD 9 billion in advance funding and no-interest loans by mid-2024, per the company's second-quarter report as covered in press); CMS accelerated and advance payments for affected Medicare providers |

The data signature is a clean break: 837 volume to one destination falls to zero on a date, 835 receipts stop a few days later, and days in accounts receivable climb for the following quarter. A third-party map that lists which vendors carry which transaction sets, and how long a switch takes, is the resilience control (see `fhir-dicom-x12.md` for reading X12).

**Non-ransomware breaches worth knowing:** tracking pixels on patient portals and appointment pages sending data to advertising platforms (OCR (HHS Office for Civil Rights) bulletin December 2022, partly vacated by a federal court in June 2024 for unauthenticated pages); insider access to records (Memorial Healthcare System, 2017 settlement, about 115,000 affected; see `audit-identity-privacy.md`); vendor file-transfer compromise (MOVEit, 2023, which affected many health organisations through their vendors).

**The Düsseldorf case (September 2020).** A woman died after diversion from a ransomware-hit university hospital. Prosecutors opened a negligent-homicide inquiry but concluded the delay was not decisive for her death. It is often cited as "the first ransomware death"; say instead that it was investigated as such and not established.

## 5. The evidence on harm

| Finding | Source |
|---|---|
| Ransomware attacks on US healthcare delivery organisations more than doubled from 2016 to 2021 (43 to 91 a year), exposing PHI (protected health information) of about 42 million people | Neprash et al., JAMA Health Forum, December 2022 |
| When a ransomware attack hit a San Diego health system, neighbouring EDs saw more ambulance arrivals, more patients leaving without being seen, longer waits and more stroke-code activations | Dameff et al., JAMA Network Open, 2023 |
| Among Medicare fee-for-service patients already admitted when an attack starts, in-hospital mortality rises by roughly a third (34 to 38% in the published version; 35 to 41% in the 2023 working paper); admissions fall 17 to 24% in the first week and recover within about three weeks | McGlave, Neprash, Nikpay, "Hacked to Pieces?"; working paper 2023 (SSRN), published in American Economic Journal: Economic Policy around early 2026 (journal details and the 34 to 38% range from secondary coverage, not the article itself). Uses Medicare claims and the staggered timing of attacks; an association across many attacks, not proof for any single death |
| Healthcare has had the highest average cost per data breach of any industry for over a decade: USD 9.77 million (2024), 7.42 million (2025), about 6.64 million (2026) | IBM / Ponemon Cost of a Data Breach, annual (2025 and 2026 figures via trade-press summaries; 2026 is a fall of about 10% while the global average rose to about USD 4.99 million); the count of consecutive years differs between summaries, so say "over a decade" |
| Individuals affected in HIPAA breaches reported to OCR hit a record in 2024, driven by Change Healthcare | OCR breach portal (500+ breaches); annual totals are compiled by secondary trackers |

State findings this way, with the source and year, and do not chain them into "ransomware kills X patients a year".

## 6. An outage on the floor, hour by hour

A ransomware event at KVMC on a Saturday at 02:40 (fictional):

| Time | Floor | Systems |
|---|---|---|
| 02:40 | Night nurse on 4W: the EHR session freezes; a second workstation shows a black screen with a ransom note | Encryption running on virtual desktop and file servers |
| 02:55 | Service desk swamped with calls; on-call EHR analyst cannot log in | Directory and virtual desktop broken |
| 03:10 | Administrator on call, IT on call and the CISO (by phone) agree to disconnect from the internet and shut down the virtual desktop farm and EHR servers to stop spread | Deliberate shutdown: now the EHR, interfaces and everything that depends on them are down; the shutdown time is the start of the downtime window |
| 03:30 | "IT downtime" overhead page (code name varies by site); incident command opened | HICS (Hospital Incident Command System) activated |
| 03:30-06:00 | Units pull downtime boxes: paper forms, printed census and MAR (medication administration record) from the business-continuity PC on each unit; ED switches to paper triage and tracking board on a whiteboard | Only the last scheduled push (often every 1 to 4 hours, rule of thumb) is available; anything newer is lost to the floor. If the business-continuity PCs are domain-joined and were encrypted or switched off with the network, there is no printout at all |
| 06:00 | ED requests ambulance diversion for stroke and STEMI (ST-elevation myocardial infarction) because CT images cannot be read remotely and the cath lab cannot see orders | Regional EMS (emergency medical services) notified; diversion log starts |
| 07:00 | Day shift: no electronic handoff; verbal and paper report; pharmacy verifies orders on paper; dispensing cabinets run in override or "critical override" mode | Cabinet override transactions spike (see `periop-ancillary-services.md`) |
| Day 1-3 | Elective surgery cancelled; lab runs, results phoned and walked by runners; radiology reads on modality consoles; pagers and overhead paging replace secure chat | Telephony may be fine or may be down if it is on the same network |
| Week 1-4 | Downtime becomes routine: paper charts thicken, staff fatigue, errors cluster at handoff and medication reconciliation | Forensics, rebuild of directory, staged restore |
| Recovery | EHR returns in read-only, then full; back-entry starts; billing backlog builds | See section 8 |

**What clinicians notice first** is almost never "the network": it is the EHR, then secure chat and pagers, then results not arriving, then printers. Monitors, infusion pumps and ventilators keep working locally; what is lost is their data flowing into the chart.

**Highest-risk moments:** medication administration without barcode scanning and allergy checks; orders written on paper that pharmacy cannot see; results phoned and transcribed; patient identification without printed wristbands; the switch back to electronic, when two records of the truth exist.

**Designations at risk:** a thrombectomy-capable stroke centre or STEMI receiving centre (both KVMC) may go on diversion for those services because the time-critical chain (CT, image transfer, cath lab scheduling, lab) is broken. Diversion is a regional event: neighbours (KVN, KVL and other systems) absorb the load. Diversion redirects ambulances only: under EMTALA (the Emergency Medical Treatment and Labor Act) anyone who walks in, or whose ambulance arrives anyway, must still be screened and stabilised, so the ED never empties.

## 7. Downtime tools and procedures

| Tool | What it is | Notes |
|---|---|---|
| Business-continuity PC | A locked-down PC per unit, often on emergency power and with a local printer, that receives scheduled reports from the EHR (census, MAR, active orders, allergies, care plan summaries) | Epic calls this BCA (Business Continuity Access); Oracle Health-style sites use a downtime viewer (product names vary). Freshness is the last successful push, often hourly to four-hourly (rule of thumb). In a cyber event the PC is only useful if it survives: keep it off the domain or isolate it, and test that it still prints with the network down |
| Read-only EHR copy | A shadow or replica environment that staff can view but not write to | Useful for planned downtime; in ransomware it may be unavailable if it shares the compromised domain or storage |
| Downtime forms | Pre-printed order sheets, MAR, nursing flowsheets, lab requisitions, ED triage and tracking forms | Kept in "downtime boxes" on every unit; must be refreshed when forms change |
| Downtime identifiers | Pre-allocated blocks of MRNs (medical record numbers) and visit numbers for registration on paper, with pre-printed wristband and label stock | Prevents duplicate numbers; at recovery each must be reconciled to the real patient record |
| Runners and phones | Staff walking specimens, results and paper orders; phone trees | Labour cost and delay are the main hidden impact |
| Manual labels and wristbands | Handwritten or pre-printed; specimen labels without barcodes | Lab mislabelling risk rises |
| Paper MAR and manual medication checks | Two-nurse checks for high-alert drugs; pharmacy verifies on paper | Barcode scanning compliance falls to zero in the data |
| Planned downtime | Upgrades, typically 1 to 4 hours overnight, announced weeks ahead | Same procedures, short; good drill material |

**Downtime registration and reconciliation, step by step:**

1. Registrar takes the next number from the downtime block (MRN and visit number), fills a paper registration form and applies a pre-printed wristband.
2. Orders, specimens and images carry the downtime number. Lab and radiology may create their own local temporary patients too.
3. At recovery, patient access and health information management (HIM) search the master patient index: an existing patient gets the downtime record merged into the existing MRN (or the downtime encounter moved to it); a new patient keeps the downtime MRN.
4. Ancillary systems (lab, PACS, pharmacy, cabinets) reconcile their temporary patients against the final identity; some do it by hand, record by record.
5. Merges and moves flow out as ADT weeks after the event: A40 (merge patient identifier), A45 (move visit to another patient) or site equivalents; A34 in older builds. Each moves history between identifiers.

Planned and unplanned downtime share procedures, but a ransomware downtime differs in three ways: no warning (so business-continuity prints may be stale), no clean read-only copy (it may also be compromised), and no end time (planning for days becomes planning for weeks). The general mechanics of EHR downtime and interface queuing belong to `health-it-landscape.md`; this file owns cyber-driven downtime.

## 8. Recovery and back-entry: what it does to the data

Recovery runs in stages: directory and identity rebuilt; core infrastructure; EHR in read-only; EHR live for new activity; interfaces re-enabled one by one (ADT (admission, discharge, transfer) first, then orders and results, then charges); ancillary systems; finally the back-office. Each stage needs clinical sign-off and is often weeks apart. At large systems the EHR returns in roughly two to six weeks (Kettering Health 2025: core EHR in under two weeks; Ascension 2024: about five weeks); full recovery, including billing, often takes months.

**Back-entry policy decisions** the downtime committee makes before the switch-over (each changes what the data will show):

| Decision | Typical choices | Effect on data |
|---|---|---|
| Which patients | In-house only; or also patients discharged during the outage | Discharged patients often have encounter shells with few events |
| Which elements | Allergies, active orders, active medications and last doses first; vitals and assessments selectively | Flowsheet density is thin for the window; vitals gaps despite monitoring |
| Medication administrations | Last 24 to 72 hours entered as administrations; older ones scanned as paper MAR | Older administrations exist only as scanned images, invisible to analytics |
| Clinical time | Enter the paper time (preferred) or accept entry time | Decides whether EVN-6, OBR-7, OBX-14 and administration times (RXA-3 where sent) are trustworthy |
| Who enters | Unit nurses at shift overlap; or a dedicated back-entry team | A team produces bulk access from a few accounts (looks like snooping) |
| Charges | Late charge entry from paper charge sheets | Charge lag; late-charge reports spike |
| Cut-over time | One time for all units, or unit by unit | Unit-by-unit cut-over makes system-wide counts mix paper and electronic periods |

**Back-entry** (also called back-loading or downtime reconciliation) is the transcription of paper activity into the EHR. Typical policy: patients still in house are fully back-entered (orders, allergies, key vitals, medication administrations of the last 24 to 72 hours, problem list); discharged patients may only get a scanned paper chart plus the elements needed for billing and quality reporting. Policies vary by site and by length of outage.

**Three things back-entry does to timestamps:**

1. **Recorded time is not event time.** A good back-entry sets the clinical time (admit time, administration time, result time) to what the paper says, while the system records entry time separately. In HL7 v2 this is the difference between EVN-6 (event occurred) and EVN-2 (recorded) or MSH-7 (message sent). Where the user cannot or does not set the clinical time, the event appears to happen at entry time.
2. **Interface queues flush at once.** Messages queued in the interface engine (`KVIE`) or in the ancillary systems are released when the interface reopens: hours of ADT, results and charges arrive in minutes, in order or not. A message queued after it was built usually keeps the MSH-7 its sender stamped at creation; only the receipt or index time shows the release. So back-entry shows as MSH-7 minus EVN-6, and a queue flush as index time minus MSH-7: measure both.
3. **Some events never exist.** Short ED visits during downtime, transfers between units and bed moves are frequently never back-entered. The census replay then shows a patient in a bed they left days ago.

**Sample back-entered registration** (synthetic). A walk-in registered on paper in the ED at 03:18 on Saturday 12 December 2026, 38 minutes into the section 6 outage, later roomed in ED22 (the back-entry clerk entered only the final room, so the waiting-room stage is lost), and back-entered when the EHR returned, on 4 January 2027 at 09:15, by registration clerk `E220417`:

```
MSH|^~\&|EHR|KVMC|KVIE|KVH|20270104091512-0600||ADT^A04^ADT_A01|KV2701040915120044|P|2.5.1
EVN|A04|20270104091512-0600|||E220417^LINDQVIST^MARA|20261212031800-0600
PID|1||40733902^^^KVH^MR||BRANDT^ELIAS^J||19570422|M||||||||||70023401177
PV1|1|E|KVED^ED22^A^KVMC||||||||||||||||3104471196
```

EVN-2 (recorded) and MSH-7 are the back-entry moment; EVN-6 carries the true arrival. PID-3 is the MRN, PID-18 the account, PV1-19 the visit number. A replay that orders on MSH-7 puts this arrival 23 days late; one that orders on EVN-6 places it correctly but, if run in real time, sees it only on 4 January. The patient left the ED long ago: unless the A03 discharge (with its own EVN-6) is back-entered in the same batch, a census replay shows Mr Brandt in ED22 from 4 January onwards. The visit number 3104471196 may be a downtime-block number that is later linked or merged to his existing record.

**What back-entry does to metrics:**

| Metric | Distortion | Handling |
|---|---|---|
| ED door-to-provider, length of stay | If arrival is back-entered and provider time is not (or set to entry time), intervals of days appear; if neither is set, intervals of zero | Exclude the downtime window plus a margin from benchmarks; annotate dashboards |
| Census and occupancy | Discharges back-entered late inflate census; missing transfers leave phantom patients | Reconcile against a physical bed count taken at recovery; seed replay from a snapshot after recovery |
| Barcode medication administration compliance | Paper administrations count as unscanned, so compliance collapses | Report downtime separately |
| Lab turnaround time | Results phoned during downtime, entered later: turnaround looks like days | Use OBR-7 (collection) and the documented result time (OBR-22, if the lab sets it to the original verification time), not interface receipt or MSH-7 |
| Throughput (admissions, cases) | Volume dips, then a spike on back-entry days | Attribute by event time, not by load date |
| Quality and core measures | Abstraction from paper; some measures become unmeasurable for the window | Many programmes allow exceptions for documented extraordinary circumstances (check the specific programme) |
| Revenue cycle | Charges back-entered late; discharged-not-final-billed balloons; claims stall | Track days in accounts receivable separately for the event |
| Security analytics | Bulk record access by back-entry teams looks like snooping; many logons from new workstations | Allow-list back-entry teams and windows in privacy monitoring |

**Duplicate records.** Downtime registration creates duplicate MRNs when an existing patient is registered under a downtime number. Weeks later the health-information-management team merges them (ADT A40 or equivalent). Any analysis keyed on MRN double-counts until the merge, and history moves at the merge.

**Detecting back-entry in a feed** (pseudo-logic, any tool): compute lag = MSH-7 minus EVN-6 for each ADT message; plot the share of messages with lag over 60 minutes by hour. Normal operation shows a small tail (late documentation); a recovery shows a wall. In Splunk, with fields already extracted (index, sourcetype and field names here are illustrative; see `splunk-mapping.md`):

```
index=kv_phi_hl7 sourcetype=hl7:v2 msg_type=ADT
| eval lag_min=round((_time-event_time)/60,0)
| eval backentered=if(lag_min>60,1,0)
| timechart span=1h sum(backentered) AS late count AS total
```

Index, sourcetype and field names follow `splunk-mapping.md` section 3: `_time` is MSH-7 and `event_time` is EVN-6 (EVN-2 where EVN-6 is empty).

## 9. What goes quiet: reading an outage in every data source

| Source | During the outage | At recovery |
|---|---|---|
| HL7 v2 ADT and orders | Silence from the EHR; ancillary systems may queue outbound results | Flood; index time at release, MSH-7 at creation (queued) or at entry (back-entered); EVN-6 and OBR-7 days old |
| EHR audit log | Nothing, or only read-only environment access | Surge of access by back-entry staff; bulk chart opens |
| Badge and single sign-on | Badge taps fail or go to a local cache; workstations idle | Mass re-enrolment, password resets for every user |
| Directory (Windows security events) | Gap, or a burst of administrative actions by responders | Thousands of password resets, new service accounts, Kerberos keys rotated (krbtgt reset twice) |
| Dispensing cabinets | Override and temporary-patient transactions rise; profiles not updated | Reconciliation of temporary patients to real ones |
| Lab information system | May run locally; prints results; outbound queue grows | Result flood; duplicate results if also hand-entered |
| PACS (picture archiving and communication system) | Modalities store locally; no worklist (modality worklist down), so technologists type demographics by hand | Studies with mismatched demographics need reconciliation |
| Nurse call, RTLS (real-time location), monitors | Usually still working, as they run on separate systems; their integrations to the EHR stop | Gaps in charted vitals despite continuous monitoring |
| Phones and secure messaging | Unchanged, degraded or down depending on shared infrastructure | Return early |
| Claims and remittance (X12 837, 835) | Nothing leaves; at a clearinghouse outage, nothing leaves even though the EHR is fine | Batch surge, higher denial rates for late filing and missing authorisations |
| Ambulance and diversion data | Diversion hours and turned-away ambulances rise; neighbours' arrivals rise | Normalise |

**Two illustrative fingerprints** (formats are vendor-specific and not publicly standardised; these lines are illustrative, not a real product's syntax). The interface engine shows the gap and the flood on one channel:

```
2026-12-12T02:44:51-06:00 KVIE01 channel=LIS_ORU_IN state=ERROR dest=EHR msg="connection refused" queued=1
2026-12-12T06:00:00-06:00 KVIE01 channel=LIS_ORU_IN state=QUEUING queued=412 oldest=2026-12-12T02:44:51-06:00
2027-01-04T08:02:15-06:00 KVIE01 channel=LIS_ORU_IN state=STARTED queued=118734
2027-01-04T08:49:40-06:00 KVIE01 channel=LIS_ORU_IN state=RUNNING queued=0 sent_last_hour=118734
```

The dispensing cabinet shows the operational workaround that diversion analytics must not misread:

```
2026-12-12T07:14:22-06:00 ADC-4W-01 user=E108846 txn=REMOVE mode=CRITICAL_OVERRIDE patient=TEMP-4W-0007 item="morphine 2 mg/mL inj" qty=1
```

`TEMP-4W-0007` is a temporary patient created at the cabinet because the ADT feed is down; at recovery pharmacy links it to the real MRN. Exclude or annotate outage windows in diversion analytics (see `periop-ancillary-services.md`).

**The "quiet source" detection** is the most useful outage signal of all: for each source, alert when the event rate falls below a floor for its hour of week. A KVH interface that normally carries thousands of messages an hour going silent is detected faster by volume than by any security rule.

**Build a downtime calendar, then use it everywhere.** Every metric and detection in the skill should be able to join to one table of downtime windows. Derive it from the signals, then confirm with the incident record:

| Column | How to fill it |
|---|---|
| `system` | EHR, ADT interface, lab interface, PACS, cabinets, clearinghouse, and so on |
| `scope` | Facility and units affected (unit-by-unit cut-over makes this vary) |
| `start` | First hour the source falls below its volume floor, or the HICS activation time, whichever is earlier |
| `end_live` | First hour normal volume resumes for new activity |
| `end_backentry` | When the lag wall (MSH-7 minus EVN-6 over 60 minutes) falls back to its normal tail |
| `type` | Planned, unplanned technical, cyber, third-party |
| `margin` | Extra exclusion either side; a rule of thumb is one longest typical stay for the metric (for ED metrics a day; for inpatient census a week or a snapshot reseed) |

Why the margin: a patient who arrived just before the outage and left during it has a broken interval even though their arrival looks normal.

## 10. Incident command

Hospitals manage major incidents with HICS, a hospital adaptation of the national Incident Command System. A cyber incident runs two command structures that must talk: the hospital's HICS (patient care and operations) and the cyber incident response team (forensics, containment, recovery, often with outside counsel, a forensic firm and the cyber insurer).

| HICS role | Typically filled by | Cyber-specific job |
|---|---|---|
| Incident Commander | Administrator on call, then COO or CNO | Decides diversion, elective cancellations, whether to shut systems down |
| Operations Section | Nursing and clinical leaders | Downtime procedures, staffing runners, unit status |
| Planning Section | Emergency management, IT liaison | Situation reports, restoration timeline, documentation |
| Logistics Section | Supply chain, IT | Paper, printers, loaner devices, rebuilt workstations |
| Finance/Administration Section | Finance | Costs, overtime, insurance claim, cash flow (vital in a clearinghouse outage) |
| Public Information Officer | Communications | Media, staff and patient messaging; no attribution or ransom statements without counsel |
| Liaison Officer | Emergency management | EMS, regional healthcare coalition, neighbouring hospitals, law enforcement (FBI), state health department |
| Safety Officer | Patient safety or quality | Watches medication and identification errors; can stop a restore step |
| Technical Specialist (IT / cyber) | CIO, CISO or their delegate, advising the Incident Commander | The bridge between HICS and the cyber response team: what is down, what is safe to restore, expected timeline |

Typical rhythm: briefings every 4 to 12 hours, an operational period of 12 or 24 hours, and an incident action plan per period. Decisions to restore a system are made jointly: IT says it is clean, clinical leaders say the floor is ready to switch over.

## 11. Medical device security

Detail on device types and clinical engineering lives in `devices-nursecall-rtls.md`; the security view:

- **Inventory first.** Clinical engineering's CMMS (computerised maintenance management system) knows the asset and its location; IT knows the IP address. Joining them is a project in itself. Medical-device security platforms identify devices passively from network traffic and map them to risk.
- **Patching is shared.** The manufacturer must validate patches; the hospital applies them. MDS2 (Manufacturer Disclosure Statement for Medical Device Security) forms and SBOMs (software bills of materials) tell the hospital what is inside.
- **Compensating controls:** segment device VLANs, allow only expected flows (monitor to central station, pump to pump server, modality to PACS), block internet, control vendor remote access.
- **Ransomware hits devices indirectly.** Encrypted Windows workstations attached to modalities, encrypted servers (pump server, PACS, lab middleware) and a shut-down network stop devices from being useful even when the device itself is fine.
- **Internet-exposed imaging servers** (DICOM on the public internet) have repeatedly exposed millions of images; scanning external exposure for DICOM and web PACS viewers is a cheap check.

## 12. Rules and frameworks

| Rule or framework | What it requires or offers | Note |
|---|---|---|
| HIPAA Security Rule (45 CFR Part 164, Subpart C) | Risk analysis, safeguards, audit controls, contingency plan (data backup, disaster recovery, emergency-mode operation) | Proposed update of January 2025 is not final (non-binding target July 2027); see `audit-identity-privacy.md` |
| HIPAA Breach Notification Rule (45 CFR 164.400-414) | Individuals: without unreasonable delay, at most 60 days after discovery. HHS: within the same 60 days if 500 or more affected; breaches under 500 logged and reported within 60 days of year-end. Media: if more than 500 residents of one state or jurisdiction | OCR ransomware fact sheet (July 2016): encryption of PHI by ransomware is presumed a breach unless a documented risk assessment shows a low probability of compromise |
| HITECH "recognized security practices" (Public Law 116-321, January 2021) | OCR must consider whether recognised practices (for example 405(d) HICP or the NIST framework) were in place for the prior 12 months when setting penalties and audits | Why CISOs document HICP alignment |
| HHS HPH (healthcare and public health) Cybersecurity Performance Goals | Voluntary. Ten essential goals: mitigate known vulnerabilities, email security, multifactor authentication, basic cybersecurity training, strong encryption, revoke credentials for departing workforce, basic incident planning and preparedness, unique credentials, separate user and privileged accounts, vendor/supplier cybersecurity requirements. Ten enhanced goals: asset inventory, third-party vulnerability disclosure, third-party incident reporting, cybersecurity testing, cybersecurity mitigation, detect and respond to relevant threats and TTPs (tactics, techniques and procedures), network segmentation, centralized log collection, centralized incident planning and preparedness, configuration management | Published January 2024 (HHS cyber gateway) |
| HICP (Health Industry Cybersecurity Practices), 405(d) programme | Five top threats (social engineering, ransomware, loss or theft of equipment or data, insider loss, attacks on connected medical devices) and ten practices: email protection, endpoint protection, access management, data protection and loss prevention, asset management, network management, vulnerability management, security operations centre and incident response, network-connected medical devices, cybersecurity oversight and governance; sized for small, medium and large organisations | Produced by HHS with industry under section 405(d) of the Cybersecurity Act of 2015 |
| FDA section 524B, FD&C Act | "Cyber devices" submitted for premarket review must include a postmarket vulnerability plan (including coordinated disclosure), an SBOM and evidence of secure design with updates and patches | In force for submissions from 29 March 2023; FDA began refusing deficient submissions from 1 October 2023 |
| Joint Commission Sentinel Event Alert 67 | Preserving patient safety after a cyberattack: downtime planning, training, drills, recovery | Issued 15 August 2023 |
| NIST Cybersecurity Framework 2.0 | Govern, identify, protect, detect, respond, recover | Common board-level structure |
| CMS emergency preparedness rule (42 CFR 482.15) | Hospitals must have an all-hazards risk assessment, emergency plan, communication plan and training, and run two exercises a year (one full-scale or functional) | Cyber is commonly one of the hazards; not a cyber-specific rule. A multi-day downtime exercise can count as one of the two |
| State laws and SEC rules | State breach laws; public companies disclose material incidents (Form 8-K, Item 1.05) | Non-profit hospitals are not SEC filers; their bond disclosures may apply |
| Outside the US | UK: NHS Data Security and Protection Toolkit, NIS regulations; EU: NIS2 Directive covers healthcare | Mention only where the answer changes |

## 13. Detection ideas by data source

| Source | Healthcare-specific detections |
|---|---|
| VPN, Citrix or remote gateway | Logon to remote access without MFA; account never used remotely before; impossible travel; session token reuse from two IPs (edge-device hijack); vendor accounts outside contracted window |
| Directory (Windows security events 4624, 4625, 4720, 4728, 4732, 4769) | Privileged group additions; new admin accounts; service-account logons interactively; Kerberos service-ticket requests (4769) for many service accounts with RC4 encryption, ticket encryption type 0x17 (ticket harvesting, "Kerberoasting"); clinical generic accounts used off their kiosk |
| Single sign-on and badge (Imprivata-style) | Badge taps in two buildings minutes apart; PIN failures across many workstations; tap-in at a unit the person is not scheduled for (pair with staffing) |
| Help desk and identity management | Password reset plus MFA enrolment for the same account within minutes, followed by remote logon (the 2024 social-engineering pattern) |
| Email | Lookalike vendor domains; requests to change bank details for payroll or vendors; new forwarding rules |
| Endpoint (EDR) | Remote-management tools appearing on servers; backup deletion commands; security tool tampering; mass file renames. Measure the coverage gap: devices that cannot run agents |
| Network (firewall, NetFlow, DNS) | East-west scanning from a workstation; medical-device VLAN talking to the internet or to an unusual peer; large outbound transfers at night; new DNS domains from servers |
| Medical-device security platform | New device type on a clinical VLAN; device using a protocol it never used; known-vulnerable firmware reachable from user VLANs |
| Privileged and vendor remote access | Sessions without a ticket; sessions on clinical systems during their planned downtime freeze |
| EHR audit | Bulk record access, report exports, activity by terminated or dormant accounts (owned by `audit-identity-privacy.md`) |
| Clinical data warehouse and reporting servers | Large queries or exports from accounts outside the analytics team |
| Backups | Retention changes, deletion of restore points, backup admin logons from new hosts |
| Interface engine (`KVIE`) | Channel stopped or queue depth rising (availability); new outbound destination; message volume to an external endpoint rising (exfiltration through a legitimate channel) |
| Patient portal | Credential stuffing (many accounts, few attempts each); proxy access added then used; demographic changes to divert statements |
| Prescribing (EPCS, electronic prescribing of controlled substances) | Prescriptions from a provider account outside their clinic hours or location |
| Building systems | Building automation on the corporate network; HVAC or power alarms correlated with IT events |

For a Splunk-based workshop, map these to the CIM (Common Information Model) data models Authentication, Change, Endpoint, Network_Traffic, Network_Resolution, Email and Intrusion_Detection; source-specific sourcetypes and add-ons belong to `splunk-mapping.md`.

**Tune for hospitals:** suppress or annotate known downtime and back-entry windows; route nothing to clinicians; expect shift-change logon storms at 06:30-07:30 and 18:30-19:30 (rule of thumb for 12-hour nursing shifts); treat generic kiosk accounts as shared, not as one person.

## 14. Resilience and clinical-impact framing

**Tie each asset to a clinical service.** A server matters because it carries lab results for the ED, not because it is "tier 1". Typical recovery-time objectives as hospitals set them (rule of thumb, varies widely):

| Tier | Examples | Typical RTO (recovery-time objective) |
|---|---|---|
| Life-critical, local | Monitors, ventilators, pumps (run without the network) | Not network-dependent: protect from shutdown |
| Clinical core | EHR, ADT, identity, lab interface, PACS, pharmacy, blood bank | Hours; downtime procedures cover the gap |
| Clinical support | Nurse call integration, RTLS, dictation, scheduling | One to three days |
| Business | Revenue cycle, claims, payroll, supply chain | Days, but cash runs out in weeks; payroll has a hard date |

**Resilience practices:** downtime drills (tabletop and live, including a multi-week scenario); immutable or offline backups with tested restores of the EHR, directory and interface engine; network segmentation, starting with clinical devices and backups; MFA on all remote access and email, phishing-resistant for administrators; vendor access brokered and recorded; a third-party map that names single points of failure (clearinghouse, lab, pharmacy wholesaler, staffing agency); pre-arranged alternative clearinghouses; regional mutual aid through healthcare coalitions; cyber insurance, whose questionnaires now require MFA, EDR and offline backups.

**Speak the leaders' language:** "a four-week EHR outage at KVMC would put about 46 weekday surgical cases a day at risk, put stroke and STEMI on diversion and delay about USD <n> million of claims a week" is a board-level statement; "critical CVE on 300 hosts" is not. Compute `<n>` from the site's own data (average daily total of CLM-02, total claim charge, in outbound 837 files, times seven) rather than inventing it; charges are not cash, so say "charges delayed", not "revenue lost".

## 15. Data sources and logs

| Source | What it records | Message or event and key fields | Owner | Freshness |
|---|---|---|---|---|
| HL7 v2 feeds through `KVIE` | Clinical events | ADT, ORM/OML, ORU; MSH-7, EVN-2, EVN-6, OBR-7, PID-3, PV1-19 | Integration team | Real time; queued in outages |
| Interface engine logs | Channel status, queue depth, errors | Per-channel counts, connection state, NAKs (negative acknowledgements) | Integration team | Real time |
| Windows security events | Logons, account and group changes, Kerberos | Event ID, account, source host, logon type | IT infrastructure, SOC | Seconds to minutes |
| Remote access gateway | Remote sessions | User, source IP, MFA result, session ID | Network team | Real time |
| SSO and badge | Workstation tap-ins | Badge, user, workstation, result | Identity team | Real time |
| EDR | Process, file, network activity on endpoints | Host, process, command line, hash | SOC | Real time |
| Firewall, NetFlow, DNS | Network flows, queries | Source, destination, port, bytes, query | Network team | Real time |
| Medical-device security platform | Device identity, flows, risk | Device type, VLAN, firmware, alerts | Clinical engineering with security | Near real time |
| Backup console | Jobs, retention, deletions | Job, result, admin account | Infrastructure | Minutes |
| Business-continuity PC push log | Last report push per unit | Unit, report, time, status | EHR team | Hourly to four-hourly |
| Diversion and EMS logs | Diversion start, end, reason | Facility, service, times | Emergency department, regional EMS | Manual, minutes to hours |
| HICS documentation | Decisions, situation reports | Forms, logs (paper or software) | Emergency management | Per operational period |

## 16. Metrics and benchmarks

| Metric | Definition | Computed from | Typical value or benchmark | Source |
|---|---|---|---|---|
| Unplanned EHR downtime minutes | Minutes the production EHR is unavailable to clinicians, by cause | Monitoring, incident tickets | Target near zero; a ransomware event adds weeks | Rule of thumb |
| Business-continuity freshness | Age of the last successful report push per unit | Push log | Under the push interval (often 1 to 4 hours) | Rule of thumb |
| Downtime drill frequency | Drills per year by unit, including live paper drills | Emergency management records | At least annually per unit (rule of thumb); CMS requires two all-hazards exercises a year per hospital, which a downtime scenario can fill | 42 CFR 482.15; rule of thumb |
| Back-entry lag | Share of messages with MSH-7 minus EVN-6 over 60 minutes | HL7 feed | Small tail normally; a wall after recovery | This file |
| MFA coverage | Share of remote access, email and privileged accounts enforced | Identity platform | 100% for remote and privileged | HHS Performance Goals |
| Patch latency | Days from release to install for internet-facing and critical assets | Vulnerability scanner | Days to a few weeks for known exploited flaws; the due dates in CISA's KEV (Known Exploited Vulnerabilities) catalogue, set for federal agencies, are a common yardstick | CISA KEV; rule of thumb |
| EDR coverage gap | Endpoints that cannot run an agent as a share of all networked assets | Asset inventory, device platform | Large in hospitals because of devices (rule of thumb) | Rule of thumb |
| Backup restore test | Successful timed restores of the EHR, directory and interface engine | Backup reports | Tested at least annually, with measured time | Rule of thumb |
| Phishing simulation click rate | Clicks over messages delivered | Simulation tool | Varies widely; trend matters more than level | Rule of thumb |
| Vendor access review | Vendor accounts reviewed in period over total | Access management | Quarterly review is common | Rule of thumb |
| Mean time to detect and respond | First malicious event to detection; detection to containment | Incident records | Track trend | Rule of thumb |
| Diversion hours | Hours each service is on diversion | Diversion log | Report by cause; cyber-caused diversion is a board metric | This file |

## 17. Pitfalls and realism rules

- **Treating a hospital like an office network.** Shutting down a network stops ICU charting; "isolate immediately" needs the incident commander.
- **Alerts that page clinicians.** Never. Route to the SOC and the IT on-call.
- **Ignoring clinical engineering.** They own the devices, the vendor relationships and the maintenance windows.
- **Ordering by load time.** Recovery floods make index time meaningless; use event time (EVN-6, then EVN-2) and look back past the outage.
- **Benchmarks across the outage.** Exclude downtime windows plus a margin, or label them; never report ED or lab turnaround for those weeks without a note.
- **Back-entry looks like snooping, overrides look like diversion.** Allow-list and annotate.
- **Duplicate patients.** Downtime numbers create duplicates until merged; expect A40 merges weeks later.
- **Realistic durations.** A ransomware EHR outage at a large system lasts weeks, not hours; planned downtime lasts hours.
- **Attribution.** Name a ransomware group only with a dated attribution; never state a ransom amount that was not disclosed.
- **The Düsseldorf case** was not established as a ransomware death; say so.
- **Dates of an incident.** Intrusion, detection, public disclosure and notification are different dates, often months apart (Change Healthcare: access with stolen credentials on 12 February 2024, encryption and disruption from 21 February, victim counts revised into July 2025). Say which one you mean.
- **Breach counts drift.** Victim counts are revised for a year or more and are not deduplicated across breaches; never add breaches to get "people affected".
- **"Read-only" is not "up".** A read-only EHR lets clinicians look but not order; workflows still run on paper, and nothing written then appears in the electronic data.
- **Third-party outages look like your own.** A flat line in claims or eligibility can be a clearinghouse event with every internal system healthy; check the vendor before opening a security incident.
- **Security alerts during downtime.** Responders create accounts, reset passwords and run tools that look malicious; keep a log of responder actions so detections can be tuned after the event instead of drowning the SOC.
- **Synthetic only.** Examples use KVMC conventions; never mimic a real hospital's ransom note or a real group's branding in a workshop.

## 18. Use-case seeds

1. "Are we in downtime anywhere right now?" (IT on-call, nursing supervisor): per-source volume floor by hour of week; interface queue depth.
2. "How stale is each unit's downtime report?" (emergency management): business-continuity push log age by unit.
3. "Which recovered data is back-entered?" (quality, analytics): HL7 lag MSH-7 minus EVN-6, by message type and unit.
4. "Clean our ED metrics after the outage" (ED director): exclusion windows driven by the downtime detection.
5. "Who reset passwords and enrolled MFA in the same hour?" (SOC lead): help-desk and identity logs joined to remote access.
6. "Which vendors accessed clinical systems outside their window?" (CISO, clinical engineering): privileged access and device platform.
7. "What would a clearinghouse outage cost us per day?" (CFO): daily claim value by clearinghouse from X12 837 volume.
8. "Which device VLANs talk to the internet?" (clinical engineering, network): firewall flows by VLAN tagged from device inventory.
9. "Did diversion at KVMC spill into KVN?" (system command centre): ambulance arrivals at neighbours during KVMC diversion.
10. "Run a tabletop: ransomware on a Saturday night" (emergency management): the timeline in section 6, with injects from the data sources.

## 19. Sources

Opened during review (December 2026):

- [HHS Cyber Gateway: HPH Cybersecurity Performance Goals](https://hhscyber.hhs.gov/cybersecurity-performance-goals.html) (goal names)

Relied on from search-result summaries only, not opened (facts drawn from them are attributed in the text and marked "reported" where they matter):

- Change Healthcare: [Healthcare Dive on the 192.7 million count](https://www.healthcaredive.com/news/change-healthcare-cyberattack-affects-190-million-unitedhealth/738351/); [TechTarget: victim count rises to 193 million](https://www.techtarget.com/healthtechsecurity/news/366628716/Change-Healthcare-data-breach-victim-count-rises-to-193-million); [Witty written testimony, Senate Finance, 1 May 2024](https://www.finance.senate.gov/imo/media/doc/0501_witty_testimony.pdf) (12 and 21 February dates); [Healthcare Dive on UnitedHealth 2024 results](https://www.healthcaredive.com/news/unitedhealth-unh-2024-record-revenue/737477/) (about USD 3.1 billion); [UnitedHealth Q1 2024 10-Q](https://www.sec.gov/Archives/edgar/data/731766/000073176624000155/unh-20240331.htm) and press on the Q2 report (funding over USD 9 billion)
- Ascension: [Healthcare Dive: breach affects 5.6 million](https://www.healthcaredive.com/news/ascension-cyberattack-data-breach-5-6-million/736167/); [Healthcare Finance News: EHR restored system-wide](https://www.healthcarefinancenews.com/news/ascension-restores-its-ehr-system-hospital-wide-after-ransomware-attack); [Infosecurity: employee downloaded malicious file](https://www.infosecurity-magazine.com/news/ascension-attack-employee/)
- Kettering Health: [cybersecurity incident FAQ](https://ketteringhealth.org/cybersecurity-incident-faq/); [TechTarget: system-wide outage](https://www.techtarget.com/HealthtechSecurity/news/366624205/Cyberattack-causes-system-wide-outage-at-Kettering-Health)
- CommonSpirit, Scripps, UVM: [HIPAA Journal: CommonSpirit raises estimate to USD 160 million](https://www.hipaajournal.com/commonspirit-health-increases-ransomware-attack-cost-estimate-to-160-million/); [SecurityWeek: UVM reveals cause of 2020 attack](https://www.securityweek.com/hospital-network-reveals-cause-2020-cyberattack); [Becker's: attack cost UVM Health USD 65 million](https://www.beckershospitalreview.com/cybersecurity/ransomware-attack-cost-uvm-health-65m.html)
- Harm evidence: [McGlave, Neprash, Nikpay: Hacked to Pieces? (SSRN)](https://papers.ssrn.com/abstract=4579292); [STAT essay by the authors, November 2023](https://www.statnews.com/2023/11/17/hospital-ransomware-attack-patient-deaths-study/); [Marginal Revolution on the published version, January 2026](https://marginalrevolution.com/marginalrevolution/2026/01/the-effects-of-ransomware-attacks-on-hospitals-and-patients.html)
- Breach cost: [TechTarget on IBM 2025 (USD 7.42 million)](https://www.techtarget.com/healthtechsecurity/news/366628031/Healthcare-remains-costliest-industry-for-breaches-at-742M); [Becker's on IBM 2026 (USD 6.64 million)](https://beckershospitalreview.com/healthcare-information-technology/cybersecurity/healthcare-data-breaches-cost-6-64m-on-average-report)
- Synnovis: [NHS England: Synnovis cyber incident](https://www.england.nhs.uk/synnovis-cyber-incident/); [NHS England London update, 1 August 2024](https://www.england.nhs.uk/london/2024/08/01/update-on-cyber-incident-clinical-impact-in-south-east-london-thursday-1-august/)
- [Joint Commission: Sentinel Event Alert 67](https://jointcommission.org/resources/sentinel-event/sentinel-event-alert-newsletters/sentinel-event-alert-67-preserving-patient-safety-after-a-cyberattack) (issue date)

Other facts are stated from working knowledge and were not checked against a source. Named but not opened (look up before quoting detail): UK National Audit Office report on WannaCry (2018); PwC post-incident review for the HSE (December 2021); Neprash et al., JAMA Health Forum (2022); Dameff et al., JAMA Network Open (2023); 405(d) HICP; OCR ransomware fact sheet (2016); HHS HC3 help-desk social-engineering alert (2024); CISA/FBI advisories on Maui (2022) and Interlock (2025).
