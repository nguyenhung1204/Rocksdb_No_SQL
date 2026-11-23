"""Kiểm thử đơn vị cho phần lõi của các chức năng CN1–CN12 trong LogStore."""

import json
import os
import random
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from logstore import LEVELS, LogStore  # noqa: E402
from logstore.gen import generate  # noqa: E402
from logstore.store import AUDIT_SOURCE, make_id  # noqa: E402
from logstore.store_ext import ALERT_SOURCE  # noqa: E402
from logstore.text import single_word, strip_accents, tokenize  # noqa: E402

T0 = 1_700_000_000_000
HOUR = 3_600_000


class FeatureStoreBase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "db")
        self.s = LogStore(self.path)

    def tearDown(self):
        try:
            self.s.close()
        except Exception:
            pass
        shutil.rmtree(self.dir, ignore_errors=True)

    def assertConsistent(self):
        """Bộ đếm theo giờ, bộ đếm tổng và chỉ mục từ phải khớp với dữ liệu thật."""
        ok, diff = self.s.verify_hour_counts()
        self.assertTrue(ok, "bộ đếm theo giờ lệch: %s" % dict(list(diff.items())[:5]))
        actual = dict.fromkeys(LEVELS, 0)
        for _key, value in self.s.db.items():
            actual[json.loads(value.decode("utf-8"))["level"]] += 1
        self.assertEqual(self.s.count_by_level(), actual)
        self.assertEqual(self.s.count(), sum(actual.values()))


# ============================================================================ CN1
class RocksdbAdminTest(FeatureStoreBase):
    def test_info_reports_every_column_family_with_non_negative_integers(self):
        info = self.s.rocksdb_info()
        self.assertEqual(set(info["column_families"]), {name for name, _ in self.s.column_families()})
        for cf in info["column_families"].values():
            for key in ("estimate_num_keys", "sst_size_bytes", "memtable_bytes", "live_data_bytes"):
                self.assertIsInstance(cf[key], int)
                self.assertGreaterEqual(cf[key], 0)
            self.assertEqual(len(cf["files_per_level"]), 7)
            self.assertTrue(all(isinstance(n, int) and n >= 0 for n in cf["files_per_level"]))
        self.assertEqual(info["options"]["compression"], "LZ4")

    def test_flush_creates_sst_files_and_compact_empties_level_zero(self):
        self.s.put_many(generate(10_000, end_ms=T0, seed=3))
        self.s.flush_cf()
        info = self.s.rocksdb_info()["column_families"]["default"]
        self.assertGreater(sum(info["files_per_level"]), 0)
        self.assertGreater(info["sst_size_bytes"], 0)
        self.s.put_many(generate(2_000, end_ms=T0 + HOUR, seed=4))
        self.s.flush_cf("default")
        self.assertGreaterEqual(self.s.rocksdb_info()["column_families"]["default"]["files_per_level"][0], 1)
        self.s.compact_cf()
        for name, cf in self.s.rocksdb_info()["column_families"].items():
            self.assertEqual(cf["files_per_level"][0], 0, name)
        self.assertEqual(self.s.count(), 12_000)

    def test_unknown_column_family_is_rejected(self):
        with self.assertRaises(ValueError):
            self.s.flush_cf("khong-ton-tai")


