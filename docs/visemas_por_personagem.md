# Mapeamento de bocas no motor Foto Real

O renderizador aceita no objeto EDL o campo opcional `mapa_personagens`. Cada chave é o identificador do cantor (`john`, `paul`, `george`, `ringo`); o valor é o índice inteiro, começando em zero, dos rostos detectados **na cena vertical recortada**, ordenados da esquerda para a direita. A atribuição é editorial: detecção facial não identifica automaticamente quem é quem.

```json
{"mapa_personagens": {"john": 1, "paul": 0}}
```

Índices inexistentes ou repetidos são rejeitados. Sem o campo, o comportamento legado continua usando uma boca. A interface ainda não oferece um seletor visual ou uma prévia dos índices; portanto, não presuma que uma pessoa é o índice desejado sem inspecionar a detecção. O motor Tinta ainda cria um único boneco e não suporta múltiplas bocas independentes; o campo opcional `"personagem_tinta": "john"` escolhe quais eventos controlam esse boneco. Sem ele, mantém-se a escolha legada.

Os visemas automáticos são estimativas. Compare-os com uma referência fonética e revise o enquadramento e a direção de arte antes de publicar o vídeo.
