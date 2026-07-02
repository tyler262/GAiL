from gail.world_data import (parse_conquers, parse_kills, parse_players,
                             parse_tribes, parse_villages, parse_world_config)


def test_parse_villages_decodes_names():
    text = "1,Barbarian+village,500,501,0,26\n2,K55+Fortress,551,553,42,9835\n"
    rows = parse_villages(text)
    assert rows[0] == (1, "Barbarian village", 500, 501, 0, 26)
    assert rows[1][1] == "K55 Fortress"


def test_parse_players():
    text = "42,War%2BLord,7,15,98350,3\n"
    rows = parse_players(text)
    assert rows[0] == (42, "War+Lord", 7, 15, 98350, 3)


def test_parse_tribes():
    text = "7,The+Night+Watch,NW,40,600,4000000,4100000,1\n"
    rows = parse_tribes(text)
    assert rows[0] == (7, "The Night Watch", "NW", 40, 600, 4000000, 4100000, 1)


def test_parse_conquers():
    text = "1234,1751400000,42,17\n"
    assert parse_conquers(text) == [(1234, 1751400000, 42, 17)]


def test_parse_kills():
    text = "1,42,5000000\n2,17,4200000\n"
    assert parse_kills(text) == [(1, 42, 5000000), (2, 17, 4200000)]


def test_parse_world_config():
    xml = "<config><speed>1.5</speed><unit_speed>0.8</unit_speed></config>"
    cfg = parse_world_config(xml)
    assert cfg == {"world_speed": 1.5, "unit_speed": 0.8}


def test_blank_lines_ignored():
    assert parse_conquers("\n\n") == []
