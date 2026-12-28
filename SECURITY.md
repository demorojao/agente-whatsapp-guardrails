# Segurança da demo pública
GitHub Pages (estático, público) → Cloudflare Worker (proxy) → Gemini API. Chave só em secret do Worker, nunca frontend/repo/log/erro.
Níveis: CORS restrito demorojao.github.io; mensagem ≤500, histórico ≤6, saída ≤300 tokens, modelo fixo gemini-3.5-flash-lite allowlist; guardrail determinístico antes LLM; CSP, no-store, nosniff, erros genéricos; chave sem billing = teto natural; rotação se vazar; secret scanning GitHub.
Deploy: Worker agente-whatsapp-proxy.joao-joukoski.workers.dev, secret GEMINI_API_KEY no painel Cloudflare, Pages main /docs.
