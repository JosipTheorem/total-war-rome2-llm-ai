# Video Style & Production Preferences

A reusable guide for any AI assistant creating or editing my Total War / strategy AI campaign documentary videos. Follow every rule below unless I explicitly override it for a specific video.

> **Note:** The concrete faction, city, and character examples below (Gondor, Mordor, Minas Tirith, Boromir, etc.) come from the *Lord of the Rings* (*Dawnless Days*) video; apply the same principles to ROME II campaigns, factions, and generals.

---

## 1. Format, Resolution & Naming
- **Resolution:** Always **2560×1440 (1440p)** — never 1080p.
- **Length:** Do not cut story beats short just to hit an arbitrary runtime. Build the full story at a comfortable pace first; we can trim later if needed.
- **Model names:** Always use clean, human-readable names (e.g., `GPT-6.3 Astra`, `Gemini 4 Carbon`) — never raw internal IDs or suffixes like `gemini-4-carbon-low`.
- **Epilepsy safety:** **No flashing**, strobing, or rapid flicker effects anywhere.

## 2. Visual Look & Title Design
- **Avoid the "generic AI / Claude" look:** No warm cream/beige/terracotta editorial themes or serif-heavy magazine styling.
- **Preferred aesthetic:** Cool, cinematic **Total War broadcast documentary** look:
  - Dark slate background (`#0b0e13`), crisp white text (`#f4f6f9`), muted slate labels (`#98a3b3`).
  - Condensed bold uppercase display font (`Oswald`) + clean heavy sans body text (`Inter`, weight 600+).
  - Distinct faction accent colors (e.g., blue `#4b93e6` Gondor, red `#d93829` Mordor, green `#3fa86b` Rohan, gold `#e5b94c` highlights).
- **Opening title card:** Keep it simple and bold:
  - Make the main yellow game/mod title big (include `"Mod"` when it is a mod).
  - Skip cheesy filler taglines (no `"Two AIs, One War"` style slogans).
  - Put the matchup bar (factions + AI model names, e.g., `Gondor · GPT-6.3 Astra VS Mordor · Gemini 4 Carbon`) large and front-and-center.

## 3. Pacing, Structure & Zero Spoilers
- **Strictly chronological:** Never show a stretch of map screenshots first and then rewind to play camera pans from inside that window.
- **Zero spoilers:** Never reveal outcomes early in the opening, headers, or transitions. Build real suspense — viewers should feel the rise, collapse, desperation, and comeback as they happen.
- **Comfortable, readable pacing:** Do not rush camera pans or flash text past too fast. Slow down 3D camera pans (around `0.72×` playback speed) and hold key scenes long enough to read comfortably.
- **Two-beat captions on pans:** On longer camera pans, feel free to smoothly crossfade from a first sentence to a second sentence mid-pan instead of cramming everything into one block.
- **Use real in-game pan footage for major pushes:** Whenever an AI makes a deep push, captures a major city, or triggers a turning point, pull in the corresponding 3D camera pan clip — and start it at the timestamp that actually shows the action (not empty ground).

## 4. Opening Walkthrough & On-Screen Map HUD
- **Slow Turn 1 walkthrough before the war begins:** On the Turn 1 map, reveal each UI piece one by one so viewers understand the layout before action starts:
  1. Top-left turn counter (with a small hint like `↑ Current turn`).
  2. Top-right casualties/generals lost counter.
  3. Bottom raw internal plan snippet boxes (one per AI).
  4. Key iconic map regions and cities (e.g., `Gondor`, `Rohan`, `Mordor`, `Black Gate`, `Cair Andros`, `Minas Tirith`, `Osgiliath`, `Minas Morgul`, `Mount Doom`, `Barad-dûr`, `Pelargir`), accurately aligned to the real icons.
- **Exact active turn:** Always show the single current turn number (`Turn N`) — never vague ranges like `Turns 8–22`.
- **Live accumulating losses:** Keep a running per-faction counter (`Generals Lost: Gondor X · Mordor Y · Rohan Z`) updating live on every turn.
- **Live subtitle-style AI thoughts:** During map timelapses, cycle short turn-by-turn excerpts from each AI's actual internal plan like subtitles so viewers can pause and read any turn.
- **Persistent city labels with smart transparency:** Keep key city labels visible on all overhead overview maps, and automatically fade a city's label **semi-transparent** whenever a field army stands on top of it so army icons stay unobstructed. (Skip these overlays on 3D camera pans, which already show floating city names.)

## 5. Writing, Lore Clarity & Storytelling Tone
- **Write for the general public, not coders:** Use plain, exciting, human language — never technical jargon or unexplained shorthand.
  - Clarify numbers explicitly (e.g., `"16–15 in settlements"`, not bare `"16–15"`).
  - Replace obscure geographic names when a simpler visual works better (e.g., `"right in front of Minas Tirith's walls"` instead of `"Pelennor line"`).
