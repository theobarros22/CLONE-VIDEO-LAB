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

### Prévia Animada (12 fps Stop-Motion)
![Prévia Animada Beatles Banda de Papel](gallery/05_beatles_dont_let_me_down_preview.gif)

- **Amostra MP4 com Áudio Sincronizado (40s — Intro + Refrão + Verso Solo + Harmonia):** [`docs/gallery/06_beatles_dont_let_me_down_amostra_40s.mp4`](gallery/06_beatles_dont_let_me_down_amostra_40s.mp4)
