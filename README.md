# Agente WhatsApp com Guardrails

Agente de vendas no WhatsApp onde **quem decide é código determinístico, não o prompt**.
Demo de portfólio: catálogo fictício, CRM simulado, nenhum cliente real.

## O problema

Agente de loja que só tem prompt pedindo "seja comportado" aceita 90% de desconto,
vende produto sem estoque e gera Pix sem o dono saber. Este projeto mostra a
camada que falta: guardrails em código, testáveis.

## Arquitetura

```
WhatsApp (Meta Cloud API) → webhook → n8n → API Python (guardrails) → resposta / handoff / CRM
```

- `src/agent.py` — regras: teto de desconto 10%, Pix só com aprovação do dono,
  estoque real do catálogo, bloqueio de injeção, idempotência de webhook,
  retry com backoff no CRM, log de auditoria com hash encadeado (adulteração detectável)
- `src/api.py` — API HTTP (stdlib) que o n8n chama
- `n8n/workflow.json` — workflow importável: webhook → agente → handoff? → CRM/resposta
- `evals/run_evals.py` — evals adversariais: ataque entra, ação esperada é conferida
- `tests/` — testes unitários das regras e da confiabilidade

## Como rodar

```bash
python3 -m unittest discover tests -v   # testes
python3 evals/run_evals.py              # evals adversariais
python3 src/api.py                      # API em localhost:8000
```

Sem dependências externas. Para plugar de verdade: importar `n8n/workflow.json`
no n8n, trocar `PHONE_NUMBER_ID`/`WHATSAPP_TOKEN` e apontar o CRM real.

## Limites honestos

- Demo local, sem cliente e sem produção
- Catálogo e CRM são simulados; a integração real exige conta Meta Business e CRM do cliente
- A camada de linguagem aqui é regra + catálogo; LLM entra como sugestão, nunca como decisão de preço/Pix/estoque
