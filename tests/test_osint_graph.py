from __future__ import annotations

import csv
import json
import math
from pathlib import Path

import pytest

from osint_graph.analysis import find_shortest_path, run_analysis
from osint_graph.cli import main
from osint_graph.data import load_dataset
from osint_graph.errors import InputDataError, OsintGraphError
from osint_graph.graph import build_graph, intensity_to_cost
from osint_graph.models import Filters
from osint_graph.profiles import read_aliases, write_aliases
from osint_graph.reporting import export_interactions


def interaction(source: str, target: str, weight: float, relation: str = "mentions", platform: str = "reddit") -> dict[str, object]:
    return {
        "source": source,
        "target": target,
        "platform": platform,
        "relation": relation,
        "timestamp": "2025-02-01T10:00:00Z",
        "weight": weight,
        "source_url": "https://example.invalid/source",
    }


def write_input(path: Path, rows: list[dict[str, object]]) -> Path:
    path.write_text(json.dumps({"interactions": rows}), encoding="utf-8")
    return path


def test_loader_normalizes_ids_deduplicates_exact_records_and_keeps_platforms_separate(tmp_path: Path) -> None:
    duplicate = interaction("user1", "user2", 2, platform="Reddit")
    telegram = interaction("telegram:user1", "telegram:user2", 2, platform="reddit")
    path = write_input(tmp_path / "input.json", [duplicate, duplicate.copy(), telegram])

    dataset = load_dataset(path)

    assert len(dataset.interactions) == 2
    assert dataset.interactions[0].source == "reddit:user1"
    assert dataset.interactions[1].source == "telegram:user1"
    assert any("تکراری" in warning for warning in dataset.warnings)


@pytest.mark.parametrize(
    "record, message",
    [
        (interaction("  ", "b", 1), "شناسهٔ source خالی"),
        (interaction("a", "b", -1), "نامنفی"),
        (interaction("a", "b", float("nan")), "متناهی"),
        (interaction("a", "b", True), "عددی"),
    ],
)
def test_loader_rejects_invalid_identifiers_and_weights(tmp_path: Path, record: dict[str, object], message: str) -> None:
    path = write_input(tmp_path / "invalid.json", [record])

    with pytest.raises(InputDataError, match=message):
        load_dataset(path)


def test_csv_export_round_trips_normalized_interactions(tmp_path: Path) -> None:
    dataset_path = write_input(tmp_path / "source.json", [interaction("a", "b", 2)])
    dataset = load_dataset(dataset_path)
    csv_path = export_interactions(dataset.interactions, tmp_path / "export.csv", "csv")

    loaded = load_dataset(csv_path)

    assert loaded.interactions == dataset.interactions


def test_graph_aggregates_strengths_and_applies_relation_filter(tmp_path: Path) -> None:
    rows = [
        interaction("a", "b", 3),
        interaction("a", "b", 2, relation="replies"),
        interaction("b", "a", 1),
    ]
    dataset = load_dataset(write_input(tmp_path / "input.json", rows))

    full = build_graph(dataset.interactions, Filters())
    mentions = build_graph(dataset.interactions, Filters(relations=("mentions",)))

    assert full.directed["reddit:a"]["reddit:b"]["strength"] == 5
    assert full.undirected["reddit:a"]["reddit:b"]["weight"] == 6
    assert mentions.filtered_count == 2
    assert mentions.directed["reddit:a"]["reddit:b"]["strength"] == 3
    assert mentions.directed["reddit:b"]["reddit:a"]["strength"] == 1


def test_dijkstra_uses_protected_inverse_intensity_cost_and_direction(tmp_path: Path) -> None:
    rows = [
        interaction("a", "d", 0.1),
        interaction("a", "b", 2),
        interaction("b", "d", 2),
        interaction("b", "c", 0),
    ]
    dataset = load_dataset(write_input(tmp_path / "input.json", rows))
    graph_data = build_graph(dataset.interactions, Filters())

    result = find_shortest_path(graph_data, "reddit:a", "reddit:d")

    assert result["nodes"] == ["reddit:a", "reddit:b", "reddit:d"]
    assert result["total_cost"] == pytest.approx(1.0)
    assert intensity_to_cost(0) > 0
    assert math.isfinite(float(result["hops"][0]["cost"]))
    with pytest.raises(OsintGraphError, match="مسیر جهت‌دار"):
        find_shortest_path(graph_data, "reddit:d", "reddit:b")


