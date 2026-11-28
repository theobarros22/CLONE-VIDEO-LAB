# CLONE VIDEO LAB â—† Control Center

EstÃºdio local *Broadcast Control Center* para **engenharia reversa forense de vÃ­deos virais**, **conversÃ£o de fotos e vÃ­deos reais em bonecos articulados (Identity Lock)** e **criaÃ§Ã£o/clonagem de vÃ­deos em massa em Full HD (`1080Ã—1920`)**.

Une a decupagem plano a plano do [`JuneYaooo/rea-video`](https://github.com/JuneYaooo/rea-video) a mÃºltiplos motores determinÃ­sticos de renderizaÃ§Ã£o, *scopes* de vÃ­deo em tempo real e controle de qualidade broadcast (`-14.0 LUFS` / True-Peak).

---

## Principais Recursos

- **Broadcast Control Center Web (`app/index.html` + `studio_server.py`)**
  - **Program Monitor `9:16` + Modo ComparaÃ§Ã£o (`REF â†” CLONE`)** sincronizados ao *timecode*;
  - **Video Scopes ao Vivo em `<canvas>`**: *Vectorscope*, *RGB Parade* e *Luma Waveform* lendo os pixels reais do player;
  - **Media Pool com *Identity Lock* AutomÃ¡tico**: envie uma foto real (`+ FOTO REAL`) ou extraia uma pessoa de um vÃ­deo (`âœ‚ RVM GPU: VÃ­deo â†’ Boneco Alpha`) usando **YuNet ONNX** + **GrabCut** / **Robust Video Matting (`RVM`)** + quantizaÃ§Ã£o perceptual CIE LAB estilo papel **Canson 300g (`#FAF4E8`)**;
  - **Timeline Multi-Pista (`V3 LOOK/FX`, `V2 ID LOCK`, `V1 PICTURE`)**: tira de miniaturas clicÃ¡vel gerada diretamente do `breakdown.json` clonado;
  - **Batch Matrix (ProduÃ§Ã£o em Massa)**: tabela responsiva para disparar dezenas de vÃ­deos na fila SQLite multi-worker trocando elenco, trilha, letras, performance e motor visual.
- **Motores Visuais Integrados (`1080Ã—1920`, `24 fps`)**
  1. **`papercraft_cdp` (*Papercraft Stop-Motion 2.5D*)**: palco de 6 planos Z renderizado deterministicamente quadro a quadro via Chrome Headless CDP (`12 fps` "em dois"), 5 bocas recortadas, violÃ£o/guitarra/danÃ§a sincronizados via FFT e arco de luz (dia â†’ pÃ´r do sol â†’ noite com bokeh);
  2. **`desenho_tinta_retro` (*Tinta & Pino*)**: marionete vintage em nanquim e papel envelhecido com cinemÃ¡tica direta (FK) de 2 segmentos, pinos de latÃ£o (`#D4AF37`), desalinhamento cromÃ¡tico Cb/Cr de `2px` + grÃ£o de filme e legenda `#FFE21A` pÃ³s-grade;
  3. **`clone_impacto` (*Fast-Cut Impact*)**: cortes rÃ¡pidos cravados no *blueprint*, soco de zoom anti-watermark, flash + glitch RGB nas transiÃ§Ãµes e legenda mÃ¡quina de escrever com destaque dinÃ¢mico na palavra falada.
- **Lip-Sync FonÃ©tico PT-BR & ExportaÃ§Ã£o EDL**
  - Alinhamento silÃ¡bico/vocÃ¡lico em portuguÃªs (`Silero VAD` via `sherpa-onnx` + ponderaÃ§Ã£o vocÃ¡lica);
  - ExportaÃ§Ã£o em 1 clique para **EDL JSON frame-exact** (`POST /api/export-edl`) e masterizaÃ§Ã£o automÃ¡tica **EBU R128 (`-14.0 LUFS`, `TP â‰¤ -1.5 dBTP`)**.

---

## InstalaÃ§Ã£o RÃ¡pida

PrÃ©-requisitos: **Python 3.11+**, **FFmpeg** no `PATH` e **Google Chrome / Microsoft Edge** (para o motor `papercraft_cdp` em 1080p).

```powershell
# 1. Clone o repositÃ³rio
git clone https://github.com/theobarros22/CLONE-VIDEO-LAB.git
cd CLONE-VIDEO-LAB

# 2. Crie o ambiente virtual e instale as dependÃªncias
python -m venv .venv
.\.venv\Scripts\pip install opencv-python-headless numpy pillow pyyaml onnxruntime sherpa-onnx

# 3. (Opcional) Instale o motor forense rea-video para decompor novos vÃ­deos de referÃªncia
git clone https://github.com/JuneYaooo/rea-video.git rea-video
.\.venv\Scripts\pip install -e "./rea-video[ocr,asr]"
```

---

## Como Usar

### 1. Abrir o Control Center (Interface Completa)

```powershell
.\scripts\start-CLONE-VIDEO-LAB.ps1
```

Acesse **`http://127.0.0.1:8795`** no navegador:
1. Na coluna esquerda (**Media Pool**), clique em **`+ FOTO REAL`** para transformar qualquer retrato em um boneco *Identity-Locked* (ou use a aba **Clone Ingest** â†’ **`âœ‚ RVM GPU`** sobre um vÃ­deo em `inbox/`).
2. Abra a aba **`BATCH MATRIX (MASSA)`**, escolha o **Motor**, o **Blueprint**, a **Foto**, o **Ãudio** e as **Letras**, e clique em **`ðŸš€ DISPARAR LOTE NA FILA`**.
3. Clique em **`â–¶ Ver no Monitor`** na fila de jobs para inspecionar o resultado com *Vectorscope*, *RGB Parade* e comparaÃ§Ã£o lado a lado com a referÃªncia original.

### 2. Uso via Linha de Comando (CLI)

```powershell
# Converter foto real em recorte Papercraft 300g + metadados faciais (.meta.json)
.\.venv\Scripts\python.exe scripts\photo_to_papercraft.py assets\foto.jpg -o assets\foto_cutout.png

# Renderizar 1 vÃ­deo Full HD 1080x1920 sincronizado Ã  mÃºsica
.\.venv\Scripts\python.exe scripts\render_papercraft_mp4.py `
  --photo assets\foto.jpg `
  --audio inbox\musica.mp3 `
  --instrument acoustic `
  --duration 10 `
  --title "Clone Show" `
  -o remakes\show_1080p.mp4

# Rodar fÃ¡brica em lote via manifesto YAML
.\.venv\Scripts\python.exe scripts\batch_papercraft.py jobs\batch_example.yaml
```

---

## Estrutura do Projeto

```text
CLONE-VIDEO-LAB/
â”œâ”€â”€ app/
â”‚   â””â”€â”€ index.html                     # Interface Broadcast Control Center
â”œâ”€â”€ examples/
â”‚   â”œâ”€â”€ estudio_papercraft_pro.html    # Palco 2.5D Pro (interativo + motor CDP 1080p)
â”‚   â””â”€â”€ paper_stage_demo.html          # Demo leve de palco em camadas Z
â”œâ”€â”€ scripts/
â”‚   â”œâ”€â”€ photo_to_papercraft.py         # VisÃ£o computacional: YuNet + GrabCut + Canson CIE LAB
â”‚   â”œâ”€â”€ render_papercraft_mp4.py       # Renderizador 1080x1920 CDP + FFmpeg
â”‚   â”œâ”€â”€ vollare_dispatch.py            # Motores Clone Impacto, Tinta & Pino, RVM GPU e Lip-Sync PT-BR
â”‚   â”œâ”€â”€ batch_papercraft.py            # Executor CLI de lotes YAML
â”‚   â””â”€â”€ start-CLONE-VIDEO-LAB.ps1      # Inicializador rÃ¡pido do servidor local
â”œâ”€â”€ jobs/
â”‚   â””â”€â”€ batch_example.yaml             # Exemplo de manifesto de produÃ§Ã£o em massa
â”œâ”€â”€ .agents/skills/
â”‚   â””â”€â”€ papercraft-video-factory/      # Skill reutilizÃ¡vel para agentes de IA
â”œâ”€â”€ studio_server.py                   # Orquestrador HTTP multi-thread + fila SQLite + Auto-QC
â”œâ”€â”€ .env.example                       # VariÃ¡veis opcionais (VLM e bibliotecas externas)
â””â”€â”€ LICENSE                            # LicenÃ§a MIT
```

---

## LicenÃ§a

DistribuÃ­do sob a licenÃ§a **MIT**. Veja [`LICENSE`](LICENSE) para mais informaÃ§Ãµes.
