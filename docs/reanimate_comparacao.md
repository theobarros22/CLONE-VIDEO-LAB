# Comparação opcional com Reanimate

O adaptador usa uma cópia local e somente leitura do [Reanimate](https://github.com/NiazMorshed2007/reanimate) (MIT), Bun e FFmpeg. Instale as dependências do Reanimate na própria cópia; não é necessário alterar bibliotecas externas. A cópia testada estava no commit `3f7a55a2986a84ca2173e86ee9127eefe31d046d`. Ela pode ficar em `.tools/reanimate` ou ser indicada pela variável `REANIMATE_DIR`.

```text
python scripts/reanimate_compare.py referencia.mp4 candidato.mp4 saida/comparacao --duration 2 --fps 24
```

O adaptador extrai quadros em diretório temporário, verifica que ambos os vídeos produziram a mesma quantidade e chama `compare.ts` com deslocamento zero, preservando diferenças de tempo. O relatório é gravado em `saida/comparacao`. A comparação reduz os quadros a 270×480, preservando proporções; é uma triagem visual e pode perder detalhes pequenos. Use a mesma cena e enquadramento para comparar pixels.

O relatório mede diferença de pixels e de atividade visual; ele não reconhece fonemas, não verifica áudio e não prova lip-sync correto. Para isso, compare também os eventos com uma anotação independente da voz e examine os quadros na resolução original. O Reanimate informa que Windows não é plataforma oficialmente testada; nesta máquina somente a comparação local de quadros foi exercitada.

Na versão testada, o resultado `pass.timing` considera início, fim e duração da janela de movimento, mas não considera `peakS`, embora o pico apareça na mesma linha do relatório. Confira o pico separadamente quando for relevante; picos de cenas ou cantores diferentes podem não ser comparáveis.