def test_all_algorithms_return_scores_and_provenance(tmp_path: Path) -> None:
    rows = [
        interaction("a", "b", 2),
        interaction("b", "c", 2),
        interaction("c", "a", 1),
        interaction("a", "c", 0),
    ]
    dataset = load_dataset(write_input(tmp_path / "input.json", rows))
    graph_data = build_graph(dataset.interactions, Filters())

    results, settings = run_analysis(graph_data, ["all"], betweenness_k=1)

    assert set(results) == {"pagerank", "betweenness", "louvain"}
    assert sum(item["score"] for item in results["pagerank"]) == pytest.approx(1.0)
    assert all(math.isfinite(item["score"]) for item in results["betweenness"])
    assert {item["node"] for item in results["louvain"]} == set(graph_data.directed.nodes)
    assert all("platforms" in item["provenance"] and "relations" in item["provenance"] for entries in results.values() for item in entries)
    assert settings["betweenness"]["mode"] == "approximate"


def test_alias_profile_round_trip_normalizes_platform_without_merging_accounts(tmp_path: Path) -> None:
    path = tmp_path / "aliases.json"
    aliases = {"REDDIT:user1": "گره الف", "telegram:user1": "گره ب"}

    write_aliases(path, aliases)
    loaded = read_aliases(path)

    assert loaded == {"reddit:user1": "گره الف", "telegram:user1": "گره ب"}
    assert len(loaded) == 2
    with pytest.raises(InputDataError, match="خالی"):
        write_aliases(path, {"reddit:user1": "   "})


def test_cli_profile_aliases_flow_into_json_csv_and_path_export(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    input_path = write_input(
        tmp_path / "input.json",
        [interaction("user1", "user2", 2), interaction("user2", "user3", 1)],
    )
    profile_path = tmp_path / "aliases.json"
    output_dir = tmp_path / "analysis"

    assert main(["profile", "set", "--file", str(profile_path), "--node", "reddit:user1", "--alias", "گره یک", "--quiet"]) == 0
    capsys.readouterr()
    assert main(["profile", "set", "--file", str(profile_path), "--node", "reddit:user2", "--alias", "گره دو", "--quiet"]) == 0
    capsys.readouterr()
    assert main(["analyze", "--input", str(input_path), "--output-dir", str(output_dir), "--algorithm", "pagerank", "--profile", str(profile_path), "--quiet"]) == 0
    capsys.readouterr()

    report = json.loads((output_dir / "report.json").read_text(encoding="utf-8"))
    with (output_dir / "metrics.csv").open(encoding="utf-8-sig", newline="") as handle:
        metrics = list(csv.DictReader(handle))
    assert next(row for row in report["results"]["pagerank"] if row["node"] == "reddit:user1")["alias"] == "گره یک"
    assert "alias" in metrics[0]
    assert next(row for row in metrics if row["node"] == "reddit:user2")["alias"] == "گره دو"

    path_output = tmp_path / "path.json"
    assert main([
        "path", "--input", str(input_path), "--source", "reddit:user1", "--target", "reddit:user3",
        "--profile", str(profile_path), "--output", str(path_output), "--quiet",
    ]) == 0
    result = json.loads(path_output.read_text(encoding="utf-8"))
    assert result["aliases"]["reddit:user1"] == "گره یک"
    assert result["hops"][0]["source_alias"] == "گره یک"

    path_csv = tmp_path / "path.csv"
    assert main([
        "path", "--input", str(input_path), "--source", "reddit:user1", "--target", "reddit:user3",
        "--profile", str(profile_path), "--output", str(path_csv), "--quiet",
    ]) == 0
    with path_csv.open(encoding="utf-8-sig", newline="") as handle:
        path_rows = list(csv.DictReader(handle))
    assert path_rows[0]["source_alias"] == "گره یک"


def test_cli_profile_list_and_remove(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    profile_path = tmp_path / "aliases.json"
    assert main(["profile", "set", "--file", str(profile_path), "--node", "reddit:user1", "--alias", "گره یک", "--quiet"]) == 0
    capsys.readouterr()

    assert main(["profile", "list", "--file", str(profile_path), "--quiet"]) == 0
    assert "1 نام مستعار" in capsys.readouterr().out

    assert main(["profile", "remove", "--file", str(profile_path), "--node", "reddit:user1", "--quiet"]) == 0
    capsys.readouterr()
    assert read_aliases(profile_path) == {}
