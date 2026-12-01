# AGENTS.md — Regras Permanentes do Projeto CLONE VIDEO LAB

## 1. Direção de Arte Obrigatória: Padrão Ouro "Banda de Papel"

- **Acabamento mínimo desde o primeiro rascunho:** Use Secos & Molhados (`docs/gallery/20_frame_mestre_vertical_9x16_secos.jpg`) e o elenco de seis com poses expressivas (`docs/examples/enhypen/master-aprovado.png`) para calibrar as camadas de cabelo, roupas, mãos, botas e sombras de contato. Construa o primeiro quadro com a arte detalhada que será animada. A produção automática aguarda essa arte quando o kit visual ou o gerador estiver indisponível.
- **Abertura pop-up:** Modele a capa, a lombada e o cenário ligado às páginas no storyboard. Use uma referência de lugar verificada e preserve a leitura do elenco no palco. Revise o Frame Mestre e a arte da abertura antes do render.
Sempre que transformar fotos/pessoas/cenas reais em animação de papel recortado (*Papercraft / Banda de Papel*):
- **PROIBIDO** colar cabeças fotográficas cruas recortadas sobre corpos desenhados (efeito JibJab).
- **PROIBIDO** aplicar borda/contorno branco grosso de adesivo (`#faf4e8`) nos personagens, instrumentos ou bocas.
- **PROIBIDO** desenhar nariz realista, dentes soltos sobre foto ou acabamento plástico 3D CGI.
- **OBRIGATÓRIO — Unidade Total em Papel Canson Fosco:** A foto inteira (todas as pessoas nas poses reais, roupas, instrumentos/objetos e o cenário original da foto) deve ser traduzida em formas planas arredondadas de papel fosco com:
  - Rosto oval arredondado sem nariz;
  - Dois olhos ovais verticais pretos sólidos + bochechas rosadas suaves;
  - Boca oval bordô escura limpa (`#6d2627`) para canto aberto ou traço horizontal escuro curto para boca fechada;
  - Mãos arredondadas na mesma cor de pele do rosto;
  - Sombras projetadas curtas e nítidas de recorte escuro (`2–3px`) entre as camadas sobrepostas + textura sutil de fibra de papel.
- Referências visuais canônicas registradas no repositório: `docs/gallery/02_frame_mestre_aprovado_beatles.jpg` e `docs/gallery/03_referencia_estilo_banda_de_papel.jpg`.

## 2. Formato Padrão `9:16` Vertical + Fluxo em 2 Etapas + Rig Estilo Marionete (`FK 2D` + `Papermorph`)
1. **Formato Padrão Vertical `9:16` (`1080×1920`):** Expandir a cena verticalmente (parede superior livre para a placa pendurada em pinos de latão + cartão de letra; piso inferior livre mostrando todas as botas inteiras para baterem o compasso).
   - **Pesquisa de cenário antes do Frame Mestre:** Use **Pesquisar cenário** no estúdio. A letra ou o resumo orienta o clima. A origem confirmada inspira a ambientação e aparece com sua fonte. Use o PNG e a direção de arte como referência para a composição. Quando o tema ou a origem estiver em aberto, revise o fundo provisório antes de aprovar o Frame Mestre.
2. **Etapa 1 — Frame Mestre Estático `9:16`:** Converter a imagem real inteira no Frame Mestre vertical `9:16` do estilo Banda de Papel (`docs/gallery/07_frame_mestre_vertical_9x16_beatles.jpg`), inspecionar visualmente e obter aprovação do usuário antes de animar.
3. **Etapa 2 — Animação Stop-Motion `12 fps` Estilo Marionete (`scripts/animate_marionette_9x16.py`):**
   - **Zero Parallax Elástico nos Braços/Pés:** Desmembrar as partes móveis em recortes RGBA rígidos sobre chapa limpa (cordas retas reconstruídas sob a mão e piso limpo atrás das botas);
   - **Mão Mexendo (Pino no Cotovelo):** Rotação rígida `+15° / -13°` varrendo as cordas paradas, com sombra mascarada na junta (`cut.js` do *Papermorph*);
   - **Pé Batendo (Pino no Calcanhar):** Ponta da bota levanta no contratempo e bate `0°` seco no chão em cima do bumbo (`FFT 45–165 Hz`);
   - **Atuação Viva (*DozenTwelve/Papermorph*, MIT):** Visemas fonéticos Rhubarb (`mouths.py` / `paper.js` c/ linguinha rosa em `C`/`D`), olhos dos ouvintes seguindo quem canta solo (`eye-look`), piscadas escalonadas de 2 quadros, `jit(f, k)` determinístico de `0.35px` e flicker analógico de exposição.

## Continuidade e qualidade de movimento
- Em capas pop-up e viradas, mantenha um objeto em comum entre os planos. Fixe a dobradiça ou o ponto de contato e use entrada e saída suaves nas dobras e nos deslocamentos de câmera.
- Na passagem padrão da capa para o palco, aproxime a câmera pelo miolo e termine no primeiro quadro real da performance. Quando a arte do encarte for diferente do palco, concentre a troca durante um breve reenfoque. A entrada funciona em uma única passagem, sem exigir uma virada adicional ou deslocar o áudio.
- Mantenha os rigs de atuação em 12 poses/s. Câmera, dobradiças e dobras têm amostras intermediárias em projetos de 24 fps. As transições acompanham o relógio da música e os reenquadramentos preservam a área da placa.
- Antes de promover uma evolução, compare com a referência aprovada no mesmo trecho. Verifique formato, decodificação, continuidade nas emendas, posição da batida, áudio e enquadramento dos músicos. Preserve a versão aprovada para comparação. A referência de capa, cidades e passagem pela faixa está em `docs/examples/mundo-de-papel/beatles-abbey-art/`.

## 3. Segurança, Privacidade e Preservação
- Nunca expor caminhos locais de máquina de usuário, chaves de API, `.env` ou bancos `.db` em commits do repositório público.
- Nunca apagar vídeos ou arquivos originais do usuário (arquivar versões antigas em subpastas ignoradas pelo Git).
- Manter qualquer integração com bibliotecas externas em modo estritamente somente-leitura (`Read-Only`).
