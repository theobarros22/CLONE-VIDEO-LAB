# Estúdio Especialista em Colagem, Papercraft Stop-Motion & Clonagem em Massa (`rea-video-studio`)

Este repositório une a engenharia reversa plano a plano do [`JuneYaooo/rea-video`](https://github.com/JuneYaooo/rea-video) com nossa **Fábrica de Vídeos Papercraft Stop-Motion** para analisar referências, transformar fotos reais em bonecos de papel articulados e criar/clonar vídeos individualmente ou **em massa**.

## Skills Obrigatórias do Espaço

1. **`rea-video`** (`.agents/skills/rea-video/SKILL.md`): leia sempre que o usuário pedir análise forense, decupagem plano a plano, detecção de IA vs real ou plano de remake multimodelo.
2. **`papercraft-video-factory`** (`.agents/skills/papercraft-video-factory/SKILL.md`): leia sempre que o usuário quiser:
   - Transformar **fotos reais** em bonecos/cenários **Papercraft Stop-Motion** (Canson 300g, borda branca *die-cut*, 12 fps "em dois", 5 bocas recortadas, pinos/fita crepe);
   - Animar personagens **cantando, tocando instrumentos (`acoustic`, `electric`, `solo`) e dançando** sincronizados à música;
   - **Clonar cortes e produzir vídeos em massa** via `scripts/batch_papercraft.py` e manifestos em `jobs/*.yaml`.

## Aprendizados Consolidados de Execução

- **Otimização de Memória (Windows):** quando a RAM livre estiver abaixo de ~5 GB, rode `rea-video decompose <video> -o out/<nome> --lang en --no-ocr --no-stems --no-asr --no-speakers` após `rea-video survey`, complementando textos em português e revisão de planos via inspeção visual (`rea-video review` → `rea-video apply-review`).
- **Padrão Estético Obrigatório (Papercraft):** sempre manter cadência `10–12 fps` ("em dois") dentro de `24 fps`, textura de fibra de papel, borda creme *die-cut* (`#faf4e8`), sombras `drop-shadow` direcionais por plano Z, micro-vibração *paper boil* e troca discreta de recortes de boca/olhos (nunca vetor liso 60 fps).
- **Segurança & Direitos:** nunca versionar `.env`; nunca rodar geração paga sem `--dry-run` e confirmação; orientar sobre licenciamento de trilhas comerciais.

## Estrutura do Estúdio

- `inbox/` — Vídeos de referência e músicas de entrada
- `assets/` — Fotos reais (pessoas, produtos, capas) e recortes PNG gerados
- `jobs/` — Manifestos YAML/JSON para **clonagem e criação de vídeos em massa**
- `out/` — Pacotes `VIDEO.md`, `breakdown.json` e relatórios `report.html` do `rea-video`
- `remakes/` — Vídeos `.mp4` finais e lotes renderizados (`remakes/<lote>/batch_report.md`)
- `examples/paper_stage_demo.html` — Estúdio visual interativo 2.5D no navegador
- `scripts/`
  - `photo_to_papercraft.py` — Foto real → PNG recortado estilo cartolina 300g
  - `render_papercraft_mp4.py` — Renderizador MP4 9:16 sincronizado à música e cortes do `breakdown.json`
  - `batch_papercraft.py` — Fábrica em lote para dezenas de vídeos de uma vez
  - `rea.ps1` / `update-rea-video.ps1` — Utilitários da CLI `rea-video`
