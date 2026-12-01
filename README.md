# 🎬 CLONE VIDEO LAB

**Estúdio de Clonagem Reversa de Vídeos, Transformação Artística "Banda de Papel" (Stop-Motion 2.5D) e Produção em Lote com Sincronia Musical & Lip-Sync.**

[![License: MIT](https://img.shields.io/badge/License-MIT-16a34a?style=flat-square)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-2563eb?style=flat-square)](studio_server.py)
[![Stop-Motion](https://img.shields.io/badge/Cadência-12fps%20em%2024fps-dc2626?style=flat-square)](docs/PADRAO_OURO_BANDA_DE_PAPEL.md)
[![Audio QA](https://img.shields.io/badge/Broadcast%20QA--14.0%20LUFS%20%7C%20True--Peak-f59e0b?style=flat-square)](studio_server.py)

<details>
<summary>Ver exemplo visual da abertura pop-up</summary>

![Cinco quadros dos Beatles em Banda de Papel, da capa fechada até a chegada ao palco](docs/examples/mundo-de-papel/transicao-capa-palco.jpg)

O exemplo mostra a capa abrindo pela lombada, a aproximação pelo encarte e o reenfoque que leva ao palco. Veja como usar a transição na [documentação de Mundo de Papel](docs/examples/mundo-de-papel/README.md).

</details>

<div align="center">
  <table>
    <tr>
      <td align="center" width="38%">
        <img src="docs/gallery/09_beatles_9x16_marionete_preview.gif" alt="Beatles 9:16 Vertical Estilo Marionete FK (Mão tocando + Pé batendo)" width="280" />
        <br/><sub><strong>9:16 Vertical Nativo · Rig Marionete FK</strong><br/><a href="docs/gallery/10_beatles_9x16_marionete_amostra_40s.mp4">▶ Amostra 9:16 MP4 c/ Áudio (40s)</a></sub>
      </td>
      <td align="center" width="62%">
        <img src="docs/gallery/08_quadro_marionete_9x16_4_estados.jpg" alt="Quadro dos 4 Estados 9:16 Marionete (Pé Levantado, Bumbo, Solo John e Harmonia)" width="100%" />
        <br/><sub><strong>Cinemática de Pinos Rígidos (FK 2D + técnicas <em>Papermorph</em>):</strong> Mão varrendo cordas paradas no pino do cotovelo · Bota batendo no pino do calcanhar · Olhar seguindo quem canta solo</sub>
      </td>
    </tr>
  </table>
</div>

## Exemplos: Secos & Molhados em papel

O frame mestre e os estudos abaixo preservam o trio, figurinos, instrumentos e cenário no estilo Banda de Papel:

| Frame mestre vertical | Quatro estados de atuação |
| --- | --- |
| ![Frame mestre do trio em papel](docs/gallery/20_frame_mestre_vertical_9x16_secos.jpg) | ![Estudo de quatro estados do rig](docs/gallery/21_quadro_secos_9x16_4_estados.jpg) |

![Prévia animada do trio](docs/gallery/22_secos_9x16_marionete_preview.gif)

- [Amostra original de 40 segundos com áudio](docs/gallery/23_secos_9x16_marionete_amostra_40s.mp4).
- [Teste experimental da timeline de 4 segundos com áudio](docs/gallery/24_secos_timeline_teste_4s.mp4): utiliza visemas estimados e eventos rítmicos; as articulações e a precisão fonética ainda precisam de revisão.

---

## O Que o Nosso Projeto, Motor e Programa Fazem

O **CLONE VIDEO LAB** é uma estação completa (servidor Python local + interface web estilo **Broadcast Control Center** + motores CLI em Full HD `1920×1080` / `1080×1920`) projetada para **clonar a estrutura narrativa/rítmica de vídeos de referência** e **transformar fotos ou cenas reais em animações artesanais consistentes** em escala de lote.

### 1. Fluxo Oficial em 2 Etapas com *Approval Gate* (`Padrão Ouro Banda de Papel`)
Aprendemos e travamos como regra arquitetural do projeto (documentada em [`docs/PADRAO_OURO_BANDA_DE_PAPEL.md`](docs/PADRAO_OURO_BANDA_DE_PAPEL.md) e [`AGENTS.md`](AGENTS.md)) que **nunca se deve colar cabeças fotográficas cruas sobre bonecos desenhados nem usar bordas brancas de figurinha**. Em vez disso, o sistema opera em **duas etapas rigorosas**:

| Etapa 1 — Foto Real → Frame Mestre no Estilo (Aprovação) | Etapa 2 — Animação Stop-Motion 12 fps + Música & Lip-Sync |
| :---: | :---: |
| ![Foto Real de Entrada](docs/gallery/01_foto_real_entrada_beatles.jpg) | ![Frame Mestre Aprovado](docs/gallery/02_frame_mestre_aprovado_beatles.jpg) |
| **Entrada:** Fotografia real de 1 pessoa, dupla ou banda inteira preservando instrumentos, figurinos, poses e arquitetura do cenário. | **Frame Mestre Aprovado:** Cena inteira convertida em papel Canson fosco (rostos ovais sem nariz, olhos ovais pretos, bochechas rosadas, bocas bordô limpas e sombras escuras curtas de `2–3px`). |

Após a aprovação visual do **Frame Mestre**, o motor `scripts/animate_approved_papercraft.py` anima **100% em cima do desenho aprovado** (zero perda de identidade ou alucinação entre quadros):

![Os 4 Estados Coreografados da Animação](docs/gallery/04_quadro_4_estados_animacao.jpg)

- **Replacement Animation de Bocas (5 recortes em *4× Supersampling* a `12 fps`):**
  - Reconstrói o papel Canson liso de cada rosto para manter **todas as bocas fechadas** nos trechos instrumentais;
  - Abre e alterna sílaba por sílaba (`M0_CLOSED`, `M1_SMALL`, `M2_MEDIUM`, `M3_WIDE_ORIG`, `M4_ROUND_OH`) **apenas nos músicos que estão cantando naquele compasso** (ex.: solo de John Lennon no verso vs. harmonia de Paul & George em *"Ooh, she does"* vs. trio completo no refrão *"Don't let me down!"*);
- **Piscadas Escalonadas em Papel:** Cada personagem pisca em ciclos primos independentes por 2 quadros de stop-motion;
- **Cinemática Física 12 fps Guiada por FFT Real do Áudio:**
  - **Graves (`45–165 Hz`):** Balanço angular independente das cabeças sobre as golas e pulsação vertical de maquete;
  - **Voz (`280–3200 Hz`):** Abertura fonética proporcional à energia vocal real de cada sílaba;
  - **Caixa & Pratos (`4.5–10.5 kHz`):** Mãos palhetando as cordas dos instrumentos, baquetas alternadas na bateria e oscilação física dos pratos de latão;
- **Direção Multicâmera Automática:** Alterna *Plano Geral Estúdio*, *Punch-in de Refrão*, *Close Vocalista Solo*, *Dupla de Harmonia* e *Close Virada de Bateria* respeitando janelas rítmicas de `2.5s–4.5s`.

---

### 2. O Programa Interativo (`studio_server.py` + `app/index.html`)

Ao iniciar o **CLONE VIDEO LAB** (`http://127.0.0.1:8795`), você opera uma central especializada em clonagem em lote e pós-ajuste rápido:

```mermaid
flowchart TB
    subgraph COL_ESQ["Coluna Esquerda — Fila Especializada"]
        INBOX["📥 VÍDEOS A CLONAR\nDrag & Drop em lote · Abrir Pasta inteira\nThumbnails 16:9 grandes · Botão Clonar Todos"]
        DONE["✅ VÍDEOS JÁ CLONADOS\nThumbnails reais · Score QC · Manifesto .clone.json\nClique em qualquer vídeo p/ abrir e ajustar"]
    end

    subgraph CENTRO["Centro — Monitor Broadcast & Clone Workbench"]
        MON["📺 Program Monitor + Reference Viewer\nScopes em Tempo Real (Waveform / Vectorscope / RGB Parade)"]
        WB["🛠 CLONE WORKBENCH\nTrocar Legendas · Trocar Música de Fundo · Trocar Boneco\nInserir Marca d'Água PNG RGBA · 🔄 Refazer c/ Lip-Sync"]
        TL["🎞 Timeline Editável de 6 Pistas\nV2 Overlays · V1 Planos · A1 Voz · A2 Música · SUB · CAM\nZoom 1x–8x · Trim · Trava 🔒 · Undo Ctrl+Z"]
    end

    INBOX -->|"Decomposição rea-video + Render"| DONE
    DONE -->|"Clique no Card"| MON
    MON --> WB
    WB -->|"POST /api/rebuild-clone"| DONE
    DONE --> TL
```

#### Principais Módulos do Programa:
1. **Engenharia Reversa de Vídeos (`rea-video` Bridge):**
   - Detecta automaticamente todos os cortes de cena (`shots`), duração exata de cada plano, BPM, curva de energia e gera o `breakdown.json` + storyboard de referência.
2. **Coluna Dupla de Clonagem em Massa (`Vídeos a Clonar` / `Vídeos Já Clonados`):**
   - Arraste vários vídeos (ou abra uma pasta inteira do computador com `webkitdirectory`), dispare **`🚀 Clonar Todos`** e acompanhe os cards prontos logo abaixo com miniaturas reais extraídas por FFmpeg.
3. **Clone Workbench (Reedição Não-Destrutiva Pós-Clone):**
   - Clique em qualquer vídeo já clonado para alterar **frases da legenda**, **música de fundo**, **personagem**, aplicar **marca d'água** em qualquer canto e clicar em **`🔄 Refazer c/ Lip-Sync`** (`POST /api/rebuild-clone`).
4. **Timeline de 6 Pistas Frame-Exact + EDL:**
   - Régua de timecode clicável, waveform real de 180 colunas extraída do áudio, ajuste de ponto de corte (*trim*), travamento de planos aprovados (`🔒`), `Ctrl+Z` (*undo*) e exportação de `.vollare.edl.json`.
5. **Motores Visuais Adicionais (`scripts/vollare_dispatch.py` & `scripts/render_papercraft_mp4.py`):**
   - **`animate_approved_papercraft.py`:** Animação Stop-Motion 12 fps sobre Frame Mestre aprovado (*Padrão Ouro Banda de Papel*);
   - **`estudio_papercraft_pro.html` + `render_papercraft_mp4.py`:** Palco 2.5D multi-camadas `Z0..Z5` renderizado via Chrome/Edge Headless DevTools Protocol (`MiniCDPClient` sem dependências externas);
   - **`render_tinta_e_pino`:** Marionete editorial retrô com braços FK de 2 segmentos, pinos de latão, deslocamento cromático Cb/Cr e legendas `#FFE21A`;
   - **`render_clone_impacto`:** Composição vertical de alto contraste com grade rítmica e tipografia de impacto.
6. **Controle de Qualidade Broadcast (`QA Gate`):**
   - Medição e normalização **EBU R128 (`-14.0 LUFS`)**, verificação **True-Peak (`<= -1.5 dBTP`)** e inspeção automática de integridade de stream via `ffprobe`.

---

## Estrutura do Repositório

```text
CLONE-VIDEO-LAB/
├── app/
│   └── index.html                        # Interface Broadcast Control Center + Clone Workbench + Timeline 6 Pistas
├── docs/
│   ├── PADRAO_OURO_BANDA_DE_PAPEL.md     # Especificação completa da Direção de Arte e Fluxo de 2 Etapas
│   └── gallery/                          # Imagens comparativas, GIF animado e amostra MP4 documentada
├── examples/
│   ├── estudio_papercraft_pro.html       # Palco interativo 2.5D Stop-Motion Canson (6 planos Z + WebAudio FFT)
│   └── lote_exemplo.yaml                 # Exemplo de manifesto YAML para renderização em lote
├── scripts/
│   ├── animate_approved_papercraft.py    # Motor Etapa 2: anima Frame Mestre aprovado em 12fps + Lip-Sync + FFT
│   ├── photo_to_papercraft.py            # Extrator de DNA visual (pele, cabelo, barba, roupa) p/ bonecos de papel
│   ├── render_papercraft_mp4.py          # Renderizador Full HD via Chrome Headless CDP + FFmpeg
│   ├── batch_papercraft.py               # Executor paralelo de lotes YAML/JSON
│   ├── vollare_dispatch.py               # Motores Tinta & Pino FK, Clone Impacto, RVM Alpha e alinhamento fonético
│   └── start-clone-video-lab.ps1         # Script rápido de inicialização no Windows
├── AGENTS.md                             # Regras permanentes de arquitetura e direção de arte para agentes de IA
└── studio_server.py                      # Servidor HTTP/API local (porta 8795), fila de jobs, EDL e QA Broadcast
```

---

## Como Executar

### 1. Requisitos
- **Python 3.10+** com `numpy`, `opencv-python` (`cv2`), `Pillow`
- **FFmpeg** e **FFprobe** disponíveis no `PATH`
- **Google Chrome** ou **Microsoft Edge** (para o modo opcional Headless CDP HTML/SVG)

```powershell
python -m venv .venv
.\.venv\Scripts\pip install numpy opencv-python pillow pyyaml
Copy-Item .env.example .env
```

### 2. Abrir o Estúdio Completo no Navegador
```powershell
.\.venv\Scripts\python.exe studio_server.py --host 127.0.0.1 --port 8795
```
Acesse **`http://127.0.0.1:8795`**.

### 3. Animar um Frame Mestre Aprovado com Música via CLI (Etapa 2)
```powershell
.\.venv\Scripts\python.exe scripts\animate_approved_papercraft.py `
  --master docs\gallery\02_frame_mestre_aprovado_beatles.jpg `
  --audio inbox\sua_musica.m4a `
  -o remakes\clipe_animado_1080p.mp4
```

---

## Licença
Distribuído sob a licença **MIT** — veja [`LICENSE`](LICENSE).
