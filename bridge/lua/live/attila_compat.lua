-- ATTILA compatibility layer for ROME II (hot-reloaded).
-- Gives the unmodified ATTILA state_reader / state_writer scripts the `cm` campaign-manager API they
-- expect, backed by ROME II's EpisodicScripting game_interface. Unknown cm methods forward to the
-- game_interface method of the same name (ROME II and ATTILA share most of them: move_to, attack,
-- end_turn, disable_end_turn, force_*, ...).

local B = LLM_BRIDGE
local M = {}

local function episodic()
    for _, key in ipairs({"lua_scripts.EpisodicScripting", "lua_scripts.episodicscripting"}) do
        local mod = package.loaded[key]
        if type(mod) == "table" then return mod end
    end
    return nil
end

local function events_table()
    return package.loaded["data.lua_scripts.events"] or package.loaded["lua_scripts.events"]
end

local listeners = {}          -- name -> { event, cond, cb, persistent, removed }
local hooked_events = {}      -- event -> true once our dispatcher is attached
local ALREADY_FIRED = { FirstTickAfterWorldCreated = true, UICreated = true, WorldCreated = true, NewSession = true }

-- Pending time triggers by name: ROME II keeps duplicates, so re-arming the same name multiplies
-- the poll loop. Shared across reloads through B.
B.pending_triggers = B.pending_triggers or {}

local function dispatch(event, context)
    if event == "TimeTrigger" and context then
        local ok, name = pcall(function() return context.string end)
        if ok and name then B.pending_triggers[name] = nil end
    end
    for name, l in pairs(listeners) do
        if l.event == event and not l.removed then
            local pass = l.cond == true
            if type(l.cond) == "function" then
                local ok, res = pcall(l.cond, context)
                pass = ok and res and true or false
            end
            if pass then
                if not l.persistent then l.removed = true end
                local ok, err = pcall(l.cb, context)
                if not ok and B and B.log then B.log("compat listener " .. name .. " error: " .. tostring(err)) end
            end
        end
    end
end

