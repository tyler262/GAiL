from gail import worlddata

VILLAGE_TXT = """\
1,Barbarian+village,500,500,0,26
2,Kalle%27s+capital,483,512,101,9862
"""

PLAYER_TXT = """\
101,Kalle,7,12,98333,3
102,Bob+the+Builder,0,1,226,1854
"""

ALLY_TXT = """\
7,Knights+of+Ni,NI%21,40,412,3200000,3400000,1
"""

CONQUER_TXT = """\
2,1719900000,101,102
"""

KILL_TXT = """\
1,101,4500000
2,102,3900000
"""

CONFIG_XML = """\
<config>
  <speed>1.5</speed>
  <unit_speed>0.625</unit_speed>
  <moral>1</moral>
  <night>
    <active>1</active>
    <start_hour>23</start_hour>
  </night>
</config>
"""

UNIT_XML = """\
<config>
  <spear><build_time>1020</build_time><speed>19.2</speed><attack>10</attack><carry>25</carry></spear>
  <ram><build_time>4800</build_time><speed>32</speed><attack>2</attack><carry>0</carry></ram>
  <snob><build_time>18000</build_time><speed>37.33</speed><attack>30</attack><carry>0</carry></snob>
</config>
"""


def test_parse_villages_decodes_names():
    rows = worlddata.parse_villages(VILLAGE_TXT)
    assert rows[0] == (1, "Barbarian village", 500, 500, 0, 26)
    assert rows[1][1] == "Kalle's capital"


def test_parse_players():
    rows = worlddata.parse_players(PLAYER_TXT)
    assert rows[0] == (101, "Kalle", 7, 12, 98333, 3)
    assert rows[1][1] == "Bob the Builder"


def test_parse_allies():
    rows = worlddata.parse_allies(ALLY_TXT)
    assert rows[0][2] == "NI!"
    assert rows[0][7] == 1  # rank


def test_parse_conquers():
    assert worlddata.parse_conquers(CONQUER_TXT) == [(2, 1719900000, 101, 102)]


def test_parse_kills_reorders_to_player_first():
    rows = worlddata.parse_kills(KILL_TXT)
    assert rows[0] == (101, 1, 4500000)  # player_id, rank, score


def test_parse_world_config_flattens_nested_keys():
    config = worlddata.parse_world_config(CONFIG_XML)
    assert config["speed"] == "1.5"
    assert config["night.active"] == "1"
    assert config["night.start_hour"] == "23"


def test_parse_unit_info():
    units = worlddata.parse_unit_info(UNIT_XML)
    by_name = {u[0]: u for u in units}
    assert by_name["spear"] == ("spear", 19.2, 10, 25)
    assert by_name["snob"][1] == 37.33