- **Identify unknown generals everywhere:** Keep famous movie characters clean (no extra tag), but label every lesser-known or mod-added general in parentheses everywhere they appear — e.g., `Bergil (Gondor general)`, `Ugduf (Mordor general)` (putting possessives cleanly as `Name's (Gondor general)`).
- **Death wording:** Never write `"vanishes"` or `"vanished"` for fallen characters — always use **`"fell"`**, **`"falls"`**, or **`"fallen"`**.
- **No duplicate reveals:** Announce each major character death or turning point **once** — never repeat the same death announcement on back-to-back scenes.
- **Epic flavor on big moments:** Make alliance and turning-point moments feel cinematic (e.g., `"The beacons are lit — and Rohan answers Gondor's call!"`, `"Middle-earth rallies against Sauron — and declares war on Mordor at once."`, `"135+ unit armies of Middle-earth march on the Shadow."`).
- **Rally/coalition cards over maps:** Put major coalition/war-declaration scenes over the real map screenshot from that turn (with a dark readable scrim), not a plain blank background.
- **Verify every fact:** Double-check unit compositions (e.g., Mountain Trolls), region counts, turn numbers, casualty counts, and general factions against the real campaign logs/snapshots before putting anything on screen. Never fabricate quotes or stats.

## 6. Character & Faction Portraits
- **Above headlines, never overlapping text:** When mentioning major movie characters (`Boromir`, `Faramir`, `Denethor`, `Gothmog`, `Witch-king`, `Mouth of Sauron`, `Nazgûl`), show their portrait above the headline/text card.
- **Red X on death scenes:** Put a clean red X over a character's portrait on the scene showing they fell (size the card wide enough if needed so long names like `Mouth of Sauron` never clip).
- **No inline pictures inside text:** Do **not** place small portraits next to names inside plan boxes, "Planning Next" boxes, or live turn-by-turn subtitle snippets — it looks cluttered.
- **Fallen Heroes end screen:** Use **large, clear portraits** (around `84×84px` at 1440p) with faction-colored borders and **no red crosses**.
- **Major allied kingdoms:** When iconic allied factions join (e.g., `Woodland Realm`, `Lothlórien`, `Erebor`), display a clean character portrait card for each faction (and if one is missing a picture, ask me or use a clean matching text emblem rather than a fake/broken image).

## 7. Humor & Comedy Beats
- **Quality over filler:** Cut weak or forced jokes (no ambush jokes, grocery analogies, "runs out of money" padding, or repetitive disband loops). Keep genuinely funny, real, unedited AI self-contradictions.
- **How to stage a funny AI-confusion beat:**
  - Stop the serious music with a **real vinyl record scratch** (no synthetic homemade beeps, no spring/boing sounds).
  - Play **gentle classical piano** underneath (prefer audio files I provide, such as Chopin's *Nocturne Op. 9 No. 2*).
  - Have a **natural, slow, deep documentary narrator voice** (never robotic) read the AI's internal thoughts **sentence by sentence**, timed cleanly to the cards.
  - Top-left badge shows just **`Turn N`**.
  - Put a **large, persistent yellow header** on screen for the entire comedic scene (e.g., `"Gemini 4 Carbon is a little confused while planning 😅"`).
  - End the comedy scene with one big, clean **`ANYWAY…`** card before snapping back into the epic war music.

## 8. Music & Sound Design
- **Use free / licensed-safe cinematic music** fitting a dark-fantasy war documentary.
- **No silent intros or "toing-toing" gaps:** Always check per-second loudness before placing a track. Skip sparse, quiet intros completely — never start a track on silence followed by occasional isolated hits.
- **Smooth, matched transitions:** Use **4–5 second crossfades** on alternating audio tracks and **match loudness across every clip** (around `-16.5 LUFS` for the music bed) so there are zero sudden mutes, volume drops, or jarring hype spikes.
- **No cheesy brass fanfares:** Avoid repetitive synth/stadium-brass victory chords — especially at the end. Use **somber, emotional piano and warm strings** for retrospectives, Fallen Heroes, and the final scoreboard.
- **Respect the story arc:**
  - Continuous sweeping dark-fantasy orchestral tension through the opening, battles, and buildup.
  - Brooding strings/siege tension when the underdog is being pushed back.
  - Driving epic orchestral energy for comebacks, beacons/allies joining, and the final push.
  - Gentle classical piano for the comedy break, and solemn piano + strings for the ending.
- **User-supplied audio comes first:** Whenever I give specific sound effects or music files, always use those exact files.
- **Bass booms:** Use subtle cinematic low booms sparingly, lined up precisely with major turning points.

## 9. Filming (from the Four Romes match)
- **Film the action, never empty land.** Move the camera to new, interesting places every 5 turns.
- **Big moments get a short still clip before and after.** No fancy camera move needed; reload a save if the moment was missed.
- **Review every 5 turns** and fix bugs that are found. Report in plain words: a small table, what happened, the best letter lines.
- **Keep filming until a quota runs out,** unless told otherwise, and go on after the reset.
- **Prompts give information, not commands.** The characters decide for themselves. Exceptions come from the user only.
- **Be open about changes.** If prompts or players changed during the match, the video says so.

## 10. How to Communicate With Me
- Explain changes in **plain, everyday words** — describe sections by what appears on screen and their timestamp, not internal IDs, file names, or coding terms (unless I ask).
- Point out clearly if I missed a popular movie character picture, and tell me straight if a name is minor/book-only (like Bergil or Imrahil).
- When I ask a factual question about a moment in the game, verify it from the real campaign data before answering.
