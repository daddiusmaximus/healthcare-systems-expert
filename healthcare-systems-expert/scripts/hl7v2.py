r"""hl7v2.py - a small, dependency-free HL7 version 2 toolkit (shared library).

Part of the ``healthcare-systems-expert`` skill. Standard library only, Python 3.9+,
no network access. Used by ``hl7_explain.py``, ``adt_census.py`` and ``selftest.py``.

What it does
------------
* Splits text into HL7 v2 messages: strips MLLP framing (hex 0B at the start, hex 1C 0D at
  the end), accepts CR, LF or CR+LF as segment separators, accepts many messages per file
  (a new message starts at every segment beginning with ``MSH``), tolerates blank lines and
  ignores batch header and trailer segments (FHS, BHS, BTS, FTS).
* Parses each message with the delimiters it declares in MSH-1 and MSH-2 and applies the
  MSH numbering rule: MSH-1 *is* the field separator and MSH-2 the encoding characters, so
  after ``line.split('|')`` index k is MSH-(k+1) and the message type is MSH-9.
* Path access: ``msg.get("PV1-3.1")``, ``msg.get("PID-3[2].1")``, ``msg.get("OBX[3]-5")``,
  ``msg.get("PID-3.4.1")`` (subcomponent). Segment occurrence, field repetition, component
  and subcomponent are all 1-based, as in the standard's notation.
* Decodes escape sequences (``\F\ \S\ \T\ \R\ \E\ \.br\ \H\ \N\ \Xhh\``) after splitting.
* Distinguishes an empty field (``||``: no information, keep what you have) from the
  explicit null (``|""|``: delete the stored value). See :meth:`Message.status`.
* Field-name dictionaries for the segments covered by ``references/hl7v2-reference.md`` and
  the code tables listed there, with each table marked HL7-defined or user-defined.
* :func:`describe_event`: one plain sentence saying what happened on the floor.
* :func:`deidentify`: a convenience scrubber for demos and triage (read its limits).

What it does not do
-------------------
* It does not validate a message against a message-structure grammar or a conformance
  profile, and does not group segments into order or result groups: segments are exposed
  in order, with repeats, and the caller decides what belongs to what.
* It does not know any site's Z-segment layout or local code values. User-defined tables
  (for example 0004 patient class, 0023 admit source, 0112 discharge disposition) are
  reported as "site-defined", never as one universal meaning.
* It does not read engine log formats: input must be raw HL7 v2 text (a vendor log prefix
  in front of ``MSH`` on the same line is stripped, with a warning).
* It has no MLLP listener and performs no I/O beyond reading the text it is given.

All example data in this skill is synthetic (Kestrel Valley Medical Center, fictional).
"""

from __future__ import annotations

import hashlib
import hmac
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

__all__ = [
    "Delimiters", "Segment", "Message", "HL7Time", "parse_messages", "read_inputs",
    "decode_escapes", "escape_text", "parse_ts", "parse_user_time", "describe_event",
    "deidentify", "field_name", "field_info", "decode_code", "describe_code",
    "SEGMENT_NAMES", "FIELDS", "DATATYPE_COMPONENTS", "CODE_TABLES", "EVENT_NAMES",
    "adt_fields", "patient_id", "visit_number", "account_number", "event_time",
    "message_time", "is_test_patient", "format_location", "DEFAULT_TIME_FIELDS",
]

DEFAULT_TIME_FIELDS = ("EVN-6", "EVN-2", "MSH-7")
DEFAULT_TEST_SURNAMES = ("ZZTEST",)
BATCH_SEGMENTS = {"FHS", "BHS", "BTS", "FTS"}
NULL = '""'  # the HL7 explicit null

_SEG_ID_RE = re.compile(r"^[A-Z][A-Z0-9]{2}$")
_PATH_RE = re.compile(
    r"^\s*([A-Z][A-Z0-9]{2})(?:\[(\d+)\])?"          # segment and occurrence
    r"(?:-(\d+)(?:\[(\d+)\])?"                         # field and repetition
    r"(?:\.(\d+)(?:\.(\d+))?)?)?\s*$"                  # component and subcomponent
)


# ---------------------------------------------------------------------------
# Delimiters, escapes
# ---------------------------------------------------------------------------

class Delimiters:
    """The five delimiters a message declares in MSH-1 and MSH-2."""

    __slots__ = ("field", "component", "repetition", "escape", "subcomponent", "truncation")

    def __init__(self, field: str = "|", encoding: str = "^~\\&"):
        self.field = field
        self.component = encoding[0] if len(encoding) > 0 else "^"
        self.repetition = encoding[1] if len(encoding) > 1 else "~"
        self.escape = encoding[2] if len(encoding) > 2 else "\\"
        self.subcomponent = encoding[3] if len(encoding) > 3 else "&"
        self.truncation = encoding[4] if len(encoding) > 4 else None  # v2.7 and later only

    @property
    def encoding(self) -> str:
        return self.component + self.repetition + self.escape + self.subcomponent + (self.truncation or "")

    def is_default(self) -> bool:
        return self.field == "|" and self.encoding[:4] == "^~\\&"

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return "Delimiters(%r, %r)" % (self.field, self.encoding)


_FORMAT_COMMANDS_NEWLINE = (".br", ".sp")
_FORMAT_COMMANDS_DROP = (".in", ".ti", ".ce", ".fi", ".nf", ".sk")


def _escape_value(seq: str, d: Delimiters) -> Optional[str]:
    """Return the replacement text for one escape sequence body, or None if unknown."""
    if seq == "F":
        return d.field
    if seq == "S":
        return d.component
    if seq == "T":
        return d.subcomponent
    if seq == "R":
        return d.repetition
    if seq == "E":
        return d.escape
    if seq == "P" and d.truncation:
        return d.truncation
    if seq in ("H", "N"):           # start / stop highlighting: no text
        return ""
    low = seq.lower()
    if low.startswith(_FORMAT_COMMANDS_NEWLINE):
        return "\n"
    if low.startswith(_FORMAT_COMMANDS_DROP):
        return ""
    if seq[:1] == "X" and len(seq) > 1:
        hexpart = seq[1:]
        if len(hexpart) % 2 == 0 and re.fullmatch(r"[0-9A-Fa-f]+", hexpart):
            raw = bytes.fromhex(hexpart)
            try:
                return raw.decode("utf-8")
            except UnicodeDecodeError:
                return raw.decode("latin-1")
        return None
    if seq[:1] in ("C", "M") and len(seq) > 1:  # character-set switches: no text of their own
        return ""
    return None  # \Z..\ (locally defined) and anything unknown: keep literally


def decode_escapes(text: str, d: Delimiters) -> str:
    """Decode HL7 escape sequences in an already-split value. Unknown sequences are kept."""
    esc = d.escape
    if not text or not esc or esc not in text:
        return text
    out: List[str] = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch == esc:
            j = text.find(esc, i + 1)
            if j == -1:            # unterminated escape: keep the rest literally
                out.append(text[i:])
                break
            rep = _escape_value(text[i + 1:j], d)
            out.append(text[i:j + 1] if rep is None else rep)
            i = j + 1
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def escape_text(text: str, d: Delimiters) -> str:
    """Escape delimiter characters in free text so it can be placed in a field."""
    if text is None:
        return ""
    out = []
    for ch in text:
        if ch == d.escape:
            out.append(d.escape + "E" + d.escape)
        elif ch == d.field:
            out.append(d.escape + "F" + d.escape)
        elif ch == d.component:
            out.append(d.escape + "S" + d.escape)
        elif ch == d.subcomponent:
            out.append(d.escape + "T" + d.escape)
        elif ch == d.repetition:
            out.append(d.escape + "R" + d.escape)
        elif ch == "\n":
            out.append(d.escape + ".br" + d.escape)
        else:
            out.append(ch)
    return "".join(out)


# ---------------------------------------------------------------------------
# Segment and Message
# ---------------------------------------------------------------------------

class Segment:
    """One segment. ``fields[0]`` is the segment ID; ``fields[n]`` is the raw text of field n.

    For MSH (and FHS/BHS) ``fields[1]`` is the field separator and ``fields[2]`` the encoding
    characters, exactly as the standard numbers them.
    """

    __slots__ = ("id", "fields", "delims", "line_no")

    def __init__(self, seg_id: str, fields: List[str], delims: Delimiters, line_no: Optional[int] = None):
        self.id = seg_id
        self.fields = fields
        self.delims = delims
        self.line_no = line_no

    @classmethod
    def from_line(cls, line: str, delims: Delimiters, line_no: Optional[int] = None) -> "Segment":
        seg_id = line[:3]
        if seg_id in ("MSH", "FHS", "BHS"):
            parts = line.split(delims.field)
            fields = [seg_id, delims.field] + parts[1:]
        else:
            fields = line.split(delims.field)
        return cls(seg_id, fields, delims, line_no)

    def field_raw(self, n: int) -> Optional[str]:
        """Raw text of field n, or None when the segment is shorter than n fields."""
        if n < 1 or n >= len(self.fields):
            return None
        return self.fields[n]

    def set_field(self, n: int, raw: str) -> None:
        while len(self.fields) <= n:
            self.fields.append("")
        self.fields[n] = raw

    @property
    def field_count(self) -> int:
        return len(self.fields) - 1

    def to_line(self) -> str:
        if self.id in ("MSH", "FHS", "BHS"):
            return self.id + self.delims.field + self.delims.field.join(self.fields[2:])
        return self.delims.field.join(self.fields)


