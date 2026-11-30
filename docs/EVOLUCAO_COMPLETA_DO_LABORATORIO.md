# 📈 Evolução Completa do CLONE VIDEO LAB — Das Primeiras Colagens ao Rig Marionete FK `9:16` + *Papermorph*

Este documento registra **toda a trajetória técnica e artística** do laboratório **CLONE VIDEO LAB**, documentando cada problema real enfrentado, cada solução de engenharia criada e os dois projetos completos de referência:
1. **Showcase #1:** *The Beatles — "Don't Let Me Down"* (`16:9` → `9:16` Marionete FK)
2. **Showcase #2:** *ANGRA — "Wuthering Heights" (Live 1993)* (`9:16` Marionete FK + DNA de Câmera & Atuação Aprendido de Vídeo Real)

---

## Visão Geral das 4 Gerações do Motor

```mermaid
flowchart TB
    G1["Geração 1 — Estação Broadcast & Engenharia Reversa\nstudio_server.py · Timeline NLE 6 Pistas · Clone Workbench · QA -14 LUFS"]
    G2["Geração 2 — Padrão Ouro 'Banda de Papel' & Fluxo em 2 Etapas (16:9)\nFim do efeito 'JibJab' e bordas brancas · Frame Mestre p/ Aprovação · Lip-Sync Multi-Voz"]
    G3["Geração 3 — Expansão Vertical 9:16 + Marionete Rígida FK + Papermorph\nanimate_marionette_9x16.py · Pino no Cotovelo + Pino no Calcanhar · Visemas Rhubarb + eye-look"]
    G4["Geração 4 — DNA de Vídeo Real + Oclusão Z-Order + Cabo Físico Vivo (ANGRA 1993)\nanimate_angra_9x16.py · Câmera Flutuante + 40 Cortes · Foreshortening 2.5D · Solo Spotlight"]

    G1 --> G2 --> G3 --> G4
```

| Geração | Problema Identificado | Evolução Implementada |
| :--- | :--- | :--- |
| **Geração 1** (`d56952c`–`a51eddf`) | Falta de controle visual pós-clonagem, cortes imprecisos e ausência de fila em lote com miniaturas reais. | Criação do **Broadcast Control Center (`studio_server.py`)**, Timeline NLE de **6 pistas** com waveform/BPM, *Clone Workbench* (`🔄 Refazer c/ Lip-Sync`), marca d'água e QA **EBU R128 (`-14.0 LUFS`)**. |
| **Geração 2** (`a462953`–`cf7c029`) | Recortar cabeças fotográficas cruas sobre bonecos desenhados gerava efeito *"JibJab"*, e contornos brancos pareciam adesivo. | Criação do **Padrão Ouro "Banda de Papel"** (100% papel Canson fosco, rosto chibi sem nariz, olhos ovais pretos, sombras curtas `2–3px`) e **Fluxo Obrigatório em 2 Etapas** (aprovar o Frame Mestre antes de animar). |
| **Geração 3** (`b044e31`) | Formato `16:9` não atendia vídeos verticais `9:16`, e mover braços com `cv2.remap` entortava elasticamente as cordas do violão. | **Expansão vertical nativa `9:16` (`1080×1920`)** mostrando teto (placa + letra) e piso (botas inteiras) + **Rig Marionete FK Rígido** (cotovelo + calcanhar) integrado às regras do **`DozenTwelve/Papermorph`** (`cut.js`, visemas Rhubarb c/ língua rosa, `eye-look`, `tack` pins, `jit` e `FLICKER`). |
| **Geração 4** (`1fba8d0`+) | Bandas de rock com **cabelos compridos**, **músicos sobrepostos**, **microfone com cabo** e **movimento real de câmera de TV**. | Novo motor **`scripts/animate_angra_9x16.py`**: aprende **câmera flutuante + cortes** do vídeo real de referência, aplica **oclusão Z-order** entre ombros/braços, **foreshortening facial 2.5D** nos agudos sem rasgar cabelos longos, **cabo de microfone em Bézier dinâmica** e *spotlight* de solo de guitarra! |

