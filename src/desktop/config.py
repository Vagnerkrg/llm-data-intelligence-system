"""Configuração do app PC (on-premise) do Pergunta aí — issue #259.

Princípios (decisões do Vagner, 2026-12-13):
- App nativo com janela própria (.exe), nunca abrir no navegador.
- Dados do cliente ficam na máquina do cliente: banco/índices locais,
  nada do conteúdo sobe para o servidor do Vagner por padrão.
- Interface/API locais só em loopback; expor na rede exige opção
  explícita e gera aviso.
- Limites de upload maiores que o SaaS e configuráveis, sem número
  mágico: os padrões finais só após medição em PC real (teste #249).
  Por isso os limites nascem ``None`` (= ainda não calibrados) e a
  validação só bloqueia quando um limite foi configurado.
- Assentos de máquina/acessos pagos e paywall fail-closed são do
  servidor (#209/#255); este módulo nunca se auto-libera.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

APP_NAME = "Pergunta aí"
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "::1", "localhost"})
SUPPORTED_EXTENSIONS = frozenset(
    {".csv", ".xlsx", ".pdf", ".docx", ".txt", ".md"}
)
CONTEXTS = ("personal", "corporate")
ROLES = ("owner", "admin", "member", "read_only")

# Permissões locais (alinhado a #199: membro corporativo só leitura).
# Membro não apaga arquivo nem gerencia usuários (critério da #259).
ROLE_PERMISSIONS = {
    "owner": frozenset(
        {"ask", "upload", "delete_file", "manage_users", "manage_license"}
    ),
    "admin": frozenset({"ask", "upload", "delete_file", "manage_users"}),
    "member": frozenset({"ask", "upload"}),
    "read_only": frozenset({"ask"}),
}


def can(role: str, action: str) -> bool:
    """True se o papel local pode a ação; papel desconhecido = negado."""
    return action in ROLE_PERMISSIONS.get(role, frozenset())


def default_data_dir(env: dict | None = None, platform: str | None = None) -> Path:
    """Pasta de dados locais do cliente (nunca dentro da instalação)."""
    env = os.environ if env is None else env
    override = env.get("PERGUNTA_AI_DATA_DIR")
    if override:
        return Path(override)
    platform = os.name if platform is None else platform
    if platform == "nt":
        base = env.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "PerguntaAi"
    return Path.home() / ".pergunta-ai"


def _optional_positive_int(env: dict, name: str) -> int | None:
    raw = env.get(name)
    if raw is None or raw.strip() == "":
        return None
    value = int(raw)  # ValueError sobe: config inválida falha claro
    if value <= 0:
        raise ValueError(f"{name} deve ser positivo, recebido: {value}")
    return value


@dataclass(frozen=True)
class DesktopConfig:
    """Configuração explícita do cliente PC; sem segredo aqui dentro."""

    data_dir: Path
    host: str = "127.0.0.1"
    port: int = 0  # 0 = porta efêmera livre, escolhida na abertura
    allow_lan: bool = False
    # Limites configuráveis; None = ainda não calibrado (medição #249),
    # nunca um número inventado. Configurar muda o comportamento sem
    # recompilar (critério de aceite da #259).
    max_file_bytes: int | None = None
    max_files: int | None = None
    max_total_bytes: int | None = None
    warnings: tuple = field(default_factory=tuple)

    @classmethod
    def from_env(cls, env: dict | None = None) -> "DesktopConfig":
        env = os.environ if env is None else env
        host = env.get("PERGUNTA_AI_DESKTOP_HOST", "127.0.0.1")
        allow_lan = env.get("PERGUNTA_AI_DESKTOP_ALLOW_LAN", "") == "1"
        warnings = []
        if host not in LOOPBACK_HOSTS:
            if not allow_lan:
                raise ValueError(
                    "host fora de loopback exige "
                    "PERGUNTA_AI_DESKTOP_ALLOW_LAN=1 (explícito)"
                )
            warnings.append(
                "AVISO: interface local exposta na rede local por opção "
                "explícita; dados do cliente podem ficar acessíveis a "
                "outros dispositivos da rede."
            )
        port = int(env.get("PERGUNTA_AI_DESKTOP_PORT", "0"))
        if not 0 <= port <= 65535:
            raise ValueError(f"porta inválida: {port}")
        return cls(
            data_dir=default_data_dir(env),
            host=host,
            port=port,
            allow_lan=allow_lan,
            max_file_bytes=_optional_positive_int(
                env, "PERGUNTA_AI_DESKTOP_MAX_FILE_BYTES"
            ),
            max_files=_optional_positive_int(env, "PERGUNTA_AI_DESKTOP_MAX_FILES"),
            max_total_bytes=_optional_positive_int(
                env, "PERGUNTA_AI_DESKTOP_MAX_TOTAL_BYTES"
            ),
            warnings=tuple(warnings),
        )

    # --- layout local: base persistente x cache de sessão separados ---
    @property
    def database_dir(self) -> Path:
        return self.data_dir / "database"

    @property
    def session_cache_dir(self) -> Path:
        # Fechar o app apaga o cache de sessão, nunca a base do cliente.
        return self.data_dir / "session-cache"

    def context_dir(self, context: str) -> Path:
        """Pessoal x corporativo separados, sem misturar arquivos."""
        if context not in CONTEXTS:
            raise ValueError(f"contexto desconhecido: {context!r}")
        return self.data_dir / "contexts" / context

    def ensure_dirs(self) -> None:
        for path in (
            self.database_dir,
            self.session_cache_dir,
            *(self.context_dir(c) for c in CONTEXTS),
        ):
            path.mkdir(parents=True, exist_ok=True)

    def limits_calibrated(self) -> bool:
        return None not in (
            self.max_file_bytes,
            self.max_files,
            self.max_total_bytes,
        )

    def check_upload(
        self, filename: str, size_bytes: int, current_files: int,
        current_total_bytes: int,
    ) -> list:
        """Erros claros de upload; lista vazia = aceito.

        Formato não suportado é recusado sem travar o app. Limite não
        configurado (None) não bloqueia: padrão final depende da
        medição em PC real (#249), não de número inventado.
        """
        errors = []
        if Path(filename).suffix.lower() not in SUPPORTED_EXTENSIONS:
            errors.append(f"formato não suportado: {filename}")
        if size_bytes < 0:
            errors.append("tamanho de arquivo inválido")
        if self.max_file_bytes is not None and size_bytes > self.max_file_bytes:
            errors.append(
                f"arquivo acima do limite configurado "
                f"({size_bytes} > {self.max_file_bytes} bytes)"
            )
        if self.max_files is not None and current_files + 1 > self.max_files:
            errors.append("limite configurado de nº de arquivos atingido")
        if (
            self.max_total_bytes is not None
            and current_total_bytes + size_bytes > self.max_total_bytes
        ):
            errors.append("limite configurado da base local atingido")
        return errors
