# Production Readiness Gate (#136)

Gate determinístico e auditável antes de production: checks de
aplicação, configuração, ambiente, infraestrutura, IaC, segurança,
rede, banco, storage, backup/restore, observabilidade/telemetria,
deployment, scaling, HA, contrato de API, autenticação/autorização,
segredos (só referências), dependências, recursos, custo, health/
readiness/liveness, métricas, logs, traces, alertas, dashboards,
rollback, smoke e regressão.

- Sem evidência: `insufficient_data`, deployment bloqueado — nunca
  PASS inventado.
- Falha crítica (segurança, infraestrutura, banco, configuração,
  segredos, backup, observabilidade, health): FAIL com remediação.
- Warnings nunca mascaram failures.
- Evidência com segredo é rejeitada; o gate não modifica dados de
  production nem executa operações destrutivas; timeout declarado.
- Artefato machine-readable com evidências e trilha de auditoria.

Gaps honestos: ligação automática ao CI/CD real, coleta de evidência
dos ambientes reais e validação production-like seguem abertos.
