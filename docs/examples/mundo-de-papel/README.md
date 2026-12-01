# Mundo de Papel — abertura do ENHYPEN

Opção de pré-produção e montagem para aberturas e transições. Uma mão desliza uma folha na mesa. A banda muda de pose, a aba inferior se dobra e a câmera se aproxima até o papel preencher o quadro. A placa superior entra na passagem para a performance de “I Want You”.

## Usar no estúdio

1. Carregue a timeline do clipe e importe ou selecione o **Frame Mestre aprovado em papel, 9:16**.
2. Clique em **Efeitos de papel**, escolha **Mundo de Papel**, selecione o Frame Mestre e marque **pulso → centro da palma** para cada mão visível. A ferramenta aceita de 1 a 16 mãos e guarda os pontos na EDL. Clique no bloco da pista **Efeitos** para editar ou excluir.
3. Escolha a duração entre 3 e 12 s, deixando espaço para a performance. Com o campo de batida em branco, o render analisa a trilha do clipe e usa o ataque grave mais forte na janela do puxão. Para ajustar a marcação, informe o instante manualmente.
4. Use **Refazer clone** para gerar a prévia exportada. O efeito ocupa os quadros iniciais do vídeo. O áudio e a posição do restante da imagem seguem na mesma linha de tempo.

O recorte automático usa a cor da palma e a região em volta dos dois pontos. Prefira mãos bem separadas do rosto e de objetos da mesma cor. Se uma mão estiver encoberta, prepare a arte com a mão visível antes de marcá-la.

## Capa de Disco Pop-up e Virada de Cenário

- **Capa de Disco Pop-up** ocupa o começo da timeline. Selecione o frame mestre e preencha banda e faixa. A capa abre pela lombada, os recortes se erguem e a câmera entra pelo miolo até o primeiro quadro da performance. No piloto de 6 s, o frame mestre aprovado dos Beatles usa quatro recortes calibrados. Com outras artes, o conjunto sobe como um único painel impresso.
- **Virada de Cenário** ocupa de 1 a 3 s em um ponto intermediário. Posicione a janela ao redor de um corte entre planos. A cortina sanfonada fecha no ataque musical escolhido e abre sobre o plano que já está montado do outro lado da janela.

Os dois blocos podem coexistir em intervalos separados. A batida manual é medida a partir do início de cada bloco. **Refazer clone** compõe os efeitos em uma única codificação de vídeo e mantém a faixa de áudio da montagem. A capa e a cortina usam curvas de dobra com início e fim suaves, com amostras em 24 fps no compositor. A entrada direta no palco é o padrão da **Capa de Disco Pop-up**, também na produção por nome da banda. Com **Arte do encarte 9:16**, a câmera aproxima essa arte e reenfoca brevemente para chegar à performance. A saída do efeito usa o mesmo quadro em que o vídeo já montado retoma a reprodução.

![Quadros do teste da capa e da virada dos Beatles](beatles-capa-e-virada.jpg)

## Exemplo Beatles — capa, Liverpool, Londres e Abbey Road

As quatro artes aprovadas estão em `beatles-abbey-art/`. A demonstração usa a lombada como pivô, ergue Liverpool antes de Londres, abre a Abbey Road como encarte e faz as faixas de pedestres virarem a passagem para o palco. O exemplo tem recortes calibrados para essa cena. O encarte da timeline funciona também com outras artes verticais.

Para reproduzir a demonstração em 1080 × 1920, execute da raiz com OpenCV, NumPy e FFmpeg. Use um caminho de saída novo:

```powershell
python docs/examples/mundo-de-papel/render_beatles_abbey.py --separar-voz --output .tools/beatles-abbey.mp4
```

A opção `--separar-voz` usa o separador local e Rhubarb. Para usar uma voz já separada, informe `--voz` com o stem de 18 s alinhado ao trecho. Sem essas opções, o movimento labial usa energia musical. O render usa a amostra existente da galeria e aplica o som de papel como camada separada.

## Versão com seis mãos articuladas

[Abertura articulada em MP4, sem trilha](abertura-seis-maos.mp4) · [Storyboard com os contatos](storyboard-seis-maos.jpg)

No segundo plano, cada integrante tem uma mão em recorte RGBA com pivô próprio. Seis tiras chegam de forma escalonada às mãos. Cada ponta acompanha o respectivo recorte durante o puxão. A aba comum dobra no ataque grave do quadro **92 (7,67 s)**, as mãos soltam as tiras e os integrantes mudam de pose no quadro 99. A placa e a performance começam no quadro **105 (8,75 s)**. A articulação é pelo pulso e oclusão da tira pela mão.

