# Ensaio Banda de Papel — grupo de seis integrantes

Este diretório guarda a evolução de um teste com um frame mestre aprovado, quatro poses, uma versão de clipe e estudos para recortar os sapatos. O vídeo é uma montagem experimental, não uma demonstração de rig corporal completo.

- `master-aprovado.png`: frame mestre aprovado.
- `pose-2.png`, `pose-3.png`, `pose-4.png`: poses adicionais geradas a partir do frame.
- `clipe-banda-papel-v4.mp4`: música completa em 1080 × 1920, 12 fps, com troca de poses e piscadas independentes.
- `prova-pe-articulado.mp4`: prova de cinco segundos de rotação de um sapato; o restante do corpo está estático.
- `chapa-pe-gerada.png`, `chapa-sem-sapatos.png`, `rig-pe-louro.png` e `parte-*.png`: chapas e recortes experimentais. Algumas máscaras ainda produzem resíduos ou emendas, e personagens ao fundo têm membros encobertos.
- `rig.json`, `rig-pose-4.json` e `olhos-calibrados.json`: posições faciais calibradas para estas imagens. Não representam articulações completas dos seis integrantes.
- `visemas-completos.json`: marcações estimadas da voz agregada; não identificam qual integrante canta e não foram validadas foneticamente.
- `estados-v4.json` e `verificacao-v4.json`: roteiro e resultado da comparação de pixels das regiões das bocas em todos os quadros. Isso verifica a exportação, não a precisão do canto.

Os roteiros Python são registros dos ensaios locais. Eles esperam os arquivos de trabalho em `.tools/enhypen-test/`, inclusive a música e a voz separada, e dependem do ambiente Python com OpenCV, NumPy e FFmpeg. Para reproduzir, copie as mídias necessárias para essa pasta ignorada pelo Git e forneça novamente o áudio e a voz separada. Não são uma integração pronta à timeline ou ao motor universal.

Próximas etapas: reconstruir regiões encobertas e chapas limpas, criar e revisar braços e pernas por integrante, atribuir trechos vocais com evidência e validar visualmente a sincronia e as articulações antes de uma entrega final.
