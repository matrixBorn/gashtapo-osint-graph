from __future__ import annotations

from typing import Iterable

from .models import Filters, GraphData, Interaction

_EPSILON = 1e-12
_MIN_COST = 1e-12
_MAX_COST = 1e12
_COST_SCALE = 1_000_000


def intensity_to_cost(intensity: float) -> int:
    """هزینهٔ مثبتِ میکروواحدی می‌سازد تا مسیرها و Betweenness با عدد صحیح کار کنند."""
    safe_intensity = max(float(intensity), _EPSILON)
    bounded_cost = min(_MAX_COST, max(_MIN_COST, 1.0 / safe_intensity))
    return max(1, round(bounded_cost * _COST_SCALE))


def _matches(item: Interaction, filters: Filters, platforms: set[str], relations: set[str]) -> bool:
    if platforms and item.platform.lower() not in platforms:
        return False
    if relations and item.relation not in relations:
        return False
    if filters.start_time and item.timestamp < filters.start_time:
        return False
    if filters.end_time and item.timestamp > filters.end_time:
        return False
    return True


def _safe_add(total: float, value: float) -> tuple[float, bool]:
    updated = total + value
    if updated == float("inf"):
        return 1.7976931348623157e308, True
    return updated, False


def build_graph(interactions: Iterable[Interaction], filters: Filters) -> GraphData:
    try:
        import networkx as nx
    except ImportError as exc:
        from .errors import DependencyError

        raise DependencyError("برای تحلیل گراف، وابستگی‌ها را با `python -m pip install -r requirements.txt` نصب کنید.") from exc

    all_interactions = tuple(interactions)
    platforms = {platform.lower() for platform in filters.platforms}
    relations = set(filters.relations)
    selected = tuple(item for item in all_interactions if _matches(item, filters, platforms, relations))
    directed = nx.DiGraph()
    directed.add_nodes_from(node for item in selected for node in (item.source, item.target))
    graph_warnings: list[str] = []

    for item in selected:
        edge = directed.get_edge_data(item.source, item.target)
        if edge is None:
            directed.add_edge(item.source, item.target, strength=item.weight, records=[item.to_dict()])
        else:
            edge["strength"], overflow = _safe_add(edge["strength"], item.weight)
            edge["records"].append(item.to_dict())
            if overflow:
                graph_warnings.append("جمع شدت یک یال از محدودهٔ عددی گذشت و به بیشینهٔ قابل‌نمایش محدود شد.")
    for _, _, edge in directed.edges(data=True):
        edge["cost"] = intensity_to_cost(edge["strength"])

    undirected = nx.Graph()
    undirected.add_nodes_from(directed.nodes)
    aggregates: dict[tuple[str, str], tuple[float, list[dict[str, str | float]]]] = {}
    for item in selected:
        if item.source == item.target:
            continue
        left, right = sorted((item.source, item.target))
        key = (left, right)
        intensity, records = aggregates.get(key, (0.0, []))
        intensity, overflow = _safe_add(intensity, item.weight)
        records.append(item.to_dict())
        aggregates[key] = (intensity, records)
        if overflow:
            graph_warnings.append("جمع شدت یک یال از محدودهٔ عددی گذشت و به بیشینهٔ قابل‌نمایش محدود شد.")
    for (left, right), (intensity, records) in aggregates.items():
        undirected.add_edge(left, right, weight=intensity, records=records)

    if len(selected) < len(all_interactions):
        graph_warnings.append("فیلترها بخشی از تعامل‌های ورودی را کنار گذاشتند.")
    return GraphData(directed, undirected, selected, len(selected), list(dict.fromkeys(graph_warnings)))


def node_provenance(graph: object, node: str) -> dict[str, object]:
    """زمینهٔ منبع و نوع تعامل‌های مجاور را برای نگه‌داشتن ردیابی برمی‌گرداند."""
    records: list[dict[str, object]] = []
    seen_edges: set[tuple[str, str]] = set()
    if graph.is_directed():
        pairs = [(node, target) for target in graph.successors(node)]
        pairs += [(source, node) for source in graph.predecessors(node)]
    else:
        pairs = [(node, neighbor) for neighbor in graph.neighbors(node)]
    for source, target in pairs:
        key = (source, target)
        if key in seen_edges:
            continue
        seen_edges.add(key)
        records.extend(graph[source][target].get("records", []))
    return {
        "platforms": sorted({str(row["platform"]) for row in records}),
        "relations": sorted({str(row["relation"]) for row in records}),
        "source_urls": sorted({str(row["source_url"]) for row in records if row.get("source_url")}),
        "interaction_count": len(records),
    }

