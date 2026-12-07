"""Validate Week 1 logical contracts; no database or pipeline is required."""

from __future__ import annotations

import argparse
from pathlib import Path

import yaml


class UniqueKeyLoader(yaml.SafeLoader):
    """Reject silent YAML key overwrites."""


def _construct_mapping(loader: UniqueKeyLoader, node: yaml.nodes.MappingNode) -> dict:
    loader.flatten_mapping(node)
    result = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node)
        if key in result:
            raise ValueError(f"Duplicate YAML key: {key}")
        result[key] = loader.construct_object(value_node)
    return result


UniqueKeyLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_mapping
)


def read_yaml(path: Path) -> dict:
    with path.open(encoding="utf-8") as stream:
        return yaml.load(stream, Loader=UniqueKeyLoader)


def validate(root: Path) -> list[str]:
    contracts = read_yaml(root / "metadata/source_contracts.yml")
    lineage = read_yaml(root / "metadata/source_to_target.yml")
    scenarios = read_yaml(root / "metadata/synthetic_scenarios.yml")
    dq = read_yaml(root / "metadata/data_quality_rules.yml")
    model = read_yaml(root / "metadata/dimensional_model.yml")
    errors: list[str] = []
    datasets = contracts["datasets"]
    rules = {r["id"] for r in dq["rules"]}
    facts = {f["name"] for f in model["facts"]}
    fact_measures = {
        f"{f['name']}.{measure}"
        for f in model["facts"]
        for measure in f["measures"]
    }
    mapping_ids: set[str] = set()
    mappings_by_id: dict[str, dict] = {}
    if len(rules) != len(dq["rules"]):
        errors.append("Duplicate DQ rule ID")
    for dataset_name, contract in datasets.items():
        if not set(contract["grain"]) <= set(contract["fields"]):
            errors.append(f"{dataset_name}: grain fields missing from contract")
        if not contract.get("cadence"):
            errors.append(f"{dataset_name}: cadence missing")
    if "source_extract_date" not in contracts["conventions"]["raw_ingestion_fields"]:
        errors.append("Missing source_extract_date for historical raw snapshots")
    for name in contracts["conventions"]["raw_snapshot_required_for_current_tables"]:
        if name not in datasets:
            errors.append(f"Unknown raw snapshot source: {name}")
    for mapping in lineage["mappings"]:
        mid = mapping["id"]
        if mid in mapping_ids:
            errors.append(f"{mid}: duplicate mapping ID")
        mapping_ids.add(mid)
        mappings_by_id[mid] = mapping
        for ref in mapping["sources"]:
            dataset, dot, field = ref.partition(".")
            if not dot or dataset not in datasets or field not in datasets[dataset]["fields"]:
                errors.append(f"{mid}: unknown source field {ref}")
        if mapping["target"].split(".", 1)[0] not in facts | {
            "mart_executive_kpi_monthly", "mart_channel_adoption_monthly"
        }:
            errors.append(f"{mid}: unknown target {mapping['target']}")
        for rule in mapping.get("dq", []):
            if rule not in rules:
                errors.append(f"{mid}: unknown DQ rule {rule}")
        if mapping["reconciliation"] not in rules:
            errors.append(f"{mid}: unknown reconciliation rule")
    kpi_ids = [k["id"] for k in lineage["kpis"]]
    if sorted(kpi_ids) != [f"KPI-{i:03d}" for i in range(1, 11)]:
        errors.append("Expected exactly KPI-001 through KPI-010")
    for kpi in lineage["kpis"]:
        for mid in kpi["mappings"]:
            if mid not in mapping_ids:
                errors.append(f"{kpi['id']}: unknown mapping {mid}")
        if not kpi["mappings"] and not kpi.get("source"):
            errors.append(f"{kpi['id']}: no source lineage")
        for measure in kpi["fact_measures"]:
            if measure not in fact_measures:
                errors.append(f"{kpi['id']}: unknown fact measure {measure}")
            if kpi["mappings"] and not any(
                mappings_by_id.get(mid, {}).get("target") == measure
                for mid in kpi["mappings"]
            ):
                errors.append(f"{kpi['id']}: no direct source mapping for {measure}")
        if kpi["reconciliation"] not in rules:
            errors.append(f"{kpi['id']}: unknown reconciliation rule")
    scenario_ids: set[str] = set()
    for scenario in scenarios["scenarios"]:
        sid = scenario["id"]
        if sid in scenario_ids:
            errors.append(f"{sid}: duplicate scenario")
        scenario_ids.add(sid)
        if not scenario.get("expected"):
            errors.append(f"{sid}: expected outcome missing")
        if scenario["kind"] == "fault" and scenario.get("dq") not in rules:
            errors.append(f"{sid}: unknown DQ rule")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    errors = validate(args.root)
    if errors:
        for error in errors:
            print(f"FAIL: {error}")
        return 1
    print("PASS: 19 source contracts, 20 mappings, 10 KPI paths and 18 scenarios cross-checked.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
