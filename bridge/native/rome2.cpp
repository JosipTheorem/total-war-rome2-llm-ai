#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <bcrypt.h>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>

static_assert(sizeof(void*) == 4, "ROME II uses x86");
namespace {
bool ComputeFileSha256W(const wchar_t* path, char* hex_out, char* err_out, size_t err_cap) {
    HANDLE file = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                              nullptr, OPEN_EXISTING, FILE_FLAG_SEQUENTIAL_SCAN, nullptr);
    if (file == INVALID_HANDLE_VALUE) {
        std::snprintf(err_out, err_cap, "CreateFileW failed (%lu)", GetLastError());
        return false;
    }

    BCRYPT_ALG_HANDLE alg = nullptr;
    BCRYPT_HASH_HANDLE hash = nullptr;
    DWORD hash_len = 0;
    DWORD obj_len = 0;
    DWORD res_len = 0;
    uint8_t* hash_obj = nullptr;
    bool ok = false;

    if (BCryptOpenAlgorithmProvider(&alg, BCRYPT_SHA256_ALGORITHM, nullptr, 0) != 0) {
        std::snprintf(err_out, err_cap, "BCryptOpenAlgorithmProvider failed");
    } else if (BCryptGetProperty(alg, BCRYPT_OBJECT_LENGTH, reinterpret_cast<PUCHAR>(&obj_len), sizeof(obj_len), &res_len, 0) != 0 ||
               BCryptGetProperty(alg, BCRYPT_HASH_LENGTH, reinterpret_cast<PUCHAR>(&hash_len), sizeof(hash_len), &res_len, 0) != 0 ||
               hash_len != 32) {
        std::snprintf(err_out, err_cap, "BCryptGetProperty failed");
    } else {
        hash_obj = static_cast<uint8_t*>(HeapAlloc(GetProcessHeap(), 0, obj_len));
        if (!hash_obj) {
            std::snprintf(err_out, err_cap, "HeapAlloc failed");
        } else if (BCryptCreateHash(alg, &hash, hash_obj, obj_len, nullptr, 0, 0) != 0) {
            std::snprintf(err_out, err_cap, "BCryptCreateHash failed");
        } else {
            uint8_t buf[65536];
            DWORD bytes_read = 0;
            bool read_err = false;
            while (ReadFile(file, buf, sizeof(buf), &bytes_read, nullptr)) {
                if (bytes_read == 0) break;
                if (BCryptHashData(hash, buf, bytes_read, 0) != 0) {
                    std::snprintf(err_out, err_cap, "BCryptHashData failed");
                    read_err = true;
                    break;
                }
            }
            if (!read_err) {
                uint8_t digest[32] = {};
                if (BCryptFinishHash(hash, digest, sizeof(digest), 0) != 0) {
                    std::snprintf(err_out, err_cap, "BCryptFinishHash failed");
                } else {
                    for (size_t i = 0; i < 32; ++i) {
                        std::snprintf(hex_out + (i * 2), 3, "%02x", digest[i]);
                    }
                    hex_out[64] = '\0';
                    ok = true;
                }
            }
        }
    }

    if (hash) BCryptDestroyHash(hash);
    if (hash_obj) HeapFree(GetProcessHeap(), 0, hash_obj);
    if (alg) BCryptCloseAlgorithmProvider(alg, 0);
    CloseHandle(file);
    return ok;
}


struct EngineInfo {
    uintptr_t base = 0;
    char sha256[65] = {};
};

const EngineInfo& engine_info() {
    static const EngineInfo info = []() {
        EngineInfo out{};
        HMODULE mod = GetModuleHandleW(L"empire.retail.dll");
        wchar_t path[MAX_PATH];
        char error[128];
        DWORD size = mod ? GetModuleFileNameW(mod, path, MAX_PATH) : 0;
        if (size && size < MAX_PATH && ComputeFileSha256W(path, out.sha256, error, sizeof(error))
            && strcmp(out.sha256, "07cb2215b80591224a5f8889963344d560492f09c4d22696c988b957ca49b2b7") == 0) {
            out.base = reinterpret_cast<uintptr_t>(mod);
        }
        return out;
    }();
    return info;
}

uintptr_t engine() {
    return engine_info().base;
}

template<class T> T read(uintptr_t address) {
    return *reinterpret_cast<const T*>(address);
}

// ROME II Lua 5.1. Full userdata holds an interface pointer, then the
// campaign object at +8. Check the concrete interface before following it.
uintptr_t object(uintptr_t base, void* L, int index, const char* interface_name) {
    auto type = reinterpret_cast<int(__cdecl*)(void*,int)>(base + 0xf4bb50);
    auto userdata = reinterpret_cast<uintptr_t(__cdecl*)(void*,int)>(base + 0xf4bb20);
    if (type(L, index) != 7) return 0;
    auto field = reinterpret_cast<void(__cdecl*)(void*,int,const char*)>(base + 0xf4ac40);
    auto metatable = reinterpret_cast<int(__cdecl*)(void*,int)>(base + 0xf4aca0);
    auto equal = reinterpret_cast<int(__cdecl*)(void*,int,int)>(base + 0xf4b3e0);
    auto settop = reinterpret_cast<void(__cdecl*)(void*,int)>(base + 0xf4b810);
    if (!metatable(L, index)) return 0;
    field(L, -10000, interface_name);
    int match = equal(L, -1, -2);
    settop(L, -3);
    if (!match) return 0;
    auto wrapper = read<uintptr_t>(userdata(L, index));
    if (!wrapper) return 0;
    return read<uintptr_t>(wrapper + 8);
}
}

extern "C" __declspec(dllexport) int version_check(void* L) {
    const auto& info = engine_info();
    if (!info.base) return 0;
    auto push = reinterpret_cast<void(__cdecl*)(void*, float)>(info.base + 0xf4b2d0);
    push(L, 1.0f);
    return 1;
}

extern "C" __declspec(dllexport) int building_health(void* L) {
    static const uintptr_t base = engine();
    if (!base) return 0;
    __try {
        // slot:building (A12F40), instant_set_building_health_percent (8BD250)
        auto building = object(base, L, 1, "BUILDING_SCRIPT_INTERFACE");
        if (!building) return 0;
        float hp = read<float>(building + 0x18);
        float max_hp = read<float>(building + 0x1c);
        if (!(max_hp > 0 && hp >= 0 && hp <= max_hp)) return 0;
        auto push = reinterpret_cast<void(__cdecl*)(void*,float)>(base + 0xf4b2d0);
        push(L, 100.0f * (hp / max_hp));
        return 1;
    } __except(EXCEPTION_EXECUTE_HANDLER) { return 0; }
}

namespace {
struct Choice {
    uintptr_t record;
    unsigned flags, cost, turns, extra[4];
};
struct Choices { unsigned capacity, count; Choice* data; };

// Match the eligibility query used by CCQ_BUILDING_CONSTRUCT (8279B0).
// Only select a record from this site's current list, never a caller address.
uintptr_t choices(uintptr_t base, uintptr_t site, const char* wanted, char* out, size_t size) {
    auto slot = read<uintptr_t>(site + 4);
    auto world = reinterpret_cast<uintptr_t(__thiscall*)(uintptr_t)>(
        read<uintptr_t>(read<uintptr_t>(slot) + 0x14))(slot);
    auto context = reinterpret_cast<uintptr_t(__thiscall*)(uintptr_t)>(base + 0x849520)(world + 12);
    Choices list{};
    auto query = reinterpret_cast<void(__thiscall*)(uintptr_t, Choices*, uintptr_t, int, int, int)>(
        base + 0x8c8bd0);
    query(site, &list, context, 1, 1, 0);
    uintptr_t selected = 0;
    size_t pos = 0;
    if (list.data && list.count <= list.capacity && list.count <= 256) {
        for (unsigned i = 0; i < list.count; ++i) {
            auto& item = list.data[i];
            unsigned len = read<unsigned>(item.record + 4);
            auto key = read<const char*>(item.record + 12);
            if (!key || !len || len >= 128 || strnlen(key, len + 1) != len) continue;
            if (wanted && !strcmp(key, wanted)) selected = item.record;
            if (pos + len + 40 < size)
                pos += snprintf(out + pos, size - pos, "%s:%u:%u,", key, item.cost, item.turns);
        }
    }
    if (list.data) reinterpret_cast<void(__cdecl*)(void*)>(base + 0xff7f0)(list.data);
    return selected;
}
}

// slot_project(slot [, building_key | "@repair", treasury]) returns the
// current project price, available choices or nil when the site is unavailable.
extern "C" __declspec(dllexport) int slot_project(void* L) {
    static const uintptr_t base = engine();
    if (!base) return 0;
    __try {
        auto slot = object(base, L, 1, "SLOT_SCRIPT_INTERFACE");
        if (!slot) return 0;
        auto site = read<uintptr_t>(slot + 0x1dc);
        if (!site || read<uintptr_t>(site + 4) != slot) return 0;
        auto gettop = reinterpret_cast<int(__cdecl*)(void*)>(base + 0xf4ad20);
        auto string = reinterpret_cast<const char*(__cdecl*)(void*,int,size_t*)>(base + 0xf4b9d0);
        auto push = reinterpret_cast<void(__cdecl*)(void*,const char*)>(base + 0xf4b2f0);
        int argc = gettop(L);
        const char* key = argc == 3 ? string(L, 2, nullptr) : nullptr;
        auto project = read<uintptr_t>(site + 12);
        if (key && project) return 0;
        char result[8192] = {};
        if (key && !strcmp(key,"@dismantle")) {
            if (!read<uintptr_t>(site+8)) return 0;
            auto budget=string(L,3,nullptr);
            int price=reinterpret_cast<int(__thiscall*)(uintptr_t)>(base+0x8c8930)(site);
            if (!budget || price>atoi(budget)) return 0;
            reinterpret_cast<void(__thiscall*)(uintptr_t)>(base+0x8c8830)(site);
        } else if (!project && key && !strcmp(key, "@repair")) {
            auto building = read<uintptr_t>(site + 8);
            if (!building) return 0;
            float hp = read<float>(building + 0x18);
            if (!(hp >= 0 && hp < read<float>(building + 0x1c))) return 0;
            auto cost = reinterpret_cast<int(__thiscall*)(uintptr_t,int,int,int)>(
                base + 0x8ca520)(site, 1, hp == 0, 0);
            auto budget = string(L, 3, nullptr);
            if (!budget || cost < 0 || cost > atoi(budget)) return 0;
            reinterpret_cast<void(__thiscall*)(uintptr_t)>(base + 0x8ca7c0)(site);
        } else if (!project) {
            auto selected = choices(base, site, key, result, sizeof(result));
            if (key && !selected) return 0;
            if (selected)
                reinterpret_cast<void(__thiscall*)(uintptr_t,uintptr_t)>(base + 0x8c7d20)(site, selected);
        }
        project = read<uintptr_t>(site + 12);
        if (key && !project) return 0;
        if (project) snprintf(result, sizeof(result), "@%d", read<int>(project + 0x14));
        push(L, result);
        return 1;
    } __except(EXCEPTION_EXECUTE_HANDLER) { return 0; }
}


