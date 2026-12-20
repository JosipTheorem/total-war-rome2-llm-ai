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
    if op == "state" then
        local state = reader.dump_state(gi, opts, B)
        return respond(req_id, state)
    end
    return respond(req_id, { ok = false, error = "unknown op " .. tostring(op) })
end

return M
