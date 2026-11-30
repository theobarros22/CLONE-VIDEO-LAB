# Padrão Ouro — Estilo "Banda de Papel" & Pipeline de 2 Etapas

Este documento registra a **Direção de Arte Oficial e Imutável** do **CLONE VIDEO LAB** para transformação de fotos/vídeos reais em animação artesanal de papel recortado (*Papercraft Stop-Motion*).

---

## 1. Regra de Ouro Visual ("O Desenho Oficial")

| O que é **OBRIGATÓRIO** | O que é **ESTRITAMENTE PROIBIDO** |
| :--- | :--- |
| **Cena Inteira em Papel Canson Fosco:** Pessoas, cabelos, roupas, instrumentos e o próprio cenário da foto real viram recortes planos arredondados e coesos. | **Proibido efeito "JibJab":** Jamais recortar uma cabeça fotográfica realista crua e colar sobre um corpo de desenho animado. |
| **Rostos Chibi Arredondados sem Nariz:** Dois olhinhos ovais verticais pretos sólidos (`#1d1816`), bochechas ovais rosadas suaves e superfície lisa sem nariz. | **Proibido Contorno Branco de Adesivo:** Jamais envolver personagens, objetos ou bocas com borda grossa creme/branca (`#faf4e8`). |
| **Bocas Limpas em Replacement Animation:** Oval bordô escura fosca (`#6d2627`) quando cantando, ou traço horizontal escuro curto quando em silêncio. | **Proibido Acabamento 3D Plástico:** Jamais usar brilho especular de massinha/CGI ou dentes fotográficos sobrepostos. |
| **Sombras Físicas Curtas de Recorte:** Sombra escura nítida de `2px–3px` projetada por cada camada de papel sobre a camada imediatamente atrás + fibra sutil de papel. | **Proibido Cenário Desconexo sem Pedido:** Preservar a arquitetura, disposição de palco e instrumentos reais da imagem enviada. |

---

## 2. Demonstração Passo a Passo Registrada (Caso Real: *The Beatles — Don't Let Me Down*)

### Passo 1: Foto Real de Entrada → Frame Mestre Transformado (Approval Gate)
Antes de qualquer renderização de vídeo, o motor converte a fotografia real completa em um **Frame Mestre estático** no Padrão Ouro Banda de Papel para validação humana:

| 1. Foto Real de Entrada | 2. Frame Mestre Transformado & Aprovado |
| :---: | :---: |
| ![Foto Real de Entrada](gallery/01_foto_real_entrada_beatles.jpg) | ![Frame Mestre Aprovado](gallery/02_frame_mestre_aprovado_beatles.jpg) |

*Referência canônica de traço utilizada na calibração:*
![Referência Estilo Banda de Papel](gallery/03_referencia_estilo_banda_de_papel.jpg)

---

### Passo 2: Animação Stop-Motion 12 fps ("Em Dois") + Lip-Sync Multi-Voz + Áudio FFT
Após a aprovação do Frame Mestre, `scripts/animate_approved_papercraft.py` anima **diretamente sobre a arte aprovada** (zero perda de qualidade ou desvio de estilo):

1. **Reconstrução de Chapa Neutra Canson:** Sintetiza a textura exata da pele de papel de cada integrante para gerar o estado natural de **boca fechada** durante introduções e pausas instrumentais.
2. **5 Estados de Boca em Supersampling 4× (`12 fps`):**
   - `M0_CLOSED`: Traço horizontal escuro curto (silêncio / instrumental);
   - `M1_SMALL`: Elipse pequena bordô (consoantes / ataque suave);
   - `M2_MEDIUM`: Oval média bordô (sílabas intermediárias);
   - `M3_WIDE_ORIG`: Recorte original aberto do Frame Mestre (notas fortes como *"DON'T LET ME DOWN!"*);
   - `M4_ROUND_OH`: Círculo bordô para vogais arredondadas (*"Ooh, she does"*).
