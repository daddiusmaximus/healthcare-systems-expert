#!/usr/bin/env python3
"""adt_census.py - replay an HL7 v2 ADT feed into the state of the floor.

Hospital systems emit events, not states. This tool rebuilds state (who is where, in what
patient class, since when) by replaying ADT messages in event-time order, then answers:

* ``--at TIME``      census snapshot at a moment, grouped by unit, room, patient class or ED area
* ``--every 15m``    census time series as CSV (or JSON)
* ``--journey ID``   one visit's state changes, waiting-room time, boarding time, length of stay
* ``--ed-summary``   ED arrivals per hour, waiting-room census and peak, arrival-to-room times,
                     length of stay by exit type, boarders
* ``--quality``      data-quality report (no-change updates, cancels, duplicates, test traffic,
                     event-time versus message-time lag, visits never closed, skipped messages)

How the replay works (state machine keyed by visit number PV1-19, falling back to account
number PID-18, then the patient identifier PID-3):

* Event time is EVN-6, then EVN-2, then MSH-7 (``--time-fields``). Messages are sorted by
  event time, so out-of-order delivery is handled. Ties keep file order.
* Duplicates are dropped on (MSH-3, MSH-4, MSH-10). Test traffic is dropped by default
  (surname ZZTEST, or MSH-11 not ``P``).
* A01 admit, A04 register, A05 pre-admit (not counted as present), A06 / A07 class change,
  A02 transfer, A03 discharge, A08 update (diffed against the current state to tell a real
  location or class change from noise), A21 / A22 leave of absence, A40 merge (the old MRN
  is re-pointed to the survivor), and the cancels A11 (of A01/A04), A12 (of A02) and A13 (of A03).
* Cancels, default "as corrected": a cancel and the event it cancels are both removed before
  replay, so the history reads as if the cancelled event never happened (an A11 that voids a
  registration removes that visit entirely). With ``--as-recorded`` the cancelled event stays
  and the cancel rolls the state back at the moment it was entered, which is what a live
  tracking board showed.
* Unknown or unhandled trigger events are counted and reported, never fatal.

What it does not do
-------------------
* It cannot see what the feed does not carry. If a site rooms ED patients without sending an
  A02 or an A08 with a changed PV1-3, the waiting room will look full. If the inpatient class
  only changes when the patient reaches the unit, boarding is invisible in ADT (use the admit or
  bed-request order instead). PV1-3 is the assigned bed, not the physical position.
* It does not link two different visit numbers (some sites open a new inpatient encounter
  for an ED admission; join those with the account number or an order feed yourself).
* Discharge-disposition codes (table 0112) are user-defined: left-without-being-seen codes
  must be supplied with ``--lwbs-codes``; there is no default.
* It holds everything in memory; it is meant for files of up to a few hundred thousand messages.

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
from bisect import bisect_right
from collections import Counter, OrderedDict, defaultdict
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Sequence, Set, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hl7v2  # noqa: E402

HANDLED = {"A01", "A02", "A03", "A04", "A05", "A06", "A07", "A08", "A11", "A12", "A13",
           "A21", "A22", "A40"}
CANCELS = {"A11": ("A01", "A04"), "A12": ("A02",), "A13": ("A03",)}
REGISTRATIONS = ("A01", "A04", "A05")

EXAMPLES = """examples:
  python adt_census.py feed.hl7                       snapshot at end of feed + data quality
  python adt_census.py feed.hl7 --at 20261206150000-0600 --by area --list
  python adt_census.py feed.hl7 --every 15m --by area --from "2026-12-06 12:00" > wr.csv
  python adt_census.py feed.hl7 --journey 3104458821
  python adt_census.py feed.hl7 --ed-summary --lwbs-codes LWBS,LWOBS
  python adt_census.py feed.hl7 --quality --format json
  type feed.hl7 | python adt_census.py -               (read standard input)

site patterns (defaults follow the fictional Kestrel Valley Medical Center):
  --ed-units KVED  --waiting-rooms WR  --hallway-prefix H  --results-pending RP
  --triage-prefix TR  --time-fields EVN-6,EVN-2,MSH-7  --boarding-classes I
