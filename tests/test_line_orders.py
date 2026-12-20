import json
import math
import tempfile
import unittest
from pathlib import Path

from ai_agent.battle_ai.battle_prompt import BattleView
from ai_agent.battle_ai.line_orders import parse, shape_slots
from battle_bridge import client
from tests.test_battle_prompt import CLASSES, field_state


def _view(numbered=False):
    state = field_state()  # raiders b visible, raiders c hidden
    view = BattleView(1, 2, CLASSES, numbered=numbered)
    view.prompt(state)
    return view, state


class LineOrderTests(unittest.TestCase):
    def test_move_directions_keep_group_shape(self):
        view, state = _view()
        res = parse("A,B move N 100\nC run E 50", view, state)
        cmds, bad = res["cmds"], res["bad"]
        self.assertEqual(bad, [])
        self.assertEqual(cmds["1.2.1"], ("move", "1.2.1", "-40", "-100", "1"))  # every move runs
        self.assertEqual(cmds["1.2.2"], ("move", "1.2.2", "0", "-100", "1"))
        self.assertEqual(cmds["1.2.3"], ("move", "1.2.3", "90", "-200", "1"))

    def test_cells_attack_halt_and_first_order_counts(self):
        view, state = _view(numbered=True)
        x, z = view.cell_center(3, 4)
        res = parse("```\nPLAN: pin d, flank with cavalry\nD to 03,04 run\nA,B attack d\nA to 05,05\nE attack c\nZ attack d\n"
                    "D to 99,01\nhold the line\nwait\n```", view, state)
        cmds, bad = res["cmds"], res["bad"]
        self.assertEqual(res["plan"], "pin d, flank with cavalry")
        self.assertEqual(cmds["1.2.4"], ("move", "1.2.4", f"{x:.0f}", f"{z:.0f}", "1"))
        self.assertEqual(cmds["1.2.1"], ("attack", "1.2.1", "2.1.4", "1"))  # attack then move: the first counts
        self.assertEqual(cmds["1.2.2"], ("attack", "1.2.2", "2.1.4", "1"))
        self.assertNotIn("1.2.5", cmds)
        self.assertTrue(any("A already ordered, kept the first" in b for b in bad))
        self.assertTrue(any("'D to 99,01' (D already ordered" in b for b in bad))
        bad = [b for b in bad if "already ordered" not in b]
        self.assertEqual(len(bad), 3)
        self.assertTrue(any("c is not a visible enemy" in b for b in bad))
        self.assertTrue(any("no unit of yours called Z" in b for b in bad))
        self.assertTrue(any("not an order" in b for b in bad))
        off = parse("F to 99,01", view, state)["bad"]
        self.assertEqual(off, ["'F to 99,01' (cell 99,01 is not on the map)"])

    def test_all_and_ally_are_not_commandable(self):
        view, state = _view()
        res = parse("all move N 10\n1 move N 10", view, state)
        cmds, bad = res["cmds"], res["bad"]
        self.assertEqual(sorted(cmds), [f"1.2.{i}" for i in range(1, 7)])
        self.assertEqual(len(bad), 1)

    def test_form_archers_front_puts_missile_ahead_and_cavalry_on_wings(self):
        view, state = _view()
        view.classes = {**CLASSES, "att_rom_scout_equites": "cav_melee"}  # as in the installed data
        res = parse("all form archers_front N", view, state)
        cmds, bad = res["cmds"], res["bad"]
        self.assertEqual(bad, [])
        z = {uid: float(c[3]) for uid, c in cmds.items()}
        x = {uid: float(c[2]) for uid, c in cmds.items()}
        self.assertTrue(all(c[0] == "place" and c[4] == "0" for c in cmds.values()))
        self.assertGreater(z["1.2.4"], z["1.2.1"])  # ballistarii (missile) in front (north) of the legion
        melee_x = sorted((x[u], u) for u in ("1.2.1", "1.2.2", "1.2.3", "1.2.5", "1.2.6"))
        self.assertEqual({melee_x[0][1], melee_x[-1][1]}, {"1.2.5", "1.2.6"})  # scouts on the wings

    def test_repeated_orders_are_not_resent_and_routing_units_refuse(self):
        view, state = _view(numbered=True)
        first = parse("A attack d\nB to 10,10\nC to 12,12\nD walk N 50\nE hold position\nF halt", view, state)
        self.assertEqual(sorted(first["cmds"]), ["1.2.1", "1.2.2", "1.2.3", "1.2.4"])
        self.assertEqual(sum("not an order" in b for b in first["bad"]), 2)  # halt/hold are not orders
        self.assertEqual(first["cmds"]["1.2.4"][-1], "1")  # walk is ignored: every move runs
        view.remember(first["cmds"], [{"ok": True}] * len(first["cmds"]), state, first["plan"])
        again = parse("A attack d\nB to 10,10\nC to 12,12\nB attack e", view, state)
        self.assertEqual(again["cmds"], {})  # all three repeat the current order; B's second order is refused
        self.assertEqual(again["unchanged"], 3)
        self.assertTrue(any("B already ordered" in b for b in again["bad"]))
        changed = parse("A attack e\nB to 10,10 run", view, state)
        self.assertEqual(sorted(changed["cmds"]), ["1.2.1"])  # new target; "run" changes nothing
        state["alliances"][0]["armies"][1]["units"][2]["routing"] = True  # C routs
        rout = parse("C attack d\nall attack d", view, state)
        self.assertTrue(any("C routing, cannot take orders" in b for b in rout["bad"]))
        self.assertNotIn("1.2.3", rout["cmds"])
        self.assertEqual(len(rout["bad"]), 1)  # "all" skips the routing unit silently

    def test_prompt_shows_current_orders_and_plan(self):
        from ai_agent.battle_ai.battle_prompt import FIXED_CELL

        state = field_state()
        view = BattleView(1, 2, CLASSES, numbered=True, cell=FIXED_CELL)
        view.prompt(state)
        res = parse("PLAN: hold and shoot\nA attack d\nD to 20,12", view, state)
        view.remember(res["cmds"], [{"ok": True}] * len(res["cmds"]), state, res["plan"])
        text = view.prompt(state)
        self.assertIn("YOUR PLAN: hold and shoot", text)
        self.assertRegex(text, r"\nA .*\| order: attack d")
        self.assertRegex(text, r"\nD .*\| order: to 20,12, \d+m to go")
        self.assertRegex(text, r"\nE .*\| order: none")
        self.assertIn("the field is columns 00-39, rows 00-23; only the part with units is drawn", text)
        self.assertRegex(text, r"\n1 +palatina guards .*\(off map, \d+m SW of your army\)")  # parked general

    def test_line_facing_south_does_not_cross_and_same_form_is_not_resent(self):
        units = [{"id": f"1.1.{i}", "type": "x", "pos": {"x": -80 + 40 * i, "z": 0}} for i in range(5)]
        slots = shape_slots(units, "line", 0, -100, 180, {})
        self.assertTrue(all(round(sx) == u["pos"]["x"] for u, sx, _, _ in slots))  # each unit keeps its side
        view, state = _view(numbered=True)
        first = parse("A,B,C form line 10,10 S", view, state)
        view.remember(first["cmds"], [{"ok": True}] * len(first["cmds"]), state, None)
        again = parse("A,B,C form line 10,10 S", view, state)
        self.assertEqual((again["cmds"], again["unchanged"]), ({}, 3))
        turned = parse("A,B,C form line 10,10 E", view, state)
        self.assertEqual(len(turned["cmds"]), 3)  # new facing is a new order

    def test_formation_runs_and_units_wait_until_in_place(self):
        from ai_agent.battle_ai.battle_prompt import FIXED_CELL

        state = field_state()
        view = BattleView(1, 2, CLASSES, numbered=True, cell=FIXED_CELL)
        view.prompt(state)
        res = parse("A,B form line 10,10 N", view, state)
        self.assertTrue(all(c[-1] == "1" for c in res["cmds"].values()))
        view.remember(res["cmds"], [{"ok": True}] * len(res["cmds"]), state, None, res["forms"])
        text = view.prompt(state)
        self.assertRegex(text, r"\nA .*\| order: forming, to \d\d,10 facing N, \d+m to go")
        busy = parse("A attack d\nall move N 50", view, state)
        self.assertTrue(any("A still forming" in b for b in busy["bad"]))
        self.assertNotIn("1.2.1", busy["cmds"])
        self.assertNotIn("1.2.2", busy["cmds"])  # "all" skips forming units silently
        self.assertIn("1.2.3", busy["cmds"])
        a, b = state["alliances"][0]["armies"][1]["units"][:2]
        o = view.orders[view.key(a)]
        a["pos"] = {"x": o["x"], "y": 0, "z": o["z"]}  # A arrives first: free, B still forming
        view.prompt(state)
        self.assertEqual(view.forming(), {view.key(b)})
        o = view.orders[view.key(b)]
        b["pos"] = {"x": o["x"], "y": 0, "z": o["z"]}
        view.prompt(state)
        self.assertEqual(view.forming(), set())
        self.assertIn("1.2.1", parse("A attack d", view, state)["cmds"])

    def test_face_turns_units_where_they_stand(self):
        view, state = _view(numbered=True)
        res = parse("A,B face E", view, state)
        a = state["alliances"][0]["armies"][1]["units"][0]
        self.assertEqual(res["cmds"]["1.2.1"], ("place", "1.2.1", f"{a['pos']['x']:.0f}", f"{a['pos']['z']:.0f}", "90", ".", "1"))
        view.remember(res["cmds"], [{"ok": True}] * 2, state, None)
        self.assertEqual(parse("A,B face E", view, state)["unchanged"], 2)
        self.assertEqual(len(parse("A face S", view, state)["cmds"]), 1)

    def test_square_faces_outwards_and_rotates(self):
        units = [{"id": f"1.1.{i}", "type": "x", "pos": {"x": 0, "z": 0}} for i in range(4)]
        slots = shape_slots(units, "square", 100, 100, 90, {})
        faces = [round(f) for _, _, _, f in slots]
        self.assertEqual(faces, [90, 180, 270, 0])
        front = slots[0]  # facing east: the front side lies east of the centre
        self.assertGreater(front[1], 100)
        self.assertAlmostEqual(front[2], 100, delta=1)
        self.assertTrue(all(math.hypot(sx - 100, sz - 100) < 40 for _, sx, sz, _ in slots))

    def test_send_many_queues_all_lines_in_one_write(self):
        with tempfile.TemporaryDirectory() as d:
            rt = Path(d)
            res = client.send_many([("halt", "1.1.1"), ("move", "1.1.2", "10", "-20", "1")], runtime_dir=rt, wait_s=0.3)
            lines = (rt / "command.txt").read_text().splitlines()
            self.assertEqual([l.split()[1:] for l in lines], [["halt", "1.1.1"], ["move", "1.1.2", "10", "-20", "1"]])
            self.assertEqual([r["ok"] for r in res], [False, False])  # no bridge: timeouts
            (rt / "results.txt").write_text("".join(json.dumps({"id": l.split()[0], "ok": True}) + "\n" for l in lines))
            self.assertEqual(client.send_many([], runtime_dir=rt), [])


if __name__ == "__main__":
    unittest.main()