namespace {
// The active project of a slot. Kinds from the project's own virtual at +8:
// 0 new building, 1 building over an existing one, 2 repair, 3 dismantle.
uintptr_t active_project(uintptr_t base, uintptr_t slot, uintptr_t* site_out, int* kind) {
    auto site = slot ? read<uintptr_t>(slot + 0x1dc) : 0;
    if (!site || read<uintptr_t>(site + 4) != slot) return 0;
    auto project = read<uintptr_t>(site + 12);
    if (!project || read<uintptr_t>(project + 4) != site) return 0;
    auto vt = read<uintptr_t>(project) - base;
    if (vt == 0x1810b00) *kind = 0;
    else if (vt == 0x1810a64) *kind = 1;
    else if (vt == 0x1810a98) *kind = 2;
    else if (vt == 0x1810acc) *kind = 3;
    else return 0;
    *site_out = site;
    return project;
}
}

// project_info(slot [, "cancel"]) -> "kind|ordered building key|project id".
// Cancel is the call that dismantling makes on a busy site (8C8830): it refunds the price.
extern "C" __declspec(dllexport) int project_info(void* L) {
    static const uintptr_t base = engine();
    if (!base) return 0;
    __try {
        uintptr_t site = 0;
        int kind = 0;
        auto slot = object(base, L, 1, "SLOT_SCRIPT_INTERFACE");
        auto project = active_project(base, slot, &site, &kind);
        if (!project) return 0;
        char key[128] = {};
        if (kind <= 1) {
            auto record = read<uintptr_t>(project + 0x1c);
            auto len = record ? read<unsigned>(record + 4) : 0;
            auto text = record ? read<const char*>(record + 12) : nullptr;
            if (!text || !len || len >= sizeof(key) || strnlen(text, len + 1) != len) return 0;
            memcpy(key, text, len);
        }
        if (reinterpret_cast<int(__cdecl*)(void*)>(base + 0xf4ad20)(L) == 2) {
            auto op = reinterpret_cast<const char*(__cdecl*)(void*,int,size_t*)>(base + 0xf4b9d0)(L, 2, nullptr);
            if (!op || strcmp(op, "cancel") || kind == 2) return 0;
            reinterpret_cast<void(__thiscall*)(uintptr_t,int)>(base + 0x8c8640)(site, 1);
            if (read<uintptr_t>(site + 12)) return 0;
        }
        char out[192];
        snprintf(out, sizeof(out), "%d|%s|%08x", kind, key, unsigned(project));
        reinterpret_cast<void(__cdecl*)(void*,const char*)>(base + 0xf4b2f0)(L, out);
        return 1;
    } __except(EXCEPTION_EXECUTE_HANDLER) { return 0; }
}

namespace {
struct Units { unsigned capacity, count; uintptr_t* data; };
struct ExchangeList { uintptr_t vtable; Units items; };

uintptr_t force_of(uintptr_t unit) {
    auto link = read<uintptr_t>(unit + 0x38);
    auto holder = link ? read<uintptr_t>(link) : 0;
    return holder ? read<uintptr_t>(holder) : 0;
}

// CCQ_FINALISE_EXCHANGE validates both directions before moving the cards.
bool transfer(uintptr_t base, uintptr_t src, uintptr_t dst, Units units) {
    if (!dst || src == dst) return false;
    ExchangeList exchange[6]{};
    for (auto& list : exchange) list.vtable = base + 0x178408c;
    exchange[1].items = units;
    auto compatible = reinterpret_cast<bool(__thiscall*)(uintptr_t,uintptr_t)>(base + 0x853430);
    using Validate = bool(__thiscall*)(uintptr_t,ExchangeList*,ExchangeList*);
    auto capacity = reinterpret_cast<Validate>(base + 0x8532c0);
    auto agents = reinterpret_cast<Validate>(base + 0x8531f0);
    // The check for agents on board refuses every fleet, and no agents move here.
    const bool naval = read<unsigned char>(src + 0x4a8) != 0;
    if (!compatible(src,dst) || !compatible(dst,src) ||
        !capacity(src,exchange+4,exchange+1) || !capacity(dst,exchange+1,exchange+4) ||
        (!naval && (!agents(src,exchange+3,exchange) || !agents(dst,exchange,exchange+3)))) return false;
    reinterpret_cast<void(__cdecl*)(uintptr_t*,uintptr_t*,ExchangeList*)>(
        base + 0x8556c0)(&src, &dst, exchange);
    return true;
}
}

// army_order(model, operation, destination unit or nil, selected units...)
extern "C" __declspec(dllexport) int army_order(void* L) {
    static const uintptr_t base = engine();
    if (!base) return 0;
    __try {
        auto model = object(base,L,1,"MODEL_SCRIPT_INTERFACE");
        auto op = reinterpret_cast<const char*(__cdecl*)(void*,int,size_t*)>(
            base + 0xf4b9d0)(L,2,nullptr);
        int n = reinterpret_cast<int(__cdecl*)(void*)>(base + 0xf4ad20)(L) - 3;
        if (!model || !op || n < 1 || n > 19) return 0;
        uintptr_t selected[20]{}, source = 0;
        for (int i = 0; i < n; ++i) {
            auto unit = object(base,L,i+4,"UNIT_SCRIPT_INTERFACE");
            if (!unit) return 0;
            auto owner = force_of(unit);
            if (!owner || (i && owner != source)) return 0;
            source = owner;
            auto commander = read<uintptr_t>(unit + 0x114);
            if (commander && read<uintptr_t>(commander)) return 0;
            for (int j = 0; j < i; ++j) if (selected[j] == unit) return 0;
            selected[i] = unit;
        }
        Units units{unsigned(n),unsigned(n),selected};
        if (!strcmp(op,"disband")) {
            reinterpret_cast<void(__cdecl*)(Units*,uintptr_t)>(base + 0x8671a0)(&units,model);
        } else if (!strcmp(op,"merge") && n >= 2) {
            reinterpret_cast<void(__cdecl*)(Units*)>(base + 0x869270)(&units);
        } else if (!strcmp(op,"transfer")) {
            auto target = object(base,L,3,"UNIT_SCRIPT_INTERFACE");
            if (!target || !transfer(base,source,force_of(target),units)) return 0;
        } else return 0;
        reinterpret_cast<void(__cdecl*)(void*,float)>(base + 0xf4b2d0)(L,float(n));
        return 1;
    } __except(EXCEPTION_EXECUTE_HANDLER) { return 0; }
}

// CCQ_BUILD_SIEGE_ITEM uses the active siege's own available records.
// CCQ_MAINTAIN_SIEGE resolves a pending decision. An established siege
// without a pending decision continues without creating another encounter.
// Returns queued, completed, pre-battle state, buildable keys, turns besieged, "c=key,q=key," and the turn the
// city can no longer hold out (0 = unknown).
extern "C" __declspec(dllexport) int siege_order(void* L) {
    static const uintptr_t base = engine();
    if (!base) return 0;
    volatile bool ordered = false;
    __try {
        auto model = object(base,L,1,"MODEL_SCRIPT_INTERFACE");
        auto ch = object(base,L,2,"CHARACTER_SCRIPT_INTERFACE");
        auto op = reinterpret_cast<const char*(__cdecl*)(void*,int,size_t*)>(
            base + 0xf4b9d0)(L,3,nullptr);
        if (!model || !op || !ch) return 0;
        auto force = read<uintptr_t>(read<uintptr_t>(ch + 0x1e4));
        auto siege = read<uintptr_t>(force + 0x42c);
        if (!siege || read<uintptr_t>(siege + 0x48) != force ||
            reinterpret_cast<uintptr_t(__thiscall*)(uintptr_t)>(base + 0x975df0)(siege) != ch) return 0;
        auto gar = read<uintptr_t>(read<uintptr_t>(siege + 0x50));
        auto mgr = read<uintptr_t>(siege + 0x54);
        if (!gar || !mgr || read<uintptr_t>(mgr + 0x20) != siege) return 0;
        auto pending = read<uintptr_t>(model + 0x1ba4);
        auto state = read<unsigned>(pending + 0x38);
        auto count = read<unsigned>(mgr + 0x2c);
        auto completed = read<unsigned>(mgr + 0x38);
        auto turns = read<unsigned>(siege + 0x58);
        if (completed > 8 || count > 8) return 0;
        char result[2048]{};
        size_t used = 0;
        Units available{};
        reinterpret_cast<Units*(__thiscall*)(uintptr_t,Units*)>(base + 0xa03350)(mgr,&available);
        uintptr_t selected = 0;
        if (available.count <= 64 && available.count <= available.capacity) {
            for (unsigned i = 0; i < available.count; ++i) {
                auto rec = available.data[i];
                auto len = read<unsigned>(rec + 4);
                auto key = read<const char*>(rec + 12);
                if (len && len < 128 && key && strnlen(key,len+1) == len) {
                    if (used + len + 2 < sizeof(result))
                        used += snprintf(result+used,sizeof(result)-used,"%s,",key);
                    if (!strcmp(op,key) || (!selected && !strcmp(op,"auto"))) selected = rec;
                }
            }
        }
        if (available.data) reinterpret_cast<void(__cdecl*)(void*)>(base+0xff7f0)(available.data);
        if (!strcmp(op,"assault")) {
            // CCQ's own check (D3360) always allows it: without equipment the attackers burn the gates.
            if (state && state != 12) return 0;
            ordered = true;
            reinterpret_cast<void(__thiscall*)(uintptr_t,uintptr_t,uintptr_t,int)>(
                base+0x78f1e0)(model,ch,gar,0);
            // The battle starts inside the call. Between AI factions it also ends there, which frees
            // the siege and replaces the pending battle. State 100 means started.
            if (read<uintptr_t>(model+0x1ba4) != pending || read<uintptr_t>(force+0x42c) != siege) {
                auto number = reinterpret_cast<void(__cdecl*)(void*,float)>(base+0xf4b2d0);
                number(L,0); number(L,float(completed)); number(L,100);
                reinterpret_cast<void(__cdecl*)(void*,const char*)>(base+0xf4b2f0)(L,"");
                number(L,float(turns));
                return 5;
            }
        } else if (!strcmp(op,"maintain")) {
            if (state && state != 12) {
                reinterpret_cast<void(__thiscall*)(uintptr_t,uintptr_t)>(base+0x7512c0)(pending,ch);
                if (read<unsigned>(pending+0x38) != 12) return 0;
            }
        } else if (selected) {
            if (!reinterpret_cast<bool(__thiscall*)(uintptr_t,uintptr_t)>(base+0xa03620)(mgr,selected) ||
                read<unsigned>(mgr+0x2c) != count+1) return 0;
        } else if (strcmp(op,"probe")) return 0;
        auto push = reinterpret_cast<void(__cdecl*)(void*,float)>(base+0xf4b2d0);
        if (read<uintptr_t>(force+0x42c) != siege || read<uintptr_t>(model+0x1ba4) != pending) return 0;
        push(L,float(read<unsigned>(mgr+0x2c)));
        push(L,float(completed));
        push(L,float(read<unsigned>(pending+0x38)));
        reinterpret_cast<void(__cdecl*)(void*,const char*)>(base+0xf4b2f0)(L,result);
        push(L,float(turns));
        char items[1024]{};
        used = 0;
        for (int done = 1; done >= 0; --done) {
            auto n = read<unsigned>(mgr + (done ? 0x38 : 0x2c));
            auto list = read<uintptr_t>(mgr + (done ? 0x3c : 0x30));
            for (unsigned i = 0; list && n <= 8 && i < n && used + 110 < sizeof(items); ++i) {
                auto rec = read<uintptr_t>(list + i*4);
                if (rec && !done) rec = read<uintptr_t>(rec + 0x10);
                if (!rec) continue;
                auto len = read<unsigned>(rec + 4);
                auto key = read<const char*>(rec + 12);
                if (len && len < 100 && key && strnlen(key,len+1) == len)
                    used += snprintf(items+used,sizeof(items)-used,"%c=%s,",done ? 'c' : 'q',key);
            }
        }
        reinterpret_cast<void(__cdecl*)(void*,const char*)>(base+0xf4b2f0)(L,items);
        push(L,float(read<unsigned>(siege + 0x5c)));
        return 7;
    } __except(EXCEPTION_EXECUTE_HANDLER) {
        // State 101: the order was sent, but its objects are gone.
        if (!ordered) return 0;
        auto number = reinterpret_cast<void(__cdecl*)(void*,float)>(base+0xf4b2d0);
        number(L,0); number(L,0); number(L,101);
        reinterpret_cast<void(__cdecl*)(void*,const char*)>(base+0xf4b2f0)(L,"");
        number(L,0);
        return 5;
    }
}

