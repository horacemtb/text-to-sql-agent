import os
from pathlib import Path

import certifi
from dotenv import load_dotenv
from langchain_gigachat import GigaChat
from langfuse import Langfuse

ROOT = Path(__file__).resolve().parents[2]
ROOT_CERTIFICATE = ROOT / "cert" / "russian_trusted_root_ca_pem.crt"


class ConfigurationError(RuntimeError):
    """Ошибка настройки с подсказкой для пользователя."""


def load_config() -> tuple[Path, Path, GigaChat | None, Langfuse | None]:
    """Читает параметры запуска и создаёт клиенты для настроенных сервисов."""
    load_dotenv(ROOT / ".env")
    data_dir = ROOT / ".data"
    catalog_path = Path(os.getenv("CATALOG_DB", data_dir / "catalog.sqlite"))
    history_path = Path(os.getenv("HISTORY_DB", data_dir / "history.sqlite"))

    model = load_model(history_path)
    tracing = load_tracing()
    return catalog_path, history_path, model, tracing


def load_model(history_path: Path) -> GigaChat | None:
    credentials = os.getenv("GIGACHAT_CREDENTIALS", "").strip()
    if not credentials:
        return None

    try:
        root_certificate = ROOT_CERTIFICATE.read_bytes()
    except FileNotFoundError:
        path = ROOT_CERTIFICATE.relative_to(ROOT).as_posix()
        raise ConfigurationError(
            f"Для подключения GigaChat добавьте корневой сертификат Минцифры в {path}."
        ) from None

    # Дополняем публичные CA сертификатом Минцифры только для GigaChat.
    bundle = history_path.with_name("gigachat-ca.pem")
    bundle.parent.mkdir(parents=True, exist_ok=True)
    public_certificates = Path(certifi.where()).read_bytes()
    bundle.write_bytes(public_certificates + b"\n" + root_certificate)

    return GigaChat(
        credentials=credentials,
        scope=os.getenv("GIGACHAT_SCOPE") or "GIGACHAT_API_PERS",
        model=os.getenv("GIGACHAT_MODEL") or "GigaChat-2",
        base_url=os.getenv("GIGACHAT_BASE_URL") or "https://api.giga.chat/v1",
        verify_ssl_certs=True,
        ca_bundle_file=str(bundle),
        temperature=0.1,
        timeout=25,
        max_retries=0,
    )


def load_tracing() -> Langfuse | None:
    public_key = os.getenv("LANGFUSE_PUBLIC_KEY", "").strip()
    secret_key = os.getenv("LANGFUSE_SECRET_KEY", "").strip()
    if not public_key or not secret_key:
        return None

    return Langfuse(
        public_key=public_key,
        secret_key=secret_key,
        base_url=os.getenv("LANGFUSE_BASE_URL") or "https://cloud.langfuse.com",
        timeout=5,
        # В этой версии SDK заголовок включает актуальный путь приёма OTLP в облаке.
        additional_headers={"x-langfuse-ingestion-version": "4"},
    )
