-- ROME II read-only state reader (hot-reloaded).
-- Every getter is pcall-wrapped: a Rome II method that does not exist yields nil, never an error.
-- JSON shape follows the ATTILA state_reader where the concept exists; Rome II extras are added
-- as new fields, never renames.

local DIR = (LLM_BRIDGE and LLM_BRIDGE.dir) or "llm_bridge"
local json = dofile(DIR .. "/lua/json.lua")
local arr = json.array

local M = {}

local function invoke(obj, method, ...) return obj[method](obj, ...) end

-- Crash tracing: with trace=1 every getter name is written + flushed to llm_bridge/trace.txt
-- BEFORE it is called, so after a native crash the last line names the culprit.
local TRACE = nil
local trace_context = ""
function M.set_trace(enabled)
    if TRACE then pcall(TRACE.close, TRACE); TRACE = nil end
    if enabled then TRACE = io.open(DIR .. "/trace.txt", "wb") end
end
local function trace_ctx(text) trace_context = text end

-- Getters known to crash the game natively. Never call them.
local DENY = {
    routed_in_battle = true,
    body_guard_casulties = true,
    -- Rome II, verified 2026-12-20 21:03 by trace.txt: native crash on the 22nd character of the
    -- first active faction (a character without an army), turn 2 of a fresh Arverni save.
    is_carrying_troops = true,
}

local function try_m(obj, method, ...)
    if obj == nil or DENY[method] then return nil end
    if TRACE then TRACE:write(trace_context, " ", method, "\n"); TRACE:flush() end
    local ok, v = pcall(invoke, obj, method, ...)
    if ok then return v end
    return nil
end

local function not_null(obj)
    if obj == nil then return false end
    local null = try_m(obj, "is_null_interface")
    return null ~= true
end

