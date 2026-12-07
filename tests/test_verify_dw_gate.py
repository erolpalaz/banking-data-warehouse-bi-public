import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

from scripts import verify_dw_gate as gate


class GateTest(unittest.TestCase):
    def test_bounded_scenario_and_default_calendar(self):
        with tempfile.TemporaryDirectory() as folder:
            config, dates = gate.scenario(Path(folder), None)
            self.assertEqual(config, gate.METADATA / "synthetic_scenarios.yml")
            self.assertEqual(len(dates), 181)
            config, dates = gate.scenario(Path(folder), 3)
            self.assertEqual(config.parent, Path(folder))
            self.assertEqual(dates, ["2025-01-01", "2025-01-02", "2025-01-03"])
            with self.assertRaises(gate.GateError):
                gate.scenario(Path(folder), 182)

    def test_refuses_nonstandard_test_port_before_connecting(self):
        with patch.object(gate, "test_connection_info", return_value="port=55433"), \
                patch.object(gate.psycopg, "connect") as connect, self.assertRaises(gate.GateError):
            gate.test_session()
        connect.assert_not_called()

    def test_replay_rejects_a_single_insert_and_retains_count(self):
        loader = Mock(return_value=dict(status="REPLAYED", matched=5, inserted=1))
        results = {}
        with patch.object(gate, "dimension_loads", return_value=[("customer", "2025-01-01", loader, ())]):
            with self.assertRaisesRegex(gate.GateError, "customer 2025-01-01"):
                gate.load_dimensions(Mock(), {}, [], results, replay=True)
        self.assertEqual(results["customer"]["inserted"], 1)

    def test_as_of_counts_and_rejects_orphans_across_groups(self):
        conn = MagicMock()
        cursor = conn.cursor.return_value.__enter__.return_value
        cursor.execute.return_value.fetchall.return_value = [
            dict(observations=3, missing=0, ambiguous=0), dict(observations=2, missing=1, ambiguous=0)]
        results = {}
        with self.assertRaisesRegex(gate.GateError, "coverage"):
            gate.as_of_checks(conn, "synthetic", results)
        expected = {p.name for p in (gate.ROOT / "sql/examples").glob("*_as_of.sql")}
        self.assertEqual(set(results), expected)
        for counts in results.values():
            self.assertEqual(counts, dict(observations=5, missing=1, ambiguous=0))
