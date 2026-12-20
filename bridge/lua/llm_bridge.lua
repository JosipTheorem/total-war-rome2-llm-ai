-- ROME II LLM bridge (Phase 2 hello-world).
-- Loaded from our overridden lua_scripts/all_scripted.lua inside llm_bridge_rome2.pack.
-- Writes plain-text proof lines into <game root>/llm_bridge/ so Python can verify the Lua ran.
-- Every game call is wrapped in pcall; this file must never raise into the game.

local DIR = "llm_bridge"
local LOAD_ID = tostring(os and os.time and os.time() or "?") .. "-" .. tostring(math.random(100000, 999999))

local function append_line(name, text)
    if not io or not io.open then return false end
    local f = io.open(DIR .. "/" .. name, "ab")
    if not f then return false end
    f:write(text, "\n")
    f:close()
    return true
end

local function stamp()
    return (os and os.date and os.date("%Y-%m-%d %H:%M:%S") or "?") .. " [" .. LOAD_ID .. "] "
end

local function log(text)
    append_line("hello.txt", stamp() .. text)
end

-- 1. Prove we ran and record which Lua libraries exist (Unknown 2 in the plan).
log("loaded " .. tostring(_VERSION)
    .. " io=" .. type(io) .. " os=" .. type(os)
    .. " loadlib=" .. type(package and package.loadlib)
    .. " debug=" .. type(debug)
    .. " CampaignUI=" .. type(CampaignUI)
    .. " BattleManager=" .. type(rawget(_G, "BattleManager"))
    .. " GAME=" .. type(rawget(_G, "GAME"))
    .. " events=" .. type(rawget(_G, "events")))

local function find_game_interface()
    for _, key in ipairs({"lua_scripts.EpisodicScripting", "lua_scripts.episodicscripting",
                          "data.lua_scripts.EpisodicScripting", "data.lua_scripts.episodicscripting"}) do
        local mod = package.loaded[key]
        if type(mod) == "table" and mod.game_interface then return mod.game_interface, key end
    end
    return nil, nil
end

local heartbeat_count = 0
local HEARTBEAT_TRIGGER = "llm_bridge_heartbeat"

local function arm_heartbeat()
    local gi = find_game_interface()
    if gi then pcall(gi.add_time_trigger, gi, HEARTBEAT_TRIGGER, 1.0) end
end

-- all_scripted.lua sets `events` in its own environment, not in _G (seen in game 2026-12-20:
-- events=nil from here). The table itself is the module data.lua_scripts.events.
local function find_events_table()
    for _, key in ipairs({"data.lua_scripts.events", "lua_scripts.events"}) do
        if type(package.loaded[key]) == "table" then return package.loaded[key], key end
    end
    local hook_env = rawget(_G, "LLM_BRIDGE_HOOK_ENV")
    if type(hook_env) == "table" and type(hook_env.events) == "table" then return hook_env.events, "hook_env" end
    return rawget(_G, "events"), "_G"
end

local EVENTS, EVENTS_SOURCE = find_events_table()
log("events table=" .. type(EVENTS) .. " via " .. tostring(EVENTS_SOURCE))

local function add_callback(event_name, fn)
    local ev = EVENTS
    if type(ev) ~= "table" or type(ev[event_name]) ~= "table" then
        log("no event table " .. event_name)
        return
    end
    ev[event_name][#ev[event_name] + 1] = function(context)
        local ok, err = pcall(fn, context)
        if not ok then log("callback " .. event_name .. " error: " .. tostring(err)) end
    end
end

add_callback("NewSession", function() log("event NewSession") end)
add_callback("UICreated", function(context)
    log("event UICreated string=" .. tostring(context and context.string))
end)
add_callback("WorldCreated", function() log("event WorldCreated") end)
add_callback("FirstTickAfterWorldCreated", function()
    local gi, key = find_game_interface()
    log("event FirstTickAfterWorldCreated game_interface=" .. type(gi) .. " via " .. tostring(key))
    if gi then
        local ok, model = pcall(gi.model, gi)
        log("probe game_interface:model() ok=" .. tostring(ok) .. " type=" .. type(model))
    end
    arm_heartbeat()
end)
add_callback("FactionTurnStart", function(context)
    local name = nil
    if context and context.faction then
        local ok, faction = pcall(context.faction, context)
        if ok and faction then
            local ok2, n = pcall(faction.name, faction)
            if ok2 then name = n end
        end
    end
    log("event FactionTurnStart faction=" .. tostring(name))
end)
add_callback("TimeTrigger", function(context)
    if not context or context.string ~= HEARTBEAT_TRIGGER then return end
    heartbeat_count = heartbeat_count + 1
    local f = io.open(DIR .. "/heartbeat.txt", "wb")
    if f then
        f:write(stamp() .. tostring(heartbeat_count) .. "\n")
        f:close()
    end
    arm_heartbeat()
end)

return true
