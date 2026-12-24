# FAQ & Quick Fixes

### Do I need to pay for API keys?
**No.** The mod uses your existing **Antigravity (`agy`)**, **Codex (`codex`)**, or **Claude Code (`claude`)** login on your PC — or completely free local models through **Ollama**.

### How do I use local models (Ollama)?
1. Install **Ollama** from ollama.com, start it, and download a model, e.g. `ollama pull qwen3.5:9b`.
2. In **Settings / Advanced…** set **AI app** to `ollama` (click **Refresh models** if your models are not listed) and pick a model.
3. **Thinking `none`** is fastest (≈10 s per faction turn with a 9B model on an RTX 5070); `low`/`high` think first and can take minutes per turn.
- Bigger models play better but need more VRAM; models must fit your GPU to be reasonably fast.
- The Ollama app must be running while you play. **Check Preflight** tells you if it is not, or if a model is missing.
- **Ollama context** in Settings sets how much the model can read (32K recommended). The model stays loaded for the whole session so turns start instantly, and is freed from GPU memory when you stop.

### Does it work with mods?
Yes, for mods you enable in the ROME II launcher. Set **Game mods** to `launcher` in Settings, then click **Fix / Install Bridge**. The app reads your launcher choices and never changes them or the mod files. Load only saves made with the same mods. Divide et Impera is the large overhaul tested so far.

### What if Windows flags a file?
Keep protection enabled. A reputation warning can occur with a new unsigned download. If antivirus reports a threat, stop and report the exact filename, detection name and version to the author. Compare the ZIP SHA-256 with the published value. A matching hash confirms the download matches the release. It does not establish safety.

The native helper runs in ROME II and checks the engine version before enabling hooks. Source code is included in the separate source download.

### Turns feel slow — how do I make them faster?
- Watch **1–5 key neighbors** instead of dozens of factions.
- Use a fast model with **`low`** thinking (`gemini-4-hydrogen-low` or `gpt-5.4-mini`) for turn execution.
- Keep **Auto-answer simple offers** and **Plan strategy during my turn** **ON** in Settings.
- **Pre-plan while others play** shortens waits but usually costs extra tokens (the draft rarely matches the final turn), so it is off by default.

### The `F9` overlay won't appear on top of ROME II
Exclusive fullscreen hides desktop overlays:
1. Click **Borderless ROME II** in the **Diplomacy Chat** tab (**Borderless ROME II (for overlay)** in Settings is on by default).
2. Or set a different **Overlay hotkey** in Settings if `F9` is used by Steam/GeForce/OBS.

### ROME II closes while loading a campaign
Open Steam and sign in before clicking Play. Check that **Game mods** matches the mods the save was made with. After a crash the app first starts the game once without mods for about a minute to clear a warning, then loads your campaign.

### Where are technical / developer docs?
Architecture, modding internals, and testing docs live in the project repository under `docs/agents/`.