class Message:
    """One HL7 v2 message: ordered segments, delimiters, and parse issues."""

    def __init__(self, lines: Sequence[Tuple[int, str]], index: int = 1, source: str = ""):
        self.index = index
        self.source = source
        self.issues: List[str] = []
        self.segments: List[Segment] = []
        self.delims = Delimiters()
        self.line_no = lines[0][0] if lines else None
        if not lines:
            self.issues.append("empty message")
            return
        first_no, first = lines[0]
        if len(first) < 4:
            self.issues.append("MSH segment has no field separator; defaults assumed")
            first = "MSH|^~\\&"
        sep = first[3]
        if sep.isalnum() or sep.isspace():
            self.issues.append("MSH-1 field separator %r is not a valid delimiter" % sep)
        rest = first[4:]
        end = rest.find(sep)
        enc = rest if end == -1 else rest[:end]
        if len(enc) < 4:
            self.issues.append("MSH-2 encoding characters %r are incomplete; defaults used for the missing ones" % enc)
        self.delims = Delimiters(sep, enc)
        chars = [self.delims.field, self.delims.component, self.delims.repetition,
                 self.delims.escape, self.delims.subcomponent]
        if len(set(chars)) != len(chars):
            self.issues.append("delimiters are not distinct: %r" % "".join(chars))
        if not self.delims.is_default():
            self.issues.append("non-default delimiters %s%s (more often a sender bug than a choice)"
                               % (self.delims.field, self.delims.encoding))
        self.segments.append(Segment.from_line(first, self.delims, first_no))
        for line_no, line in lines[1:]:
            seg_id = line[:3]
            if len(line) < 3 or not _SEG_ID_RE.match(seg_id):
                self.issues.append("line %s: malformed segment skipped: %r" % (line_no, line[:40]))
                continue
            if len(line) > 3 and line[3] != self.delims.field:
                self.issues.append("line %s: segment ID %r not followed by the field separator; skipped"
                                   % (line_no, line[:8]))
                continue
            self.segments.append(Segment.from_line(line, self.delims, line_no))
        if not self.get("MSH-9.1"):
            self.issues.append("MSH-9 message type is missing (truncated header?)")

    # -- segment access -------------------------------------------------------
    def segs(self, seg_id: str) -> List[Segment]:
        return [s for s in self.segments if s.id == seg_id]

    def seg(self, seg_id: str, occurrence: int = 1) -> Optional[Segment]:
        found = self.segs(seg_id)
        return found[occurrence - 1] if 0 < occurrence <= len(found) else None

    def has(self, seg_id: str) -> bool:
        return any(s.id == seg_id for s in self.segments)

    # -- path access ----------------------------------------------------------
    @staticmethod
    def parse_path(path: str) -> Tuple[str, int, Optional[int], Optional[int], Optional[int], Optional[int]]:
        m = _PATH_RE.match(path or "")
        if not m:
            raise ValueError("bad HL7 path %r (expected forms like PV1-3.1, PID-3[2].1, OBX[3]-5)" % path)
        seg, occ, fld, rep, comp, sub = m.groups()
        return (seg, int(occ) if occ else 1, int(fld) if fld else None,
                int(rep) if rep else None, int(comp) if comp else None, int(sub) if sub else None)

    def get_raw(self, path: str) -> Optional[str]:
        """Raw (undecoded) text at a path. None when the segment occurrence does not exist;
        an empty string when the segment exists but the element is empty or not sent."""
        seg_id, occ, fld, rep, comp, sub = self.parse_path(path)
        seg = self.seg(seg_id, occ)
        if seg is None:
            return None
        if fld is None:
            return seg.to_line()
        raw = seg.field_raw(fld)
        if raw is None:
            return ""
        if seg_id in ("MSH", "FHS", "BHS") and fld in (1, 2):
            return raw
        d = self.delims
        reps = raw.split(d.repetition) if raw else [""]
        r = (rep or 1)
        if r > len(reps):
            return ""
        value = reps[r - 1]
        if comp is None:
            return value
        comps = value.split(d.component)
        if comp > len(comps):
            return ""
        value = comps[comp - 1]
        if sub is None:
            return value
        subs = value.split(d.subcomponent)
        return subs[sub - 1] if sub <= len(subs) else ""

    def get(self, path: str, default: str = "") -> str:
        """Value at a path, escape sequences decoded when the addressed element is a leaf.

        If the addressed element still contains lower-level separators (for example
        ``get("PID-3")`` on ``40718265^^^KVH^MR``) the raw text is returned so that no
        information is lost. The explicit null is returned as the two-character string
        ``""``; test with :func:`is_null`.
        """
        raw = self.get_raw(path)
        if raw is None:
            return default
        seg_id, _occ, fld, _rep, comp, sub = self.parse_path(path)
        if fld is None or (seg_id in ("MSH", "FHS", "BHS") and fld in (1, 2)):
            return raw
        d = self.delims
        if sub is None and d.subcomponent in raw:
            return raw
        if comp is None and d.component in raw:
            return raw
        return decode_escapes(raw, d)

    def get_all(self, path: str) -> List[str]:
        """All repetitions of a field (path without a repetition index), each resolved to
        the component / subcomponent the path names."""
        seg_id, occ, fld, _rep, comp, sub = self.parse_path(path)
        seg = self.seg(seg_id, occ)
        if seg is None or fld is None:
            return []
        raw = seg.field_raw(fld)
        if not raw:
            return []
        n = len(raw.split(self.delims.repetition))
        base = "%s[%d]-%d" % (seg_id, occ, fld)
        out = []
        for r in range(1, n + 1):
            p = "%s[%d]" % (base, r)
            if comp is not None:
                p += ".%d" % comp
                if sub is not None:
                    p += ".%d" % sub
            out.append(self.get(p))
        return out

    def status(self, path: str) -> str:
        """'absent' (segment missing), 'empty' (no information), 'null' (explicit ""),
        or 'present'."""
        raw = self.get_raw(path)
        if raw is None:
            return "absent"
        if raw == "":
            return "empty"
        if raw == NULL:
            return "null"
        return "present"

    # -- header shortcuts -------------------------------------------------------
    @property
    def message_code(self) -> str:
        return self.get("MSH-9.1")

    @property
    def trigger(self) -> str:
        return self.get("MSH-9.2") or self.get("EVN-1")

    @property
    def structure(self) -> str:
        return self.get("MSH-9.3")

    @property
    def control_id(self) -> str:
        return self.get("MSH-10")

    @property
    def processing_id(self) -> str:
        return self.get("MSH-11.1")

    @property
    def version(self) -> str:
        return self.get("MSH-12.1")

    @property
    def type_label(self) -> str:
        code, trig = self.message_code, self.trigger
        return code + ("^" + trig if trig else "") if code else "(unknown type)"

    def dedup_key(self) -> Tuple[str, str, str]:
        """(MSH-3, MSH-4, MSH-10): the de-duplication key from the reference."""
        return (self.get("MSH-3.1"), self.get("MSH-4.1"), self.control_id)

    def to_text(self, segment_sep: str = "\r") -> str:
        return segment_sep.join(s.to_line() for s in self.segments)

    def copy(self) -> "Message":
        clone = Message.__new__(Message)
        clone.index, clone.source, clone.line_no = self.index, self.source, self.line_no
        clone.issues = list(self.issues)
        clone.delims = self.delims
        clone.segments = [Segment(s.id, list(s.fields), s.delims, s.line_no) for s in self.segments]
        return clone


def is_null(value: Optional[str]) -> bool:
    return value == NULL


# ---------------------------------------------------------------------------
# Splitting input into messages
# ---------------------------------------------------------------------------

_LOG_PREFIX_MSH_RE = re.compile(r"MSH([^A-Za-z0-9\s])")


def parse_messages(text: str, source: str = "") -> Tuple[List[Message], List[str]]:
    """Split text into messages. Returns (messages, input-level issues).

    Never raises on malformed content: problems are reported in the issue lists.
    """
    issues: List[str] = []
    if text is None:
        return [], ["no input"]
    if text.startswith("﻿"):
        text = text[1:]
    if "�" in text:
        issues.append("input contains undecodable bytes (shown as U+FFFD): check the declared character set")
    text = text.replace("\x0b", "\r").replace("\x1c", "\r")  # MLLP start / end bytes
    groups: List[List[Tuple[int, str]]] = []
    current: Optional[List[Tuple[int, str]]] = None
    batch_ignored = 0
    orphans = 0
    for line_no, line in enumerate(re.split(r"\r\n|\r|\n", text), start=1):
        s = line.strip().strip("\x00")
        if not s:
            continue
        head = s[:3]
        looks_like_segment = bool(_SEG_ID_RE.match(head)) and (
            len(s) == 3 or not (s[3].isalnum() or s[3].isspace()))
        if head != "MSH" and not looks_like_segment:
            m = _LOG_PREFIX_MSH_RE.search(s)
            if m and m.start() > 0:
                issues.append("line %d: text before MSH stripped (log prefix?): %r" % (line_no, s[:m.start()][:40]))
                s = s[m.start():]
                head = "MSH"
        if head == "MSH":
            current = [(line_no, s)]
            groups.append(current)
        elif head in BATCH_SEGMENTS and looks_like_segment:
            batch_ignored += 1
            current = None if head in ("BTS", "FTS") else current
        elif current is None:
            orphans += 1
            if orphans <= 5:
                issues.append("line %d: segment outside any message (no MSH before it): %r" % (line_no, s[:40]))
        else:
            current.append((line_no, s))
    if orphans > 5:
        issues.append("%d segments outside any message in total" % orphans)
    if batch_ignored:
        issues.append("%d batch header/trailer segments (FHS/BHS/BTS/FTS) ignored" % batch_ignored)
    messages = [Message(g, index=i + 1, source=source) for i, g in enumerate(groups)]
    return messages, issues


