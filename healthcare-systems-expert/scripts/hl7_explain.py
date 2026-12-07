#!/usr/bin/env python3
"""hl7_explain.py - explain HL7 v2 messages field by field.

What it does
------------
* Reads one or more files, or standard input. Several messages per file, MLLP framing, CR / LF /
  CR+LF line endings and batch wrappers are all accepted (see ``hl7v2.py``).
* Default output, per message: what happened on the floor in one sentence, warnings, then every
  populated field with its number, name, data type, raw value and the decoded meaning of coded
  values. Locations, identifiers, names and coded elements are broken into named components.
* ``--json``: the same as structured data. ``--summary``: one line per message (event time,
  message time, trigger event, patient identifier, visit number, patient class, location, and
  what changed since the previous message for the same visit in this input).
* ``--fields PV1-3.1,PV1-3.2,PID-3.1``: extract chosen fields as CSV.
* Filters: ``--event A04,A08`` (trigger event), ``--type ADT,ORU`` (message code), ``--max N``.
* ``--deid`` (with optional ``--key``) scrubs identities before anything is printed (see the
  limits in ``hl7v2.deidentify``: a convenience for demos and triage, not certified
  de-identification).
* Warnings: unknown and Z-segments (site-specific), non-production processing ID (MSH-11),
  timestamps without a time-zone offset, event time far from message time, likely test patients
  (surname ZZTEST), duplicate message control IDs, non-default delimiters, parse problems.

What it does not do
-------------------
* It does not validate message structure or conformance profiles, and it does not know a
  site's Z-segment layout or local code values: user-defined tables are labelled as such.
* Field meanings come from ``references/hl7v2-reference.md`` (v2.5.1 names); fields the reference
  does not cover are shown as "(not in this tool's dictionary)" with their raw value.
* It never modifies its input files.

Standard library only (Python 3.9+). All example data is synthetic.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import sys
from typing import Dict, List, Optional, Sequence, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hl7v2  # noqa: E402

EXAMPLES = """examples:
  python hl7_explain.py message.hl7                      annotated explanation
  python hl7_explain.py feed.hl7 --summary               one line per message
  python hl7_explain.py feed.hl7 --event A02,A08 --summary
  python hl7_explain.py feed.hl7 --fields MSH-7,MSH-9.2,PID-3.1,PV1-2,PV1-3.1,PV1-3.2 > out.csv
  python hl7_explain.py feed.hl7 --json --max 5
  python hl7_explain.py feed.hl7 --deid --key my-demo-key --summary
  type message.hl7 | python hl7_explain.py -            (read standard input)
