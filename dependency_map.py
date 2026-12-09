"""Dependency mapping and migration sequencing for a discovery portfolio.

Input is a dependency edge list (one row per application-to-application
dependency). Direction convention: the *source* application depends on the
*target* application, so the target must be available (and normally migrated)
before the source.

The module is import-only (no Streamlit) so it can be embedded in any
discovery tool:

    from dependency_map import load_dependencies, build_dependency_report, write_dependency_outputs

It also renders a standalone interactive HTML graph with Plotly.
"""

from __future__ import annotations

import json
import math
import random
import re
from collections import defaultdict, deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

import pandas as pd
import plotly.graph_objects as go

from classifier import R_META

DEPENDENCY_COLUMNS: tuple[str, ...] = (
    "source_app_id",
    "target_app_id",
    "dependency_type",
    "criticality",
    "protocol",
    "notes",
)

_ALIASES: dict[str, set[str]] = {
    "source_app_id": {
        "source_app_id",
        "source",
        "source_app",
        "source_application",
        "source_application_id",
        "from_app",
        "from_app_id",
        "from_application_id",
        "upstream_app_id",
        "parent_app_id",
        "app_id_from",
    },
    "target_app_id": {
        "target_app_id",
        "target",
        "target_app",
        "target_application",
        "target_application_id",
        "to_app",
        "to_app_id",
        "to_application_id",
        "downstream_app_id",
        "child_app_id",
        "app_id_to",
    },
    "dependency_type": {
        "dependency_type",
        "type",
        "dep_type",
        "relationship",
        "relation",
        "interface_type",
        "integration_type",
    },
    "criticality": {"criticality", "severity", "impact", "importance", "priority"},
    "protocol": {"protocol", "channel", "method", "transport", "interface"},
    "notes": {"notes", "note", "description", "comment", "comments", "details"},
}

_R_PRIORITY = {
    "Retire": 0,
    "Rehost": 1,
    "Relocate": 2,
    "Replatform": 3,
    "Repurchase": 4,
    "Refactor": 5,
    "Retain": 6,
}


def _norm(value: object) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(value).strip().lower()).strip("_")


def map_dependency_columns(frame: pd.DataFrame) -> pd.DataFrame:
    """Rename arbitrary dependency headers to the canonical schema."""

    rename: dict[str, str] = {}
    for column in frame.columns:
        key = _norm(column)
        for canonical, aliases in _ALIASES.items():
            if key == canonical or key in aliases:
                rename[column] = canonical
                break

    mapped = frame.rename(columns=rename)
    missing = {"source_app_id", "target_app_id"} - set(mapped.columns)
    if missing:
        raise ValueError(
            "Dependency file is missing required column(s): "
            + ", ".join(sorted(missing))
            + ". Expected source_app_id and target_app_id (common aliases are accepted)."
        )

    for column in DEPENDENCY_COLUMNS:
        if column not in mapped.columns:
            mapped[column] = ""

    return mapped.loc[:, list(DEPENDENCY_COLUMNS)]


