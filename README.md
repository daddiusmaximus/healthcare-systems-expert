# healthcare-systems-expert

An Agent Skill for Claude that knows how hospitals run and how to read the data they emit.

Use it when a task touches a hospital or health system:

- **Explain the floor.** Emergency department flow, the waiting room, triage, boarding, bed capacity, discharge, operating rooms, lab, imaging, pharmacy, staffing: who does what, in which system, in what order, and what goes wrong.
- **Read the data.** HL7 v2 messages (ADT, orders, results), FHIR, DICOM, X12 claims, EHR audit and access logs, interface-engine logs, device alarms, nurse call and location events.
- **Design with it.** Use cases, workshops, demos, dashboards, detections and realistic synthetic data that hospital staff would accept as real.
- **Map it to Splunk.** How each hospital data source lands in Splunk (ingestion paths, sourcetypes, index design and PHI controls, HL7 field extraction) and SPL recipes for the waiting-room census, door-to-room, boarding hours, interface silence, dispensing-cabinet anomalies and access audits.

Its worked example is the question "is the waiting room busy?": what to measure, how to rebuild the answer from an ADT feed, and everything that makes a naive count wrong.

## What is inside

| Path | Contents |
|---|---|
| `healthcare-systems-expert/SKILL.md` | The entry point: mental model, a routing table from question to reference, the waiting-room example, how to design a use case, guardrails |
| `healthcare-systems-expert/references/` | 17 reference files: hospital operations, ED flow, inpatient flow, perioperative and ancillary services, devices and nurse call, the health-IT landscape, HL7 v2 (reference and workflows), FHIR/DICOM/X12, audit and privacy, cybersecurity and downtime, use-case design, a use-case catalogue, sample logs, a glossary with KPIs, a Splunk mapping, and a fictional reference hospital |
| `healthcare-systems-expert/scripts/` | Four Python scripts (standard library only): decode HL7 v2 messages field by field, and replay an ADT feed into a census, a patient journey or an ED flow summary |
| `evals/` | Three test cases in the layout `claude plugin eval` reads |

## Install

**Claude Code.** Copy the skill folder into your personal skills folder and start a new session:

```
git clone https://github.com/daddiusmaximus/healthcare-systems-expert.git
mkdir -p ~/.claude/skills
cp -r healthcare-systems-expert/healthcare-systems-expert ~/.claude/skills/
```

On Windows PowerShell, replace the last two lines with:

```
New-Item -ItemType Directory -Force $HOME\.claude\skills
Copy-Item -Recurse healthcare-systems-expert\healthcare-systems-expert $HOME\.claude\skills\
```

**Claude web or desktop app.** Zip the inner `healthcare-systems-expert` folder (the one that holds `SKILL.md`) and upload it under Settings, Capabilities, Skills. Menu names can differ by version.

**Check it.** `python ~/.claude/skills/healthcare-systems-expert/scripts/selftest.py` prints `PASS (46 checks)`. The scripts need Python 3.9 or later and no packages. The reference files need nothing to run.

## Try it

- "Here is an ADT extract. Where was this patient at 15:10, how long did they wait, and how long did they board?"
- "Design a use case for 'is the ED waiting room busy?' for a 400-bed hospital that has an HL7 ADT feed."
- "Explain this HL7 message and tell me what happened on the floor."

## Limits

- **Operations, not advice.** This is operational knowledge. It is not clinical, legal or compliance advice.
- **Not expert-reviewed.** The content was drafted and reviewed with AI assistance and checked against public sources where the files say so. No human domain expert has reviewed it. Items that could not be confirmed are marked *(unverified)*, practitioner heuristics are marked *rule of thumb*, and vendor-specific log formats are marked *illustrative*.
- **Dated and US-centred.** Regulations, measures and product names are as of December 2026 and describe US practice.
- **Everything is fictional.** Every patient, staff member, identifier, message and log line is invented and belongs to one fictional hospital. Do not use real patient data with the examples.
- **The SPL is untested.** No search in it has been run on a live Splunk instance. Test it before relying on it.

## Trademarks and third-party terminologies

This is an independent project. It is not affiliated with, sponsored by or endorsed by any company, vendor or standards body named in it. Product and company names are the trademarks of their owners and appear only to describe how hospital systems work.

- HL7 and FHIR are registered trademarks of Health Level Seven International. DICOM is a registered trademark of the National Electrical Manufacturers Association.
- This material contains content from LOINC (https://loinc.org). LOINC is copyright Regenstrief Institute, Inc. and the Logical Observation Identifiers Names and Codes (LOINC) Committee, and is available at no cost under the licence at https://loinc.org/license. LOINC is a registered United States trademark of Regenstrief Institute, Inc.
- SNOMED CT is a registered trademark of SNOMED International. CPT is a registered trademark of the American Medical Association. UB-04 codes are maintained by the National Uniform Billing Committee. X12 code lists are maintained by X12.
- A few example codes from these systems appear for illustration only. Using the code systems themselves is subject to their owners' licences.

## Licence

MIT. See [LICENSE](LICENSE).
