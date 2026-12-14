from __future__ import annotations

import math
from typing import Any, Iterable

from .errors import DependencyError, OsintGraphError
from .graph import node_provenance
from .models import GraphData

ALGORITHM_NAMES = ("pagerank", "betweenness", "louvain")


def _pagerank_power_iteration(graph: Any, alpha: float = 0.85, tolerance: float = 1e-8, max_iterations: int = 1000) -> dict[str, float]:
    """PageRank با power iteration پایتونی؛ بدون وابستگی اختیاری SciPy."""
    nodes = sorted(graph.nodes)
    if not nodes:
        return {}
    outgoing: dict[str, tuple[tuple[str, float], ...]] = {}
    for node in nodes:
        edges = [(target, float(data.get("pagerank_weight", 1.0))) for _, target, data in graph.out_edges(node, data=True)]
        total = math.fsum(weight for _, weight in edges)
        outgoing[node] = tuple((target, weight / total) for target, weight in edges) if total > 0 else ()

    count = len(nodes)
    rank = {node: 1.0 / count for node in nodes}
    for _ in range(max_iterations):
        dangling_mass = math.fsum(rank[node] for node in nodes if not outgoing[node])
        base_score = (1.0 - alpha + alpha * dangling_mass) / count
        updated = {node: base_score for node in nodes}
        for source in nodes:
            for target, share in outgoing[source]:
                updated[target] += alpha * rank[source] * share
        error = math.fsum(abs(updated[node] - rank[node]) for node in nodes)
        rank = updated
        if error < count * tolerance:
            return rank
    raise OsintGraphError(f"PageRank پس از {max_iterations} تکرار همگرا نشد؛ داده یا دقت محاسبه را بررسی کنید.")


