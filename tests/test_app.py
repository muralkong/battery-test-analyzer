import math
import tempfile
import unittest
from pathlib import Path
from app import Sample, analyze, demo_samples, read_samples, split_interval


class AnalyzerTests(unittest.TestCase):
    def test_constant_current_and_power(self):
        r=analyze([Sample(0,12,2,25),Sample(3600,12,2,25)])['totals']
        self.assertAlmostEqual(r['charge_ah'],2)
        self.assertAlmostEqual(r['charge_wh'],24)
        self.assertEqual(r['discharge_ah'],0)

    def test_sign_crossing_is_not_cancelled(self):
        r=analyze([Sample(0,12,-2,25),Sample(3600,12,2,25)])
        self.assertAlmostEqual(r['totals']['charge_ah'],.5)
        self.assertAlmostEqual(r['totals']['discharge_ah'],.5)
        self.assertAlmostEqual(r['totals']['charge_wh'],6)
        self.assertAlmostEqual(r['totals']['discharge_wh'],6)
        self.assertEqual([x['mode'] for x in r['segments']],['discharge','charge'])
        self.assertAlmostEqual(r['segments'][0]['end_s'],1800)

    def test_crossing_interpolates_voltage(self):
        parts=split_interval(Sample(0,10,-2,25),Sample(3600,14,2,25))
        self.assertAlmostEqual(parts[0]['energy_wh'],5)
        self.assertAlmostEqual(parts[1]['energy_wh'],7)

    def test_efficiency_requires_explicit_boundary_assertion(self):
        rows=[Sample(0,12,2,25),Sample(3600,12,2,25),Sample(3601,12,-2,25),Sample(7201,12,-2,25)]
        self.assertIsNone(analyze(rows)['totals']['round_trip_efficiency_pct'])
        self.assertAlmostEqual(analyze(rows,matched_cycle=True)['totals']['round_trip_efficiency_pct'],100)

    def test_skipped_cycles_and_gaps_are_not_bridged(self):
        rows=[Sample(0,12,2,25,'A'),Sample(10,12,2,25,'B'),Sample(100,12,2,25,'B')]
        r=analyze(rows,matched_cycle=True,max_gap_s=30)
        self.assertEqual(r['totals']['charge_wh'],0)
        self.assertEqual(r['skipped_cycle_boundary_intervals'],1)
        self.assertEqual(r['skipped_large_gap_intervals'],1)

    def test_rest_and_contiguous_segments(self):
        rows=[Sample(0,12,0,25),Sample(10,12,0,25),Sample(20,12,0,25)]
        r=analyze(rows)
        self.assertEqual(len(r['segments']),1)
        self.assertEqual(r['segments'][0]['mode'],'rest')
        self.assertEqual(r['totals']['integrated_duration_s'],20)

    def test_bad_timestamps_and_nonfinite_are_rejected(self):
        for rows in [[Sample(1,12,1,25),Sample(1,12,1,25)], [Sample(0,12,1,25),Sample(1,12,math.nan,25)]]:
            with self.assertRaises(ValueError): analyze(rows)

    def test_csv_missing_column_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'bad.csv';path.write_text('time_s,current_a\n0,1\n1,1\n')
            with self.assertRaises(ValueError): read_samples(path)

    def test_demo_balances_charge_coulombs(self):
        r=analyze(demo_samples())['totals']
        self.assertAlmostEqual(r['charge_ah'],r['discharge_ah'])
        self.assertAlmostEqual(r['charge_ah'],59/30)
        self.assertGreater(r['observed_discharge_charge_energy_ratio_pct'],90)
        self.assertLess(r['observed_discharge_charge_energy_ratio_pct'],100)


if __name__=='__main__': unittest.main()
