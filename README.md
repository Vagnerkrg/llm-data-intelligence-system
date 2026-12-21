# LLM Data Intelligence System

Projeto de **Ciência de Dados e Engenharia de IA** em desenvolvimento contínuo, voltado ao estudo e à construção de um sistema capaz de analisar dados estruturados com apoio de modelos de linguagem.

> **Estado:** em desenvolvimento e evolução. Esta página apresenta a base conceitual e alguns resultados públicos do projeto; a implementação completa não está exposta neste repositório.

## Objetivo

Investigar como transformar planilhas e bases tabulares em respostas compreensíveis, rastreáveis e úteis para análise, combinando processamento de dados, recuperação de contexto e geração de linguagem natural.

Perguntas típicas exploradas pelo projeto:

- Qual categoria concentrou o maior volume no período?
- Onde estão as principais variações e anomalias?
- Quais registros sustentam determinada conclusão?
- Como resumir uma base sem inventar números?

## Conceitos estudados

- **LLMs e agentes de IA** para interpretação de perguntas em linguagem natural;
- **RAG (Retrieval-Augmented Generation)** para recuperar contexto antes da resposta;
- **embeddings e busca vetorial** para localizar trechos relevantes;
- **pipelines de dados** para limpeza, padronização e análise de CSV/XLSX;
- **respostas com fontes** para rastrear a origem dos valores apresentados;
- **avaliação de qualidade** com casos conferíveis e conjuntos de regressão;
- **APIs e interfaces** para experimentação controlada do fluxo de análise.

## Como o projeto foi desenvolvido

O desenvolvimento avançou em etapas incrementais: preparação e tratamento dos dados, indexação de resumos, recuperação de contexto, geração de respostas, validação numérica e testes automatizados. Cada etapa foi tratada como experimento de engenharia, com atenção a reprodutibilidade, isolamento de dados e redução de respostas sem evidência.

Entre os aprendizados públicos do projeto estão:

- separar cálculo determinístico de geração de texto;
- preservar fontes junto às respostas;
- medir qualidade com casos verificáveis, sem remover casos difíceis;
- tratar planilhas sem apagar silenciosamente registros problemáticos;
- manter segredos fora do código e dos materiais públicos.

## Tecnologias e temas

`Python` · `Pandas` · `NumPy` · `Scikit-Learn` · `FastAPI` · `RAG` · `Embeddings` · `LLM Agents` · `Data Pipelines` · `Testes automatizados`

## Exemplo público

O arquivo [examples/vendas-exemplo.csv](examples/vendas-exemplo.csv) contém dados sintéticos usados apenas para ilustrar o formato de uma base tabular de vendas.

## Organização desta página

Este repositório público é uma **vitrine enxuta do projeto**. Ele reúne apresentação, visão geral e exemplo sintético. Código interno, experimentos em andamento e detalhes de implementação ficam fora da exposição pública enquanto o sistema continua sendo desenvolvido.

## Autor

**Vagner Ferreira** — Cientista de Dados | Engenheiro de IA

- GitHub: https://github.com/Vagnerkrg
- Site: https://vagner.is-a.dev
- E-mail profissional: vagnerdev01@gmail.com

## Direitos e uso

Copyright © 2026 Vagner Ferreira. Todos os direitos reservados.

A visualização deste material não concede licença de cópia, modificação, distribuição ou exploração comercial. Consulte [LICENSE](LICENSE) e [NOTICE](NOTICE).
