# AGENTS.md — Rea-Video & Papercraft Stop-Motion Factory

1. **Engenharia Reversa de Vídeo:** leia `.agents/skills/rea-video/SKILL.md`. Em máquinas Windows com pouca RAM livre, use `rea-video survey` + `rea-video decompose --lang en --no-ocr --no-stems --no-asr --no-speakers` + revisão visual (`review` / `apply-review`).
2. **Papercraft Stop-Motion & Lote em Massa:** leia `.agents/skills/papercraft-video-factory/SKILL.md`.
   - Foto real → PNG Papercraft: `.\.venv\Scripts\python.exe scripts\photo_to_papercraft.py <foto> -o assets/<nome>.png`
   - Vídeo único MP4: `.\.venv\Scripts\python.exe scripts\render_papercraft_mp4.py --photo <foto> --audio <musica> --breakdown out/<ref>/breakdown.json -o remakes/<saida>.mp4`
   - Produção em massa: `.\.venv\Scripts\python.exe scripts\batch_papercraft.py jobs/<lote>.yaml`
3. **Estética Obrigatória:** 12 fps "em dois", grão Canson 300g, borda creme die-cut `#faf4e8`, sombras por camada Z, 5 bocas recortadas sincronizadas à voz e dança sincronizada aos graves.
