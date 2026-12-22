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


uintptr_t engine() {
    HMODULE mod = GetModuleHandleW(L"empire.retail.dll");
    wchar_t path[MAX_PATH];
    char digest[65], error[128];
    DWORD size = mod ? GetModuleFileNameW(mod, path, MAX_PATH) : 0;
    if (!size || size >= MAX_PATH || !ComputeFileSha256W(path, digest, error, sizeof(error))
        || strcmp(digest, "07cb2215b80591224a5f8889963344d560492f09c4d22696c988b957ca49b2b7"))
        return 0;
    return reinterpret_cast<uintptr_t>(mod);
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
        if (!project && key && !strcmp(key, "@repair")) {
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
        if (project) snprintf(result, sizeof(result), "@%u", read<unsigned>(project + 0x14));
        push(L, result);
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
    if (!compatible(src,dst) || !compatible(dst,src) ||
        !capacity(src,exchange+4,exchange+1) || !capacity(dst,exchange+1,exchange+4) ||
        !agents(src,exchange+3,exchange) || !agents(dst,exchange,exchange+3)) return false;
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
