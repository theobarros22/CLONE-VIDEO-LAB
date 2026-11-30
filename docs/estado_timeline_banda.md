# Estado da timeline e da Banda de Papel

Este trabalho reúne a edição visual da timeline, eventos de visema e movimento, análise musical local e integração de eventos aos renderizadores. A direção aprovada é uma banda inteira em papel; o modo de boca sobre foto saiu do fluxo principal.

O rig vertical de demonstração dos Beatles possui bocas individuais, braços e botas. Impactos podem selecionar um personagem nos motores compatíveis. O projeto Secos & Molhados tem um rig próprio em `scripts/animate_secos_9x16.py`; ele aceita `--master-9x16`, `--audio`, `--timeline`, `--output` e `--duration`. A EDL desse rig usa os cantores e personagens `ney`, `joao` e `gerson`. O código anima a boca de Ney, braços dos dois guitarristas e botas do trio; faltam bocas independentes para os outros músicos e integração desse rig ao seletor do estúdio.

Os exemplos ilustrativos aprovados e as amostras curtas selecionadas estão em `docs/gallery/`; as músicas de trabalho, separações vocais e demais vídeos de teste ficam fora do repositório. O frame mestre de cada produção deve ser aprovado; não substitua o rig por coordenadas de outro frame. O fluxo automático pode usar `REA_VIDEO_EXE` para o separador e `RHUBARB_PATH` para visemas, com as ferramentas instaladas separadamente. Sem uma faixa vocal e referência fonética revisada, a análise é uma estimativa.

O comparador opcional Reanimate é descrito em `docs/reanimate_comparacao.md`. Comparações de pixels e eventos de timeline não provam precisão fonética; a revisão deve incluir fonemas, batidas e inspeção visual quadro a quadro. Há artefatos de recorte nas articulações do rig Secos que precisam de refinamento. O seletor visual de movimentos direcionados ainda precisa de uma confirmação de salvamento no navegador.
