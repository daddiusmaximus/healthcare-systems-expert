---
tags: [skill-creator]
max_turns: 30
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

We have HL7 ADT from a hospital's interface engine landing in Splunk: index=hl7, sourcetype=hl7:adt, one event per message, raw pipe-delimited text, no field extractions set up yet. The ED director wants a boarding dashboard: how many admitted patients are stuck in the ED right now, and total boarding hours per day for the last 30 days.

Write me the SPL, including how to pull the fields I need out of the segments, and tell me which assumptions about their feed I have to confirm with the interface team first.

Save it as boarding-spl.md.