# ============================================================================ CN2
class KeyBrowserTest(FeatureStoreBase):
    def test_pages_are_byte_ordered_without_duplicates_or_gaps(self):
        self.s.put_many(generate(237, end_ms=T0, seed=5))
        all_keys = list(self.s.cf_level.keys())
        seen, after = [], None
        while True:
            page = self.s.browse_keys("idx_level", after=after, limit=50)
            seen.extend(bytes.fromhex(row["hex"]) for row in page["keys"])
            if not page["has_more"]:
                break
            after = bytes.fromhex(page["last"])
        self.assertEqual(seen, all_keys)
        self.assertEqual(seen, sorted(seen))
        back = self.s.browse_keys("idx_level", before=bytes.fromhex(self.s.browse_keys("idx_level", after=all_keys[99], limit=50)["first"]), limit=50)
        self.assertEqual([bytes.fromhex(r["hex"]) for r in back["keys"]], all_keys[50:100])

    def test_prefix_filters_and_decodes_index_keys(self):
        self.s.put_event("ERROR", "payment-service", "từ chối", {"trace_id": "T-1"}, ts_ms=T0)
        self.s.put_event("INFO", "api", "ok", {"trace_id": "T-2"}, ts_ms=T0 + 1)
        page = self.s.browse_keys("idx_level", prefix=bytes([3]))
        self.assertEqual(len(page["keys"]), 1)
        self.assertEqual(page["keys"][0]["decoded"]["level"], "ERROR")
        trace = self.s.browse_keys("idx_trace", prefix=b"T-2")
        self.assertEqual(trace["keys"][0]["decoded"]["trace_id"], "T-2")
        self.assertEqual(trace["keys"][0]["event_id"], make_id(T0 + 1, 0).hex())
        main = self.s.browse_keys("default", prefix=make_id(T0, 0))
        self.assertEqual(main["keys"][0]["value"]["msg"], "từ chối")

    def test_users_and_tokens_never_expose_secrets(self):
        self.s.put_user("alice", {"password_hash": "pbkdf2:secret-hash", "role": "admin", "enabled": True})
        created = self.s.create_token("checkout")
        users = json.dumps(self.s.browse_keys("users"), ensure_ascii=False)
        self.assertNotIn("secret-hash", users)
        self.assertIn("(ẩn)", users)
        tokens = json.dumps(self.s.browse_keys("tokens"), ensure_ascii=False)
        self.assertNotIn(created["token"], tokens)
        self.assertNotIn(self.s._token_digest(created["token"]), tokens)

    def test_invalid_arguments(self):
        with self.assertRaises(ValueError):
            self.s.browse_keys("default", limit=0)
        with self.assertRaises(ValueError):
            self.s.browse_keys("nope")


# ============================================================================ CN3
class HourlyCounterTest(FeatureStoreBase):
    def test_counters_stay_exact_after_every_kind_of_change(self):
        self.s.put_many(generate(1500, end_ms=T0 + 5 * HOUR, span_hours=6, seed=11))
        self.assertConsistent()
        eid = self.s.put_event("INFO", "api", "một", {"trace_id": "x"}, ts_ms=T0 + 30)
        self.assertConsistent()
        self.s.update_event(eid, level="FATAL")
        self.assertConsistent()
        self.s.delete_event(eid)
        self.assertConsistent()
        self.s.put_many([("WARN", "import", "nhập %d" % i, None, T0 + i * 1000) for i in range(50)])
        self.assertConsistent()
        self.s.put_ingested_many([("ERROR", "prod", "ingest", None, T0 + 7)], "prod", ["e-1"])
        self.s.put_ingested_many([("ERROR", "prod", "ingest", None, T0 + 7)], "prod", ["e-1"])
        self.assertConsistent()
        self.s.put_audit("admin", "event.create")
        self.s.purge_older_than(T0 + 2 * HOUR)
        self.assertConsistent()
        backup = os.path.join(self.dir, "ckpt")
        self.s.backup(backup)
        self.s.put_many(generate(100, end_ms=T0 + 6 * HOUR, seed=12))
        restored = os.path.join(self.dir, "restored")
        LogStore.restore(backup, restored)
        self.s.close()
        self.s = LogStore(restored)
        self.assertConsistent()

    def test_hour_bucket_handles_whole_timestamp_range(self):
        # Windows: datetime.fromtimestamp báo OSError với năm 9999, nên phải tính bằng epoch + timedelta.
        from logstore.store import MAX_TS_MS, hour_bucket
        from logstore.store_ext import local_time_text
        self.assertEqual(hour_bucket(0), "1970010100")
        self.assertEqual(hour_bucket(MAX_TS_MS), "9999123123")
        self.assertEqual(local_time_text(0), "1970-01-01 07:00:00")
        self.s.put_event("INFO", "a", "biên", ts_ms=MAX_TS_MS)
        self.assertConsistent()

    def test_old_database_without_counters_is_rebuilt_on_open(self):
        self.s.put_many(generate(400, end_ms=T0, seed=13))
        self.s.cf_meta.delete(b"\x00hourv")
        for key in [k for k in self.s.cf_meta.keys() if k.startswith(b"\x00hour:")]:
            self.s.cf_meta.delete(key)
        self.s.close()
        self.s = LogStore(self.path)
        self.assertConsistent()
        self.assertEqual(sum(sum(r["counts"].values()) for r in self.s.hourly_series(48, T0)), 400)

    def test_dashboard_totals_previous_window_and_error_sources(self):
        end = T0 + 10 * HOUR
        self.s.put_many([("ERROR", "pay", "x", None, end - 1000), ("ERROR", "pay", "y", None, end - 2000),
                         ("FATAL", "db", "z", None, end - 3000), ("INFO", "pay", "ok", None, end - 4000),
                         ("ERROR", "pay", "old", None, end - 30 * HOUR)])
        d = self.s.dashboard(24, end)
        self.assertEqual(d["total"], 4)
        self.assertEqual(d["totals"]["ERROR"], 2)
        self.assertEqual(d["previous_totals"]["ERROR"], 1)
        self.assertEqual(d["top_error_sources"][0], {"source": "pay", "total": 3, "errors": 2, "error_rate": 0.6667})
        self.assertEqual(len(d["series"]), 24)