def load_dependencies_frame(
    raw: pd.DataFrame,
    app_ids: Iterable[str] | None = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Normalise and clean an in-memory dependency frame.

    Returns the cleaned edge list plus stats (unknown references, self loops and
    duplicate edges removed). Unknown applications are reported, not fatal.
    """

    frame = map_dependency_columns(raw)

    for column in frame.columns:
        frame[column] = frame[column].map(
            lambda value: "" if pd.isna(value) else str(value).strip()
        )

    lookup: dict[str, str] = {}
    if app_ids is not None:
        lookup = {str(app_id).lower(): str(app_id) for app_id in app_ids}

    def canonical(value: str) -> str:
        return lookup.get(value.lower(), value)

    frame["source_app_id"] = frame["source_app_id"].map(canonical)
    frame["target_app_id"] = frame["target_app_id"].map(canonical)

    frame = frame[
        (frame["source_app_id"] != "") & (frame["target_app_id"] != "")
    ].copy()

    self_loops = int((frame["source_app_id"] == frame["target_app_id"]).sum())
    frame = frame[frame["source_app_id"] != frame["target_app_id"]]

    before = len(frame)
    frame = frame.drop_duplicates(
        subset=["source_app_id", "target_app_id", "dependency_type"]
    ).reset_index(drop=True)
    duplicates = before - len(frame)

    unknown: set[str] = set()
    if lookup:
        for column in ("source_app_id", "target_app_id"):
            unknown.update(
                value for value in frame[column] if value.lower() not in lookup
            )

    return frame, {
        "edges": len(frame),
        "self_loops_removed": self_loops,
        "duplicate_edges_removed": duplicates,
        "unknown_app_ids": sorted(unknown),
    }


def load_dependencies(
    path: str | Path,
    app_ids: Iterable[str] | None = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Load, normalise and clean a dependency CSV from disk."""

    raw = pd.read_csv(path, encoding="utf-8-sig", keep_default_na=False)
    return load_dependencies_frame(raw, app_ids)


def _strongly_connected_components(nodes: Sequence[str], adjacency: Mapping[str, set[str]]):
    """Iterative Kosaraju; returns a component id per node (0-based)."""

    visited: set[str] = set()
    order: list[str] = []

    for start in nodes:
        if start in visited:
            continue
        stack: list[tuple[str, bool]] = [(start, False)]
        while stack:
            node, finished = stack.pop()
            if finished:
                order.append(node)
                continue
            if node in visited:
                continue
            visited.add(node)
            stack.append((node, True))
            for nxt in adjacency.get(node, ()):  # type: ignore[arg-type]
                if nxt not in visited:
                    stack.append((nxt, False))

    reverse: dict[str, set[str]] = defaultdict(set)
    for source, targets in adjacency.items():
        for target in targets:
            reverse[target].add(source)

    component: dict[str, int] = {}
    current = 0
    for node in reversed(order):
        if node in component:
            continue
        queue = [node]
        component[node] = current
        while queue:
            item = queue.pop()
            for prev in reverse.get(item, ()):  # type: ignore[arg-type]
                if prev not in component:
                    component[prev] = current
                    queue.append(prev)
        current += 1

    return component


def _component_levels(
    component: Mapping[str, int],
    adjacency: Mapping[str, set[str]],
) -> tuple[dict[int, int], dict[int, set[int]], dict[int, set[int]]]:
    """Longest dependency chain per component (targets are level 0)."""

    count = max(component.values(), default=-1) + 1
    out_edges: dict[int, set[int]] = {index: set() for index in range(count)}
    incoming: dict[int, set[int]] = {index: set() for index in range(count)}

    for source, targets in adjacency.items():
        source_component = component[source]
        for target in targets:
            target_component = component[target]
            if source_component == target_component:
                continue
            out_edges[source_component].add(target_component)
            incoming[target_component].add(source_component)

    out_degree = {index: len(targets) for index, targets in out_edges.items()}
    level: dict[int, int] = {}
    best: dict[int, int] = defaultdict(int)
    queue: deque[int] = deque(index for index, degree in out_degree.items() if degree == 0)

    for index in queue:
        level[index] = 0

    while queue:
        current = queue.popleft()
        for parent in incoming[current]:
            best[parent] = max(best[parent], level[current] + 1)
            out_degree[parent] -= 1
            if out_degree[parent] == 0:
                level[parent] = best[parent]
                queue.append(parent)

    return level, out_edges, incoming


def _transitive(nodes: Sequence[str], reverse: Mapping[str, set[str]]) -> dict[str, set[str]]:
    """All applications that transitively depend on each application."""

    result: dict[str, set[str]] = {}
    for node in nodes:
        seen: set[str] = set()
        queue = deque(reverse.get(node, ()))
        while queue:
            item = queue.popleft()
            if item in seen or item == node:
                continue
            seen.add(item)
            queue.extend(reverse.get(item, ()))
        result[node] = seen
    return result


def build_dependency_report(
    apps: pd.DataFrame,
    dependencies: pd.DataFrame,
) -> dict[str, Any]:
    """Compute graph metrics, cycles, blast radius and a dependency-safe order."""

    if "final_r" in apps.columns:
        r_column = "final_r"
    else:
        r_column = "ai_r" if "ai_r" in apps.columns else "primary_r"

    nodes = [str(value) for value in apps["app_id"]]
    apps_by_id = {str(row["app_id"]): row for _, row in apps.iterrows()}

    adjacency: dict[str, set[str]] = {node: set() for node in nodes}
    reverse: dict[str, set[str]] = {node: set() for node in nodes}
    for _, edge in dependencies.iterrows():
        source = str(edge["source_app_id"])
        target = str(edge["target_app_id"])
        if source not in adjacency or target not in adjacency:
            continue
        adjacency[source].add(target)
        reverse[target].add(source)

    component = _strongly_connected_components(nodes, adjacency)
    level, _, _ = _component_levels(component, adjacency)
    transitive = _transitive(nodes, reverse)

    component_sizes: dict[int, int] = defaultdict(int)
    for value in component.values():
        component_sizes[value] += 1

    rows: list[dict[str, Any]] = []
    for node in nodes:
        app = apps_by_id[node]
        final_r = str(app.get(r_column, ""))
        dependents = sorted(transitive[node])
        active_dependents = [
            other
            for other in dependents
            if str(apps_by_id[other].get(r_column, "")) != "Retire"
        ]
        retire_blocked = final_r == "Retire" and bool(active_dependents)
        rows.append(
            {
                "app_id": node,
                "app_name": str(app.get("app_name", "")),
                "final_r": final_r,
                "confidence_pct": int(app.get("confidence_pct", 0) or 0),
                "direct_dependencies": len(adjacency[node]),
                "direct_dependents": len(reverse[node]),
                "transitive_dependents": len(dependents),
                "blast_radius_apps": ", ".join(dependents),
                "cluster_id": component[node] + 1,
                "cluster_size": component_sizes[component[node]],
                "cycle_member": component_sizes[component[node]] > 1,
                "dependency_level": level[component[node]],
                "retire_blocked": retire_blocked,
                "active_dependents": ", ".join(active_dependents),
            }
        )

    report = pd.DataFrame(rows)
    report = report.sort_values(
        by=["dependency_level", "final_r", "app_id"],
        key=lambda column: (
            column.map(lambda value: _R_PRIORITY.get(str(value), 9))
            if column.name == "final_r"
            else column
        ),
    ).reset_index(drop=True)
    report["sequence"] = report.index + 1

    cycles = [
        sorted(node for node, value in component.items() if value == cluster)
        for cluster, size in component_sizes.items()
        if size > 1
    ]
    cycles.sort(key=len, reverse=True)

    orphans = {
        node
        for node in nodes
        if not adjacency[node] and not reverse[node]
    }

    direct_edges = sorted(
        (source, target)
        for source, targets in adjacency.items()
        for target in targets
    )

    hubs = (
        report.sort_values("transitive_dependents", ascending=False)
        .head(5)
        .loc[:, ["app_id", "app_name", "transitive_dependents"]]
        .to_dict("records")
    )

    blocked = report[report["retire_blocked"]].loc[
        :, ["app_id", "app_name", "active_dependents"]
    ].to_dict("records")

    summary = {
        "total_apps": len(nodes),
        "total_dependencies": int(len(dependencies)),
        "cycle_count": len(cycles),
        "cycles": cycles,
        "orphan_apps": sorted(orphans),
        "top_dependency_hubs": hubs,
        "retire_blocked": blocked,
        "max_dependency_level": int(report["dependency_level"].max()) if len(report) else 0,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }

    return {
        "apps": report,
        "summary": summary,
        "adjacency": adjacency,
        "direct_edges": direct_edges,
    }


def _force_layout(
    nodes: Sequence[str],
    edges: Sequence[tuple[str, str]],
    iterations: int = 140,
) -> dict[str, tuple[float, float]]:
    """Small deterministic force-directed layout (no extra dependency)."""

    random.seed(7)
    count = max(len(nodes), 2)
    positions: dict[str, list[float]] = {}
    for index, node in enumerate(nodes):
        angle = 2 * math.pi * index / count
        positions[node] = [math.cos(angle), math.sin(angle)]

    ideal = 1.0 / math.sqrt(count)
    for step in range(iterations):
        displacement = {node: [0.0, 0.0] for node in nodes}

        for i, first in enumerate(nodes):
            for second in nodes[i + 1 :]:
                dx = positions[first][0] - positions[second][0]
                dy = positions[first][1] - positions[second][1]
                distance = max(math.hypot(dx, dy), 0.01)
                force = (ideal * ideal) / distance
                ux, uy = dx / distance, dy / distance
                displacement[first][0] += ux * force
                displacement[first][1] += uy * force
                displacement[second][0] -= ux * force
                displacement[second][1] -= uy * force

        for source, target in edges:
            dx = positions[source][0] - positions[target][0]
            dy = positions[source][1] - positions[target][1]
            distance = max(math.hypot(dx, dy), 0.01)
            force = (distance * distance) / ideal
            ux, uy = dx / distance, dy / distance
            displacement[source][0] -= ux * force
            displacement[source][1] -= uy * force
            displacement[target][0] += ux * force
            displacement[target][1] += uy * force

        temperature = 0.12 * (1 - step / iterations)
        for node in nodes:
            dx, dy = displacement[node]
            length = max(math.hypot(dx, dy), 0.01)
            limit = min(length, temperature)
            positions[node][0] += (dx / length) * limit
            positions[node][1] += (dy / length) * limit

    return {node: (value[0], value[1]) for node, value in positions.items()}


def render_graph_html(
    report: pd.DataFrame,
    title: str,
    edges: Sequence[tuple[str, str]] | None = None,
) -> str:
    """Return an interactive dependency graph coloured by final 7R."""

    nodes = report["app_id"].tolist()
    if edges is None:
        edges = list(report.attrs.get("direct_edges", []))
    edges = list(edges)
    positions = _force_layout(nodes, edges)

    edge_x: list[float | None] = []
    edge_y: list[float | None] = []
    for source, target in edges:
        x1, y1 = positions[source]
        x2, y2 = positions[target]
        edge_x.extend([x1, x2, None])
        edge_y.extend([y1, y2, None])

    figure = go.Figure()
    figure.add_trace(
        go.Scatter(
            x=edge_x,
            y=edge_y,
            mode="lines",
            line=dict(width=1.1, color="#94a3b8"),
            hoverinfo="skip",
            showlegend=False,
        )
    )

    colors = [
        R_META.get(str(row["final_r"]), {}).get("color", "#64748B")
        for _, row in report.iterrows()
    ]
    sizes = [
        14 + 2 * min(int(row["direct_dependents"]), 8) + min(int(row["transitive_dependents"]), 10)
        for _, row in report.iterrows()
    ]
    line_colors = ["#DC2626" if row["retire_blocked"] else "#ffffff" for _, row in report.iterrows()]

    hover = [
        (
            f"<b>{row['app_id']} · {row['app_name']}</b><br>"
            f"{row['final_r']} · {row['confidence_pct']}% confidence<br>"
            f"Depends on {row['direct_dependencies']} · {row['direct_dependents']} dependents<br>"
            f"Blast radius: {row['transitive_dependents']} app(s)<br>"
            f"Cluster {row['cluster_id']} · dependency level {row['dependency_level']}"
            + ("<br><b>Retire blocked by active dependents</b>" if row["retire_blocked"] else "")
        )
        for _, row in report.iterrows()
    ]

    figure.add_trace(
        go.Scatter(
            x=[positions[node][0] for node in nodes],
            y=[positions[node][1] for node in nodes],
            mode="markers+text",
            marker=dict(
                size=sizes,
                color=colors,
                line=dict(width=1.5, color=line_colors),
            ),
            text=nodes,
            textposition="bottom center",
            textfont=dict(size=9, color="#334155"),
            hovertext=hover,
            hoverinfo="text",
            showlegend=False,
        )
    )

    if len(edges) <= 80:
        for source, target in edges:
            x1, y1 = positions[source]
            x2, y2 = positions[target]
            figure.add_annotation(
                x=x2,
                y=y2,
                ax=x1,
                ay=y1,
                xref="x",
                yref="y",
                axref="x",
                ayref="y",
                showarrow=True,
                arrowhead=2,
                arrowsize=0.8,
                arrowwidth=1,
                arrowcolor="#94a3b8",
                opacity=0.65,
            )

    figure.update_layout(
        title=dict(text=title, x=0.01, font=dict(size=16, color="#0f172a")),
        paper_bgcolor="#ffffff",
        plot_bgcolor="#ffffff",
        margin=dict(l=20, r=20, t=50, b=20),
        xaxis=dict(visible=False),
        yaxis=dict(visible=False),
        hoverlabel=dict(bgcolor="#0f172a", font=dict(color="#ffffff")),
        height=720,
    )

    return figure.to_html(
        include_plotlyjs="cdn",
        full_html=True,
        config={"displayModeBar": False, "responsive": True},
    )


def write_graph_html(report: pd.DataFrame, out_path: str | Path, title: str) -> Path:
    """Write the interactive dependency graph to an HTML file."""

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(render_graph_html(report, title), encoding="utf-8")
    return out_path


def write_dependency_outputs(
    report: dict[str, Any],
    out_dir: str | Path,
    stem: str = "portfolio",
    title: str = "Application dependency map",
) -> dict[str, Path]:
    """Write the dependency CSV, summary JSON and interactive HTML graph."""

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    apps_report: pd.DataFrame = report["apps"]
    apps_report.attrs["direct_edges"] = report.get("direct_edges", [])

    csv_path = out_dir / f"{stem}_dependency_report.csv"
    json_path = out_dir / f"{stem}_dependency_summary.json"
    html_path = out_dir / f"{stem}_dependency_map.html"

    apps_report.drop(columns=["blast_radius_apps", "active_dependents"]).to_csv(
        csv_path, index=False, encoding="utf-8-sig"
    )
    json_path.write_text(
        json.dumps(report["summary"], indent=2), encoding="utf-8"
    )
    write_graph_html(apps_report, html_path, title)

    return {"csv": csv_path, "summary": json_path, "html": html_path}
