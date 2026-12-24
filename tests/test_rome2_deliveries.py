"""Run adapter callbacks under an optional Lua 5.1 development runtime."""
import json
from pathlib import Path
import unittest

try:
    from lupa.lua51 import LuaRuntime
except ImportError:
    LuaRuntime = None

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(LuaRuntime, "requires optional lupa.lua51")
class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.lua = LuaRuntime()
        self.lua.globals().adapter = (ROOT / "bridge/lua/live").as_posix()
        self.lua.execute("""
            local load = dofile
            dofile = function(path)
                if path:match("json.lua$") then return load(adapter .. "/json.lua") end
                if path:match("recruitment.lua$") then return {groups={}} end
            end
            local function yes() return true end
            gold, size, turn, owner = 500, 0, 1, "rom_test"
            local f = {name=function() return owner end, treasury=function() return gold end,
                       is_human=function() return false end}
            local units = {num_items=function() return size end,
                item_at=function() return {unit_key=function() return "inf" end} end}
            local ch = {has_military_force=yes, faction=function() return f end,
                military_force=function() return {unit_list=function() return units end} end}
            local model = {character_for_command_queue_index=function() return ch end,
                           turn_number=function() return turn end}
            cm = {add_listener=function(_,name,event,cond,fn) callbacks[event]=fn return true end}
            function boot()
                callbacks = {}
                LLM_BRIDGE = {dir=".", game_interface={
                    model=function() return model end,
                    trigger_custom_incident=function(_,key,incident)
                        gold = gold - tonumber(incident:match("(%d+)$"))
                    end}}
                native = load(adapter .. "/rome2_native.lua")
            end
            boot()
            native.restore_orders({turn=1,pending={["31"]={faction=owner,turn=1,count=2,cost=200,
                units={inf={quantity=2,billed=0,before=0,cost=100}}}}})
        """)

    def test_partial_delivery_then_reload_and_late_delivery(self):
        self.lua.execute("size=1; for i=1,10 do callbacks.FactionTurnStart() end")
        self.assertEqual(self.lua.globals().gold, 400)
        saved = json.loads(self.lua.globals().native.save_orders())
        self.assertEqual(saved["pending"]["31"]["cost"], 100)
        self.lua.execute("boot(); gold=400; turn=2")
        self.lua.globals().native.restore_orders(self.lua.table_from(saved, recursive=True))
        self.lua.execute("callbacks.TimeTrigger(); size=2; callbacks.TimeTrigger(); callbacks.FactionTurnStart()")
        self.assertEqual(self.lua.globals().gold, 300)
        self.assertFalse(json.loads(self.lua.globals().native.save_orders())["pending"])

    def test_unrelated_or_expired_delivery(self):
        self.lua.execute("owner='rom_other'; size=2; callbacks.TimeTrigger(); turn=3; owner='rom_test'; callbacks.FactionTurnStart()")
        self.assertEqual(self.lua.globals().gold, 500)
        self.assertFalse(json.loads(self.lua.globals().native.save_orders())["pending"])

    def test_player_consent_requires_live_matching_offer_and_bilateral_peace(self):
        self.lua.execute("""
            local load = dofile
            local old = dofile
            dofile = function(path)
                if path:match("handlers.lua$") then return assert(loadfile(path))() end
                return old(path)
            end
            handlers = dofile(adapter .. "/handlers.lua")
            local war = true
            local ai = {is_human=function() return false end, at_war_with=function() return war end}
            local player = {is_human=function() return true end, at_war_with=function() return war end}
            local world = {faction_by_key=function(_,key) if key=="ai" then return ai else return player end end}
            local model = {world=function() return world end, turn_number=function() return turn end,
                           is_player_turn=function() return true end}
            LLM_BRIDGE.game_interface = {model=function() return model end,
                force_make_peace=function() if not refuse then war=false end end}
            function offer()
                LLM_BRIDGE.peace_offers={test={source="ai",target="player",turn=1}}
            end
            function decide(args) return handlers.dispatch(LLM_BRIDGE,"req","peace_offers",args) end
            offer()
        """)
        def respond(choice, key="test"):
            return json.loads(self.lua.globals().decide(f"id={key};decision={choice}"))["ok"]

        self.assertFalse(respond("accept", "wrong"))
        self.assertTrue(respond("decline"))
        self.assertFalse(respond("accept"))
        self.lua.execute("offer(); turn=3")
        self.assertFalse(respond("accept"))
        def confirmed(key="test"):
            return json.loads(self.lua.globals().decide(f"verify={key}"))["confirmed"]

        self.lua.execute("offer(); turn=2; refuse=true")
        self.assertFalse(confirmed())
        self.assertTrue(respond("accept"))
        self.assertFalse(confirmed())
        self.lua.execute("offer(); refuse=false")
        self.assertTrue(respond("accept"))
        self.assertTrue(confirmed())
        self.assertFalse(confirmed("other"))
        self.assertFalse(respond("accept"))

    def test_partial_finance_does_not_invent_recurring_totals(self):
        self.lua.execute("""
            local f = {name=function() return "rom_test" end}
            f.region_list=function() return {num_items=function() return 2 end,
                item_at=function(_,i) return {tax_income=function() return 5+i end,
                    owning_faction=function() return f end} end} end
            ok, result=native.probe_faction_finance(nil,f)
        """)
        self.assertTrue(self.lua.globals().ok)
        self.assertEqual(json.loads(self.lua.globals().result), {"regional_tax_income": 11})
