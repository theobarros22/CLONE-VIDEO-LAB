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

## 2. Fluxo Obrigatório em 2 Etapas (Approval Gate)
1. **Etapa 1 — Frame Mestre Estático:** Converter a imagem real inteira no Frame Mestre estático do estilo Banda de Papel, inspecionar visualmente e obter aprovação do usuário antes de animar.
2. **Etapa 2 — Animação Stop-Motion 12 fps c/ Música:** Animar diretamente sobre o Frame Mestre aprovado (preservando 100% do desenho aprovado) em cadência stop-motion **12 fps ("em dois" dentro de 24 fps)**, com *Replacement Animation* de bocas (fechadas no instrumental e abertas nas sílabas vocais reais por cantor ativo), piscadas escalonadas, pulsação rítmica por FFT e direção multicâmera sem planos estáticos longos.

## 3. Segurança, Privacidade e Preservação
- Nunca expor caminhos locais de máquina de usuário, chaves de API, `.env` ou bancos `.db` em commits do repositório público.
- Nunca apagar vídeos ou arquivos originais do usuário (arquivar versões antigas em subpastas ignoradas pelo Git).
- Manter qualquer integração com bibliotecas externas em modo estritamente somente-leitura (`Read-Only`).
