import pytest

from gail import intel


def test_set_and_overwrite_troops(conn):
    intel.set_troops(conn, (480, 520), {"spear": 100, "axe": 2000})
    intel.set_troops(conn, (480, 520), {"axe": 1800})
    rows = {
        r["unit"]: r["count"]
        for r in conn.execute("SELECT unit, count FROM troops")
    }
    assert rows == {"spear": 100, "axe": 1800}


def test_set_troops_unknown_village(conn):
    with pytest.raises(ValueError, match="no village at"):
        intel.set_troops(conn, (1, 1), {"spear": 1})


def test_set_troops_unknown_unit(conn):
    with pytest.raises(ValueError, match="unknown unit"):
        intel.set_troops(conn, (480, 520), {"dragon": 5})


def test_import_troops_csv(conn):
    csv_text = "coords,spear,axe,ram\n480|520,100,2000,30\n492|515,50,,10\n"
    n = intel.import_troops_csv(conn, csv_text)
    assert n == 2
    # blank cell is skipped, not zeroed
    units_v5 = {
        r["unit"]: r["count"]
        for r in conn.execute(
            "SELECT unit, count FROM troops WHERE village_id = 5")
    }
    assert units_v5 == {"spear": 50, "ram": 10}


def test_add_and_prune_incomings(conn):
    intel.add_incoming(conn, (480, 520), "2020-01-01 10:00:00",
                       attacker="Kalle", unit_hint="ram")
    intel.add_incoming(conn, (480, 520), "2099-01-01 10:00:00")
    removed = intel.clear_expired_incomings(conn, "2026-07-02 00:00:00")
    assert removed == 1
    left = conn.execute("SELECT COUNT(*) AS n FROM incomings").fetchone()["n"]
    assert left == 1


def test_diplomacy(conn):
    intel.set_stance(conn, "NI!", "enemy")
    intel.set_stance(conn, "NI!", "nap")  # update
    row = conn.execute("SELECT stance FROM diplomacy WHERE tag='NI!'").fetchone()
    assert row["stance"] == "nap"
    with pytest.raises(ValueError):
        intel.set_stance(conn, "X", "frenemy")
