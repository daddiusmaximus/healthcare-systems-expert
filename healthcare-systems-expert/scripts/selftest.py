#!/usr/bin/env python3
r"""selftest.py - quick sanity check for the bundled HL7 v2 scripts.

Run with no arguments: ``python selftest.py``. Takes about a second, needs no files, no
network and no third-party packages. Prints ``PASS`` or the first precise failure and exits
non-zero on failure.

What it checks
--------------
* Parsing of embedded synthetic messages: MSH numbering (MSH-9 is the message type), field,
  repetition, component and subcomponent paths, escape decoding, explicit null versus empty,
  segment occurrence paths such as ``OBX[2]-5``, and the one-sentence event description.
* A short embedded ADT scenario replayed by ``adt_census.Replay``: a cancelled discharge (A03
  then A13), a duplicate message, a test patient (surname ZZTEST) and an A08 that changes
  nothing; the census is asserted at two points in time, in both cancel modes.

What it does not check
----------------------
Everything else: the fuller test suite lives outside the skill (``_build/tools-tests``).
All people and identifiers below are invented (Kestrel Valley Medical Center is fictional).
"""

from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hl7v2  # noqa: E402
import adt_census  # noqa: E402

OFFSET = "-0600"

# The annotated A04 from references/hl7v2-reference.md section 5 (synthetic).
A04_REFERENCE = "\r".join([
    r"MSH|^~\&|EHR|KVMC|KVIE|KVH|20261206143207-0600||ADT^A04^ADT_A01|KVMC2026120614320700441|P|2.5.1|||AL|NE",
    r"EVN|A04|20261206143207-0600|||E104532^Okafor^Maya^^^^^^KVH|20261206143112-0600|KVMC",
    r"PID|1||40718265^^^KVH^MR||Halvorsen^Dana^R^^^^L||19840317|F||2106-3^White^CDCREC|218 Larkspur Ln^^Kestrel Valley^MN^55012^USA^H||^PRN^CP^^^555^5550142|||M^Married^HL70002||70023318845^^^KVH^AN||||2186-5^Not Hispanic or Latino^CDCREC",
    r"PV1|1|E|KVED^WR^^KVMC|E||||||EMR||||1|||||3104458821^^^KVH^VN|||||||||||||||||||||||||20261206143112-0600",
    r"PV2|||^Chest pain",
]) + "\r"

ORU_EXAMPLE = "\n".join([
    r"MSH|^~\&|LIS|KVMC|KVIE|KVH|20261206151000-0600||ORU^R01^ORU_R01|LIS000981|P|2.5.1",
    r"PID|1||40718265^^^KVH^MR~000-55-0142^^^SSA^SS||Halvorsen^Dana",
    r"OBR|1|ORD884213907^EHR|L2612060187^LIS|BMP^Basic metabolic panel^L|||20261206145200-0600|||||||||||||||20261206151000-0600|||F",
    r"OBX|1|NM|2951-2^Sodium^LN||128|mmol/L|136-145|L|||F|||20261206145200-0600",
    r"OBX|2|NM|2823-3^Potassium^LN||6.4|mmol/L|3.5-5.1|HH|||F|||20261206145200-0600",
    r"NTE|1|L|Specimen slightly hemolyzed \T\ recollect advised\.br\called to RN|",
    r'PV1|1|E|KVED^ED14^A^KVMC||||||||||||||||""',
])


