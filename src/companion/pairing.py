"""Pareamento QR do app companheiro com o PC — issue #260.

Base segura e honesta (sem transporte ainda):
- QR contém apenas token temporário de uso único + id opaco de pareamento;
  nunca senha, chave, IP/porta ou dado do cliente.
- No PC só ficam hashes (SHA-256) de token de pareamento e de sessão.
- Pareamento só ativa após confirmação no PC; revogação corta a sessão.
- Papel/contexto são herdados de quem gerou no PC (#259); membro nasce
  somente-leitura no celular por padrão.
- Relay/TLS/pinagem e a tela do celular são etapas seguintes aprovadas;
  este módulo não abre porta, não expõe o PC e não envia conteúdo a
  servidor algum.
"""
from __future__ import annotations

import hashlib
import json
import re
import secrets
import time
from dataclasses import dataclass, field

CONTEXTS = ("personal", "corporate")
ROLES = ("owner", "admin", "member", "read_only")
# Quem pode gerar convite no PC; membro/read_only nunca pareiam sozinhos.
INVITE_ROLES = ("owner", "admin")
COMPANION_LABEL = "conectado ao seu PC"


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def companion_role(pc_role: str) -> str:
    """Papel no celular: membro vira somente-leitura por padrão (#260)."""
    if pc_role not in ROLES:
        raise ValueError(f"papel desconhecido: {pc_role!r}")
    return "read_only" if pc_role == "member" else pc_role


def companion_status(pc_online: bool) -> dict:
    """Estado honesto quando o PC está desligado: sem resposta inventada."""
    if pc_online:
        return {"state": "online", "label": COMPANION_LABEL, "can_ask": True}
    return {
        "state": "pc_unavailable",
        "label": "PC indisponível",
        "can_ask": False,
        "message": "Seu PC está desligado ou sem conexão. "
        "Nenhuma resposta é inventada; tente de novo quando ele voltar.",
    }


@dataclass
class _Invite:
    pairing_id: str
    token_hash: str
    manual_hash: str
    owner_id: str
    role: str
    context: str
    expires_at: float
    attempts: int = 0
    claimed_device: str | None = None
    consumed: bool = False
    # Hash da sessao gerada no proprio aparelho (token nunca sai dele
    # em claro alem do header de autenticacao; aqui so o hash).
    claimed_session_hash: str | None = None


@dataclass
class _Device:
    device_id: str
    name: str
    owner_id: str
    role: str
    context: str
    session_hash: str
    session_expires_at: float
    revoked: bool = False


