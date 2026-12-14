# /api/v1/ask ligado ao RAG (P0 #241)

Gap: a rota autenticada retornava `answer: null` porque o AgentRuntime
não chamava o pipeline de inteligência/RAG (a rota legada `/ask` chamava).

Correção:
- `ExecutionApplicationService` recebe `intelligence_system` opcional;
  quando o runtime não produz resposta, pergunta ao IntelligenceSystem.
- `get_execution_service` injeta o IntelligenceSystem real.
- Fontes do RAG são expostas em `result.data.sources`
  (`source`, `type`, `score`) — sem conteúdo de documento, sem inventar.
- `result.data.source`/`confidence` preservados.

Pendente após merge: atualizar Moto G7 para a main e provar
`/api/v1/ask` com fontes sobre dataset público (critério da #241);
qualidade formal fica para #242; modelo Groq configurável é o próximo P0.
