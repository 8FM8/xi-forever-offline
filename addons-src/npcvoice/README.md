# npcvoice (Ashita v4 Addon)

Voices actual FINAL FANTASY XI game NPCs (quest givers, story cutscenes, Gate Guards, Moogles, shopkeepers) via `npc_voice.py` and local `Qwen3-TTS`.

## Usage
1. Ensure `Qwen3-TTS` is running on `http://127.0.0.1:8880` and `npc_voice.py` (or Squad Chat with TTS enabled) is running on port `54101`.
2. Load in Ashita: `/addon load npcvoice`.
3. Commands:
   - `/npcvoice on` / `/npcvoice off`
   - `/npcvoice mode all` (all NPC dialogue) or `/npcvoice mode named` (only explicit `Speaker : text` lines)
   - `/npcvoice coop on` (for co-op visitors receiving audio through Tailcat `VoiceReceiver`)
   - `/npcvoice test` (plays a test line as Cid)

Generated lines are cached on disk in `voice_cache/` so repeat quest/guard/cutscene lines play instantly with zero GPU cost.
