#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <bcrypt.h>
#include <cstdint>
#include <cstdio>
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
uintptr_t object(uintptr_t base, void* L, int index, uintptr_t vtable) {
    auto type = reinterpret_cast<int(__cdecl*)(void*,int)>(base + 0xf4bb50);
    auto userdata = reinterpret_cast<uintptr_t(__cdecl*)(void*,int)>(base + 0xf4bb20);
    if (type(L, index) != 7) return 0;
    auto wrapper = read<uintptr_t>(userdata(L, index));
    if (!wrapper || read<uintptr_t>(wrapper) != base + vtable) return 0;
    return read<uintptr_t>(wrapper + 8);
}
}

extern "C" __declspec(dllexport) int building_health(void* L) {
    static const uintptr_t base = engine();
    if (!base) return 0;
    __try {
        // slot:building (A12F40), instant_set_building_health_percent (8BD250)
        auto building = object(base, L, 1, 0x17f781c);
        if (!building) return 0;
        float hp = read<float>(building + 0x18);
        float max_hp = read<float>(building + 0x1c);
        if (!(max_hp > 0 && hp >= 0 && hp <= max_hp)) return 0;
        auto push = reinterpret_cast<void(__cdecl*)(void*,float)>(base + 0xf4b2d0);
        push(L, 100.0f * (hp / max_hp));
        return 1;
    } __except(EXCEPTION_EXECUTE_HANDLER) { return 0; }
}
