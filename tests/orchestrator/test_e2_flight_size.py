"""orchestrator/e2_flight_size.py: one copy of a flight, the largest per side, the lookup."""

from __future__ import annotations

from orchestrator import e2_flight_size as fs

UP, DOWN = "mcu_to_ground", "ground_to_mcu"


def test_one_copy_is_the_shortest_period_of_the_run():
    assert fs.one_copy([256, 256, 40, 256, 256, 40, 256]) == [256, 256, 40]  # retransmitted, last copy cut
    assert fs.one_copy([256, 256, 256, 40]) == [256, 256, 256, 40]           # no repeat: one copy
    assert fs.one_copy([15, 15, 15]) == [15]


def test_the_largest_flight_per_side_stops_at_the_clients_first_finished():
    fr = [(t, d, n, "forward", 0.0) for t, (d, n) in enumerate(
        [(UP, 115), (DOWN, 168), (UP, 256), (UP, 40), (UP, 256), (UP, 40),
         (DOWN, 256), (DOWN, 44), (DOWN, 82), (DOWN, 256), (DOWN, 44), (DOWN, 82),
         (UP, 82), (DOWN, 256), (DOWN, 256), (DOWN, 256), (DOWN, 256)])]
    got = fs.largest_flights(fr, 82)
    assert got == {"client": [256, 40], "server": [256, 44, 82]}


def test_lookup_reads_the_table_and_returns_none_when_not_measured(tmp_path):
    p = tmp_path / "t.csv"
    p.write_text("cell,cookie,mtu,side,bytes,datagrams,trials,of,runs\nb,on,256,server,8965,38,359,363,10\n")
    assert fs.lookup("b", "on", 256, "server", p) == 8965
    assert fs.lookup("b", "on", 256, "client", p) is None and fs.lookup("h", "on", 256, "server", p) is None
