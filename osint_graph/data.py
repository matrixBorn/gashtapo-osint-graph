from __future__ import annotations

import csv
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .errors import InputDataError
from .models import DataSet, Interaction

_REQUIRED_FIELDS = ("source", "target", "platform", "relation", "timestamp", "weight")


def _parse_timestamp(value: Any, row_number: int, warnings: list[str]) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"ردیف {row_number}: زمان خالی است.")
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"ردیف {row_number}: زمان باید ISO-8601 باشد؛ نمونه: 2025-01-31T12:30:00Z.") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
        warnings.append("زمان‌های بدون منطقهٔ زمانی، UTC فرض شدند.")
    return parsed.astimezone(timezone.utc)


def _clean_platform(value: Any, row_number: int) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"ردیف {row_number}: platform خالی است.")
    platform = value.strip().lower()
    if ":" in platform or any(character.isspace() for character in platform):
        raise ValueError(f"ردیف {row_number}: platform نباید دونقطه یا فاصله داشته باشد.")
    return platform


def _qualify_id(value: Any, platform: str, field: str, row_number: int) -> str:
    if not isinstance(value, (str, int)) or isinstance(value, bool):
        raise ValueError(f"ردیف {row_number}: {field} باید شناسه‌ای متنی یا عددی باشد.")
    identifier = str(value).strip()
    if not identifier:
        raise ValueError(f"ردیف {row_number}: شناسهٔ {field} خالی است.")
    if ":" in identifier:
        explicit_platform, public_id = identifier.split(":", 1)
        explicit_platform = explicit_platform.strip().lower()
        public_id = public_id.strip()
        if not explicit_platform or not public_id or any(c.isspace() for c in explicit_platform):
            raise ValueError(f"ردیف {row_number}: شناسهٔ {field} باید به شکل platform:public_id باشد.")
        return f"{explicit_platform}:{public_id}"
    return f"{platform}:{identifier}"


def _parse_record(raw: dict[str, Any], row_number: int, warnings: list[str]) -> Interaction:
    missing = [field for field in _REQUIRED_FIELDS if field not in raw or raw[field] is None]
    if missing:
        raise ValueError(f"ردیف {row_number}: فیلدهای لازم وجود ندارند: {', '.join(missing)}.")
    platform = _clean_platform(raw["platform"], row_number)
    source = _qualify_id(raw["source"], platform, "source", row_number)
    target = _qualify_id(raw["target"], platform, "target", row_number)
    relation_value = raw["relation"]
    if not isinstance(relation_value, str) or not relation_value.strip():
        raise ValueError(f"ردیف {row_number}: relation خالی است.")
    relation = relation_value.strip()
    if isinstance(raw["weight"], bool):
        raise ValueError(f"ردیف {row_number}: weight باید عددی و نامنفی باشد.")
    try:
        weight = float(raw["weight"])
    except (TypeError, ValueError) as exc:
        raise ValueError(f"ردیف {row_number}: weight باید عددی و نامنفی باشد.") from exc
    if not math.isfinite(weight) or weight < 0:
        raise ValueError(f"ردیف {row_number}: weight باید عددیِ متناهی و نامنفی باشد.")
    timestamp = _parse_timestamp(raw["timestamp"], row_number, warnings)
    url_value = raw.get("source_url", "")
    if url_value is None:
        url_value = ""
    if not isinstance(url_value, str):
        raise ValueError(f"ردیف {row_number}: source_url باید متنی باشد.")
    source_url = url_value.strip()
    if not source_url:
        warnings.append("یک یا چند رکورد source_url خالی دارند.")
    return Interaction(source, target, platform, relation, timestamp, weight, source_url)


def _read_rows(path: Path) -> list[dict[str, Any]]:
    suffix = path.suffix.lower()
    try:
        if suffix == ".csv":
            with path.open("r", encoding="utf-8-sig", newline="") as handle:
                reader = csv.DictReader(handle)
                if not reader.fieldnames:
                    raise InputDataError("فایل CSV سرستون ندارد.")
                missing = [field for field in _REQUIRED_FIELDS if field not in reader.fieldnames]
                if missing:
                    raise InputDataError(f"ستون‌های لازم در CSV نیستند: {', '.join(missing)}.")
                return list(reader)
        if suffix == ".json":
            with path.open("r", encoding="utf-8-sig") as handle:
                payload = json.load(handle)
            if isinstance(payload, dict):
                payload = payload.get("interactions")
            if isinstance(payload, dict):
                payload = [payload]
            if not isinstance(payload, list):
                raise InputDataError("JSON باید فهرستی از تعامل‌ها یا شیئی با کلید interactions باشد.")
            if not all(isinstance(item, dict) for item in payload):
                raise InputDataError("هر عضو JSON باید یک شیء تعامل باشد.")
            return payload
        raise InputDataError("پسوند ورودی باید .csv یا .json باشد.")
    except json.JSONDecodeError as exc:
        raise InputDataError(f"JSON معتبر نیست (خط {exc.lineno}، ستون {exc.colno}).") from exc
    except UnicodeDecodeError as exc:
        raise InputDataError("فایل باید با UTF-8 ذخیره شده باشد.") from exc
    except OSError as exc:
        raise InputDataError(f"خواندن فایل ممکن نشد: {path.name}.") from exc


def load_dataset(path_value: str | Path) -> DataSet:
    path = Path(path_value)
    if not path.exists() or not path.is_file():
        raise InputDataError(f"فایل ورودی پیدا نشد: {path}.")
    rows = _read_rows(path)
    warnings: list[str] = []
    interactions: list[Interaction] = []
    errors: list[str] = []
    seen: set[tuple[Any, ...]] = set()
    duplicate_count = 0
    for index, raw in enumerate(rows, start=2 if path.suffix.lower() == ".csv" else 1):
        try:
            item = _parse_record(raw, index, warnings)
        except ValueError as exc:
            errors.append(str(exc))
            continue
        key = (item.source, item.target, item.platform, item.relation, item.timestamp, item.weight, item.source_url)
        if key in seen:
            duplicate_count += 1
            continue
        seen.add(key)
        interactions.append(item)
    if errors:
        details = "\n".join(errors[:12])
        more = f"\nو {len(errors) - 12} خطای دیگر." if len(errors) > 12 else ""
        raise InputDataError(f"اعتبارسنجی ورودی ناموفق بود:\n{details}{more}")
    if duplicate_count:
        warnings.append(f"{duplicate_count} رکورد کاملاً تکراری حذف شد.")
    if not interactions:
        warnings.append("پس از حذف تکراری‌ها هیچ تعامل معتبری باقی نماند.")
    if any(item.source == item.target for item in interactions):
        warnings.append("تعامل خودارجاع در داده وجود دارد؛ در Louvain نادیده گرفته می‌شود.")
    if any(item.weight == 0 for item in interactions):
        warnings.append("وزن صفر شدت ارتباطی ندارد؛ برای مسیر و betweenness هزینهٔ محافظت‌شده می‌گیرد.")
    # تکرار هشدارهای ردیفی را به یک پیام مشخص تبدیل کن.
    warnings = list(dict.fromkeys(warnings))
    return DataSet(tuple(interactions), path.name, tuple(warnings))