---

## Caso #1 Registrado — *The Beatles: "Don't Let Me Down"* (Da Foto `16:9` à Marionete `9:16`)

### 1.1 Da Foto Original ao Frame Mestre `16:9` e depois à Cena Expandida `9:16`
Na evolução dos Beatles, validamos primeiro a identidade do traço em `16:9` e em seguida evoluímos para a **composição vertical nativa `9:16`**, ampliando organicamente os painéis acústicos do teto e o piso creme para exibir todas as botas:

| 1. Foto Real de Entrada (`16:9`) | 2. Primeiro Frame Mestre (`16:9`) | 3. Frame Mestre Evoluído (`9:16` Vertical Nativo) |
| :---: | :---: | :---: |
| <img src="gallery/01_foto_real_entrada_beatles.jpg" width="260" /> | <img src="gallery/02_frame_mestre_aprovado_beatles.jpg" width="260" /> | <img src="gallery/07_frame_mestre_vertical_9x16_beatles.jpg" width="180" /> |

### 1.2 Desmembramento Rígido FK (`animate_marionette_9x16.py`)
Substituímos completamente o deslocamento elástico (`parallax`) por **peças rígidas RGBA girando em pinos reais** a `12 fps` (*em dois*):

![Quadro 4 Estados Beatles 9:16](gallery/08_quadro_marionete_9x16_4_estados.jpg)

- **Prévia Animada (`GIF`):** `docs/gallery/09_beatles_9x16_marionete_preview.gif`
- **Amostra Vertical `9:16` c/ Áudio (`40s`):** [`docs/gallery/10_beatles_9x16_marionete_amostra_40s.mp4`](gallery/10_beatles_9x16_marionete_amostra_40s.mp4)

---

## Caso #2 Completo — *ANGRA: "Wuthering Heights" (Live 1993)* (`Geração 4`)

Com o segundo projeto (**ANGRA**, formação clássica de *Angels Cry* em estúdio de TV em 1993: **Luis Mariutti**, **Andre Matos**, **Kiko Loureiro** e **Rafael Bittencourt**), levamos o motor a um novo patamar: além das fotos da banda e do banner com a capa de *Angels Cry*, o motor estudou **o vídeo real da apresentação de 1993** para aprender o movimento de câmera e a atuação física de cada músico.

### 2.1 Entradas Reais Analisadas (Foto da Banda Completa + DNA de 20 Quadros do Vídeo de 1993)

| Foto Original dos 4 Integrantes (1993) | Estudo de DNA do Vídeo Real (`03:41` · `40` Cortes Detectados) |
| :---: | :---: |
| <img src="gallery/15_angra_entrada_foto_banda_1993.jpg" width="360" /> | <img src="gallery/16_angra_estudo_dna_video_1993.jpg" width="440" /> |

**O que extraímos do vídeo real de 1993:**
1. **Linguagem Dupla de Câmera:** Deslize flutuante contínuo (*glide* de estúdio de TV anos 90, `pan P90 = 2.11 px/step`) durante a introdução de piano e o 1º verso (`00:00–00:35`), seguido por **cortes multi-câmera dinâmicos** nos pré-refrões, refrões, ponte dramática (*"Ooh! Let me have it!"*) e no **Solo de Guitarra do Kiko Loureiro (`03:16–03:41`)**.
2. **Postura & Atuação do Andre Matos:** Jaqueta Perfecto de couro preta em base aberta de rock, mão direita trazendo o microfone com cabo junto à boca, mão esquerda abrindo expressivamente nas frases altas e cabeça inclinando para o alto nos agudos sopranos (*"Heathcliff, it's me, I'm Cathy!"*).
3. **Interação da Banda Completa:** Mariutti no baixo preto à esquerda, Kiko na superstrat branca com cavanhaque sutil ao centro-direita e Rafael de jaqueta *varsity* e tênis branco no violão folk à direita.

---

