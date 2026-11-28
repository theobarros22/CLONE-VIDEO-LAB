---
name: estilo-banda-de-papel
description: Padrão Ouro oficial para transformar qualquer foto ou vídeo real no estilo de recorte de papel fofo "Banda de Papel" (stop-motion 2D/2.5D em papel Canson fosco) seguindo obrigatoriamente o fluxo em 2 etapas — 1º gerar e aprovar o Frame Mestre estático transformado (zero foto crua colada, zero borda branca), 2º animar a 12 fps ("em dois") sincronizado com música e lip-sync.
---

# Skill Oficial — Padrão Ouro "Banda de Papel" (2 Etapas: Frame Mestre → Animação 12fps)

Use esta skill sempre que o usuário pedir para clonar vídeos ou transformar fotos/pessoas/bandas reais em animação de papel recortado (*Papercraft / Banda de Papel*).

## Imagens de Referência Canônicas Salvas nesta Skill
Sempre inspecione estas referências com `read_file` antes de gerar um novo Frame Mestre:
- `references/beatles_banda_de_papel_master.jpg`: Exemplo canônico aprovado pelo usuário (foto real de 4 músicos transformada 100% em Frame Mestre Banda de Papel mantendo instrumentos, roupas, poses e cenário geométrico original).
- `references/ref_estilo_banda_papel_wide.jpg`: Referência original da estética *A Banda de Papel* (plano aberto).
- `references/ref_estilo_banda_papel_close.jpg`: Referência original close-up (boca oval bordô aberta, olhos ovais pretos, bochechas rosadas, zero nariz, sombra escura curta).

## Anatomia Exata do Desenho ("O Desenho que Não Pode Errar")
1. **Unidade Artística Total:** A foto inteira (todos os personagens + instrumentos/objetos + cenário real da foto) vira papel recortado fosco. **PROIBIDO** colar rosto fotográfico recortado em corpo vetorizado e **PROIBIDO** usar contorno branco de adesivo.
2. **Rosto Chibi de Papel:**
   - Oval arredondado fosco no tom real de pele suavizado/aquecido para papel Canson;
   - **Olhos:** Dois pontos ovais verticais pretos sólidos (`#1d1816`), sem branco nos olhos;
   - **Bochechas:** Duas pequenas elipses horizontais rosadas suaves abaixo/ao lado dos olhos;
   - **Nariz:** **NENHUM** (rosto liso entre olhos e boca);
   - **Boca:** Oval bordô fosca sem contorno branco (`#6d2627`) quando cantando, ou linha horizontal escura curta quando em silêncio;
   - **Mãos:** Formas arredondadas simples de papel da mesma cor de pele do rosto.
3. **Sombras e Textura:** Cada camada de papel projeta uma sombra curta e nítida de carvão escuro (`2–3px` de offset) sobre a camada inferior, com granulação sutil de papel Canson fosco.

## Fluxo Obrigatório de Execução (2 Etapas)
### Etapa 1 — Transformar Foto Real no Frame Mestre Estático (Approval Gate)
1. Leia a foto real do usuário + `references/beatles_banda_de_papel_master.jpg` + `references/ref_estilo_banda_papel_wide.jpg`.
2. Gere o **Frame Mestre estático** preservando a composição, número de pessoas, roupas, instrumentos e ambiente da foto original, mas 100% traduzido para o traço Banda de Papel.
3. Inspecione visualmente a imagem gerada com `read_file` (checando zero foto crua, zero nariz, zero borda branca, fidelidade dos instrumentos/cenário).
4. Apresente o Frame Mestre ao usuário e **aguarde aprovação** antes de animar.

### Etapa 2 — Animar o Frame Mestre Aprovado com Música (12 fps Stop-Motion)
1. **Preservação de 100% do Desenho Aprovado:** Anime diretamente sobre as camadas e rostos do Frame Mestre aprovado (`scripts/animate_approved_papercraft.py`), sem redesenhar em vetor genérico inferior.
2. **Replacement Animation de Bocas e Olhos (12 fps "em dois" -> 24 fps MP4):**
   - Sintetize o patch de pele de papel local de cada personagem para obter o estado de **boca fechada** perfeito;
   - Durante introduções instrumentais e pausas entre versos, **mantenha as bocas fechadas**;
   - Abra as bocas (`small`, `medium`, `wide_ah`, `round_oh`) sincronizadas ao envelope vocal real da música apenas nos personagens que cantam naquele trecho (solo vs. refrão/backing vocal);
   - Adicione piscadas curtas (2 quadros) escalonadas entre os personagens.
3. **Groove Musical & Multicâmera:**
   - Extraia graves/bumbo (`40–160 Hz`) e caixa/pratos (`4.5–12 kHz`) por FFT para impulsionar o balanço de cabeça/corpo, mãos nos instrumentos e pratos da bateria;
   - Alterne enquadramentos motivados pela música (Plano Geral Master, Close no Vocalista Solo, Dupla de Harmonia, Detalhe Bateria nas viradas, Punch-in no Refrão) respeitando a regra de ritmo visual (`<= 3.5s`–`4.5s` por plano) e QA de áudio `-14 LUFS`.