"""


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------

@dataclass
class Config:
    time_fields: Tuple[str, ...] = hl7v2.DEFAULT_TIME_FIELDS
    ed_units: Set[str] = field(default_factory=lambda: {"KVED"})
    waiting_rooms: Set[str] = field(default_factory=lambda: {"WR"})
    hallway_prefixes: Tuple[str, ...] = ("H",)
    results_pending: Set[str] = field(default_factory=lambda: {"RP"})
    triage_prefixes: Tuple[str, ...] = ("TR",)
    lwbs_codes: Set[str] = field(default_factory=set)
    drop_test: bool = True
    test_surnames: Set[str] = field(default_factory=lambda: {"ZZTEST"})
    boarding_classes: Set[str] = field(default_factory=lambda: {"I"})
    as_recorded: bool = False
    assume_offset: Optional[int] = None   # minutes; None = most common offset seen in the feed
    lag_warn_minutes: float = 60.0


@dataclass
class Record:
    seq: int
    msg_index: int
    event: str
    hl7time: hl7v2.HL7Time
    time_source: str
    msg_hl7time: Optional[hl7v2.HL7Time]
    key: str
    f: dict
    mrg_ids: List[str]
    time: Optional[datetime] = None
    msg_time: Optional[datetime] = None


@dataclass
class State:
    key: str
    visit: str = ""
    account: str = ""
    mrn: str = ""
    status: str = "active"   # preadmit | active | leave | discharged | cancelled
    pclass: str = ""
    ptype: str = ""
    unit: str = ""
    room: str = ""
    bed: str = ""
    facility: str = ""
    attending: str = ""
    arrival: Optional[datetime] = None
    discharge: Optional[datetime] = None
    disposition: str = ""

    def loc(self) -> str:
        return " / ".join(p for p in (self.unit, self.room, self.bed) if p) or "(no location)"

    def copy(self) -> "State":
        return replace(self)


@dataclass
class Transition:
    time: datetime
    event: str
    seq: int
    state: State
    change: str


TRACKED = ("status", "pclass", "ptype", "unit", "room", "bed", "attending", "mrn")
LABELS = {"status": "status", "pclass": "class", "ptype": "patient type", "attending": "attending",
          "mrn": "MRN"}


# ---------------------------------------------------------------------------
# Replay engine
# ---------------------------------------------------------------------------

class Replay:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.records: List[Record] = []
        self.visits: Dict[str, List[Transition]] = OrderedDict()
        self._times: Dict[str, List[datetime]] = {}
        self.current: Dict[str, State] = {}
        self.aliases: Dict[str, str] = {}
        self.q: Counter = Counter()
        self.skipped: Counter = Counter()
        self.applied: Counter = Counter()
        self.unknown_events: Counter = Counter()
        self.a08: Counter = Counter()
        self.cancels: Counter = Counter()
        self.cancel_unmatched: Counter = Counter()
        self.time_sources: Counter = Counter()
        self.lags: List[float] = []
        self.midstream: Set[str] = set()
        self.cancelled_seqs: Set[int] = set()
        self.cancel_target: Dict[int, int] = {}
        self.voided_visits: Set[str] = set()
        self.feed_start: Optional[datetime] = None
        self.feed_end: Optional[datetime] = None
        self.display_offset = 0
        self.has_offsets = False
        self.parse_issues: List[str] = []

    # -- loading ----------------------------------------------------------------
    def load(self, messages: Sequence[hl7v2.Message]) -> None:
        cfg = self.cfg
        seen: Dict[Tuple[str, str, str], int] = {}
        offsets: Counter = Counter()
        test_ids: Set[str] = set()
        for seq, msg in enumerate(messages):
            self.q["messages read"] += 1
            if msg.issues:
                self.q["messages with parse issues"] += 1
            code = msg.message_code
            if not code:
                self.skipped["unreadable: no message type in MSH-9"] += 1
                continue
            if code != "ADT":
                self.skipped["not ADT (%s)" % msg.type_label] += 1
                continue
            key3 = msg.dedup_key()
            if key3[2]:
                if key3 in seen:
                    self.q["duplicates dropped"] += 1
                    continue
                seen[key3] = msg.index
            else:
                self.q["messages without control ID (MSH-10), not de-duplicated"] += 1
            if cfg.drop_test:
                pid = msg.processing_id
                if pid and pid != "P":
                    self.q["test traffic dropped (MSH-11 not P)"] += 1
                    continue
                if hl7v2.is_test_patient(msg, cfg.test_surnames):
                    self.q["test patients dropped (messages)"] += 1
                    test_ids.add(hl7v2.patient_id(msg))
                    continue
            trig = msg.trigger
            if trig not in HANDLED:
                self.unknown_events[trig or "(none)"] += 1
                continue
            ts, src = hl7v2.event_time(msg, cfg.time_fields)
            if ts is None:
                self.skipped["no usable timestamp in %s" % ",".join(cfg.time_fields)] += 1
                continue
            f = hl7v2.adt_fields(msg)
            mrg: List[str] = []
            if trig == "A40":
                ids = msg.get_all("MRG-1.1")
                types = msg.get_all("MRG-1.5")
                mr = [v for i, v in enumerate(ids) if i < len(types) and types[i] == "MR" and v]
                mrg = mr or [v for v in ids[:1] if v]
                if not mrg or not f["mrn"]:
                    self.skipped["A40 without MRG-1 or PID-3"] += 1
                    continue
            key = ("visit:" + f["visit"]) if f["visit"] else ("account:" + f["account"]) if f["account"] \
                else ("patient:" + f["mrn"]) if f["mrn"] else ""
            if not key and trig != "A40":
                self.skipped["no visit, account or patient identifier"] += 1
                continue
            mt = hl7v2.message_time(msg)
            for t in (ts, mt):
                if t is not None and t.has_offset:
                    offsets[t.offset_minutes] += 1
            if not ts.has_offset:
                self.q["event times without time-zone offset"] += 1
            self.time_sources[src] += 1
            self.records.append(Record(seq, msg.index, trig, ts, src, mt, key, f, mrg))
        self.q["distinct test patients dropped"] = len(test_ids)
        self.has_offsets = bool(offsets)
        if cfg.assume_offset is not None:
            assume = cfg.assume_offset
        else:
            assume = offsets.most_common(1)[0][0] if offsets else 0
        self.display_offset = assume
        for r in self.records:
            r.time = r.hl7time.aware(assume)
            r.msg_time = r.msg_hl7time.aware(assume) if r.msg_hl7time else None
            if r.msg_time is not None:
                self.lags.append((r.msg_time - r.time).total_seconds() / 60.0)
        self.records.sort(key=lambda r: (r.time, r.seq))
        if self.records:
            self.feed_start = self.records[0].time
            self.feed_end = self.records[-1].time

    # -- cancel matching (pass 1) ----------------------------------------------
    def _match_cancels(self) -> None:
        by_key: Dict[str, List[Record]] = defaultdict(list)
        for r in self.records:
            by_key[r.key].append(r)
        hist: Dict[str, List[Record]] = defaultdict(list)
        for r in self.records:
            if r.event not in CANCELS:
                hist[r.key].append(r)
                continue
            targets = CANCELS[r.event]
            match = None
            for cand in reversed(hist[r.key]):
                if cand.event in targets and cand.seq not in self.cancelled_seqs:
                    match = cand
                    break
            if match is None:  # target delivered earlier but stamped later than the cancel
                later = [c for c in by_key[r.key] if c.event in targets and c.seq < r.seq
                         and c.seq not in self.cancelled_seqs and c.time > r.time]
                match = later[-1] if later else None
            if match is None:
                self.cancel_unmatched[r.event] += 1
                self.cancelled_seqs.add(r.seq)
                continue
            self.cancels[r.event] += 1
            self.cancelled_seqs.update((r.seq, match.seq))
            self.cancel_target[r.seq] = match.seq
            if r.event == "A11":
                others = [c for c in hist[r.key] if c.event in REGISTRATIONS and c.seq not in self.cancelled_seqs]
                if not others:  # the registration itself was entered in error: void the visit
                    self.voided_visits.add(r.key)
                    for c in by_key[r.key]:
                        if c.time <= r.time or c.seq < r.seq:
                            self.cancelled_seqs.add(c.seq)

    # -- replay (pass 2) --------------------------------------------------------
    def run(self) -> None:
        self._match_cancels()
        for r in self.records:
            if not self.cfg.as_recorded and r.seq in self.cancelled_seqs:
                continue
            if self.cfg.as_recorded and r.event in CANCELS and r.seq not in self.cancel_target:
                continue  # unmatched cancel: nothing to roll back
            self.applied[r.event] += 1
            if r.event == "A40":
                self._merge(r)
            else:
                self._apply(r)
        for k, trans in self.visits.items():
            self._times[k] = [t.time for t in trans]

    def _resolve(self, mrn: str) -> str:
        seen = set()
        while mrn in self.aliases and mrn not in seen:
            seen.add(mrn)
            mrn = self.aliases[mrn]
        return mrn

    def _record(self, r: Record, before: Optional[State], new: State) -> bool:
        if before is None:
            change = "new visit: %s, class %s, at %s" % (new.status, new.pclass or "?", new.loc())
        else:
            diffs = []
            if (before.unit, before.room, before.bed) != (new.unit, new.room, new.bed):
                diffs.append("location %s -> %s" % (before.loc(), new.loc()))
            for a in TRACKED:
                if a in ("unit", "room", "bed"):
                    continue
                if getattr(before, a) != getattr(new, a):
                    diffs.append("%s %s -> %s" % (LABELS[a], getattr(before, a) or "(none)", getattr(new, a) or "(none)"))
            if not diffs:
                return False
            change = "; ".join(diffs)
        self.current[new.key] = new
        self.visits.setdefault(new.key, []).append(Transition(r.time, r.event, r.seq, new.copy(), change))
        return True

    def _set_location(self, st: State, f: dict) -> None:
        raw = f["location_raw"]
        if raw is None or raw == "":
            return                      # empty: no information, keep what we have
        if raw == hl7v2.NULL:
            st.unit = st.room = st.bed = ""
            return
        st.unit, st.room, st.bed = f["unit"], f["room"], f["bed"]
        if f["facility"]:
            st.facility = f["facility"]

    @staticmethod
    def _set_attr(st: State, attr: str, value: str) -> None:
        if value == hl7v2.NULL:
            setattr(st, attr, "")
        elif value:
            setattr(st, attr, value)

    def _prior_state(self, key: str, target_seq: int) -> Tuple[Optional[State], bool]:
        """State just before the transition created by target_seq. (state, found)."""
        trans = self.visits.get(key, [])
        for i, t in enumerate(trans):
            if t.seq == target_seq:
                return (trans[i - 1].state if i > 0 else None), True
        return None, False

    def _apply(self, r: Record) -> None:
        f, ev = r.f, r.event
        st = self.current.get(r.key)
        before = None
        if st is None:
            if ev in CANCELS:
                self.q["cancels for a visit never seen"] += 1
                return
            st = State(key=r.key, status="preadmit" if ev == "A05" else "active")
            if ev not in REGISTRATIONS:
                self.midstream.add(r.key)
        else:
            before = st
        new = st.copy()
        if f["visit"]:
            new.visit = f["visit"]
        if f["account"]:
            new.account = f["account"]
        if f["mrn"]:
            new.mrn = self._resolve(f["mrn"])
        if ev not in CANCELS:
            self._set_attr(new, "pclass", f["class"])
            self._set_attr(new, "ptype", f["ptype"])
            self._set_attr(new, "attending", f["attending"])
            self._set_location(new, f)

        if ev in ("A01", "A04"):
            new.status = "active"
            if new.arrival is None:
                admit = hl7v2.parse_ts(f["admit_time"])
                new.arrival = admit.aware(self.display_offset) if admit else r.time
        elif ev == "A05":
            if before is None:
                new.status = "preadmit"
        elif ev == "A06":
            new.status = "active"
            if not f["class"]:
                new.pclass = "I"
        elif ev == "A07":
            new.status = "active"
            if not f["class"]:
                new.pclass = "O"
        elif ev == "A02":
            if new.status in ("leave", "preadmit"):
                new.status = "active"
        elif ev == "A03":
            new.status = "discharged"
            dis = hl7v2.parse_ts(f["discharge_time"])
            new.discharge = dis.aware(self.display_offset) if dis else r.time
            new.disposition = f["disposition"] if f["disposition"] != hl7v2.NULL else ""
        elif ev == "A21":
            new.status = "leave"
        elif ev == "A22":
            new.status = "active"
        elif ev in CANCELS:   # only reached in --as-recorded mode
            prior, found = self._prior_state(r.key, self.cancel_target.get(r.seq, -1))
            if ev == "A11":
                if prior is None:
                    new.status = "cancelled"
                else:
                    new.status, new.pclass = prior.status, prior.pclass
                    new.unit, new.room, new.bed = prior.unit, prior.room, prior.bed
            elif ev == "A12":
                if prior is not None:
                    new.unit, new.room, new.bed = prior.unit, prior.room, prior.bed
                elif not found:
                    self._set_location(new, f)
            elif ev == "A13":
                new.status = "active"
                new.discharge = None
                new.disposition = ""
                if prior is not None:
                    new.unit, new.room, new.bed = prior.unit, prior.room, prior.bed
        if new.arrival is None and ev != "A05":
            new.arrival = r.time

        changed = self._record(r, before, new)
        if ev == "A08":
            if before is None:
                self.a08["first message for the visit"] += 1
            elif not changed:
                self.a08["no tracked change (noise)"] += 1
            else:
                if (before.unit, before.room, before.bed) != (new.unit, new.room, new.bed):
                    self.a08["location change"] += 1
                if before.pclass != new.pclass:
                    self.a08["patient class change"] += 1
                if (before.unit, before.room, before.bed) == (new.unit, new.room, new.bed) and before.pclass == new.pclass:
                    self.a08["other tracked change (type, attending, MRN)"] += 1
        elif not changed:
            self.q["events that changed nothing tracked (not A08)"] += 1

    def _merge(self, r: Record) -> None:
        survivor = self._resolve(r.f["mrn"])
        for old in r.mrg_ids:
            if old == survivor:
                continue
            self.aliases[old] = survivor
            self.q["merges (A40) applied"] += 1
            for key, st in list(self.current.items()):
                if st.mrn == old:
                    new = st.copy()
                    new.mrn = survivor
                    self._record(r, st, new)

    # -- queries -----------------------------------------------------------------
    def state_at(self, key: str, t: datetime) -> Optional[State]:
        times = self._times.get(key) or []
        i = bisect_right(times, t) - 1
        return self.visits[key][i].state if i >= 0 else None

    def since_at(self, key: str, t: datetime) -> Optional[Transition]:
        times = self._times.get(key) or []
        i = bisect_right(times, t) - 1
        return self.visits[key][i] if i >= 0 else None

    def in_ed(self, st: Optional[State]) -> bool:
        return st is not None and st.status == "active" and st.unit in self.cfg.ed_units

    def ed_area(self, st: State) -> str:
        room = (st.room or "").upper()
        cfg = self.cfg
        if room in {w.upper() for w in cfg.waiting_rooms}:
            return "waiting room"
        if room in {w.upper() for w in cfg.results_pending}:
            return "results pending"
        if any(room.startswith(p.upper()) for p in cfg.triage_prefixes if p):
            return "triage"
        if any(room.startswith(p.upper()) for p in cfg.hallway_prefixes if p):
            return "hallway"
        if not room:
            return "ED, no room"
        return "treatment space"

    def group_of(self, st: State, by: str) -> str:
        if by == "room":
            return "%s / %s" % (st.unit or "(no unit)", st.room or "(no room)")
        if by == "class":
            return st.pclass or "(none)"
        if by == "area":
            return self.ed_area(st) if self.in_ed(st) else "(outside ED)"
        return st.unit or "(no location)"

    def census(self, t: datetime) -> Tuple[List[Tuple[str, State, Transition]], Counter]:
        present = []
        other: Counter = Counter()
        for key in self.visits:
            tr = self.since_at(key, t)
            if tr is None:
                continue
            st = tr.state
            if st.status == "active":
                present.append((key, st, tr))
            else:
                other[st.status] += 1
        return present, other

    def area_intervals(self, key: str) -> List[Tuple[datetime, datetime, str]]:
        """(start, end, ED area) for every stretch the visit spent in the ED; an open stretch
        ends at the end of the feed."""
        trans = self.visits.get(key, [])
        out = []
        for i, t in enumerate(trans):
            if not self.in_ed(t.state):
                continue
            end = trans[i + 1].time if i + 1 < len(trans) else self.feed_end
            out.append((t.time, end, self.ed_area(t.state)))
        return out

    def ed_metrics(self, key: str) -> Optional[dict]:
        trans = self.visits.get(key, [])
        if not any(self.in_ed(t.state) for t in trans):
            return None
        end = self.feed_end
        arrival = None
        for t in trans:
            if t.state.arrival is not None:
                arrival = t.state.arrival
                break
        first_ed = next(t.time for t in trans if self.in_ed(t.state))
        arrival = min(arrival, first_ed) if arrival else first_ed
        area_minutes: Counter = Counter()
        roomed = None
        departure = None
        depart_state = None
        boarding_start = None
        was_in_ed = False
        for i, t in enumerate(trans):
            st = t.state
            nxt = trans[i + 1].time if i + 1 < len(trans) else (end if st.status in ("active", "leave") else t.time)
            if self.in_ed(st):
                was_in_ed = True
                # Back in the ED after leaving it: with --as-recorded a cancelled discharge or
                # transfer does this. The departure that counts is the last one.
                departure = None
                depart_state = None
                area = self.ed_area(st)
                area_minutes[area] += max(0.0, (nxt - t.time).total_seconds() / 60.0)
                if roomed is None and area in ("treatment space", "hallway", "results pending"):
                    roomed = t.time
                if boarding_start is None and st.pclass in self.cfg.boarding_classes:
                    boarding_start = t.time
            elif was_in_ed and departure is None:
                departure = t.time
                depart_state = st
        final = trans[-1].state
        if final.status == "cancelled":
            exit_type = "cancelled"
        elif departure is None:
            exit_type = "still in ED"
        elif depart_state.status == "discharged":
            if depart_state.disposition and depart_state.disposition in self.cfg.lwbs_codes:
                exit_type = "left without being seen"
            else:
                exit_type = "discharged from ED"
        elif depart_state.pclass in self.cfg.boarding_classes:
            exit_type = "admitted (moved to %s)" % "inpatient unit"
        else:
            exit_type = "moved to non-inpatient unit (observation or other)"
        stop = departure or end
        boarding = (stop - boarding_start).total_seconds() / 60.0 if boarding_start else None
        return {
            "key": key, "arrival": arrival, "roomed": roomed, "departure": departure,
            "exit_type": exit_type, "disposition": depart_state.disposition if depart_state else "",
            "waiting_minutes": area_minutes.get("waiting room", 0.0),
            "area_minutes": dict(area_minutes),
            "arrival_to_room_minutes": (roomed - arrival).total_seconds() / 60.0 if roomed else None,
            "ed_los_minutes": (stop - arrival).total_seconds() / 60.0 if stop else None,
            "ed_los_open": departure is None,
            "boarding_start": boarding_start, "boarding_minutes": boarding,
            "boarding_open": boarding_start is not None and departure is None,
            "waiting_open": self.in_ed(final) and self.ed_area(final) == "waiting room",
        }

    def find_keys(self, ident: str) -> List[str]:
        target = self._resolve(ident)
        out = []
        for key, trans in self.visits.items():
            st = trans[-1].state
            if ident in (st.visit, st.account) or target == st.mrn or key.split(":", 1)[-1] == ident:
                out.append(key)
                continue
            if any(t.state.mrn in (ident, target) for t in trans):
                out.append(key)
        return out


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def pct(values: List[float], p: float) -> Optional[float]:
    """Nearest-rank percentile (p in 0..100)."""
    v = sorted(x for x in values if x is not None)
    if not v:
        return None
    k = max(1, int(-(-p * len(v) // 100)))  # ceil
    return v[min(k, len(v)) - 1]


def stats(values: List[float]) -> dict:
    v = [x for x in values if x is not None]
    return {"n": len(v), "median": pct(v, 50), "p90": pct(v, 90), "max": max(v) if v else None}


def fmt_min(x: Optional[float]) -> str:
    return "-" if x is None else "%.0f" % x


def parse_interval(text: str) -> timedelta:
    m = re.fullmatch(r"\s*(\d+)\s*([smhd]?)\s*", text or "")
    if not m or int(m.group(1)) == 0:
        raise ValueError("bad interval %r (use 15m, 1h, 30s, 1d)" % text)
    n, unit = int(m.group(1)), m.group(2) or "m"
    return {"s": timedelta(seconds=n), "m": timedelta(minutes=n), "h": timedelta(hours=n),
            "d": timedelta(days=n)}[unit]


def floor_time(t: datetime, step: timedelta) -> datetime:
    base = t.replace(hour=0, minute=0, second=0, microsecond=0)
    n = (t - base) // step
    return base + n * step


class Out:
    """Formats datetimes in the display offset."""

    def __init__(self, offset_minutes: int, show_offset: bool):
        self.tz = timezone(timedelta(minutes=offset_minutes))
        self.show = show_offset
        self.label = hl7v2.format_offset(offset_minutes) if show_offset else "local time, no offset in feed"

    def t(self, dt: Optional[datetime], fmt: str = "%Y-%m-%d %H:%M") -> str:
        if dt is None:
            return "-"
        return dt.astimezone(self.tz).strftime(fmt)

    def iso(self, dt: Optional[datetime]) -> Optional[str]:
        if dt is None:
            return None
        d = dt.astimezone(self.tz)
        return d.isoformat() if self.show else d.replace(tzinfo=None).isoformat()


# ---------------------------------------------------------------------------
# Sections
# ---------------------------------------------------------------------------

def section_snapshot(rp: Replay, at: datetime, by: str, listing: bool, out: Out) -> dict:
    present, other = rp.census(at)
    groups: Counter = Counter(rp.group_of(st, by) for _k, st, _t in present)
    patients = [{
        "visit": st.visit, "account": st.account, "mrn": st.mrn, "class": st.pclass,
        "location": st.loc(), "group": rp.group_of(st, by), "since": out.iso(tr.time), "since_event": tr.event,
    } for _k, st, tr in sorted(present, key=lambda x: (rp.group_of(x[1], by), x[1].loc()))]
    return {"at": out.iso(at), "mode": "as recorded" if rp.cfg.as_recorded else "as corrected",
            "group_by": by, "present": len(present), "groups": dict(sorted(groups.items())),
            "on_leave": other.get("leave", 0), "preadmitted": other.get("preadmit", 0),
            "patients": patients if listing else None}


def render_snapshot(d: dict, out: Out, fmt: str) -> str:
    if fmt == "csv":
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n")
        if d["patients"] is not None:
            w.writerow(["at", "group", "visit", "account", "mrn", "class", "location", "since", "since_event"])
            for p in d["patients"]:
                w.writerow([d["at"], p["group"], p["visit"], p["account"], p["mrn"], p["class"], p["location"],
                            p["since"], p["since_event"]])
        else:
            w.writerow(["at", d["group_by"], "count"])
            for g, n in d["groups"].items():
                w.writerow([d["at"], g, n])
        return buf.getvalue()
    lines = ["Census at %s (%s), %s" % (d["at"].replace("T", " ")[:16], out.label, d["mode"]),
             "Present (status active): %d   on leave of absence: %d   pre-admitted, not arrived: %d"
             % (d["present"], d["on_leave"], d["preadmitted"]), "By %s:" % d["group_by"]]
    width = max([len(g) for g in d["groups"]] + [8])
    for g, n in d["groups"].items():
        lines.append("  %-*s %4d" % (width, g, n))
    if d["patients"]:
        lines.append("Patients:")
        for p in d["patients"]:
            lines.append("  visit %-12s MRN %-10s class %-3s %-24s since %s (%s)" % (
                p["visit"] or "-", p["mrn"] or "-", p["class"] or "-", p["location"],
                (p["since"] or "-").replace("T", " ")[:16], p["since_event"]))
    return "\n".join(lines) + "\n"


def section_series(rp: Replay, start: datetime, end: datetime, step: timedelta, by: str, out: Out) -> dict:
    rows = []
    groups: Set[str] = set()
    t = floor_time(start.astimezone(out.tz), step)
    guard = 0
    while t <= end and guard < 200000:
        present, _ = rp.census(t)
        c = Counter(rp.group_of(st, by) for _k, st, _t in present)
        groups.update(c)
        rows.append((t, len(present), c))
        t += step
        guard += 1
    cols = sorted(groups)
    return {"group_by": by, "step_minutes": step.total_seconds() / 60.0, "columns": cols,
            "rows": [{"time": out.iso(tm), "total": tot, **{g: c.get(g, 0) for g in cols}} for tm, tot, c in rows]}


def render_series(d: dict, fmt: str) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["time", "total"] + d["columns"])
    for r in d["rows"]:
        w.writerow([r["time"], r["total"]] + [r[g] for g in d["columns"]])
    return buf.getvalue()


def section_journey(rp: Replay, ident: str, out: Out) -> dict:
    keys = rp.find_keys(ident)
    journeys = []
    by_seq = {r.seq: r for r in rp.records}
    for key in keys:
        trans = rp.visits[key]
        removed = []
        if not rp.cfg.as_recorded:  # with --as-recorded the cancelled events are in the steps themselves
            for cancel_seq, target_seq in sorted(rp.cancel_target.items()):
                c, tgt = by_seq.get(cancel_seq), by_seq.get(target_seq)
                if c is not None and tgt is not None and c.key == key:
                    removed.append({"event": tgt.event, "time": out.iso(tgt.time),
                                    "cancelled_by": c.event, "cancel_time": out.iso(c.time)})
        final = trans[-1].state
        arrival = next((t.state.arrival for t in trans if t.state.arrival), trans[0].time)
        end = final.discharge if final.status == "discharged" else (trans[-1].time if final.status == "cancelled" else rp.feed_end)
        m = rp.ed_metrics(key)
        journeys.append({
            "key": key, "visit": final.visit, "account": final.account, "mrn": final.mrn,
            "final_status": final.status, "disposition": final.disposition,
            "arrival": out.iso(arrival), "end": out.iso(end),
            "total_los_minutes": (end - arrival).total_seconds() / 60.0 if end and arrival else None,
            "open": final.status in ("active", "leave"),
            "steps": [{"time": out.iso(t.time), "event": t.event, "change": t.change, "status": t.state.status,
                       "class": t.state.pclass, "location": t.state.loc()} for t in trans],
            "cancelled_events": removed,
            "ed": None if m is None else {
                "waiting_room_minutes": m["waiting_minutes"], "arrival_to_room_minutes": m["arrival_to_room_minutes"],
                "boarding_minutes": m["boarding_minutes"], "boarding_open": m["boarding_open"],
                "ed_los_minutes": m["ed_los_minutes"], "ed_los_open": m["ed_los_open"], "exit_type": m["exit_type"],
                "minutes_by_area": m["area_minutes"]},
        })
    return {"identifier": ident, "matches": len(journeys), "journeys": journeys}


def render_journey(d: dict, out: Out, fmt: str) -> str:
    if fmt == "csv":
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n")
        w.writerow(["visit", "time", "event", "status", "class", "location", "change"])
        for j in d["journeys"]:
            for s in j["steps"]:
                w.writerow([j["visit"], s["time"], s["event"], s["status"], s["class"], s["location"], s["change"]])
        return buf.getvalue()
    if not d["journeys"]:
        return "No visit found for identifier %r (searched visit, account and MRN, including merged MRNs)\n" % d["identifier"]
    lines = []
    for j in d["journeys"]:
        lines.append("Visit %s  account %s  MRN %s  (%s)" % (j["visit"] or "-", j["account"] or "-", j["mrn"] or "-", out.label))
        for s in j["steps"]:
            lines.append("  %s  %-4s %s" % ((s["time"] or "").replace("T", " ")[:16], s["event"], s["change"]))
        for c in j.get("cancelled_events", []):
            lines.append("  Removed as cancelled: %s at %s, cancelled by %s at %s (--as-recorded keeps it in the history)"
                         % (c["event"], (c["time"] or "").replace("T", " ")[:16],
                            c["cancelled_by"], (c["cancel_time"] or "").replace("T", " ")[:16]))
        lines.append("  Final status: %s%s; total length of stay %s min%s" % (
            j["final_status"], (", disposition %s (site-defined code)" % j["disposition"]) if j["disposition"] else "",
            fmt_min(j["total_los_minutes"]), " (still open at end of feed)" if j["open"] else ""))
        e = j["ed"]
        if e:
            lines.append("  ED: waiting room %s min; arrival to room %s min; ED length of stay %s min%s; exit: %s"
                         % (fmt_min(e["waiting_room_minutes"]), fmt_min(e["arrival_to_room_minutes"]),
                            fmt_min(e["ed_los_minutes"]), " (open)" if e["ed_los_open"] else "", e["exit_type"]))
            if e["boarding_minutes"] is not None:
                lines.append("  Boarding (inpatient class while still in the ED): %s min%s"
                             % (fmt_min(e["boarding_minutes"]), " (still boarding)" if e["boarding_open"] else ""))
        lines.append("")
    return "\n".join(lines)


def section_ed(rp: Replay, start: datetime, end: datetime, step: timedelta, out: Out) -> dict:
    metrics = [m for m in (rp.ed_metrics(k) for k in rp.visits) if m is not None]
    metrics = [m for m in metrics if start <= m["arrival"] <= end]
    arrivals: Counter = Counter(out.t(m["arrival"], "%Y-%m-%d %H:00") for m in metrics)
    wr_series = []
    t = floor_time(start.astimezone(out.tz), step)
    guard = 0
    while t <= end and guard < 200000:
        present, _ = rp.census(t)
        n = sum(1 for _k, st, _tr in present if rp.in_ed(st) and rp.ed_area(st) == "waiting room")
        ed_n = sum(1 for _k, st, _tr in present if rp.in_ed(st))
        wr_series.append({"time": out.iso(t), "waiting_room": n, "ed_total": ed_n})
        t += step
        guard += 1
    # exact waiting-room peak: sweep every entry (+1) and exit (-1) inside the window
    deltas: List[Tuple[datetime, int]] = []
    for k in rp.visits:
        for s, e, area in rp.area_intervals(k):
            if area == "waiting room" and e > s:
                deltas.append((s, 1))
                deltas.append((e, -1))
    deltas.sort(key=lambda x: (x[0], x[1]))  # exits before entries at the same instant
    level, peak, started = 0, None, False
    for tm, dlt in deltas:
        if not started and tm >= start:
            started = True
            if level > 0:  # patients already waiting when the window opens
                peak = {"time": out.iso(start), "waiting_room": level}
        if tm > end:
            break
        level += dlt
        if tm >= start and (peak is None or level > peak["waiting_room"]):
            peak = {"time": out.iso(tm), "waiting_room": level}
    by_exit: Dict[str, List[float]] = defaultdict(list)
    for m in metrics:
        if not m["ed_los_open"]:
            by_exit[m["exit_type"]].append(m["ed_los_minutes"])
    open_n = sum(1 for m in metrics if m["ed_los_open"] and m["exit_type"] != "cancelled")
    boarders = [m for m in metrics if m["boarding_minutes"] is not None]
    return {
        "window": [out.iso(start), out.iso(end)],
        "ed_units": sorted(rp.cfg.ed_units),
        "ed_visits": len(metrics),
        "arrivals_per_hour": dict(sorted(arrivals.items())),
        "waiting_room_series": wr_series,
        "waiting_room_peak": peak,
        "waiting_room_minutes": stats([m["waiting_minutes"] for m in metrics if not m["waiting_open"]]),
        "still_waiting_at_end": sum(1 for m in metrics if m["waiting_open"]),
        "arrival_to_room_minutes": stats([m["arrival_to_room_minutes"] for m in metrics]),
        "never_roomed": sum(1 for m in metrics if m["roomed"] is None),
        "ed_los_minutes_by_exit": {k: stats(v) for k, v in sorted(by_exit.items())},
        "still_in_ed_at_end": open_n,
        "boarders": {"count": len(boarders), "still_boarding_at_end": sum(1 for b in boarders if b["boarding_open"]),
                     **stats([b["boarding_minutes"] for b in boarders])},
        "lwbs_codes": sorted(rp.cfg.lwbs_codes),
        "notes": ([] if rp.cfg.lwbs_codes else
                  ["no --lwbs-codes given: left-without-being-seen visits are counted as 'discharged from ED' "
                   "(table 0112 is user-defined, so there is no default)"]),
    }


def render_ed(d: dict, fmt: str) -> str:
    if fmt == "csv":
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n")
        w.writerow(["time", "waiting_room", "ed_total"])
        for r in d["waiting_room_series"]:
            w.writerow([r["time"], r["waiting_room"], r["ed_total"]])
        return buf.getvalue()
    L = ["ED flow summary (ED point-of-care codes %s), window %s to %s" % (
        ",".join(d["ed_units"]), (d["window"][0] or "-").replace("T", " ")[:16], (d["window"][1] or "-").replace("T", " ")[:16]),
        "ED visits arriving in window: %d" % d["ed_visits"], "Arrivals per hour:"]
    for h, n in d["arrivals_per_hour"].items():
        L.append("  %s  %3d %s" % (h, n, "#" * min(n, 60)))
    p = d["waiting_room_peak"]
    if p:
        L.append("Waiting-room census peak (exact, from events): %d at %s" % (p["waiting_room"], p["time"].replace("T", " ")[:16]))
    s = d["waiting_room_minutes"]
    L.append("Waiting-room time (min), patients who left the waiting room: median %s, p90 %s, max %s (n=%d; still waiting at end: %d)"
             % (fmt_min(s["median"]), fmt_min(s["p90"]), fmt_min(s["max"]), s["n"], d["still_waiting_at_end"]))
    s = d["arrival_to_room_minutes"]
    L.append("Arrival to first treatment space (min): median %s, p90 %s (n=%d; never roomed: %d)" % (
        fmt_min(s["median"]), fmt_min(s["p90"]), s["n"], d["never_roomed"]))
    L.append("ED length of stay by exit type (min):")
    for k, s in d["ed_los_minutes_by_exit"].items():
        L.append("  %-52s n=%-4d median %-5s p90 %s" % (k, s["n"], fmt_min(s["median"]), fmt_min(s["p90"])))
    L.append("  still in ED at end of window: %d" % d["still_in_ed_at_end"])
    b = d["boarders"]
    L.append("Boarders (inpatient class while still in the ED): %d, still boarding at end %d; boarding min: median %s, max %s"
             % (b["count"], b["still_boarding_at_end"], fmt_min(b["median"]), fmt_min(b["max"])))
    for n in d["notes"]:
        L.append("Note: " + n)
    return "\n".join(L) + "\n"


def section_quality(rp: Replay, parse_issues: List[str], out: Out) -> dict:
    a08_total = rp.applied.get("A08", 0)
    noise = rp.a08.get("no tracked change (noise)", 0)
    lags = rp.lags
    open_visits = [k for k, tr in rp.visits.items() if tr[-1].state.status in ("active", "leave")]
    long_ed = []
    for k in open_visits:
        st = rp.visits[k][-1].state
        if st.unit in rp.cfg.ed_units and st.arrival and rp.feed_end and (rp.feed_end - st.arrival) > timedelta(hours=24):
            long_ed.append(st.visit or k)
    return {
        "mode": "as recorded" if rp.cfg.as_recorded else "as corrected",
        "feed_event_time_range": [out.iso(rp.feed_start), out.iso(rp.feed_end)],
        "counts": dict(rp.q),
        "events_applied": dict(sorted(rp.applied.items())),
        "skipped_messages": dict(rp.skipped),
        "unhandled_events": dict(rp.unknown_events),
        "a08_updates": {"applied": a08_total, **dict(rp.a08),
                        "share_no_change": (noise / a08_total) if a08_total else None},
        "cancels_matched": dict(rp.cancels),
        "cancels_without_target": dict(rp.cancel_unmatched),
        "visits_voided_by_A11": len(rp.voided_visits),
        "event_time_source": dict(rp.time_sources),
        "lag_minutes_message_minus_event": {
            **stats(lags), "p95": pct(lags, 95),
            "over_threshold": sum(1 for x in lags if x > rp.cfg.lag_warn_minutes),
            "threshold": rp.cfg.lag_warn_minutes,
            "negative_event_after_message": sum(1 for x in lags if x < 0)},
        "visits": {"total": len(rp.visits), "open_at_end_of_feed": len(open_visits),
                   "ed_visits_open_over_24h": long_ed[:50],
                   "first_seen_without_registration": len(rp.midstream)},
        "parse_issues": parse_issues[:50],
    }


def render_quality(d: dict, fmt: str) -> str:
    if fmt == "csv":
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n")
        w.writerow(["section", "item", "value"])

        def walk(prefix, obj):
            if isinstance(obj, dict):
                for k, v in obj.items():
                    walk(prefix + [str(k)], v)
            elif isinstance(obj, list):
                w.writerow([prefix[0], ".".join(prefix[1:]), "; ".join(str(x) for x in obj)])
            else:
                w.writerow([prefix[0], ".".join(prefix[1:]), obj])
        for k, v in d.items():
            walk([k], v)
        return buf.getvalue()
    L = ["Data-quality report (%s)" % d["mode"],
         "Event-time range: %s to %s" % tuple((x or "-").replace("T", " ")[:19] for x in d["feed_event_time_range"])]
    for k, v in d["counts"].items():
        L.append("  %-58s %d" % (k, v))
    L.append("Events applied: " + (", ".join("%s %d" % kv for kv in d["events_applied"].items()) or "none"))
    if d["skipped_messages"]:
        L.append("Messages skipped and why:")
        for k, v in d["skipped_messages"].items():
            L.append("  %-58s %d" % (k, v))
    if d["unhandled_events"]:
        L.append("Unhandled trigger events (counted, not applied): " + ", ".join("%s %d" % kv for kv in d["unhandled_events"].items()))
    a = d["a08_updates"]
    if a["applied"]:
        L.append("A08 updates: %d applied; %s" % (a["applied"], ", ".join("%s %d" % (k, v) for k, v in a.items()
                                                                       if k not in ("applied", "share_no_change"))))
        L.append("  share of A08s that changed nothing tracked: %.0f%%" % (100 * a["share_no_change"]))
    L.append("Cancels matched: %s; without a target: %s; visits voided by A11: %d" % (
        ", ".join("%s %d" % kv for kv in d["cancels_matched"].items()) or "none",
        ", ".join("%s %d" % kv for kv in d["cancels_without_target"].items()) or "none", d["visits_voided_by_A11"]))
    L.append("Event time taken from: " + ", ".join("%s %d" % kv for kv in d["event_time_source"].items()))
    g = d["lag_minutes_message_minus_event"]
    L.append("Lag, message time minus event time (min): median %s, p95 %s, max %s; over %s min: %d; negative (clock skew): %d"
             % (fmt_min(g["median"]), fmt_min(g["p95"]), fmt_min(g["max"]), fmt_min(g["threshold"]),
                g["over_threshold"], g["negative_event_after_message"]))
    v = d["visits"]
    L.append("Visits: %d; open at end of feed: %d; ED visits open over 24 h: %d; first seen without a registration (A01/A04/A05): %d"
             % (v["total"], v["open_at_end_of_feed"], len(v["ed_visits_open_over_24h"]), v["first_seen_without_registration"]))
    if d["parse_issues"]:
        L.append("Parse issues (first %d):" % len(d["parse_issues"]))
        L.extend("  " + i for i in d["parse_issues"])
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------

def _csv_set(text: str) -> Set[str]:
    return {x.strip() for x in (text or "").split(",") if x.strip()}


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="adt_census.py",
        description="Replay an HL7 v2 ADT feed (files or standard input) into census snapshots, "
                    "time series, patient journeys, an ED flow summary and a data-quality report.",
        epilog=EXAMPLES, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("files", nargs="*", help="HL7 v2 files; '-' or nothing reads standard input")
    g = p.add_argument_group("outputs (combine freely; default: snapshot at end of feed plus --quality)")
    g.add_argument("--at", help="census snapshot at this time (20261206150000-0600 or 2026-12-06T15:00)")
    g.add_argument("--by", choices=("unit", "room", "class", "area"), default="unit",
                   help="grouping for snapshots and time series (area = ED area; default unit)")
    g.add_argument("--list", action="store_true", help="list the patients in the snapshot")
    g.add_argument("--every", help="census time series at this interval, e.g. 15m, 1h")
    g.add_argument("--from", dest="start", help="start of the time series / ED summary window")
    g.add_argument("--to", dest="end", help="end of the time series / ED summary window")
    g.add_argument("--journey", metavar="ID", help="one patient's journey: visit number, account number or MRN")
    g.add_argument("--ed-summary", action="store_true", help="ED flow summary")
    g.add_argument("--quality", action="store_true", help="data-quality report")
    g.add_argument("--format", choices=("text", "csv", "json"), default="text", help="output format (default text)")
    s = p.add_argument_group("site patterns")
    s.add_argument("--time-fields", default=",".join(hl7v2.DEFAULT_TIME_FIELDS),
                   help="event-time fields in order of preference (default EVN-6,EVN-2,MSH-7)")
    s.add_argument("--ed-units", default="KVED", help="ED point-of-care codes in PV1-3.1 (default KVED)")
    s.add_argument("--waiting-rooms", default="WR", help="room codes that are waiting rooms (default WR)")
    s.add_argument("--hallway-prefix", default="H", help="room-code prefixes for hallway spaces (default H)")
    s.add_argument("--results-pending", default="RP", help="room codes for results-pending areas (default RP)")
    s.add_argument("--triage-prefix", default="TR", help="room-code prefixes for triage rooms, not counted as roomed (default TR)")
    s.add_argument("--lwbs-codes", default="", help="PV1-36 discharge-disposition values meaning left without being seen "
                                                   "(no default: table 0112 is user-defined)")
    s.add_argument("--boarding-classes", default="I", help="PV1-2 classes that make an ED patient a boarder (default I)")
    s.add_argument("--keep-test", action="store_true", help="keep test patients and non-production messages")
    s.add_argument("--test-surname", default="ZZTEST", help="test-patient surnames, comma-separated (default ZZTEST)")
    s.add_argument("--as-recorded", action="store_true",
                   help="keep cancelled events and roll back at the cancel time (what a live board showed)")
    s.add_argument("--assume-offset", help="UTC offset for timestamps without one, e.g. -0600 "
                                           "(default: the most common offset in the feed, else none)")
    s.add_argument("--lag-threshold", type=float, default=60.0, help="minutes of event-to-message lag to flag (default 60)")
    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # pragma: no cover
            pass
    parser = build_parser()
    a = parser.parse_args(argv)
    for tf in a.time_fields.split(","):
        try:
            hl7v2.Message.parse_path(tf.strip())
        except ValueError as e:
            parser.error(str(e))
    assume = None
    if a.assume_offset:
        assume = hl7v2.parse_offset(a.assume_offset)
        if assume is None:
            parser.error("--assume-offset must look like -0600 or +01:00")
    step = None
    if a.every:
        try:
            step = parse_interval(a.every)
        except ValueError as e:
            parser.error(str(e))
    cfg = Config(
        time_fields=tuple(x.strip() for x in a.time_fields.split(",") if x.strip()),
        ed_units=_csv_set(a.ed_units), waiting_rooms=_csv_set(a.waiting_rooms),
        hallway_prefixes=tuple(_csv_set(a.hallway_prefix)), results_pending=_csv_set(a.results_pending),
        triage_prefixes=tuple(_csv_set(a.triage_prefix)), lwbs_codes=_csv_set(a.lwbs_codes),
        drop_test=not a.keep_test, test_surnames={x.upper() for x in _csv_set(a.test_surname)},
        boarding_classes=_csv_set(a.boarding_classes), as_recorded=a.as_recorded, assume_offset=assume,
        lag_warn_minutes=a.lag_threshold)
    try:
        messages, issues = hl7v2.load_messages(a.files)
    except OSError as e:
        parser.error("cannot read input: %s" % e)
    if not messages:
        sys.stderr.write("adt_census.py: no HL7 messages found in the input (a message starts with a segment beginning MSH)\n")
        return 1
    for m in messages:
        issues.extend("message %d: %s" % (m.index, i) for i in m.issues)
    rp = Replay(cfg)
    rp.load(messages)
    rp.run()
    if not rp.records:
        sys.stderr.write("adt_census.py: no usable ADT events after filtering (see --quality)\n")
    out = Out(rp.display_offset, rp.has_offsets or assume is not None)

    def when(text: Optional[str], default: Optional[datetime]) -> Optional[datetime]:
        if not text:
            return default
        try:
            return hl7v2.parse_user_time(text, rp.display_offset)
        except ValueError as e:
            parser.error(str(e))
            return None

    at = when(a.at, None)
    start = when(a.start, rp.feed_start)
    end = when(a.end, rp.feed_end)
    sections: "OrderedDict[str, dict]" = OrderedDict()
    any_mode = any([a.at, a.every, a.journey, a.ed_summary, a.quality])
    if rp.records:
        if a.at or not any_mode:
            sections["snapshot"] = section_snapshot(rp, at or rp.feed_end, a.by, a.list, out)
        if step is not None and start and end:
            sections["series"] = section_series(rp, start, end, step, a.by, out)
        if a.journey:
            sections["journey"] = section_journey(rp, a.journey, out)
        if a.ed_summary and start and end:
            sections["ed_summary"] = section_ed(rp, start, end, step or timedelta(minutes=15), out)
    if a.quality or not any_mode or not rp.records:
        sections["quality"] = section_quality(rp, issues, out)

    if a.format == "json":
        def default(o):
            if isinstance(o, datetime):
                return out.iso(o)
            if isinstance(o, (set, tuple)):
                return list(o)
            return str(o)
        print(json.dumps(sections, indent=2, default=default))
        return 0
    chunks = []
    for name, d in sections.items():
        if name == "snapshot":
            chunks.append(render_snapshot(d, out, a.format))
        elif name == "series":
            chunks.append(render_series(d, a.format))
        elif name == "journey":
            chunks.append(render_journey(d, out, a.format))
        elif name == "ed_summary":
            chunks.append(render_ed(d, a.format))
        elif name == "quality":
            chunks.append(render_quality(d, a.format))
    if a.format == "csv" and len(chunks) > 1:
        sys.stdout.write("\n".join("# %s\n%s" % (n, c) for n, c in zip(sections.keys(), chunks)))
    else:
        sys.stdout.write("\n".join(chunks))
    return 0


if __name__ == "__main__":
    sys.exit(main())