### 2.2 Etapa 1 — Frame Mestre `9:16` Limpo + Prévia com Placa Superior Fixa (`Approval Gate`)
Seguindo nossa regra inegociável de **2 Etapas**, geramos primeiro o quadro vertical `9:16` unificando os 4 músicos e a placa superior pendurada com a capa oficial de ***Angels Cry*** + **`Wuthering Heights · ANGRA`** para aprovação humana antes de renderizar vídeo:

| Frame Mestre `9:16` Limpo (`assets/frames_aprovacao/`) | Etapa 1 c/ Placa Superior Pendurada + Letra | Anatomia Cirúrgica dos Pinos FK & `Papermorph` |
| :---: | :---: | :---: |
| <img src="gallery/11_frame_mestre_vertical_9x16_angra.jpg" width="240" /> | <img src="gallery/17_angra_etapa1_aprovacao_com_placa.jpg" width="240" /> | <img src="gallery/18_angra_anatomia_pinos_marionete.jpg" width="320" /> |

---

### 2.3 Etapa 2 — Soluções de Engenharia Inéditas em `scripts/animate_angra_9x16.py`

1. **Oclusão Z-Order Real entre Músicos Sobrepostos:**
   - Como o Andre Matos está em primeiro plano à frente do Kiko Loureiro, e o braço esquerdo do Kiko no braço da guitarra está à frente do cotovelo direito do Rafael Bittencourt, o motor extrai máscaras RGBA de oclusão (`andre_shoulder_fg` e `kiko_fret_fg`) para que os antebraços da palhetada emerjam **por trás** do músico à frente sem invadir ombros vizinhos.
2. **Reconstrução por Propagação Vertical (`Zero Inpaint Smear`):**
   - Atrás da mão esquerda aberta do Andre Matos, em vez de usar borramento genérico, o motor propaga verticalmente a fatia real da parede creme + costura escura + perna azul-gelo da calça do Kiko, eliminando `100%` de sombras fantasmas quando o Andre ergue o braço nos refrões.
3. **Cabo de Microfone Físico em Curva de Bézier Contínua (`12 fps`):**
   - O cabo estático é removido cirurgicamente da chapa base e redesenhado a cada passo de `12 fps` conectado exatamente ao plugue rotacionado do microfone do Andre, com balanço secundário suave e sombra projetada curta de `2px` em papel Canson.
4. **Foreshortening Facial `2.5D` em Cabelos Compridos:**
   - Como os 4 integrantes usam cabelos longos apoiados sobre os ombros, girar uma caixa retangular na cabeça cortaria as mechas. O motor resolve isso movendo o conjunto facial 2.5D (olhos + `eye-look` + bochechas + visemas Rhubarb `X..F` c/ língua rosa) verticalmente (`-7px` para o alto nos sopranos agudos do Andre; `±4.5px` de *head-nod* rock na banda), mantendo os cabelos longos `100%` íntegros!
5. **Placa Superior Fixa + Spotlight do Solo do Kiko (`03:16–03:41`):**
   - Os centros verticais de câmera (`cy_norm = 0.50..0.566`) foram calibrados matematicamente para que a placa **`Wuthering Heights · ANGRA — Angels Cry (1993)`** permaneça **sempre no topo** durante todo o vídeo sem jamais tocar na cabeça dos músicos — mesmo no *zoom* `1.50x` do solo final do Kiko Loureiro, onde Andre, Mariutti e Rafael viram os olhos (`eye-look`) para acompanhar a guitarra solo!

![Quadro dos 4 Estados Coreografados — ANGRA 9:16](gallery/12_quadro_angra_9x16_4_estados.jpg)

