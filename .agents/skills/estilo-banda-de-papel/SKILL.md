---
name: estilo-banda-de-papel
description: Padrão Ouro oficial para transformar qualquer foto ou vídeo real no estilo de recorte de papel fofo "Banda de Papel" em formato vertical 9:16 nativo (1080x1920) seguindo obrigatoriamente o fluxo em 2 etapas — 1º gerar e aprovar o Frame Mestre 9:16 estático ampliando a cena (zero foto crua, zero borda branca, pés visíveis no piso), 2º animar a 12 fps ("em dois") Estilo Marionete FK (mão no pino do cotovelo, bota batendo no pino do calcanhar, visemas e eye-look estilo Papermorph).
---

# Skill Oficial — Padrão Ouro "Banda de Papel" (9:16 Vertical + Marionete FK + 2 Etapas)

## Referências Visuais no Repositório (`docs/gallery/`)
- `docs/gallery/07_frame_mestre_vertical_9x16_beatles.jpg`: Frame Mestre Vertical `9:16` aprovado (amplia organicamente a parede superior para placa/legenda e o piso inferior deixando todas as botas visíveis para baterem o ritmo).
- `docs/gallery/08_quadro_marionete_9x16_4_estados.jpg`: Quadro comparativo dos 4 estados de cinemática de marionete FK + atuação *Papermorph*.

## Regras Inegociáveis do Desenho e Formato
1. **Vertical `9:16` Nativo por Padrão (`1080×1920`):** Nunca apenas cortar laterais nem adicionar faixas pretas; amplie o cenário acima (para placa com pinos de latão `tack` + cartão de letra) e o piso abaixo (pés inteiros visíveis).
2. **Unidade Total em Papel Canson Fosco:** Zero foto crua colada ("JibJab"), zero contorno branco de adesivo, rostos ovais sem nariz, dois olhinhos ovais pretos, bochechas rosadas, bocas estilo Rhubarb/Papermorph (`#6b1f1f` + linguinha rosa `#e07a78` nas vogais abertas) e sombras curtas escuras (`2–3px`, `#2a1608`).

## Fluxo Obrigatório em 2 Etapas + Rig Estilo Marionete (`scripts/animate_marionette_9x16.py`)
1. **Etapa 1 (Frame Mestre `9:16`):** Gerar o quadro estático vertical `9:16`, inspecionar visualmente e aguardar aprovação do usuário.
2. **Etapa 2 (Animação `12 fps` Estilo Marionete FK + *DozenTwelve/Papermorph*):**
   - **Proibido parallax elástico nos membros:** Reconstrua as cordas retas e o piso na chapa limpa e gire recortes RGBA rígidos por matrizes afins nos pinos;
   - **Mão Mexendo:** Antebraço + mão girando no **pino do cotovelo** com máscara de sombra na junta (`cut.js`);
   - **Pé Batendo:** Bota dianteira girando no **pino do calcanhar** (`-16°` no contratempo → `0°` seco no bumbo);
   - **Atuação Viva (*Papermorph*):** Visemas fonéticos (`mouths.py`), olhar dos ouvintes acompanhando quem canta solo (`eye-look`), piscadas escalonadas de 2 quadros, `jit(f, k)` determinístico e flicker analógico de lâmpada.