// Same immediate path as game_interface:attack (7E2950), with an actual
// garrison interface. The script binding resolves both strings as characters.
// attack(model, character, garrison | character [, "encircle"]). An AI army storms a city on arrival, walls or not.
// With "encircle" it only starts the siege: the arrival code (9C0FE7) skips the assault for that order flag.
extern "C" __declspec(dllexport) int attack_garrison(void* L) {
    static const uintptr_t base = engine();
    if (!base) return 0;
    __try {
        auto model = object(base,L,1,"MODEL_SCRIPT_INTERFACE");
        auto ch = object(base,L,2,"CHARACTER_SCRIPT_INTERFACE");
        auto gar = object(base,L,3,"GARRISON_RESIDENCE_SCRIPT_INTERFACE");
        auto target = gar ? 0 : object(base,L,3,"CHARACTER_SCRIPT_INTERFACE");
        if (!model || !ch || (!gar && !target)) return 0;
        auto faction = read<uintptr_t>(read<uintptr_t>(ch+0x1dc));
        if (!faction || read<unsigned char>(faction+0x730) || !reinterpret_cast<bool(__thiscall*)(uintptr_t,uintptr_t)>(
                base+0x78ebb0)(model,faction)) return 0;
        uintptr_t actor[2]{};
        reinterpret_cast<void(__thiscall*)(uintptr_t*,uintptr_t)>(base+0x73aa80)(actor,ch);
        if (actor[0] != ch || actor[1]) return 0;
        auto orders=read<uintptr_t>(model+0x1b9c);
        if (target) {
            auto issue=reinterpret_cast<bool(__thiscall*)(uintptr_t,uintptr_t*,uintptr_t,int,int)>(
                base+0x98aee0);
            if (!issue(orders,actor,target,0,0)) return 0;
        } else {
            auto issue = reinterpret_cast<bool(__thiscall*)(
                uintptr_t,uintptr_t*,uintptr_t,int,int,int,int,int,int)>(base+0x98b0a0);
            auto mode = reinterpret_cast<const char*(__cdecl*)(void*,int,size_t*)>(base+0xf4b9d0)(L,4,nullptr);
            const int encircle = mode && !strcmp(mode,"encircle");
            // Against a walled port the last flag (read by 9C0230) decides what a fleet does: 0 only blockades it, 1 attacks.
            auto holder = read<uintptr_t>(ch+0x1e4);
            auto force = holder ? read<uintptr_t>(holder) : 0;
            const int storm = !encircle && force && read<unsigned char>(force+0x4a8);
            if (!issue(orders,actor,gar,encircle,0,0,0,6,storm)) return 0;
        }
        reinterpret_cast<void(__cdecl*)(void*,float)>(base+0xf4b2d0)(L,1);
        return 1;
    } __except(EXCEPTION_EXECUTE_HANDLER) { return 0; }
}

// Sends a fleet into its own faction's port. game_interface:join_garrison (7E2590) issues the same order (98C430)
// with the port flag off, and the engine then refuses every ship.
extern "C" __declspec(dllexport) int enter_port(void* L) {
    static const uintptr_t base = engine();
    if (!base) return 0;
    __try {
        auto model = object(base,L,1,"MODEL_SCRIPT_INTERFACE");
        auto ch = object(base,L,2,"CHARACTER_SCRIPT_INTERFACE");
        auto gar = object(base,L,3,"GARRISON_RESIDENCE_SCRIPT_INTERFACE");
        if (!model || !ch || !gar) return 0;
        auto faction = read<uintptr_t>(read<uintptr_t>(ch+0x1dc));
        auto holder = read<uintptr_t>(ch+0x1e4);
        auto force = holder ? read<uintptr_t>(holder) : 0;
        if (!faction || read<unsigned char>(faction+0x730) || !force || !read<unsigned char>(force+0x4a8)) return 0;
        // The engine's own check for entering a port: owner, a free berth and room.
        if (!reinterpret_cast<bool(__thiscall*)(uintptr_t,uintptr_t)>(base+0x94c270)(gar,ch)) return 0;
        uintptr_t actor[2]{};
        reinterpret_cast<void(__thiscall*)(uintptr_t*,uintptr_t)>(base+0x73aa80)(actor,ch);
        if (actor[0] != ch || actor[1]) return 0;
        reinterpret_cast<bool(__thiscall*)(uintptr_t,uintptr_t*,uintptr_t,int,int,int,int)>(
            base+0x98c430)(read<uintptr_t>(model+0x1b9c),actor,gar,1,1,0,0);
        reinterpret_cast<void(__cdecl*)(void*,float)>(base+0xf4b2d0)(L,1);
        return 1;
    } __except(EXCEPTION_EXECUTE_HANDLER) { return 0; }
}

// recruit(character, region, "land" | "naval" [, unit key]) -> pool, queued, slots per turn.
// Land units queue in the province. Ships queue in the port's own share.
// Use the same pool and queue as CCQ_ORDER_RECRUITMENT_ITEM.
extern "C" __declspec(dllexport) int recruit_unit(void* L) {
    static const uintptr_t base = engine();
    if (!base) return 0;
    __try {
        auto ch = object(base,L,1,"CHARACTER_SCRIPT_INTERFACE");
        auto region = object(base,L,2,"REGION_SCRIPT_INTERFACE");
        if (!ch || !region) return 0;
        auto faction = read<uintptr_t>(read<uintptr_t>(ch+0x1dc));
        if (!faction || read<unsigned char>(faction+0x730)) return 0;
        auto string = reinterpret_cast<const char*(__cdecl*)(void*,int,size_t*)>(base+0xf4b9d0);
        auto kind = string(L,3,nullptr);
        if (!kind) return 0;
        const bool naval = !strcmp(kind,"naval");
        // The owner's share of the province, or of the port's coast. A region without a port has no naval share.
        auto share = reinterpret_cast<uintptr_t(__thiscall*)(uintptr_t)>(base+(naval ? 0x8af6a0 : 0x8af5b0))(region);
        if (!share) return 0;
        auto owner = read<uintptr_t>(share+(naval ? 0x48 : 0x78));
        auto mgr = read<uintptr_t>(share+(naval ? 0x5c : 0x90));
        if (!owner || read<uintptr_t>(owner)!=faction || !mgr ||
            read<uintptr_t>(mgr)!=base+(naval ? 0x17f9e48 : 0x17f9db0) || read<uintptr_t>(mgr+0x40)!=faction) return 0;
        auto wanted = string(L,4,nullptr);
        Units pool{};
        reinterpret_cast<Units*(__thiscall*)(uintptr_t,Units*,uintptr_t)>(
            base+(naval ? 0x85cd30 : 0x85cc20))(mgr,&pool,ch);
        char result[8192]{};
        size_t used=0;
        uintptr_t selected=0;
        if (pool.data && pool.count<=pool.capacity && pool.count<=512) {
            for (unsigned i=0;i<pool.count;++i) {
                auto entry = reinterpret_cast<uintptr_t>(pool.data)+i*0x30;
                auto record = read<uintptr_t>(entry+0x1c);
                if (!record) continue;
                auto len = read<unsigned>(record+4);
                auto key = read<const char*>(record+12);
                if (!len || len>=128 || !key || strnlen(key,len+1)!=len) continue;
                if (wanted && !read<unsigned>(entry+0x18) && !strcmp(key,wanted)) selected=record;
                if (used+len+20<sizeof(result))
                    used+=snprintf(result+used,sizeof(result)-used,"%s:%u:%u,",key,read<unsigned>(entry),read<unsigned>(entry+0x18));
            }
        }
        reinterpret_cast<void(__thiscall*)(Units*)>(base+0x85bab0)(&pool);
        if (wanted) {
            if (!selected) return 0;
            auto n = read<unsigned>(mgr+0x38);
            auto item = reinterpret_cast<uintptr_t(__thiscall*)(uintptr_t,uintptr_t,uintptr_t)>(
                base+0x85d2c0)(mgr,selected,ch);
            if (!item || read<unsigned>(mgr+0x38)!=n+1) return 0;
        }
        reinterpret_cast<void(__cdecl*)(void*,const char*)>(base+0xf4b2f0)(L,result);
        auto push = reinterpret_cast<void(__cdecl*)(void*,float)>(base+0xf4b2d0);
        push(L,float(read<unsigned>(mgr+0x38)));
        push(L,float(reinterpret_cast<int(__thiscall*)(uintptr_t)>(base+(naval ? 0x85db80 : 0x85db00))(mgr)));
        return 3;
    } __except(EXCEPTION_EXECUTE_HANDLER) { return 0; }
}

