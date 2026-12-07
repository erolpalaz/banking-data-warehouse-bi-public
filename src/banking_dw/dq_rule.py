"""Kalite kataloğundaki mantıksal sürümleri geçmişi koruyarak yükler."""

from pathlib import Path

import yaml
from psycopg.types.json import Jsonb


class RuleCatalogueError(ValueError):
    pass


def rule_rows(catalogue):
    rows = []
    codes = set()
    for rule in catalogue["rules"]:
        code = rule["id"]
        version = rule.get("rule_version", 1)
        if code in codes or type(version) is not int or version < 1:
            raise RuleCatalogueError(f"Geçersiz kural kodu veya sürümü: {code}")
        codes.add(code)
        severity = catalogue["severity"][rule["severity"]]
        blocking = severity["default_blocking"]
        if type(blocking) is not bool and blocking != "threshold_dependent":
            raise RuleCatalogueError(f"Geçersiz yayın politikası: {code}")
        threshold = rule["threshold"]
        products = rule["affected_products"]
        if not isinstance(products, list) or not products or not all(isinstance(p, str) and p for p in products):
            raise RuleCatalogueError(f"Geçersiz yayın hedefi: {code}")
        rows.append((code, version, rule["test"].replace("_", " "), rule["domain"], rule["target"],
                     rule["quality_dimension"], rule["severity"], severity["weight"],
                     None if blocking == "threshold_dependent" else blocking, rule["test"],
                     threshold, catalogue["threshold_profiles"][threshold], sorted(set(products))))
    if not rows:
        raise RuleCatalogueError("Kalite kataloğu boş")
    return rows


def load_dq_rules(conn, catalogue_path: Path):
    rows = rule_rows(yaml.safe_load(catalogue_path.read_text(encoding="utf-8")))
    inserted = 0
    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(610314)")
        for row in rows:
            existing = conn.execute("""
                SELECT rule_name, domain, target_dataset, quality_dimension, severity, severity_weight,
                       is_blocking, rule_expression, threshold_profile, threshold_definition, affected_products
                FROM dw.dim_dq_rule WHERE rule_code=%s AND rule_version=%s
            """, row[:2]).fetchone()
            if existing is None:
                conn.execute("""
                    INSERT INTO dw.dim_dq_rule (rule_code, rule_version, rule_name, domain, target_dataset,
                        quality_dimension, severity, severity_weight, is_blocking, rule_expression,
                        threshold_profile, threshold_definition, affected_products)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                """, (*row[:-2], Jsonb(row[-2]), row[-1]))
                inserted += 1
            elif existing != row[2:]:
                raise RuleCatalogueError(f"{row[0]} tanımı değişti. Yeni bir rule_version gerekli.")
    return {"matched": len(rows), "inserted": inserted}
