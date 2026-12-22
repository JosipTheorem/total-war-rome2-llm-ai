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
    return data[pos + 2:end].decode("utf-8"), end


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


def _records(data: bytes, version: int, layout: str):
    """Read versioned PFH4 DB rows. s/o are required/optional UTF-8 strings."""
    if data[78:86] != b"\xfc\xfd\xfe\xff" + struct.pack("<I", version):
        raise ValueError(f"expected DB version {version}")
    pos = 91
    for _ in range(struct.unpack_from("<I", data, 87)[0]):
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
        if not re.fullmatch(r"[\w'-]+", k, re.ASCII):
            raise ValueError(f"unsafe DB key {k!r}")
        return '"' + k + '"'

    def sequence(keys):
        return "{" + ",".join(quote(k) for k in sorted(keys)) + "}"

    caps = defaultdict(dict)
    for row in _records(db("fame_levels"), 4, "iiiiiiiiisoo"):
        caps[row[9]][row[4]] = row[1]
    lines = ["return { army_caps = {"]
    for campaign, levels in sorted(caps.items()):
        lines.append(f"[{quote(campaign)}]={{")
        lines.extend(f"[{level}]={cap}," for level, cap in sorted(levels.items()))
        lines.append("},")
    lines.append("}, groups = {")
    for row in _records(db("factions"), 14, "sqssssisobbbssooffffffffffffffffffsofffobbiissosbfffsib"):
        if row[34] in groups:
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
