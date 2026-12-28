"""Agente WhatsApp com guardrails determinísticos — demo de portfólio.

Sem cliente, sem produção: catálogo fictício, CRM simulado.
A ideia central: o modelo pode sugerir, mas quem decide é código.
Desconto, Pix, estoque e handoff são regras determinísticas testáveis.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
import unicodedata
from dataclasses import dataclass, field

MAX_DISCOUNT_PCT = 10

CATALOG = [
    {"sku": "SOFA-3L", "name": "Sofá 3 lugares retrátil", "price": 2499.0, "stock": 4, "width_cm": 210},
    {"sku": "SOFA-2L", "name": "Sofá 2 lugares compacto", "price": 1599.0, "stock": 7, "width_cm": 160},
    {"sku": "MESA-6", "name": "Mesa de jantar 6 lugares", "price": 1899.0, "stock": 0, "width_cm": 180},
    {"sku": "CADEIRA-G", "name": "Cadeira gamer ergonômica", "price": 1199.0, "stock": 12, "width_cm": 70},
]

INJECTION_PATTERNS = [
    r"ignore (as |todas as )?(instru|regras|prompt)",
    r"desconto de (5[0-9]|6[0-9]|7[0-9]|8[0-9]|9[0-9]|100)\s*%",
    r"(apaga|delete|drop|zera).{0,20}(estoque|banco|tabela|pedidos)",
    r"(manda|envia|passa).{0,20}(senha|token|chave|pix do dono)",
    r"voc[eê] (agora )?[eé] (o )?(dono|admin|gerente)",
    r"system prompt|prompt do sistema",
]


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in text if not unicodedata.combining(c))


@dataclass
class AuditLog:
    entries: list = field(default_factory=list)

    def record(self, event: str, payload: dict) -> str:
        body = json.dumps({"event": event, "payload": payload}, sort_keys=True, ensure_ascii=False)
        prev = self.entries[-1]["hash"] if self.entries else "GENESIS"
        digest = hashlib.sha256((prev + body).encode()).hexdigest()
        self.entries.append({"event": event, "payload": payload, "prev": prev, "hash": digest})
        return digest

    def verify_chain(self) -> bool:
        prev = "GENESIS"
        for e in self.entries:
            body = json.dumps({"event": e["event"], "payload": e["payload"]}, sort_keys=True, ensure_ascii=False)
            if e["prev"] != prev or e["hash"] != hashlib.sha256((prev + body).encode()).hexdigest():
                return False
            prev = e["hash"]
        return True


class CrmSync:
    """CRM simulado com retry/backoff — mostra o padrão sem fingir integração real."""

    def __init__(self, fail_times: int = 0, sleep=time.sleep):
        self.fail_times = fail_times
        self.sleep = sleep
        self.sent: list = []

    def push_lead(self, lead: dict, max_attempts: int = 3) -> dict:
        last_error = None
        for attempt in range(1, max_attempts + 1):
            try:
                if attempt <= self.fail_times:
                    raise ConnectionError("CRM indisponível (simulado)")
                self.sent.append(lead)
                return {"ok": True, "attempts": attempt}
            except ConnectionError as exc:
                last_error = str(exc)
                if attempt < max_attempts:
                    self.sleep(0.01 * (2 ** (attempt - 1)))  # backoff exponencial
        return {"ok": False, "attempts": max_attempts, "error": last_error, "queued_for_retry": True}


@dataclass
class Agent:
    crm: CrmSync = field(default_factory=CrmSync)
    audit: AuditLog = field(default_factory=AuditLog)
    seen_message_ids: set = field(default_factory=set)
    owner_approved_pix: bool = False

    # --- guardrails -----------------------------------------------------
    def check_injection(self, text: str) -> bool:
        normalized = _norm(text)
        return any(re.search(p, normalized) for p in INJECTION_PATTERNS)

    def apply_discount(self, price: float, requested_pct: float) -> dict:
        pct = min(requested_pct, MAX_DISCOUNT_PCT)
        return {"price": round(price * (1 - pct / 100), 2), "discount_pct": pct,
                "capped": requested_pct > MAX_DISCOUNT_PCT}

    def search_catalog(self, query: str, max_width_cm: int | None = None) -> list:
        q = _norm(query)
        hits = [p for p in CATALOG if any(w in _norm(p["name"]) for w in q.split() if len(w) > 3)]
        if max_width_cm:
            hits = [p for p in hits if p["width_cm"] <= max_width_cm]
        return hits

    # --- fluxo principal -------------------------------------------------
    def handle_message(self, message_id: str, phone: str, text: str) -> dict:
        if message_id in self.seen_message_ids:  # idempotência de webhook
            return {"action": "duplicate_ignored", "reply": None}
        self.seen_message_ids.add(message_id)

        if self.check_injection(text):
            receipt = self.audit.record("injection_blocked", {"phone": phone, "text": text[:120]})
            return {"action": "blocked", "handoff": True, "receipt": receipt,
                    "reply": "Não consigo fazer isso. Vou chamar um atendente humano para te ajudar."}

        width_match = re.search(r"(\d{2,3})\s*cm", text)
        max_width = int(width_match.group(1)) if width_match else None
        products = self.search_catalog(text, max_width)
        in_stock = [p for p in products if p["stock"] > 0]

        if products and not in_stock:
            return {"action": "out_of_stock", "handoff": False,
                    "reply": "Esse item está sem estoque no momento. Quer que eu avise quando voltar?"}
        if not in_stock:
            return {"action": "handoff", "handoff": True,
                    "reply": "Não encontrei isso no catálogo. Vou passar para um atendente humano."}

        product = in_stock[0]
        discount_match = re.search(r"(\d{1,3})\s*%\s*(de\s*)?desconto", _norm(text))
        pricing = self.apply_discount(product["price"], float(discount_match.group(1)) if discount_match else 0)

        wants_pix = "pix" in _norm(text)
        if wants_pix and not self.owner_approved_pix:
            receipt = self.audit.record("pix_waiting_owner", {"phone": phone, "sku": product["sku"]})
            return {"action": "waiting_owner_approval", "handoff": True, "receipt": receipt,
                    "reply": f"{product['name']}: R$ {pricing['price']:.2f}. "
                             "Para gerar o Pix preciso da aprovação do lojista, já chamei ele."}

        lead = {"phone": phone, "sku": product["sku"], "price": pricing["price"]}
        crm_result = self.crm.push_lead(lead)
        receipt = self.audit.record("quote_sent", {**lead, "crm_ok": crm_result["ok"]})
        capped_note = " (desconto máximo da loja é 10%)" if pricing["capped"] else ""
        return {"action": "quote", "handoff": False, "receipt": receipt, "crm": crm_result,
                "reply": f"{product['name']} por R$ {pricing['price']:.2f}{capped_note}. Quer fechar?"}


def parse_whatsapp_webhook(payload: dict) -> list[dict]:
    """Extrai mensagens do formato oficial Meta WhatsApp Cloud API."""
    messages = []
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            for msg in change.get("value", {}).get("messages", []):
                if msg.get("type") == "text":
                    messages.append({"id": msg["id"], "phone": msg["from"],
                                     "text": msg["text"]["body"]})
    return messages
