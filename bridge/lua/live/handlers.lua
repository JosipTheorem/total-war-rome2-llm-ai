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
        -- ATTILA's writer uses this table instead of loading state_writer.dll
        _G.STATE_WRITER_NATIVE_MOCK = dofile(DIR .. "/lua/rome2_native.lua")
        local loaded = json.array({})
        -- A previous writer instance keeps its hooks in the events tables (it attaches function values),
        -- and two writers polling command.json look like a Lua VM reset to watch_turns. Remove them.
        local old = rawget(_G, "state_writer")
        if type(old) == "table" and (opts.which == nil or opts.which == "both" or opts.which == "writer") then
            local evs = rawget(_G, "events")
            local removed = 0
            if type(evs) == "table" then
                local old_fns = {}
                for k, v in pairs(old) do if type(v) == "function" and k:find("^on_") then old_fns[v] = true end end
                for _, list in pairs(evs) do
                    if type(list) == "table" then
                        for i = #list, 1, -1 do
                            if old_fns[list[i]] then table.remove(list, i); removed = removed + 1 end
                        end
                    end
                end
            end
            loaded[#loaded + 1] = "removed_old_writer_hooks=" .. removed
            _G.state_writer = nil
        end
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
    if op == "peace_offers" then
        local model = gi:model()
        local player_turn = model:is_player_turn()
        local offers = json.array()
        -- The engine applies peace on a later tick, so the caller asks again.
        local accepted = opts.verify and (B.peace_accepted or {})[opts.verify]
        if opts.verify then
            local a = accepted and model:world():faction_by_key(accepted.source)
            local b = accepted and model:world():faction_by_key(accepted.target)
            return respond(req_id, { confirmed = accepted ~= nil and not a:at_war_with(b) and not b:at_war_with(a) })
        end
        for id, offer in pairs(B.peace_offers or {}) do
            local a = model:world():faction_by_key(offer.source)
            local b = model:world():faction_by_key(offer.target)
            if model:turn_number() > offer.turn + 1 or a:is_human() or not b:is_human() or not a:at_war_with(b) then
                B.peace_offers[id] = nil
            elseif player_turn then
                if opts.id == id and (opts.decision == "accept" or opts.decision == "decline") then
                    B.peace_offers[id] = nil
                    if opts.decision == "accept" then
                        B.peace_accepted = B.peace_accepted or {}
                        B.peace_accepted[id] = offer
                        gi:force_make_peace(offer.source, offer.target)
                    end
                    return respond(req_id, { decision = opts.decision, id = id })
                end
                offers[#offers + 1] = offer
            end
        end
        if opts.id then return respond(req_id, { ok = false, error = "offer unavailable" }) end
        return respond(req_id, { offers = offers })
    end
    if op == "turn_status" then
        local model = gi:model()
        return respond(req_id, { turn = model:turn_number(), is_player_turn = model:is_player_turn() })
    end
    if op == "reload_native" then
        -- The writer caches this table. Replace methods without reinstalling its event callbacks.
        local current = rawget(_G, "STATE_WRITER_NATIVE_MOCK")
        if type(current) ~= "table" then return respond(req_id, { ok = false, error = "writer not loaded" }) end
        -- The next DLL will not touch a call site that this one still holds.
        if current.disable_diplomacy_hook then pcall(current.disable_diplomacy_hook) end
        local updated = dofile(DIR .. "/lua/rome2_native.lua")
        for key, value in pairs(updated) do current[key] = value end
        return respond(req_id, { reloaded = true })
    end
    if op == "diplomacy_lock" then
        -- args: from=<faction>;to=<faction>. Read only.
        local world = B.game_interface:model():world()
        local a, b = world:faction_by_key(opts.from), world:faction_by_key(opts.to)
        local lock = _G.STATE_WRITER_NATIVE_MOCK.diplomacy_lock(a, b)
        return respond(req_id, { ok = lock ~= nil, terms = lock })
    end
    if op == "debug_hooks" then
        local evs = rawget(_G, "events")
        local pkg = package.loaded["data.lua_scripts.events"]
        local out = { same_table = evs == pkg, writer_loaded = type(rawget(_G, "state_writer")) == "table" }
        for _, name in ipairs({"TimeTrigger", "FactionTurnStart", "FactionAboutToEndTurn"}) do
            out[name] = type(pkg) == "table" and type(pkg[name]) == "table" and #pkg[name] or -1
        end
        local sw = rawget(_G, "state_writer")
        if type(sw) == "table" and type(pkg) == "table" then
            local n = 0
            for _, fn in ipairs(pkg.TimeTrigger or {}) do if fn == sw.on_time_trigger then n = n + 1 end end
            out.current_writer_tt_hooks = n
            out.pending_count = #(sw.pending or {})
            out.session = tostring(sw.session_id)
            local native = rawget(_G, "STATE_WRITER_NATIVE_MOCK")
            local ok, count = pcall(function() return native.declined_outgoing() end)
            if ok then out.declined_outgoing = count end
            ok, count = pcall(function() return native.merges_refused() end)
            if ok then out.merges_refused = count end
        end
        return respond(req_id, out)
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