| Prévia Animada `12 fps` (`GIF`) | Amostras Verticais `9:16` MP4 com Áudio Masterizado (`-14 LUFS`) |
| :---: | :--- |
| <img src="gallery/13_angra_9x16_marionete_preview.gif" width="260" /> | - ▶ **Refrão *"Heathcliff, it's me, I'm Cathy!"* + Banda (`40s`):** [`14_angra_9x16_marionete_amostra_40s.mp4`](gallery/14_angra_9x16_marionete_amostra_40s.mp4)<br/><br/>- 🎸 **Solo de Guitarra do Kiko Loureiro + `eye-look` da Banda (`25s`):** [`19_angra_solo_kiko_amostra_25s.mp4`](gallery/19_angra_solo_kiko_amostra_25s.mp4) |

---

## Caso #3 Completo — *Secos & Molhados: "Sangue Latino" (1973)* (`Dança + Maquiagem Kabuki + Cortina sob Refletor`)

Com o terceiro clássico (**Secos & Molhados** — **João Ricardo**, **Ney Matogrosso** e **Gerson Conrad** na apresentação rara da TV Cultura em 1973), o motor incorporou **rotação rígida de cabeça inteira com cocar de penas**, **filtro 1D vertical `(1, 75)` para reconstrução de cortina franzida sob refletor radial**, **braçadeira física de contas vermelhas sobre o pino do braço dançante** e **punhos brancos de babados anos 70**.

![Quadro 4 Estados Secos & Molhados 9:16](gallery/21_quadro_secos_9x16_4_estados.jpg)

| Frame Mestre `9:16` Aprovado (Trio 1973) | Animação `9:16` Estilo Marionete (`12 fps`) |
| :---: | :---: |
| <img src="gallery/20_frame_mestre_vertical_9x16_secos.jpg" width="240" /> | <img src="gallery/22_secos_9x16_marionete_preview.gif" width="240" /> |

- **Amostra Vertical `9:16` MP4 com Áudio (`40s`):** [`docs/gallery/23_secos_9x16_marionete_amostra_40s.mp4`](gallery/23_secos_9x16_marionete_amostra_40s.mp4)

---

## Geração 5 — Novo Motor Separado: **Livro Pop-Up 3D Multi-Plano** (`scripts/render_popup_book_3d.py`)

Criamos também um motor independente (`livro_popup_3d`) para narrativas e aberturas em **Livro Pop-Up 3D sobre mesa de madeira**, combinando:
1. **Dobradura Física `90°` por Homografia (`cv2.getPerspectiveTransform`):** Cada recorte de papel levanta de `82°` deitado na página até `90°` em pé sobre o vinco com sombra projetada dinâmica;
2. **Mergulho de Câmera `1/Z` + Foco Raso Óptico (*Foreground Bokeh*):** Árvores/elementos em primeiro plano passam desfocados diante da lente enquanto as janelas e a porta da casinha acendem luz dourada interna;
3. **Pull-Back Teatral Final:** A câmera recua no encerramento revelando o teatro pop-up aberto sobre a mesa.

![Quadro 4 Estados Motor Livro Pop-Up 3D](gallery/24_quadro_popup_book_3d_4_estados.jpg)

---

## Como Reproduzir Qualquer Etapa no Terminal

```powershell
# 1. Smoke tests de 4 estados (Beatles, ANGRA, Secos & Molhados e Livro Pop-Up 3D)
.\.venv\Scripts\python.exe scripts\animate_marionette_9x16.py --smoke-only
.\.venv\Scripts\python.exe scripts\animate_angra_9x16.py --smoke-only
.\.venv\Scripts\python.exe scripts\animate_secos_9x16.py --smoke-only
.\.venv\Scripts\python.exe scripts\render_popup_book_3d.py --smoke-only

# 2. Renderizar Secos & Molhados — Sangue Latino (1973) completo em 9:16 (1080x1920, -14 LUFS)
.\.venv\Scripts\python.exe scripts\animate_secos_9x16.py `
  --master-9x16 assets\frames_aprovacao\secos_9x16_banda_de_papel_master.jpg `
  --badge assets\frames_aprovacao\secos_badge_1973.jpg `
  --audio inbox\secos_e_molhados_sangue_latino.mp4 `
  --output remakes\secos_9x16_marionete_sangue_latino.mp4
```
