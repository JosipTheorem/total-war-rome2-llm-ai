"""Read stock ROME II land recruitment data from the local PFH4 pack."""
import re
import struct
from collections import defaultdict
from pathlib import Path

from tools.rome2_pack import read_entry_bytes


def _text(data, pos):
    size = struct.unpack_from("<H", data, pos)[0]
    end = pos + 2 + size
    if end > len(data):
        raise ValueError("truncated DB string")
    return data[pos + 2:end].decode("ascii"), end


def _rows(data, version, fields, tail):
    pos = 78
    if version:
        if data[pos:pos+8] != b"\xfc\xfd\xfe\xff" + struct.pack("<I", version):
            raise ValueError("unsupported ROME II DB version")
        pos += 8
    count = struct.unpack_from("<I", data, pos + 1)[0]
    pos += 5
    for _ in range(count):
        row = []
        for _ in range(fields):
            value, pos = _text(data, pos)
            row.append(value)
        yield (*row, data[pos:pos+tail])
        pos += tail
    if pos != len(data):
        raise ValueError("unexpected ROME II DB record length")


# v14 common record section. Require all four length-prefixed strings and a transport.
_UNIT = re.compile(
    rb"([\x01-\x60])\x00(\w+)([\x01-\x08]\x00\x00\x00)([\x00\x01])"
    rb"([\x01-\x78])\x00(\w+).{12}\x01([\x01-\x60])\x00(\w+)"
    rb".{16}(.{4})\x00\x00([\x01-\x78])\x00(\w+)(.{4})\x01", re.S
)


def land_units(data):
    if data[78:86] != b"\xfc\xfd\xfe\xff\x0e\x00\x00\x00":
        raise ValueError("expected main_units v14")
    units = {}
    for m in _UNIT.finditer(data):
        if m[4] != b"\0" or any(m[i][0] != len(m[i+1]) for i in (1, 5, 7, 10)):
            continue
        key = m[11].decode()
        cost, upkeep = (int.from_bytes(m[i], "little") for i in (9, 12))
        if 0 < cost < 100000 and upkeep < 100000:
            units[key] = (cost, upkeep, m[3][0])
    if not units:
        raise ValueError("no main_units land records")
    return units


def recruitment_lua(pack: Path) -> str:
    def db(name):
        return read_entry_bytes(pack, f"db/{name}_tables/{name}")

    units = land_units(db("main_units"))
    groups = {g for g, _ in _rows(db("groupings_military"), 0, 1, 0)}
    permissions = defaultdict(set)
    for unit, group, _ in _rows(db("units_to_groupings_military_permissions"), 0, 2, 0):
        if unit in units and group in groups:
            permissions[unit].add(group)
    exclusive = defaultdict(dict)
    for unit, faction, flag in _rows(db("units_to_exclusive_faction_permissions"), 0, 2, 1):
        exclusive[unit][faction] = bool(flag[0])
    buildings = defaultdict(set)
    for building, unit, _ in _rows(db("building_units_allowed"), 3, 2, 15):
        if unit in permissions:
            buildings[building].add(unit)

    def quote(k):
        if not re.fullmatch(r"[\w-]+", k, re.ASCII):
            raise ValueError(f"unsafe DB key {k!r}")
        return '"' + k + '"'

    def sequence(keys):
        return "{" + ",".join(quote(k) for k in sorted(keys)) + "}"

    # In factions v14 the military group precedes the optional rebel faction.
    factions = db("factions")
    if factions[78:86] != b"\xfc\xfd\xfe\xff\x0e\x00\x00\x00":
        raise ValueError("expected factions v14")
    fame = db("fame_levels")
    if fame[78:86] != b"\xfc\xfd\xfe\xff\x04\0\0\0":
        raise ValueError("expected fame_levels v4")
    lines = ["return { army_caps = {"]
    for m in re.finditer(rb"\x09\x00main_rome", fame):
        row = struct.unpack_from("<9i", fame, m.start() - 36)
        lines.append(f"[{row[4]}]={row[1]},")
    lines.append("}, groups = {")
    for m in re.finditer(rb"([\x01-\x60])\x00(rom_\w+).{8}.\x00sc_\w+", factions, re.S):
        if m[1][0] != len(m[2]):
            continue
        candidates = [g for g in groups if struct.pack("<H", len(g)) + g.encode() + b"\x01\x0b\x00date_rebels" in factions[m.start()+120:m.start()+340]]
        if len(candidates) == 1:
            lines.append(f"[{quote(m[2].decode())}]={quote(candidates[0])},")
    lines.append("}, buildings = {")
    for key, values in sorted(buildings.items()):
        lines.append(f"[{quote(key)}]={sequence(values)},")
    lines.append("}, units = {")
    for key, (cost, upkeep, turns) in sorted(units.items()):
        allowed = sequence(k for k, v in exclusive[key].items() if v)
        denied = sequence(k for k, v in exclusive[key].items() if not v)
        lines.append(f"[{quote(key)}]={{recruitment_cost={cost},upkeep_cost={upkeep},create_time={turns},"
                     f"groups={sequence(permissions[key])},allowed={allowed},denied={denied}}},")
    return "\n".join(lines + ["}}", ""])


def recruitment_incidents(pack: Path) -> dict[str, bytes]:
    """Script-only treasury payloads for each stock unit price. Never generated randomly."""
    import uuid

    def table(name, version, rows):
        guid = str(uuid.uuid5(uuid.NAMESPACE_URL, "llm_bridge_rome2/" + name))
        header = b"\xfd\xfe\xfc\xff" + struct.pack("<H", len(guid)) + guid.encode("utf-16le")
        header += b"\xfc\xfd\xfe\xff" + struct.pack("<IBI", version, 1, len(rows))
        return f"db/{name}_tables/llm_rome2_recruitment", header + b"".join(rows)

    def string(value):
        return struct.pack("<H", len(value)) + value.encode("ascii")

    units = land_units(read_entry_bytes(pack, "db/main_units_tables/main_units"))
    incidents, payloads = [], []
    for price in sorted({cost for cost, _, _ in units.values()}):
        key = string(f"llm_rome2_recruit_{price}")
        incidents.append(b"\0" + key + string("rom_event_document.png") + string("political_report.png") + b"\0")
        payloads.append(struct.pack("<q", 1600000000 + price) + key + string("TREASURY")
                        + string(f"AMOUNT[-{price}]"))
    return dict([table("incidents", 3, incidents), table("cdir_events_incident_payloads", 1, payloads)])
