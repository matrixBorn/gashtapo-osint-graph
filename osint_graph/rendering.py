from __future__ import annotations

from pathlib import Path
from typing import Any

from .errors import DependencyError, OsintGraphError
from .models import GraphData


def draw_graph(graph_data: GraphData, results: dict[str, Any], output: str | Path) -> Path:
    graph = graph_data.directed
    if graph.number_of_nodes() > 1000:
        raise OsintGraphError("رسم نمودار برای بیش از ۱۰۰۰ گره غیرفعال است؛ از فیلترها برای کوچک‌کردن گراف استفاده کنید.")
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.lines import Line2D
        import networkx as nx
    except ImportError as exc:
        raise DependencyError("برای رسم نمودار، `python -m pip install -r requirements-optional.txt` را اجرا کنید.") from exc

    path = Path(output)
    path.parent.mkdir(parents=True, exist_ok=True)
    nodes = sorted(graph.nodes)
    # برچسب‌های فایل تصویر مستعارند و شناسه، نشانی منبع یا نوع رابطه را نشان نمی‌دهند.
    labels = {node: f"N{index:03d}" for index, node in enumerate(nodes, start=1)}
    communities: dict[str, int] = {}
    for index, item in enumerate(results.get("louvain", [])):
        communities[item["node"]] = item["community"]
    community_ids = sorted(set(communities.values()))
    palette = plt.get_cmap("tab20", max(1, len(community_ids)))
    community_colors = {community_id: palette(index) for index, community_id in enumerate(community_ids)}
    colors = [community_colors.get(communities.get(node), "#4C78A8") for node in nodes]
    figure, axis = plt.subplots(figsize=(12, 9))
    positions = nx.spring_layout(graph, seed=42, weight=None)
    nx.draw_networkx_edges(graph, positions, ax=axis, alpha=0.25, width=0.8, arrows=True, arrowstyle="->", arrowsize=10)
    nx.draw_networkx_nodes(graph, positions, ax=axis, node_color=colors, node_size=150)
    if len(nodes) <= 80:
        nx.draw_networkx_labels(graph, positions, labels=labels, ax=axis, font_size=7)
    if community_ids and len(community_ids) <= 12:
        handles = [
            Line2D([0], [0], marker="o", linestyle="", color=community_colors[value], label=f"Community {value}")
            for value in community_ids
        ]
        axis.legend(handles=handles, title="Louvain communities", loc="best", fontsize=8)
    axis.set_title("Directed interaction graph (pseudonymous IDs)")
    axis.set_axis_off()
    figure.tight_layout()
    figure.savefig(path, dpi=160, bbox_inches="tight")
    plt.close(figure)
    return path