def read_inputs(paths: Sequence[str]) -> List[Tuple[str, str]]:
    """Read files (or standard input for '-' or no paths) as UTF-8 with tolerant errors."""
    out: List[Tuple[str, str]] = []
    if not paths:
        paths = ["-"]
    for p in paths:
        if p == "-":
            data = sys.stdin.buffer.read() if hasattr(sys.stdin, "buffer") else sys.stdin.read().encode("utf-8")
            out.append(("<stdin>", data.decode("utf-8", errors="replace")))
        else:
            with open(p, "rb") as fh:
                out.append((p, fh.read().decode("utf-8", errors="replace")))
    return out


def load_messages(paths: Sequence[str]) -> Tuple[List[Message], List[str]]:
    """Read and parse every input; message indexes run continuously across files."""
    messages: List[Message] = []
    issues: List[str] = []
    for source, text in read_inputs(paths):
        msgs, iss = parse_messages(text, source)
        for m in msgs:
            m.index = len(messages) + 1
            messages.append(m)
        issues.extend("%s: %s" % (source, i) for i in iss)
    return messages, issues


# ---------------------------------------------------------------------------
# Timestamps
# ---------------------------------------------------------------------------

_TS_RE = re.compile(r"^(\d{4})(\d{2})?(\d{2})?(\d{2})?(\d{2})?(\d{2})?(?:\.(\d{1,4}))?([+-]\d{4})?$")
_PRECISION = ("year", "month", "day", "hour", "minute", "second")


class HL7Time:
    """A parsed HL7 DTM/TS value: local wall-clock time, optional UTC offset, precision."""

    __slots__ = ("local", "offset_minutes", "precision", "raw")

    def __init__(self, local: datetime, offset_minutes: Optional[int], precision: str, raw: str):
        self.local = local
        self.offset_minutes = offset_minutes
        self.precision = precision
        self.raw = raw

    @property
    def has_offset(self) -> bool:
        return self.offset_minutes is not None

    def aware(self, assume_offset_minutes: int = 0) -> datetime:
        off = self.offset_minutes if self.offset_minutes is not None else assume_offset_minutes
        return self.local.replace(tzinfo=timezone(timedelta(minutes=off)))

    def human(self) -> str:
        fmt = {"year": "%Y", "month": "%Y-%m", "day": "%Y-%m-%d", "hour": "%Y-%m-%d %H:00",
               "minute": "%Y-%m-%d %H:%M"}.get(self.precision, "%Y-%m-%d %H:%M:%S")
        s = self.local.strftime(fmt)
        if self.precision in ("year", "month", "day"):
            return s
        if self.offset_minutes is not None:
            s += " " + format_offset(self.offset_minutes)
        else:
            s += " (no time-zone offset)"
        return s

    def __repr__(self) -> str:  # pragma: no cover
        return "HL7Time(%r)" % self.raw


def format_offset(minutes: int) -> str:
    sign = "+" if minutes >= 0 else "-"
    m = abs(minutes)
    return "UTC%s%02d:%02d" % (sign, m // 60, m % 60)


def parse_offset(text: str) -> Optional[int]:
    m = re.fullmatch(r"\s*([+-])(\d{2}):?(\d{2})\s*", text or "")
    if not m:
        return None
    v = int(m.group(2)) * 60 + int(m.group(3))
    return -v if m.group(1) == "-" else v


def parse_ts(value: Optional[str]) -> Optional[HL7Time]:
    """Parse ``YYYY[MM[DD[HH[MM[SS[.S...]]]]]][+/-ZZZZ]``. Returns None if not a timestamp."""
    if not value:
        return None
    v = value.strip()
    m = _TS_RE.match(v)
    if not m:
        return None
    y, mo, d, h, mi, s, frac, off = m.groups()
    parts = [y, mo, d, h, mi, s]
    precision = _PRECISION[max(i for i, p in enumerate(parts) if p is not None)]
    try:
        local = datetime(int(y), int(mo or 1), int(d or 1), int(h or 0), int(mi or 0), int(s or 0),
                         int((frac or "0").ljust(6, "0")[:6]))
    except ValueError:
        return None
    if h is not None and int(h) > 23:
        return None
    return HL7Time(local, parse_offset(off) if off else None, precision, v)


def parse_user_time(text: str, default_offset_minutes: Optional[int] = None) -> datetime:
    """Parse a command-line time: HL7 form (20261206150000-0600) or ISO
    (2026-12-06T15:00, 2026-12-06 15:00:00-06:00). Returns an aware datetime; when the
    text has no offset, ``default_offset_minutes`` (or UTC) is attached."""
    t = (text or "").strip()
    ts = parse_ts(t)
    if ts is not None:
        return ts.aware(default_offset_minutes or 0)
    try:
        dt = datetime.fromisoformat(t.replace("Z", "+00:00"))
    except ValueError:
        raise ValueError("cannot read time %r (use 20261206150000-0600 or 2026-12-06T15:00)" % text)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone(timedelta(minutes=default_offset_minutes or 0)))
    return dt


# ---------------------------------------------------------------------------
# Dictionaries: segments, fields, data types (from references/hl7v2-reference.md)
# ---------------------------------------------------------------------------

SEGMENT_NAMES: Dict[str, str] = {
    "MSH": "Message header", "EVN": "Event type", "PID": "Patient identification",
    "PD1": "Patient additional demographics", "NK1": "Next of kin and contacts",
    "PV1": "Patient visit", "PV2": "Patient visit - additional information",
    "MRG": "Merge information", "AL1": "Allergy", "DG1": "Diagnosis", "PR1": "Procedure",
    "GT1": "Guarantor", "IN1": "Insurance", "IN2": "Insurance (additional)",
    "IN3": "Insurance (certification and authorization)", "ROL": "Role", "NPU": "Bed status update",
    "ORC": "Common order", "OBR": "Observation request", "OBX": "Observation/result",
    "NTE": "Notes and comments", "SPM": "Specimen", "TQ1": "Timing/quantity",
    "SCH": "Scheduling activity information", "RGS": "Resource group",
    "AIS": "Appointment information - service", "AIG": "Appointment information - general resource",
    "AIL": "Appointment information - location resource",
    "AIP": "Appointment information - personnel resource",
    "TXA": "Transcription document header", "FT1": "Financial transaction",
    "RXO": "Pharmacy order (as prescribed)", "RXE": "Pharmacy encoded order",
    "RXD": "Pharmacy dispense", "RXG": "Pharmacy give", "RXA": "Pharmacy administration",
    "RXR": "Pharmacy route", "MSA": "Message acknowledgment", "ERR": "Error",
    "FHS": "File header", "BHS": "Batch header", "BTS": "Batch trailer", "FTS": "File trailer",
}