"""

TIME_FIELDS_TO_CHECK = ("MSH-7", "EVN-2", "EVN-6", "PV1-44", "PV1-45", "OBR-7", "OBR-22", "OBX-14")


# ---------------------------------------------------------------------------
# Warnings
# ---------------------------------------------------------------------------

def message_warnings(msg: hl7v2.Message, seen: Dict[Tuple[str, str, str], int], lag_minutes: float,
                     test_surnames: Sequence[str]) -> List[str]:
    w: List[str] = list(msg.issues)
    for seg in msg.segments:
        if seg.id.startswith("Z"):
            w.append("%s is a Z-segment: site-specific, layout defined only in the site's interface specification" % seg.id)
        elif seg.id not in hl7v2.SEGMENT_NAMES:
            w.append("%s is not covered by this tool's dictionary: fields shown raw" % seg.id)
    pid = msg.processing_id
    if pid and pid != "P":
        w.append("MSH-11 processing ID %s: not production traffic" % hl7v2.describe_code("0103", pid, with_note=False))
    elif not pid and msg.message_code:
        w.append("MSH-11 processing ID is empty")
    no_off = []
    for f in TIME_FIELDS_TO_CHECK:
        if msg.has(f[:3]):
            ts = hl7v2.parse_ts(msg.get(f + ".1"))
            if ts is not None and not ts.has_offset and ts.precision not in ("year", "month", "day"):
                no_off.append(f)
            elif ts is None and msg.get(f + ".1") not in ("", hl7v2.NULL):
                w.append("%s is not a valid timestamp: %r" % (f, msg.get(f + ".1")))
    if no_off:
        w.append("timestamps without a time-zone offset (sender's local time assumed): %s" % ", ".join(no_off))
    et, src = hl7v2.event_time(msg, ("EVN-6", "EVN-2"))
    mt = hl7v2.message_time(msg)
    if et is not None and mt is not None:
        # a timestamp without an offset is read in the other one's offset (same sender, same zone)
        assume = et.offset_minutes if et.has_offset else (mt.offset_minutes if mt.has_offset else 0)
        lag = (mt.aware(assume) - et.aware(assume)).total_seconds() / 60.0
        if lag > lag_minutes:
            w.append("event time (%s) is %.0f min before the message time: back-dated entry or replay after downtime" % (src, lag))
        elif lag < -1:
            w.append("event time (%s) is %.0f min after the message time: clock skew or future-dated entry" % (src, -lag))
    if hl7v2.is_test_patient(msg, test_surnames):
        w.append("likely test patient (surname %s)" % msg.get("PID-5.1"))
    key = msg.dedup_key()
    if key[2]:
        if key in seen:
            w.append("duplicate message control ID %s (same as message %d): likely a resend" % (key[2], seen[key]))
        else:
            seen[key] = msg.index
    elif msg.message_code:
        w.append("MSH-10 message control ID is empty: duplicates cannot be detected")
    if any(raw == hl7v2.NULL for s in msg.segments for raw in s.fields[1:]):
        w.append('explicit null "" present: a receiver should delete the stored value for that field')
    return w


# ---------------------------------------------------------------------------
# Field explanation
# ---------------------------------------------------------------------------

def _meaning(dtype: str, table: Optional[str], value: str) -> Optional[str]:
    if value == hl7v2.NULL:
        return 'explicit null "": delete the stored value'
    if not value:
        return None
    if table:
        return hl7v2.describe_code(table, value)
    if dtype in hl7v2.TIME_TYPES:
        ts = hl7v2.parse_ts(value)
        return ts.human() if ts else "not a valid timestamp"
    return None


def explain_field(msg: hl7v2.Message, seg: hl7v2.Segment, occ: int, n: int) -> Optional[dict]:
    raw = seg.field_raw(n)
    if raw is None or raw == "":
        return None
    d = msg.delims
    name, dtype, table = hl7v2.field_info(seg.id, n)
    fid = "%s-%d" % (seg.id, n)
    entry = {"field": fid, "segment_occurrence": occ, "name": name, "type": dtype, "raw": raw}
    if seg.id in ("MSH", "FHS", "BHS") and n in (1, 2):
        entry["value"] = raw
        return entry
    if raw == hl7v2.NULL:
        entry["value"] = raw
        entry["meaning"] = 'explicit null "": delete the stored value'
        return entry
    if seg.id == "OBX" and n == 5:
        vt = (seg.field_raw(2) or "").split(d.component)[0]
        dtype = vt or "ST"
        entry["type"] = "%s (from OBX-2)" % dtype
    comp_names = hl7v2.DATATYPE_COMPONENTS.get(dtype, [])
    reps = raw.split(d.repetition)
    rep_entries = []
    for r_i, rep in enumerate(reps, start=1):
        comps = rep.split(d.component)
        if len(comps) == 1 and d.subcomponent not in rep:
            value = hl7v2.decode_escapes(rep, d)
            first_table = table or hl7v2.COMPONENT_TABLES.get((dtype, 1))
            re_ = {"rep": r_i, "value": value}
            m = _meaning(dtype, first_table, value)
            if m:
                re_["meaning"] = m
            rep_entries.append(re_)
            continue
        comp_entries = []
        for c_i, comp in enumerate(comps, start=1):
            if comp == "":
                continue
            cname = comp_names[c_i - 1] if c_i - 1 < len(comp_names) and comp_names[c_i - 1] else "component %d" % c_i
            ce = {"n": c_i, "name": cname}
            if d.subcomponent in comp:
                subs = comp.split(d.subcomponent)
                ce["value"] = comp
                ce["subcomponents"] = [hl7v2.decode_escapes(s, d) for s in subs]
            else:
                ce["value"] = hl7v2.decode_escapes(comp, d)
                ctable = hl7v2.COMPONENT_TABLES.get((dtype, c_i))
                if ctable is None and c_i == 1 and table and dtype in ("CE", "CWE", "CNE", "PT", "FC", "DLD", "IS", "ID"):
                    ctable = table
                ctype = "TS" if (dtype == "TS" and c_i == 1) or \
                    (dtype in ("TQ",) and c_i in (4, 5)) or (dtype == "DR" and c_i in (1, 2)) or \
                    (dtype == "CX" and c_i in (7, 8)) else ""
                m = _meaning(ctype, ctable, ce["value"])
                if m:
                    ce["meaning"] = m
            comp_entries.append(ce)
        rep_entries.append({"rep": r_i, "components": comp_entries})
    entry["repetitions"] = rep_entries
    if len(rep_entries) == 1 and "value" in rep_entries[0]:
        entry["value"] = rep_entries[0]["value"]
        if "meaning" in rep_entries[0]:
            entry["meaning"] = rep_entries[0]["meaning"]
    return entry


def explain_message(msg: hl7v2.Message, warnings: List[str], original: Optional[hl7v2.Message] = None) -> dict:
    counts: Dict[str, int] = {}
    segs = []
    for seg in msg.segments:
        counts[seg.id] = counts.get(seg.id, 0) + 1
        occ = counts[seg.id]
        fields = [e for e in (explain_field(msg, seg, occ, n) for n in range(1, len(seg.fields))) if e]
        segs.append({"id": seg.id, "occurrence": occ,
                     "name": "site-defined Z-segment" if seg.id.startswith("Z") else hl7v2.SEGMENT_NAMES.get(seg.id, "(unknown segment)"),
                     "fields": fields})
    return {
        "index": msg.index, "source": msg.source, "line": msg.line_no,
        "message_type": msg.message_code, "trigger_event": msg.trigger,
        "event_name": hl7v2.EVENT_NAMES.get(msg.trigger, ""), "structure": msg.structure,
        "control_id": msg.control_id, "version": msg.version, "processing_id": msg.processing_id,
        "description": hl7v2.describe_event(msg), "warnings": warnings, "segments": segs,
    }


def render_text(info: dict) -> str:
    L = ["=== Message %d (%s, line %s): %s%s%s  control ID %s  version %s" % (
        info["index"], info["source"] or "input", info["line"], info["message_type"] or "?",
        ("^" + info["trigger_event"]) if info["trigger_event"] else "",
        (" (%s)" % info["structure"]) if info["structure"] else "", info["control_id"] or "-", info["version"] or "-")]
    L.append(info["description"])
    if info["warnings"]:
        L.append("Warnings:")
        L.extend("  - " + w for w in info["warnings"])
    for s in info["segments"]:
        L.append("%s%s  %s" % (s["id"], ("[%d]" % s["occurrence"]) if s["occurrence"] > 1 else "", s["name"]))
        for f in s["fields"]:
            t = (" [%s]" % f["type"]) if f["type"] else ""
            L.append("  %-7s %s%s: %s" % (f["field"], f["name"], t, f["raw"]))
            if "meaning" in f:
                L.append("          -> %s" % f["meaning"])
            elif "value" in f and f["value"] != f["raw"]:
                L.append("          -> decoded: %r" % f["value"])
            reps = f.get("repetitions", [])
            for r in reps:
                if "components" not in r:
                    if len(reps) > 1:
                        L.append("          [%d] %s%s" % (r["rep"], r["value"], ("  -> " + r["meaning"]) if r.get("meaning") else ""))
                    continue
                prefix = ("[%d]" % r["rep"]) if len(reps) > 1 else ""
                for c in r["components"]:
                    line = "          %s.%d %s = %s" % (prefix, c["n"], c["name"], c["value"])
                    if c.get("subcomponents"):
                        line += "  (subcomponents: %s)" % " | ".join(c["subcomponents"])
                    if c.get("meaning"):
                        line += "  -> " + c["meaning"]
                    L.append(line)
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------------------
# Summary lines
# ---------------------------------------------------------------------------

SUMMARY_COLUMNS = ["msg", "event_time", "message_time", "trigger", "patient_id", "visit", "class", "location", "change"]


def summary_row(msg: hl7v2.Message, last: Dict[str, dict]) -> List[str]:
    et, _src = hl7v2.event_time(msg)
    mt = hl7v2.message_time(msg)
    f = hl7v2.adt_fields(msg) if msg.has("PID") or msg.has("PV1") else {}
    visit = f.get("visit", "") if f else ""
    key = visit or (f.get("account") if f else "") or (f.get("mrn") if f else "")
    loc = hl7v2.format_location(msg) if msg.has("PV1") else ""
    change = ""
    if msg.message_code == "ADT" and key:
        prev = last.get(key)
        cur = {"class": f["class"], "location": loc}
        trig = msg.trigger
        if trig in ("A03",):
            change = "discharged" + ((" (disposition %s)" % f["disposition"]) if f["disposition"] else "")
        elif trig == "A11":
            change = "registration cancelled"
        elif trig == "A13":
            change = "discharge cancelled"
        elif trig == "A12":
            change = "transfer cancelled"
        elif trig == "A40":
            change = "merged %s into %s" % (msg.get("MRG-1.1") or "?", f["mrn"] or "?")
        if prev is None:
            change = change or "first message for this visit"
        else:
            diffs = []
            if loc and prev["location"] != loc:
                diffs.append("location %s -> %s" % (prev["location"] or "(none)", loc))
            if f["class"] and prev["class"] != f["class"]:
                diffs.append("class %s -> %s" % (prev["class"] or "(none)", f["class"]))
            change = "; ".join([x for x in [change] + diffs if x]) or "no tracked change"
        last[key] = {"class": f["class"] or (prev or {}).get("class", ""), "location": loc or (prev or {}).get("location", "")}
    elif msg.message_code != "ADT":
        change = hl7v2.describe_event(msg).split(": ", 1)[-1]
    return [str(msg.index), et.raw if et else "", mt.raw if mt else "", msg.type_label,
            f.get("mrn", "") if f else "", visit, f.get("class", "") if f else "", loc, change]


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="hl7_explain.py",
        description="Explain HL7 v2 messages: what happened, every populated field with its name, "
                    "components and decoded code values, plus warnings.",
        epilog=EXAMPLES, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("files", nargs="*", help="HL7 v2 files; '-' or nothing reads standard input")
    o = p.add_mutually_exclusive_group()
    o.add_argument("--json", action="store_true", help="structured JSON output")
    o.add_argument("--summary", action="store_true", help="one line per message")
    o.add_argument("--fields", help="comma-separated paths to extract as CSV, e.g. PV1-3.1,PV1-3.2,PID-3.1")
    p.add_argument("--event", help="only these trigger events (MSH-9.2), comma-separated, e.g. A04,A08")
    p.add_argument("--type", help="only these message types (MSH-9.1), comma-separated, e.g. ADT,ORU")
    p.add_argument("--max", type=int, help="stop after N messages have been output")
    p.add_argument("--deid", action="store_true", help="de-identify before output (convenience only, see hl7v2.deidentify)")
    p.add_argument("--key", help="secret key for --deid pseudonyms (default: random per run, so tokens do not match across runs)")
    p.add_argument("--lag-threshold", type=float, default=60.0, help="warn when event time is this many minutes before message time (default 60)")
    p.add_argument("--test-surname", default="ZZTEST", help="test-patient surnames, comma-separated (default ZZTEST)")
    p.add_argument("--no-warnings", action="store_true", help="do not print warnings")
    return p


def _csv_list(text: Optional[str]) -> List[str]:
    return [x.strip() for x in (text or "").split(",") if x.strip()]


def main(argv: Optional[Sequence[str]] = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # pragma: no cover
            pass
    parser = build_parser()
    a = parser.parse_args(argv)
    if a.max is not None and a.max < 1:
        parser.error("--max must be 1 or more")
    paths = _csv_list(a.fields)
    if a.fields is not None and not paths:
        parser.error("--fields needs at least one path")
    for p in paths:
        try:
            hl7v2.Message.parse_path(p)
        except ValueError as e:
            parser.error(str(e))
    if a.key and not a.deid:
        parser.error("--key only makes sense with --deid")
    events = set(_csv_list(a.event))
    types = set(_csv_list(a.type))
    surnames = _csv_list(a.test_surname)
    try:
        messages, input_issues = hl7v2.load_messages(a.files)
    except OSError as e:
        parser.error("cannot read input: %s" % e)
    if not messages:
        sys.stderr.write("hl7_explain.py: no HL7 messages found in the input (a message starts with a segment beginning MSH)\n")
        for i in input_issues:
            sys.stderr.write("  %s\n" % i)
        return 1
    key = None
    if a.deid:
        key, generated = hl7v2.make_key(a.key)
        if generated:
            sys.stderr.write("hl7_explain.py: --deid without --key: a random key is used, pseudonyms will differ on the next run\n")

    seen: Dict[Tuple[str, str, str], int] = {}
    last: Dict[str, dict] = {}
    infos = []
    rows = []
    out_count = 0
    for msg in messages:
        warnings = message_warnings(msg, seen, a.lag_threshold, surnames)
        if events and msg.trigger not in events:
            continue
        if types and msg.message_code not in types:
            continue
        shown = msg
        if a.deid:
            shown, _actions = hl7v2.deidentify(msg, key, surnames)
            warnings = [re.sub(r":\s*'.*'$", ": [excerpt hidden by --deid]", w) for w in warnings]
        if a.no_warnings:
            warnings = []
        if a.fields:
            rows.append([str(msg.index), msg.source] + [shown.get(p) for p in paths])
        elif a.summary:
            rows.append(summary_row(shown, last) + ["; ".join(warnings)])
        else:
            infos.append(explain_message(shown, warnings))
        out_count += 1
        if a.max and out_count >= a.max:
            break

    if a.fields or a.summary:
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n")
        if a.fields:
            w.writerow(["msg", "source"] + paths)
        else:
            w.writerow(SUMMARY_COLUMNS + ["warnings"])
        w.writerows(rows)
        sys.stdout.write(buf.getvalue())
    elif a.json:
        print(json.dumps({"input_issues": input_issues, "messages": infos}, indent=2))
    else:
        if input_issues and not a.no_warnings:
            sys.stdout.write("Input notes:\n" + "".join("  - %s\n" % i for i in input_issues) + "\n")
        sys.stdout.write("\n".join(render_text(i) for i in infos))
    if out_count == 0:
        sys.stderr.write("hl7_explain.py: no message matched the filters\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
