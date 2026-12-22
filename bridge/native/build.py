"""Compile the ROME II Lua extension directly with x86 MSVC and the Windows SDK."""
from pathlib import Path
import os
import subprocess

HERE = Path(__file__).resolve().parent


def build():
    root = Path(os.environ["ProgramFiles(x86)"])
    vs = subprocess.check_output([
        root / "Microsoft Visual Studio/Installer/vswhere.exe", "-latest", "-products", "*",
        "-requires", "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-property", "installationPath"
    ], text=True).strip()
    vc = max((Path(vs) / "VC/Tools/MSVC").iterdir())
    sdk = root / "Windows Kits/10"
    headers = max((sdk / "Include").glob("10.*"))
    libs = sdk / "Lib" / headers.name
    out = HERE / "build"
    out.mkdir(exist_ok=True)
    subprocess.run([
        vc / "bin/Hostx64/x86/cl.exe", "/nologo", "/LD", "/MT", "/O2", "/W4", "/WX",
        "/I", vc / "include", "/I", headers / "shared", "/I", headers / "um", "/I", headers / "ucrt",
        HERE / "rome2.cpp", "/link", "/Brepro", f"/LIBPATH:{vc / 'lib/x86'}",
        f"/LIBPATH:{libs / 'ucrt/x86'}", f"/LIBPATH:{libs / 'um/x86'}",
        "kernel32.lib", "bcrypt.lib", "/OUT:rome2.dll"
    ], cwd=out, check=True)


if __name__ == "__main__":
    build()
