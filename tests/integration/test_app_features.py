"""Kiểm thử tích hợp API và trang của các chức năng CN1–CN12."""

import csv
import io
import os
import re
import shutil
import tempfile
import time
import unittest
from io import BytesIO

from app import create_app
from werkzeug.security import generate_password_hash

from logstore.store import AUDIT_SOURCE, is_internal_audit_event
from webapp.maintenance import AutoMaintenanceWorker

PASSWORD = "strong-pass-123"


class FeatureAppBase(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.app = create_app(db_path=os.path.join(self.root, "db"), backup_path=os.path.join(self.root, "backups"),
                              secret_key="feature-test-secret")
        self.app.config.update(TESTING=True)
        self.store = self.app.extensions["logstore"]
        self.client = self.app.test_client()
        page = self.client.get("/setup")
        token = re.search(r'name="csrf_token" value="([^"]+)"', page.get_data(as_text=True)).group(1)
        self.client.post("/setup", data={"csrf_token": token, "username": "admin", "password": PASSWORD,
                                         "confirm_password": PASSWORD})
        for name, role in (("op", "operator"), ("view", "viewer")):
            self.store.put_user(name, {"password_hash": generate_password_hash(PASSWORD), "role": role, "enabled": True})

    def tearDown(self):
        self.app.extensions["logstore"].close()
        shutil.rmtree(self.root, ignore_errors=True)

    def login(self, username):
        client = self.app.test_client()
        page = client.get("/login")
        token = re.search(r'name="csrf_token" value="([^"]+)"', page.get_data(as_text=True)).group(1)
        response = client.post("/login", data={"csrf_token": token, "username": username, "password": PASSWORD})
        self.assertEqual(response.status_code, 302)
        return client

    @staticmethod
    def csrf(client):
        return {"X-CSRF-Token": client.get("/api/session").json["csrf_token"]}

    def audit_actions(self):
        return [e["fields"]["action"] for e in self.store.query(source=AUDIT_SOURCE, limit=500)
                if is_internal_audit_event(e)]

    def assertForbiddenFor(self, method, path, json=None, roles=("op", "view")):
        for user in roles:
            client = self.login(user)
            response = client.open(path, method=method, json=json, headers=self.csrf(client))
            self.assertEqual(response.status_code, 403, "%s %s với %s" % (method, path, user))

    def seed(self, n=30, now=None):
        now = int(time.time() * 1000) if now is None else now
        rows = []
        for i in range(n):
            level = ("INFO", "WARN", "ERROR")[i % 3]
            rows.append((level, ("pay", "api")[i % 2], "sự kiện số %d timeout" % i if i % 5 == 0 else "sự kiện số %d" % i,
                         {"trace_id": "T-%d" % (i % 4)}, now - i * 60_000))
        return self.store.put_many(rows)


class RocksdbAndKeysApiTest(FeatureAppBase):
    def test_admin_page_info_flush_compact_and_audit(self):
        self.seed(200)
        self.assertEqual(self.client.get("/admin/rocksdb").status_code, 200)
        info = self.client.get("/api/admin/rocksdb").json
        self.assertIn("idx_word", info["column_families"])
        flushed = self.client.post("/api/admin/rocksdb/flush", json={}, headers=self.csrf(self.client))
        self.assertEqual(flushed.status_code, 200)
        self.assertGreater(sum(flushed.json["after"]["default"]["files_per_level"]), 0)
        compacted = self.client.post("/api/admin/rocksdb/compact", json={"cf": "default"}, headers=self.csrf(self.client))
        self.assertEqual(compacted.json["after"]["default"]["files_per_level"][0], 0)
        self.assertEqual(self.client.post("/api/admin/rocksdb/compact", json={"cf": "nope"}, headers=self.csrf(self.client)).status_code, 400)
        self.assertEqual(self.client.post("/api/admin/rocksdb/flush", json={}).status_code, 400)  # thiếu CSRF
        self.assertIn("rocksdb.flush", self.audit_actions())
        self.assertIn("rocksdb.compact", self.audit_actions())
        self.assertForbiddenFor("POST", "/api/admin/rocksdb/flush", json={})
        self.assertForbiddenFor("GET", "/api/admin/rocksdb")
        self.assertEqual(self.login("view").get("/admin/rocksdb").status_code, 403)

    def test_key_browser_paging_prefix_and_errors(self):
        self.seed(120)
        first = self.client.get("/api/admin/keys?cf=idx_level&limit=50").json
        second = self.client.get("/api/admin/keys?cf=idx_level&limit=50&after=" + first["last"]).json
        keys = [k["hex"] for k in first["keys"] + second["keys"]]
        self.assertEqual(keys, sorted(keys))
        self.assertEqual(len(set(keys)), 100)
        errors = self.client.get("/api/admin/keys?cf=idx_level&prefix_hex=03").json
        self.assertTrue(all(k["decoded"]["level"] == "ERROR" for k in errors["keys"]))
        trace = self.client.get("/api/admin/keys?cf=idx_trace&prefix=T-1").json
        self.assertTrue(trace["keys"] and all(k["decoded"]["trace_id"] == "T-1" for k in trace["keys"]))
        self.assertEqual(self.client.get("/api/admin/keys?cf=idx_level&prefix_hex=zz").status_code, 400)
        self.assertIn("hex", self.client.get("/api/admin/keys?cf=idx_level&prefix_hex=zz").json["error"])
        self.assertEqual(self.client.get("/api/admin/keys?cf=khong").status_code, 400)
        users = self.client.get("/api/admin/keys?cf=users").get_data(as_text=True)
        self.assertNotIn("pbkdf2", users)
        self.assertNotIn("scrypt", users)
        self.assertForbiddenFor("GET", "/api/admin/keys?cf=default")


class DashboardTraceTailApiTest(FeatureAppBase):
    def test_dashboard_for_every_role(self):
        self.seed(40)
        for client in (self.client, self.login("op"), self.login("view")):
            data = client.get("/api/dashboard?hours=24").json
            self.assertEqual(data["total"], self.store.count())  # gồm cả bản ghi kiểm toán đăng nhập
            self.assertGreaterEqual(data["total"], 40)
            self.assertEqual(len(data["series"]), 24)
            self.assertEqual(client.get("/dashboard").status_code, 200)
        self.assertEqual(self.client.get("/api/dashboard?hours=5").status_code, 400)

    def test_trace_timeline_found_missing_and_escaped(self):
        now = int(time.time() * 1000)
        self.store.put_many([("INFO", "api", "bắt đầu", {"trace_id": "ORD/1<x>"}, now - 3000),
                             ("ERROR", "pay", "<script>alert(1)</script>", {"trace_id": "ORD/1<x>"}, now - 1000)])
        page = self.login("view").get("/trace/ORD/1<x>")
        html = page.get_data(as_text=True)
        self.assertEqual(page.status_code, 200)
        self.assertIn("2 bước", html)
        self.assertNotIn("<script>alert(1)</script>", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertLess(html.index("bắt đầu"), html.index("&lt;script&gt;"))
        missing = self.client.get("/trace/KHONG-CO")
        self.assertEqual(missing.status_code, 404)
        self.assertIn("Không tìm thấy trace", missing.get_data(as_text=True))
        self.assertIn("'/trace/'+encodeURIComponent", self.client.get("/").get_data(as_text=True))

    def test_tail_returns_only_new_matching_events(self):
        start = self.client.get("/api/events/tail").json["last"]
        now = int(time.time() * 1000)
        self.store.put_many([("INFO", "api", "a", None, now), ("ERROR", "pay", "b", None, now + 1)])
        rows = self.client.get("/api/events/tail?after=%s" % start).json
        self.assertEqual([e["msg"] for e in rows["events"]], ["a", "b"])
        again = self.client.get("/api/events/tail?after=%s" % rows["last"]).json
        self.assertEqual(again["events"], [])
        filtered = self.client.get("/api/events/tail?after=%s&level=ERROR&source=pay" % start).json
        self.assertEqual([e["msg"] for e in filtered["events"]], ["b"])
        self.assertEqual(self.client.get("/api/events/tail?after=xyz").status_code, 400)
        self.assertEqual(self.client.get("/api/events/tail?after=abcd").status_code, 400)


class AlertsApiTest(FeatureAppBase):
    def test_rule_crud_permissions_validation_and_check(self):
        rule = {"name": "Lỗi pay", "source": "pay", "min_level": "ERROR", "threshold": 2, "window_minutes": 10}
        created = self.client.post("/api/alerts/rules", json=rule, headers=self.csrf(self.client))
        self.assertEqual(created.status_code, 201)
        rule_id = created.json["id"]
        for bad in ({**rule, "threshold": 0}, {**rule, "window_minutes": 0}, {**rule, "min_level": "X"}):
            response = self.client.post("/api/alerts/rules", json=bad, headers=self.csrf(self.client))
            self.assertEqual(response.status_code, 400)
            self.assertRegex(response.json["error"], "ngưỡng|cửa sổ|mức")
        self.assertForbiddenFor("POST", "/api/alerts/rules", json=rule)
        self.assertForbiddenFor("POST", "/api/alerts/check", json={})
        self.assertEqual(self.login("view").get("/api/alerts/rules").json["rules"][0]["id"], rule_id)
        self.assertEqual(self.client.post("/api/alerts/check", json={}, headers=self.csrf(self.client)).json["fired"], [])
        now = int(time.time() * 1000)
        self.store.put_many([("ERROR", "pay", "x", None, now - 1000), ("FATAL", "pay", "y", None, now - 500)])
        fired = self.client.post("/api/alerts/check", json={}, headers=self.csrf(self.client)).json["fired"]
        self.assertEqual([f["count"] for f in fired], [2])
        self.assertEqual(self.client.post("/api/alerts/check", json={}, headers=self.csrf(self.client)).json["fired"], [])
        active = self.login("view").get("/api/alerts/active").json["alerts"]
        self.assertEqual(len(active), 1)
        self.assertEqual(self.client.put("/api/alerts/rules/" + rule_id, json={"enabled": False}, headers=self.csrf(self.client)).json["enabled"], False)
        self.assertEqual(self.client.delete("/api/alerts/rules/" + rule_id, headers=self.csrf(self.client)).status_code, 200)
        self.assertEqual(self.client.delete("/api/alerts/rules/" + rule_id, headers=self.csrf(self.client)).status_code, 404)
        for action in ("alert_rule.create", "alert.check", "alert_rule.update", "alert_rule.delete"):
            self.assertIn(action, self.audit_actions())
        self.assertEqual(self.login("view").get("/alerts").status_code, 200)

    def test_background_worker_fires_alerts_backs_up_and_applies_retention(self):
        self.store.save_rule({"name": "Mọi lỗi", "min_level": "ERROR", "threshold": 1, "window_minutes": 5})
        now = int(time.time() * 1000)
        self.store.put_many([("ERROR", "pay", "x", None, now - 1000), ("DEBUG", "a", "cũ", None, now - 3 * 86_400_000),
                             ("INFO", "a", "mới", None, now - 1000)])
        self.store.save_maintenance_config({"backup_enabled": True, "backup_interval_hours": 1, "backup_keep": 2,
                                            "retention_enabled": True, "retention_days": {"DEBUG": 1}})
        worker = AutoMaintenanceWorker(self.app, 60)
        first = worker.run_once(now)
        self.assertEqual(len(first["alerts"]), 1)
        self.assertIsNotNone(first["backup"])
        self.assertEqual(first["retention"]["DEBUG"], 1)
        second = worker.run_once(now + 30_000)
        self.assertEqual((second["alerts"], second["backup"], second["retention"]), ([], None, None))
        worker.run_once(now + 2 * 3_600_000)
        worker.run_once(now + 4 * 3_600_000)
        backups = [p for p in os.listdir(os.path.join(self.root, "backups")) if p.startswith("backup-")]
        self.assertEqual(len(backups), 2)
        self.assertTrue({"alert.fired", "backup.auto", "retention.by_level"} <= set(self.audit_actions()))


class TokenApiTest(FeatureAppBase):
    def ingest(self, token, event_id="e-1"):
        return self.app.test_client().post("/api/ingest", json=[{"level": "INFO", "msg": "xin chào", "source": "checkout",
                                                                  "source_event_id": event_id}],
                                           headers={"Authorization": "Bearer " + token})

    def test_web_tokens_ingest_revoke_and_permissions(self):
        created = self.client.post("/api/admin/tokens", json={"producer": "checkout"}, headers=self.csrf(self.client))
        self.assertEqual(created.status_code, 201)
        token = created.json["token"]
        self.assertEqual(self.ingest(token).status_code, 201)
        self.assertEqual(self.ingest(token).json["duplicates"], 1)
        listed = self.client.get("/api/admin/tokens").json["tokens"][0]
        self.assertEqual(listed["events_received"], 1)
        self.assertIsNotNone(listed["last_used_ms"])
        self.assertNotIn(token, self.client.get("/api/admin/tokens").get_data(as_text=True))
        self.assertEqual(self.ingest(token + "x").status_code, 401)
        self.assertEqual(self.ingest("lst_sai").status_code, 401)
        revoked = self.client.delete("/api/admin/tokens/" + created.json["id"], headers=self.csrf(self.client))
        self.assertEqual(revoked.status_code, 200)
        self.assertEqual(self.ingest(token, "e-2").status_code, 401)
        self.assertEqual(self.client.post("/api/admin/tokens", json={"producer": ""}, headers=self.csrf(self.client)).status_code, 400)
        self.assertForbiddenFor("POST", "/api/admin/tokens", json={"producer": "x"})
        self.assertForbiddenFor("GET", "/api/admin/tokens")
        actions = self.audit_actions()
        self.assertIn("token.create", actions)
        self.assertIn("token.revoke", actions)
        self.assertIn("event.ingest", actions)

    def test_environment_token_still_works(self):
        self.app.config["INGEST_TOKEN"] = "env-token-123"
        self.assertEqual(self.ingest("env-token-123").status_code, 201)


class MaintenanceApiTest(FeatureAppBase):
    def test_config_update_run_and_permissions(self):
        response = self.client.put("/api/admin/maintenance", json={"backup_keep": 2, "retention_days": {"DEBUG": 1}},
                                   headers=self.csrf(self.client))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["backup_keep"], 2)
        current = self.client.get("/api/admin/maintenance").get_json()
        echoed = self.client.put("/api/admin/maintenance", json=dict(current, backup_keep=2), headers=self.csrf(self.client))
        self.assertEqual(echoed.status_code, 200)
        self.assertEqual(echoed.get_json()["backup_keep"], 2)
        self.assertEqual(echoed.get_json()["last_backup_ms"], current["last_backup_ms"])
        bad = self.client.put("/api/admin/maintenance", json={"backup_keep": 0}, headers=self.csrf(self.client))
        self.assertEqual(bad.status_code, 400)
        self.assertIn("số bản sao lưu", bad.json["error"])
        for _ in range(3):
            run = self.client.post("/api/admin/maintenance/run", json={"action": "backup"}, headers=self.csrf(self.client))
            self.assertEqual(run.status_code, 200)
        self.assertEqual(len([p for p in os.listdir(os.path.join(self.root, "backups")) if p.startswith("backup-")]), 2)
        now = int(time.time() * 1000)
        self.store.put_many([("DEBUG", "a", "cũ", None, now - 2 * 86_400_000), ("ERROR", "a", "giữ", None, now - 2 * 86_400_000)])
        run = self.client.post("/api/admin/maintenance/run", json={"action": "retention"}, headers=self.csrf(self.client))
        self.assertEqual(run.json["deleted"]["DEBUG"], 1)
        self.assertEqual(run.json["total_deleted"], 1)
        self.assertEqual(self.client.post("/api/admin/maintenance/run", json={"action": "x"}, headers=self.csrf(self.client)).status_code, 400)
        self.assertForbiddenFor("PUT", "/api/admin/maintenance", json={"backup_keep": 3})
        self.assertForbiddenFor("POST", "/api/admin/maintenance/run", json={"action": "backup"})
        self.assertIn("maintenance.update", self.audit_actions())
        self.assertIn("maintenance.run", self.audit_actions())
        self.assertEqual(self.client.get("/admin/config").status_code, 200)


class FiltersCsvIncidentsSearchApiTest(FeatureAppBase):
    def test_saved_filters_are_private_per_user(self):
        op, view = self.login("op"), self.login("view")
        self.assertEqual(op.post("/api/filters", json={"name": "Lỗi pay", "filter": {"level": "ERROR", "source": "pay"}},
                                 headers=self.csrf(op)).status_code, 201)
        self.assertEqual(op.post("/api/filters", json={"name": "Lỗi pay", "filter": {}}, headers=self.csrf(op)).status_code, 400)
        self.assertEqual(op.post("/api/filters", json={"name": "", "filter": {}}, headers=self.csrf(op)).status_code, 400)
        self.assertEqual(view.get("/api/filters").json["filters"], [])
        self.assertEqual(view.delete("/api/filters/Lỗi pay", headers=self.csrf(view)).status_code, 404)
        self.assertEqual(op.get("/api/filters").json["filters"][0]["filter"], {"level": "ERROR", "source": "pay"})
        self.assertEqual(op.delete("/api/filters/Lỗi pay", headers=self.csrf(op)).status_code, 200)
        self.assertEqual(op.post("/api/filters", json={"name": "x", "filter": {}}).status_code, 400)  # thiếu CSRF
        self.assertIn("filter.create", self.audit_actions())

    def test_csv_export_bom_quoting_injection_and_row_count(self):
        now = int(time.time() * 1000)
        self.store.put_many([("ERROR", "pay", "Thanh toán, bị \"từ chối\"\ndòng 2", {"trace_id": "T-9"}, now - 1000),
                             ("INFO", "api", "=HYPERLINK(\"x\")", None, now - 2000),
                             ("INFO", "api", "bình thường", None, now - 3000)])
        response = self.login("view").get("/api/export.csv?hide_audit=1")
        self.assertEqual(response.status_code, 200)
        raw = response.get_data()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
        self.assertEqual(response.headers["Content-Type"], "text/csv; charset=utf-8")
        rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))
        self.assertEqual(len(rows) - 1, 3)
        self.assertEqual(response.headers["X-Row-Count"], "3")
        self.assertEqual(rows[1][4], "Thanh toán, bị \"từ chối\"\ndòng 2")
        self.assertEqual(rows[1][3], "T-9")
        self.assertEqual(rows[2][4], "'=HYPERLINK(\"x\")")
        only_errors = list(csv.reader(io.StringIO(self.client.get("/api/export.csv?level=ERROR&hide_audit=1").get_data(as_text=True).lstrip("﻿"))))
        self.assertEqual(len(only_errors) - 1, 1)
        self.assertEqual(self.client.get("/api/export.csv?level=X").status_code, 400)

    def test_incident_workflow_permissions_filter_and_delete(self):
        now = int(time.time() * 1000)
        error_id, info_id = (i.hex() for i in self.store.put_many([("ERROR", "pay", "lỗi", None, now - 1000),
                                                                    ("INFO", "pay", "ok", None, now - 500)]))
        op = self.login("op")
        rows = op.get("/api/events?level=ERROR&hide_audit=1").json["events"]
        self.assertEqual(rows[0]["incident"]["status"], "new")
        moved = op.put("/api/incidents/" + error_id, json={"status": "in_progress", "note": "đang xem"}, headers=self.csrf(op))
        self.assertEqual((moved.status_code, moved.json["label"]), (200, "Đang xử lý"))
        back = op.put("/api/incidents/" + error_id, json={"status": "new"}, headers=self.csrf(op))
        self.assertEqual(back.status_code, 400)
        self.assertIn("không thể chuyển", back.json["error"])
        self.assertEqual(op.put("/api/incidents/" + info_id, json={"status": "in_progress"}, headers=self.csrf(op)).status_code, 400)
        self.assertForbiddenFor("PUT", "/api/incidents/" + error_id, json={"status": "resolved"}, roles=("view",))
        self.assertEqual(len(self.client.get("/api/events?open_incidents=1").json["events"]), 1)
        op.put("/api/incidents/" + error_id, json={"status": "resolved"}, headers=self.csrf(op))
        self.assertEqual(self.client.get("/api/events?open_incidents=1").json["events"], [])
        history = self.client.get("/api/incidents/" + error_id).json["history"]
        self.assertEqual([h["by"] for h in history], ["op", "op"])
        self.assertIn("incident.update", self.audit_actions())
        self.client.delete("/api/events/" + error_id, headers=self.csrf(self.client))
        self.assertIsNone(self.store.incident(bytes.fromhex(error_id)))

    def test_word_search_mode_uses_index_and_matches_substring_for_whole_words(self):
        self.seed(60)
        word = self.client.get("/api/events?q=timeout&match=word&limit=1000").json
        sub = self.client.get("/api/events?q=timeout&match=substring&limit=1000").json
        self.assertEqual(word["search_mode"], "word-index")
        self.assertEqual(sub["search_mode"], "substring")
        self.assertEqual([e["id"] for e in word["events"]], [e["id"] for e in sub["events"]])
        accentless = self.client.get("/api/events?q=su&match=word&limit=1000").json
        self.assertEqual(accentless["count"], 60)
        phrase = self.client.get("/api/events?q=s%E1%BB%91%201&match=word").json
        self.assertEqual(phrase["search_mode"], "substring")
        self.assertEqual(self.client.get("/api/events?q=x&match=regex").status_code, 400)


class ImportKeepsIndexesTest(FeatureAppBase):
    def test_jsonl_import_updates_word_index_and_hour_counters(self):
        now = int(time.time() * 1000)
        body = ('{"level":"ERROR","source":"imp","msg":"đồng bộ thất bại","ts":%d}\n' % (now - 5000)).encode("utf-8")
        response = self.client.post("/api/import", data={"file": (BytesIO(body), "a.jsonl")},
                                    headers=self.csrf(self.client), content_type="multipart/form-data")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(self.client.get("/api/events?q=bai&match=word").json["count"], 1)
        self.assertTrue(self.store.verify_hour_counts()[0])


if __name__ == "__main__":
    unittest.main()
