from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

WEB_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_AGENT_ROOT = WEB_ROOT.parent / "2026-에이전트"
DEFAULT_ALLOWED_ORIGINS = (
    "http://localhost:5173",
    "http://127.0.0.1:5173",
)


def _origins(value: str | None) -> tuple[str, ...]:
    if not value:
        return DEFAULT_ALLOWED_ORIGINS
    return tuple(item.strip() for item in value.split(",") if item.strip())


@dataclass(frozen=True)
class Settings:
    environment: str
    agent_root: Path
    artifact_root: Path
    database_url: str | None
    redis_url: str | None
    session_secret: str | None
    allowed_origins: tuple[str, ...]
    demo_mode: bool = False
    locale: str = "ko"

    @classmethod
    def from_env(cls) -> "Settings":
        demo_mode = (
            os.environ.get("COASTAL_DEMO_MODE", "").strip().lower()
            in {"1", "true", "yes", "on"}
        )
        locale = (
            (os.environ.get("COASTAL_LOCALE") or "").strip().lower()
            or ("en" if demo_mode else "ko")
        )
        return cls(
            environment=os.environ.get("COASTAL_ENV", "development"),
            agent_root=Path(
                os.environ.get("COASTAL_AGENT_ROOT", DEFAULT_AGENT_ROOT)
            ).resolve(),
            artifact_root=Path(
                os.environ.get("COASTAL_ARTIFACT_ROOT", WEB_ROOT / "outputs")
            ).resolve(),
            database_url=os.environ.get("COASTAL_DATABASE_URL"),
            redis_url=os.environ.get("COASTAL_REDIS_URL"),
            session_secret=os.environ.get("COASTAL_SESSION_SECRET"),
            allowed_origins=_origins(os.environ.get("COASTAL_ALLOWED_ORIGINS")),
            demo_mode=demo_mode,
            locale=locale,
        )

    def readiness_checks(self) -> dict[str, bool]:
        if self.demo_mode:
            return {
                "agent_root": True,
                "artifact_root": self.artifact_root.is_dir(),
                "demo_mode": True,
            }
        return {
            "agent_root": self.agent_root.is_dir(),
            "artifact_root": self.artifact_root.is_dir(),
        }
