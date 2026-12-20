-- Hot-reloaded request handlers (re-read by the bridge core on every request).
-- Returns a table with dispatch(B, req_id, op, args) -> JSON string.
-- Ops: ping, api, state, events.

local DIR = (LLM_BRIDGE and LLM_BRIDGE.dir) or "llm_bridge"
local json = dofile(DIR .. "/lua/json.lua")
local reader = dofile(DIR .. "/lua/state_reader.lua")

local M = {}

local function parse_args(args)
    local out = {}
    for pair in string.gmatch(args or "", "[^;]+") do
        local k, v = pair:match("^%s*([^=]+)=(.*)$")
        if k then out[k] = v else out[pair] = true end
    end
    return out
end

local function respond(req_id, body)
    body.request_id = req_id
    if body.ok == nil then body.ok = true end
    return json.encode(body)
end

function M.dispatch(B, req_id, op, args)
    local opts = parse_args(args)
    local gi = B.game_interface
    if op == "ping" then
        return respond(req_id, { ticks = B.ticks, load_id = B.load_id, has_game_interface = gi ~= nil })
    end
    if op == "events" then
        local since = tonumber(opts.since) or 0
        local list = json.array({})
        for _, e in ipairs(B.event_log) do
            if e.seq > since then list[#list + 1] = e end
        end
        return respond(req_id, { event_seq = B.event_seq, events = list })
    end
    if not gi then
        return respond(req_id, { ok = false, error = "no game_interface yet (campaign not loaded)" })
    end
    if op == "api" then
        return respond(req_id, { api = reader.collect_api(gi) })
    end
    if op == "commands" then
        local commands = dofile(DIR .. "/lua/commands.lua")
        return respond(req_id, { commands = commands.list() })
    end
    if op == "cmd" then
        local commands = dofile(DIR .. "/lua/commands.lua")
        local name = opts.name
        opts.name = nil
        local ok, result = pcall(commands.run, gi, name, opts)
        if not ok then return respond(req_id, { ok = false, command = name, error = tostring(result) }) end
        return respond(req_id, { command = name, returned = json.array(result) })
    end
    if op == "ui_dump" then
        local ui = dofile(DIR .. "/lua/ui.lua")
        local tree = ui.dump(opts.path or "", tonumber(opts.depth) or 2, tonumber(opts.max) or 60)
        return respond(req_id, { tree = tree })
    end
    if op == "ui_click" then
        local ui = dofile(DIR .. "/lua/ui.lua")
        return respond(req_id, { clicked = opts.path, returned = tostring(ui.click(opts.path)) })
    end
    if op == "ui_call" then
        local ui = dofile(DIR .. "/lua/ui.lua")
        local res = ui.call(opts.path, opts.method, opts.a1, opts.a2)
        return respond(req_id, { path = opts.path, method = opts.method, returned = tostring(res) })
    end
    if op == "watch" then
        -- factions=key1,key2 : LLM-controlled AI factions to hold at their FactionTurnStart.
        local th = dofile(DIR .. "/lua/turn_hold.lua")
        B.turn_hold = th
        B.hold = B.hold or { factions = {}, log = {} }
        B.hold.factions = {}
        for key in string.gmatch(opts.factions or "", "[%w_]+") do B.hold.factions[key] = true end
        B.on_event = function(name, context, entry) B.turn_hold.on_event(B, name, context, entry) end
        if not B.extra_events_registered then
            -- the pack core only records a fixed event list; add the turn phases the hold needs
            local events = package.loaded["data.lua_scripts.events"] or package.loaded["lua_scripts.events"]
            for _, name in ipairs({"FactionBeginTurnPhaseNormal", "FactionAboutToEndTurn"}) do
                if type(events) == "table" and type(events[name]) == "table" then
                    events[name][#events[name] + 1] = function(context)
                        local ok = pcall(function()
                            B.event_seq = B.event_seq + 1
                            local entry = { seq = B.event_seq, name = name, time = os.time() }
                            B.event_log[#B.event_log + 1] = entry
                            if #B.event_log > 200 then table.remove(B.event_log, 1) end
                            if type(B.on_event) == "function" then B.on_event(name, context, entry) end
                        end)
                    end
                end
            end
            B.extra_events_registered = true
        end
        local list = json.array({})
        for k in pairs(B.hold.factions) do list[#list + 1] = k end
        return respond(req_id, { watching = list })
    end
    if op == "boot_attila" then
        -- Load the unmodified ATTILA state_reader/state_writer on ROME II through attila_compat.
        -- args: reader=<abs dir>;writer=<abs dir>;which=reader|writer|both
        if B.attila_booted and not opts.force then return respond(req_id, { ok = true, already = true }) end
        local compat = dofile(DIR .. "/lua/attila_compat.lua")
        compat.install(opts.reader, opts.writer)
        local loaded = json.array({})
        for _, which in ipairs({"reader", "writer"}) do
            if opts.which == nil or opts.which == "both" or opts.which == which then
                local ok, err = pcall(dofile, DIR .. "/lua/attila/state_" .. which .. ".lua")
                loaded[#loaded + 1] = which .. "=" .. (ok and "ok" or tostring(err))
                -- FirstTickAfterWorldCreated already fired: run the writer's first-tick init (arms its poll).
                if ok and which == "writer" and type(rawget(_G, "state_writer")) == "table" then
                    local ok2, err2 = pcall(_G.state_writer.on_first_tick)
                    if not ok2 then loaded[#loaded + 1] = "writer_first_tick=" .. tostring(err2) end
                end
            end
        end
        B.attila_booted = true
        B.attila_compat = compat
        local pf = compat.polyfill_result
        if type(pf) == "table" then pf = json.array(pf) end
        return respond(req_id, { loaded = loaded, polyfills = pf, listeners = json.array(compat.listener_names()) })
    end
    if op == "hold_status" then
        local h = B.hold or {}
        local log = json.array({})
        for i = math.max(1, #(h.log or {}) - 20), #(h.log or {}) do log[#log + 1] = h.log[i] end
        return respond(req_id, { active = h.active, last = h.last, log = log })
    end
    if op == "release" then
        if not B.turn_hold then return respond(req_id, { ok = false, error = "not watching" }) end
        local ok, key = B.turn_hold.release(B)
        return respond(req_id, { ok = ok, released = key })
    end
    if op == "state" then
        local state = reader.dump_state(gi, opts, B)
        return respond(req_id, state)
    end
    return respond(req_id, { ok = false, error = "unknown op " .. tostring(op) })
end

return M
