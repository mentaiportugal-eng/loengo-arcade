"""Canais de builds Desktop: estável (todos) e beta (opt-in por jogador, na biblioteca).

- `current_build_id` da release é a build estável; `beta_build_id` a beta.
- Um jogador com beta ativa recebe a mais recente (pela data de aprovação) das duas:
  quando a estável ultrapassa a beta, volta à estável sem ter de desligar a opção.
"""

from dataclasses import dataclass

from app.db.enums import BuildChannel, ReviewStatus
from app.db.models import GameBuild, PlatformRelease


def installable(build: GameBuild | None) -> bool:
    return (
        build is not None
        and build.review_status == ReviewStatus.APPROVED
        and build.manifest is not None
        and build.manifest_sig is not None
        and build.sig_key_id is not None
    )


@dataclass(frozen=True)
class ChannelPick:
    build: GameBuild
    channel: BuildChannel


def pick_build(
    stable: GameBuild | None, beta: GameBuild | None, *, beta_opt_in: bool
) -> ChannelPick | None:
    stable = stable if installable(stable) else None
    beta = beta if beta_opt_in and installable(beta) else None
    if beta is not None and (
        stable is None
        or (
            (beta.published_at is not None and stable.published_at is not None)
            and beta.published_at > stable.published_at
        )
    ):
        return ChannelPick(beta, BuildChannel.BETA)
    return ChannelPick(stable, BuildChannel.STABLE) if stable is not None else None


def activate(release: PlatformRelease, build: GameBuild) -> str:
    """Torna a build ativa no seu canal. Devolve o nome do campo alterado (para auditoria)."""
    if build.channel == BuildChannel.BETA:
        release.beta_build_id = build.id
        return "beta_build_id"
    release.current_build_id = build.id
    if release.beta_build_id == build.id:
        release.beta_build_id = None
    return "current_build_id"
