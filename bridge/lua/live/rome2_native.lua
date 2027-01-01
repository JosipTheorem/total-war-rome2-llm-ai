-- ROME II adapter for ATTILA's native state_writer.dll, loaded through the writer's
-- _G.STATE_WRITER_NATIVE_MOCK hook. Same call shapes as the DLL: fn(model, objects...) -> ok, message.
-- Implemented with ROME II Lua where possible; everything else returns ok=false with a clear reason so
-- the planner sees the failure instead of a fake success.

local M = {}
local dir = LLM_BRIDGE.dir .. "/lua/"
local json = dofile(dir .. "json.lua")
local loaded, dll = pcall(dofile, dir .. "native_path.lua")
local health, project, army, siege, attack, recruit, events, negotiate, route, access, cancel, stance, raise, finance, points, relation, terrain, project_info, version_check
if loaded and type(dll) == "string" and dll:match("^rome2_%x+%.dll$") and package and package.loadlib then
    version_check = package.loadlib(LLM_BRIDGE.dir .. "/" .. dll, "version_check")
    route = package.loadlib(LLM_BRIDGE.dir .. "/" .. dll, "trade_route")
    access = package.loadlib(LLM_BRIDGE.dir .. "/" .. dll, "access_turns")
    cancel = package.loadlib(LLM_BRIDGE.dir .. "/" .. dll, "cancel_treaty")
    relation = package.loadlib(LLM_BRIDGE.dir .. "/" .. dll, "relation")
    terrain = package.loadlib(LLM_BRIDGE.dir .. "/" .. dll, "terrain_map")
    points = package.loadlib(LLM_BRIDGE.dir .. "/" .. dll, "action_points")
    finance = package.loadlib(LLM_BRIDGE.dir .. "/" .. dll, "faction_finance")
    raise = package.loadlib(LLM_BRIDGE.dir .. "/" .. dll, "raise_army")
    stance = package.loadlib(LLM_BRIDGE.dir .. "/" .. dll, "set_stance")
    events = package.loadlib(LLM_BRIDGE.dir .. "/" .. dll, "diplomacy_events")
    negotiate = package.loadlib(LLM_BRIDGE.dir .. "/" .. dll, "negotiate")
    M.army_stance = package.loadlib(LLM_BRIDGE.dir .. "/" .. dll, "army_stance")
    M.commanders = package.loadlib(LLM_BRIDGE.dir .. "/" .. dll, "commanders")
    recruit = package.loadlib(LLM_BRIDGE.dir .. "/" .. dll, "recruit_unit")
    M.mercenaries = package.loadlib(LLM_BRIDGE.dir .. "/" .. dll, "mercenaries")
    M.enter_port = package.loadlib(LLM_BRIDGE.dir .. "/" .. dll, "enter_port")
    attack = package.loadlib(LLM_BRIDGE.dir .. "/" .. dll, "attack_garrison")
    siege = package.loadlib(LLM_BRIDGE.dir .. "/" .. dll, "siege_order")
    army = package.loadlib(LLM_BRIDGE.dir .. "/" .. dll, "army_order")
    project = package.loadlib(LLM_BRIDGE.dir .. "/" .. dll, "slot_project")
    health = package.loadlib(LLM_BRIDGE.dir .. "/" .. dll, "building_health")
    project_info = package.loadlib(LLM_BRIDGE.dir .. "/" .. dll, "project_info")
end

local function building_health(building)
    if health then return health(building) end
end
M.building_health = building_health
local db = dofile(dir .. "recruitment.lua")
_G.twase = _G.twase or {}
local names_ok, names = pcall(dofile, dir .. "names.lua")
if not names_ok or type(names) ~= "table" then names = {} end
_G.twase.localise = function(key) return names[key] end
_G.twase.region_wealth = function(region)
    return region:region_wealth()
end
_G.twase.unit = function(key)
    local u = db.units[key]
    if u then return { recruitment_cost = u.recruitment_cost, upkeep_cost = u.upkeep_cost, create_time = u.create_time } end
    local ship = db.ships and db.ships[key]
    if ship then return { recruitment_cost = ship[1], upkeep_cost = ship[2], create_time = ship[3], crew_value = ship[4] } end
end
-- ROME II's buildings have no upkeep in gold.
_G.twase.building_level = function(key)
    local row = db.levels and db.levels[key]
    if row then
        return { chain = row[1], level = row[2], create_cost = row[3], create_time = row[4], upkeep_cost = 0,
                 walls = row[5] == true }
    end
end
_G.twase.building_food = function(key) return key and db.food and db.food[key] or 0 end
_G.twase.faction_attitude = function(f, other)
    local tick = LLM_BRIDGE.ticks
    if LLM_BRIDGE.attitude_tick ~= tick then
        LLM_BRIDGE.attitude_tick, LLM_BRIDGE.attitudes = tick, {}
    end
    local cache, key = LLM_BRIDGE.attitudes, f:name()
    cache[key] = cache[key] or f:faction_attitudes()
    return cache[key][other:name()]
end
local UNSUPPORTED = "not supported on ROME II yet (no Lua API; native port pending)"

local function gi() return LLM_BRIDGE and LLM_BRIDGE.game_interface end

-- Ground types and land bridges. The caller joins them with the pack's routing grid.
function M.probe_terrain_map(model, path)
    if not terrain then return false, "native terrain reader unavailable" end
    local w, h, bridges = terrain(model, path)
    if not w then return false, "campaign map layout not recognised" end
    return true, json.encode({ width = w, height = h, landbridges = bridges, bin_path = path })
end