// mercenaries(character, region) -> "pool:entry:key:stock:cost:flags,..." for the province and faction pools
// and the levies of subjects. mercenaries(character, region, key) hires one through the call of
// CCQ_RECRUIT_*_MERCENARY_UNIT. The engine checks land or sea, stock, room and price, bills and adds the unit.
extern "C" __declspec(dllexport) int mercenaries(void* L) {
    static const uintptr_t base = engine();
    if (!base) return 0;
    __try {
        auto ch = object(base,L,1,"CHARACTER_SCRIPT_INTERFACE");
        auto region = object(base,L,2,"REGION_SCRIPT_INTERFACE");
        if (!ch) return 0;
        auto faction = read<uintptr_t>(read<uintptr_t>(ch+0x1dc));
        auto holder = read<uintptr_t>(ch+0x1e4);
        if (!faction || read<unsigned char>(faction+0x730) || !holder || !read<uintptr_t>(holder)) return 0;
        auto province = region ? read<uintptr_t>(read<uintptr_t>(region+0x360)) : 0;
        auto levies = read<uintptr_t>(faction+0xd78);
        uintptr_t pools[3] = { province ? province+0x60 : 0, faction+0xd60,
            levies ? reinterpret_cast<uintptr_t(__thiscall*)(uintptr_t,uintptr_t)>(base+0x9011f0)(levies,ch) : 0 };
        const uintptr_t kinds[3] = { 0x17ff9dc, 0x17ff9b4, 0x17ffa04 };
        auto wanted = reinterpret_cast<const char*(__cdecl*)(void*,int,size_t*)>(base+0xf4b9d0)(L,3,nullptr);
        char result[8192]{};
        size_t used=0;
        for (int p=0;p<3;++p) {
            if (!pools[p] || read<uintptr_t>(pools[p])!=base+kinds[p]) continue;
            auto vt = read<uintptr_t>(pools[p]);
            auto count = read<unsigned>(pools[p]+0xc);
            auto data = read<uintptr_t>(pools[p]+0x10);
            if (count>256 || !data) continue;
            float rate = reinterpret_cast<float(__thiscall*)(uintptr_t,uintptr_t)>(read<uintptr_t>(vt+0x10))(pools[p],ch);
            for (unsigned i=0;i<count && used+200<sizeof(result);++i) {
                auto entry = data+i*0x2c;
                auto record = read<uintptr_t>(entry+4);
                if (!record) continue;
                auto len = read<unsigned>(record+4);
                auto key = read<const char*>(record+12);
                if (!len || len>=128 || !key || strnlen(key,len+1)!=len) continue;
                unsigned already[3]{};
                auto flags = reinterpret_cast<unsigned(__thiscall*)(uintptr_t,uintptr_t,uintptr_t,unsigned*)>(
                    read<uintptr_t>(vt+4))(pools[p],ch,entry,already);
                auto id = read<unsigned>(entry);
                if (wanted) {
                    if (flags || strcmp(key,wanted)) continue;
                    auto refused = reinterpret_cast<unsigned(__thiscall*)(uintptr_t,uintptr_t,unsigned)>(
                        base+0x902bc0)(pools[p],ch,id);
                    if (refused) return 0;
                    reinterpret_cast<void(__cdecl*)(void*,const char*)>(base+0xf4b2f0)(L,"hired");
                    return 1;
                }
                used += snprintf(result+used,sizeof(result)-used,"%d:%u:%s:%u:%d:%u,",p,id,key,
                    read<unsigned>(entry+8),int(read<int>(record+0x4c)*rate+0.5f),flags);
            }
        }
        if (wanted) return 0;
        reinterpret_cast<void(__cdecl*)(void*,const char*)>(base+0xf4b2f0)(L,result);
        return 1;
    } __except(EXCEPTION_EXECUTE_HANDLER) { return 0; }
}

// The land candidate query returns a type record and two owning vectors.
// RecruitCommanderToForce takes its own 0x44-byte copy by value.
namespace {
struct Candidate { unsigned fields[14]; Units traits; };
// The engine (97F9C0, 7F97F0) also fills two values after `extra`. Without room for them it overwrites our stack.
struct Candidates { uintptr_t type; Units people, extra; unsigned tail[2]; };
static_assert(sizeof(Candidates)==0x24);
static_assert(sizeof(Candidate)==0x44);
}

extern "C" __declspec(dllexport) int commanders(void* L) {
    volatile uintptr_t fault=0;
    static const uintptr_t base = engine();
    if (!base) return 0;
    __try {
        auto model = object(base,L,1,"MODEL_SCRIPT_INTERFACE");
        auto ch = object(base,L,2,"CHARACTER_SCRIPT_INTERFACE");
        if (!model || !ch) return 0;
        auto faction = read<uintptr_t>(read<uintptr_t>(ch+0x1dc));
        auto force = read<uintptr_t>(read<uintptr_t>(ch+0x1e4));
        if (!force || !faction || read<unsigned char>(faction+0x730) ||
            read<unsigned char>(force+0x4a8) || read<uintptr_t>(force+0x42c)) return 0;
        auto creator = read<uintptr_t>(faction+0xd7c);
        if (!creator || read<uintptr_t>(creator+4)!=faction) return 0;
        Candidates pool{};
        reinterpret_cast<Candidates*(__thiscall*)(uintptr_t,Candidates*,uintptr_t,int)>(
            base+0x97f9a0)(creator,&pool,force,0);
        auto string = reinterpret_cast<const char*(__cdecl*)(void*,int,size_t*)>(base+0xf4b9d0);
        const char* wanted = string(L,3,nullptr);
        const char* budget = string(L,4,nullptr);
        auto people = reinterpret_cast<Candidate*>(pool.people.data);
        char out[4096]{};
        size_t used=0;
        Candidate* chosen=nullptr;
        int cost=0;
        for (unsigned i=0;i<pool.people.count && i<64;++i) {
            auto& candidate=people[i];
            auto person=candidate.fields[0];
            auto cqi=person ? read<unsigned>(person+0xa0) : 0;
            auto price=candidate.fields[person ? 5 : 3];
            auto flags=candidate.fields[7];
            if (used+64 < sizeof(out))
                used+=snprintf(out+used,sizeof(out)-used,"%u:%u:%u:%u,",i,cqi,price,flags);
            if (!wanted || !budget || flags || person==ch || int(price)<0 || int(price)>atoi(budget)) continue;
            char index[32], id[32];
            snprintf(index,sizeof(index),"index:%u",i);
            snprintf(id,sizeof(id),"cqi:%u",cqi);
            if (!strcmp(wanted,index) || (person && !strcmp(wanted,id)) ||
                (!strcmp(wanted,"auto") && !chosen)) {
                chosen=&candidate;
                cost=int(price);
            }
        }
        uintptr_t appointed=0;
        if (chosen) {
            Units guards{};
            reinterpret_cast<Units*(__thiscall*)(uintptr_t,Units*,int)>(base+0x7c0a10)(faction,&guards,0);
            if (guards.count && guards.data) {
                unsigned bodyguard[8]{};
                reinterpret_cast<void(__thiscall*)(unsigned*,uintptr_t,uintptr_t)>(
                    base+0x71cac0)(bodyguard,guards.data[0],model);
                auto treasury=reinterpret_cast<int(__thiscall*)(uintptr_t)>(base+0x7a0e30);
                int before=treasury(faction+0x168);
                Candidate copy=*chosen;
                reinterpret_cast<void(__thiscall*)(Units*,Units*)>(base+0x139020)(&copy.traits,&chosen->traits);
                appointed=reinterpret_cast<uintptr_t(__thiscall*)(uintptr_t,Candidate,uintptr_t,unsigned*)>(
                    base+0x982180)(creator,copy,force,bodyguard);
                // Generated commanders are billed inside the creator. Existing
                // characters use the separate campaign command debit.
                if (appointed && cost && treasury(faction+0x168)==before)
                    reinterpret_cast<void(__thiscall*)(uintptr_t,int,int)>(base+0x79ff40)(faction+0x168,cost,2);
                if (bodyguard[7]) reinterpret_cast<void(__cdecl*)(uintptr_t)>(base+0xff7f0)(bodyguard[7]);
            }
            if (guards.data) reinterpret_cast<void(__cdecl*)(void*)>(base+0xff7f0)(guards.data);
        }
        reinterpret_cast<void(__thiscall*)(Units*)>(base+0x773ed0)(&pool.people);
        if (pool.extra.data) reinterpret_cast<void(__cdecl*)(void*)>(base+0xff7f0)(pool.extra.data);
        if (wanted && !appointed) {
            reinterpret_cast<void(__cdecl*)(void*,const char*)>(base+0xf4b2f0)(L,chosen?"refused":wanted);
            return 1;
        }
        reinterpret_cast<void(__cdecl*)(void*,const char*)>(base+0xf4b2f0)(L,out);
        if (!appointed) return 1;
        auto push=reinterpret_cast<void(__cdecl*)(void*,float)>(base+0xf4b2d0);
        push(L,float(read<unsigned>(appointed+0xa0)));
        push(L,float(cost));
        return 3;
    } __except((fault=uintptr_t(GetExceptionInformation()->ExceptionRecord->ExceptionAddress)-base,EXCEPTION_EXECUTE_HANDLER)) {
        char msg[40]; snprintf(msg,sizeof(msg),"fault %x",unsigned(fault));
        reinterpret_cast<void(__cdecl*)(void*,const char*)>(base+0xf4b2f0)(L,msg);
        return 1;
    }
}