# ============================================================================ CN4 + CN5
class TraceAndTailTest(FeatureStoreBase):
    def test_trace_steps_are_in_time_order_even_when_written_out_of_order(self):
        for ts in (T0 + 500, T0, T0 + 200):
            self.s.put_event("INFO", "svc", "b%d" % ts, {"trace_id": "ORD-1"}, ts_ms=ts)
        steps = self.s.trace_events("ORD-1")
        self.assertEqual([e["ts"] for e in steps], [T0, T0 + 200, T0 + 500])
        self.assertEqual(self.s.trace_events("khong-co"), [])
        with self.assertRaises(ValueError):
            self.s.trace_events("a\x00b")

    def test_tail_returns_only_newer_events_matching_filters(self):
        first = self.s.put_event("INFO", "a", "cũ", ts_ms=T0)
        self.s.put_event("ERROR", "a", "mới lỗi", ts_ms=T0 + 10)
        self.s.put_event("INFO", "b", "mới thường", ts_ms=T0 + 20)
        rows = self.s.query(after_id=first, reverse=False, limit=10)
        self.assertEqual([e["msg"] for e in rows], ["mới lỗi", "mới thường"])
        rows = self.s.query(after_id=first, reverse=False, limit=10, level="ERROR")
        self.assertEqual([e["msg"] for e in rows], ["mới lỗi"])
        rows = self.s.query(after_id=rows[-1]["id"], reverse=False, limit=10, source="b")
        self.assertEqual([e["msg"] for e in rows], ["mới thường"])