# Compact spec: a line with a segment ID opens a block; then "n|Name|Type[|Table]".
_FIELD_SPEC = r"""
MSH
1|Field separator|ST
2|Encoding characters|ST
3|Sending application|HD
4|Sending facility|HD
5|Receiving application|HD
6|Receiving facility|HD
7|Date/time of message|TS
8|Security|ST
9|Message type|MSG
10|Message control ID|ST
11|Processing ID|PT|0103
12|Version ID|VID
13|Sequence number|NM
14|Continuation pointer|ST
15|Accept acknowledgment type|ID|0155
16|Application acknowledgment type|ID|0155
17|Country code|ID
18|Character set|ID
19|Principal language of message|CE
20|Alternate character set handling scheme|ID
21|Message profile identifier|EI
EVN
1|Event type code|ID|0003
2|Recorded date/time|TS
3|Date/time planned event|TS
4|Event reason code|IS|0062
5|Operator ID|XCN
6|Event occurred|TS
7|Event facility|HD
PID
1|Set ID|SI
2|Patient ID|CX
3|Patient identifier list|CX
4|Alternate patient ID|CX
5|Patient name|XPN
6|Mother's maiden name|XPN
7|Date/time of birth|TS
8|Administrative sex|IS|0001
9|Patient alias|XPN
10|Race|CE
11|Patient address|XAD
12|County code|IS
13|Phone number, home|XTN
14|Phone number, business|XTN
15|Primary language|CE
16|Marital status|CE
17|Religion|CE
18|Patient account number|CX
19|SSN number, patient|ST
20|Driver's license number|DLN
21|Mother's identifier|CX
22|Ethnic group|CE
23|Birth place|ST
24|Multiple birth indicator|ID
25|Birth order|NM
26|Citizenship|CE
27|Veterans military status|CE
28|Nationality|CE
29|Patient death date and time|TS
30|Patient death indicator|ID
PD1
3|Patient primary facility|XON
4|Patient primary care provider|XCN
11|Publicity code|CE
12|Protection indicator|ID
NK1
1|Set ID|SI
2|Name|XPN
3|Relationship|CE
4|Address|XAD
5|Phone number|XTN
7|Contact role|CE
PV1
1|Set ID|SI
2|Patient class|IS|0004
3|Assigned patient location|PL
4|Admission type|IS|0007
5|Preadmit number|CX
6|Prior patient location|PL
7|Attending doctor|XCN
8|Referring doctor|XCN
9|Consulting doctor|XCN
10|Hospital service|IS|0069
11|Temporary location|PL
12|Preadmit test indicator|IS
13|Re-admission indicator|IS
14|Admit source|IS|0023
15|Ambulatory status|IS
16|VIP indicator|IS
17|Admitting doctor|XCN
18|Patient type|IS
19|Visit number|CX
20|Financial class|FC
21|Charge price indicator|IS
22|Courtesy code|IS
23|Credit rating|IS
24|Contract code|IS
25|Contract effective date|DT
26|Contract amount|NM
27|Contract period|NM
28|Interest code|IS
29|Transfer to bad debt code|IS
30|Transfer to bad debt date|DT
31|Bad debt agency code|IS
32|Bad debt transfer amount|NM
33|Bad debt recovery amount|NM
34|Delete account indicator|IS
35|Delete account date|DT
36|Discharge disposition|IS|0112
37|Discharged to location|DLD
38|Diet type|CE
39|Servicing facility|IS
40|Bed status|IS|0116
41|Account status|IS
42|Pending location|PL
43|Prior temporary location|PL
44|Admit date/time|TS
45|Discharge date/time|TS
46|Current patient balance|NM
47|Total charges|NM
48|Total adjustments|NM
49|Total payments|NM
50|Alternate visit ID|CX
51|Visit indicator|IS|0326
52|Other healthcare provider|XCN
PV2
1|Prior pending location|PL
3|Admit reason|CE
4|Transfer reason|CE
8|Expected admit date/time|TS
9|Expected discharge date/time|TS
10|Estimated length of inpatient stay|NM
12|Visit description|ST
22|Visit protection indicator|ID
24|Patient status code|IS
38|Mode of arrival code|CE|0430
40|Admission level of care code|CE
47|Expected LOA return date/time|TS
MRG
1|Prior patient identifier list|CX
3|Prior patient account number|CX
5|Prior visit number|CX
7|Prior patient name|XPN
AL1
2|Allergen type code|CE|0127
3|Allergen code/mnemonic/description|CE
4|Allergy severity code|CE|0128
5|Allergy reaction code|ST
6|Identification date|DT
DG1
1|Set ID|SI
3|Diagnosis code|CE
4|Diagnosis description|ST
5|Diagnosis date/time|TS
6|Diagnosis type|IS|0052
15|Diagnosis priority|ID
16|Diagnosing clinician|XCN
PR1
3|Procedure code|CE
5|Procedure date/time|TS
6|Procedure functional type|IS
7|Procedure minutes|NM
8|Anesthesiologist|XCN
11|Surgeon|XCN
16|Procedure code modifier|CE
GT1
2|Guarantor number|CX
3|Guarantor name|XPN
5|Guarantor address|XAD
6|Guarantor phone|XTN
8|Guarantor date of birth|TS
11|Guarantor relationship|CE
12|Guarantor SSN|ST
IN1
1|Set ID|SI
2|Insurance plan ID|CE
3|Insurance company ID|CX
4|Insurance company name|XON
8|Group number|ST
12|Plan effective date|DT
13|Plan expiration date|DT
15|Plan type|IS
16|Name of insured|XPN
17|Insured's relationship to patient|CE
22|Coordination of benefits priority|ST
36|Policy number|ST
49|Insured's ID number|CX
ROL
1|Role instance ID|EI
2|Action code|ID|ROL-2
3|Role|CE|0443
4|Role person|XCN
5|Role begin date/time|TS
6|Role end date/time|TS
NPU
1|Bed location|PL
2|Bed status|IS|0116
ORC
1|Order control|ID|0119
2|Placer order number|EI
3|Filler order number|EI
4|Placer group number|EI
5|Order status|ID|0038
6|Response flag|ID
7|Quantity/timing|TQ
8|Parent|EIP
9|Date/time of transaction|TS
10|Entered by|XCN
11|Verified by|XCN
12|Ordering provider|XCN
13|Enterer's location|PL
14|Call back phone number|XTN
15|Order effective date/time|TS
16|Order control code reason|CE
17|Entering organization|CE
18|Entering device|CE
19|Action by|XCN
20|Advanced beneficiary notice code|CE
21|Ordering facility name|XON
22|Ordering facility address|XAD
23|Ordering facility phone number|XTN
24|Ordering provider address|XAD
25|Order status modifier|CWE
26|Advanced beneficiary notice override reason|CWE
27|Filler's expected availability date/time|TS
28|Confidentiality code|CWE
29|Order type|CWE|0482
30|Enterer authorization mode|CNE|0483
31|Parent universal service identifier|CWE
OBR
1|Set ID|SI
2|Placer order number|EI
3|Filler order number|EI
4|Universal service identifier|CE
5|Priority|ID
6|Requested date/time|TS
7|Observation date/time|TS
8|Observation end date/time|TS
9|Collection volume|CQ
10|Collector identifier|XCN
11|Specimen action code|ID|0065
12|Danger code|CE
13|Relevant clinical information|ST
14|Specimen received date/time|TS
15|Specimen source|SPS
16|Ordering provider|XCN
17|Order callback phone number|XTN
18|Placer field 1|ST
19|Placer field 2|ST
20|Filler field 1|ST
21|Filler field 2|ST
22|Results report/status change date/time|TS
23|Charge to practice|MOC
24|Diagnostic service section ID|ID|0074
25|Result status|ID|0123
26|Parent result|PRL
27|Quantity/timing|TQ
28|Result copies to|XCN
29|Parent|EIP
30|Transportation mode|ID|0124
31|Reason for study|CE
32|Principal result interpreter|NDL
33|Assistant result interpreter|NDL
34|Technician|NDL
35|Transcriptionist|NDL
36|Scheduled date/time|TS
37|Number of sample containers|NM
38|Transport logistics of collected sample|CE
39|Collector's comment|CE
40|Transport arrangement responsibility|CE
41|Transport arranged|ID
42|Escort required|ID
43|Planned patient transport comment|CE
44|Procedure code|CE
45|Procedure code modifier|CE
46|Placer supplemental service information|CE
47|Filler supplemental service information|CE
48|Medically necessary duplicate procedure reason|CWE
49|Result handling|IS
50|Parent universal service identifier|CWE
OBX
1|Set ID|SI
2|Value type|ID|0125
3|Observation identifier|CE
4|Observation sub-ID|ST
5|Observation value|varies
6|Units|CE
7|References range|ST
8|Abnormal flags|IS|0078
9|Probability|NM
10|Nature of abnormal test|ID
11|Observation result status|ID|0085
12|Effective date of reference range|TS
13|User defined access checks|ST
14|Date/time of the observation|TS
15|Producer's ID|CE
16|Responsible observer|XCN
17|Observation method|CE
18|Equipment instance identifier|EI
19|Date/time of the analysis|TS
23|Performing organization name|XON
24|Performing organization address|XAD
25|Performing organization medical director|XCN
NTE
1|Set ID|SI
2|Source of comment|ID|0105
3|Comment|FT
4|Comment type|CE
SPM
2|Specimen ID|EIP
4|Specimen type|CWE
8|Specimen source site|CWE
17|Specimen collection date/time|DR
18|Specimen received date/time|TS
21|Specimen reject reason|CWE|0490
24|Specimen condition|CWE
TQ1
2|Quantity|CQ
3|Repeat pattern|RPT
7|Start date/time|TS
8|End date/time|TS
9|Priority|CWE|0485
SCH
1|Placer appointment ID|EI
2|Filler appointment ID|EI
5|Schedule ID|CE
6|Event reason|CE
7|Appointment reason|CE
8|Appointment type|CE
9|Appointment duration|NM
10|Appointment duration units|CE
11|Appointment timing quantity|TQ
16|Filler contact person|XCN
20|Entered by person|XCN
25|Filler status code|CE|0278
RGS
1|Set ID|SI
2|Segment action code|ID|RGS-2
3|Resource group ID|CE
AIS
3|Universal service identifier|CE
4|Start date/time|TS
7|Duration|NM
8|Duration units|CE
10|Filler status code|CE|0278
AIG
3|Resource ID|CE
4|Resource type|CE
8|Start date/time|TS
11|Duration|NM
12|Duration units|CE
14|Filler status code|CE|0278
AIL
3|Location resource ID|PL
4|Location type|CE
6|Start date/time|TS
9|Duration|NM
10|Duration units|CE
12|Filler status code|CE|0278
AIP
3|Personnel resource ID|XCN
4|Resource type or role|CE
6|Start date/time|TS
9|Duration|NM
10|Duration units|CE
12|Filler status code|CE|0278
TXA
2|Document type|IS|0270
4|Activity date/time|TS
5|Primary activity provider|XCN
6|Origination date/time|TS
7|Transcription date/time|TS
9|Originator|XCN
12|Unique document number|EI
13|Parent document number|EI
14|Placer order number|EI
15|Filler order number|EI
17|Document completion status|ID|0271
18|Document confidentiality status|ID
19|Document availability status|ID|TXA-19
22|Authentication person, time stamp|PPN
FT1
2|Transaction ID|ST
4|Transaction date|DR
5|Transaction posting date|TS
6|Transaction type|IS|0017
7|Transaction code|CE
10|Transaction quantity|NM
11|Transaction amount - extended|CP
12|Transaction amount - unit|CP
13|Department code|CE
16|Assigned patient location|PL
19|Diagnosis code|CE
20|Performed by code|XCN
21|Ordered by code|XCN
23|Filler order number|EI
25|Procedure code|CE
26|Procedure code modifier|CE
RXO
1|Requested give code|CE
2|Requested give amount - minimum|NM
3|Requested give amount - maximum|NM
4|Requested give units|CE
5|Requested dosage form|CE
7|Provider's administration instructions|CE
RXE
1|Quantity/timing|TQ
2|Give code|CE
3|Give amount - minimum|NM
4|Give amount - maximum|NM
5|Give units|CE
6|Give dosage form|CE
10|Dispense amount|NM
11|Dispense units|CE
15|Prescription number|ST
23|Give rate amount|ST
24|Give rate units|CE
RXD
1|Dispense sub-ID counter|NM
2|Dispense/give code|CE
3|Date/time dispensed|TS
4|Actual dispense amount|NM
5|Actual dispense units|CE
7|Prescription number|ST
10|Dispensing provider|XCN
13|Dispense-to location|LA2
RXG
1|Give sub-ID counter|NM
3|Quantity/timing|TQ
4|Give code|CE
5|Give amount - minimum|NM
6|Give amount - maximum|NM
7|Give units|CE
RXA
1|Give sub-ID counter|NM
2|Administration sub-ID counter|NM
3|Date/time start of administration|TS
4|Date/time end of administration|TS
5|Administered code|CE
6|Administered amount|NM
7|Administered units|CE
10|Administering provider|XCN
11|Administered-at location|LA2
15|Substance lot number|ST
16|Substance expiration date|TS
17|Substance manufacturer name|CE
18|Substance/treatment refusal reason|CE
20|Completion status|ID|0322
21|Action code|ID
RXR
1|Route|CE|0162
2|Administration site|CWE
3|Administration device|CE
4|Administration method|CWE
MSA
1|Acknowledgment code|ID|0008
2|Message control ID|ST
3|Text message|ST
ERR
1|Error code and location|ELD
2|Error location|ERL
3|HL7 error code|CWE|0357
4|Severity|ID|0516
5|Application error code|CWE
7|Diagnostic information|TX
8|User message|TX
FHS
1|Field separator|ST
2|Encoding characters|ST
3|Sending application|HD
4|Sending facility|HD
5|Receiving application|HD
6|Receiving facility|HD
7|Creation date/time|TS
9|Name/ID|ST
11|Control ID|ST
12|Reference control ID|ST
BTS
1|Batch message count|NM
FTS
1|File batch count|NM
"""


