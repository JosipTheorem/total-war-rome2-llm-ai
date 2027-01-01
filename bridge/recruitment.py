"""Read ROME II land recruitment data from the active packs (stock plus the player's mods)."""
import re
import struct
from collections import defaultdict

from bridge.mods import PackSet


def _text(data, pos):
    size = struct.unpack_from("<H", data, pos)[0]
    end = pos + 2 + size
    if end > len(data):
        raise ValueError("truncated DB string")
    return data[pos + 2:end].decode("utf-8"), end


def _header(data, version):
    """Row count and first row offset. The GUID and, for version 0, the version block are optional."""
    pos, found = 0, 0
    if data[pos:pos+4] == b"\xfd\xfe\xfc\xff":
        pos += 6 + 2 * struct.unpack_from("<H", data, pos + 4)[0]
    if data[pos:pos+4] == b"\xfc\xfd\xfe\xff":
        found = struct.unpack_from("<I", data, pos + 4)[0]
        pos += 8
    if found != version:
        raise ValueError(f"expected DB version {version}, found {found}")
    return struct.unpack_from("<I", data, pos + 1)[0], pos + 5


def _rows(data, version, fields, tail):
    count, pos = _header(data, version)
    for _ in range(count):
        row = []
        for _ in range(fields):
            value, pos = _text(data, pos)
            row.append(value)
        yield (*row, data[pos:pos+tail])
        pos += tail
    if pos != len(data):
        raise ValueError("unexpected ROME II DB record length")


def _records(data: bytes, version: int, layout: str):
    """Read versioned PFH4 DB rows. s/o are required/optional UTF-8 strings."""
    count, pos = _header(data, version)
    for _ in range(count):
        fields = []
        for kind in layout:
            if kind == "o":
                present = data[pos]
                pos += 1
                if present == 0:
                    fields.append(None)
                    continue
                if present != 1:
                    raise ValueError("invalid optional field")
            if kind in "so":
                value, pos = _text(data, pos)
            else:
                value = struct.unpack_from("<" + kind, data, pos)[0]
                pos += struct.calcsize("<" + kind)
            fields.append(value)
        yield fields
    if pos != len(data):
        raise ValueError("unexpected DB record length")


def land_units(data):
    # main_units v14 includes a variable-length naval transport and optional fields.
    return {row[17]: (row[14], row[18], row[3])
            for row in _records(data, 14, "oisibsiiioiiiiioosioiobbiqboso")
            if not row[4] and row[5] and row[14] > 0 and row[18] >= 0}


def ships(data):
    """Price, upkeep and turns of the ships, in the same columns as land_units."""
    return {row[17]: (row[14], row[18], row[3])
            for row in _records(data, 14, "oisibsiiioiiiiioosioiobbiqboso") if row[4] and row[14] > 0 and row[18] >= 0}


def ship_crews(data):
    """What each ship's soldiers would cost as a land unit. A ship's own price is mostly the hull."""
    rows = list(_records(data, 14, "oisibsiiioiiiiioosioiobbiqboso"))
    per_man = {}
    for row in rows:
        if not row[4] and row[6] > 0:
            per_man[row[5]] = max(per_man.get(row[5], 0), row[14] / row[6])
    # Crews without a land version, mostly artillery, count as cheap light infantry.
    return {row[17]: round(row[6] * per_man.get(row[5], 1.7)) for row in rows if row[4]}


def building_levels(packs: PackSet) -> dict[str, tuple]:
    """Chain, level (from 0), price, turns and walls of every building.

    The game builds a wall for the hidden effects rom_hidden_walls_8m and _15m, whatever the building is called.
    """
    effects = packs.table("building_effects_junction", lambda data: list(_records(data, 3, "sssfff")))
    walled = {row[0] for row in effects if row[1].startswith("rom_hidden_walls")}
    levels = {}
    for row in packs.table("building_levels", lambda data: list(
            _records(data, 7, "ssibb" + "i" * 17 + "b" * 8 + "oo" + "sibosbb"))):
        levels.setdefault(row[0], (row[1], row[2], row[6], row[5], row[0] in walled))
    return levels


def building_food(packs: PackSet) -> dict[str, int]:
    """What each building adds to (or takes from) the empire's food, without technologies and characters."""
    food: dict[str, float] = defaultdict(float)
    for building, effect, scope, value, _, _ in packs.table(
            "building_effects_junction", lambda data: list(_records(data, 3, "sssfff"))):
        if scope not in ("this_region", "regions_in_this_province"):
            continue
        if effect == "rom_building_food_consumption":
            food[building] -= value
        elif effect.startswith(("rom_building_food_farming", "rom_building_food_fishing", "rom_building_food_trade",
                                "inv_building_economy_food")):
            food[building] += value
    return {key: round(value) for key, value in food.items() if round(value)}