def adt(trigger, ctrl, when, mrn, visit, account, family, given, pclass, loc, prior="", disposition="",
        attending="", msh11="P", sent_delay_s=45, admit="", discharge="", mrg=None, sex="F", dob="19840317"):
    """Build one synthetic ADT message (v2.5.1, Kestrel Valley conventions). ``when`` is the
    event time as YYYYMMDDHHMMSS in Central Standard Time."""
    ev = datetime.strptime(when, "%Y%m%d%H%M%S")
    sent = (ev + timedelta(seconds=sent_delay_s)).strftime("%Y%m%d%H%M%S") + OFFSET
    evt = when + OFFSET
    structure = {"A40": "ADT_A39", "A02": "ADT_A02", "A03": "ADT_A03", "A11": "ADT_A09",
                 "A12": "ADT_A12", "A13": "ADT_A01", "A21": "ADT_A21", "A22": "ADT_A21",
                 "A06": "ADT_A06", "A07": "ADT_A06", "A05": "ADT_A05"}.get(trigger, "ADT_A01")
    segs = ["MSH|^~\\&|EHR|KVMC|KVIE|KVH|%s||ADT^%s^%s|%s|%s|2.5.1" % (sent, trigger, structure, ctrl, msh11),
            "EVN|%s|%s|||E104532^Okafor^Maya^^^^^^KVH|%s|KVMC" % (trigger, sent, evt)]
    pid = ["PID"] + [""] * 18
    pid[1] = "1"
    pid[3] = "%s^^^KVH^MR" % mrn
    pid[5] = "%s^%s^^^^^L" % (family, given)
    pid[7] = dob
    pid[8] = sex
    pid[11] = "218 Larkspur Ln^^Kestrel Valley^MN^55012^USA^H"
    pid[13] = "^PRN^CP^^^555^5550142"
    pid[18] = "%s^^^KVH^AN" % account if account else ""
    segs.append("|".join(pid).rstrip("|"))
    if mrg:
        segs.append("MRG|%s^^^KVH^MR" % mrg)
    pv1 = ["PV1"] + [""] * 45
    pv1[1] = "1"
    pv1[2] = pclass
    pv1[3] = loc
    pv1[6] = prior
    pv1[7] = attending
    pv1[19] = ("%s^^^KVH^VN" % visit) if visit else ""
    pv1[36] = disposition
    pv1[44] = admit
    pv1[45] = discharge
    segs.append("|".join(pv1).rstrip("|"))
    return "\r".join(segs) + "\r"


def scenario() -> str:
    """Short ED afternoon at KVMC, 6 December 2026 (synthetic)."""
    D = "20261206"
    A = dict(mrn="40718265", visit="3104458821", account="70023318845", family="Halvorsen", given="Dana")
    B = dict(mrn="40722190", visit="3104458903", account="70023319012", family="Brennan", given="Tomas", sex="M")
    T = dict(mrn="49999001", visit="3104458950", account="70023319100", family="ZZTEST", given="Patient")
    C = dict(mrn="40730077", visit="3104459012", account="70023319230", family="Marchetti", given="Ilse")
    b_reg = adt("A04", "SELF0007", D + "144000", pclass="E", loc="KVED^WR^^KVMC", **B)
    msgs = [
        adt("A04", "SELF0001", D + "143112", pclass="E", loc="KVED^WR^^KVMC", **A),
        adt("A02", "SELF0002", D + "145800", pclass="E", loc="KVED^ED14^A^KVMC", prior="KVED^WR^^KVMC", **A),
        adt("A08", "SELF0003", D + "151000", pclass="E", loc="KVED^ED14^A^KVMC", **A),          # changes nothing
        adt("A03", "SELF0004", D + "174000", pclass="E", loc="KVED^ED14^A^KVMC", disposition="01", **A),
        adt("A13", "SELF0005", D + "175200", pclass="E", loc="KVED^ED14^A^KVMC", **A),          # cancels the A03
        adt("A03", "SELF0006", D + "183000", pclass="E", loc="KVED^ED14^A^KVMC", disposition="01", **A),
        b_reg,
        b_reg,                                                                                    # duplicate (resend)
        adt("A08", "SELF0008", D + "152000", pclass="E", loc="KVED^ED15^A^KVMC", **B),          # rooming via A08
        adt("A04", "SELF0009", D + "144500", pclass="E", loc="KVED^WR^^KVMC", **T),             # test patient
        adt("A04", "SELF0010", D + "150500", pclass="E", loc="KVED^WR^^KVMC", **C),
    ]
    return "\n".join(msgs)


class Check:
    def __init__(self):
        self.n = 0

    def eq(self, name, got, expected):
        self.n += 1
        if got != expected:
            raise AssertionError("%s: expected %r, got %r" % (name, expected, got))