# ============================================================================ CN6
class AlertRuleTest(FeatureStoreBase):
    def rule(self, **overrides):
        body = {"name": "Lỗi thanh toán", "source": "pay", "min_level": "ERROR", "threshold": 3, "window_minutes": 5}
        body.update(overrides)
        return self.s.save_rule(body)

    def test_fires_at_threshold_and_not_below(self):
        rule = self.rule()
        now = T0 + HOUR
        self.s.put_many([("ERROR", "pay", "e%d" % i, None, now - 60_000 * i) for i in range(2)])
        self.assertEqual(self.s.evaluate_rules(now), [])
        self.s.put_event("FATAL", "pay", "e2", ts_ms=now - 1000)
        fired = self.s.evaluate_rules(now)
        self.assertEqual(len(fired), 1)
        self.assertEqual(fired[0]["count"], 3)
        alert = self.s.get(bytes.fromhex(fired[0]["event_id"]))
        self.assertEqual((alert["level"], alert["source"]), ("WARN", ALERT_SOURCE))
        self.assertEqual(self.s.get_rule(rule["id"])["last_fired_ms"], now)

    def test_no_duplicate_within_window_and_fires_again_after(self):
        self.rule(threshold=1, window_minutes=5)
        now = T0 + HOUR
        self.s.put_event("ERROR", "pay", "x", ts_ms=now - 1000)
        self.assertEqual(len(self.s.evaluate_rules(now)), 1)
        self.assertEqual(self.s.evaluate_rules(now + 60_000), [])
        later = now + 6 * 60_000
        self.s.put_event("ERROR", "pay", "y", ts_ms=later - 1000)
        self.assertEqual(len(self.s.evaluate_rules(later)), 1)

    def test_disabled_rule_and_other_sources_are_ignored(self):
        self.rule(threshold=1, enabled=False)
        self.rule(name="Mọi nguồn", source="", threshold=2)
        now = T0 + HOUR
        self.s.put_event("ERROR", "other", "x", ts_ms=now - 1000)
        self.assertEqual(self.s.evaluate_rules(now), [])
        self.s.put_event("ERROR", "pay", "y", ts_ms=now - 500)
        fired = self.s.evaluate_rules(now)
        self.assertEqual([f["rule"] for f in fired], ["Mọi nguồn"])
        self.assertEqual(self.s.evaluate_rules(now + 1000), [])  # cảnh báo không tự đếm chính nó

    def test_invalid_rules_are_rejected(self):
        for bad in ({"threshold": 0}, {"window_minutes": 0}, {"threshold": -1}, {"min_level": "LOUD"},
                    {"name": ""}, {"threshold": True}, {"extra": 1}):
            with self.assertRaises(ValueError, msg=bad):
                self.rule(**bad)
        rule = self.rule()
        self.assertIsNone(self.s.save_rule({"threshold": 9}, "khongco"))
        self.assertEqual(self.s.save_rule({"threshold": 9}, rule["id"])["threshold"], 9)
        self.assertTrue(self.s.delete_rule(rule["id"]))
        self.assertFalse(self.s.delete_rule(rule["id"]))


# ============================================================================ CN7
class TokenTest(FeatureStoreBase):
    def test_create_resolve_revoke_and_no_plaintext_stored(self):
        created = self.s.create_token("checkout-service", created_by="admin")
        self.assertEqual(self.s.resolve_token(created["token"]), (created["id"], "checkout-service"))
        self.assertIsNone(self.s.resolve_token(created["token"] + "x"))
        self.assertIsNone(self.s.resolve_token("lst_khong-ton-tai"))
        raw = b"".join(k + v for k, v in self.s.cf_tokens.items())
        self.assertNotIn(created["token"].encode(), raw)
        self.s.record_token_use(created["id"], 4)
        listed = self.s.list_tokens()[0]
        self.assertEqual(listed["events_received"], 4)
        self.assertNotIn("hash", listed)
        self.assertTrue(self.s.revoke_token(created["id"]))
        self.assertIsNone(self.s.resolve_token(created["token"]))
        self.assertTrue(self.s.list_tokens()[0]["revoked"])
        with self.assertRaises(ValueError):
            self.s.create_token("  ")


