"""Build a knowledge graph from spreadsheet / CSV text without any AI service.

The stored text of an XLSX/CSV document has one row per line, cells joined by
" | " (empty cells kept, so column positions survive). Two layouts are handled:

1. Grouped sheets (e.g. DCET cut-off lists): single-cell rows such as
   "College: E001 ..." start a group, and the rows below it are its items.
   Graph: Seat Type -> College -> Course, cut-off ranks shown on the edge.
2. Plain tables: the first all-text row is the header; for every data row the
   first text column becomes a node linked to the next text columns.

Output has the same shape as knowledge_graph_service._prepare_graph().
"""

import re

MAX_GROUPS = 25        # groups (e.g. colleges) drawn; a graph of 200+ is unreadable
MAX_NODES = 150
MAX_EDGES = 400
MAX_RANKS_SHOWN = 8

_CONTEXT = re.compile(r"^([A-Za-z][A-Za-z ]{1,30}):\s*(.+)$")


def _clean(value: str) -> str:
    return " ".join(value.split())


def _normalize(value: str) -> str:
    return _clean(value).casefold()


def _is_number(value: str) -> bool:
    try:
        float(value.replace(",", ""))
        return True
    except ValueError:
        return False


def _is_blank_marker(value: str) -> bool:
    return value in {"--", "-", "—", "NA", "N/A"}


def _short(value: str, limit: int = 80) -> str:
    value = _clean(value)
    if len(value) <= limit:
        return value
    cut = value[:limit].rsplit(" ", 1)[0]
    return (cut or value[:limit]) + "…"


def _type_from_header(header: str | None, fallback: str) -> str:
    if not header:
        return fallback
    text = _clean(header)
    text = re.sub(r"\s+name$", "", text, flags=re.IGNORECASE)
    return (text or fallback).title()[:80]


def _logical_lines(text: str) -> list[str]:
    """Re-join cells that contain line breaks (e.g. "ARTIFICIAL\nINTELLIGENCE").

    When column A is empty (as in the DCET lists) every real row starts with
    " | ", so a line that does not is the continuation of the previous cell.
    """
    lines = [ln for ln in text.splitlines() if ln.strip()]
    body = [ln for ln in lines if not ln.startswith("Sheet: ")]
    if not body:
        return lines
    starts = sum(1 for ln in body if ln.startswith(" | "))
    if starts / len(body) < 0.2:
        return lines  # rows start with data; line breaks cannot be told apart
    merged: list[str] = []
    for ln in lines:
        if ln.startswith(" | ") or ln.startswith("Sheet: ") or not merged:
            merged.append(ln)
        else:
            merged[-1] = merged[-1] + " " + ln.strip()
    return merged


def build_tabular_graph(text: str) -> tuple[list[dict], list[dict]]:
    nodes: dict[str, dict] = {}
    edges: dict[tuple[str, str, str], dict] = {}
    header: dict[int, str] = {}
    header_first: str | None = None

    group_keys: list[str] = []           # context keys in order first seen
    group_totals: dict[str, int] = {}    # how many of each group exist in the file
    group_drawn: dict[str, int] = {}
    current: dict[str, str] = {}         # context key -> node key of latest group
    parent_node: str | None = None       # innermost group data rows belong to
    skipping_group = False

    def add_node(label: str, entity_type: str, evidence: str, properties=None):
        key = _normalize(label)
        if key in nodes:
            return key
        if len(nodes) >= MAX_NODES:
            return None
        nodes[key] = {
            "label": label,
            "normalized_label": key,
            "entity_type": entity_type,
            "properties": dict(properties or {}),
            "source_text": _short(evidence, 300),
        }
        return key

    def add_edge(source, target, relationship: str, description: str, evidence: str):
        if source is None or target is None or source == target:
            return
        key = (source, target, _normalize(relationship))
        if key in edges or len(edges) >= MAX_EDGES:
            return
        edges[key] = {
            "source": source,
            "target": target,
            "relationship_type": relationship,
            "description": description or relationship,
            "source_text": _short(evidence, 300),
        }

    for line in _logical_lines(text):
        if not line.strip() or line.startswith("Sheet: "):
            continue
        # trailing space: the extractor strips the final " | " of a row
        cells = [c.strip() for c in (line + " ").split(" | ")]
        filled = [(i, c) for i, c in enumerate(cells) if c]
        if not filled:
            continue
        evidence = " | ".join(c for _, c in filled)

        # --- grouping rows such as "College: E001 ..." -------------------------
        if len(filled) == 1:
            match = _CONTEXT.match(filled[0][1])
            if match and len(match.group(1).split()) <= 3:
                key_name = match.group(1).strip().title()
                value = _clean(match.group(2))
                group_totals[key_name] = group_totals.get(key_name, 0) + 1
                if key_name not in group_keys:
                    group_keys.append(key_name)
                top_level = group_keys[0] == key_name
                drawn = group_drawn.get(key_name, 0)
                if drawn >= MAX_GROUPS:
                    skipping_group = True
                    parent_node = None
                    continue
                skipping_group = False
                group_drawn[key_name] = drawn + 1
                node_key = add_node(
                    _short(value), key_name, evidence, {"full_text": value[:300]}
                )
                current[key_name] = node_key
                parent_node = node_key
                if not top_level:
                    add_edge(
                        current.get(group_keys[0]), node_key, "includes",
                        f"{group_keys[0]} includes this {key_name.lower()}", evidence,
                    )
            continue

        if skipping_group:
            continue

        texts = [(i, c) for i, c in filled if not _is_number(c) and not _is_blank_marker(c)]
        numbers = [(i, c) for i, c in filled if _is_number(c)]
        markers = [(i, c) for i, c in filled if _is_blank_marker(c)]

        # --- header row: several cells, all text -------------------------------
        if len(filled) >= 2 and len(texts) == len(filled):
            if header_first is None or _normalize(filled[0][1]) == _normalize(header_first):
                header = {i: c for i, c in filled}
                header_first = filled[0][1]
                continue

        if not texts:
            continue
        first_index, first_text = texts[0]
        item_type = _type_from_header(header.get(first_index) or header_first, "Item")

        # --- data row inside a group -------------------------------------------
        if group_keys:
            if parent_node is None or not (numbers or markers):
                continue
            item = add_node(_short(first_text), item_type, evidence)
            ranks = [
                f"{header.get(i, 'col ' + str(i))}: {v}"
                for i, v in numbers if i != first_index
            ][:MAX_RANKS_SHOWN]
            add_edge(
                parent_node, item, "offers",
                "; ".join(ranks) if ranks else "no ranks listed", evidence,
            )
            continue

        # --- data row of a plain table -----------------------------------------
        if len(filled) < 2:
            continue
        properties = {
            header.get(i, f"col {i}"): v for i, v in numbers[:4]
        }
        primary = add_node(_short(first_text), item_type, evidence, properties)
        for i, value in texts[1:3]:
            column = header.get(i, f"col {i}")
            other = add_node(_short(value), _type_from_header(column, "Value"), evidence)
            add_edge(primary, other, column.lower()[:60] or "related to", f"{first_text} — {column}: {value}", evidence)

    # Tell the viewer when a group (e.g. colleges) was cut to keep the graph readable.
    for key_name, total in group_totals.items():
        drawn = group_drawn.get(key_name, 0)
        if drawn < total:
            for node in nodes.values():
                if node["entity_type"] == key_name:
                    node["properties"]["note"] = (
                        f"Showing the first {drawn} of {total} {key_name.lower()} entries."
                    )
                    break

    return list(nodes.values()), list(edges.values())