@dataclass
class PairingManager:
    """Estado de pareamento no PC (hashes apenas, auditoria sem segredo)."""

    invite_ttl_seconds: float = 300.0  # expiração curta, configurável
    session_ttl_seconds: float = 3600.0  # sessão curta, configurável
    max_attempts: int = 5
    _invites: dict = field(default_factory=dict)
    _devices: dict = field(default_factory=dict)
    audit: list = field(default_factory=list)

    def _log(self, event: str, **fields) -> None:
        # Auditoria nunca guarda token, código manual ou conteúdo.
        self.audit.append({"event": event, **fields})

    def create_invite(self, owner_id: str, role: str, context: str,
                      now: float | None = None) -> dict:
        """Botão 'Conectar celular' no PC: gera QR + código manual."""
        if role not in INVITE_ROLES:
            raise PermissionError("só owner/admin geram convite de pareamento")
        if context not in CONTEXTS:
            raise ValueError(f"contexto desconhecido: {context!r}")
        now = time.time() if now is None else now
        token = secrets.token_urlsafe(32)
        manual = "-".join(
            "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789")
                    for _ in range(4))
            for _ in range(2)
        )
        pairing_id = secrets.token_hex(8)
        self._invites[pairing_id] = _Invite(
            pairing_id=pairing_id, token_hash=_hash(token),
            manual_hash=_hash(manual), owner_id=owner_id,
            role=companion_role(role), context=context,
            expires_at=now + self.invite_ttl_seconds,
        )
        self._log("invite_created", pairing_id=pairing_id, context=context)
        qr_payload = json.dumps({
            "type": "pergunta-ai-companion", "version": 1,
            "pairing_id": pairing_id, "token": token,
            "label": COMPANION_LABEL,
        }, ensure_ascii=False)
        return {"pairing_id": pairing_id, "qr_payload": qr_payload,
                "manual_code": manual,
                "expires_at": now + self.invite_ttl_seconds}

    def claim(self, pairing_id: str, credential: str, device_name: str,
              now: float | None = None,
              session_hash: str | None = None) -> dict:
        """Celular lê o QR (ou digita o código): fica pendente no PC."""
        now = time.time() if now is None else now
        invite = self._invites.get(pairing_id)
        if invite is None or invite.consumed:
            raise PermissionError("convite inválido ou já utilizado")
        if now > invite.expires_at:
            invite.consumed = True
            raise PermissionError("convite expirado; gere um novo QR no PC")
        invite.attempts += 1
        if invite.attempts > self.max_attempts:
            invite.consumed = True
            self._log("invite_blocked", pairing_id=pairing_id)
            raise PermissionError("tentativas excedidas; convite bloqueado")
        is_manual = re.fullmatch(r"[A-Za-z0-9]{4}-[A-Za-z0-9]{4}",
                                 credential.strip())
        candidate = _hash(credential.strip().upper()) if is_manual \
            else _hash(credential)
        if not (secrets.compare_digest(candidate, invite.token_hash)
                or secrets.compare_digest(candidate, invite.manual_hash)):
            raise PermissionError("token/código incorreto")
        invite.consumed = True  # uso único: reutilizar é recusado
        invite.claimed_device = device_name
        invite.claimed_session_hash = session_hash
        self._log("invite_claimed", pairing_id=pairing_id,
                  device=device_name)
        return {"pairing_id": pairing_id, "device": device_name,
                "role": invite.role, "context": invite.context,
                "state": "pending_pc_confirmation"}

    def approve(self, pairing_id: str,
                now: float | None = None,
                owner_id: str | None = None) -> dict:
        """Confirmação no PC ativa o aparelho e emite a sessão.

        Com owner_id, so aprova convite da propria conta (isolamento).
        Se o aparelho gerou a propria sessao no claim (hash), nenhum
        token novo e emitido nem devolvido.
        """
        now = time.time() if now is None else now
        invite = self._invites.get(pairing_id)
        if (invite is None or invite.claimed_device is None
                or (owner_id is not None
                    and invite.owner_id != owner_id)):
            raise PermissionError("nenhum aparelho aguardando confirmação")
        session = None
        if invite.claimed_session_hash:
            session_hash = invite.claimed_session_hash
        else:
            session = secrets.token_urlsafe(32)
            session_hash = _hash(session)
        device_id = secrets.token_hex(8)
        self._devices[device_id] = _Device(
            device_id=device_id, name=invite.claimed_device,
            owner_id=invite.owner_id, role=invite.role,
            context=invite.context, session_hash=session_hash,
            session_expires_at=now + self.session_ttl_seconds,
        )
        del self._invites[pairing_id]
        self._log("device_approved", device_id=device_id)
        return {"device_id": device_id, "session_token": session,
                "role": invite.role, "context": invite.context,
                "label": COMPANION_LABEL}

    def reject(self, pairing_id: str,
               owner_id: str | None = None) -> bool:
        invite = self._invites.get(pairing_id)
        if invite is None or (owner_id is not None
                              and invite.owner_id != owner_id):
            return False
        self._invites.pop(pairing_id, None)
        self._log("invite_rejected", pairing_id=pairing_id)
        return True

    def list_pending(self, owner_id: str | None = None) -> list:
        """Aparelhos aguardando confirmacao (sem hash/segredo)."""
        return [{"pairing_id": i.pairing_id, "device": i.claimed_device,
                 "role": i.role, "context": i.context,
                 "expires_at": i.expires_at}
                for i in self._invites.values()
                if i.claimed_device is not None
                and (owner_id is None or i.owner_id == owner_id)]

    def list_devices(self, owner_id: str | None = None) -> list:
        """Aparelhos pareados para a tela do PC (sem hash/segredo)."""
        return [{"device_id": d.device_id, "name": d.name,
                 "role": d.role, "context": d.context,
                 "revoked": d.revoked}
                for d in self._devices.values()
                if owner_id is None or d.owner_id == owner_id]

    def revoke(self, device_id: str,
               owner_id: str | None = None) -> bool:
        device = self._devices.get(device_id)
        if device is None or (owner_id is not None
                              and device.owner_id != owner_id):
            return False
        device.revoked = True
        self._log("device_revoked", device_id=device_id)
        return True

    def revoke_all(self, owner_id: str | None = None) -> None:
        for device in self._devices.values():
            if owner_id is None or device.owner_id == owner_id:
                device.revoked = True
        self._log("devices_revoked_all")

    def pending_state(self, session_token: str,
                      now: float | None = None) -> dict | None:
        """Estado do aparelho que ja fez claim e aguarda o PC."""
        now = time.time() if now is None else now
        candidate = _hash(session_token)
        for invite in self._invites.values():
            if (invite.claimed_session_hash
                    and secrets.compare_digest(
                        candidate, invite.claimed_session_hash)):
                if now > invite.expires_at:
                    return None
                return {"state": "pending_pc_confirmation",
                        "can_ask": False, "role": invite.role,
                        "context": invite.context}
        return None

    # --- persistencia: somente hashes, nunca token em claro ---
    def to_dict(self) -> dict:
        return {
            "invites": [vars(i) for i in self._invites.values()],
            "devices": [vars(d) for d in self._devices.values()],
        }

    @classmethod
    def from_dict(cls, data: dict, **kwargs) -> "PairingManager":
        manager = cls(**kwargs)
        for raw in data.get("invites", []):
            invite = _Invite(**raw)
            manager._invites[invite.pairing_id] = invite
        for raw in data.get("devices", []):
            device = _Device(**raw)
            manager._devices[device.device_id] = device
        return manager

    def authenticate(self, session_token: str,
                     now: float | None = None) -> dict | None:
        """Sessão válida devolve papel/contexto; revogada/expirada, None."""
        now = time.time() if now is None else now
        candidate = _hash(session_token)
        for device in self._devices.values():
            if secrets.compare_digest(candidate, device.session_hash):
                if device.revoked or now > device.session_expires_at:
                    return None
                return {"device_id": device.device_id,
                        "owner_id": device.owner_id, "role": device.role,
                        "context": device.context}
        return None
