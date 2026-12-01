# Ensaio Banda de Papel — grupo de seis integrantes

Este diretório guarda a evolução de um teste com um frame mestre aprovado, cinco poses, versões do clipe e estudos para recortar os sapatos. A versão 5 foi aprovada pelo usuário. O vídeo é uma montagem experimental, não uma demonstração de rig corporal completo.

A opção criativa [Mundo de Papel](../mundo-de-papel/) tem uma abertura em dois planos e instruções para encaixá-la na performance da versão 5.

- `master-aprovado.png`: frame mestre aprovado.
- `pose-2.png`, `pose-3.png`, `pose-4.png`, `pose-5.png`: poses adicionais geradas a partir do frame.
- `clipe-banda-papel-v5.mp4`: versão aprovada com placa superior acrescentada a pedido, música completa em 1080 × 1920, 12 fps, troca de poses e piscadas independentes. A versão 4 também foi preservada.
- `placa-titulo.png` e `criar_placa.py`: placa com o título da música e o nome da banda e seu gerador.
- `prova-pe-articulado.mp4`: prova de cinco segundos de rotação de um sapato; o restante do corpo está estático.
- `prova-pe-junta-v2.mp4`: novo ensaio de cinco segundos com uma camada fixa sobre a junção e movimento baseado em batidas estimadas. Uma linha clara ainda aparece em uma posição extrema; o teste não foi integrado ao clipe completo.
- `prova-pe-junta-v3.mp4`: correção experimental da junção de um pé para movimento limitado entre -4 e 0 graus. `junta-cinco-angulos.png` e `inspecao-60-quadros.jpg` registram a inspeção do recorte e dos 60 quadros do ensaio. As marcas brancas observadas antes não ficaram aparentes nessa inspeção; isso não valida outras amplitudes, personagens ou o clipe completo.
- `chapa-sem-maos.png`, `mao-*.png`, `maos-qa.json` e `contato-maos.png`: chapa e doze recortes candidatos de mão, dois por integrante. A máscara `01_b` foi restringida para reduzir a inclusão da orelha e a ponta de um dedo recebeu reconstrução localizada. A cobertura `cobertura-punho-01b.png` reduz a abertura do punho parado. `prova-mao-01b-*.png` mostra os testes em 0° e ±4°; ainda há marcas junto aos dedos e ao rosto. Outros recortes tiveram fragmentos eliminados. Todos exigem revisão visual antes do uso.
- `prova-mao-v1.mp4` e `inspecao-mao-60-quadros.jpg`: prova de cinco segundos com rotação de uma mão no pulso em batidas estimadas e inspeção dos 60 quadros. Não é um rig de antebraço no cotovelo, nem valida os demais personagens ou o clipe completo.
- `prova_seis_maos.py` e `seis-maos-*.png`: estudo estático de doze mãos em 0° e ±3°. Os pivôs são aproximados, há sobreposições e riscos de emenda a revisar; as imagens não validam a coreografia.
- `prova-seis-maos-canto.mp4` e `prova-seis-maos-60-quadros.jpg`: ensaio de cinco segundos com doze mãos girando no pulso, bocas usando a mesma marcação vocal estimada e piscar individual. Os 60 quadros foram decodificados; as mãos se movem pouco, o corpo permanece em uma única pose e não existe identificação de cantores nem validação fonética. Não é um clipe completo nem rig de braços no cotovelo.
- `prova-antebraco-03.mp4`, `antebraco-03-rgba.png` e `antebraco-03-60-quadros.jpg`: teste de cinco segundos de um único antebraço girando rigidamente em torno do cotovelo, guiado por batidas estimadas. O ensaio agora percorre o compositor genérico e o mesmo `rig-joints-v1.json` que a timeline deve usar; a chapa `chapa-antebraco-03.png` e os quadros em 0° e ±4° registram o preparo e a inspeção. Os outros membros e a sincronização vocal individual não foram concluídos; esta prova não substitui a validação do clipe completo.
- `chapa-pe-gerada.png`, `chapa-sem-sapatos.png`, `rig-pe-louro.png` e `parte-*.png`: chapas e recortes experimentais. Algumas máscaras ainda produzem resíduos ou emendas, e personagens ao fundo têm membros encobertos.
- `rig.json`, `rig-pose-4.json` e `olhos-calibrados.json`: posições faciais calibradas para estas imagens. Não representam articulações completas dos seis integrantes.
- `rig-joints-v1.json`: primeiro mapa por integrante com os quatro pivôs que o renderizador aceita (`forearm_left`, `forearm_right`, `heel_left` e `heel_right`). Todos estão limitados a movimentos curtos de papel (`±4°` para antebraços e `-4°..0°` para calcanhares). O arquivo é um layout a revisar: declara a origem e o limite de cada movimento, mas não afirma que os 24 recortes RGBA já foram extraídos ou aprovados.
- `visemas-completos.json`: marcações estimadas da voz agregada; não identificam qual integrante canta e não foram validadas foneticamente.
- `estados-v5.json` e `verificacao-v5.json`: roteiro e resultado da comparação de pixels das regiões das bocas em todos os quadros da versão 5 anterior à sobreposição da placa. Isso verifica a exportação, não a precisão do canto. Os registros da versão 4 também foram preservados.

Os roteiros Python são registros dos ensaios locais. Eles esperam os arquivos de trabalho em `.tools/enhypen-test/`, inclusive a música e a voz separada, e dependem do ambiente Python com OpenCV, NumPy e FFmpeg. Para reproduzir, copie as mídias necessárias para essa pasta ignorada pelo Git e forneça novamente o áudio e a voz separada. Não são uma integração pronta à timeline ou ao motor universal.

Próximas etapas: reconstruir regiões encobertas e chapas limpas, criar e revisar braços e pernas por integrante, atribuir trechos vocais com evidência e validar visualmente a sincronia e as articulações antes de uma entrega final.