Da raiz do repositório, renderize a abertura e monte a versão completa com o áudio integral do clipe aprovado. Use nomes de saída novos:

```powershell
python docs/examples/mundo-de-papel/render_abertura.py --art docs/examples/enhypen/master-aprovado.png --final-art docs/examples/enhypen/pose-4.png --grip-dir docs/examples/enhypen --pull-frame 92 --output .tools/abertura-seis-maos.mp4

ffmpeg -n -i .tools/abertura-seis-maos.mp4 -i docs/examples/enhypen/clipe-banda-papel-v5.mp4 -filter_complex "[1:v]trim=start_frame=105,setpts=PTS-STARTPTS[performance];[0:v][performance]concat=n=2:v=1:a=0[video]" -map "[video]" -map 1:a:0 -c:v libx264 -preset veryfast -crf 20 -pix_fmt yuv420p -c:a copy -movflags +faststart .tools/ENHYPEN-I-Want-You-Mundo-de-Papel.mp4
```

Este corte substitui a imagem dos primeiros 105 quadros da versão 5. A partir daí a imagem segue na posição original. Na conferência, o MP4 de 1080 × 1920 manteve os 2.646 quadros, os 220,5 s e os hashes da trilha AAC original e do áudio decodificado. Foram comparados os 2.541 quadros a partir da emenda com a fonte (SSIM 0,9959 após a nova compressão).

## Storyboard do piloto

| Quadros a 12 fps | Ação | Entrada e saída |
| --- | --- | --- |
| 0–44 | Plano zenital. A mão desliza a folha com os seis integrantes sobre a mesa, faz contato e recua. | A folha para no centro. Corte por correspondência para um enquadramento mais fechado. |
| 45–104 | Plano aproximado. Os seis mudam juntos de pose, a aba do piso levanta e baixa, e o papel ocupa todo o enquadramento. | A dobra se assenta. O papel já preenche o quadro imediatamente antes da passagem à performance. |
| 105 | Emenda em 8,75 s. Entra a placa “I Want You / ENHYPEN” sobre a pose correspondente da versão 5. | Performance a partir do quadro 105 do clipe aprovado, com o áudio no tempo original. |

![Seis quadros dos dois planos](storyboard.jpg)

- [Abertura 9:16 em MP4, sem trilha](abertura.mp4).
- `mesa.png` e `mao.png` são camadas originais criadas no ImageGen. Pedidos usados: mesa vazia de nogueira, vista exatamente de cima, com textura fina e luz quente pela esquerda. Mão direita fotográfica em fundo transparente, vista de cima, com dedos voltados para a esquerda e manga escura à direita.
- As poses são as artes de papel já versionadas no exemplo ENHYPEN. A atuação nesta abertura é por troca de pose e composição da folha. A pegada individual na aba ainda depende de rig ou quadros intermediários próprios.

## Reproduzir e montar

Da raiz do repositório, com OpenCV, NumPy e FFmpeg, use um caminho de saída novo:

```powershell
python docs/examples/mundo-de-papel/render_abertura.py --art docs/examples/enhypen/master-aprovado.png --final-art docs/examples/enhypen/pose-4.png --output .tools/abertura-mundo-de-papel.mp4
```

Para conferir a montagem do piloto com a música, corte a imagem original nos quadros 105 a 191, mantendo a trilha original desde zero. A prévia com música é um derivado local.

```powershell
ffmpeg -n -i docs/examples/mundo-de-papel/abertura.mp4 -i docs/examples/enhypen/clipe-banda-papel-v5.mp4 -filter_complex "[1:v]trim=start_frame=105:end_frame=192,setpts=PTS-STARTPTS[performance];[0:v][performance]concat=n=2:v=1:a=0[video]" -map "[video]" -map 1:a:0 -t 16 -c:v libx264 -preset veryfast -crf 18 -pix_fmt yuv420p -c:a copy -movflags +faststart .tools/mundo-de-papel-previa.mp4
```

No editor, a montagem equivalente é colocar a abertura de 0 a 8,75 s na faixa de vídeo, fazer a imagem original voltar nesse ponto e manter a música na posição original. O exemplo é um ativo de vídeo reutilizável, produzido fora do editor do estúdio.

## Modelo para outras bandas ou grupos

