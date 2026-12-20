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

return M