# ============================================================================ CN8
class LevelRetentionTest(FeatureStoreBase):
    def test_purges_only_the_level_before_cutoff_and_keeps_audit(self):
        self.s.put_many([("DEBUG", "a", "d-old", None, T0), ("DEBUG", "a", "d-new", None, T0 + 2 * HOUR),
                         ("INFO", "a", "i-old", None, T0), ("ERROR", "a", "e-old", None, T0)])
        audit_id = self.s.put_audit("admin", "event.create")
        removed = self.s.purge_level_older_than("DEBUG", T0 + HOUR)
        self.assertEqual(removed, 1)
        msgs = sorted(e["msg"] for e in self.s.query(limit=100) if e["source"] == "a")
        self.assertEqual(msgs, ["d-new", "e-old", "i-old"])
        self.assertIsNotNone(self.s.get(audit_id))
        self.assertConsistent()

    def test_policy_deletes_per_level_age_and_keeps_audit_records(self):
        now = T0 + 40 * 86_400_000
        self.s.put_many([("DEBUG", "a", "d2", None, now - 2 * 86_400_000), ("INFO", "a", "i8", None, now - 8 * 86_400_000),
                         ("INFO", "a", "i3", None, now - 3 * 86_400_000), ("ERROR", "a", "e20", None, now - 20 * 86_400_000),
                         ("FATAL", "a", "f31", None, now - 31 * 86_400_000)])
        self.s._write_events([("INFO", AUDIT_SOURCE, "admin x", {"_audit": True, "actor": "admin", "action": "x", "status": 200},
                               now - 9 * 86_400_000)], allow_audit=True)
        deleted = self.s.purge_by_level_policy({"DEBUG": 1, "INFO": 7, "WARN": 14, "ERROR": 30, "FATAL": 30}, now)
        self.assertEqual(deleted, {"DEBUG": 1, "INFO": 1, "WARN": 0, "ERROR": 0, "FATAL": 1})
        left = sorted(e["msg"] for e in self.s.query(limit=100))
        self.assertEqual(left, ["admin x", "e20", "i3"])
        self.assertConsistent()

    def test_late_events_in_one_batch_never_share_an_id(self):
        # Lỗi cũ: sự kiện đến trễ cùng mili giây với một sự kiện khác trong cùng batch bị cấp trùng ID và ghi đè.
        ids = self.s.put_many([("DEBUG", "a", "1", None, T0), ("INFO", "a", "2", None, T0 + HOUR),
                               ("INFO", "a", "3", None, T0), ("WARN", "a", "4", None, T0)])
        self.assertEqual(len(set(ids)), 4)
        self.assertEqual(sorted(e["msg"] for e in self.s.query(limit=10)), ["1", "2", "3", "4"])
        self.assertConsistent()

    def test_config_validation(self):
        config = self.s.save_maintenance_config({"backup_enabled": True, "backup_keep": 3, "retention_days": {"DEBUG": 2}})
        self.assertEqual((config["backup_keep"], config["retention_days"]["DEBUG"], config["retention_days"]["INFO"]), (3, 2, 7))
        for bad in ({"backup_keep": 0}, {"backup_interval_hours": 0}, {"retention_days": {"LOUD": 1}},
                    {"retention_days": {"INFO": 0}}, {"backup_enabled": "yes"}, {"x": 1}):
            with self.assertRaises(ValueError, msg=bad):
                self.s.save_maintenance_config(bad)

    def test_audit_preserving_purge_keeps_level_counters_exact(self):
        # Lỗi cũ: dọn dữ liệu có audit làm bộ đếm theo mức tăng thay vì giảm.
        self.s.put_many(generate(300, end_ms=T0, seed=21))
        self.s._write_events([("INFO", AUDIT_SOURCE, "admin y", {"_audit": True, "actor": "admin", "action": "y", "status": 200},
                               T0 - 10)], allow_audit=True)
        self.s.purge_older_than(T0 + 1)
        self.assertEqual(self.s.count(), 1)
        self.assertConsistent()


# ============================================================================ CN9
class SavedFilterTest(FeatureStoreBase):
    def test_filters_belong_to_one_user(self):
        self.s.save_filter("an", "Lỗi thanh toán", {"level": "ERROR", "source": "payment-service"})
        self.s.save_filter("binh", "Của Bình", {"q": "timeout"})
        self.assertEqual([f["name"] for f in self.s.list_filters("an")], ["Lỗi thanh toán"])
        self.assertEqual([f["name"] for f in self.s.list_filters("binh")], ["Của Bình"])
        self.assertFalse(self.s.delete_filter("binh", "Lỗi thanh toán"))
        self.assertTrue(self.s.delete_filter("an", "Lỗi thanh toán"))

    def test_empty_duplicate_or_invalid_filters_are_rejected(self):
        self.s.save_filter("an", "A", {})
        for name, body in (("", {}), ("   ", {}), ("A", {}), ("B", {"level": "LOUD"}), ("C", {"unknown": 1}),
                           ("D", {"source": "x" * 300})):
            with self.assertRaises(ValueError, msg=name):
                self.s.save_filter("an", name, body)