def _parse_field_spec(spec: str) -> Dict[str, Dict[int, Tuple[str, str, Optional[str]]]]:
    out: Dict[str, Dict[int, Tuple[str, str, Optional[str]]]] = {}
    current: Optional[Dict[int, Tuple[str, str, Optional[str]]]] = None
    for line in spec.strip().splitlines():
        line = line.strip()
        if not line:
            continue
        if "|" not in line:
            current = out.setdefault(line, {})
            continue
        parts = line.split("|")
        num, name, dtype = int(parts[0]), parts[1], parts[2]
        table = parts[3] if len(parts) > 3 else None
        current[num] = (name, dtype, table)  # type: ignore[index]
    out["BHS"] = dict(out["FHS"])
    return out


FIELDS = _parse_field_spec(_FIELD_SPEC)

DATATYPE_COMPONENTS: Dict[str, List[str]] = {
    "TS": ["time", "degree of precision"],
    "DR": ["range start", "range end"],
    "HD": ["namespace ID", "universal ID", "universal ID type"],
    "EI": ["entity identifier", "namespace ID", "universal ID", "universal ID type"],
    "EIP": ["placer-assigned identifier", "filler-assigned identifier"],
    "CE": ["identifier", "text", "coding system", "alternate identifier", "alternate text",
           "alternate coding system"],
    "CWE": ["identifier", "text", "coding system", "alternate identifier", "alternate text",
            "alternate coding system", "coding system version", "alternate coding system version",
            "original text"],
    "CX": ["ID number", "check digit", "check digit scheme", "assigning authority",
           "identifier type code", "assigning facility", "effective date", "expiration date"],
    "XPN": ["family name", "given name", "second and further given names or initials", "suffix",
            "prefix", "degree", "name type code"],
    "XCN": ["ID number", "family name", "given name", "second given name", "suffix", "prefix",
            "degree", "source table", "assigning authority", "name type code", "check digit",
            "check digit scheme", "identifier type code", "assigning facility"],
    "PL": ["point of care", "room", "bed", "facility", "location status", "person location type",
           "building", "floor", "location description"],
    "XAD": ["street address", "other designation", "city", "state or province", "postal code",
            "country", "address type", "other geographic designation", "county code"],
    "XTN": ["telephone number (text)", "use code", "equipment type", "e-mail address",
            "country code", "area code", "local number", "extension"],
    "XON": ["organization name", "organization name type code", "ID number (deprecated)", "", "",
            "assigning authority", "identifier type code", "", "", "organization identifier"],
    "SN": ["comparator", "number", "separator or suffix", "second number"],
    "ED": ["source application", "type of data", "data subtype", "encoding", "data"],
    "RP": ["pointer", "application ID", "type of data", "subtype"],
    "TQ": ["quantity", "interval", "duration", "start date/time", "end date/time", "priority"],
    "MSG": ["message code", "trigger event", "message structure"],
    "PT": ["processing ID", "processing mode"],
    "VID": ["version ID", "internationalization code"],
    "DLD": ["discharge to location", "effective date"],
    "FC": ["financial class code", "effective date"],
    "ERL": ["segment ID", "segment sequence", "field position", "field repetition",
            "component number", "subcomponent number"],
}
DATATYPE_COMPONENTS["CNE"] = DATATYPE_COMPONENTS["CWE"]
DATATYPE_COMPONENTS["NDL"] = []  # name with date and location: components not broken out here

# Component-level code tables (data type, component number) -> table id
COMPONENT_TABLES: Dict[Tuple[str, int], str] = {
    ("CX", 5): "0203", ("XPN", 7): "0200", ("XAD", 7): "0190", ("XTN", 2): "0201",
    ("XTN", 3): "0202", ("PT", 1): "0103", ("MSG", 2): "0003",
}
TIME_TYPES = {"TS", "DTM", "DT"}


def field_info(seg_id: str, n: int) -> Tuple[str, str, Optional[str]]:
    """(name, data type, table id) for a field; unknown fields get a generic name."""
    if seg_id.startswith("Z"):
        return ("site-defined (Z-segment)", "", None)
    return FIELDS.get(seg_id, {}).get(n, ("(not in this tool's dictionary)", "", None))


def field_name(seg_id: str, n: int) -> str:
    return field_info(seg_id, n)[0]


# ---------------------------------------------------------------------------
# Code tables (values exactly as listed in references/hl7v2-reference.md)
# ---------------------------------------------------------------------------

EVENT_NAMES: Dict[str, str] = {
    # Table 0003 descriptions; checked against https://www.hl7.eu/refactored/tab0003.html on 2026-12-07.
    # ADT trigger events
    "A01": "Admit/visit notification", "A02": "Transfer a patient", "A03": "Discharge/end visit",
    "A04": "Register a patient", "A05": "Pre-admit a patient",
    "A06": "Change an outpatient to an inpatient", "A07": "Change an inpatient to an outpatient",
    "A08": "Update patient information", "A09": "Patient departing - tracking",
    "A10": "Patient arriving - tracking", "A11": "Cancel admit/visit notification",
    "A12": "Cancel transfer", "A13": "Cancel discharge/end visit", "A14": "Pending admit",
    "A15": "Pending transfer", "A16": "Pending discharge", "A17": "Swap patients",
    "A20": "Bed status update", "A21": "Patient goes on a leave of absence",
    "A22": "Patient returns from a leave of absence", "A28": "Add person information",
    "A31": "Update person information", "A34": "Merge patient information - patient ID only",
    "A40": "Merge patient - patient identifier list",
    # other message families met on hospital interfaces
    "O01": "Order message", "R01": "Unsolicited transmission of an observation message",
    "R40": "Unsolicited report alarm", "S12": "Notification of new appointment booking",
    "S13": "Notification of appointment rescheduling", "S14": "Notification of appointment modification",
    "S15": "Notification of appointment cancellation", "S26": "Notification that patient did not show up for scheduled appointment",
    "T02": "Original document notification and content", "P03": "Post detail financial transaction",
}