function M.version()
    if version_check then
        if not version_check() then
            return false, { status = "empire.retail.dll SHA-256 mismatch", game = "rome2", engine_sha256_ok = false }
        end
        return true, { status = "ok", game = "rome2", backend = "rome2-x86", engine_sha256_ok = true,
                       build = "empire.retail.dll 2026-04-02", note = "native features active" }
    end
    return true, { status = "ok", game = "rome2", backend = health and "rome2-x86" or "lua-stand-in",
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

local function contains_key(list,key)
    for _,v in ipairs(list) do if v==key then return true end end
    return false
end

-- query_treaty(faction_a, faction_b) -> true, "treaty1,treaty2" (from ROME II faction:treaty_details()).
function M.query_treaty(fa, fb)
    local ok, details = pcall(function() return fa:treaty_details() end)
    if not ok or type(details) ~= "table" then return false, "treaty_details unavailable" end
    if not fb then
        local fields = {
            current_treaty_non_aggression_pact = "non_aggression_pacts_with",
            current_treaty_military_alliance = "military_allies_with",
            current_treaty_defensive_alliance = "defensive_allies_with",
            current_treaty_military_access = "military_access_with",
        }
        local result = {}
        for _, name in pairs(fields) do result[name] = json.array() end
        for other, entries in pairs(details) do
            if type(entries) == "table" then
                for _, t in ipairs(entries) do
                    local name = fields[t]
                    if name then table.insert(result[name], other) end
                end
            end
        end
        local partners = json.array()
        local contacts = fa:faction_attitudes()
        local factions = gi():model():world():faction_list()
        for i=0,factions:num_items()-1 do
            local other = factions:item_at(i)
            local key = other:name()
            if key~=fa:name() and contacts[key] then
                if route and not fa:trade_route_limit_reached() and not other:trade_route_limit_reached()
                    and not fa:at_war_with(other) and not fa:is_trading_with(other)
                    and route(fa,other)==1 then partners[#partners+1]=key end
                if access then
                    local ab,ba=access(fa,other)
                    if ab and ab~=0 and ba and ba~=0 then
                        local list=result.military_access_with
                        if not contains_key(list,key) then list[#list+1]=key end
                    end
                end
            end
        end
        table.sort(partners)
        result.can_trade = partners
        result.can_take_subjects = false
        result.vassals, result.vassal_of = json.array(), json.array()
        for i=0,relation and factions:num_items()-1 or -1 do
            local other = factions:item_at(i)
            if other:name()~=fa:name() then
                if i<2 and relation(fa,other,"subjects")~=0 then result.can_take_subjects = true end
                if relation(other,fa,"overlord")==1 then table.insert(result.vassals, other:name()) end
                if relation(fa,other,"overlord")==1 then table.insert(result.vassal_of, other:name()) end
            end
        end
        return true, json.encode(result)
    end
    local okn, key = pcall(function() return fb:name() end)
    local list = okn and details[key] or nil
    local out = {}
    if type(list) == "table" then
        for _, t in ipairs(list) do if type(t) == "string" then out[#out + 1] = t end end
    end
    if access and okn and key~=fa:name() then
        local ab,ba=access(fa,fb)
        if ab and ab~=0 and ba and ba~=0 and not contains_key(out,"current_treaty_military_access") then
            out[#out+1]="current_treaty_military_access"
        end
    end
    return true, table.concat(out, ",")
end

function M.probe_negotiation(model,a,b)
    if not route or a:is_human() or b:is_human() or a:name()==b:name() then
        return false,"requires distinct AI factions"
    end
    local linked=route(a,b)
    if not linked then return false,"native route check unavailable" end
    local possible=linked==1 and not a:trade_route_limit_reached() and not b:trade_route_limit_reached()
        and not a:at_war_with(b) and not a:is_trading_with(b)
    return true,json.encode({can_trade=possible,route=linked==1,at_war=a:at_war_with(b)})
end

local diplomatic_terms = {
    [0]="trade_agreement", [1]="military_access", [3]="military_alliance", [6]="payments", [7]="payments",
    [8]="make_tributary", [20]="make_tributary",
    [9]="peace", [10]="war", [11]="join_war", [16]="non_aggression_pact", [17]="military_access", [19]="defensive_alliance",
}
local watched = {}
function M.enable_diplomacy_hook(keys)
    if not events then return false,"campaign events unavailable" end
    watched = {}
    for key in keys:gmatch("[^,]+") do watched[key]=true end
    local model = gi():model()
    local ok = events(model,"start")=="ok"
    if ok then
        local list=model:world():faction_list()
        local remaining={}
        for key in pairs(watched) do remaining[key]=true end
        for i=0,list:num_items()-1 do
            local f=list:item_at(i)
            if f:is_human() then
                -- The court answers the player's own proposals at once.
                events(model,"player",f,f:name())
            elseif not watched[f:name()] then
                -- Its free routine offers are answered by the rules the court's model set.
                events(model,"stock",f,f:name())
            elseif events(model,"watch",f,f:name())=="ok" then
                remaining[f:name()]=nil
            end
        end
        if next(remaining) then
            M.disable_diplomacy_hook()
            return false,"could not register all rival courts"
        end
    end
    return ok, ok and "deferring AI offers to watched courts" or "listener unavailable"
end
function M.disable_diplomacy_hook()
    watched = {}
    return events and events(gi():model(),"stop")=="ok" or false, "stop negotiation listener"
end
-- Offers the stock AI tried to send for a watched rival since the DLL loaded.
function M.declined_outgoing()
    return events and tonumber(events(gi():model(), "declined"))
end
-- Weak units of watched rivals that the stock AI would have combined, counted since the DLL loaded.
function M.merges_refused()
    return events and tonumber(events(gi():model(), "kept_apart"))
end
function M.pop_incoming_offers()
    if not events or not next(watched) then return true,"[]" end
    local model = gi():model()
    local data = events(model,"pop")
    if not data or data=="" then return true,"[]" end
    local list, names, result = model:world():faction_list(), {}, json.array()
    for i=0,list:num_items()-1 do
        local f = list:item_at(i)
        local id = events(model,"id",f)
        if id then names[id]=f:name() end
    end
    for a,b,mask,payment,verdict in data:gmatch("(%x+):(%x+):(%d+):(%-?%d+):(%d+),") do
        if names[a] and watched[names[b]] then
            local terms = {}
            for i=0,31 do
                if math.floor(tonumber(mask)/2^i)%2==1 then
                    terms[#terms+1]=diplomatic_terms[i] or ("term_"..i)
                end
            end
            local gold=tonumber(payment)
            result[#result+1]={proposer=names[a],recipient=names[b],actions=table.concat(terms,","),
                offer_gold=math.max(-gold,0),demand_gold=math.max(gold,0),
                native_outcome=verdict=="1" and "accepted" or verdict=="2" and "declined" or verdict=="3" and "deferred" or "closed"}
        end
    end
    return true,json.encode(result)
end

-- Open the game's own window. If another one is open, the companion presents the
-- offer on the next player turn. No treaty is changed until the player accepts.
function cm:faction_offers_peace_to_other_faction(source, target)
    local bridge = LLM_BRIDGE
    local model = gi():model()
    local a, b = model:world():faction_by_key(source), model:world():faction_by_key(target)
    if a:is_human() or not b:is_human() or not a:at_war_with(b) then error("invalid peace offer") end
    if M.propose_deal(model, a, b, "peace", 0, 0) then return "opened the player's window" end
    bridge.peace_offers = bridge.peace_offers or {}
    bridge.peace_seq = (bridge.peace_seq or 0) + 1
    local id = bridge.load_id .. "-" .. source .. "-" .. model:turn_number() .. "-" .. bridge.peace_seq
    bridge.peace_offers[id] = { id = id, source = source, target = target, turn = model:turn_number() }
    return "pending player consent: " .. id
end

local function contains(list, value)
    for _, v in ipairs(list) do if value == v then return true end end
    return false
end

-- Stock local land pool, limited to buildings in the army's own region.
local function local_units(f, r)
    local key = f:name()
    -- Stock grants and create_force cannot enforce a mod's manpower rules.
    if LLM_BRIDGE.native_recruitment_only then return {} end
    local group = db.groups[key]
    local result, seen = {}, {}
    if not group or f:is_human() or r:owning_faction():name() ~= key
        or r:garrison_residence():is_under_siege() then return result end
    local slots = r:slot_list()
    for i = 0, slots:num_items() - 1 do
        local slot = slots:item_at(i)
        if slot:has_building() then
            for _, k in ipairs(db.buildings[slot:building():name()] or {}) do
                local u = db.units[k]
                if not seen[k] and contains(u.groups, group) and not contains(u.denied, key)
                    and (#u.allowed == 0 or contains(u.allowed, key)) then
                    seen[k] = true
                    result[#result + 1] = { key = k, cost = u.recruitment_cost, flags = 0, instant = true }
                end
            end
        end
    end
    return result
end

-- A fleet in port has no region of its own, only the one of its berth.
local function local_region(ch)
    if ch:has_region() then return ch:region() end
    local force = ch:military_force()
    if ch:in_port() and force:has_garrison_residence() then return force:garrison_residence():region() end
end

-- Units this army or fleet can take now, with the free places in the province's queue this turn.
-- Mercenaries and levies join at once, so they need neither muster nor a place in the queue.
-- `blocked`, if given, receives the units that are there but cannot be taken now.
local function pool(ch, blocked)
    blocked = blocked or {}
    if ch:faction():is_human() or not ch:has_military_force()
        or ch:character_type("colonel") or ch:is_besieging()
        or ch:military_force():unit_list():num_items() >= 20 then return {} end
    local r, land = local_region(ch), ch:military_force():is_army()
    if not r then return {} end
    local options, left = {}, nil
    local home = r:owning_faction():name() == ch:faction():name()
    if recruit and home and (land or ch:in_port()) then
        local data, queued, slots = recruit(ch, r, land and "land" or "naval")
        if data then
            left = math.max(0, slots - queued)
            for key, cost, flags in data:gmatch("([^:,]+):(%d+):(%d+),") do
                -- The writer enters muster immediately before submission.
                if left > 0 and (flags == "0" or flags == "16384") then
                    options[#options+1] = {key=key, cost=tonumber(cost), flags=0, instant=false, native=true, slots=left}
                else
                    blocked[key] = {cost=tonumber(cost), flags=flags, queue_full=left == 0}
                end
            end
        end
    end
    if not left and home and land and ch:in_settlement() then options = local_units(ch:faction(), r) end
    local offers = M.mercenaries and M.mercenaries(ch, r) or ""
    local seen = {}
    for _, option in ipairs(options) do seen[option.key] = true end
    for key, stock, cost, flags in offers:gmatch("%d+:%d+:([^:,]+):(%d+):(%d+):(%d+),") do
        if flags == "0" and not seen[key] then
            seen[key] = true
            options[#options+1] = {key=key, cost=tonumber(cost), flags=0, instant=true, mercenary=true, stock=tonumber(stock)}
        elseif not seen[key] then
            blocked[key] = blocked[key] or {cost=tonumber(cost), flags=flags, sold_out=stock == "0"}
        end
    end
    return options
end

-- Negative treasury_mod is ignored. The pack supplies a non-random incident per
-- unit price. Verify the immediate treasury delta and reserve any unpaid balance
-- locally if a campaign is still running the old pack. Never retry a charge.
local b = LLM_BRIDGE
b.recruit_debits = b.recruit_debits or {}
local function debit(f, amount)
    if f:is_human() then return 0 end
    local key, before = f:name(), f:treasury()
    local ok = pcall(function() gi():trigger_custom_incident(key, "llm_rome2_recruit_" .. amount) end)
    local charged = before - f:treasury()
    if not ok or charged ~= amount then
        local unpaid = math.max(0, amount - math.max(0, charged))
        b.recruit_debits[key] = (b.recruit_debits[key] or 0) + unpaid
        print("[ROME2] billing mismatch " .. key .. " price=" .. amount .. " charged=" .. charged)
    end
    return charged
end

local function available(f)
    local balance = f:treasury() - (b.recruit_debits[f:name()] or 0)
    for _, row in pairs(b.recruit_pending or {}) do
        if row.faction == f:name() then balance = balance - row.cost end
    end
    return math.max(0, balance)
end

-- Native negotiations settle immediately. Treat engine dispatch as provisional
-- until the relationship and both treasuries reflect the precise agreement.
local function active(a,b,term)
    if term=="military_access" and access then
        local ab,ba=access(a,b)
        return ab==-1 and ba==-1
    end
    if term=="peace" then return not a:at_war_with(b) end
    if term=="vassal" or term=="client_state" then
        return relation~=nil and (relation(a,b,"overlord")==1 or relation(b,a,"overlord")==1)
    end
    if term=="trade_agreement" then return a:is_trading_with(b) end
    for _,value in ipairs(a:treaty_details()[b:name()] or {}) do
        if value=="current_treaty_"..term then return true end
    end
    return false
end

-- Peace stands alone. Trade and access join each other and one pact or alliance.
local TERM_GROUP = { trade_agreement="trade", military_access="access", non_aggression_pact="pact",
    defensive_alliance="pact", military_alliance="pact", peace="peace", make_tributary="subject" }
local TERM_ORDER = { "trade_agreement", "military_access", "non_aggression_pact",
    "defensive_alliance", "military_alliance", "peace", "make_tributary" }

-- What the scripts let faction a propose to b, as the stock AI reads it.
-- 0 all, 1 offer only, 2 accept only, 3 nothing.
local LOCK_TERMS = { trade_agreement=0, military_alliance=3, payments=7, peace=9, war=10, join_war=11,
    non_aggression_pact=16, soft_military_access=17, defensive_alliance=19 }
function M.diplomacy_lock(a,b)
    if not relation then return nil end
    local out = {}
    for name,index in pairs(LOCK_TERMS) do out[name]=relation(a,b,tostring(index)) end
    for _,name in ipairs({"overlord","subjects","status"}) do out[name]=relation(a,b,name) end
    return out
end

function M.propose_deal(model,a,b,spec,offer,demand,consent)
    if not negotiate then return false,"native diplomacy unavailable" end
    if consent==false then return false,b:name().." declined" end
    if a:is_human() or a:name()==b:name() then return false,"requires another faction" end
    local ask_player=b:is_human()
    offer,demand=tonumber(offer),tonumber(demand)
    if not offer or not demand or offer<0 or demand<0 or (offer>0 and demand>0)
        or offer>available(a) or demand>available(b) then return false,"invalid or unaffordable payment" end
    local wanted, groups, terms = {}, {}, {}
    for action in spec:gmatch("[^,]+") do
        if action=="payments" then
            if offer+demand==0 then return false,"empty payment" end
        else
            local group=TERM_GROUP[action]
            if not group or groups[group] then return false,"unsupported treaty combination" end
            wanted[action],groups[group]=true,true
        end
    end
    for _,name in ipairs(TERM_ORDER) do if wanted[name] then terms[#terms+1]=name end end
    if (wanted.peace or wanted.make_tributary) and #terms>1 then return false,"unsupported treaty combination" end
    if #terms==0 and offer==0 then return false,"requires treaty or gift" end
    if (wanted.peace==true)~=a:at_war_with(b) then return false,"war status incompatible" end
    if wanted.trade_agreement and (not route or route(a,b)~=1
        or a:trade_route_limit_reached() or b:trade_route_limit_reached()) then
        return false,"no available trade route"
    end
    if wanted.make_tributary then
        -- The proposer becomes the overlord, as in ATTILA.
        if not relation then return false,"cannot check overlords" end
        if relation(b,a,"overlord")==1 then return false,"already active" end
        if relation(a,b,"overlord")~=0 or relation(b,a,"overlord")~=0 then
            return false,"one of the factions already has an overlord"
        end
        if relation(a,b,"subjects")==0 then return false,"this culture cannot take client states or satrapies" end
        if b:region_list():num_items()==0 then return false,"target has no territory" end
    end
    -- An established treaty can select the game's cancellation path.
    -- Check both parties here, even if the earlier Python snapshot was clear.
    for _,name in ipairs(terms) do
        if name~="make_tributary" and (active(a,b,name) or active(b,a,name)) then return false,"already active" end
    end
    if wanted.military_access then
        if not access then return false,"cannot check military access" end
        local ab,ba=access(a,b)
        if ab~=0 or ba~=0 then return false,"requires no existing access in either direction" end
    end
    local judge,other=ask_player and a or b, ask_player and b or a
    if type(judge:faction_attitudes()[other:name()])~="number" then return false,"no diplomatic contact" end
    local aa,bb=a:treasury(),b:treasury()
    local gold=demand-offer
    local package_terms=table.concat(terms,",")
    local mode=ask_player and "player" or consent and "court" or "ai"
    if wanted.make_tributary then
        -- The culture decides whether the game offers client states or satrapies.
        package_terms=relation(a,b,"subjects")%2==1 and "client_state" or "vassal"
    end
    if ask_player then package_terms=package_terms:gsub("military_access","soft_military_access") end
    local result=negotiate(model,a,b,package_terms,tostring(gold),mode)
    if ask_player then
        if result==4 then return true,"dispatched_to_human actions="..package_terms.." net="..gold end
        return false,"the player's window could not be opened"
    end
    if not result or result==-1 then return false,"native negotiation unavailable" end
    local settled=a:treasury()==aa+gold and b:treasury()==bb-gold
    for _,name in ipairs(terms) do
        if name=="make_tributary" then settled=settled and relation(b,a,"overlord")==1
        else settled=settled and active(a,b,name) and active(b,a,name) end
    end
    if not settled then
        local what=#terms>0 and package_terms or "gift"
        -- The game closes every offer it has answered (-2). If nothing changed, the answer was no.
        local changed=a:treasury()~=aa or b:treasury()~=bb
        for _,name in ipairs(terms) do
            changed=changed or active(a,b,name=="make_tributary" and "vassal" or name)
        end
        if not changed and (result==-2 or result==2) then return false,b:name().." declined "..what end
        return false,what.." with "..b:name().." not confirmed by the game"
    end
    return true,"native agreement verified "..(#terms>0 and package_terms or "gift").." net="..gold
end

-- Cancel one established treaty. Never opens a negotiation. Both relations
-- must hold the treaty before and lose it after, and other terms must survive.
local cancellable = { non_aggression_pact=true, defensive_alliance=true, military_alliance=true }
local function treaty_set(a, b, skip)
    local out = {}
    for _, value in ipairs(a:treaty_details()[b:name()] or {}) do
        if value ~= "current_treaty_" .. skip then out[#out+1] = value end
    end
    table.sort(out)
    return table.concat(out, ",")
end

function M.cancel_treaty(model, a, b, term)
    if not cancel then return false, "native treaty cancellation unavailable" end
    if a:is_human() or a:name() == b:name() then return false, "requires an AI faction cancelling with another faction" end
    if term == "alliance" then
        term = active(a, b, "military_alliance") and "military_alliance" or "defensive_alliance"
    end
    if not cancellable[term] then return false, "unsupported treaty " .. tostring(term) end
    if not active(a, b, term) or not active(b, a, term) then return false, "no active " .. term end
    local ab, ba, ga, gb = treaty_set(a, b, term), treaty_set(b, a, term), a:treasury(), b:treasury()
    if cancel(model, a, b, term) ~= 1 then return false, "engine refused to cancel " .. term end
    if active(a, b, term) or active(b, a, term) then return false, term .. " still active" end
    if a:at_war_with(b) or treaty_set(a, b, term) ~= ab or treaty_set(b, a, term) ~= ba
        or a:treasury() ~= ga or b:treasury() ~= gb then
        return false, term .. " cancelled with other changes. Refresh before retrying"
    end
    return true, "cancelled " .. term
end

local function force_break(term)
    return function(_, source, target)
        local model = gi():model()
        local a, b = model:world():faction_by_key(source), model:world():faction_by_key(target)
        local ok, message = M.cancel_treaty(model, a, b, term)
        -- A war ordered in the same bundle depends on this cancellation.
        local blocked = LLM_BRIDGE.unbroken or {}
        LLM_BRIDGE.unbroken = blocked
        local held = false
        for name in pairs(cancellable) do
            if (name == term or (term == "alliance" and name ~= "non_aggression_pact"))
                and (active(a, b, name) or active(b, a, name)) then held = true end
        end
        blocked[source .. ">" .. target] = held and model:turn_number() or nil
        if not ok then error(message, 0) end
        return message
    end
end
cm.force_break_non_aggression_pact = force_break("non_aggression_pact")
cm.force_break_defensive_alliance = force_break("defensive_alliance")
cm.force_break_military_alliance = force_break("military_alliance")
cm.force_break_alliance = force_break("alliance")

function cm:force_declare_war(source, target)
    local blocked = LLM_BRIDGE.unbroken or {}
    if blocked[source .. ">" .. target] == gi():model():turn_number() then
        error("treaty cancellation failed this turn, war not declared", 0)
    end
    return gi():force_declare_war(source, target)
end

-- The script command applies a tick later and hides refusals, so readback in the
-- same action saw the old stance. Rival armies use the engine call directly.
local STANCE_REFUSALS = {
    [1] = "unknown stance",
    [2] = "army cannot change stance now",
    [4] = "stance not allowed here or not enough movement left",
}
function cm:force_character_force_into_stance(lookup, key)
    local cqi = tonumber(tostring(lookup):match("character_cqi:(%d+)"))
    local character = cqi and gi():model():character_for_command_queue_index(cqi)
    -- Fleets recruit and forced-march in their own naval stances.
    if character and character:has_military_force() and character:military_force():is_navy() then
        if key == "MILITARY_FORCE_ACTIVE_STANCE_TYPE_MUSTER" then
            key = "MILITARY_FORCE_ACTIVE_STANCE_TYPE_ASSEMBLE_FLEET"
        elseif key == "MILITARY_FORCE_ACTIVE_STANCE_TYPE_MARCH" then
            key = "MILITARY_FORCE_ACTIVE_STANCE_TYPE_DOUBLE_TIME"
        end
    end
    if stance and character and not character:faction():is_human() then
        local ok, code = stance(character, key)
        if ok == 1 then return true end
        error("stance refused: " .. (STANCE_REFUSALS[code] or "no controllable army"), 0)
    end
    return gi():force_character_force_into_stance(lookup, key)
end

local function armies(f)
    local list, ids, count = f:military_force_list(), {}, 0
    for i = 0, list:num_items() - 1 do
        local force = list:item_at(i)
        if force:is_army() and force:has_general() then
            local gen = force:general_character()
            if gen and not gen:character_type("colonel") then
                ids[gen:cqi()] = true
                count = count + 1
            end
        end
    end
    return ids, count
end

local function army_cap(f)
    if b.native_recruitment_only then return nil end
    local caps = db.army_caps[cm.name]
    if caps then return caps[f:imperium_level()] end
end

-- The engine's own count and cap cover mods and campaign effects. The table is a fallback.
local function army_limits(f)
    local count, cap
    if raise and not f:is_human() then count, cap = raise(f) end
    if cap then return count, cap end
    local _, n = armies(f)
    return n, army_cap(f)
end

local function candidates(model, f)
    local result = json.array()
    if not M.commanders or f:is_human() then return result end
    local ids = armies(f)
    for id in pairs(ids) do
        local ch = model:character_for_command_queue_index(id)
        local data = ch and M.commanders(model, ch)
        if data then
            for index, cqi, price, flags in data:gmatch("(%d+):(%d+):(%d+):(%d+),") do
                if flags == "0" then
                    result[#result+1] = {index=tonumber(index), character_cqi=tonumber(cqi),
                        cost=tonumber(price), flags=0}
                end
            end
            break
        end
    end
    return result
end

function M.appoint_general(model, ch, candidate)
    local f = ch:faction()
    if not M.commanders or f:is_human() or f:faction_leader():cqi()==ch:cqi() or not ch:has_military_force() or ch:is_besieging()
        or ch:character_type("colonel") or not ch:military_force():is_army()
        or ch:military_force():general_character():cqi() ~= ch:cqi() then
        return false, "requires a rival land army outside a siege"
    end
    local choice = candidate or "auto"
    if type(choice) == "userdata" then
        if choice:faction():name() ~= f:name() then return false, "foreign candidate" end
        choice = "cqi:" .. choice:cqi()
    end
    local before, old = f:treasury(), ch:cqi()
    local reason, id, price = M.commanders(model, ch, choice, tostring(available(f)))
    if not id then return false, "no eligible commander "..tostring(reason).." "..tostring(choice) end
    local forces = armies(f)
    if not forces[id] or forces[old] or id == old then return false, "commander change unconfirmed" end
    local spent = before - f:treasury()
    if spent ~= price then return false, "commander changed but treasury mismatch " .. spent .. "/" .. price end
    local result={appointed=true,character_cqi=id,force_cqi=id,cost=spent}
    return true,json.encode(result),result
end

function M.probe_force_management(model, f)
    local n, cap = army_limits(f)
    return true, json.encode({ army_count = n, army_cap = cap, can_raise_army = cap ~= nil and n < cap,
        rome2_available_gold = available(f), engine_treasury = f:treasury(), general_selection = "optional", candidates = candidates(model, f) })
end

function M.raise_army(model, f, settlement, candidate, requested)
    local fee=0
    if candidate then
        local chosen
        for _,c in ipairs(candidates(model,f)) do
            if (type(candidate)=="userdata" and candidate:faction():name()==f:name()
                    and c.character_cqi==candidate:cqi()) or candidate=="index:"..c.index then
                chosen=c
                break
            end
        end
        if not chosen then return false,"candidate unavailable before raising army" end
        -- Preserve the identity of an existing politician if the list changes.
        if chosen.character_cqi>0 then candidate="cqi:"..chosen.character_cqi end
        fee=chosen.cost
    end
    local region = settlement:region()
    local site = f:name() .. ":" .. region:name()
    b.raised = b.raised or {}
    if b.raised[site] == model:turn_number() then
        return false, "army already requested here this turn. Refresh and use appoint_general"
    end
    local count, cap = army_limits(f)
    if not cap or count >= cap then return false, "army cap reached or unavailable" end
    if raise then
        -- Same path as the stock AI. The writer then recruits the requested
        -- units through the normal queue, so nothing is granted for free.
        local before = armies(f)
        local who = "auto"
        if candidate then
            who = type(candidate) == "string" and candidate:match("^cqi:%d+$")
                or type(candidate) == "userdata" and "cqi:" .. candidate:cqi() or "generated"
        end
        local gold = f:treasury()
        b.raised[site] = model:turn_number()
        local status, spent = raise(f, region, region:garrison_residence(), who, tostring(available(f)))
        for id in pairs(armies(f)) do
            if not before[id] then
                if gold - f:treasury() ~= spent then return false, "army created, treasury mismatch. Refresh before retrying" end
                local result = { force_cqi = id, character_cqi = id, cost = spent }
                return true, json.encode(result), result
            end
        end
        -- Nothing was created or charged, so the site can be used again.
        if status and status ~= "ok" then b.raised[site] = nil end
        return false, "army not raised: " .. tostring(status or "engine check failed")
    end
    local options = local_units(f, region)
    if #options == 0 then return false, "no eligible local units" end
    local before = armies(f)
    table.sort(options, function(x,y) return x.cost < y.cost end)
    local keys = requested or {}
    if #keys == 0 then keys = { options[1].key } end
    if #keys > 3 then return false, "at most three initial recruits" end
    local prices, cost = {}, 0
    for _, o in ipairs(options) do prices[o.key] = o.cost end
    for _, k in ipairs(keys) do
        if not prices[k] then return false, "invalid initial unit" end
        cost = cost + prices[k]
    end
    if cost+fee > available(f) then return false, "insufficient recruitment and appointment budget" end
    local tag = "llm_" .. f:name() .. "_" .. model:turn_number() .. "_" .. count
    -- Reserve before dispatch, including ambiguous results and failed appointments.
    b.raised[site] = model:turn_number()
    gi():create_force(f:name(), table.concat(keys, ","), region:name(), settlement:logical_position_x(),
                      settlement:logical_position_y(), tag, false)
    local after = armies(f)
    for id in pairs(after) do
        if not before[id] then
            local charged = 0
            for _, k in ipairs(keys) do charged = charged + debit(f, prices[k]) end
            local commander=id
            if charged~=cost then return false,"army created, unit fee mismatch. Refresh before retrying" end
            if candidate then
                local ch=model:character_for_command_queue_index(id)
                local ok,msg,result=M.appoint_general(model,ch,candidate)
                if not ok then return false,"army created, appointment failed. Refresh before retrying. "..msg end
                commander=result.character_cqi
                charged=charged+result.cost
            end
            return true, json.encode({ force_cqi=commander, character_cqi=commander, cost=charged,
                charged=charged, initial_roster=true })
        end
    end
    return false, "no new force observed"
end

function M.probe_character_recruit(model, ch)
    local b = LLM_BRIDGE
    local options = pool(ch)
    for _, option in ipairs(options) do
        local unit = _G.twase.unit(option.key) or {}
        option.upkeep_cost, option.create_time = unit.upkeep_cost, unit.create_time
    end
    return true, { status = "rome2_local", pool = options, pool_json = #options == 0 and "[]" or nil }
end

local function unit_count(ch, key)
    local list, count = ch:military_force():unit_list(), 0
    for i = 0, list:num_items() - 1 do
        if list:item_at(i):unit_key() == key then count = count + 1 end
    end
    return count
end

-- Engine grants run after the current Lua call. Reacquire interfaces on the next timer
-- and only bill units that appeared in the intended army. Reserve money across a bundle.
local function settle_recruits()
    local model = gi():model()
    for id, pending in pairs(b.recruit_pending) do
        local ch = model:character_for_command_queue_index(id)
        if model:turn_number() <= pending.turn + 1 and ch and ch:has_military_force()
            and ch:faction():name() == pending.faction then
            for key, row in pairs(pending.units) do
                local n = math.min(row.quantity, unit_count(ch, key) - row.before)
                while row.billed < n do
                    -- Advance the watermark before invoking an incident. A partial
                    -- debit is reserved by debit() and must never be resubmitted.
                    row.billed = row.billed + 1
                    pending.count = pending.count - 1
                    pending.cost = pending.cost - row.cost
                    if pending.turn == b.recruit_turn then
                        b.recruits[id] = (b.recruits[id] or 0) + 1
                    end
                    local charged = debit(ch:faction(), row.cost)
                    print("[ROME2] recruit cqi=" .. id .. " key=" .. key .. " charged=" .. charged)
                end
            end
        end
        -- Allow the end-of-round transition, but do not attribute unrelated
        -- roster growth in subsequent rounds to an old request.
        if pending.count == 0 or model:turn_number() > pending.turn + 1 then
            if pending.count > 0 then print("[ROME2] unresolved grants cqi=" .. id .. " count=" .. pending.count) end
            b.recruit_pending[id] = nil
        end
    end
end

local function has_pending()
    return b.recruit_pending and next(b.recruit_pending) ~= nil
end

local function watch_deliveries()
    local ok = cm:add_listener("rome2_recruit_tick", "TimeTrigger", function(ctx)
        return ctx.string == "llm_bridge_tick" and has_pending()
    end, function() settle_recruits() end, true)
    cm:add_listener("rome2_recruit_phase", "FactionTurnStart", has_pending, function() settle_recruits() end, true)
    return ok
end

function M.save_orders()
    return json.encode({pending=b.recruit_pending, debits=b.recruit_debits,
        turn=b.recruit_turn, recruits=b.recruits, raised=b.raised})
end

function M.restore_orders(data)
    local function numeric_keys(rows)
        local result = {}
        for id, row in pairs(rows or {}) do result[tonumber(id)] = row end
        return result
    end
    b.recruit_pending = numeric_keys(data.pending)
    b.recruits = numeric_keys(data.recruits)
    b.recruit_turn = data.turn
    b.recruit_debits = data.debits or {}
    b.raised = data.raised or {}
    if has_pending() then watch_deliveries() end
end

local function why_not(ch, unit)
    if ch:military_force():unit_list():num_items() >= 20 then return "army already has 20 units" end
    if ch:is_besieging() then return "the army is besieging" end
    if not unit then return "not available where the army is now" end
    if unit.sold_out then return "none left for hire here this turn" end
    local gold = available(ch:faction())
    if unit.cost > gold then return "not enough gold: costs " .. unit.cost .. ", " .. gold .. " left" end
    if unit.queue_full then return "the province's recruitment queue is full" end
    if math.floor(tonumber(unit.flags) / 32768) % 2 == 1 then return "army has 20 units with those in training" end
    return "the game refuses this unit here now (code " .. unit.flags .. ")"
end

function M.recruit_unit(model, ch, unit_key)
    local f, cost, native, mercenary = ch:faction(), nil, false, false
    local blocked = {}
    for _, entry in ipairs(pool(ch, blocked)) do
        if entry.key == unit_key then cost, native, mercenary = entry.cost, entry.native, entry.mercenary end
    end
    if not cost then return false, why_not(ch, blocked[unit_key]) end
    local b = LLM_BRIDGE
    if b.recruit_turn ~= model:turn_number() then b.recruit_turn, b.recruits = model:turn_number(), {} end
    b.recruit_pending = b.recruit_pending or {}
    local id = ch:cqi()
    local pending = b.recruit_pending[id] or { faction = f:name(), count = 0, units = {}, cost = 0 }
    if pending.turn and (pending.turn ~= b.recruit_turn or pending.faction ~= f:name()) then
        return false, "still reconciling earlier recruitment"
    end
    if available(f) < cost then return false, "insufficient recruitment budget" end
    if ch:military_force():unit_list():num_items() + pending.count >= 20 then return false, "army full" end
    if mercenary then
        local before, size = f:treasury(), ch:military_force():unit_list():num_items()
        if not M.mercenaries(ch, local_region(ch), unit_key) then return false, "engine refused the mercenaries" end
        local spent, joined = before - f:treasury(), ch:military_force():unit_list():num_items() - size
        if joined ~= 1 or spent ~= cost then
            return false, "mercenary order mismatch units=" .. joined .. " spent=" .. spent .. ", refresh before retrying"
        end
        return true, "mercenaries hired " .. unit_key .. " cost=" .. spent
    end
    if native then
        local before = f:treasury()
        local kind = ch:military_force():is_army() and "land" or "naval"
        local result, queued = recruit(ch, local_region(ch), kind, unit_key)
        if not result then return false, "engine refused native recruitment" end
        b.recruits[id] = (b.recruits[id] or 0) + 1
        local spent = before - f:treasury()
        if spent ~= cost then return false, "queue changed but treasury mismatch, refresh before retrying" end
        return true, "native recruit " .. unit_key .. " cost=" .. spent .. " province queue=" .. queued
    end
    -- Only the fallback without the engine's own queue has no slot count to ask for.
    if (b.recruits[id] or 0) + pending.count >= 3 then return false, "three recruits per army this turn" end
    local address = cm:rome2_settlement_address(ch:region():name())
    if not address then return false, "missing settlement address" end
    local row = pending.units[unit_key] or { before = unit_count(ch, unit_key), quantity = 0, billed = 0, cost = cost }
    if not next(b.recruit_pending) and not watch_deliveries() then
        return false, "recruitment readback unavailable"
    end
    gi():grant_unit(address, unit_key)
    row.quantity = row.quantity + 1
    pending.turn = b.recruit_turn
    pending.units[unit_key] = row
    pending.count, pending.cost = pending.count + 1, pending.cost + cost
    b.recruit_pending[id] = pending
    return true, "ROME II settlement grant queued " .. unit_key .. " cost on delivery=" .. cost
end

local function siege_action(model, ch, op)
    if not siege or not ch:is_besieging() then return false, "not besieging or native query unavailable" end
    if op ~= "probe" and ch:faction():is_human() then return false, "AI armies only" end
    local queued, completed, state, keys, turns, items, holdout = siege(model, ch, op)
    if not queued then return false, "siege order unavailable" end
    if state == 100 or state == 101 then
        -- The battle has started or already ended. City and army are only
        -- settled a moment later, so the next readback decides the outcome.
        return true, json.encode({assault_initiated=true, outcome="read the city owner and army next"})
    end
    local result = {has_siege=true, queued_count=queued, completed_count=completed,
        turns_besieged=turns, pre_battle_state=state, available=json.array(),
        completed=json.array(), queued=json.array(),
        can_assault = state == 0 or state == 12} -- same rule as siege_order in rome2.cpp
    if holdout and holdout > 0 then result.turns_until_surrender = math.max(0, holdout - turns) end
    for mark, key in (items or ""):gmatch("(%a)=([^,]+),") do
        if mark == "c" then result.completed[#result.completed+1] = key
        else result.queued[#result.queued+1] = {key = key} end
    end
    for key in keys:gmatch("[^,]+") do result.available[#result.available+1] = key end
    if op == "maintain" then
        result.maintained, result.after_state = ch:is_besieging(), state
    elseif op == "assault" then
        if state == 0 or state == 12 then return false, "assault not confirmed" end
        result.assault_initiated = true
    elseif op ~= "probe" then result.added_count = 1 end
    return true, json.encode(result)
end

function M.build_siege_equipment(model, ch, spec)
    if spec == "probe" or spec == "maintain" or spec == "assault" then return false, "invalid item" end
    return siege_action(model, ch, spec)
end
function M.maintain_siege(model, ch) return siege_action(model, ch, "maintain") end
function M.initiate_siege_assault(model, ch) return siege_action(model, ch, "assault") end

function M.probe_siege(model, object, kind)
    if kind == "character" then
        if siege and object:is_besieging() then return siege_action(model, object, "probe") end
        return true, json.encode({ has_siege = object:is_besieging() })
    elseif kind == "garrison" then
        return true, json.encode({ has_siege = object:is_under_siege() })
    end
    return false, "unknown siege target"
end

-- Only occupied sites and legal choices returned by the current campaign.
function M.probe_slot(model, slot)
    local result = { slot_name = slot:name(), region_key = slot:region():name(),
                     has_building = slot:has_building(), options = {} }
    if result.has_building then
        local building = slot:building()
        result.building_key = building:name()
        result.health_pct = building_health(building)
    end
    if not project then return false, "native site query unavailable" end
    local data = project(slot)
    result.has_site = data ~= nil
    result.is_constructing = data and data:sub(1,1) == "@" or false
    if result.is_constructing then
        result.project_cost = tonumber(data:sub(2))
        local kind, key, id = (project_info and project_info(slot) or ""):match("^(%d)|([^|]*)|(%x+)$")
        if kind then
            result.project_kind = ({ ["2"] = "repair", ["3"] = "dismantle" })[kind] or "construct"
            result.project_key = key ~= "" and key or nil
            result.project_ptr = id
        end
    elseif data then
        local keys = json.array()
        local costs = {}
        local has_costs = false
        for key, cost, turns in data:gmatch("([^:,]+):(%d+):(%d+),") do
            local cost_num = tonumber(cost)
            keys[#keys+1] = key
            result.options[key] = {create_cost=cost_num, create_time=tonumber(turns)}
            local change = _G.twase.building_food(key) - _G.twase.building_food(result.building_key)
            if change ~= 0 then result.options[key].food_change = {[result.building_key or ""] = change} end
            if cost_num then
                costs[key] = cost_num
                has_costs = true
            end
        end
        result.probed_buildables = true
        result.buildable_json = json.encode(keys)
        if has_costs then
            result.buildable_cost_json = json.encode(costs)
        end
    end
    return true, result
end

local function start_project(model, slot, key, owner)
    local r = slot:region()
    local f = r:owning_faction()
    if owner and f:name()~=owner then return false,"settlement owner changed" end
    if f:is_human() or r:garrison_residence():is_under_siege() then
        return false, "requires AI settlement outside a siege"
    end
    local ok, info = M.probe_slot(model, slot)
    if not ok then return false, info end
    if key == "@dismantle" and info.project_kind == "dismantle" then return true, "already being demolished" end
    if info.is_constructing or not info.has_site then return false, "busy or unavailable site" end
    local budget = available(f)
    if not key then
        if not info.health_pct or info.health_pct >= 100 then return false, "no damaged building" end
    elseif key=="@dismantle" then
        if not owner or slot:type()~="secondary" or not info.has_building then
            return false,"requires an occupied secondary slot"
        end
    elseif not info.options[key] or info.options[key].create_cost > budget then
        return false, "building unavailable or unaffordable"
    end
    local before = f:treasury()
    local started = project(slot, key or "@repair", tostring(budget))
    if not started then return false, "engine declined project" end
    local cost = tonumber(started:match("^@(%-?%d+)$"))
    if not cost or project(slot) ~= started or before - f:treasury() ~= math.max(cost,0) then
        return false, "project or treasury mismatch, refresh before retrying"
    end
    return true, "started " .. (key or "repair") .. " project cost=" .. cost
end

-- Stops the active construction or demolition of an AI city and refunds it.
function M.cancel_construction(model, slot)
    local f = slot:region():owning_faction()
    if not project_info or f:is_human() then return false, "native project query unavailable" end
    local before = f:treasury()
    local done = project_info(slot, "cancel")
    if not done or project_info(slot) then return false, "engine kept the project" end
    return true, "cancelled " .. done .. " refund=" .. (f:treasury() - before)
end

function M.dismantle_building(model,slot,owner)
    return start_project(model,slot,"@dismantle",owner)
end

function M.construct_building(model, slot, key, owner)
    if type(key) ~= "string" or key:sub(1,1)=="@" then return false, "missing building key" end
    return start_project(model, slot, key, owner)
end

function M.repair_building(model, slot, owner)
    return start_project(model, slot, nil, owner)
end

local function army_size(ch)
    if not ch or ch:faction():is_human() or ch:character_type("colonel")
        or not ch:has_military_force() or ch:is_besieging() then return nil end
    local force = ch:military_force()
    if not force:has_general() or force:general_character():cqi() ~= ch:cqi() then return nil end
    return force:unit_list():num_items(), force:is_army()
end

local function army_order(model, action, ch, target, ...)
    local before, land = army_size(ch)
    local count = select("#", ...)
    if not army or not before or count < 1 or count >= before then return false, "invalid army selection" end
    local key, damaged = nil, 0
    for _, unit in ipairs({...}) do
        if unit:has_unit_commander() or not unit:has_force_commander()
            or unit:force_commander():cqi() ~= ch:cqi() then return false, "commander or foreign unit" end
        if action == "merge" then
            key = key or unit:unit_key()
            if key ~= unit:unit_key() then return false, "merge requires matching units" end
            if unit:percentage_proportion_of_full_strength() < 100 then damaged = damaged + 1 end
        end
    end
    if action == "merge" and damaged < 2 then return false, "need two depleted units" end
    local dest, anchor, roster
    if target then
        local same
        dest, same = army_size(target)
        if not dest or same ~= land or dest + count > 20 or target:cqi() == ch:cqi()
            or target:faction():name() ~= ch:faction():name() then return false, "invalid receiving army" end
        local dx = ch:logical_position_x() - target:logical_position_x()
        local dy = ch:logical_position_y() - target:logical_position_y()
        if dx*dx + dy*dy > 64 then return false, "armies too far apart" end
        roster = target:military_force():unit_list()
        anchor = roster:item_at(0)
    end
    if not army(model, action, anchor, ...) then return false, "native army order refused" end
    local after = army_size(ch)
    if target then
        local received = army_size(target)
        if after ~= before-count or received ~= dest+count then return false, "transfer count mismatch" end
        return true, json.encode({transferred=count, src_units_before=before, src_units_after=after,
            dst_units_before=dest, dst_units_after=received})
    end
    if not after or after >= before or (action == "disband" and after ~= before-count) then
        return false, "no verified roster reduction"
    end
    return true, json.encode({units_before=before, units_after=after, disbanded=before-after})
end

function M.disband_unit(model, ch, ...) return army_order(model, "disband", ch, nil, ...) end
function M.merge_units(model, ch, ...) return army_order(model, "merge", ch, nil, ...) end
function M.transfer_units(model, ch, target, ...) return army_order(model, "transfer", ch, target, ...) end

function M.attack_character(model,ch,target,expected)
    if not target then return false,"the target army no longer exists" end
    local f, enemy = ch:faction(),target:faction()
    if f:is_human() or not ch:has_military_force() or not target:has_military_force()
        or (expected and expected~=enemy:name()) or not (enemy:name()=="rebels" or f:at_war_with(enemy))
        or target:military_force():general_character():cqi()~=target:cqi() then
        return false,"invalid enemy general"
    end
    if not attack or not attack(model,ch,target) then return false,"engine refused field attack" end
    return true,"field attack accepted, verify engagement on next read"
end

-- encircle: only start the siege. Without it an AI army storms the city on arrival.
function M.attack_garrison(model, ch, gar, encircle)
    local f, r = ch:faction(), gar:region()
    if f:is_human() or not ch:has_military_force() or not gar:is_settlement() then
        return false, "invalid settlement target"
    end
    if r:owning_faction():name() == f:name() then return false, "target already belongs to this faction: " .. r:name() end
    if not f:at_war_with(r:owning_faction()) then return false, "not at war with the owner of " .. r:name() end
    if not attack or not attack(model, ch, gar, encircle and "encircle" or "assault") then return false, "engine refused garrison attack" end
    return true, "garrison attack accepted, verify siege or ownership on next read"
end

-- Regional taxes are one revenue component. They cannot substitute for
-- ATTILA's recurring income, expenses or a net-income projection.
-- Movement used this turn, 0 to 100, in ATTILA's inverted convention.
function M.movement_spent(ch)
    if not points then return nil end
    local left, total = points(ch)
    if not left or total <= 0 then return nil end
    return math.max(0, math.min(100, 100 - math.floor(100 * left / total + 0.5)))
end

function M.probe_faction_finance(model, faction)
    local regions, taxes = faction:region_list(), 0
    for i = 0, regions:num_items() - 1 do
        local region = regions:item_at(i)
        local amount = region:tax_income()
        if type(amount) ~= "number" or region:owning_faction():name() ~= faction:name() then
            return false, "incomplete regional tax data"
        end
        taxes = taxes + amount
    end
    local result = {regional_tax_income=taxes}
    if finance then
        local income, expenses = finance(faction)
        -- A new campaign has no finished round yet.
        if income and (income ~= 0 or expenses ~= 0) then
            result.income, result.expenses, result.net_income = income, expenses, income - expenses
        end
    end
    return true, json.encode(result)
end

for _, name in ipairs({
    "save_experiment_checkpoint",
}) do
    M[name] = function() return false, name .. ": " .. UNSUPPORTED end
end

return M
