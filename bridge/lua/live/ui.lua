-- UI helpers (hot-reloaded). The UI root and UIComponent constructor live in the EpisodicScripting
-- module (m_root, UIComponent). Read-only here except where a command explicitly clicks.

local M = {}

local function episodic()
    for _, key in ipairs({"lua_scripts.EpisodicScripting", "lua_scripts.episodicscripting"}) do
        local mod = package.loaded[key]
        if type(mod) == "table" then return mod end
    end
    return nil
end

function M.root()
    local mod = episodic()
    if not mod then return nil, nil end
    local ok, UIC = pcall(function() return mod.UIComponent end)
    local root = rawget(mod, "m_root")
    if not ok or not UIC or root == nil then return nil, nil end
    return root, UIC
end

function M.campaign_ui()
    local mod = episodic()
    if not mod then return nil end
    local ok, cui = pcall(function() return mod.CampaignUI end)
    if ok then return cui end
    return nil
end

-- Direct child of `parent` with the given id, or nil.
function M.child(parent, UIC, id)
    local ok, n = pcall(function() return parent:ChildCount() end)
    if not ok then return nil end
    for i = 0, n - 1 do
        local c = UIC(parent:Find(i))
        local ok2, cid = pcall(function() return c:Id() end)
        if ok2 and cid == id then return c end
    end
    return nil
end

-- region_key -> settlement_key, read from the campaign map labels
-- ("label_settlement:<region_key>:<settlement_key>"). Cached per game session.
local CACHE_KEY = "LLM_BRIDGE_SETTLEMENT_KEYS_V2"
function M.settlement_keys()
    local cached = rawget(_G, CACHE_KEY)
    if type(cached) == "table" and next(cached) ~= nil then return cached end
    -- Primary source: generated from the game's campaign_map_settlements table at install time.
    local DIR = (LLM_BRIDGE and LLM_BRIDGE.dir) or "llm_bridge"
    local ok_db, map = pcall(dofile, DIR .. "/lua/settlement_keys.lua")
    if not ok_db or type(map) ~= "table" then map = {} end
    -- Fallback / cross-check: visible map labels.
    local root, UIC = M.root()
    if not root then return map end
    local parent = M.child(root, UIC, "3d_ui_parent")
    if not parent then return map end
    local n = parent:ChildCount()
    for i = 0, n - 1 do
        local ok, id = pcall(function() return UIC(parent:Find(i)):Id() end)
        if ok and type(id) == "string" then
            local region, settlement = id:match("^label_settlement:([%w_]+):([%w_]+)$")
            if region then map[region] = settlement end
        end
    end
    _G[CACHE_KEY] = map
    return map
end

-- Resolve "a/b/c" (ids, searched recursively for each segment) from the root.
-- Visible matches win: popups hold hidden duplicate ids (e.g. several button sets).
local function is_visible(c)
    local ok, v = pcall(function() return c:Visible() end)
    return ok and v
end

local function find_desc(node, UIC, id, depth, visible_only)
    if depth > 12 then return nil end
    local ok, n = pcall(function() return node:ChildCount() end)
    if not ok then return nil end
    for i = 0, n - 1 do
        local c = UIC(node:Find(i))
        local ok2, cid = pcall(function() return c:Id() end)
        if ok2 and cid == id and (not visible_only or is_visible(c)) then return c end
    end
    for i = 0, n - 1 do
        local c = UIC(node:Find(i))
        if not visible_only or is_visible(c) then
            local found = find_desc(c, UIC, id, depth + 1, visible_only)
            if found then return found end
        end
    end
    return nil
end

function M.resolve(path)
    local root, UIC = M.root()
    if not root then return nil, "no UI root" end
    local node = root
    if path == nil or path == "" then return node, nil, UIC end
    for seg in string.gmatch(path, "[^/]+") do
        if not seg:match("^[%w_:%.%- ]+$") then return nil, "bad path segment " .. seg end
        local found = find_desc(node, UIC, seg, 0, true) or find_desc(node, UIC, seg, 0, false)
        if not found then return nil, "not found: " .. seg end
        node = found
    end
    return node, nil, UIC
end

local function describe(c)
    local function g(m) local ok, v = pcall(function() return c[m](c) end); if ok then return v end end
    return {
        id = g("Id"), visible = g("Visible"), state = g("CurrentState"), children = g("ChildCount"),
        text = g("GetStateText"), tooltip = g("GetTooltipText"), interactive = g("IsInteractive"),
    }
end

function M.dump(path, depth, max_children)
    local node, err, UIC = M.resolve(path)
    if not node then error(err) end
    local function walk(c, d)
        local rec = describe(c)
        if d < depth then
            local kids = {}
            local n = rec.children or 0
            for i = 0, math.min(n, max_children) - 1 do kids[#kids + 1] = walk(UIC(c:Find(i)), d + 1) end
            if #kids > 0 then rec.kids = kids end
        end
        return rec
    end
    return walk(node, 0)
end

-- Dev probe: call one whitelisted UIComponent method with up to 2 string/number args.
local CALLABLE = { ForceEvent = true, SimulateClick = true, SimulateKey = true, TriggerShortcut = true,
                   SetVisible = true, SetState = true }
function M.call(path, method, a1, a2)
    if not CALLABLE[method] then error("method not allowed: " .. tostring(method)) end
    local node, err = M.resolve(path)
    if not node then error(err) end
    local args = {}
    for _, v in ipairs({a1, a2}) do
        if v ~= nil then
            if v == "true" then v = true elseif v == "false" then v = false
            elseif tonumber(v) then v = tonumber(v) end
            args[#args + 1] = v
        end
    end
    local ok, res = pcall(function() return node[method](node, unpack(args)) end)
    if not ok then error(method .. " failed: " .. tostring(res)) end
    return res
end

function M.click(path)
    local node, err = M.resolve(path)
    if not node then error(err) end
    local ok, res = pcall(function() return node:SimulateClick() end)
    if not ok then error("SimulateClick failed: " .. tostring(res)) end
    return res
end

return M