// Raise an army the way the stock AI does (8110D0): candidates and legal
// settlements from the province pool, then the faction's own creator (7C5ED0),
// which refuses above the army cap. Works with any mod's caps and prices.
// raise_army(faction) -> count, cap
// raise_army(faction, region, garrison [, "cqi:N"|"generated"|"auto", budget])
//   -> "cqi:price:flags," list, or "ok", price after creation
extern "C" __declspec(dllexport) int raise_army(void* L) {
    static const uintptr_t base = engine();
    if (!base) return 0;
    __try {
        auto faction=object(base,L,1,"FACTION_SCRIPT_INTERFACE");
        if (!faction || read<unsigned char>(faction+0x730)) return 0;
        auto push=reinterpret_cast<void(__cdecl*)(void*,float)>(base+0xf4b2d0);
        auto text=reinterpret_cast<void(__cdecl*)(void*,const char*)>(base+0xf4b2f0);
        auto count=reinterpret_cast<unsigned(__thiscall*)(uintptr_t,int)>(base+0x7bdd50)(faction,1);
        auto cap=reinterpret_cast<unsigned(__thiscall*)(uintptr_t,int)>(base+0x7bdda0)(faction,1);
        int argc=reinterpret_cast<int(__cdecl*)(void*)>(base+0xf4ad20)(L);
        if (argc==1) {
            push(L,float(count));
            push(L,cap==0xffffffff ? 1000.0f : float(cap));
            return 2;
        }
        auto region=object(base,L,2,"REGION_SCRIPT_INTERFACE");
        auto garrison=object(base,L,3,"GARRISON_RESIDENCE_SCRIPT_INTERFACE");
        auto creator=read<uintptr_t>(faction+0xd7c);
        if (!region || !garrison || !creator || read<uintptr_t>(creator+4)!=faction) return 0;
        auto province=read<uintptr_t>(read<uintptr_t>(region+0x360));
        auto model=read<uintptr_t>(read<uintptr_t>(faction+0x158)+0x58);
        if (!province || !model) return 0;
        const char *wanted=nullptr,*budget=nullptr;
        if (argc==5) {
            auto string=reinterpret_cast<const char*(__cdecl*)(void*,int,size_t*)>(base+0xf4b9d0);
            wanted=string(L,4,nullptr);
            budget=string(L,5,nullptr);
            if (!wanted || !budget) return 0;
        }
        Candidates pool{};
        reinterpret_cast<Candidates*(__thiscall*)(uintptr_t,Candidates*,uintptr_t,int)>(
            base+0x97f9c0)(creator,&pool,province,0);
        bool site=false;
        auto sites=pool.extra.data;
        for (unsigned i=0;sites && i<pool.extra.count && i<64;++i) site=site || sites[i]==garrison;
        auto people=reinterpret_cast<Candidate*>(pool.people.data);
        char out[4096]{};
        size_t used=0;
        Candidate* chosen=nullptr;
        for (unsigned i=0;site && people && i<pool.people.count && i<64;++i) {
            auto person=people[i].fields[0];
            auto cqi=person ? read<unsigned>(person+0xa0) : 0;
            auto price=people[i].fields[person ? 5 : 3], flags=people[i].fields[7];
            if (used+64<sizeof(out))
                used+=snprintf(out+used,sizeof(out)-used,"%u:%u:%u,",cqi,price,flags);
            if (!wanted || chosen || flags || int(price)<0 || int(price)>atoi(budget)) continue;
            char id[32];
            snprintf(id,sizeof(id),"cqi:%u",cqi);
            if (!strcmp(wanted,"auto") || (person ? !strcmp(wanted,id) : !strcmp(wanted,"generated")))
                chosen=&people[i];
        }
        uintptr_t force=0;
        int spent=0;
        if (chosen && count<cap) {
            Units guards{};
            reinterpret_cast<Units*(__thiscall*)(uintptr_t,Units*,int)>(base+0x7c0a10)(faction,&guards,0);
            if (guards.count && guards.data) {
                unsigned bodyguard[8]{}, name[6]{};
                reinterpret_cast<void(__thiscall*)(unsigned*,uintptr_t,uintptr_t)>(
                    base+0x71cac0)(bodyguard,guards.data[0],model);
                reinterpret_cast<void(__thiscall*)(unsigned*)>(base+0xf2e10)(name);
                reinterpret_cast<void(__thiscall*)(unsigned*)>(base+0xf31d0)(name+3);
                auto treasury=reinterpret_cast<int(__thiscall*)(uintptr_t)>(base+0x7a0e30);
                int before=treasury(faction+0x168);
                int price=int(chosen->fields[chosen->fields[0] ? 5 : 3]);
                force=reinterpret_cast<uintptr_t(__thiscall*)(uintptr_t,unsigned*,int,Candidate*,uintptr_t,unsigned*,int)>(
                    base+0x7c5ed0)(faction,name,-1,chosen,garrison,bodyguard,0);
                // As in commanders(): existing characters are billed by the command.
                if (force && price && treasury(faction+0x168)==before)
                    reinterpret_cast<void(__thiscall*)(uintptr_t,int,int)>(base+0x79ff40)(faction+0x168,price,2);
                spent=before-treasury(faction+0x168);
                reinterpret_cast<void(__thiscall*)(unsigned*)>(base+0xf34b0)(name+3);
                reinterpret_cast<void(__thiscall*)(unsigned*)>(base+0xf3470)(name);
                if (bodyguard[7]) reinterpret_cast<void(__cdecl*)(uintptr_t)>(base+0xff7f0)(bodyguard[7]);
            }
            if (guards.data) reinterpret_cast<void(__cdecl*)(void*)>(base+0xff7f0)(guards.data);
        }
        reinterpret_cast<void(__thiscall*)(Units*)>(base+0x773ed0)(&pool.people);
        if (pool.extra.data) reinterpret_cast<void(__cdecl*)(void*)>(base+0xff7f0)(pool.extra.data);
        if (!wanted) { text(L,site ? out : "no site"); return 1; }
        text(L,force ? "ok" : !site ? "no site" : count>=cap ? "army cap" : !chosen ? "no commander" : "refused");
        push(L,float(spent));
        return 2;
    } __except(EXCEPTION_EXECUTE_HANDLER) { return 0; }
}

extern "C" __declspec(dllexport) int army_stance(void* L) {
    static const uintptr_t base = engine();
    if (!base) return 0;
    __try {
        auto ch = object(base,L,1,"CHARACTER_SCRIPT_INTERFACE");
        if (!ch) return 0;
        auto force = read<uintptr_t>(read<uintptr_t>(ch+0x1e4));
        auto active = reinterpret_cast<uintptr_t(__thiscall*)(uintptr_t)>(
            base+0x1779e0)(read<uintptr_t>(force+0x490));
        if (!active) return 0;
        auto index = read<unsigned>(active+12);
        if (index >= 10) return 0;
        auto name = read<const char*>(base+0x19a9744+4*index);
        reinterpret_cast<void(__cdecl*)(void*,const char*)>(base+0xf4b2f0)(L,name);
        return 1;
    } __except(EXCEPTION_EXECUTE_HANDLER) { return 0; }
}

namespace {
bool add_term(uintptr_t base, uintptr_t negotiation, unsigned index, int gold) {
    if (index>=read<unsigned>(negotiation+0x510)) return false;
    auto action=reinterpret_cast<uintptr_t(__thiscall*)(uintptr_t,unsigned)>(
        base+0x9ea960)(negotiation,index);
    if (!action || read<uintptr_t>(action+4)!=negotiation) return false;
    alignas(16) unsigned char terms[0x148]{};
    reinterpret_cast<void(__thiscall*)(void*)>(base+0xa399e0)(terms);
    if (index==1) {
        // Both directions, unlimited duration, as in the mutual access UI.
        reinterpret_cast<void(__thiscall*)(void*,int)>(base+0x298ae0)(terms,-1);
        reinterpret_cast<void(__thiscall*)(void*,int)>(base+0x1b1d40)(terms,-1);
    }
    if (index==17) {
        // The access treaty of the player's window. The other one is refused there.
        reinterpret_cast<void(__thiscall*)(void*,int)>(base+0xa39e10)(terms,-1);
        reinterpret_cast<void(__thiscall*)(void*,int)>(base+0xa3a060)(terms,-1);
    }
    // Subject terms carry a direction. The first flag of each pair is tested
    // live: the recipient becomes the proposer's subject.
    if (index==8) terms[0xb9]=1;
    if (index==20) terms[0xcc]=1;
    if (gold) reinterpret_cast<void(__thiscall*)(void*,int,int)>(
        base+(gold>0 ? 0xa39dd0 : 0xa3a020))(terms,abs(gold),1);
    reinterpret_cast<void(__thiscall*)(uintptr_t,void*)>(base+0xa3a230)(action,terms);
    reinterpret_cast<void(__thiscall*)(void*)>(base+0x800420)(terms);
    return reinterpret_cast<bool(__thiscall*)(uintptr_t)>(base+0x9a7030)(action)
        && (!gold || read<int>(action+0x14)==gold);
}
}

// Assemble a campaign negotiation for two AI factions. Never close another
// negotiation, including a player panel or a concurrent counterproposal.
// Set while the bridge itself negotiates, so the hook below lets it through.
namespace { bool bridge_offer=false; }

extern "C" __declspec(dllexport) int negotiate(void* L) {
    static const uintptr_t base=engine();
    if (!base) return 0;
    __try {
        auto model=object(base,L,1,"MODEL_SCRIPT_INTERFACE");
        auto a=object(base,L,2,"FACTION_SCRIPT_INTERFACE");
        auto b=object(base,L,3,"FACTION_SCRIPT_INTERFACE");
        auto str=reinterpret_cast<const char*(__cdecl*)(void*,int,size_t*)>(base+0xf4b9d0);
        auto term=str(L,4,nullptr), amount=str(L,5,nullptr), mode=str(L,6,nullptr);
        if (!model || !a || !b || a==b || !term || !amount || !mode) return 0;
        // "player" opens the game's own window and leaves the answer to the player.
        bool ask_player=!strcmp(mode,"player");
        if ((!ask_player && strcmp(mode,"court") && strcmp(mode,"ai")) ||
            read<unsigned char>(a+0x730) || (read<unsigned char>(b+0x730)!=0)!=ask_player ||
            read<uintptr_t>(model+0x1bd4)) return 0;
        int gold=atoi(amount);
        if (gold>1000000 || gold < -1000000) return 0;
        // The adapter checks both relations and the route before opening
        // this negotiation. Peace stands alone. Trade and military access can be
        // joined with each other and with one pact or alliance.
        static const struct { const char* name; unsigned index, group; } known[]{
            {"trade_agreement",0,1},{"military_access",1,2},{"soft_military_access",17,2},{"non_aggression_pact",16,4},
            {"defensive_alliance",19,4},{"military_alliance",3,4},{"peace",9,7},
            {"vassal",8,7},{"client_state",20,7}};
        unsigned terms[3]{}, n=0, used=0;
        for (auto p=term; *p;) {
            size_t size=strcspn(p,",");
            bool found=false;
            for (auto& item : known) {
                if (strlen(item.name)!=size || strncmp(p,item.name,size)) continue;
                if (used & item.group) return 0;
                used|=item.group;
                terms[n++]=item.index;
                found=true;
            }
            if (!found) return 0;
            p+=size;
            if (*p==',') ++p;
        }
        if (!n && !gold) return 0;
        reinterpret_cast<void(__thiscall*)(uintptr_t,uintptr_t,uintptr_t,int)>(
            base+0x77ab70)(model,a,b,1);
        auto neg=read<uintptr_t>(model+0x1bd4);
        if (!neg || read<uintptr_t>(neg+0x10)!=a || read<uintptr_t>(neg+0x14)!=b) return 0;
        int result=-1;
        bool ready=true;
        for (unsigned i=0;i<n;++i) ready=ready && add_term(base,neg,terms[i],0);
        if (ready && (!gold || add_term(base,neg,n ? 7 : 6,gold))) {
            if (!strcmp(mode,"court"))
                reinterpret_cast<void(__thiscall*)(uintptr_t)>(base+0x9e9e00)(neg);
            else if (ask_player)
                reinterpret_cast<void(__thiscall*)(uintptr_t,int)>(base+0x9ecae0)(neg,0);
            else {
                bridge_offer=true;
                __try {
                    reinterpret_cast<void(__thiscall*)(uintptr_t,int)>(base+0x9ecae0)(neg,0);
                } __finally { bridge_offer=false; }
            }
            result=read<uintptr_t>(model+0x1bd4)==neg ? read<int>(neg+0x20) : -2;
            if (ask_player && result==0) result=4;
        }
        if (result!=4 && read<uintptr_t>(model+0x1bd4)==neg)
            reinterpret_cast<void(__thiscall*)(uintptr_t)>(base+0x77d4f0)(model);
        reinterpret_cast<void(__cdecl*)(void*,float)>(base+0xf4b2d0)(L,float(result));
        return 1;
    } __except(EXCEPTION_EXECUTE_HANDLER) { return 0; }
}