CODE_TABLES: Dict[str, dict] = {
    "0001": {"name": "Administrative sex", "kind": "User", "values": {
        "F": "female", "M": "male", "O": "other", "U": "unknown", "A": "ambiguous", "N": "not applicable"}},
    "0003": {"name": "Event type", "kind": "HL7", "values": EVENT_NAMES},
    "0004": {"name": "Patient class", "kind": "User", "values": {
        "E": "emergency", "I": "inpatient", "O": "outpatient", "P": "preadmit", "R": "recurring patient",
        "B": "obstetrics", "C": "commercial account", "N": "not applicable", "U": "unknown"},
        "note": "observation has no code in the standard table: sites send O plus a patient type, or a local class such as OBS"},
    "0007": {"name": "Admission type", "kind": "User", "values": {
        "A": "accident", "C": "elective", "E": "emergency", "L": "labor and delivery", "N": "newborn",
        "R": "routine", "U": "urgent"},
        "alt_label": "UB-04 type of admission, unverified",
        "alt_values": {"1": "emergency", "2": "urgent", "3": "elective", "4": "newborn", "5": "trauma",
                       "9": "information not available"}},
    "0008": {"name": "Acknowledgment code", "kind": "HL7", "values": {
        "AA": "application accept", "AE": "application error", "AR": "application reject",
        "CA": "commit accept", "CE": "commit error", "CR": "commit reject"}},
    "0017": {"name": "Transaction type", "kind": "User", "values": {
        "CG": "charge", "CD": "credit", "PY": "payment", "AJ": "adjustment"}},
    "0023": {"name": "Admit source", "kind": "User", "values": {
        "1": "physician referral", "2": "clinic referral", "3": "HMO referral", "4": "transfer from a hospital",
        "5": "transfer from a skilled nursing facility", "6": "transfer from another health care facility",
        "7": "emergency room", "8": "court/law enforcement", "9": "information not available"},
        "values_label": "HL7 2.5.1 suggested value, unverified",
        "alt_label": "UB-04 point of origin, unverified",
        "alt_values": {"1": "non-health-care facility point of origin",
                       "7": "emergency room (discontinued in UB-04)",
                       "D": "transfer between distinct units of the same hospital",
                       "E": "ambulatory surgery center", "F": "hospice"},
        "note": "US sites normally send UB-04 point-of-origin codes here, which reuse the digits with different meanings"},
    "0038": {"name": "Order status", "kind": "HL7", "values": {
        "A": "some results available", "CA": "cancelled", "CM": "completed", "DC": "discontinued",
        "ER": "error", "HD": "on hold", "IP": "in process", "RP": "replaced", "SC": "in process and scheduled"}},
    "0052": {"name": "Diagnosis type", "kind": "User", "values": {
        "A": "admitting", "W": "working", "F": "final"}},
    "0062": {"name": "Event reason", "kind": "User", "values": {
        "01": "patient request", "02": "physician order", "03": "census management", "O": "other", "U": "unknown"}},
    "0065": {"name": "Specimen action code", "kind": "HL7", "values": {
        "A": "add-on to existing specimen", "G": "generated (reflex) order", "L": "lab to collect",
        "O": "collected by other than lab"}, "partial": True},
    "0069": {"name": "Hospital service", "kind": "User", "values": {
        "CAR": "cardiac", "MED": "medical", "PUL": "pulmonary", "SUR": "surgical", "URO": "urology"},
        "note": "in reality a local list of dozens"},
    "0074": {"name": "Diagnostic service section ID", "kind": "HL7", "values": {
        "LAB": "laboratory", "CH": "chemistry", "HM": "hematology", "MB": "microbiology", "BLB": "blood bank",
        "SP": "surgical pathology", "RAD": "radiology", "CT": "CT scan", "NMR": "MRI", "RUS": "ultrasound",
        "NMS": "nuclear medicine", "EC": "electrocardiography"}, "partial": True},
    "0078": {"name": "Abnormal flags", "kind": "User", "values": {
        "L": "low", "H": "high", "LL": "critical low", "HH": "critical high", "<": "below absolute low (off-scale)",
        ">": "above absolute high (off-scale)", "N": "normal", "A": "abnormal", "AA": "critical abnormal",
        "U": "significant change up", "D": "significant change down", "B": "better", "W": "worse",
        "S": "susceptible", "R": "resistant", "I": "intermediate", "MS": "moderately susceptible",
        "VS": "very susceptible"}},
    "0085": {"name": "Observation result status", "kind": "HL7", "values": {
        "F": "final", "P": "preliminary", "C": "correction replacing a final", "R": "entered, not verified",
        "I": "specimen in lab, results pending", "S": "partial", "X": "cannot be obtained",
        "D": "delete this observation", "W": "post original as wrong (wrong patient)",
        "U": "change status to final without resending", "N": "not asked", "O": "order detail only",
        "A": "amended (later versions)", "B": "appended (later versions)", "V": "verified (later versions)"}},
    "0103": {"name": "Processing ID", "kind": "HL7", "values": {
        "P": "production", "T": "training", "D": "debugging"}},
    "0105": {"name": "Source of comment", "kind": "HL7", "values": {
        "L": "filler (ancillary)", "P": "placer (orderer)", "O": "other"}},
    "0112": {"name": "Discharge disposition", "kind": "User", "values": {},
        "alt_label": "UB-04 patient discharge status, unverified",
        "alt_values": {"01": "home or self-care", "02": "short-term general hospital",
                       "03": "skilled nursing facility", "04": "intermediate care facility",
                       "05": "designated cancer center or children's hospital", "06": "home health service",
                       "07": "left against medical advice", "20": "expired", "21": "court/law enforcement",
                       "30": "still a patient", "43": "federal health care facility", "50": "hospice at home",
                       "51": "hospice in a medical facility", "61": "swing bed",
                       "62": "inpatient rehabilitation facility", "63": "long-term care hospital",
                       "65": "psychiatric hospital", "66": "critical access hospital", "70": "other institution"},
        "note": "the standard lists no values; US senders are told to use UB-04 codes, and real feeds add local codes (left without being seen, eloped)"},
    "0116": {"name": "Bed status", "kind": "User", "values": {
        "C": "closed", "H": "housekeeping", "O": "occupied", "U": "unoccupied", "K": "contaminated", "I": "isolated"}},
    "0119": {"name": "Order control", "kind": "HL7", "values": {
        "NW": "new order", "CA": "cancel request", "DC": "discontinue request", "HD": "hold request",
        "RL": "release hold", "XO": "change request", "SS": "send status", "OK": "accepted",
        "UA": "unable to accept", "OC": "order cancelled", "CR": "cancelled as requested",
        "UC": "unable to cancel", "OD": "order discontinued", "DR": "discontinued as requested",
        "OH": "order held", "XX": "order changed unsolicited", "XR": "changed as requested",
        "SC": "status changed", "RE": "observations to follow", "SN": "send order number",
        "NA": "number assigned", "PA": "parent", "CH": "child", "RO": "replacement",
        "RP": "replace request", "RU": "replaced unsolicited", "RF": "refill request"}, "partial": True},
    "0123": {"name": "Result status", "kind": "HL7", "values": {
        "O": "order received, specimen not yet received", "I": "specimen received, procedure incomplete",
        "S": "scheduled, not done", "A": "some results available", "P": "preliminary",
        "R": "results stored, not verified", "F": "final", "C": "correction to results",
        "X": "no results, order cancelled", "Y": "no order on record", "Z": "no record of this patient",
        "M": "corrected, not final (later versions)", "N": "procedure completed, results pending (later versions)"}},
    "0124": {"name": "Transportation mode", "kind": "HL7", "values": {
        "PORT": "portable", "WHLC": "wheelchair", "CART": "stretcher", "WALK": "walk"}},
    "0125": {"name": "Value type", "kind": "HL7", "values": {
        "NM": "numeric", "ST": "string", "TX": "text", "FT": "formatted text", "CE": "coded element",
        "CWE": "coded with exceptions", "SN": "structured numeric", "TS": "time stamp", "DT": "date",
        "TM": "time", "ED": "encapsulated data", "RP": "reference pointer", "CX": "extended composite ID",
        "XCN": "extended composite ID and name"}, "partial": True},
    "0127": {"name": "Allergen type", "kind": "User", "values": {
        "DA": "drug allergy", "FA": "food allergy", "EA": "environmental allergy", "MA": "miscellaneous allergy"}},
    "0128": {"name": "Allergy severity", "kind": "User", "values": {
        "SV": "severe", "MO": "moderate", "MI": "mild", "U": "unknown"}},
    "0155": {"name": "Accept/application acknowledgment conditions", "kind": "HL7", "values": {
        "AL": "always", "NE": "never", "ER": "error or reject only", "SU": "successful completion only"}},
    "0162": {"name": "Route of administration", "kind": "HL7", "values": {
        "IV": "intravenous", "PO": "oral", "IM": "intramuscular", "SC": "subcutaneous"}, "partial": True},
    "0190": {"name": "Address type", "kind": "HL7", "values": {
        "H": "home", "M": "mailing", "B": "business", "C": "current or temporary", "P": "permanent"}, "partial": True},
    "0200": {"name": "Name type", "kind": "HL7", "values": {
        "L": "legal", "A": "alias", "D": "display", "M": "maiden", "B": "birth"}, "partial": True},
    "0201": {"name": "Telecommunication use code", "kind": "HL7", "values": {
        "PRN": "primary residence number", "WPN": "work number", "ORN": "other residence number",
        "NET": "e-mail address", "EMR": "emergency number"}, "partial": True},
    "0202": {"name": "Telecommunication equipment type", "kind": "HL7", "values": {
        "PH": "telephone", "CP": "cellular (mobile) phone", "FX": "fax", "Internet": "Internet address"}, "partial": True},
    "0203": {"name": "Identifier type", "kind": "HL7, extensible", "values": {
        "MR": "medical record number", "AN": "account number", "VN": "visit number",
        "PI": "patient internal identifier", "PT": "patient external identifier", "SS": "Social Security number",
        "DL": "driver's licence", "MA": "Medicaid number", "MC": "Medicare number", "MB": "member number",
        "SN": "subscriber number", "NPI": "National Provider Identifier", "DN": "doctor number",
        "PRN": "provider number", "EI": "employee number", "MD": "medical licence number",
        "DEA": "Drug Enforcement Administration registration", "XX": "organization identifier",
        "U": "unspecified"}, "partial": True},
    "0270": {"name": "Document type", "kind": "User", "values": {
        "HP": "history and physical", "DS": "discharge summary", "OP": "operative report",
        "CN": "consultation", "PN": "procedure note"}, "partial": True},
    "0271": {"name": "Document completion status", "kind": "HL7", "values": {
        "DI": "dictated", "DO": "documented", "IP": "in progress", "IN": "incomplete",
        "PA": "pre-authenticated", "AU": "authenticated", "LA": "legally authenticated"}},
    "0278": {"name": "Filler status code", "kind": "HL7, extended locally", "values": {
        "Pending": "pending", "Waitlist": "waitlist", "Booked": "booked", "Started": "started",
        "Complete": "complete", "Cancelled": "cancelled", "Dc": "discontinued while in progress",
        "Discontinued": "discontinued while in progress", "Deleted": "deleted", "Blocked": "blocked",
        "Overbook": "overbooked", "Noshow": "no show"}, "case_insensitive": True},
    "0322": {"name": "Completion status", "kind": "HL7", "values": {
        "CP": "complete", "RE": "refused", "NA": "not administered", "PA": "partially administered"}},
    "0326": {"name": "Visit indicator", "kind": "HL7", "values": {
        "A": "account level", "V": "visit level"}, "partial": True},
    "0357": {"name": "Message error condition code", "kind": "HL7", "values": {
        "0": "message accepted", "100": "segment sequence error", "101": "required field missing",
        "102": "data type error", "103": "table value not found", "200": "unsupported message type",
        "201": "unsupported event code", "202": "unsupported processing ID", "203": "unsupported version ID",
        "204": "unknown key identifier", "205": "duplicate key identifier", "206": "application record locked",
        "207": "application internal error"}},
    "0430": {"name": "Mode of arrival", "kind": "User", "values": {
        "A": "ambulance", "C": "car", "F": "on foot", "H": "helicopter", "P": "public transport",
        "O": "other", "U": "unknown"}},
    "0443": {"name": "Provider role", "kind": "User", "values": {
        "AT": "attending", "AD": "admitting", "CP": "consulting", "RP": "referring", "PP": "primary care",
        "FHCP": "family health care professional"}, "partial": True},
    "0482": {"name": "Order type", "kind": "HL7", "values": {"I": "inpatient order", "O": "outpatient order"}},
    "0483": {"name": "Enterer authorization mode", "kind": "HL7", "values": {
        "EL": "electronic", "VO": "voice (verbal order)", "PH": "telephone", "PA": "paper", "FX": "fax",
        "IP": "in person", "EM": "e-mail", "MA": "mail", "RE": "reflexive", "VC": "video-conference"}},
    "0485": {"name": "Extended priority codes", "kind": "User", "values": {
        "S": "stat", "A": "as soon as possible", "R": "routine", "P": "pre-op", "T": "timing critical"}, "partial": True},
    "0490": {"name": "Specimen reject reason", "kind": "HL7", "values": {
        "RH": "hemolysis", "RC": "clotting", "QS": "quantity not sufficient", "RB": "broken container"}, "partial": True},
    "0516": {"name": "Error severity", "kind": "HL7", "values": {
        "E": "error", "W": "warning", "I": "information"}},
    "ROL-2": {"name": "Action code", "kind": "HL7", "values": {"AD": "add", "UP": "update", "DE": "delete"}, "partial": True},
    "RGS-2": {"name": "Segment action code", "kind": "HL7", "values": {"A": "add", "D": "delete", "U": "update"}},
    "TXA-19": {"name": "Document availability status", "kind": "HL7", "values": {
        "AV": "available", "CA": "deleted", "OB": "obsolete", "UN": "unavailable"}},
}


