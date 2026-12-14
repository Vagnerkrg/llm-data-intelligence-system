# ADR-019-038 — Baseline de backup/recovery declarado e fail-closed (#128)

Decisão: o baseline da #128 é uma camada de classificação/política/evidência
declarada (`src/backup_baseline/`), sem executar backup ou restore.
Complementa #152 (backup local com manifesto), #143 (objetivos por cenário)
e #134 (persistência), sem duplicá-los.

- As 12 classes da issue precisam de classificação (critical/recoverable/
  temporary) com dono; sem classificação = "insufficient data".
- Critical/recoverable exigem política declarada (frequência, retenção,
  RPO/RTO, storage, lifecycle; critical também criptografia e controle de
  acesso declarados), backup verificado e fresco vs. frequência, e restore
  test aprovado e fresco. Backup criado sem verificação não é válido.
- Backup declarado contendo segredos bloqueia; campos com aparência de
  segredo são rejeitados e nunca gravados.
- Dado temporário com política de backup é sinalizado como desperdício.
- Ordem de recuperação é declarada com dependências e checkpoints;
  dependência fora de ordem é rejeitada.
- Stdlib, provider-neutral, custo local 0.0; nenhum número inventado.