// The model publishes negotiation-close events before releasing its terms.
// Use the game's paired listener registration API. Both lists are unlinked
// automatically when the model dies. Never hold a Lua object across turns.
namespace {
uintptr_t deferred_offer=0;
unsigned declined_outgoing=0;
struct Report { uintptr_t from,to; unsigned mask; int gold,outcome; };
struct DiplomacyObserver {
    virtual void unused() {}
    virtual void closed(uintptr_t* event) {
        __try {
            auto neg=*event;
            if (!neg || count>=128) return;
            Report row{read<uintptr_t>(neg+0x10),read<uintptr_t>(neg+0x14),
                       0,0,read<int>(neg+0x20)};
            if (!row.outcome || !row.from || !row.to ||
                read<unsigned char>(row.from+0x730) || read<unsigned char>(row.to+0x730)) return;
            auto actions=read<uintptr_t*>(neg+0x514);
            auto n=read<unsigned>(neg+0x510);
            if (!actions || n>32) return;
            for (unsigned i=0;i<n;++i) {
                if (actions[i] && reinterpret_cast<bool(__thiscall*)(uintptr_t)>(
                    module+0x9a7030)(actions[i])) {
                    row.mask |= 1u<<i;
                    if (i==7 || i==6) row.gold=read<int>(actions[i]+0x14);
                }
            }
            if (neg==deferred_offer && row.outcome==2) row.outcome=3;
            if (row.mask) reports[count++]=row;
        } __except(EXCEPTION_EXECUTE_HANDLER) {}
    }
    uintptr_t reserved=0;
    uintptr_t first=uintptr_t(&tail),tail=0,next=0;
    uintptr_t module=0;
    unsigned count=0;
    Report reports[128]{};
};
DiplomacyObserver observer;
}

namespace {
// ROME II has one campaign AI response call, after the player branch.
// Mirror ATTILA's defer policy only on an actively subscribed model.
// The normal negotiation-close event carries the rejected terms to Lua.
struct RivalCourts {
    uintptr_t model=0;
    uintptr_t factions[128]{};
    char keys[128][64]{};
    unsigned count=0;
    uintptr_t player=0;
    char player_key[64]{};
    // The factions of the stock AI, so that their offers can be named to the watcher.
    uintptr_t stock[256]{};
    char stock_keys[256][64]{};
    unsigned stock_count=0;
    bool open(uintptr_t negotiation) const {
        return count && model && observer.first!=uintptr_t(&observer.tail) &&
            read<uintptr_t>(observer.first+8)==model+0x230 &&
            read<uintptr_t>(model+0x1bd4)==negotiation;
    }
    bool handles(uintptr_t negotiation) const {
        if (!open(negotiation)) return false;
        auto from=read<uintptr_t>(negotiation+0x10);
        auto to=read<uintptr_t>(negotiation+0x14);
        if (!from || !to || read<unsigned char>(from+0x730) || read<unsigned char>(to+0x730)) return false;
        // Offers to a court wait for its model. Offers from a court that the
        // bridge did not send are the stock AI speaking for it: decline them.
        for (unsigned i=0;i<count;++i)
            if (factions[i]==to || (factions[i]==from && !bridge_offer)) return true;
        return false;
    }
    bool watched(uintptr_t faction) const {
        for (unsigned i=0;i<count;++i) if (factions[i]==faction) return true;
        return false;
    }
};
RivalCourts courts;

// Ask the watcher over ATTILA's pipe. The campaign waits, as it does there.
// Returns 1 accept, 0 refuse, -1 no answer.
int ask_court(const char* request, const char* id, unsigned wait_ms) {
    const char* name="\\\\.\\pipe\\tw_attila_dip_rpc";
    auto connect=[&]{ return CreateFileA(name,GENERIC_READ|GENERIC_WRITE,0,nullptr,OPEN_EXISTING,0,nullptr); };
    HANDLE pipe=connect();
    if (pipe==INVALID_HANDLE_VALUE && GetLastError()==ERROR_PIPE_BUSY && WaitNamedPipeA(name,250)) pipe=connect();
    if (pipe==INVALID_HANDLE_VALUE) return -1;
    int answer=-1;
    char reply[4096]{};
    DWORD used=0, size=DWORD(strlen(request)), wrote=0, start=GetTickCount();
    if (WriteFile(pipe,request,size,&wrote,nullptr) && wrote==size) {
        while (GetTickCount()-start<wait_ms) {
            DWORD ready=0, got=0;
            if (!PeekNamedPipe(pipe,nullptr,0,nullptr,&ready,nullptr)) break;
            if (!ready) { Sleep(2); continue; }
            if (used+1>=sizeof(reply) ||
                !ReadFile(pipe,reply+used,min(ready,DWORD(sizeof(reply)-1-used)),&got,nullptr) || !got) break;
            used+=got;
            if (!strchr(reply,'\n')) continue;
            auto accept=strstr(reply,"\"accept\"");
            if (strstr(reply,id) && accept && (accept=strchr(accept,':'))) {
                accept+=1+strspn(accept+1," ");
                answer=!strncmp(accept,"true",4) ? 1 : !strncmp(accept,"false",5) ? 0 : -1;
            }
            break;
        }
    }
    CloseHandle(pipe);
    return answer;
}

// The player proposed something to a rival played by a model. Same answer as
// ask_court. A declaration of war is not a question.
int player_offer(uintptr_t neg) {
    if (!courts.player || !courts.open(neg) || read<uintptr_t>(neg+0x10)!=courts.player) return -1;
    unsigned rival=0;
    while (rival<courts.count && courts.factions[rival]!=read<uintptr_t>(neg+0x14)) ++rival;
    auto actions=read<uintptr_t*>(neg+0x514);
    auto n=read<unsigned>(neg+0x510);
    if (rival==courts.count || !actions || n>32) return -1;
    static const char* names[32]{"trade_agreement","military_access",nullptr,"military_alliance",nullptr,nullptr,
        "payments","payments","make_tributary","peace","war","join_war",nullptr,nullptr,nullptr,nullptr,
        "non_aggression_pact","military_access",nullptr,"defensive_alliance","make_tributary"};
    char terms[512]{}, id[48], request[1024];
    size_t used=0;
    int gold=0;
    for (unsigned i=0;i<n;++i) {
        if (!actions[i] || !reinterpret_cast<bool(__thiscall*)(uintptr_t)>(observer.module+0x9a7030)(actions[i])) continue;
        if (i==10) return -1;
        // Without an amount the watcher refuses. Instalments are such a case, as in ATTILA.
        if ((i==6 || i==7) && read<int>(actions[i]+0x18)==1) gold=read<int>(actions[i]+0x14);
        if (used + 1 < sizeof(terms)) {
            int wrote = names[i]
                ? snprintf(terms + used, sizeof(terms) - used, "%s%s", used ? "," : "", names[i])
                : snprintf(terms + used, sizeof(terms) - used, "%sterm_%u", used ? "," : "", i);
            if (wrote > 0) {
                size_t avail = sizeof(terms) - 1 - used;
                used += static_cast<size_t>(wrote) < avail ? static_cast<size_t>(wrote) : avail;
            }
        }
    }
    if (!used) return -1;
    static unsigned sequence=0;
    snprintf(id,sizeof(id),"dip-%lu-%u",GetTickCount(),++sequence);
    snprintf(request,sizeof(request),
        "{\"request_id\":\"%s\",\"proposer\":\"%s\",\"recipient\":\"%s\",\"actions\":\"%s\","
        "\"offer_gold\":%d,\"demand_gold\":%d,\"recipient_treasury\":%d}\n",
        id,courts.player_key,courts.keys[rival],terms,gold<0 ? -gold : 0,gold>0 ? gold : 0,
        reinterpret_cast<int(__thiscall*)(uintptr_t)>(observer.module+0x7a0e30)(courts.factions[rival]+0x168));
    return ask_court(request,id,45000);
}

// A stock faction offered a free trade, pact or access deal to a court. The
// rules its model set for such offers answer at once, as in ATTILA. Returns -1
// for every other offer and if the rules leave it open: the model sees it later.
int stock_offer(uintptr_t neg) {
    auto from=read<uintptr_t>(neg+0x10), to=read<uintptr_t>(neg+0x14);
    unsigned rival=0, sender=0;
    while (rival<courts.count && courts.factions[rival]!=to) ++rival;
    while (sender<courts.stock_count && courts.stock[sender]!=from) ++sender;
    auto actions=read<uintptr_t*>(neg+0x514);
    auto n=read<unsigned>(neg+0x510);
    if (rival==courts.count || sender==courts.stock_count || courts.watched(from) || !actions || n>32) return -1;
    char terms[128]{}, id[48], request[512];
    size_t used=0;
    for (unsigned i=0;i<n;++i) {
        if (!actions[i] || !reinterpret_cast<bool(__thiscall*)(uintptr_t)>(observer.module+0x9a7030)(actions[i])) continue;
        auto name=i==0 ? "trade_agreement" : i==16 ? "non_aggression_pact" : i==1 || i==17 ? "military_access" : nullptr;
        if (!name) return -1;
        used+=snprintf(terms+used,sizeof(terms)-used,"%s%s",used ? "," : "",name);
    }
    if (!used) return -1;
    static unsigned sequence=0;
    snprintf(id,sizeof(id),"dip-pol-%lu-%u",GetTickCount(),++sequence);
    snprintf(request,sizeof(request),
        "{\"request_id\":\"%s\",\"proposer\":\"%s\",\"recipient\":\"%s\",\"actions\":\"%s\","
        "\"offer_gold\":0,\"demand_gold\":0,\"policy_only\":true}\n",
        id,courts.stock_keys[sender],courts.keys[rival],terms);
    return ask_court(request,id,250);
}

void __fastcall respond_to_rival(uintptr_t cai, uintptr_t, uintptr_t neg, int arg) {
    auto base=observer.module;
    int answer=player_offer(neg);
    if (answer<0 && courts.handles(neg)) answer=stock_offer(neg);
    if (answer>=0) {
        reinterpret_cast<void(__thiscall*)(uintptr_t)>(base+(answer ? 0x9e9e00 : 0x9eb600))(neg);
        return;
    }
    if (courts.handles(neg) && observer.count<128) {
        bool deferred=courts.watched(read<uintptr_t>(neg+0x14));
        if (deferred) deferred_offer=neg; else ++declined_outgoing;
        reinterpret_cast<void(__thiscall*)(uintptr_t)>(base+0x9eb600)(neg);
        deferred_offer=0;
        return;
    }
    reinterpret_cast<void(__thiscall*)(uintptr_t,uintptr_t,int)>(base+0x813a30)(cai,neg,arg);
}

// The stock AI combines the weak units of an army into fewer full ones if one
// of them needs more than a turn to replenish. It asks only here. Units of a
// court report no wait, so they stay as they are and replenish.
unsigned kept_apart=0;
int __fastcall turns_to_replenish(uintptr_t card, uintptr_t) {
    auto turns=reinterpret_cast<int(__thiscall*)(uintptr_t)>(observer.module+0x86de00)(card);
    if (turns<=1) return turns;
    __try {
        auto force=force_of(read<uintptr_t>(card+0xa8));
        auto units=force ? read<uintptr_t*>(force+0x450) : nullptr;
        for (unsigned i=0;units && i<read<unsigned>(force+0x44c);++i) {
            auto commander=read<uintptr_t>(read<uintptr_t>(units[i])+0x114);
            auto ch=commander ? read<uintptr_t>(commander) : 0;
            if (!ch) continue;
            if (courts.watched(read<uintptr_t>(read<uintptr_t>(ch+0x1dc)))) { ++kept_apart; return 0; }
            break;
        }
    } __except(EXCEPTION_EXECUTE_HANDLER) {}
    return turns;
}

// April 2026 x86 campaign thread only. The operand of these particular
// CALLs is aligned. Leave other builds and other mods' handlers untouched.
// No generated code or changes to the game files.
bool redirect(uintptr_t call, uintptr_t target, uintptr_t ours, bool enabled) {
    auto base=observer.module;
    if (!base || read<unsigned char>(base+call)!=0xe8) return false;
    auto destination=reinterpret_cast<volatile LONG*>(base+call+1);
    auto stock=LONG(target-(call+5));
    auto rival=LONG(ours-(base+call+5));
    auto expected=enabled ? stock : rival;
    auto desired=enabled ? rival : stock;
    if (*destination==desired) return true;
    if (*destination!=expected) return false;
    DWORD protection=0,ignored=0;
    auto operand=reinterpret_cast<void*>(base+call+1);
    if (!VirtualProtect(operand,4,PAGE_EXECUTE_READWRITE,&protection)) return false;
    LONG previous=InterlockedCompareExchange(destination,desired,expected);
    VirtualProtect(operand,4,protection,&ignored);
    FlushInstructionCache(GetCurrentProcess(),operand,4);
    return previous==expected;
}

bool court_response(bool enabled) {
    return redirect(0x9ecc2f,0x813a30,uintptr_t(&respond_to_rival),enabled) &&
        redirect(0xbc5653,0x86de00,uintptr_t(&turns_to_replenish),enabled);
}
}