# ============================================================================ CN11
class IncidentTest(FeatureStoreBase):
    def test_valid_and_invalid_transitions(self):
        eid = self.s.put_event("ERROR", "pay", "lỗi", ts_ms=T0)
        self.assertEqual(self.s.incident_status(eid), "new")
        self.assertEqual(self.s.set_incident(eid, "in_progress", "đang xem", "lan")["status"], "in_progress")
        with self.assertRaises(ValueError):
            self.s.set_incident(eid, "new")
        self.assertEqual(self.s.set_incident(eid, "resolved", None, "lan")["status"], "resolved")
        with self.assertRaises(ValueError):
            self.s.set_incident(eid, "resolved")
        self.assertEqual(len(self.s.set_incident(eid, "in_progress", "mở lại", "an")["history"]), 3)
        with self.assertRaises(ValueError):
            self.s.set_incident(eid, "closed")
        info = self.s.put_event("INFO", "pay", "ok", ts_ms=T0 + 1)
        with self.assertRaises(ValueError):
            self.s.set_incident(info, "in_progress")
        self.assertIsNone(self.s.set_incident(make_id(T0 + 99, 0), "in_progress"))

    def test_open_filter_and_cleanup_on_delete_and_purge(self):
        a = self.s.put_event("ERROR", "pay", "a", ts_ms=T0)
        b = self.s.put_event("FATAL", "pay", "b", ts_ms=T0 + 1)
        self.s.put_event("INFO", "pay", "c", ts_ms=T0 + 2)
        self.s.set_incident(a, "resolved", "xong", "lan")
        self.assertEqual([e["msg"] for e in self.s.query(open_incidents=True, limit=10)], ["b"])
        self.s.set_incident(b, "in_progress", None, "lan")
        self.s.delete_event(b)
        self.assertIsNone(self.s.incident(b))
        self.s.purge_older_than(T0 + 10)
        self.assertEqual(list(self.s.cf_incidents.keys()), [])


# ============================================================================ CN12
class WordIndexTest(FeatureStoreBase):
    WORDS = ["thanh toán", "từ chối", "timeout", "kết nối", "cơ sở dữ liệu", "đơn hàng", "hoàn tất", "retry", "kho"]

    def test_tokenizer_handles_vietnamese(self):
        words = tokenize("Thanh toán ORD-1 bị TỪ CHỐI, timeout!")
        self.assertTrue({"thanh", "toán", "toan", "ord", "từ", "chối", "choi", "timeout"} <= words)
        self.assertNotIn("1", words)
        self.assertEqual(strip_accents("Đơn hàng"), "Don hang")
        self.assertEqual(single_word("Timeout"), "timeout")
        self.assertIsNone(single_word("hai từ"))
        self.assertIsNone(single_word("a"))

    def test_index_matches_manual_scan_on_seeded_random_data(self):
        rng = random.Random(2026)
        events = []
        for i in range(1500):
            msg = " ".join(rng.choice(self.WORDS) for _ in range(rng.randint(1, 4)))
            events.append((rng.choice(LEVELS), rng.choice(["a", "b"]), msg, None, T0 + i * 1000))
        self.s.put_many(events)
        for query in ("toán", "toan", "chối", "timeout", "kho", "liệu", "lieu", "hiếm"):
            via_index = [bytes.fromhex(e["id"]) for e in self.s.query(word=query, limit=10_000, reverse=False)]
            self.assertEqual(via_index, self.s.word_scan_ids(query), query)

    def test_update_delete_purge_and_rebuild_keep_index_clean(self):
        eid = self.s.put_event("ERROR", "pay", "kết nối timeout", ts_ms=T0)
        self.assertEqual(len(self.s.query(word="timeout")), 1)
        self.s.update_event(eid, msg="kết nối ổn định")
        self.assertEqual(self.s.query(word="timeout"), [])
        self.assertEqual(len(self.s.query(word="ổn")), 1)
        self.s.delete_event(eid)
        self.assertEqual(list(self.s.cf_word.keys()), [])
        self.s.put_many([("INFO", "x", "đơn hàng cũ", None, T0), ("INFO", "x", "đơn hàng mới", None, T0 + 2 * HOUR)])
        self.s.purge_older_than(T0 + HOUR)
        self.assertEqual([e["msg"] for e in self.s.query(word="hàng")], ["đơn hàng mới"])
        self.assertFalse(any(b"c\xc5\xa9" in k for k in self.s.cf_word.keys()))
        before = sorted(self.s.cf_word.keys())
        self.assertEqual(self.s.rebuild_word_index(), 1)
        self.assertEqual(sorted(self.s.cf_word.keys()), before)


if __name__ == "__main__":
    unittest.main()
