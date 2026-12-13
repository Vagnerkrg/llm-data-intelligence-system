"""Gateway de cobranca real -- nucleo preparatorio (issue #240).

Provider-neutral e sem rede: nenhum gateway e chamado, nenhuma conta e
criada e nenhum cartao e armazenado. O modulo define o contrato seguro
que a integracao real (Mercado Pago PF na validacao; Asaas com CNPJ)
deve cumprir quando -- e somente quando -- houver aprovacao explicita
do Vagner + validacao com contador:

- ambiente sandbox obrigatorio antes de producao;
- checkout hospedado pelo gateway (cartao nunca passa pelo produto);
- webhook assinado (HMAC) e idempotente: evento repetido nao duplica
  direito de uso, evento forjado e recusado;
- direito de uso so apos pagamento confirmado; cancelamento revoga
  conforme o ciclo de vida (#214);
- segredos apenas por nome; valores nunca entram neste modulo.
"""

from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass, field

GATEWAY_HYPOTHESES = ("mercado_pago_pf", "asaas_cnpj")
ENVIRONMENTS = ("sandbox", "production")
WEBHOOK_EVENT_TYPES = (
    "payment_confirmed",
    "payment_failed",
    "subscription_canceled",
)
REQUIRED_SECRET_NAMES = ("GATEWAY_API_KEY", "GATEWAY_WEBHOOK_SECRET")


@dataclass
class GatewayConfig:
    """Configuracao declarada; valores de segredo nunca entram aqui."""

    gateway: str
    environment: str = "sandbox"
    owner_approved: bool = False
    accountant_validated: bool = False
    sandbox_verified: bool = False
    configured_secret_names: tuple = ()
    price_approved: bool = False

    def __post_init__(self) -> None:
        if self.gateway not in GATEWAY_HYPOTHESES:
            raise ValueError(f"gateway nao aprovado como hipotese: {self.gateway}")
        if self.environment not in ENVIRONMENTS:
            raise ValueError(f"ambiente invalido: {self.environment}")

    def blockers(self) -> tuple:
        out = []
        if not self.owner_approved:
            out.append("owner_not_approved")
        if not self.accountant_validated:
            out.append("accountant_not_validated")
        if not self.price_approved:
            out.append("price_not_approved")
        for name in REQUIRED_SECRET_NAMES:
            if name not in self.configured_secret_names:
                out.append(f"missing_secret:{name}")
        if self.environment == "production" and not self.sandbox_verified:
            out.append("sandbox_not_verified")
        return tuple(out)

    @property
    def ready(self) -> bool:
        return not self.blockers()

    def public_status(self) -> dict:
        return {
            "gateway": self.gateway,
            "environment": self.environment,
            "ready": self.ready,
            "blockers": list(self.blockers()),
            "secret_names": list(REQUIRED_SECRET_NAMES),
        }


def checkout_request(config: GatewayConfig, *, account_id: str,
                     plan_id: str, amount_cents: int) -> dict:
    """Monta o pedido de checkout hospedado; sem dados de cartao.

    Valor vem da configuracao aprovada (#213); nenhum preco e inventado
    aqui. Sem gate completo, o pedido e recusado (fail-closed).
    """
    if not config.ready:
        raise PermissionError(f"gateway bloqueado: {config.blockers()}")
    if not account_id or not plan_id:
        raise ValueError("account_id e plan_id obrigatorios")
    if amount_cents <= 0:
        raise ValueError("amount_cents deve ser positivo (configuracao aprovada)")
    return {
        "gateway": config.gateway,
        "environment": config.environment,
        "account_id": account_id,
        "plan_id": plan_id,
        "amount_cents": amount_cents,
        "currency": "BRL",
        "hosted_checkout": True,
        "card_data_collected": False,
    }


def verify_webhook_signature(payload: bytes, signature: str,
                             secret: bytes) -> bool:
    """HMAC-SHA256 em tempo constante; segredo vem do cofre, nao daqui."""
    if not payload or not signature or not secret:
        return False
    expected = hmac.new(secret, payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature.strip().lower())


@dataclass
class WebhookProcessor:
    """Aplica eventos confirmados uma unica vez (idempotencia)."""

    _seen_event_ids: set = field(default_factory=set)
    entitled_accounts: set = field(default_factory=set)

    def apply(self, *, event_id: str, event_type: str,
              account_id: str, signature_valid: bool) -> dict:
        if not signature_valid:
            return {"applied": False, "reason": "invalid_signature"}
        if event_type not in WEBHOOK_EVENT_TYPES:
            return {"applied": False, "reason": "unknown_event_type"}
        if not event_id or not account_id:
            return {"applied": False, "reason": "missing_ids"}
        if event_id in self._seen_event_ids:
            return {"applied": False, "reason": "duplicate_event"}
        self._seen_event_ids.add(event_id)
        if event_type == "payment_confirmed":
            self.entitled_accounts.add(account_id)
        elif event_type in ("payment_failed", "subscription_canceled"):
            self.entitled_accounts.discard(account_id)
        return {
            "applied": True,
            "entitled": account_id in self.entitled_accounts,
        }

    def entitled(self, account_id: str) -> bool:
        return account_id in self.entitled_accounts
