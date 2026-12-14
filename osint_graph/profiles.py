from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Mapping

from .errors import InputDataError

_MAX_ALIAS_LENGTH = 160


def normalize_node_id(value: str, option: str = "شناسه") -> str:
    if not isinstance(value, str) or ":" not in value:
        raise InputDataError(f"{option} باید به شکل platform:public_id باشد؛ نمونه: reddit:user1.")
    platform, public_id = value.split(":", 1)
    platform, public_id = platform.strip().lower(), public_id.strip()
    if (
        not platform
        or not public_id
        or any(character.isspace() or ord(character) < 32 for character in platform)
        or any(ord(character) < 32 or ord(character) == 127 for character in public_id)
    ):
        raise InputDataError(f"{option} باید به شکل platform:public_id معتبر باشد؛ نمونه: reddit:user1.")
    return f"{platform}:{public_id}"


def _validate_alias(value: object, node: str) -> str:
    if not isinstance(value, str):
        raise InputDataError(f"نام مستعار گره {node} باید متنی باشد.")
    alias = value.strip()
    if not alias:
        raise InputDataError(f"نام مستعار گره {node} خالی است.")
    if len(alias) > _MAX_ALIAS_LENGTH:
        raise InputDataError(f"نام مستعار حداکثر {_MAX_ALIAS_LENGTH} نویسه باشد.")
    if any(ord(character) < 32 or ord(character) == 127 for character in alias):
        raise InputDataError("نام مستعار نباید نویسهٔ کنترلی داشته باشد.")
    return alias


def read_aliases(path_value: str | Path, allow_missing: bool = False) -> dict[str, str]:
    path = Path(path_value)
    if not path.exists() and allow_missing:
        return {}
    try:
        with path.open("r", encoding="utf-8-sig") as handle:
            payload = json.load(handle)
    except FileNotFoundError as exc:
        raise InputDataError(f"فایل پروفایل پیدا نشد: {path.name}.") from exc
    except json.JSONDecodeError as exc:
        raise InputDataError(f"فایل پروفایل JSON معتبر نیست (خط {exc.lineno}).") from exc
    except UnicodeDecodeError as exc:
        raise InputDataError("فایل پروفایل باید با UTF-8 ذخیره شده باشد.") from exc
    except OSError as exc:
        raise InputDataError(f"خواندن فایل پروفایل ممکن نشد: {path.name}.") from exc
    schema_version = payload.get("schema_version", 1) if isinstance(payload, dict) else None
    if not isinstance(payload, dict) or isinstance(schema_version, bool) or schema_version != 1:
        raise InputDataError("ساختار پروفایل معتبر نیست؛ schema_version باید 1 باشد.")
    aliases_value = payload.get("aliases")
    if not isinstance(aliases_value, dict):
        raise InputDataError("پروفایل باید شیئی با کلید aliases داشته باشد.")
    aliases: dict[str, str] = {}
    for raw_node, raw_alias in aliases_value.items():
        node = normalize_node_id(raw_node, "شناسهٔ پروفایل")
        if node in aliases:
            raise InputDataError(f"شناسهٔ تکراری پس از نرمال‌سازی در پروفایل: {node}.")
        aliases[node] = _validate_alias(raw_alias, node)
    return aliases


def write_aliases(path_value: str | Path, aliases: Mapping[str, str]) -> Path:
    path = Path(path_value)
    normalized: dict[str, str] = {}
    for raw_node, raw_alias in aliases.items():
        node = normalize_node_id(raw_node, "شناسهٔ پروفایل")
        if node in normalized:
            raise InputDataError(f"شناسهٔ تکراری پس از نرمال‌سازی در پروفایل: {node}.")
        normalized[node] = _validate_alias(raw_alias, node)

    path.parent.mkdir(parents=True, exist_ok=True)
    temp_name: str | None = None
    try:
        file_descriptor, temp_name = tempfile.mkstemp(prefix=f"{path.name}.", suffix=".tmp", dir=path.parent)
        with os.fdopen(file_descriptor, "w", encoding="utf-8", newline="") as handle:
            json.dump({"schema_version": 1, "aliases": dict(sorted(normalized.items()))}, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(temp_name, path)
    except OSError as exc:
        raise InputDataError(f"ذخیرهٔ پروفایل ممکن نشد: {path.name}.") from exc
    finally:
        if temp_name and os.path.exists(temp_name):
            try:
                os.unlink(temp_name)
            except OSError:
                pass
    return path

