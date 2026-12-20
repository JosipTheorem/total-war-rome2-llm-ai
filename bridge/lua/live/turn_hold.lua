-- AI faction turn hold (hot-reloaded; installed into the core via B.on_event by the "watch" op).
-- Same pattern as the ATTILA watcher: at FactionTurnStart of an LLM-controlled AI faction, freeze its
-- army movement and block its end turn; the native CAI phase runs with movement frozen; the faction
-- then waits (held) until Python has run the LLM and executed its orders, and releases it.

local M = {}

local function invoke(obj, method, ...) return obj[method](obj, ...) end
local function try_m(obj, method, ...)
    if obj == nil then return nil end
    local ok, v = pcall(invoke, obj, method, ...)
    if ok then return v end
    return nil
end

local function faction_key_from(context)
    local f = try_m(context, "faction")
    return try_m(f, "name")
end

-- B.hold = { factions = {key = true}, active = {faction, turn_phase, since}, log = {...} }
function M.on_event(B, name, context, entry)
    local hold = B.hold
    if type(hold) ~= "table" or type(hold.factions) ~= "table" then return end
    local gi = B.game_interface
    if not gi then return end
    if name == "FactionTurnStart" then
        local key = faction_key_from(context)
        entry.faction = key
        if key and hold.factions[key] then
            pcall(gi.disable_movement_for_faction, gi, key)
            pcall(gi.disable_end_turn, gi, true)
            hold.active = { faction = key, phase = "FactionTurnStart", since = os.time(), released = false }
            hold.log[#hold.log + 1] = "hold " .. key .. " at FactionTurnStart"
        end
    elseif name == "FactionBeginTurnPhaseNormal" or name == "FactionAboutToEndTurn" or name == "FactionTurnEnd" then
        local key = faction_key_from(context)
        entry.faction = key
        if hold.active and hold.active.faction == key then
            hold.active.phase = name
            hold.log[#hold.log + 1] = key .. " " .. name
        end
    end
end

-- Python calls this after executing the LLM's orders.
function M.release(B)
    local hold = B.hold
    if type(hold) ~= "table" or not hold.active then return false, "nothing held" end
    local gi = B.game_interface
    local key = hold.active.faction
    pcall(gi.enable_movement_for_faction, gi, key)
    pcall(gi.disable_end_turn, gi, false)
    pcall(gi.end_turn, gi, true)
    hold.log[#hold.log + 1] = "release " .. key
    hold.active.released = true
    hold.last = hold.active
    hold.active = nil
    return true, key
end

return M