local function list_items(list)
    local out = {}
    if not not_null(list) then return out end
    local n = try_m(list, "num_items") or 0
    for i = 0, n - 1 do
        local item = try_m(list, "item_at", i)
        if not_null(item) then out[#out + 1] = item end
    end
    return out
end

local function scalar(v)
    local tv = type(v)
    if tv == "number" or tv == "string" or tv == "boolean" then return v end
    return nil
end

-- Read many scalar getters at once; only keeps values that are numbers/strings/booleans.
local function read_fields(obj, names, into)
    into = into or {}
    for _, name in ipairs(names) do
        local v = scalar(try_m(obj, name))
        if v ~= nil then into[name] = v end
    end
    return into
end

------------------------------------------------------------------------------------------
-- API discovery (metatable scan, same trick as the ATTILA reader).

local function list_methods(obj)
    if obj == nil then return nil end
    local seen = {}
    local function scan(t)
        if type(t) ~= "table" then return end
        for k in pairs(t) do if type(k) == "string" then seen[k] = true end end
    end
    if type(obj) == "table" then scan(obj) end
    local ok, mt = pcall(getmetatable, obj)
    if ok and type(mt) == "table" then
        scan(mt)
        scan(mt.__index)
    end
    local out = arr({})
    for k in pairs(seen) do out[#out + 1] = k end
    table.sort(out)
    return out
end

function M.collect_api(gi)
    local model = try_m(gi, "model")
    local world = try_m(model, "world")
    local api = {
        game_interface = list_methods(gi),
        model = list_methods(model),
        world = list_methods(world),
        CampaignUI = list_methods(rawget(_G, "CampaignUI")),
        pending_battle = list_methods(try_m(model, "pending_battle")),
        region_manager = list_methods(try_m(world, "region_manager")),
        globals = list_methods(_G),
    }
    -- UI access candidates: EpisodicScripting module env (m_root = UIComponent root), CampaignUI.
    for _, key in ipairs({"lua_scripts.EpisodicScripting", "lua_scripts.episodicscripting"}) do
        local mod = package.loaded[key]
        if type(mod) == "table" then
            api.episodic_module = list_methods(mod)
            local root = rawget(mod, "m_root")
            api.m_root_type = type(root)
            if root ~= nil then api.ui_root = list_methods(root) end
            local ok_ui, env_ui = pcall(function() return mod.CampaignUI end)
            if ok_ui and env_ui ~= nil then api.CampaignUI_in_module = list_methods(env_ui) end
            -- top two levels of the UI tree: "id(children)"
            local ok_c, UIC = pcall(function() return mod.UIComponent end)
            if root ~= nil and ok_c and UIC then
                local tree = arr({})
                local n = try_m(root, "ChildCount") or 0
                for i = 0, n - 1 do
                    local child = UIC(root:Find(i))
                    local cn = try_m(child, "ChildCount") or 0
                    local kids = {}
                    for j = 0, math.min(cn, 40) - 1 do
                        local k = UIC(child:Find(j))
                        kids[#kids + 1] = tostring(try_m(k, "Id")) .. (try_m(k, "Visible") and "" or "(hidden)")
                    end
                    tree[#tree + 1] = tostring(try_m(child, "Id")) .. " [" .. table.concat(kids, ", ") .. "]"
                end
                api.ui_tree = tree
            end
            break
        end
    end
    local hook_env = rawget(_G, "LLM_BRIDGE_HOOK_ENV")
    if type(hook_env) == "table" then api.hook_env = list_methods(hook_env) end
    api.UIComponent_global = type(rawget(_G, "UIComponent"))
    api.package_loaded = list_methods(package.loaded)
    local factions = list_items(try_m(world, "faction_list"))
    local f = nil
    for _, cand in ipairs(factions) do
        if try_m(cand, "is_human") then f = cand break end
    end
    f = f or factions[1]
    if f then
        api.faction = list_methods(f)
        local chars = list_items(try_m(f, "character_list"))
        if chars[1] then
            api.character = list_methods(chars[1])
            api.family_member = list_methods(try_m(chars[1], "family_member"))
        end
        local forces = list_items(try_m(f, "military_force_list"))
        if forces[1] then
            api.military_force = list_methods(forces[1])
            local units = list_items(try_m(forces[1], "unit_list"))
            if units[1] then api.unit = list_methods(units[1]) end
        end
        local regions = list_items(try_m(f, "region_list"))
        if regions[1] then
            local r = regions[1]
            api.region = list_methods(r)
            api.settlement = list_methods(try_m(r, "settlement"))
            api.garrison_residence = list_methods(try_m(r, "garrison_residence"))
            local slots = list_items(try_m(r, "slot_list"))
            if slots[1] then
                api.slot = list_methods(slots[1])
                for _, s in ipairs(slots) do
                    if try_m(s, "has_building") then api.building = list_methods(try_m(s, "building")) break end
                end
            end
        end
    end
    return api
end

------------------------------------------------------------------------------------------
-- Snapshot

local CHARACTER_FIELDS = {
    -- Verified against the live Rome II API (api op, 2026-12-20). Never add routed_in_battle /
    -- body_guard_casulties: native 0xc0000005 crashes after battles in ATTILA, same engine family.
    -- character_type / forename / surname take a key and return a boolean check in Rome II.
    "cqi", "get_forename", "get_surname", "rank", "age",
    "is_male", "is_faction_leader", "is_polititian", "get_political_party_id", "has_spouse",
    "has_military_force", "has_garrison_residence", "has_region", "in_settlement", "in_port",
    "is_embedded_in_military_force", "is_besieging", "is_blockading", "is_carrying_troops",
    "is_ambushing", "is_deployed", "is_hidden", "performed_action_this_turn",
    "logical_position_x", "logical_position_y", "display_position_x", "display_position_y",
    "action_points_remaining_percent", "action_points_per_turn", "battles_fought", "battles_won",
    "number_of_traits", "turns_at_sea", "turns_in_enemy_regions", "turns_in_own_regions",
}

local FORCE_FIELDS = {
    "is_army", "is_navy", "upkeep", "has_general", "contains_mercenaries", "has_garrison_residence",
}

local UNIT_FIELDS = {
    "unit_key", "percentage_proportion_of_full_strength", "unit_class", "unit_category",
    "has_unit_commander", "is_land_unit", "is_naval_unit",
}

local FACTION_FIELDS = {
    "name", "is_human", "treasury", "culture", "subculture", "state_religion", "government_type",
    "at_war", "tax_level", "tax_category", "trade_value", "trade_value_percent", "treasury_percent",
    "imperium_level", "losing_money", "has_food_shortage", "total_food", "num_allies", "num_generals",
    "num_trade_agreements", "num_factions_in_war_with", "num_enemy_trespassing_armies",
    "research_queue_idle", "trade_route_limit_reached", "has_home_region", "has_faction_leader",
    "upkeep_expenditure_percent", "started_war_this_turn", "ended_war_this_turn", "difficulty_level",
    "sea_trade_route_raided", "has_researched_all_technologies",
}

local REGION_FIELDS = {
    "name", "province_name", "public_order", "majority_religion", "squalor", "sanitation",
    "town_wealth_growth", "num_buildings", "region_wealth", "region_wealth_change_percent",
    "tax_income", "last_building_constructed_key",
}

local function to_plain(v, depth)
    depth = depth or 0
    local tv = type(v)
    if tv == "number" or tv == "string" or tv == "boolean" then return v end
    if tv ~= "table" or depth > 3 then return tv == "nil" and nil or ("<" .. tv .. ">") end
    local out = {}
    for k, val in pairs(v) do out[tostring(k)] = to_plain(val, depth + 1) end
    return out
end
M.to_plain = to_plain

local function collect_units(force, seen_units)
    local units = arr({})
    for _, u in ipairs(list_items(try_m(force, "unit_list"))) do
        trace_ctx("unit")
        local rec = read_fields(u, UNIT_FIELDS)
        if rec.unit_key then seen_units[rec.unit_key] = true end
        units[#units + 1] = rec
    end
    return units
end

local function collect_forces(f, seen_units)
    local forces = arr({})
    for _, mf in ipairs(list_items(try_m(f, "military_force_list"))) do
        trace_ctx("force")
        local rec = read_fields(mf, FORCE_FIELDS)
        local gen = try_m(mf, "general_character")
        if not_null(gen) then
            rec.general_cqi = scalar(try_m(gen, "cqi"))
            rec.x = scalar(try_m(gen, "logical_position_x"))
            rec.y = scalar(try_m(gen, "logical_position_y"))
            local region = try_m(gen, "region")
            if not_null(region) then rec.region = scalar(try_m(region, "name")) end
        end
        rec.units = collect_units(mf, seen_units)
        forces[#forces + 1] = rec
    end
    return forces
end

-- Rome II agent type keys (character_type(key) is a boolean check).
local CHARACTER_TYPE_KEYS = { "general", "admiral", "dignitary", "champion", "spy", "colonel", "minister" }

local function character_type_of(ch)
    for _, key in ipairs(CHARACTER_TYPE_KEYS) do
        if try_m(ch, "character_type", key) == true then return key end
    end
    return nil
end

local function collect_characters(f)
    local chars = arr({})
    for _, ch in ipairs(list_items(try_m(f, "character_list"))) do
        trace_ctx("character")
        local rec = read_fields(ch, CHARACTER_FIELDS)
        rec.character_type = character_type_of(ch)
        local region = try_m(ch, "region")
        if not_null(region) then rec.region = scalar(try_m(region, "name")) end
        if try_m(ch, "has_military_force") then
            local mf = try_m(ch, "military_force")
            if not_null(mf) then rec.force_is_navy = scalar(try_m(mf, "is_navy")) end
        end
        chars[#chars + 1] = rec
    end
    return chars
end

local function collect_buildings(region, seen_buildings)
    local slots = arr({})
    for _, s in ipairs(list_items(try_m(region, "slot_list"))) do
        trace_ctx("slot")
        local rec = read_fields(s, { "name", "type", "has_building", "slot_key" })
        if rec.has_building then
            local b = try_m(s, "building")
            if not_null(b) then
                rec.building = scalar(try_m(b, "name"))
                rec.building_chain = scalar(try_m(b, "chain"))
                rec.building_superchain = scalar(try_m(b, "superchain"))
                if rec.building then seen_buildings[rec.building] = true end
            end
        end
        slots[#slots + 1] = rec
    end
    return slots
end

local ui = dofile(DIR .. "/lua/ui.lua")

local function collect_regions(world, seen_buildings)
    local regions = arr({})
    local settlement_keys = ui.settlement_keys()
    local rm = try_m(world, "region_manager")
    for _, r in ipairs(list_items(try_m(rm, "region_list"))) do
        trace_ctx("region")
        local rec = read_fields(r, REGION_FIELDS)
        rec.settlement_key = rec.name and settlement_keys[rec.name] or nil
        local owner = try_m(r, "owning_faction")
        if not_null(owner) then rec.owner = scalar(try_m(owner, "name")) end
        local settlement = try_m(r, "settlement")
        if not_null(settlement) then
            rec.settlement_x = scalar(try_m(settlement, "logical_position_x"))
            rec.settlement_y = scalar(try_m(settlement, "logical_position_y"))
        end
        local gr = try_m(r, "garrison_residence")
        if not_null(gr) then
            rec.under_siege = scalar(try_m(gr, "is_under_siege"))
        end
        local adj = arr({})
        for _, a in ipairs(list_items(try_m(r, "adjacent_region_list"))) do
            adj[#adj + 1] = try_m(a, "name")
        end
        if #adj > 0 then rec.adjacent_regions = adj end
        rec.slots = collect_buildings(r, seen_buildings)
        regions[#regions + 1] = rec
    end
    return regions
end

function M.dump_state(gi, opts, B)
    M.set_trace(opts.trace ~= nil)
    local ok, state = pcall(M.dump_state_inner, gi, opts, B)
    M.set_trace(false)
    if not ok then error(state) end
    return state
end

function M.dump_state_inner(gi, opts, B)
    local t0 = os.clock()
    local model = gi:model()
    local world = model:world()
    local seen_units, seen_buildings = {}, {}

    local all_factions = list_items(try_m(world, "faction_list"))
    local active = {}
    local inactive = arr({})
    local player = nil
    for _, f in ipairs(all_factions) do
        local nreg = try_m(try_m(f, "region_list"), "num_items") or 0
        local nforce = try_m(try_m(f, "military_force_list"), "num_items") or 0
        if nreg > 0 or nforce > 0 then active[#active + 1] = f else inactive[#inactive + 1] = try_m(f, "name") end
        if try_m(f, "is_human") then player = player or try_m(f, "name") end
    end

    local factions = arr({})
    for i, f in ipairs(active) do
        trace_ctx("faction")
        local rec = read_fields(f, FACTION_FIELDS)
        rec.key = rec.name
        -- Rome II faction has no at_war_with(); treaty_details() returns
        -- { [faction_key] = { "current_treaty_at_war", ..., culture=..., subculture=... } }.
        local wars, allies, trades, treaties = arr({}), arr({}), arr({}), {}
        local details = try_m(f, "treaty_details")
        if type(details) == "table" then
            for okey, info in pairs(details) do
                if type(info) == "table" then
                    local list = arr({})
                    for _, t in ipairs(info) do
                        if type(t) == "string" then
                            local short = t:gsub("^current_treaty_", "")
                            list[#list + 1] = short
                            if short == "at_war" then wars[#wars + 1] = okey
                            elseif short:find("alliance") then allies[#allies + 1] = okey
                            elseif short == "trade_agreement" then trades[#trades + 1] = okey end
                        end
                    end
                    if #list > 0 then treaties[okey] = list end
                end
            end
        end
        table.sort(wars); table.sort(allies); table.sort(trades)
        rec.at_war_with, rec.allied_with, rec.trading_with, rec.treaties = wars, allies, trades, treaties
        local regs = arr({})
        for _, r in ipairs(list_items(try_m(f, "region_list"))) do regs[#regs + 1] = try_m(r, "name") end
        rec.regions = regs
        if try_m(f, "has_faction_leader") then
            local leader = try_m(f, "faction_leader")
            if not_null(leader) then rec.leader_cqi = scalar(try_m(leader, "cqi")) end
        end
        if try_m(f, "has_home_region") then
            local hr = try_m(f, "home_region")
            if not_null(hr) then rec.home_region = scalar(try_m(hr, "name")) end
        end
        local attitudes = try_m(f, "faction_attitudes")
        if type(attitudes) == "table" then rec.attitudes = to_plain(attitudes) end
        rec.characters = collect_characters(f)
        rec.forces = collect_forces(f, seen_units)
        factions[#factions + 1] = rec
    end

    local regions = collect_regions(world, seen_buildings)
    local unit_keys, building_keys = arr({}), arr({})
    for k in pairs(seen_units) do unit_keys[#unit_keys + 1] = k end
    for k in pairs(seen_buildings) do building_keys[#building_keys + 1] = k end
    table.sort(unit_keys)
    table.sort(building_keys)

    local events = arr({})
    for _, e in ipairs(B.event_log) do events[#events + 1] = e end

    local state = {
        game = "rome2",
        turn = scalar(try_m(model, "turn_number")),
        season = scalar(try_m(model, "season")),
        is_player_turn = scalar(try_m(model, "is_player_turn")),
        is_multiplayer = scalar(try_m(model, "is_multiplayer")),
        campaign_name = (function()
            for _, key in ipairs({ "main_rome", "main_emperor", "main_gaul", "main_greek", "main_punic",
                                   "main_invasion", "prologue_01", "prologue_02", "prologue_03" }) do
                if try_m(model, "campaign_name", key) == true then return key end
            end
            return nil
        end)(),
        difficulty_level = scalar(try_m(model, "difficulty_level")),
        player_faction = player,
        factions = factions,
        inactive_factions = inactive,
        regions = regions,
        unit_keys_seen = unit_keys,
        building_keys_seen = building_keys,
        recent_events = events,
    }
    state.elapsed_ms = math.floor((os.clock() - t0) * 1000)
    return state
end

return M
