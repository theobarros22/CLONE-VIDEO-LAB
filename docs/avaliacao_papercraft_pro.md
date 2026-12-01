# Avaliação: Papercraft Pro e Banda de Papel

Referência: [Papercraft Pro](https://github.com/Liatach/papercraft-pro), revisão `c29cc375d54db6e30a9eab41cabc7bab5caec05d`.

## Encaixe no projeto

O Papercraft Pro 0.18.0 é uma extensão para Blender 4.2 ou superior que desdobra modelos 3D para moldes de papel, cria abas e gera um rig para dobrar e montar as peças. As ideias de árvore de dobradiças, espessura e controle de sobreposição podem orientar uma futura pesquisa com objetos de papel em 3D. Não são um rig de dança 2D pronto e não fornecem segmentação de uma foto, atribuição de cantores, sincronização labial ou conversão automática para a estética Banda de Papel.

O repositório externo declara GPL-3.0-or-later; este projeto declara MIT. Não foi copiado código nem incorporada dependência do Papercraft Pro. Uma possível distribuição conjunta ou derivada exige análise de licença específica antes da integração; não presumir que a separação em processos resolva todas as obrigações.

## Verificação realizada

Uma cópia local ignorada pelo Git foi consultada sem alteração. Com o Python e NumPy disponíveis, executaram-se os testes de geometria do próprio projeto para um cubo de seis faces e uma esfera de 144 faces: ambos passaram nas verificações de interseção e reconstrução. A esfera reportou 16 abas tocando peças vizinhas. O Blender não estava disponível no PATH, portanto não foi testada a extensão, o rig no Blender, a exportação SVG/PDF ou o fluxo completo do estúdio. Nenhum ganho de qualidade ou desempenho do motor foi medido.

## Melhoria independente aplicada

`scripts/rig_mask_qc.py` conta componentes conectados da transparência de um recorte RGBA e informa a proporção de pixels fora do maior componente. Por exemplo:

```text
python scripts/rig_mask_qc.py docs/examples/enhypen/rig-pe-louro.png
```

Com limiar alfa 16, o teste do pé encontrou um componente e zero pixels destacados; os oito recortes experimentais de sapatos também apresentaram um componente cada. Isso não prova que o contorno, as sombras, a chapa de fundo, as juntas ou o movimento estejam corretos: uma máscara conectada ainda pode produzir a emenda visível no vídeo. A revisão de quadros e a análise da música continuam necessárias. O comando é de inspeção e não altera os arquivos.

Próximo experimento relevante: testar um recorte reconstruído e sua chapa em repouso e em ângulos de movimento, comparando as junções e sombras com o frame aprovado. Usar o Papercraft Pro somente se houver um modelo 3D apropriado e uma pergunta específica que seu rig de dobraduras possa responder.