1. Abra **Pesquisar cenário** no painel **Reference Viewer**. Informe artista e faixa ou comece só pelo artista para consultar títulos. Confira a origem e o tema sugerido, baixe o PNG 1080 × 1920 e use a direção de arte com a foto do elenco ao criar o Frame Mestre. Para faixas sem letra disponível ou com interpretação em aberto, use **Usar minha letra ou resumo**.
2. Escolha a interação e a consequência em uma frase. Uma mão pode puxar a aba da folha, que vira a rampa de entrada da banda.
3. Use o Frame Mestre aprovado como primeira arte. Escolha como segunda arte a pose mais próxima do primeiro quadro da performance.
4. Para cada plano, marque começo e fim em quadros, ponto de contato, direção da luz, transformação da folha e posição final. Use um acento da faixa para a entrada da placa ou para o corte.
5. Exporte e confira os três quadros ao redor da emenda, a leitura dos personagens e a continuidade do áudio. Para variar o exemplo sem nova arte de mesa ou mão, troque as duas imagens passadas ao renderizador.

### Pesquisa de cenário no exemplo dos Beatles

Com **The Beatles** e **Don't Let Me Down**, o catálogo identifica Liverpool e a letra indica afeto. O fundo prévio usa céu azul, janelas âmbar e um cais recortado. A referência específica de Londres vem do registro da apresentação no telhado em Savile Row. [MusicBrainz](https://musicbrainz.org/artist/b10bbbfc-cf9e-42e0-be17-e2c3e1d2600d) · [História da faixa](https://www.thebeatles.com/dont-let-me-down-0)

O servidor consulta o catálogo MusicBrainz e o índice LRCLIB por nome e faixa. A classificação de tema em português e inglês é heurística. O texto da letra é processado em memória e o resultado inclui apenas tema, direção de arte e referências. A foto e o áudio entram pela importação do estúdio. [MusicBrainz API](https://musicbrainz.org/doc/MusicBrainz_API) · [LRCLIB API](https://lrclib.net/docs)

## Produzir por nome da banda

No **Reference Viewer**, escolha **Produzir por nome da banda**. O estúdio localiza uma faixa autorizada, busca a foto, prepara a direção de arte e mostra o Frame Mestre, a abertura e o primeiro plano quando disponíveis. **Aprovar e exportar MP4** confirma a revisão exibida e enfileira o render. Reabra a janela na mesma URL para acompanhar o trabalho ou baixar o resultado.

O acervo privado é `inbox/band-library.json`. Os arquivos devem estar diretamente em `inbox/`, que é ignorado pelo Git. Guarde a comprovação de autorização com o acervo.

```json
{
  "tracks": [
    {"artist":"Banda Exemplo","title":"Faixa","file":"faixa.m4a","authorization":"Autorização documentada para este clipe"}
  ],
  "photos": [
    {"artist":"Banda Exemplo","file":"elenco.jpg","authorization":"Imagem fornecida para este clipe"}
  ],
  "art": [
    {"artist":"Banda Exemplo","title":"Faixa","master":"elenco-papel.png","rig":"bocas.json","opening":"pop-up.png"}
  ]
}
```

`photos` é opcional quando a foto no Wikidata aponta para o Wikimedia Commons e traz licença compatível. Para consultar o Jamendo, configure `JAMENDO_CLIENT_ID` conforme os termos do serviço. O estúdio exige permissão de download e aceita CC BY ou CC0. Quando não encontra uma faixa elegível, pede um arquivo autorizado do acervo. [Termos da API Jamendo](https://devportal.jamendo.com/api_terms_of_use) · [Reutilização de imagens do Commons](https://commons.wikimedia.org/wiki/Commons:Reusing_content_outside_Wikimedia)

Para montar arte nova, configure `BAND_ART_PROVIDER` como o caminho absoluto de um executável local que receba, por ordem, a foto, o briefing em JSON e a pasta de saída. Ele entrega `frame.png` e `rig.json` com resolução e caixas de boca, podendo incluir `opening.png`. O rig segue [o esquema do exemplo de seis integrantes](../enhypen/rig.json). Sem gerador e sem kit de arte, o projeto fica aguardando o Frame Mestre detalhado.

Em um kit local, use `intro` para um primeiro plano em papel. `cover_crop` é opcional e indica os cantos do álbum nessa imagem em coordenadas normalizadas, na ordem esquerda, topo, direita e base. O render usa esse recorte na capa seguinte para ligar os dois planos. `placard: false` mantém a placa já incorporada à ilustração.

Esta produção usa os pivôs da capa, o ataque da música na passagem, reenquadramento e bocas calibradas. Quando o separador de voz ou o Rhubarb estiver indisponível, a exportação informa o método vocal realmente usado. Uma arte única e caixas de boca permitem visemas e movimento de cena. Coreografia corporal depende de poses ou recortes articulados próprios.

Referência de processo: [Create Paper-World Videos](https://github.com/lhlGitHub/create-paper-world-videos). A produção acima usa arte do estúdio e camadas originais.
