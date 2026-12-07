---
tags: [skill-creator]
max_turns: 30
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

I pulled the attached ADT extract (kvmc_adt_extract.hl7) off our interface engine. It covers a few ED patients at Kestrel Valley Medical Center starting on the afternoon of 6 December 2026. It is synthetic test data, so no privacy worries.

Walk me through what happened to the patient with MRN 40861937:
- where was he at 15:10 on 6 December?
- how long did he sit in the waiting room?
- after he was admitted, how long did he board in the ED before he got upstairs?
- when and how did the stay end, and what was the total length of stay?

Also tell me what in this feed I need to ignore or be careful with before I build a census off it. Save your answer as journey.md.

Input files: kvmc_adt_extract.hl7
