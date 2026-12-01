# Avaliação: Automate-Animation / SyncToon e Banda de Papel

Referência estudada: [`Automate-Animation/synctoon`](https://github.com/Automate-Animation/synctoon) (licença **GPL-3.0**).

## 1. Compatibilidade de Licença e Fronteira Limpa (`MIT` vs `GPL-3.0`)

O `synctoon` é distribuído sob **GNU GPL v3.0**, enquanto o **CLONE VIDEO LAB** é distribuído sob licença **MIT**. Por esse motivo:
- **Zero linha de código** e **zero dependência ou ativo** do `synctoon` foram copiados ou incorporados a este repositório;
- Toda a evolução adicionada em [`scripts/frame_sheet.py`](../scripts/frame_sheet.py) foi implementada do zero (*clean-room*) em Python/CSV nativo sob licença MIT.

## 2. O Que o `synctoon` Faz Bem (e Onde Tem Limitações para Clipes Musicais)

### Pontos fortes arquiteturais observados:
1. ** Vídeo inteiro como planilha CSV editável quadro a quadro:** antes de renderizar o MP4, o estado completo de cada quadro (`Character`, `Emotion`, `Head_Direction`, `Eyes_Direction`, `Mouth_Name`, `Zoom`, `Blink`) vira uma tabela plana que qualquer editor humano pode abrir, corrigir uma célula e re-renderizar sem rodar IA novamente (`--skip-core`).
2. **Acoplamento Olhar ↔ Direção de Cabeça (`eyes_direction` como fonte única):** os próprios autores documentaram que escolher `head_direction` separadamente de `eyes_direction` produzia ~30% de quadros conflitantes (cabeça virada para um lado e pupilas para outro). Tornar o olhar a fonte única eliminou o aspecto errático.
3. **Cache de quadros por chave de estado:** combinações repetidas de camadas não são recompostas do zero.

### Limitações em relação ao nosso caso (*Banda de Papel* `9:16` Musical):
1. **Apenas 1 personagem falante por vez + inglês (`g2p-en`):** não modela bandas de 3 a 6 integrantes cantando solo/harmonia simultaneamente nem sílabas em português (*Sangue Latino*).
2. **Alinhamento de áudio próprio exige Docker (`Gentle`):** o caminho sem Docker funciona apenas para vozes sintetizadas na hora via ElevenLabs pago.
3. **Coluna `Blink` ignorada no renderizador:** no `synctoon`, a coluna `Blink` entrava na chave do cache, mas era ignorada na hora de desenhar caso não estivesse codificada dentro do nome do arquivo de olho.
4. **Troca discreta de sprites fixos, sem cinemática FK:** não possui rotação rígida em pino de cotovelo/calcanhar sobre cordas retas nem física rítmica `FFT` de bateria/baixo.

## 3. Melhorias *Clean-Room* (MIT) Incorporadas ao CLONE VIDEO LAB

Inspirados pelos acertos arquiteturais acima (e corrigindo suas limitações), implementamos em [`scripts/frame_sheet.py`](../scripts/frame_sheet.py) e nas rotas `/api/frame-sheet` do [`studio_server.py`](../studio_server.py):

1. **Planilha Editável Quadro a Quadro (`timeline_to_frame_csv` & `frame_csv_to_performance_cues`):**
   - Exporta qualquer timeline EDL (com múltiplos integrantes simultâneos!) para CSV (`frame,time_s,shot,character,viseme,gaze,head_dir,blink,impact,intensity,caption`) direto pelo botão **`📄 Planilha CSV`** na timeline do estúdio e reimporta edições de volta para cues manuais na EDL.
   - Preserva `blink` como estado booleano real em `frame_csv_to_state_plan`.
2. **Acoplamento Coerente `coupled_gaze_and_head`:**
   - Garante que os ouvintes da banda orientem olhar e inclinação de cabeça (`L / M / R`) na mesma direção do vocalista solo ativo, sem conflito ocular.
3. **Fonética Local PT-BR & EN por Letra (`lyrics_to_phonetic_visemes`):**
   - Quando não há `Rhubarb` instalado nem faixa vocal isolada, converte legendas temporizadas em português ou inglês (`m/b/p → A`, `f/v → F`, `a/ã → D`, `o/ô → E`, `u → F`, `e → C`, `i → B`) localmente e sem Docker.
4. **`StateFrameCache` (LRU):**
   - Memoiza quadros idênticos por tupla de estado para acelerar sequências em `12 fps` ("em dois") e compassos estáticos.