local function hook_event(event)
    if hooked_events[event] then return true end
    local ev = events_table()
    if type(ev) ~= "table" or type(ev[event]) ~= "table" then return false end
    ev[event][#ev[event] + 1] = function(context) dispatch(event, context) end
    hooked_events[event] = true
    return true
end

local CM = {}

function CM:model() return B.game_interface:model() end

function CM:add_listener(name, event, cond, cb, persistent)
    listeners[name] = { event = event, cond = cond, cb = cb, persistent = persistent and true or false }
    local hooked = hook_event(event)
    -- Loaded mid-session: startup events already happened, run their callbacks now.
    if ALREADY_FIRED[event] and B.game_interface then
        local l = listeners[name]
        if not l.persistent then l.removed = true end
        pcall(cb, nil)
    end
    return hooked
end

function CM:remove_listener(name) if listeners[name] then listeners[name].removed = true end end

function CM:add_time_trigger(name, seconds)
    if B.pending_triggers[name] then return end
    B.pending_triggers[name] = true
    return B.game_interface:add_time_trigger(name, seconds)
end

function CM:ui_root()
    local mod = episodic()
    return mod and rawget(mod, "m_root") or nil
end

function CM:get_local_faction()
    local world = B.game_interface:model():world()
    local list = world:faction_list()
    for i = 0, list:num_items() - 1 do
        local f = list:item_at(i)
        if f:is_human() then return f:name() end
    end
    return ""
end

local saved = B.saved or {}
function CM:get_saved_value(key) return saved[key] end
function CM:set_saved_value(key, value) saved[key] = value end

-- ATTILA's force_end_turn/end_turn take no argument; ROME II's end_turn takes a bool.
function CM:end_turn() return B.game_interface:end_turn(true) end

-- ROME II ignores bare settlement:region lookups. Keep fully qualified addresses intact.
local ui = dofile(B.dir .. "/lua/ui.lua")
function CM:rome2_settlement_address(region)
    local key = ui.settlement_keys()[region]
    if not key then return nil end
    if key == "" then return "settlement:" .. region end
    return "settlement:" .. region .. ":" .. key
end

function CM:join_garrison(who, address)
    if type(address) ~= "string" then return false end
    local bare_region = address:match("^settlement:([%w_]+)$")
    local region = bare_region or address:match("^settlement:([%w_]+):")
    if bare_region then address = self:rome2_settlement_address(bare_region) end
    if not address then return false end
    local model = B.game_interface:model()
    local id = tonumber(tostring(who):match("character_cqi:(%d+)"))
    local ch = id and model:character_for_command_queue_index(id)
    if ch and ch:has_military_force() and ch:military_force():is_navy() then
        if not region then return false end
        local native = rawget(_G, "STATE_WRITER_NATIVE_MOCK")
        local home = model:world():region_manager():region_by_key(region)
        if not home or (home.is_null_interface and home:is_null_interface()) then return false end
        return native ~= nil and native.enter_port ~= nil and native.enter_port(model, ch, home:garrison_residence()) ~= nil
    end
    return B.game_interface:join_garrison(who, address)
end

function CM:leave_garrison(who, x, y)
    return B.game_interface:move_to(who, x, y, true)
end

setmetatable(CM, {
    __index = function(_, key)
        local gi = B.game_interface
        if not gi then return nil end
        local ok, fn = pcall(function() return gi[key] end)
        if ok and type(fn) == "function" then
            return function(_, ...) return fn(gi, ...) end
        end
        return nil
    end,
})

local cm_instance = setmetatable({ name = "rome2_compat" }, { __index = CM })

-- Polyfills: add ATTILA methods that ROME II interfaces lack, directly into the interface method tables
-- (getmetatable(obj).__index is a plain Lua table shared by every object of that interface type).
local function find_character_by_cqi(model, cqi)
    local function among(faction)
        local chars = faction:character_list()
        for j = 0, chars:num_items() - 1 do
            local ch = chars:item_at(j)
            if ch:cqi() == cqi then return ch end
        end
    end
    local list = model:world():faction_list()
    for i = 0, list:num_items() - 1 do
        local ch = among(list:item_at(i))
        if ch then return ch end
    end
    -- faction_list() leaves out the rebels. Only a region they hold leads to them.
    local regions = model:world():region_manager():region_list()
    for i = 0, regions:num_items() - 1 do
        local owner = regions:item_at(i):owning_faction()
        if owner:name() == "rebels" then return among(owner) end
    end
    return nil
end

local function has_treaty(f, other, wanted)
    local ok, details = pcall(function() return f:treaty_details() end)
    if not ok or type(details) ~= "table" then return false end
    local ok2, okey = pcall(function() return other:name() end)
    local list = ok2 and details[okey]
    if type(list) ~= "table" then return false end
    for _, t in ipairs(list) do
        if t == wanted then return true end
    end
    return false
end

local POLYFILLS = {
    military_force = {
        active_stance = function(mf)
            local native = rawget(_G, "STATE_WRITER_NATIVE_MOCK")
            if native and native.army_stance and mf:has_general() then
                local key = native.army_stance(mf:general_character())
                if key == "MILITARY_FORCE_ACTIVE_STANCE_TYPE_ASSEMBLE_FLEET" then
                    return "MILITARY_FORCE_ACTIVE_STANCE_TYPE_MUSTER"
                end
                return key
            end
        end,
        -- ROME II forces have no cqi; use the general's cqi (unique, and what commands address anyway).
        command_queue_index = function(mf)
            local ok, gen = pcall(function() return mf:general_character() end)
            if ok and gen then
                local ok2, c = pcall(function() return gen:cqi() end)
                if ok2 then return c end
            end
            return -1
        end,
    },
    model = {
        character_for_command_queue_index = function(model, cqi) return find_character_by_cqi(model, cqi) end,
        -- force id == its general's cqi (see military_force.command_queue_index)
        military_force_for_command_queue_index = function(model, id)
            local ch = find_character_by_cqi(model, id)
            if ch and ch:has_military_force() then return ch:military_force() end
            return nil
        end,
    },
    faction = {
        at_war_with = function(f, other) return has_treaty(f, other, "current_treaty_at_war") end,
        is_trading_with = function(f, other) return has_treaty(f, other, "current_treaty_trade_agreement") end,
        allied_with = function(f, other)
            return has_treaty(f, other, "current_treaty_military_alliance") or has_treaty(f, other, "current_treaty_defensive_alliance")
        end,
        is_horde = function() return false end,  -- no hordes in ROME II
    },
    character = {
        is_politician = function(ch) return ch:is_polititian() end,  -- ROME II spelling
    },
}

local function method_table(obj)
    local ok, mt = pcall(getmetatable, obj)
    if not ok or type(mt) ~= "table" then return nil, "metatable " .. type(mt) end
    if type(mt.__index) == "table" then return mt.__index end
    return mt, "__index is " .. type(mt.__index)
end

local applied = {}
function M.apply_polyfills()
    local gi = B.game_interface
    CM.game_interface = gi -- ATTILA's shroud and camera actions call it directly
    local world = gi:model():world()
    local samples = { model = gi:model() }
    local flist = world:faction_list()
    samples.faction = flist:item_at(0)
    for i = 0, flist:num_items() - 1 do
        local f = flist:item_at(i)
        local ml = f:military_force_list()
        if ml:num_items() > 0 then
            samples.military_force = ml:item_at(0)
            samples.character = ml:item_at(0):general_character()
            break
        end
    end
    for kind, methods in pairs(POLYFILLS) do
        local tbl, why = nil, "no sample"
        if samples[kind] then tbl, why = method_table(samples[kind]) end
        if why then applied[#applied + 1] = kind .. ": " .. tostring(why) end
        if tbl then
            for name, fn in pairs(methods) do
                if tbl[name] == nil then tbl[name] = fn; applied[#applied + 1] = kind .. "." .. name end
            end
        end
    end
    return applied
end

-- ROME II discards print(); the ATTILA scripts log through it. Send it to llm_bridge/attila_log.txt.
local function install_print()
    if rawget(_G, "LLM_BRIDGE_PRINT_INSTALLED") then return end
    local original = print
    _G.print = function(...)
        local parts = {}
        for i = 1, select("#", ...) do parts[#parts + 1] = tostring((select(i, ...))) end
        local f = io.open(((B and B.dir) or "llm_bridge") .. "/attila_log.txt", "ab")
        if f then f:write(os.date("%H:%M:%S "), table.concat(parts, " "), "\n"); f:close() end
        if original then pcall(original, ...) end
    end
    _G.LLM_BRIDGE_PRINT_INSTALLED = true
end

-- The pending-trigger flag must be cleared BEFORE any TimeTrigger handler re-arms its timer
-- (the ATTILA writer re-arms inside its own hook), so this clearing hook goes first in the list.
local function install_trigger_clear_hook()
    local ev = events_table()
    if type(ev) ~= "table" or type(ev.TimeTrigger) ~= "table" then return end
    if B.trigger_clear_hook then
        for i = #ev.TimeTrigger, 1, -1 do
            if ev.TimeTrigger[i] == B.trigger_clear_hook then table.remove(ev.TimeTrigger, i) end
        end
    end
    B.trigger_clear_hook = function(context)
        local ok, name = pcall(function() return context.string end)
        if ok and name then B.pending_triggers[name] = nil end
    end
    table.insert(ev.TimeTrigger, 1, B.trigger_clear_hook)
end

function M.install(reader_dir, writer_dir)
    -- campaign_name is a predicate in ROME II. Preserve the unknown marker on unrecognised maps.
    local model = B.game_interface:model()
    for _, key in ipairs({ "main_rome", "main_emperor", "main_gaul", "main_greek", "main_punic",
                           "main_invasion", "main_3c", "prologue_01", "prologue_02", "prologue_03" }) do
        local ok, matches = pcall(function() return model:campaign_name(key) end)
        if ok and matches then cm_instance.name = key; break end
    end
    install_print()
    install_trigger_clear_hook()
    local ok, res = pcall(M.apply_polyfills)
    M.polyfill_result = ok and res or ("error: " .. tostring(res))
    -- ATTILA scripts attach to the global `events` table; in ROME II it only exists in all_scripted's env.
    if rawget(_G, "events") == nil then _G.events = events_table() end
    _G.get_cm = function() return cm_instance end
    _G.cm = cm_instance
    _G.STATE_READER_DIR = reader_dir
    _G.STATE_WRITER_DIR = writer_dir
    local mod = episodic()
    if mod then
        local ok_ui, cui = pcall(function() return mod.CampaignUI end)
        if ok_ui and cui and rawget(_G, "CampaignUI") == nil then _G.CampaignUI = cui end
        local ok_c, uic = pcall(function() return mod.UIComponent end)
        if ok_c and uic and rawget(_G, "UIComponent") == nil then _G.UIComponent = uic end
    end
    return cm_instance
end

function M.listener_names()
    local out = {}
    for name, l in pairs(listeners) do if not l.removed then out[#out + 1] = name .. "@" .. l.event end end
    table.sort(out)
    return out
end

return M
