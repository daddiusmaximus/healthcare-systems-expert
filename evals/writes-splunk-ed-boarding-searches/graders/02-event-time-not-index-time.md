---
type: llm
focus: trace
weight: 1
---

boarding-spl.md computes durations from the event time in the message (EVN-6, falling back to EVN-2) and not from Splunk's _time, index time or MSH-7 alone, or it explicitly sets _time from EVN-6.
