# AGENTS.md — Regras Permanentes do Projeto CLONE VIDEO LAB

## 1. Direção de Arte Obrigatória: Padrão Ouro "Banda de Papel"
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
2. **Etapa 1 — Frame Mestre Estático `9:16`:** Converter a imagem real inteira no Frame Mestre vertical `9:16` do estilo Banda de Papel (`docs/gallery/07_frame_mestre_vertical_9x16_beatles.jpg`), inspecionar visualmente e obter aprovação do usuário antes de animar.
3. **Etapa 2 — Animação Stop-Motion `12 fps` Estilo Marionete (`scripts/animate_marionette_9x16.py`):**
   - **Zero Parallax Elástico nos Braços/Pés:** Desmembrar as partes móveis em recortes RGBA rígidos sobre chapa limpa (cordas retas reconstruídas sob a mão e piso limpo atrás das botas);
   - **Mão Mexendo (Pino no Cotovelo):** Rotação rígida `+15° / -13°` varrendo as cordas paradas, com sombra mascarada na junta (`cut.js` do *Papermorph*);
   - **Pé Batendo (Pino no Calcanhar):** Ponta da bota levanta no contratempo e bate `0°` seco no chão em cima do bumbo (`FFT 45–165 Hz`);
   - **Atuação Viva (*DozenTwelve/Papermorph*, MIT):** Visemas fonéticos Rhubarb (`mouths.py` / `paper.js` c/ linguinha rosa em `C`/`D`), olhos dos ouvintes seguindo quem canta solo ou quem faz o solo instrumental (`eye-look`), piscadas escalonadas de 2 quadros, `jit(f, k)` determinístico de `0.35px` e flicker analógico de exposição.
4. **Regras Avançadas de Palco Completo (`Geração 4 — scripts/animate_angra_9x16.py`):**
   - **Aprendizado de Vídeo Real de Referência:** Extrair cortes reais (`shots`) e regime de movimento de câmera (ex.: deslize flutuante *glide* + cortes multi-câmera e *spotlight* no solo de guitarra);
   - **Cabelos Compridos sem Rasgo (`Foreshortening Facial 2.5D`):** Quando os integrantes possuem cabelos compridos apoiados nos ombros, realizar inclinação de agudos (`-7px`) e *head-nod* rock (`±4.5px`) movendo o conjunto facial 2.5D sobre a chapa limpa do rosto, mantendo as mechas longas 100% contínuas;
   - **Oclusão Z-Order & Cabo de Microfone Vivo:** Aplicar máscaras RGBA de oclusão para braços que emergem por trás de músicos à frente, e redesenhar cabos de microfone em curva de Bézier dinâmica com sombra projetada a `12 fps`;
   - **Placa Superior Fixa:** Calibrar o centro vertical da câmera (`cy_norm`) para que a placa pendurada com a capa do álbum + nome da música/banda fique sempre visível no topo sem encostar nos personagens.
   - Crônica completa ilustrada: `docs/EVOLUCAO_COMPLETA_DO_LABORATORIO.md`.

## 3. Segurança, Privacidade e Preservação
- Nunca expor caminhos locais de máquina de usuário, chaves de API, `.env` ou bancos `.db` em commits do repositório público.
- Nunca apagar vídeos ou arquivos originais do usuário (arquivar versões antigas em subpastas ignoradas pelo Git).
- Manter qualquer integração com bibliotecas externas em modo estritamente somente-leitura (`Read-Only`).
