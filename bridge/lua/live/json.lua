-- Minimal JSON encoder for the bridge (Lua 5.1). Tables marked with json.array() encode as arrays;
-- other tables encode as objects (an empty unmarked table encodes as {}).

local M = {}
-- One shared marker: json.lua is dofile()d by several modules, each getting a fresh copy.
local ARRAY_MT = rawget(_G, "LLM_BRIDGE_JSON_ARRAY_MT") or {}
_G.LLM_BRIDGE_JSON_ARRAY_MT = ARRAY_MT

function M.array(t) return setmetatable(t or {}, ARRAY_MT) end

local escapes = { ['"'] = '\\"', ['\\'] = '\\\\', ['\b'] = '\\b', ['\f'] = '\\f',
                  ['\n'] = '\\n', ['\r'] = '\\r', ['\t'] = '\\t' }

local function esc_string(s)
    return '"' .. s:gsub('[%c"\\]', function(c)
        return escapes[c] or string.format("\\u%04x", c:byte())
    end) .. '"'
end

local function encode_value(v, out, depth)
    local tv = type(v)
    if v == nil then
        out[#out + 1] = "null"
    elseif tv == "boolean" then
        out[#out + 1] = v and "true" or "false"
    elseif tv == "number" then
        if v ~= v or v > 1e300 or v < -1e300 then  -- math.huge is nil in Rome II Lua
            out[#out + 1] = "null"
        elseif v == math.floor(v) and math.abs(v) < 1e15 then
            out[#out + 1] = string.format("%d", v)
        else
            out[#out + 1] = string.format("%.6g", v)
        end
    elseif tv == "string" then
        out[#out + 1] = esc_string(v)
    elseif tv == "table" then
        if depth > 40 then out[#out + 1] = '"<depth>"'; return end
        if getmetatable(v) == ARRAY_MT then
            out[#out + 1] = "["
            for i = 1, #v do
                if i > 1 then out[#out + 1] = "," end
                encode_value(v[i], out, depth + 1)
            end
            out[#out + 1] = "]"
        else
            local keys = {}
            for k in pairs(v) do keys[#keys + 1] = tostring(k) end
            table.sort(keys)
            out[#out + 1] = "{"
            local first = true
            for _, k in ipairs(keys) do
                local val = v[k]
                if val == nil then val = v[tonumber(k)] end
                if val ~= nil then
                    if not first then out[#out + 1] = "," end
                    first = false
                    out[#out + 1] = esc_string(k)
                    out[#out + 1] = ":"
                    encode_value(val, out, depth + 1)
                end
            end
            out[#out + 1] = "}"
        end
    else
        out[#out + 1] = esc_string("<" .. tv .. ">")
    end
end

function M.encode(v)
    local out = {}
    encode_value(v, out, 0)
    return table.concat(out)
end

return M