def _is_user_table(t: dict) -> bool:
    return t.get("kind", "").startswith("User")


def decode_code(table_id: str, value: str) -> dict:
    """Look a value up in a code table. Returns a dict with keys value, table, table_name,
    kind ('HL7' or 'User'), meaning (str or None), found (bool) and note (str)."""
    t = CODE_TABLES.get(table_id)
    if t is None:
        return {"value": value, "table": table_id, "table_name": "", "kind": "", "meaning": None,
                "found": False, "note": "table not in this tool's dictionary"}
    values = t.get("values", {})
    key = value
    if t.get("case_insensitive"):
        lower = {k.lower(): k for k in values}
        key = lower.get(value.lower(), value)
    meaning = values.get(key)
    notes: List[str] = []
    user = _is_user_table(t)
    if meaning is not None and t.get("values_label"):
        meaning = "%s (%s)" % (meaning, t["values_label"])
    alt = t.get("alt_values", {}).get(value)
    if alt:
        alt_text = "%s: %s" % (t.get("alt_label", "alternate"), alt)
        meaning = alt_text if meaning is None else "%s; %s" % (meaning, alt_text)
    if user:
        notes.append("user-defined table: meaning is site-defined")
    if meaning is None:
        if user:
            notes.append("local value, not among the suggested values")
        elif t.get("partial"):
            notes.append("not among the values this tool lists")
        else:
            notes.append("not a value of this HL7 table (invalid or local extension)")
    if t.get("note"):
        notes.append(t["note"])
    return {"value": value, "table": table_id, "table_name": t.get("name", ""),
            "kind": "User" if user else "HL7", "meaning": meaning, "found": meaning is not None,
            "note": "; ".join(notes)}


def describe_code(table_id: str, value: str, with_note: bool = True) -> str:
    """Short human text: 'E = emergency (table 0004 Patient class, user-defined: ...)'."""
    if value == NULL:
        return 'explicit null "" (delete the stored value)'
    d = decode_code(table_id, value)
    label = "table %s %s" % (table_id, d["table_name"]) if table_id[:1].isdigit() else d["table_name"]
    meaning = d["meaning"] if d["meaning"] else "?"
    s = "%s = %s (%s" % (value, meaning, label.strip())
    if with_note and d["note"]:
        s += "; " + d["note"]
    return s + ")"


# ---------------------------------------------------------------------------
# Common extractors
# ---------------------------------------------------------------------------

def patient_id(msg: Message) -> str:
    """The MRN: the PID-3 repetition with type code MR, else the first repetition, else PID-2/PID-4."""
    ids = msg.get_all("PID-3.1")
    types = msg.get_all("PID-3.5")
    for i, t in enumerate(types):
        if t == "MR" and i < len(ids) and ids[i]:
            return ids[i]
    for v in ids:
        if v and v != NULL:
            return v
    return msg.get("PID-2.1") or msg.get("PID-4.1")


def visit_number(msg: Message) -> str:
    v = msg.get("PV1-19.1")
    return "" if v == NULL else v


def account_number(msg: Message) -> str:
    v = msg.get("PID-18.1")
    return "" if v == NULL else v


def message_time(msg: Message) -> Optional[HL7Time]:
    return parse_ts(msg.get("MSH-7.1"))


def event_time(msg: Message, fields: Sequence[str] = DEFAULT_TIME_FIELDS) -> Tuple[Optional[HL7Time], Optional[str]]:
    """First parseable timestamp among ``fields`` (default EVN-6, then EVN-2, then MSH-7)."""
    for f in fields:
        path = f if "." in f else f + ".1"
        try:
            ts = parse_ts(msg.get(path))
        except ValueError:
            ts = None
        if ts is not None:
            return ts, f
    return None, None


def is_test_patient(msg: Message, surnames: Iterable[str] = DEFAULT_TEST_SURNAMES) -> bool:
    fam = msg.get("PID-5.1").upper()
    return bool(fam) and fam in {s.upper() for s in surnames}


def format_location(msg: Message, path: str = "PV1-3") -> str:
    """'KVED / ED14 / A' from a PL field (point of care, room, bed; facility omitted)."""
    parts = [msg.get("%s.%d" % (path, i)) for i in (1, 2, 3)]
    if any(p == NULL for p in parts) or msg.get_raw(path) == NULL:
        return "(cleared)"
    parts = [p for p in parts if p]
    return " / ".join(parts)


def adt_fields(msg: Message) -> dict:
    """The fields the census tools track, from one ADT message."""
    loc_raw = msg.get_raw("PV1-3")
    return {
        "event": msg.trigger,
        "mrn": patient_id(msg),
        "visit": visit_number(msg),
        "account": account_number(msg),
        "family": msg.get("PID-5.1"),
        "class": msg.get("PV1-2"),
        "ptype": msg.get("PV1-18"),
        "location_raw": loc_raw,
        "unit": msg.get("PV1-3.1"),
        "room": msg.get("PV1-3.2"),
        "bed": msg.get("PV1-3.3"),
        "facility": msg.get("PV1-3.4.1"),
        "prior_unit": msg.get("PV1-6.1"),
        "prior_room": msg.get("PV1-6.2"),
        "attending": msg.get("PV1-7.1"),
        "disposition": msg.get("PV1-36"),
        "admit_time": msg.get("PV1-44.1"),
        "discharge_time": msg.get("PV1-45.1"),
        "pending_unit": msg.get("PV1-42.1"),
    }


# ---------------------------------------------------------------------------
# describe_event
# ---------------------------------------------------------------------------

def _hhmm(ts: Optional[HL7Time]) -> str:
    return ts.local.strftime("%H:%M") if ts else "?"


def _class_label(code: str) -> str:
    if not code:
        return ""
    if code == NULL:
        return "(class cleared)"
    m = CODE_TABLES["0004"]["values"].get(code)
    return m if m else "class-%s" % code