3. **Coreografia Vocal Independente por Músico:**
   - **Intro (`00:00–00:05`) e viradas:** Todos os 4 integrantes com bocas fechadas tocando;
   - **Refrão (*"Don't let me down!"*):** John, Paul e George cantam juntos em harmonia;
   - **Verso Solo (*"Nobody ever loved me like she does"*):** Apenas **John Lennon** abre a boca cantando enquanto Paul e George acompanham nos instrumentos de boca fechada;
   - **Resposta de Harmonia (*"Ooh, she does"*):** Câmera corta para **Paul & George** cantando em dupla com recorte `M4_ROUND_OH`.
4. **Cinemática de Marionete & Áudio FFT + EBU R128:**
   - Graves (`45–165 Hz`) impulsionam o balanço das cabeças e o pulso vertical da maquete;
   - Agudos percussivos (`4.5–10.5 kHz`) acionam as baquetas do Ringo, mãos de palhetada nas cordas e vibração angular dos pratos de latão;
   - Masterização automática **EBU R128 (`-14.0 LUFS`, True-Peak `<= -1.5 dBTP`)**.

![Quadro dos 4 Estados de Animação](gallery/04_quadro_4_estados_animacao.jpg)

### Prévia Animada Vertical `9:16` — Estilo Marionete FK + *Papermorph* (`1080×1920`)

![Quadro 4 Estados Marionete 9:16](gallery/08_quadro_marionete_9x16_4_estados.jpg)

| Frame Mestre `9:16` Aprovado (Cena Ampliada) | Animação `9:16` Estilo Marionete (`12 fps`) |
| :---: | :---: |
| <img src="gallery/07_frame_mestre_vertical_9x16_beatles.jpg" width="320" /> | <img src="gallery/09_beatles_9x16_marionete_preview.gif" width="320" /> |

- **Motor Vertical `9:16` Estilo Marionete (`scripts/animate_marionette_9x16.py`):**
  - **Mão Mexendo (Pino no Cotovelo FK):** Antebraço + mão roliça girando rigidamente sobre cordas retas reconstruídas (zero deformação parallax) com sombra mascarada na articulação (*`cut.js` — DozenTwelve/Papermorph, MIT*);
  - **Pé Batendo (Pino no Calcanhar):** Botas recortadas em RGBA levantando a ponta no contratempo e batendo seco no piso a cada bumbo;
  - **Atuação *Papermorph*:** Visemas fonéticos estilo Rhubarb (`mouths.py` + linguinha rosa em `C`/`D`), olhar dos músicos seguindo quem canta solo (`eye-look`), pinos de latão `tack` na placa superior, `jit(f, k)` determinístico e flicker analógico de lâmpada.
- **Amostra Vertical `9:16` MP4 com Áudio (40s):** [`docs/gallery/10_beatles_9x16_marionete_amostra_40s.mp4`](gallery/10_beatles_9x16_marionete_amostra_40s.mp4)
- **Amostra Horizontal `16:9` MP4 com Áudio (40s):** [`docs/gallery/06_beatles_dont_let_me_down_amostra_40s.mp4`](gallery/06_beatles_dont_let_me_down_amostra_40s.mp4)

---

## 3. Showcase #2 Registrado — *ANGRA: Wuthering Heights (Live 1993)* (`9:16` + Câmera Aprendida do Vídeo)

| 1. Foto Original da Banda (1993) | 2. Estudo de DNA do Vídeo Real (20 Quadros) |
| :---: | :---: |
| <img src="gallery/15_angra_entrada_foto_banda_1993.jpg" width="320" /> | <img src="gallery/16_angra_estudo_dna_video_1993.jpg" width="380" /> |

