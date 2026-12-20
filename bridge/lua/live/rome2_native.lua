-- ROME II stand-in for ATTILA's native state_writer.dll, loaded through the writer's
-- _G.STATE_WRITER_NATIVE_MOCK hook. Same call shapes as the DLL: fn(model, objects...) -> ok, message.
-- Implemented with ROME II Lua where possible; everything else returns ok=false with a clear reason so
-- the planner sees the failure instead of a fake success.

local M = {}
local UNSUPPORTED = "not supported on ROME II yet (no Lua API; native port pending)"

local function gi() return LLM_BRIDGE and LLM_BRIDGE.game_interface end

function M.version()
    return true, { status = "ok", game = "rome2", backend = "lua-stand-in",
                   build = "empire.retail.dll 2026-04-02", note = "native features partially emulated" }
end

function M.write_file_atomic(path, data)
    local f = io.open(path .. ".tmp", "wb")
    if not f then return false end
    f:write(data); f:close()
    if not os.rename(path .. ".tmp", path) then
        pcall(os.remove, path)
        return os.rename(path .. ".tmp", path) and true or false
    end
    return true
end

-- query_treaty(faction_a, faction_b) -> true, "treaty1,treaty2" (from ROME II faction:treaty_details()).
function M.query_treaty(fa, fb)
    local ok, details = pcall(function() return fa:treaty_details() end)
    if not ok or type(details) ~= "table" then return false, "treaty_details unavailable" end
    local okn, key = pcall(function() return fb:name() end)
    local list = okn and details[key] or nil
    local out = {}
    if type(list) == "table" then
        for _, t in ipairs(list) do if type(t) == "string" then out[#out + 1] = t end end
    end
    return true, table.concat(out, ",")
end

-- No native negotiation hook on ROME II: AI->LLM offers are not captured yet.
function M.pop_incoming_offers() return true, "[]" end
function M.enable_diplomacy_hook() return true, "rome2: no native diplomacy hook (offers not intercepted)" end
function M.disable_diplomacy_hook() return true, "rome2: no native diplomacy hook" end

-- recruit_unit(model, character, unit_key): ROME II game_interface:grant_unit adds the unit to the
-- character's force immediately. Verified status: see docs/agents/rome2/capability_matrix.md.
function M.recruit_unit(model, ch, unit_key)
    local g = gi()
    if not g then return false, "no game_interface" end
    local okc, cqi = pcall(function() return ch:cqi() end)
    if not okc then return false, "character cqi unavailable" end
    local lookup = "character_cqi:" .. tostring(cqi)
    local ok, err = pcall(g.grant_unit, g, lookup, unit_key)
    if not ok then return false, "grant_unit failed: " .. tostring(err) end
    return true, "grant_unit " .. tostring(unit_key) .. " -> " .. lookup .. " (instant, ROME II emulation)"
end

for _, name in ipairs({
    "construct_building", "repair_building", "propose_deal", "raise_army", "merge_units", "transfer_units",
    "disband_unit", "appoint_general", "build_siege_equipment", "initiate_siege_assault", "maintain_siege",
    "attack_garrison", "probe_slot", "probe_siege", "probe_terrain_map", "probe_negotiation",
    "probe_force_management", "probe_faction_finance", "probe_character_recruit", "save_experiment_checkpoint",
}) do
    M[name] = function() return false, name .. ": " .. UNSUPPORTED end
end

return M