def run_analysis(
    graph_data: GraphData,
    algorithms: Iterable[str],
    betweenness_k: int | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    try:
        import networkx as nx
    except ImportError as exc:
        raise DependencyError("NetworkX نصب نیست؛ دستور `python -m pip install -r requirements.txt` را اجرا کنید.") from exc

    graph = graph_data.directed
    nodes = sorted(graph.nodes)
    selected_algorithms = tuple(dict.fromkeys(algorithms))
    if "all" in selected_algorithms:
        selected_algorithms = ALGORITHM_NAMES
    unknown = set(selected_algorithms) - set(ALGORITHM_NAMES)
    if unknown:
        raise OsintGraphError(f"الگوریتم ناشناخته: {', '.join(sorted(unknown))}.")
    if betweenness_k is not None and betweenness_k <= 0:
        raise OsintGraphError("مقدار --betweenness-k باید عددی بزرگ‌تر از صفر باشد.")
    if betweenness_k is not None and "betweenness" not in selected_algorithms:
        raise OsintGraphError("--betweenness-k فقط همراه الگوریتم betweenness کاربرد دارد.")

    results: dict[str, Any] = {}
    settings: dict[str, Any] = {"algorithms": list(selected_algorithms)}
    if "pagerank" in selected_algorithms:
        pagerank_graph = graph.copy()
        max_strength = max((data["strength"] for _, _, data in pagerank_graph.edges(data=True)), default=0.0)
        if max_strength > 0:
            for _, _, data in pagerank_graph.edges(data=True):
                data["pagerank_weight"] = data["strength"] / max_strength
        else:
            for _, _, data in pagerank_graph.edges(data=True):
                data["pagerank_weight"] = 0.0
        scores = _pagerank_power_iteration(pagerank_graph, alpha=0.85, tolerance=1e-8, max_iterations=1000)
        results["pagerank"] = [
            {"node": node, "score": scores[node], "provenance": node_provenance(graph, node)}
            for node in sorted(scores, key=lambda key: (-scores[key], key))
        ]
        settings["pagerank"] = {
            "alpha": 0.85,
            "implementation": "pure-Python power iteration",
            "max_iterations": 1000,
            "tolerance": 1e-8,
            "edge_weight": "aggregated interaction intensity divided by the graph-wide maximum (scale invariant)",
        }

    if "betweenness" in selected_algorithms:
        approximate_k: int | None = betweenness_k
        if approximate_k is not None and approximate_k >= len(nodes):
            approximate_k = None
        scores = (
            nx.betweenness_centrality(graph, normalized=True, weight="cost", k=approximate_k, seed=42)
            if nodes
            else {}
        )
        # NetworkX leaves the sampled source undefined (NaN) when k=1 and
        # endpoints are excluded. Such a source cannot be an intermediate node,
        # so its centrality is zero for this approximation.
        nonfinite_count = sum(1 for value in scores.values() if not math.isfinite(float(value)))
        if nonfinite_count:
            scores = {node: (float(value) if math.isfinite(float(value)) else 0.0) for node, value in scores.items()}
        results["betweenness"] = [
            {"node": node, "score": scores[node], "provenance": node_provenance(graph, node)}
            for node in sorted(scores, key=lambda key: (-scores[key], key))
        ]
        settings["betweenness"] = {
            "mode": "approximate" if approximate_k is not None else "exact",
            "sample_size": approximate_k,
            "nonfinite_scores_replaced_with_zero": nonfinite_count,
            "edge_cost": "positive integer micro-units: round(clamp(1 / aggregated_intensity, 1e-12, 1e12) * 1e6), minimum 1",
        }

    if "louvain" in selected_algorithms:
        community_graph = graph_data.undirected.copy()
        community_graph.remove_edges_from([
            (left, right)
            for left, right, data in community_graph.edges(data=True)
            if data.get("weight", 0.0) <= 0
        ])
        if community_graph.number_of_edges() == 0:
            communities = [{node} for node in nodes]
        else:
            max_strength = max(data["weight"] for _, _, data in community_graph.edges(data=True))
            for _, _, data in community_graph.edges(data=True):
                data["weight"] = data["weight"] / max_strength
            try:
                import community as community_louvain
            except ImportError as exc:
                raise DependencyError("python-louvain نصب نیست؛ دستور `python -m pip install -r requirements.txt` را اجرا کنید.") from exc
            partition = community_louvain.best_partition(
                community_graph,
                weight="weight",
                random_state=42,
            )
            grouped: dict[int, set[str]] = {}
            for node in nodes:
                grouped.setdefault(partition.get(node, len(grouped)), set()).add(node)
            communities = sorted(grouped.values(), key=lambda members: min(members))
        community_ids = {node: index for index, members in enumerate(communities, start=1) for node in members}
        results["louvain"] = [
            {"node": node, "community": community_ids[node], "provenance": node_provenance(graph, node)}
            for node in nodes
        ]
        settings["louvain"] = {
            "implementation": "python-louvain",
            "graph": "undirected; reciprocal and parallel strengths are summed then divided by the graph-wide maximum; self-loops and zero-strength edges are excluded",
            "seed": 42,
        }

    return results, settings


def find_shortest_path(graph_data: GraphData, source: str, target: str) -> dict[str, Any]:
    try:
        import networkx as nx
    except ImportError as exc:
        raise DependencyError("NetworkX نصب نیست؛ دستور `python -m pip install -r requirements.txt` را اجرا کنید.") from exc
    graph = graph_data.directed
    for name, node in (("source", source), ("target", target)):
        if node not in graph:
            raise OsintGraphError(f"گره {name} در دادهٔ پس از فیلتر پیدا نشد؛ شناسه باید به شکل platform:public_id باشد.")
    try:
        nodes = nx.dijkstra_path(graph, source, target, weight="cost")
    except nx.NetworkXNoPath as exc:
        raise OsintGraphError("مسیر جهت‌دار بین این دو گره پیدا نشد.") from exc
    except nx.NodeNotFound as exc:
        raise OsintGraphError("یکی از گره‌های مسیر در داده پیدا نشد.") from exc

    hops: list[dict[str, Any]] = []
    total_cost = 0.0
    for left, right in zip(nodes, nodes[1:]):
        edge = graph[left][right]
        total_cost += edge["cost"]
        records = edge.get("records", [])
        hops.append({
            "source": left,
            "target": right,
            "cost": edge["cost"] / 1_000_000,
            "aggregated_intensity": edge["strength"],
            "platforms": sorted({str(row["platform"]) for row in records}),
            "relations": sorted({str(row["relation"]) for row in records}),
            "source_urls": sorted({str(row["source_url"]) for row in records if row.get("source_url")}),
            "interaction_count": len(records),
        })
    return {
        "source": source,
        "target": target,
        "nodes": nodes,
        "hop_count": len(hops),
        "total_cost": total_cost / 1_000_000,
        "cost_rule": "each directed edge cost is a positive integer micro-unit value from round(clamp(1 / aggregated interaction intensity, 1e-12, 1e12) * 1e6); zero intensity uses the maximum cost",
        "hops": hops,
        "notice": "مسیر، امتیاز الگوریتمی بر پایهٔ دادهٔ ورودی است و واقعی‌بودن رابطه یا هویت را اثبات نمی‌کند.",
    }

