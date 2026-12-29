# User Guide

Quick tour of the launcher, in-game **`F9` Diplomacy Overlay**, and key settings.

---

## Simple Mode & The 4 Tabs

- **Simple mode (default):** Pick your AI app, rival count (automatically selects the biggest factions near you and replaces eliminated ones), or click **I choose…** to pick exact factions, plus a personality style (**Mixed**, **Conquerors**, **Tricksters**, **Bastions**, **Diplomats**, **Warlords**).
- **Advanced mode (top right):** Full controls across 4 tabs:
  - **Play:** Pick a save or new campaign (or **Scan Running Game**), add **1–5 rival factions**, customize their AI/personality, and hit **Play** or **Attach**.
  - **Prompts:** Edit any of the 5 built-in personalities, or write your own custom prompts.
  - **Campaign Feed:** Live log of what AI rulers decided each turn (armies, buildings, war, diplomacy).
  - **Diplomacy Chat:** Message any AI ruler directly — send peace offers, alliances, trade requests, threats, or roleplay.

---

## In-Game Diplomacy Overlay (`F9`)

Talk to AI rulers without alt-tabbing out of the game:

- Press **`F9`** anytime during a campaign to pop open the **Diplomatic Court** overlay on top of ROME II.
- Press **`F9`**, **`Escape`**, or **`×`** to close it and jump straight back into ROME II.
- **Not showing over the game?** Run ROME II in windowed/borderless mode — click **Borderless ROME II** in the **Diplomacy Chat** tab (**Borderless ROME II (for overlay)** in Settings does this automatically and is on by default).
- **Change hotkey:** Open **Settings / Advanced… → Overlay hotkey** (`F9`, `F10`, `F11`, `Ctrl+Shift+D`, `Ctrl+Shift+C`, `Alt+C`, or `Off`).

---

## Key Settings (*Settings / Advanced…*)

Hover any **ⓘ** in Settings for a one-line explanation. The defaults are good for most campaigns.

| Setting | What It Does | Default |
|---|---|---|
| **Default AI for factions** (AI app, Model, Thinking) | Speed vs. smartness. Fast models + `low` thinking keep turns quick. `player2` uses the Player2 app's selected model; `ollama` runs free local models (thinking `none` is fastest). | `agy` · `gemini-helium-low` · `low` |
| **Ollama context** | Ollama only: how many tokens the local model reads at once (fixed, so the model is not reloaded between turns). 32K fits every measured turn prompt; 64K/128K need more VRAM. | 32K |
| **Strategic plan** + **Plan strategy during my turn** | A deeper big-picture plan every few turns, computed while *you* play. | `Every 3 turns` · ON |
| **Large empires** | `auto`: one AI runs everything, from 12 regions it switches to `hybrid` (AI runs border/crisis provinces, ROME II the calm interior). `council` runs an Emperor + governors and uses **many** more tokens — only when picked explicitly. | `auto` |
| **Construction** | `llm`: the AI chooses buildings, repairs and demolitions. `native`: the game's own AI keeps building in the LLM factions' cities; the LLM skips construction and runs armies, recruitment, wars and diplomacy (smaller prompts). Works with every Large empires mode. | `llm` |
| **Background planning** | Enabled by default: AI factions draft their turns in the background (starting while you play) and adjust changed fronts in parallel when their turn arrives, cutting End Turn wait times significantly. | ON (`early`) |
| **Usage-limit fallback** | If an AI provider hits its quota or usage limit, the launcher shows a clear pause notice and ROME II's own AI plays those factions safely until the limit resets. | ON |
| **Auto-answer simple offers** | Free trade / non-aggression / access offers answered by rules, without calling the AI. | ON |
| **Game mods** | `vanilla`: only the AI bridge. `launcher`: the mods enabled in the ROME II launcher. Click **Fix / Install Bridge** after a change. Simple mode always uses `launcher`. | `vanilla` |
| **Back up the save first** | Makes an extra copy of the chosen save in the profile folder. The app always backs up the chosen save, the autosave and the quick save before launching, and keeps the last 5 of those. | ON |
| **Borderless ROME II (for overlay)** | Lets the `F9` overlay appear over the game. | ON |
| **Memory & chat limits…** | How much each faction remembers (turn history, milestones, lessons, notes, battles) and how much chat goes into prompts. Higher = more tokens. | 10 · 15 · 8 · 8 · 8 · 8 rounds · 2 turns |

> [!NOTE]
> **Save & Reload Safe:** If you reload an earlier turn's save, each AI faction's memory automatically rewinds to match that turn.

---

## Uninstall

1. Close ROME II and ROME II LLM AI.
2. Open **Uninstall.exe**. Select **Keep my faction profiles, custom prompts and AI campaign memory** if you want to keep those files. To remove only the bridge, use **Settings / Advanced / Uninstall Bridge** in the app.
3. Click **Uninstall**, confirm, then click **Finish**. Saves are left alone.
4. Delete the extracted program folder.
