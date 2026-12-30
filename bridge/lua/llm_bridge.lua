-- ROME II LLM bridge core (lives inside llm_bridge_rome2.pack).
-- Loaded from our overridden lua_scripts/all_scripted.lua.
--
-- Keep this file small and stable: changing it needs a game restart. All real work lives in
-- loose files under <game root>/llm_bridge/lua/ which are re-read (dofile) on every request,
-- so they can be updated while the game runs (python bridge/install.py --lua-only).
--
-- File IPC (relative to the game root):
--   llm_bridge/request.txt    "<id>|<op>|<args>" written by Python
--   llm_bridge/response.json  JSON written here, always contains "request_id"
--   llm_bridge/hello.txt      append-only lifecycle log
--   llm_bridge/heartbeat.txt  "<stamp> <tick count>" rewritten every tick
-- Every game call is wrapped in pcall; this file must never raise into the game.

local DIR = "llm_bridge"
local TICK_TRIGGER = "llm_bridge_tick"
local TICK_SECONDS = 0.5
local MAX_EVENT_LOG = 200
local LOAD_ID = tostring(os and os.time and os.time() or "?") .. "-" .. tostring(math.random(100000, 999999))

local function stamp()
    return (os and os.date and os.date("%Y-%m-%d %H:%M:%S") or "?") .. " [" .. LOAD_ID .. "] "
end

local function append_line(name, text)
    local f = io and io.open and io.open(DIR .. "/" .. name, "ab")
    if not f then return end
    f:write(text, "\n")
    f:close()
end

local function log(text) append_line("hello.txt", stamp() .. text) end

local function read_file(path)
    local f = io.open(path, "rb")
    if not f then return nil end
    local data = f:read("*a")
    f:close()
    return data
end

local function write_atomic(name, payload)
    local dst = DIR .. "/" .. name
    local tmp = dst .. ".tmp"
    local f = io.open(tmp, "wb")
    if not f then return false end
    f:write(payload)
    f:close()
    local ok = os.rename(tmp, dst)
    for _ = 1, 5 do
        if ok then break end
        pcall(os.remove, dst)
        ok = os.rename(tmp, dst)
    end
    if not ok then
        local df = io.open(dst, "wb")
        if df then df:write(payload); df:close(); pcall(os.remove, tmp); ok = true end
    end
    return ok
end

-- Shared state visible to the loose handler modules.
local B = {
    dir = DIR,
    load_id = LOAD_ID,
    game_interface = nil,
    event_log = {},
    event_seq = 0,
    ticks = 0,
    log = log,
    read_file = read_file,
    write_atomic = write_atomic,
}
_G.LLM_BRIDGE = B

local function find_events_table()
    for _, key in ipairs({"data.lua_scripts.events", "lua_scripts.events"}) do
        if type(package.loaded[key]) == "table" then return package.loaded[key], key end
    end
    local hook_env = rawget(_G, "LLM_BRIDGE_HOOK_ENV")
    if type(hook_env) == "table" and type(hook_env.events) == "table" then return hook_env.events, "hook_env" end
    return rawget(_G, "events"), "_G"
end

local function find_game_interface()
    for _, key in ipairs({"lua_scripts.EpisodicScripting", "lua_scripts.episodicscripting",
                          "data.lua_scripts.EpisodicScripting", "data.lua_scripts.episodicscripting"}) do
        local mod = package.loaded[key]
        if type(mod) == "table" and mod.game_interface then return mod.game_interface end
    end
    return nil
end

local EVENTS, EVENTS_SOURCE = find_events_table()
log("core loaded " .. tostring(_VERSION) .. " events=" .. type(EVENTS) .. " via " .. tostring(EVENTS_SOURCE)
    .. " CampaignUI=" .. type(rawget(_G, "CampaignUI")))