extern "C" __declspec(dllexport) int diplomacy_events(void* L) {
    static const uintptr_t base=engine();
    if (!base) return 0;
    __try {
        auto model=object(base,L,1,"MODEL_SCRIPT_INTERFACE");
        auto op=reinterpret_cast<const char*(__cdecl*)(void*,int,size_t*)>(base+0xf4b9d0)(L,2,nullptr);
        if (!op || !model) return 0;
        auto& o=observer;
        char buf[8192]{};
        if (!strcmp(op,"watch")) {
            auto f=object(base,L,3,"FACTION_SCRIPT_INTERFACE");
            if (!f || read<unsigned char>(f+0x730) || courts.model!=model ||
                courts.count>=128 || !court_response(true)) return 0;
            auto key=reinterpret_cast<const char*(__cdecl*)(void*,int,size_t*)>(base+0xf4b9d0)(L,4,nullptr);
            if (!key || strlen(key)>=sizeof(courts.keys[0])) return 0;
            strcpy_s(courts.keys[courts.count],key);
            courts.factions[courts.count++]=f;
            strcpy_s(buf,"ok");
        } else if (!strcmp(op,"stock")) {
            auto f=object(base,L,3,"FACTION_SCRIPT_INTERFACE");
            auto key=reinterpret_cast<const char*(__cdecl*)(void*,int,size_t*)>(base+0xf4b9d0)(L,4,nullptr);
            if (!f || courts.model!=model || courts.stock_count>=256 ||
                !key || strlen(key)>=sizeof(courts.stock_keys[0])) return 0;
            strcpy_s(courts.stock_keys[courts.stock_count],key);
            courts.stock[courts.stock_count++]=f;
            strcpy_s(buf,"ok");
        } else if (!strcmp(op,"player")) {
            auto f=object(base,L,3,"FACTION_SCRIPT_INTERFACE");
            auto key=reinterpret_cast<const char*(__cdecl*)(void*,int,size_t*)>(base+0xf4b9d0)(L,4,nullptr);
            if (!f || !read<unsigned char>(f+0x730) || courts.model!=model ||
                !key || strlen(key)>=sizeof(courts.player_key)) return 0;
            strcpy_s(courts.player_key,key);
            courts.player=f;
            strcpy_s(buf,"ok");
        } else if (!strcmp(op,"id")) {
            auto f=object(base,L,3,"FACTION_SCRIPT_INTERFACE");
            if (!f) return 0;
            snprintf(buf,sizeof(buf),"%x",f);
        } else if (!strcmp(op,"declined")) {
            snprintf(buf,sizeof(buf),"%u",declined_outgoing);
        } else if (!strcmp(op,"kept_apart")) {
            snprintf(buf,sizeof(buf),"%u",kept_apart);
        } else if (!strcmp(op,"pop")) {
            size_t used=0;
            for (unsigned i=0;i<o.count;++i) {
                auto& r=o.reports[i];
                used+=snprintf(buf+used,sizeof(buf)-used,"%x:%x:%u:%d:%d,",r.from,r.to,r.mask,r.gold,r.outcome);
            }
            o.count=0;
        } else {
            auto bus=model+0x230;
            if (o.first!=uintptr_t(&o.tail) && read<uintptr_t>(o.first+8)!=bus) return 0;
            bool start=!strcmp(op,"start");
            if (!start && strcmp(op,"stop")) return 0;
            courts.count=0;
            courts.player=0;
            courts.stock_count=0;
            courts.model=start ? model : 0;
            if (o.module && !court_response(false)) return 0;
            if (start) {
                // A campaign may outlive its Lua VM.
                HMODULE keep;
                if (!GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS|GET_MODULE_HANDLE_EX_FLAG_PIN,
                    reinterpret_cast<LPCWSTR>(&o),&keep)) return 0;
                o.module=base;
            }
            reinterpret_cast<void(__thiscall*)(uintptr_t,DiplomacyObserver*)>(
                base+(start ? 0x26df80 : 0x217bf0))(bus,&o);
            o.count=0;
            strcpy_s(buf,"ok");
        }
        reinterpret_cast<void(__cdecl*)(void*,const char*)>(base+0xf4b2f0)(L,buf);
        return 1;
    } __except(EXCEPTION_EXECUTE_HANDLER) { return 0; }
}

// CCQ_CHANGE_MILITARY_FORCE_STANCE (828230) ends in this same call, but the
// script command is queued and discards the refusal. Returns 1, or 0 and the
// engine's code: 1 unknown stance, 2 the army cannot change stance now,
// 4 the stance is not allowed here or needs more movement than is left.
extern "C" __declspec(dllexport) int set_stance(void* L) {
    static const uintptr_t base=engine();
    if (!base) return 0;
    __try {
        auto ch=object(base,L,1,"CHARACTER_SCRIPT_INTERFACE");
        auto wanted=reinterpret_cast<const char*(__cdecl*)(void*,int,size_t*)>(base+0xf4b9d0)(L,2,nullptr);
        if (!ch || !wanted) return 0;
        auto faction=read<uintptr_t>(read<uintptr_t>(ch+0x1dc));
        if (!faction || read<unsigned char>(faction+0x730)) return 0;
        auto force=read<uintptr_t>(read<uintptr_t>(ch+0x1e4));
        auto manager=force ? read<uintptr_t>(force+0x490) : 0;
        if (!manager || !read<uintptr_t>(manager+0x18)) return 0;
        int index=0;
        while (index<10 && strcmp(read<const char*>(base+0x19a9744+4*index),wanted)) ++index;
        unsigned code=1;
        bool ok=index<10 && reinterpret_cast<bool(__thiscall*)(uintptr_t,int,unsigned*)>(
            base+0x986230)(manager,index,&code);
        auto push=reinterpret_cast<void(__cdecl*)(void*,float)>(base+0xf4b2d0);
        push(L,ok ? 1.0f : 0.0f);
        push(L,ok ? 0.0f : float(code));
        return 2;
    } __except(EXCEPTION_EXECUTE_HANDLER) { return 0; }
}
// Raw values behind action_points_remaining_percent (A11B10). The Lua getter
// divides these integers before multiplying by 100, so it only returns 0 or 100.
extern "C" __declspec(dllexport) int action_points(void* L) {
    static const uintptr_t base=engine();
    if (!base) return 0;
    __try {
        auto ch=object(base,L,1,"CHARACTER_SCRIPT_INTERFACE");
        if (!ch) return 0;
        auto table=read<uintptr_t>(ch);
        auto total=reinterpret_cast<int(__thiscall*)(uintptr_t)>(read<uintptr_t>(table+0x18))(ch);
        auto value=reinterpret_cast<int(__thiscall*)(uintptr_t,int)>(read<uintptr_t>(table+0x14))(ch,0);
        auto push=reinterpret_cast<void(__cdecl*)(void*,float)>(base+0xf4b2d0);
        push(L,float(value));
        push(L,float(total));
        return 2;
    } __except(EXCEPTION_EXECUTE_HANDLER) { return 0; }
}
// Recurring totals from the engine's last economic summary, as read by its
// own CND_*_REGULAR_INCOME and CND_*_REGULAR_EXPENDITURE conditions.
extern "C" __declspec(dllexport) int faction_finance(void* L) {
    static const uintptr_t base=engine();
    if (!base) return 0;
    __try {
        auto faction=object(base,L,1,"FACTION_SCRIPT_INTERFACE");
        if (!faction) return 0;
        auto summary=reinterpret_cast<uintptr_t(__thiscall*)(uintptr_t)>(base+0x79fc80)(faction+0x168);
        if (!summary) return 0;
        using Total=int(__thiscall*)(uintptr_t);
        auto income=reinterpret_cast<Total>(base+0x7a0b40)(summary);
        auto expenses=reinterpret_cast<Total>(base+0x7a0ae0)(summary);
        auto push=reinterpret_cast<void(__cdecl*)(void*,float)>(base+0xf4b2d0);
        push(L,float(income));
        push(L,float(expenses));
        return 2;
    } __except(EXCEPTION_EXECUTE_HANDLER) { return 0; }
}
// Same reciprocal route check as the trade action constructor. Unlike
// opening a temporary negotiation, this emits no diplomatic events.
extern "C" __declspec(dllexport) int trade_route(void* L) {
    static const uintptr_t base=engine();
    if (!base) return 0;
    __try {
        auto a=object(base,L,1,"FACTION_SCRIPT_INTERFACE");
        auto b=object(base,L,2,"FACTION_SCRIPT_INTERFACE");
        if (!a || !b || a==b) return 0;
        auto model=read<uintptr_t>(read<uintptr_t>(a+0x158)+0x58);
        if (!model || model!=read<uintptr_t>(read<uintptr_t>(b+0x158)+0x58)) return 0;
        auto manager=read<uintptr_t>(model+0x1bc4);
        auto route=reinterpret_cast<uintptr_t(__thiscall*)(uintptr_t,uintptr_t,uintptr_t)>(base+0x93ba70);
        if (!manager) return 0;
        bool connected=route(manager,a,b) && route(manager,b,a);
        reinterpret_cast<void(__cdecl*)(void*,float)>(base+0xf4b2d0)(L,connected ? 1.0f : 0.0f);
        return 1;
    } __except(EXCEPTION_EXECUTE_HANDLER) { return 0; }
}

