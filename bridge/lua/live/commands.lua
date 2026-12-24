-- Whitelisted campaign commands (hot-reloaded). Model output is data: every argument is validated
-- here and turned into one game_interface call. Nothing from a request is ever executed as Lua.
--
-- Request: "<id>|cmd|name=<command>;key=value;..."
-- Character targets are addressed by cqi and must belong to the acting faction unless the
-- command says otherwise. Signatures come from CA's own scripts (research/rome2/extracted).

local M = {}
local DIR = (LLM_BRIDGE and LLM_BRIDGE.dir) or "llm_bridge"
local ui = dofile(DIR .. "/lua/ui.lua")

-- "settlement:<region_key>:<settlement_key>" - the address join_garrison/attack accept (verified live).
local function settlement_address(region)
    local key = ui.settlement_keys()[region]
    if not key then error("no settlement key known for region " .. region) end
    if key == "" then return "settlement:" .. region end
    return "settlement:" .. region .. ":" .. key
end

local function invoke(obj, method, ...) return obj[method](obj, ...) end
local function try_m(obj, method, ...)
    if obj == nil then return nil end
    local ok, v = pcall(invoke, obj, method, ...)
    if ok then return v end
    return nil
end

local function list_items(list)
    local out = {}
    local n = try_m(list, "num_items") or 0
    for i = 0, n - 1 do out[#out + 1] = try_m(list, "item_at", i) end
    return out
end

local function player_faction(model)
    for _, f in ipairs(list_items(try_m(try_m(model, "world"), "faction_list"))) do
        if try_m(f, "is_human") then return f end
    end
    return nil
end

local function find_character(model, cqi)
    for _, f in ipairs(list_items(try_m(try_m(model, "world"), "faction_list"))) do
        for _, ch in ipairs(list_items(try_m(f, "character_list"))) do
            if try_m(ch, "cqi") == cqi then return ch, f end
        end
    end
    return nil, nil
end

local function need_int(args, key)
    local v = tonumber(args[key])
    if v == nil or v ~= math.floor(v) then error("argument " .. key .. " must be an integer") end
    return v
end

local function need_number(args, key)
    local v = tonumber(args[key])
    if v == nil then error("argument " .. key .. " must be a number") end
    return v
end

local function need_key(args, key)
    local v = args[key]
    if type(v) ~= "string" or not v:match("^[%w_]+$") then error("argument " .. key .. " must be a key [A-Za-z0-9_]") end
    return v
end

local function need_bool(args, key, default)
    local v = args[key]
    if v == nil then return default end
    if v == "true" or v == "1" then return true end
    if v == "false" or v == "0" then return false end
    error("argument " .. key .. " must be true/false")
end

-- The acting faction: args.faction (an LLM-controlled AI faction, currently held) or the player.
local function acting_faction_key(model, args)
    if args.faction then
        local B = rawget(_G, "LLM_BRIDGE")
        local held = B and B.hold and B.hold.active and B.hold.active.faction
        if held ~= args.faction then error("faction " .. tostring(args.faction) .. " is not the held AI faction") end
        return args.faction
    end
    return try_m(player_faction(model), "name")
end

-- Character of the acting faction by cqi: returns lookup string, character, faction.
-- For a held AI faction (movement frozen by the hold) the character's movement is re-enabled first,
-- as in the ATTILA watcher.
local function own_character(model, args, key)
    local cqi = need_int(args, key or "cqi")
    local ch, f = find_character(model, cqi)
    if not ch then error("no character with cqi " .. cqi) end
    local acting = acting_faction_key(model, args)
    if try_m(f, "name") ~= acting then
        error("character " .. cqi .. " belongs to " .. tostring(try_m(f, "name")) .. ", not " .. tostring(acting))
    end
    if args.faction then
        local B = rawget(_G, "LLM_BRIDGE")
        local gi = B and B.game_interface
        if gi then pcall(gi.enable_movement_for_character, gi, "character_cqi:" .. cqi) end
    end
    return "character_cqi:" .. cqi, ch, f
end

local function any_character(model, args, key)
    local cqi = need_int(args, key)
    local ch = find_character(model, cqi)
    if not ch then error("no character with cqi " .. cqi) end
    return "character_cqi:" .. cqi, ch
end

local function existing_faction(model, args, key)
    local fkey = need_key(args, key)
    if try_m(try_m(model, "world"), "faction_exists", fkey) ~= true then error("unknown faction " .. fkey) end
    return fkey
end

-- Enum names as they appear in empire.retail.dll (2026-04-02 build).
local STANCES = {
    default = "MILITARY_FORCE_ACTIVE_STANCE_TYPE_DEFAULT",
    ambush = "MILITARY_FORCE_ACTIVE_STANCE_TYPE_AMBUSH",
    forced_march = "MILITARY_FORCE_ACTIVE_STANCE_TYPE_MARCH",
    double_time = "MILITARY_FORCE_ACTIVE_STANCE_TYPE_DOUBLE_TIME",
    raid = "MILITARY_FORCE_ACTIVE_STANCE_TYPE_LAND_RAID",
    sea_raid = "MILITARY_FORCE_ACTIVE_STANCE_TYPE_SEA_RAID",
    muster = "MILITARY_FORCE_ACTIVE_STANCE_TYPE_MUSTER",
    patrol = "MILITARY_FORCE_ACTIVE_STANCE_TYPE_PATROL",
    set_camp = "MILITARY_FORCE_ACTIVE_STANCE_TYPE_SET_CAMP",
    assemble_fleet = "MILITARY_FORCE_ACTIVE_STANCE_TYPE_ASSEMBLE_FLEET",
}

-- name -> { fn = function(gi, model, args) -> call results, desc = "..." }
local C = {}

C.move = { desc = "move own character/army: cqi, x, y (logical coords)", fn = function(gi, model, args)
    local who = own_character(model, args)
    return gi:move_to(who, need_number(args, "x"), need_number(args, "y"), true)
end }

C.attack = { desc = "own army attacks another character's force: cqi, target_cqi", fn = function(gi, model, args)
    local who = own_character(model, args)
    local target = any_character(model, args, "target_cqi")
    return gi:attack(who, target, need_bool(args, "lay_siege", true))
end }

C.stance = { desc = "set army stance: cqi, stance=" .. "default|ambush|forced_march|double_time|raid|sea_raid|muster|patrol|set_camp|assemble_fleet",
    fn = function(gi, model, args)
    local who = own_character(model, args)
    local stance = STANCES[args.stance or ""]
    if not stance then error("unknown stance " .. tostring(args.stance)) end
    return gi:force_character_force_into_stance(who, stance)
end }

C.join_garrison = { desc = "own army enters an own/allied settlement: cqi, region", fn = function(gi, model, args)
    local who = own_character(model, args)
    return gi:join_garrison(who, settlement_address(need_key(args, "region")))
end }

C.attack_settlement = { desc = "own army attacks/besieges a settlement: cqi, region", fn = function(gi, model, args)
    local who = own_character(model, args)
    return gi:attack(who, settlement_address(need_key(args, "region")), need_bool(args, "lay_siege", true))
end }

C.leave_garrison = { desc = "own army leaves its settlement: cqi, x, y", fn = function(gi, model, args)
    local who = own_character(model, args)
    return gi:leave_garrison(who, need_number(args, "x"), need_number(args, "y"))
end }

C.seek_exchange = { desc = "open unit exchange between two own forces: cqi, other_cqi", fn = function(gi, model, args)
    local a = own_character(model, args)
    local b = own_character(model, args, "other_cqi")
    return gi:seek_exchange(a, b, false, true)
end }

C.cancel_actions = { desc = "cancel pending orders: cqi", fn = function(gi, model, args)
    return gi:cancel_actions_for(own_character(model, args))
end }

-- Verified live 2026-12-20: set_tax_rate(faction, band) takes a band 0..4, readback tax_level
-- 70/90/110/130/150 and tax_category 0..4. Values above 4 clamp to band 4.
local TAX_LEVEL_TO_BAND = { [70] = 0, [90] = 1, [110] = 2, [130] = 3, [150] = 4 }
C.set_tax_rate = { desc = "set faction tax band: band=0..4 (levels 70/90/110/130/150) or level=70|90|110|130|150",
    fn = function(gi, model, args)
    local band
    if args.level then
        band = TAX_LEVEL_TO_BAND[need_int(args, "level")]
        if band == nil then error("level must be one of 70, 90, 110, 130, 150") end
    else
        band = need_int(args, "band")
    end
    if band < 0 or band > 4 then error("band must be 0..4") end
    return gi:set_tax_rate(acting_faction_key(model, args), band)
end }

C.declare_war = { desc = "player declares war: target", fn = function(gi, model, args)
    return gi:force_declare_war(acting_faction_key(model, args), existing_faction(model, args, "target"))
end }

C.make_peace = { desc = "forced peace (no AI consent): target", fn = function(gi, model, args)
    return gi:force_make_peace(acting_faction_key(model, args), existing_faction(model, args, "target"))
end }

C.make_trade_agreement = { desc = "forced trade agreement (no AI consent): target", fn = function(gi, model, args)
    return gi:force_make_trade_agreement(acting_faction_key(model, args), existing_faction(model, args, "target"))
end }

C.autosave = { desc = "write auto_save.save as soon as the campaign allows it", fn = function(gi, model, args)
    return gi:autosave_at_next_opportunity()
end }

C.end_turn = { desc = "end the player's turn", fn = function(gi, model, args)
    return gi:end_turn(true)
end }

function M.list()
    local out = {}
    for name, c in pairs(C) do out[name] = c.desc end
    return out
end

function M.run(gi, name, args)
    local c = C[name or ""]
    if not c then error("unknown command " .. tostring(name)) end
    local model = gi:model()
    local results = { pcall(c.fn, gi, model, args) }
    if not results[1] then error(results[2]) end
    local returned = {}
    for i = 2, #results do returned[#returned + 1] = tostring(results[i]) end
    return returned
end

return M
