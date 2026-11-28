---
name: papercraft-video-factory
description: Engenharia reversa, clonagem de ritmo e produção individual ou em massa de vídeos estilo Papercraft Stop-Motion (colagem artesanal em papel 300g Canson, 12 fps "em dois", conversão de foto real em boneco articulado cantando, tocando instrumentos e dançando sincronizado à música). Use sempre que o usuário quiser criar vídeos de colagem/papercraft, transformar fotos reais em bonecos de papel animados, clonar vídeos musicais/animados com `rea-video` ou produzir lotes de vídeos em massa no `rea-video-studio`.
---

# Papercraft Video Factory (`rea-video` + Stop-Motion 2.5D + Lote em Massa)

Esta skill consolida toda a arquitetura estética, forense e de automação do **CLONE VIDEO LAB** (`clone-video-lab`).

## 1. Aprendizados Técnicos & Regras de Ouro (Windows + Estética)

1. **Execução do `rea-video` em máquinas com pouca RAM livre (< 5 GB):**
   - A separação ONNX (`UVR-MDX-NET`) em paralelo com `rapidocr` pode causar `bad allocation` ou lentidão em CPU.
   - Use `--no-stems --no-asr --no-speakers --no-ocr` para decompor em ~40s e faça a leitura de letras acentuadas em português + revisão dos planos diretamente com a visão multimodal do agente (`rea-video survey` -> `rea-video decompose` -> `rea-video review` -> `rea-video apply-review`).
2. **Assinatura Visual Autêntica de *Papercraft Stop-Motion*:**
   - **Nunca** entregue vetores geométricos lisos ou movimento senoidal contínuo a 60 fps.
   - Aplique sempre os **7 pilares artesanais**:
     1. **Fibra física Canson 300g** (`feTurbulence` + iluminação difusa / grão de celulose);
     2. **Borda branca-creme *die-cut* (`#faf4e8`)** + recorte poligonal facetado de tesoura;
     3. **Sombras direcionais por distância Z** (`filter: drop-shadow()`, nunca `box-shadow` em recortes) + oclusão de contato no tapete de feltro costurado + *tilt-shift* macro;
     4. **Cadência "em dois" (`10–12 fps` dentro de `24 fps`)** + micro-vibração determinística quadro a quadro (*paper boil*) + leve pêndulo nos cartões de letra pendurados por barbante;
     5. ***Replacement Animation***: troca discreta entre 5 recortes de boca de papel (`fechada`, `meia`, `AH`, `OH`, `sorriso`) e olhos (`normal`, `piscada`, `> <`) em vez de deformar elipses;
     6. **Detalhes físicos opcionais (*Maquete Rústica*)**: bailarinas de latão nas juntas, fita crepe, pregadores de madeira e telhado ondulado;
     7. **Sincronia Musical FFT**: graves (`40–180 Hz`) guiam pulo, flexão de joelhos, pés e cortes; médios/voz (`240–2800 Hz`) guiam a troca de bocas recortadas.

## 2. Ferramentas Prontas no Estúdio (`clone-video-lab`)

| Ferramenta | Caminho | O que faz |
|---|---|---|
| **Control Center (Web + API)** | `studio_server.py` + `app/index.html` | Estúdio completo estilo Broadcast Control Center com scopes em tempo real, Media Pool, DAG, Batch Matrix, RVM GPU e exportação EDL. |
| **Estúdio Papercraft Pro 2.5D** | `examples/estudio_papercraft_pro.html` | Palco 2.5D com 6 planos Z, arco de iluminação, foto real → boneco articulado e renderização 1080p via Chrome Headless CDP. |
| **Foto Real → PNG Papercraft** | `scripts/photo_to_papercraft.py` | Detecta rosto/landmarks (YuNet ONNX + GrabCut), aplica quantização CIE LAB Canson 300g, traço carvão e borda creme `#faf4e8`. |
| **Renderizador Unitário 1080p** | `scripts/render_papercraft_mp4.py` | Gera MP4 `1080x1920` (`24 fps` com cadência `12 fps`) cantando, tocando (`acoustic`, `electric`, `solo`) e dançando no BPM da referência. |
| **Despachante Multi-Motor & GPU** | `scripts/vollare_dispatch.py` | Motores `clone_impacto` e `desenho_tinta_retro` (*Tinta & Pino*), recorte de pessoa em vídeo (`RVM ONNX`) e *lip-sync* fonético PT-BR (`Silero VAD`). |
| **Fábrica em Massa (CLI)** | `scripts/batch_papercraft.py` | Lê um manifesto YAML (`jobs/*.yaml`) e renderiza dezenas de vídeos em lote com relatório `batch_report.md`. |

## 3. Fluxos Rápidos

### A. Iniciar o CLONE VIDEO LAB (Control Center)
```powershell
.\scripts\start-clone-video-lab.ps1
# Abre em http://127.0.0.1:8795
```

### B. Transformar 1 Foto Real + Música em Vídeo MP4 (CLI)
```powershell
.\.venv\Scripts\python.exe scripts\render_papercraft_mp4.py `
  --photo assets\pessoa.jpg `
  --audio inbox\musica.mp3 `
  --breakdown out\abandadepapel\breakdown.json `
  --instrument solo `
  --duration 15 `
  --title "Meu Clipe Papercraft" `
  -o remakes\meu_clipe.mp4
```

### C. Clonar & Produzir Vídeos em Massa (Lote YAML)
1. Crie ou edite um manifesto em `jobs/meu_lote.yaml` (baseado em `jobs/batch_example.yaml`).
2. Execute:
```powershell
.\.venv\Scripts\python.exe scripts\batch_papercraft.py jobs\meu_lote.yaml
```
3. Entregue a pasta `remakes/<batch_name>/` e o resumo `batch_report.md`.