def run() -> int:
    c = Check()
    # --- parsing -----------------------------------------------------------------
    msgs, issues = hl7v2.parse_messages(A04_REFERENCE)
    c.eq("one message parsed", len(msgs), 1)
    m = msgs[0]
    c.eq("no parse issues", m.issues + issues, [])
    c.eq("MSH-1 is the field separator", m.get("MSH-1"), "|")
    c.eq("MSH-2 encoding characters", m.get("MSH-2"), "^~\\&")
    c.eq("MSH-9.1 message code", m.get("MSH-9.1"), "ADT")
    c.eq("MSH-9.2 trigger", m.get("MSH-9.2"), "A04")
    c.eq("MSH-10 control ID", m.get("MSH-10"), "KVMC2026120614320700441")
    c.eq("MSH-11 processing ID", m.get("MSH-11"), "P")
    c.eq("EVN-6 event occurred", m.get("EVN-6"), "20261206143112-0600")
    c.eq("PID-3.1 MRN", m.get("PID-3.1"), "40718265")
    c.eq("PID-3.5 identifier type", m.get("PID-3.5"), "MR")
    c.eq("PID-5.2 given name", m.get("PID-5.2"), "Dana")
    c.eq("PID-18.1 account", m.get("PID-18.1"), "70023318845")
    c.eq("PV1-2 class", m.get("PV1-2"), "E")
    c.eq("PV1-3.1 point of care", m.get("PV1-3.1"), "KVED")
    c.eq("PV1-3.2 room", m.get("PV1-3.2"), "WR")
    c.eq("PV1-3.3 bed empty", m.status("PV1-3.3"), "empty")
    c.eq("PV1-19.1 visit", m.get("PV1-19.1"), "3104458821")
    c.eq("PV1-44 admit time", m.get("PV1-44"), "20261206143112-0600")
    c.eq("PV2-3.2 admit reason", m.get("PV2-3.2"), "Chest pain")
    c.eq("describe_event", hl7v2.describe_event(m),
         "A04 Register a patient: emergency patient registered into KVED / WR at 14:31 (message sent 14:32)")

    msgs, _ = hl7v2.parse_messages(ORU_EXAMPLE)
    o = msgs[0]
    c.eq("ORU trigger", o.trigger, "R01")
    c.eq("PID-3[2].5 second repetition type", o.get("PID-3[2].5"), "SS")
    c.eq("get_all PID-3.1", o.get_all("PID-3.1"), ["40718265", "000-55-0142"])
    c.eq("OBX[2]-5 potassium value", o.get("OBX[2]-5"), "6.4")
    c.eq("OBX[2]-8 critical flag", o.get("OBX[2]-8"), "HH")
    c.eq("OBR-4.2 test name", o.get("OBR-4.2"), "Basic metabolic panel")
    c.eq("NTE-3 escapes decoded", o.get("NTE-3"), "Specimen slightly hemolyzed & recollect advised\ncalled to RN")
    c.eq("explicit null PV1-19", o.status("PV1-19"), "null")
    c.eq("empty PV1-18", o.status("PV1-18"), "empty")
    c.eq("absent segment", o.status("EVN-2"), "absent")
    c.eq("OBX-8 table 0078 meaning", hl7v2.decode_code("0078", "HH")["meaning"], "critical high")

    # --- ADT replay ----------------------------------------------------------------
    msgs, _ = hl7v2.parse_messages(scenario())
    c.eq("scenario messages", len(msgs), 11)
    tz = "-0600"

    def census(as_recorded, when):
        rp = adt_census.Replay(adt_census.Config(as_recorded=as_recorded))
        rp.load(msgs)
        rp.run()
        present, _ = rp.census(hl7v2.parse_user_time("20261206" + when + tz))
        return rp, present

    rp, present = census(False, "150000")
    c.eq("duplicates dropped", rp.q["duplicates dropped"], 1)
    c.eq("test patient dropped", rp.q["test patients dropped (messages)"], 1)
    c.eq("A08 with no change", rp.a08["no tracked change (noise)"], 1)
    c.eq("A08 rooming counted as location change", rp.a08["location change"], 1)
    c.eq("A13 matched its A03", rp.cancels["A13"], 1)
    c.eq("census 15:00 present", len(present), 2)
    c.eq("census 15:00 waiting room", sum(1 for _k, s, _t in present if rp.ed_area(s) == "waiting room"), 1)
    c.eq("census 15:00 Halvorsen in ED14",
         [s.room for _k, s, _t in present if s.visit == "3104458821"], ["ED14"])

    rp, present = census(False, "174500")
    c.eq("census 17:45 as corrected (cancelled discharge removed)", len(present), 3)
    rp, present = census(True, "174500")
    c.eq("census 17:45 as recorded (discharged 17:40, reopened 17:52)", len(present), 2)
    rp, present = census(False, "184500")
    c.eq("census 18:45 after final discharge", sorted(s.visit for _k, s, _t in present), ["3104458903", "3104459012"])
    m = rp.ed_metrics("visit:3104458821")
    c.eq("Halvorsen waiting-room minutes", round(m["waiting_minutes"], 1), 26.8)
    c.eq("Halvorsen exit type", m["exit_type"], "discharged from ED")
    return c.n


def main() -> int:
    try:
        n = run()
    except AssertionError as e:
        print("FAIL: %s" % e)
        return 1
    except Exception as e:  # pragma: no cover - an unexpected crash is also a failure
        print("FAIL: unexpected %s: %s" % (type(e).__name__, e))
        return 1
    print("PASS (%d checks)" % n)
    return 0


if __name__ == "__main__":
    sys.exit(main())