| 3. Etapa 1 Aprovada (`9:16` + Placa *Angels Cry*) | 4. Anatomia dos Pinos FK + *Papermorph* | 5. Etapa 2 Animada (`12 fps`) |
| :---: | :---: | :---: |
| <img src="gallery/17_angra_etapa1_aprovacao_com_placa.jpg" width="220" /> | <img src="gallery/18_angra_anatomia_pinos_marionete.jpg" width="290" /> | <img src="gallery/13_angra_9x16_marionete_preview.gif" width="220" /> |

![Quadro 4 Estados Angra 9:16](gallery/12_quadro_angra_9x16_4_estados.jpg)

- **Motor Dedicado (`scripts/animate_angra_9x16.py`):**
  - **DNA de Câmera Aprendido do Vídeo de 1993 (`40` cortes + câmera flutuante):** Deslize contínuo na introdução de piano (`00:00–00:35`) + cortes dinâmicos de estúdio entre plano geral, *push-in* no Andre Matos nos agudos (*"Heathcliff, it's me, I'm Cathy!"*), planos médios de Mariutti/Rafael e *spotlight* `1.50x` no **Solo de Guitarra do Kiko Loureiro (`03:16–03:41`)**;
  - **Oclusão Z-Order + Cabo de Microfone Vivo + Foreshortening 2.5D:** Antebraços de palhetada emergem por trás do ombro/braço à frente sem costuras, rostos fazem inclinação de agudo e *head-nod* sem rasgar os cabelos compridos, e o cabo do microfone do Andre é redesenhado em curva de Bézier contínua com sombra projetada a `12 fps`;
  - **Placa Superior Fixa:** Capa oficial de *Angels Cry* + **`Wuthering Heights · ANGRA`** pendurada com 2 pinos de latão `tack` sempre visível no topo.
- **Amostra Refrão + Banda `9:16` MP4 com Áudio (`40s`):** [`docs/gallery/14_angra_9x16_marionete_amostra_40s.mp4`](gallery/14_angra_9x16_marionete_amostra_40s.mp4)
- **Amostra Solo Kiko Loureiro `9:16` MP4 com Áudio (`25s`):** [`docs/gallery/19_angra_solo_kiko_amostra_25s.mp4`](gallery/19_angra_solo_kiko_amostra_25s.mp4)
- **Histórico Completo das Gerações do Motor:** [`docs/EVOLUCAO_COMPLETA_DO_LABORATORIO.md`](EVOLUCAO_COMPLETA_DO_LABORATORIO.md)

---

## 4. Showcase #3 Registrado — *Secos & Molhados: Sangue Latino (1973)* (`9:16` + Dança, Penas & Closes 1973)

![Quadro 4 Estados Secos & Molhados 9:16](gallery/21_quadro_secos_9x16_4_estados.jpg)

| Frame Mestre `9:16` Aprovado (Trio 1973) | Animação `9:16` Estilo Marionete (`12 fps`) |
| :---: | :---: |
| <img src="gallery/20_frame_mestre_vertical_9x16_secos.jpg" width="300" /> | <img src="gallery/22_secos_9x16_marionete_preview.gif" width="300" /> |

- **Motor Dedicado (`scripts/animate_secos_9x16.py`):**
  - **Cabeça Kabuki + Cocar de Penas no Pino do Pescoço:** Rotação rígida `±5.5°` com reconstrução das pregas da cortina sob refletor via filtro 1D vertical `(1, 75)` e visemas fonéticos em português (`X..F` c/ língua rosa);
  - **Dança Sinuosa + Oclusão da Braçadeira de Contas Vermelhas:** Braço esquerdo do Ney dançando desde a introdução de baixo e ganzá (`0:00–0:28`) sob a braçadeira vermelha, cabo de microfone em Bézier viva, violões de João Ricardo e Gerson Conrad (c/ punho branco de babados anos 70) e 4 botas batendo no pino do calcanhar!
- **Amostra Vertical `9:16` MP4 com Áudio (`40s`):** [`docs/gallery/23_secos_9x16_marionete_amostra_40s.mp4`](gallery/23_secos_9x16_marionete_amostra_40s.mp4)
