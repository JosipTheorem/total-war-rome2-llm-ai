# Getting Started

Give rival factions in **Total War: ROME II** AI rulers, and talk to them in game with **`F9`**. You play your own faction as usual.

---

## What You Need

1. **Windows 10 / 11** and the **Steam copy of *Total War: ROME II***
2. **One AI app already signed in on your PC:**
   - **Antigravity (`agy`)**, **Codex (`codex`)** or **Claude Code (`claude`)**. They use your existing subscription. No API key is needed.
   - **Player2** desktop app (free account with daily credits).
   - **or Ollama** with a downloaded model (free, runs on your own GPU, see the FAQ)

---

## Setup

1. Start Steam and sign in. Unzip the release into a new folder and open **`ROME II LLM AI.exe`**.
   *(From source: `python attila_llm_ai.py`.)*
2. With ROME II closed, click **Set up** once (**Fix / Install Bridge** in Advanced).

---

## How to Play

The launcher opens in **Simple** mode: pick your **AI app**, how many rivals you want (3 biggest nearby by default, or click **I choose…**), and their personality style (**Mixed** of the 5 built-in styles by default), then click the big button. Switch to **Advanced** (top right) for custom faction rosters, per-faction models/personalities, saved profiles, prompt editor, and all tuning settings.

### Option A: Launch from the app
1. Pick your **Save**, or one of the new campaigns.
2. Pick **1 to 5 rival factions** for the AI.
3. Click **Play (Launch ROME II)**. The app loads a copy of the save, so your original stays as it was.
   Prefer a save you made during your own turn. The game writes its autosave as you end the turn, so rivals may already be moving when it loads and can play that one turn on their own.

### Option B: Attach to an open campaign
Use this for a campaign that was started with **Play** and is still open. The bridge has to be loaded when the game starts, so a campaign started from Steam cannot be attached.

1. Click **Scan Running Game**.
2. Pick the rivals, then click **Attach to Running Game**.

### Playing with mods
1. Enable your mods in the ROME II launcher, as usual.
2. In Simple mode there is nothing to choose. In Advanced, set **Game mods** to `launcher` in Settings.
3. Click **Set up** (**Fix / Install Bridge** in Advanced). Do this again whenever you change mods.
4. Pick a save made with the same mods, or start a new campaign.

Unit prices, buildings, maps and faction names are then read from your mods. Rivals recruit and raise armies through the game's own rules, so the mod's prices and limits still apply.

> [!TIP]
> Start with **1 to 5 neighbouring rivals** so turns stay fast.

---

**Next:** [User Guide](USER_GUIDE.md) · [FAQ](FAQ.md)
