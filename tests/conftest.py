import pytest

from gail import db


@pytest.fixture
def conn():
    """In-memory database seeded with a tiny world."""
    c = db.connect(":memory:")
    with c:
        c.executemany(
            "INSERT INTO villages(id, name, x, y, player_id, points) "
            "VALUES(?,?,?,?,?,?)",
            [
                (1, "Barb", 500, 500, 0, 26),
                (2, "Kalle 001", 483, 512, 101, 9862),
                (3, "Kalle 002", 505, 495, 101, 8100),
                (4, "Our HQ", 480, 520, 201, 9500),
                (5, "Our Second", 492, 515, 201, 7200),
            ])
        c.executemany(
            "INSERT INTO players(id, name, ally_id, villages, points, rank) "
            "VALUES(?,?,?,?,?,?)",
            [
                (101, "Kalle", 7, 2, 17962, 3),
                (201, "OurDuke", 9, 2, 16700, 5),
            ])
        c.executemany(
            "INSERT INTO allies(id, name, tag, members, villages, points, "
            "all_points, rank) VALUES(?,?,?,?,?,?,?,?)",
            [
                (7, "Knights of Ni", "NI!", 40, 412, 3200000, 3400000, 1),
                (9, "Us", "GAIL", 35, 300, 2900000, 3000000, 2),
            ])
        c.executemany(
            "INSERT INTO unit_info(unit, speed, attack, carry) VALUES(?,?,?,?)",
            [
                ("spear", 18.0, 10, 25),
                ("axe", 18.0, 40, 10),
                ("light", 10.0, 130, 80),
                ("ram", 30.0, 2, 0),
                ("snob", 35.0, 30, 0),
            ])
    return c
