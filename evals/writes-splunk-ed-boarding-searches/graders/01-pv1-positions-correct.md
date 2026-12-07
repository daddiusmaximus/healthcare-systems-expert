---
type: llm
focus: trace
weight: 1
---

boarding-spl.md extracts patient class from PV1-2, assigned location from PV1-3 and visit number from PV1-19, and the extraction logic really lands on those positions (counting the segment name as position 0). An off-by-one extraction fails.