def active_land_units(packs: PackSet) -> dict:
    units = {}
    for key, row in packs.table("main_units", lambda data: land_units(data).items()):
        units.setdefault(key, row)
    return units


def recruitment_lua(packs: PackSet) -> str:
    def rows(name, *layout):
        return packs.table(name, lambda data: list(_rows(data, *layout)))

    def records(name, *layout):
        return packs.table(name, lambda data: list(_records(data, *layout)))

    units = active_land_units(packs)
    groups = {g for g, _ in rows("groupings_military", 0, 1, 0)}
    permissions = defaultdict(set)
    for unit, group, _ in rows("units_to_groupings_military_permissions", 0, 2, 0):
        if unit in units and group in groups:
            permissions[unit].add(group)
    exclusive = defaultdict(dict)
    for unit, faction, flag in rows("units_to_exclusive_faction_permissions", 0, 2, 1):
        exclusive[unit].setdefault(faction, bool(flag[0]))
    buildings = defaultdict(set)
    for building, unit, _ in rows("building_units_allowed", 3, 2, 15):
        if unit in permissions:
            buildings[building].add(unit)

    def quote(k):
        if not re.fullmatch(r'[^"\\\x00-\x1f]+', k):
            raise ValueError(f"unsafe DB key {k!r}")
        return '"' + k + '"'

    def sequence(keys):
        return "{" + ",".join(quote(k) for k in sorted(keys)) + "}"

    caps = defaultdict(dict)
    for row in records("fame_levels", 4, "iiiiiiiiisoo"):
        caps[row[9]].setdefault(row[4], row[1])
    lines = ["return { army_caps = {"]
    for campaign, levels in sorted(caps.items()):
        lines.append(f"[{quote(campaign)}]={{")
        lines.extend(f"[{level}]={cap}," for level, cap in sorted(levels.items()))
        lines.append("},")
    lines.append("}, groups = {")
    seen = set()
    for row in records("factions", 14, "sqssssisobbbssooffffffffffffffffffsofffobbiissosbfffsib"):
        if row[0] not in seen and row[34] in groups:
            seen.add(row[0])
            lines.append(f"[{quote(row[0])}]={quote(row[34])},")
    lines.append("}, buildings = {")
    for key, values in sorted(buildings.items()):
        lines.append(f"[{quote(key)}]={sequence(values)},")
    lines.append("}, units = {")
    for key, (cost, upkeep, turns) in sorted(units.items()):
        allowed = sequence(k for k, v in exclusive[key].items() if v)
        denied = sequence(k for k, v in exclusive[key].items() if not v)
        lines.append(f"[{quote(key)}]={{recruitment_cost={cost},upkeep_cost={upkeep},create_time={turns},"
                     f"groups={sequence(permissions[key])},allowed={allowed},denied={denied}}},")
    crews = dict(reversed(packs.table("main_units", lambda data: list(ship_crews(data).items()))))
    lines.append("}, ships = {")
    for key, row in dict(reversed(packs.table("main_units", lambda data: list(ships(data).items())))).items():
        lines.append(f"[{quote(key)}]={{{row[0]},{row[1]},{row[2]},{crews[key]}}},")
    lines.append("}, levels = {")
    for key, (chain, level, cost, turns, walls) in sorted(building_levels(packs).items()):
        lines.append(f"[{quote(key)}]={{{quote(chain)},{level},{cost},{turns}{',true' if walls else ''}}},")
    lines.append("}, food = {")
    lines.extend(f"[{quote(key)}]={value}," for key, value in sorted(building_food(packs).items()))
    return "\n".join(lines + ["}}", ""])


def recruitment_incidents(packs: PackSet) -> dict[str, bytes]:
    """Script-only treasury payloads for each active unit price. Never generated randomly."""
    import uuid

    def table(name, version, rows):
        guid = str(uuid.uuid5(uuid.NAMESPACE_URL, "llm_bridge_rome2/" + name))
        header = b"\xfd\xfe\xfc\xff" + struct.pack("<H", len(guid)) + guid.encode("utf-16le")
        header += b"\xfc\xfd\xfe\xff" + struct.pack("<IBI", version, 1, len(rows))
        return f"db/{name}_tables/llm_rome2_recruitment", header + b"".join(rows)

    def string(value):
        return struct.pack("<H", len(value)) + value.encode("ascii")

    units = active_land_units(packs)
    incidents, payloads = [], []
    for price in sorted({cost for cost, _, _ in units.values()}):
        key = string(f"llm_rome2_recruit_{price}")
        incidents.append(b"\0" + key + string("rom_event_document.png") + string("political_report.png") + b"\0")
        payloads.append(struct.pack("<q", 1600000000 + price) + key + string("TREASURY")
                        + string(f"AMOUNT[-{price}]"))
    return dict([table("incidents", 3, incidents), table("cdir_events_incident_payloads", 1, payloads)])
