from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Iterable

from .models import AnalysisReport, DataSet, Filters, GraphData, Interaction

LIMITATIONS = [
    "تحلیل فقط بازتاب ساختار دادهٔ ورودی و انتخاب فیلترهاست؛ امتیازها هویت، سوءنیت یا واقعی‌بودن رابطه را اثبات نمی‌کنند.",
    "شناسه‌ها فقط با پیشوند پلتفرم خود نگه داشته می‌شوند؛ حساب‌های پلتفرم‌های مختلف خودکار به یک شخص نسبت داده نمی‌شوند.",
    "نتیجه‌ها به پوشش، کیفیت، زمان و مجازبودن دادهٔ ورودی وابسته‌اند و دادهٔ غایب را بازسازی نمی‌کنند.",
    "استفاده از داده بر عهدهٔ کاربر است و باید به دادهٔ عمومی یا داده‌ای محدود شود که کاربر مجاز به دسترسی و پردازش آن است.",
]


def make_report(
    dataset: DataSet,
    filters: Filters,
    graph_data: GraphData,
    results: dict[str, Any],
    algorithm_settings: dict[str, Any],
    elapsed_seconds: float,
) -> AnalysisReport:
    graph = graph_data.directed
    warnings = list(dataset.warnings) + list(graph_data.graph_warnings)
    if graph_data.filtered_count == 0:
        warnings.append("با فیلترهای انتخاب‌شده هیچ تعاملی برای تحلیل باقی نماند.")
    input_data = {
        "source_file": dataset.source_name,
        "source_format": Path(dataset.source_name).suffix.lower().lstrip("."),
        "interaction_count_after_exact_deduplication": len(dataset.interactions),
        "limitations": LIMITATIONS,
    }
    analysis_data = {
        "filters": filters.to_dict(),
        "interaction_count_after_filters": graph_data.filtered_count,
        "excluded_interaction_count": len(dataset.interactions) - graph_data.filtered_count,
        "node_count": graph.number_of_nodes(),
        "directed_edge_count": graph.number_of_edges(),
        "undirected_community_edge_count": sum(
            1 for _, _, edge in graph_data.undirected.edges(data=True) if edge.get("weight", 0.0) > 0
        ),
        "elapsed_seconds": round(elapsed_seconds, 6),
        "settings": algorithm_settings,
        "data_quality_warnings": list(dict.fromkeys(warnings)),
        "notice": "امتیازهای الگوریتمی شاهد هویت، سوءنیت یا واقعی‌بودن رابطه نیستند.",
    }
    return AnalysisReport(input_data, analysis_data, results)


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write("\n")


def _write_csv(path: Path, fieldnames: list[str], rows: Iterable[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def write_analysis_outputs(report: AnalysisReport, output_dir: str | Path) -> tuple[Path, Path]:
    directory = Path(output_dir)
    report_path = directory / "report.json"
    csv_path = directory / "metrics.csv"
    _write_json(report_path, report.to_dict())
    rows: list[dict[str, Any]] = []
    for algorithm, entries in report.results.items():
        for entry in entries:
            provenance = entry.get("provenance", {})
            rows.append({
                "algorithm": algorithm,
                "input_file": report.input.get("source_file", ""),
                "node": entry.get("node", ""),
                "alias": entry.get("alias", ""),
                "score": entry.get("score", ""),
                "community": entry.get("community", ""),
                "platforms": json.dumps(provenance.get("platforms", []), ensure_ascii=False),
                "relations": json.dumps(provenance.get("relations", []), ensure_ascii=False),
                "interaction_count": provenance.get("interaction_count", 0),
                "source_urls": json.dumps(provenance.get("source_urls", []), ensure_ascii=False),
            })
    _write_csv(
        csv_path,
        ["algorithm", "input_file", "node", "alias", "score", "community", "platforms", "relations", "interaction_count", "source_urls"],
        rows,
    )
    return report_path, csv_path


def export_interactions(
    interactions: Iterable[Interaction],
    output: str | Path,
    output_format: str,
) -> Path:
    path = Path(output)
    rows = [item.to_dict() for item in interactions]
    if output_format == "json":
        _write_json(path, {"interactions": rows})
    elif output_format == "csv":
        _write_csv(path, ["source", "target", "platform", "relation", "timestamp", "weight", "source_url"], rows)
    else:
        raise ValueError("قالب خروجی باید csv یا json باشد.")
    return path


def write_path_output(result: dict[str, Any], output: str | Path) -> Path:
    path = Path(output)
    if path.suffix.lower() == ".json":
        _write_json(path, result)
    elif path.suffix.lower() == ".csv":
        _write_csv(path, [
            "source", "source_alias", "target", "target_alias", "cost", "aggregated_intensity", "platforms", "relations", "interaction_count", "source_urls",
        ], ({
            **hop,
            "platforms": json.dumps(hop["platforms"], ensure_ascii=False),
            "relations": json.dumps(hop["relations"], ensure_ascii=False),
            "source_urls": json.dumps(hop["source_urls"], ensure_ascii=False),
        } for hop in result["hops"]))
    else:
        raise ValueError("پسوند فایل مسیر باید .csv یا .json باشد.")
    return path