def describe_event(msg: Message, time_fields: Sequence[str] = DEFAULT_TIME_FIELDS) -> str:
    """One plain sentence saying what happened, for example:
    'A04 Register a patient: emergency patient registered into KVED / WR at 14:31 (message sent 14:32)'.
    """
    code, trig = msg.message_code, msg.trigger
    if not code:
        return "Unreadable message: no message type in MSH-9"
    et, _src = event_time(msg, time_fields)
    mt = message_time(msg)
    when = ""
    if et is not None:
        when = " at %s" % _hhmm(et)
        if mt is not None and (et.local.date() != mt.local.date()):
            when = " at %s" % et.local.strftime("%Y-%m-%d %H:%M")
        if mt is not None:
            when += " (message sent %s)" % _hhmm(mt)
    name = EVENT_NAMES.get(trig, "")
    head = "%s %s" % (trig, name) if code == "ADT" else "%s %s" % (msg.type_label, name)
    head = head.strip()

    if code == "ADT":
        cls = _class_label(msg.get("PV1-2"))
        cls_p = (cls + " patient") if cls else "patient"
        loc = format_location(msg) or "an unspecified location"
        prior = format_location(msg, "PV1-6")
        disp = msg.get("PV1-36")
        what = {
            "A01": "%s admitted to %s" % (cls_p, loc),
            "A02": "patient transferred from %s to %s" % (prior or "the previous location (PV1-6 empty)", loc),
            "A03": "%s discharged from %s%s" % (cls_p, loc,
                    (" with discharge disposition %s (site-defined code, table 0112)" % disp) if disp else ""),
            "A04": "%s registered into %s" % (cls_p, loc),
            "A05": "patient pre-admitted%s for %s" % ((" as " + cls) if cls else "", loc),
            "A06": "patient changed to %s at %s" % (cls or "inpatient", loc),
            "A07": "patient changed to %s at %s" % (cls or "outpatient", loc),
            "A08": "patient or visit information updated (%s at %s); compare with the previous message to see what changed" % (cls_p, loc),
            "A09": "patient departing %s for a temporary location" % loc,
            "A10": "patient arriving at %s" % loc,
            "A11": "admission or registration cancelled (visit %s)" % (visit_number(msg) or "?"),
            "A12": "transfer cancelled: patient back at %s" % loc,
            "A13": "discharge cancelled: visit reopened at %s" % loc,
            "A14": "admission pending to %s" % loc,
            "A15": "transfer pending from %s to %s" % (loc, format_location(msg, "PV1-42") or "an unspecified location"),
            "A16": "discharge pending from %s" % loc,
            "A21": "patient left on a leave of absence from %s" % loc,
            "A22": "patient returned from a leave of absence to %s" % loc,
        }.get(trig)
        if trig == "A40":
            old = msg.get("MRG-1.1")
            what = "patient record %s merged into surviving record %s" % (old or "?", patient_id(msg) or "?")
        elif trig == "A20":
            bed = format_location(msg, "NPU-1")
            st = msg.get("NPU-2")
            what = "bed %s status is now %s" % (bed or "?", describe_code("0116", st, with_note=False) if st else "?")
        if what is None:
            what = "ADT event %s for %s at %s" % (trig or "?", cls_p, loc)
        return "%s: %s%s" % (head, what, when)

    if code in ("ORU",) and trig == "R01":
        obr_n = len(msg.segs("OBR"))
        test = msg.get("OBR-4.2") or msg.get("OBR-4.1") or "a test"
        status = msg.get("OBR-25")
        n_obx = 0
        n_abn = 0
        n_crit = 0
        for i, _s in enumerate(msg.segs("OBX"), start=1):
            n_obx += 1
            fl = msg.get("OBX[%d]-8" % i)
            if fl and fl not in ("N",):
                n_abn += 1
            if fl in ("HH", "LL", "AA"):
                n_crit += 1
        st = (", report status " + describe_code("0123", status, with_note=False)) if status else ""
        extra = "" if obr_n <= 1 else " (+%d more report headers)" % (obr_n - 1)
        crit = (", %d critical" % n_crit) if n_crit else ""
        return "%s: result for %s%s%s: %d values, %d flagged abnormal%s%s" % (
            head, test, extra, st, n_obx, n_abn, crit, when)
    if code in ("ORM", "OML", "OMG", "OMI"):
        oc = msg.get("ORC-1")
        test = msg.get("OBR-4.2") or msg.get("OBR-4.1") or "an order"
        return "%s: order control %s for %s%s" % (head, describe_code("0119", oc, with_note=False) if oc else "?", test, when)
    if code == "SIU":
        st = msg.get("SCH-25.1")
        return "%s: appointment %s, filler status %s%s" % (head, msg.get("SCH-2.1") or msg.get("SCH-1.1") or "?", st or "?", when)
    if code == "MDM":
        return "%s: document %s, completion status %s%s" % (
            head, msg.get("TXA-2") or "?", describe_code("0271", msg.get("TXA-17"), with_note=False) if msg.get("TXA-17") else "?", when)
    if code == "DFT":
        return "%s: %d financial transaction(s) posted%s" % (head, len(msg.segs("FT1")), when)
    if code == "ACK":
        ack = msg.get("MSA-1")
        err = msg.get("ERR-7") or msg.get("MSA-3")
        return "%s: acknowledgment %s for message %s%s%s" % (
            head, describe_code("0008", ack, with_note=False) if ack else "?", msg.get("MSA-2") or "?",
            (": " + err) if err else "", when)
    if code in ("RDE", "RDS", "RAS", "RGV"):
        drug = (msg.get("RXE-2.2") or msg.get("RXD-2.2") or msg.get("RXA-5.2") or msg.get("RXG-4.2") or "a medication")
        return "%s: pharmacy message about %s%s" % (head, drug, when)
    return "%s: message received%s" % (head, when)


# ---------------------------------------------------------------------------
# De-identification helper
# ---------------------------------------------------------------------------

_DROP_SEGMENTS = ("NK1", "GT1", "IN1", "IN2", "IN3")


def make_key(key: Optional[str]) -> Tuple[bytes, bool]:
    """Return (key bytes, generated?). A random key is generated when none is supplied."""
    if key:
        return key.encode("utf-8"), False
    return os.urandom(32), True


def pseudonym(value: str, key: bytes) -> str:
    """Keyed hash (HMAC-SHA256) of an identifier, shortened: 'X' + 11 upper-case hex digits.
    The same value and key always give the same token, so joins across feeds still work."""
    digest = hmac.new(key, value.encode("utf-8"), hashlib.sha256).hexdigest()
    return "X" + digest[:11].upper()


def _tokenise_cx(raw: str, d: Delimiters, key: bytes, drop_types=("SS", "DL")) -> str:
    if not raw or raw == NULL:
        return raw
    out = []
    for rep in raw.split(d.repetition):
        comps = rep.split(d.component)
        if len(comps) >= 5 and comps[4] in drop_types:
            continue  # Social Security or driver's licence numbers: removed outright
        if comps[0] and comps[0] != NULL:
            comps[0] = pseudonym(decode_escapes(comps[0], d), key)
        out.append(d.component.join(comps))
    return d.repetition.join(out)


def _tokenise_ei(raw: str, d: Delimiters, key: bytes) -> str:
    if not raw or raw == NULL:
        return raw
    comps = raw.split(d.component)
    if comps[0]:
        comps[0] = pseudonym(decode_escapes(comps[0], d), key)
    return d.component.join(comps)


def _tokenise_eip(raw: str, d: Delimiters, key: bytes) -> str:
    if not raw or raw == NULL:
        return raw
    comps = raw.split(d.component)
    for i, c in enumerate(comps[:2]):
        subs = c.split(d.subcomponent)
        if subs[0]:
            subs[0] = pseudonym(decode_escapes(subs[0], d), key)
        comps[i] = d.subcomponent.join(subs)
    return d.component.join(comps)


def _year_only(raw: str) -> str:
    if not raw or raw == NULL:
        return raw
    m = re.match(r"\d{4}", raw)
    return m.group(0) if m else ""


def deidentify(msg: Message, key: bytes, test_surnames: Iterable[str] = DEFAULT_TEST_SURNAMES) -> Tuple[Message, List[str]]:
    """Return (scrubbed copy, list of actions taken). Convenience only - read the limits.

    Removes: patient names (PID-5, 6, 9; MRG-7), address (PID-11, PID-12), phone and e-mail
    (PID-13, PID-14), SSN (PID-19 and any PID-3 repetition of type SS), driver's licence
    (PID-20 and type DL), birth place (PID-23), and the whole NK1 (next of kin), GT1
    (guarantor), IN1, IN2 and IN3 (insurance) segments.
    Replaces with a keyed hash (HMAC-SHA256, see :func:`pseudonym`): patient identifiers
    (PID-2, PID-3, PID-4, PID-21), account (PID-18), visit and preadmit numbers (PV1-19,
    PV1-50, PV1-5), merge identifiers (MRG-1 to MRG-6) and order numbers (ORC-2, ORC-3,
    ORC-4, OBR-2, OBR-3, SPM-2), so joins across messages still work under one key.
    Reduces date of birth (PID-7) and death date (PID-29) to the year.
    Leaves intact: event type, patient class, locations, timestamps, codes, results. A test
    patient surname (ZZTEST) is kept so test traffic can still be filtered.

    Limits (state them whenever you use this): this is NOT a certified de-identification
    method and does not meet HIPAA Safe Harbor or Expert Determination on its own. Free text
    (NTE-3, OBX-5 of type TX/FT/ED, PV2-3, OBR-13, DG1-4) is not scanned and can carry names
    and dates. Event timestamps are kept, and timestamps plus locations can re-identify a
    patient. Staff identities (EVN-5, PV1-7, ORC-12, OBX-16) are kept. Z-segments are kept
    unchanged because their layout is site-defined. Without --key a random key is used, so
    tokens only match within one run. Use it for demos and triage, not for releasing data.
    """
    out = msg.copy()
    d = out.delims
    actions: List[str] = []
    tests = {s.upper() for s in test_surnames}
    kept = []
    for seg in out.segments:
        if seg.id in _DROP_SEGMENTS:
            actions.append("dropped %s segment" % seg.id)
            continue
        kept.append(seg)
    out.segments = kept

    def setf(seg: Segment, n: int, value: str, why: str) -> None:
        old = seg.field_raw(n)
        if old is None or old == value:
            return
        if old == "" and value == "":
            return
        seg.set_field(n, value)
        actions.append("%s-%d %s" % (seg.id, n, why))

    for seg in out.segments:
        if seg.id == "PID":
            for n in (2, 3, 4, 18, 21):
                raw = seg.field_raw(n)
                if raw:
                    setf(seg, n, _tokenise_cx(raw, d, key), "pseudonymised")
            for n in (5, 6, 9):
                raw = seg.field_raw(n)
                if raw and raw != NULL:
                    fam = raw.split(d.repetition)[0].split(d.component)[0].upper()
                    setf(seg, n, "ZZTEST" if (n == 5 and fam in tests) else "", "name removed")
            for n in (11, 12, 13, 14, 19, 20, 23):
                raw = seg.field_raw(n)
                if raw and raw != NULL:
                    setf(seg, n, "", "removed")
            for n in (7, 29):
                raw = seg.field_raw(n)
                if raw:
                    setf(seg, n, _year_only(raw), "reduced to year")
        elif seg.id == "PV1":
            for n in (5, 19, 50):
                raw = seg.field_raw(n)
                if raw:
                    setf(seg, n, _tokenise_cx(raw, d, key), "pseudonymised")
        elif seg.id == "MRG":
            for n in range(1, 7):
                raw = seg.field_raw(n)
                if raw:
                    setf(seg, n, _tokenise_cx(raw, d, key), "pseudonymised")
            raw = seg.field_raw(7)
            if raw:
                setf(seg, 7, "", "name removed")
        elif seg.id in ("ORC", "OBR"):
            for n in ((2, 3, 4) if seg.id == "ORC" else (2, 3)):
                raw = seg.field_raw(n)
                if raw:
                    setf(seg, n, _tokenise_ei(raw, d, key), "pseudonymised")
        elif seg.id == "SPM":
            raw = seg.field_raw(2)
            if raw:
                setf(seg, 2, _tokenise_eip(raw, d, key), "pseudonymised")
    return out, actions