local function add_callback(event_name, fn)
    if type(EVENTS) ~= "table" or type(EVENTS[event_name]) ~= "table" then return false end
    EVENTS[event_name][#EVENTS[event_name] + 1] = function(context)
        local ok, err = pcall(fn, context)
        if not ok then log("callback " .. event_name .. " error: " .. tostring(err)) end
    end
    return true
end

-- Event ring buffer: just names + whatever cheap context strings exist. Handlers interpret it.
local function record_event(name, context)
    B.event_seq = B.event_seq + 1
    local entry = { seq = B.event_seq, name = name, time = os.time() }
    if context then
        local ok, s = pcall(function() return context.string end)
        if ok and type(s) == "string" then entry.string = s end
    end
    local events_log = B.event_log
    events_log[#events_log + 1] = entry
    if #events_log > MAX_EVENT_LOG then table.remove(events_log, 1) end
    local hook = B.on_event
    if type(hook) == "function" then pcall(hook, name, context, entry) end
end

local last_request_raw = nil

local function handle_request()
    local raw = read_file(DIR .. "/request.txt")
    if not raw or raw == "" or raw == last_request_raw then return end
    last_request_raw = raw
    local req_id, op, args = raw:match("^([^|\r\n]+)|([^|\r\n]*)|?([^\r\n]*)")
    if not req_id then return end
    local ok, handlers = pcall(dofile, DIR .. "/lua/handlers.lua")
    local payload
    if not ok or type(handlers) ~= "table" then
        payload = '{"request_id":"' .. req_id .. '","ok":false,"error":"handlers.lua load failed: '
            .. tostring(handlers):gsub('[%c"\\]', " ") .. '"}'
    else
        local ok2, result = pcall(handlers.dispatch, B, req_id, op, args or "")
        if ok2 and type(result) == "string" then
            payload = result
        else
            payload = '{"request_id":"' .. req_id .. '","ok":false,"error":"'
                .. tostring(result):gsub('[%c"\\]', " ") .. '"}'
        end
    end
    write_atomic("response.json", payload)
end

-- ROME II keeps duplicate pending triggers with the same name; arm only when none is pending.
local tick_pending = false
local function arm_tick()
    if tick_pending then return end
    local gi = B.game_interface or find_game_interface()
    if gi and pcall(gi.add_time_trigger, gi, TICK_TRIGGER, TICK_SECONDS) then tick_pending = true end
end

-- Boot the ATTILA state_reader/state_writer through attila_compat once per session, using the
-- absolute IPC folders written by bridge/install.py into llm_bridge/config.lua.
local function autoboot_attila()
    local ok_cfg, cfg = pcall(dofile, DIR .. "/config.lua")
    if not ok_cfg or type(cfg) ~= "table" or not cfg.autoboot_attila then
        log("autoboot skipped: " .. tostring(ok_cfg and "disabled" or cfg))
        return
    end
    B.native_recruitment_only = cfg.native_recruitment_only == true
    local ok, handlers = pcall(dofile, DIR .. "/lua/handlers.lua")
    if not ok then log("autoboot: handlers load failed " .. tostring(handlers)) return end
    local args = "reader=" .. cfg.state_reader_dir .. ";writer=" .. cfg.state_writer_dir .. ";which=" .. (cfg.which or "both")
    local ok2, res = pcall(handlers.dispatch, B, "autoboot", "boot_attila", args)
    log("autoboot attila: " .. tostring(ok2) .. " " .. tostring(res):sub(1, 300))
end

-- Register before FirstTick so loading an existing save restores all saved values.
local campaign_id_key = "llm_ai_campaign_id"
local locks_key = "llm_locked_factions"
local saved_blob_key = "llm_rome2_saved_v1"
B.saved = {}
local function pct_encode(s)
    return (tostring(s):gsub("([^%w%-_%.~])", function(c) return string.format("%%%02X", string.byte(c)) end))
end
local function pct_decode(s)
    return (s:gsub("%%(%x%x)", function(h) return string.char(tonumber(h, 16)) end))
end
local function encode_saved(tbl)
    local parts = {}
    for k, v in pairs(tbl) do
        if type(k) == "string" then
            local vt = type(v)
            if vt == "string" then
                parts[#parts + 1] = pct_encode(k) .. "=s:" .. pct_encode(v)
            elseif vt == "number" then
                parts[#parts + 1] = pct_encode(k) .. "=n:" .. tostring(v)
            elseif vt == "boolean" then
                parts[#parts + 1] = pct_encode(k) .. "=b:" .. (v and "1" or "0")
            end
        end
    end
    return table.concat(parts, "\n")
end
local function decode_saved(raw)
    local out = {}
    for line in tostring(raw):gmatch("[^\r\n]+") do
        local ek, tag, ev = line:match("^([^=]+)=([snb]):(.*)$")
        if ek and tag then
            local k = pct_decode(ek)
            if tag == "s" then out[k] = pct_decode(ev)
            elseif tag == "n" then out[k] = tonumber(ev)
            elseif tag == "b" then out[k] = (ev == "1")
            end
        end
    end
    return out
end
add_callback("LoadingGame", function(context)
    local gi = find_game_interface()
    B.order_data = gi:load_named_value("llm_rome2_orders_v1", "", context)
    B.saved = {}
    local raw_blob = gi:load_named_value(saved_blob_key, "", context)
    if type(raw_blob) == "string" and raw_blob ~= "" then
        local ok, decoded = pcall(decode_saved, raw_blob)
        if ok and type(decoded) == "table" then
            for k, v in pairs(decoded) do B.saved[k] = v end
        end
    end
    if B.saved[campaign_id_key] == nil then
        local id = gi:load_named_value(campaign_id_key, "", context)
        B.saved[campaign_id_key] = type(id) == "string" and id ~= "" and id or nil
    end
    if B.saved[locks_key] == nil then
        local locks = gi:load_named_value(locks_key, "", context)
        B.saved[locks_key] = type(locks) == "string" and locks ~= "" and locks or nil
    end
    log("campaign slot loaded=" .. tostring(B.saved[campaign_id_key] ~= nil))
end)
add_callback("SavingGame", function(context)
    local gi = B.game_interface or find_game_interface()
    local native = rawget(_G, "STATE_WRITER_NATIVE_MOCK")
    if native and native.save_orders then
        gi:save_named_value("llm_rome2_orders_v1", native.save_orders(), context)
    end
    if next(B.saved) ~= nil then
        local ok, encoded = pcall(encode_saved, B.saved)
        if ok and type(encoded) == "string" and encoded ~= "" then
            gi:save_named_value(saved_blob_key, encoded, context)
        end
    end
    if type(B.saved[locks_key]) == "string" then
        gi:save_named_value(locks_key, B.saved[locks_key], context)
    end
    local id = B.saved[campaign_id_key]
    if type(id) == "string" and id ~= "" then
        gi:save_named_value(campaign_id_key, id, context)
        log("campaign slot saved")
    end
end)

add_callback("NewSession", function(context) record_event("NewSession", context) end)
add_callback("UICreated", function(context)
    record_event("UICreated", context)
    log("event UICreated string=" .. tostring(context and context.string))
end)
add_callback("FirstTickAfterWorldCreated", function(context)
    record_event("FirstTickAfterWorldCreated", context)
    B.game_interface = find_game_interface()
    log("event FirstTickAfterWorldCreated game_interface=" .. type(B.game_interface))
    arm_tick()
    autoboot_attila()
end)
add_callback("TimeTrigger", function(context)
    if not context or context.string ~= TICK_TRIGGER then
        record_event("TimeTrigger", context)
        return
    end
    tick_pending = false
    B.ticks = B.ticks + 1
    local ok, err = pcall(handle_request)
    if not ok then log("tick error: " .. tostring(err)) end
    if B.ticks % 10 == 0 then write_atomic("heartbeat.txt", stamp() .. tostring(B.ticks) .. "\n") end
    arm_tick()
end)

-- Say which side started a war or a peace. Snapshots only show that both are at war.
for _, name in ipairs({"FactionLeaderDeclaresWar", "FactionLeaderSignsPeaceTreaty"}) do
    add_callback(name, function(context)
        log(name .. " " .. tostring(context:character():faction():name()))
    end)
end

-- Plain recording for the turn-flow events the AI layer needs.
for _, name in ipairs({"FactionTurnStart", "FactionTurnEnd", "WorldCreated",
                       "PanelOpenedCampaign", "PanelClosedCampaign", "CharacterCompletedBattle",
                       "BattleCompleted", "PendingBattle", "SavingGame", "LoadingGame",
                       "ComponentLClickUp", "ShortcutTriggered"}) do
    add_callback(name, function(context) record_event(name, context) end)
end

return true
