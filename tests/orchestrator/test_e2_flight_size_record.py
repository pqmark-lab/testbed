"""The flight-size table against the runs' own records (the decision of 2026-12-13, condition 1): every flight
an E2 run in data/raw recorded (link.csv.meta.json, flight_check) equals the table's value for its cell, cookie, MTU
and side, so the paper's Table I rests on the runs as well as on the table measured from the October frame logs."""

from orchestrator import e2_flight_size as fs
from tests import needs

TABLE_I = {("a", "on", "256", "server"): 2132, ("b", "on", "256", "server"): 8965,
           ("c", "on", "256", "server"): 11757, ("f", "on", "256", "server"): 919}


def test_every_recorded_flight_equals_the_table():
    agree, differ, _ = fs.crosscheck()
    needs.present(bool(agree), "E2 runs with an emulator flight record")
    assert differ == []


def test_table_one_flight_sizes_are_recorded_by_runs():
    agree, _, _ = fs.crosscheck()
    needs.present(bool(agree), "E2 runs with an emulator flight record")
    seen = {(r["cell"], r["cookie"], r["mtu"], r["side"]): r["bytes"] for r in agree}
    assert {k: seen.get(k) for k in TABLE_I} == TABLE_I


def test_a_differing_record_is_reported(tmp_path):
    table = tmp_path / "t.csv"
    table.write_text("cell,cookie,mtu,side,bytes,datagrams,trials,of,runs\nb,on,256,server,9000,38,1,1,1\n")
    agree, differ, uncovered = fs.crosscheck(table)
    needs.present(bool(agree) or bool(differ), "E2 runs with an emulator flight record")
    assert any(r["cell"] == "b" and r["side"] == "server" and r["mtu"] == "256" and r["table"] == 9000 for r in differ)
