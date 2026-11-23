import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

import bench  # noqa: E402


class BenchmarkTest(unittest.TestCase):
    def test_percentiles_use_nearest_rank_of_observed_latencies(self):
        samples = [1, 2, 3, 4, 100]

        self.assertEqual(bench.percentile(samples, 50), 3)
        self.assertEqual(bench.percentile(samples, 95), 100)
        self.assertEqual(bench.percentile(samples, 99), 100)

    def test_independent_write_trials_report_spread_and_sample_count(self):
        summary = getattr(bench, "throughput_summary", None)
        self.assertTrue(callable(summary), "independent write runs need a sample-aware summary")
        self.assertEqual(summary([10, 30, 20]), {
            "min": 10, "median": 20, "max": 30, "samples": 3,
        })

    def test_query_percentile_summary_reports_observation_count(self):
        result = bench.latency_summary([1, 2, 3, 4, 100])
        self.assertEqual(result, {"samples": 5, "p50": 3, "p95": 100, "p99": 100})

    def test_sqlite_keyword_search_uses_literal_substrings(self):
        with tempfile.TemporaryDirectory() as root:
            store = bench.SqliteStore(os.path.join(root, "bench.db"))
            try:
                store.put_many([
                    ("INFO", "svc", "UPSTREAM TIMEOUT", {}, 1),
                    ("INFO", "svc", "literal 100% complete", {}, 2),
                    ("INFO", "svc", "other", {}, 3),
                ])
                self.assertEqual(len(store.contains_query("timeout")), 1)
                self.assertEqual(len(store.contains_query("100%")), 1)
            finally:
                store.close()

    def test_keyword_search_benchmark_reports_observed_samples_and_match_counts(self):
        result = bench.keyword_search_summary(
            lambda term, limit: [term, limit], lambda term, limit: [term],
            keyword="timeout", repeats=4, limit=2,
        )
        self.assertEqual(result["keyword"], "timeout")
        self.assertEqual(result["rocksdb"]["samples"], 4)
        self.assertEqual(result["sqlite"]["samples"], 4)
        self.assertEqual(result["rocksdb"]["returned_rows"], 2)
        self.assertEqual(result["sqlite"]["returned_rows"], 1)


    def test_word_search_summary_reports_index_and_scan_for_each_keyword(self):
        from logstore import LogStore
        with tempfile.TemporaryDirectory() as root:
            store = LogStore(os.path.join(root, "db"))
            try:
                store.put_many([("ERROR", "svc", "upstream timeout sau 5ms", {}, 1_000),
                                ("INFO", "svc", "timeouts are different", {}, 2_000)])
                result = bench.word_search_summary(store, {"common": "timeout"}, repeats=3, limit=10)
                self.assertEqual(result["common"]["word_index"]["returned_rows"], 1)
                self.assertEqual(result["common"]["substring_scan"]["returned_rows"], 2)
                self.assertEqual(result["common"]["word_index"]["samples"], 3)
            finally:
                store.close()

    def test_rare_word_is_picked_from_low_frequency_tokens(self):
        events = [("INFO", "s", "alpha common", {}, 1), ("INFO", "s", "common beta", {}, 2), ("INFO", "s", "common", {}, 3)]
        self.assertEqual(bench.pick_rare_word(events, maximum=1), "beta")


if __name__ == "__main__":
    unittest.main()