// Ground type and land bridges of every campaign tile, in ATTILA's TWTERR01
// file format. The map objects match ATTILA's, except the type at +0x10.
// Movement classes come from the pack's pathfinding file, not from here.
extern "C" __declspec(dllexport) int terrain_map(void* L) {
    static const uintptr_t base=engine();
    if (!base) return 0;
    unsigned short* out=nullptr;
    HANDLE file=INVALID_HANDLE_VALUE;
    int result=0;
    __try {
        auto model=object(base,L,1,"MODEL_SCRIPT_INTERFACE");
        auto path=reinterpret_cast<const char*(__cdecl*)(void*,int,size_t*)>(base+0xf4b9d0)(L,2,nullptr);
        auto holder=model ? read<uintptr_t>(model+0x1b94) : 0;
        auto map=holder ? read<uintptr_t>(holder) : 0;
        if (!map || !path || read<unsigned>(map+0x28)!=1) __leave;
        auto theatre=read<uintptr_t>(read<uintptr_t>(map+0x2c));
        unsigned w=read<unsigned>(theatre+0x48), h=read<unsigned>(theatre+0x4c);
        auto tiles=read<const unsigned char*>(theatre+0x88);
        unsigned types=read<unsigned>(map+0x58), regions=read<unsigned>(map+8);
        auto type=read<uintptr_t*>(map+0x5c), region=read<uintptr_t*>(map+12);
        if (!tiles || !w || !h || w>4096 || h>4096 || !types || types>256 || regions>511) __leave;
        unsigned char kind[256];
        memset(kind,31,sizeof(kind));
        for (unsigned i=0;i<types;++i) {
            auto value=read<unsigned>(type[i]+0x10);
            if (value>15) __leave;
            kind[i]=(unsigned char)value;
        }
        out=static_cast<unsigned short*>(HeapAlloc(GetProcessHeap(),0,size_t(w)*h*2));
        if (!out) __leave;
        unsigned bridges=0;
        for (unsigned i=0;i<w*h;++i) {
            auto tile=tiles+8*size_t(i);
            unsigned ground=kind[tile[2]], area=*reinterpret_cast<const unsigned short*>(tile);
            unsigned r=area&0x1ff, a=area>>9;
            bool sea=ground>=12 && ground<=14, bridge=false;
            if (r<regions && a!=0x7f && a<read<unsigned>(region[r]+0x30))
                bridge=read<unsigned>(read<uintptr_t*>(region[r]+0x34)[a])==3;
            bridges+=bridge;
            out[i]=(unsigned short)(ground|(sea ? 0x40 : ground==8 || ground==15 ? 0 : 0x20)|(bridge ? 0x80 : 0));
        }
        file=CreateFileA(path,GENERIC_WRITE,0,nullptr,CREATE_ALWAYS,FILE_ATTRIBUTE_NORMAL,nullptr);
        if (file==INVALID_HANDLE_VALUE) __leave;
        unsigned header[9]{0,0,w,h,w,h,types,bridges,1};
        memcpy(header,"TWTERR01",8);
        DWORD wrote=0, size=w*h*2;
        if (!WriteFile(file,header,sizeof(header),&wrote,nullptr) || wrote!=sizeof(header) ||
            !WriteFile(file,out,size,&wrote,nullptr) || wrote!=size) __leave;
        auto push=reinterpret_cast<void(__cdecl*)(void*,float)>(base+0xf4b2d0);
        push(L,float(w)); push(L,float(h)); push(L,float(bridges));
        result=3;
    } __except(EXCEPTION_EXECUTE_HANDLER) { result=0; }
    if (file!=INVALID_HANDLE_VALUE) CloseHandle(file);
    if (out) HeapFree(GetProcessHeap(),0,out);
    return result;
}

// Relation of faction a towards b. With a term index: what scripts allow a to
// propose (0 all, 1 offer only, 2 accept only, 3 nothing). Without: 1 when b is
// a's overlord, 2 when a answers to somebody else, 0 when a is independent.
// "subjects" is what a's culture may take, "status" the treaty level.
extern "C" __declspec(dllexport) int relation(void* L) {
    static const uintptr_t base=engine();
    if (!base) return 0;
    __try {
        auto a=object(base,L,1,"FACTION_SCRIPT_INTERFACE");
        auto b=object(base,L,2,"FACTION_SCRIPT_INTERFACE");
        auto arg=reinterpret_cast<const char*(__cdecl*)(void*,int,size_t*)>(base+0xf4b9d0)(L,3,nullptr);
        if (!a || !b || a==b || !arg) return 0;
        int value;
        if (!strcmp(arg,"overlord")) {
            // Client states and satrapies keep their overlord in separate fields.
            auto client=read<uintptr_t>(a+0x790), vassal=read<uintptr_t>(a+0x794);
            value=!client && !vassal ? 0 : client==b || vassal==b ? 1 : 2;
        } else if (!strcmp(arg,"subjects")) {
            // Culture rule from game data: 1 client states, 2 satrapies.
            value=(read<unsigned char>(a+0x1044) ? 1 : 0)|(read<unsigned char>(a+0x1046) ? 2 : 0);
        } else if (!strcmp(arg,"status")) {
            auto pair=reinterpret_cast<uintptr_t(__thiscall*)(uintptr_t,uintptr_t)>(
                base+0x89dc40)(read<uintptr_t>(a+0x708),b);
            if (!pair) return 0;
            value=read<int>(read<uintptr_t>(pair+0x10)+0x14);
        } else {
            int term=atoi(arg);
            if (term<0 || term>27) return 0;
            auto pair=reinterpret_cast<uintptr_t(__thiscall*)(uintptr_t,uintptr_t)>(
                base+0x89dc40)(read<uintptr_t>(a+0x708),b);
            if (!pair) return 0;
            value=read<int>(pair+0x5c+4*term);
        }
        reinterpret_cast<void(__cdecl*)(void*,float)>(base+0xf4b2d0)(L,float(value));
        return 1;
    } __except(EXCEPTION_EXECUTE_HANDLER) { return 0; }
}

extern "C" __declspec(dllexport) int access_turns(void* L) {
    static const uintptr_t base=engine();
    if (!base) return 0;
    __try {
        auto a=object(base,L,1,"FACTION_SCRIPT_INTERFACE");
        auto b=object(base,L,2,"FACTION_SCRIPT_INTERFACE");
        if (!a || !b || a==b) return 0;
        auto get=reinterpret_cast<uintptr_t(__thiscall*)(uintptr_t,uintptr_t)>(base+0x89dc40);
        auto ab=get(read<uintptr_t>(a+0x708),b);
        auto ba=get(read<uintptr_t>(b+0x708),a);
        if (!ab || !ba) return 0;
        auto push=reinterpret_cast<void(__cdecl*)(void*,float)>(base+0xf4b2d0);
        // Rivals use the first treaty, the player's window the second.
        auto turns=[](uintptr_t side){ int n=read<int>(side+12); return float(n ? n : read<int>(side+0xf0)); };
        push(L,turns(ab));
        push(L,turns(ba));
        return 2;
    } __except(EXCEPTION_EXECUTE_HANDLER) { return 0; }
}

// The engine lapses treaties by calling these methods on the diplomacy
// manager of the cancelling faction: CCQ_DIPLOMACY_PROPOSE_BREAK_* actions
// (B9F480, B9A970, BA0940) and allies refusing a war (895790). They update
// both relations, attitudes and listeners. No negotiation is opened, so an
// established treaty never reaches the term builder.
extern "C" __declspec(dllexport) int cancel_treaty(void* L) {
    static const uintptr_t base=engine();
    if (!base) return 0;
    __try {
        auto model=object(base,L,1,"MODEL_SCRIPT_INTERFACE");
        auto a=object(base,L,2,"FACTION_SCRIPT_INTERFACE");
        auto b=object(base,L,3,"FACTION_SCRIPT_INTERFACE");
        auto kind=reinterpret_cast<const char*(__cdecl*)(void*,int,size_t*)>(base+0xf4b9d0)(L,4,nullptr);
        if (!model || !a || !b || a==b || !kind || read<unsigned char>(a+0x730) ||
            read<uintptr_t>(model+0x1bd4) || read<uintptr_t>(read<uintptr_t>(a+0x158)+0x58)!=model ||
            read<uintptr_t>(read<uintptr_t>(b+0x158)+0x58)!=model) return 0;
        auto manager=read<uintptr_t>(a+0x708), other=read<uintptr_t>(b+0x708);
        if (!manager || !other || read<uintptr_t>(manager)!=a || read<uintptr_t>(other)!=b) return 0;
        auto get=reinterpret_cast<uintptr_t(__thiscall*)(uintptr_t,uintptr_t)>(base+0x89dc40);
        auto ab=get(manager,b), ba=get(other,a);
        if (!ab || !ba) return 0;
        // Relation record type: 2 defensive, 3 military. The pact is a separate flag.
        bool pact=!strcmp(kind,"non_aggression_pact");
        unsigned type=!strcmp(kind,"defensive_alliance") ? 2 : !strcmp(kind,"military_alliance") ? 3 : 0;
        auto active=[&](uintptr_t relation) {
            return pact ? read<unsigned char>(relation+0xed)==1 :
                read<unsigned>(read<uintptr_t>(relation+0x10)+0x14)==type;
        };
        if ((!pact && !type) || !active(ab) || !active(ba)) return 0;
        reinterpret_cast<void(__thiscall*)(uintptr_t,uintptr_t,uintptr_t,int,int)>(
            base+(pact ? 0x896ae0 : type==2 ? 0x895dc0 : 0x895f70))(manager,b,0,0,0);
        ab=get(manager,b); ba=get(other,a);
        if (!ab || !ba || active(ab) || active(ba)) return 0;
        reinterpret_cast<void(__cdecl*)(void*,float)>(base+0xf4b2d0)(L,1);
        return 1;
    } __except(EXCEPTION_EXECUTE_HANDLER) { return 0; }
}
