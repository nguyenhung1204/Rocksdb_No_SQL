"""Các chức năng mở rộng của LogStore (CN1–CN12).

Lớp StoreExtensions được trộn vào LogStore nên mọi thao tác với RocksDB vẫn đi qua
LogStore. Những thay đổi cần nguyên tử (sự kiện + chỉ mục + bộ đếm) dùng chung
WriteBatch với sự kiện; dữ liệu cấu hình độc lập (quy tắc, token, bộ lọc) ghi bằng
một lần put/WriteBatch riêng.
"""

import hashlib
import hmac
import json
import secrets
import time
from datetime import datetime, timedelta, timezone

from rocksdict import WriteBatch

from .store import (ID_LEN, LEVEL_NUM, LEVELS, META_HOUR_PREFIX, MIN_ID, hour_bucket, hour_key, make_id,
                    is_internal_audit_event, split_id)
from .text import normalize_word, tokenize

ALERT_SOURCE = "alert-engine"
INCIDENT_STATUSES = ("new", "in_progress", "resolved")
INCIDENT_LABELS = {"new": "Mới", "in_progress": "Đang xử lý", "resolved": "Đã xử lý"}
INCIDENT_TRANSITIONS = {
    "new": {"in_progress", "resolved"},
    "in_progress": {"resolved"},
    "resolved": {"in_progress"},
}
META_MAINTENANCE = b"\x00cfg:maintenance"
DEFAULT_MAINTENANCE = {
    "backup_enabled": False,
    "backup_interval_hours": 6,
    "backup_keep": 5,
    "retention_enabled": False,
    "retention_days": {"DEBUG": 1, "INFO": 7, "WARN": 14, "ERROR": 30, "FATAL": 30},
    "last_backup_ms": 0,
    "last_retention_ms": 0,
}
LEVEL_TAG = {i: name for name, i in LEVEL_NUM.items()}
OPTIONS_SUMMARY = {
    "compression": "LZ4",
    "bloom_filter_bits_per_key": 10,
    "block_cache_bytes": 32 * 1024 * 1024,
    "write_buffer_bytes": 64 * 1024 * 1024,
    "max_write_buffer_number": 3,
    "max_background_jobs": 4,
}
SENSITIVE_USER_FIELDS = {"password_hash"}
SENSITIVE_TOKEN_FIELDS = {"hash"}
MAX_PREFS_PER_USER = 50
MAX_RULES = 100
MAX_TOKENS = 128


def _now_ms():
    return int(time.time() * 1000)


def _json(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _successor(key):
    """Khóa nhỏ nhất lớn hơn mọi khóa bắt đầu bằng key (dùng làm cận trên của tiền tố)."""
    return key + b"\xff" * 64


class StoreExtensions:
    # ================================================================ CN1 quản trị RocksDB
    def rocksdb_info(self):
        def prop(cf, name):
            value = cf.property_int_value(name)
            return int(value) if value is not None else 0

        families = {}
        for name, cf in self.column_families():
            families[name] = {
                "estimate_num_keys": prop(cf, "rocksdb.estimate-num-keys"),
                "sst_size_bytes": prop(cf, "rocksdb.total-sst-files-size"),
                "live_data_bytes": prop(cf, "rocksdb.estimate-live-data-size"),
                "memtable_bytes": prop(cf, "rocksdb.cur-size-all-mem-tables"),
                "memtable_entries": prop(cf, "rocksdb.num-entries-active-mem-table"),
                "immutable_memtables": prop(cf, "rocksdb.num-immutable-mem-table"),
                "files_per_level": [prop(cf, "rocksdb.num-files-at-level%d" % level) for level in range(7)],
            }
        return {
            "path": self.path,
            "column_families": families,
            "options": dict(OPTIONS_SUMMARY),
            "block_cache_usage_bytes": prop(self.db, "rocksdb.block-cache-usage"),
            "latest_sequence_number": int(self.db.latest_sequence_number()),
            "sst_files": len(self.db.live_files()),
        }

    def _cf_by_name(self, name):
        for cf_name, cf in self.column_families():
            if cf_name == name:
                return cf
        raise ValueError("column family không tồn tại: %s" % name)

    def flush_cf(self, name=None):
        targets = self.column_families() if not name else [(name, self._cf_by_name(name))]
        with self._lock:
            for _cf_name, cf in targets:
                cf.flush()
        return [cf_name for cf_name, _ in targets]

    def compact_cf(self, name=None):
        targets = self.column_families() if not name else [(name, self._cf_by_name(name))]
        with self._lock:
            for _cf_name, cf in targets:
                cf.flush()
                cf.compact_range(None, None)
        return [cf_name for cf_name, _ in targets]

    # ================================================================ CN2 trình duyệt khóa
    def _decode_key(self, cf_name, key, value):
        out = {"hex": key.hex(), "size": len(value)}
        try:
            if cf_name == "default" and len(key) == ID_LEN:
                ts_ms, seq = split_id(key)
                record = json.loads(value.decode("utf-8"))
                out["decoded"] = {"ts": ts_ms, "seq": seq}
                out["event_id"] = key.hex()
                out["value"] = record
            elif cf_name == "idx_level" and len(key) == ID_LEN + 1:
                ts_ms, seq = split_id(key[1:])
                out["decoded"] = {"level": LEVEL_TAG.get(key[0], "?"), "ts": ts_ms, "seq": seq}
                out["event_id"] = key[1:].hex()
            elif cf_name in ("idx_source", "idx_trace", "idx_word") and b"\x00" in key:
                prefix, event_id = key[:-ID_LEN - 1], key[-ID_LEN:]
                ts_ms, seq = split_id(event_id)
                label = {"idx_source": "source", "idx_trace": "trace_id", "idx_word": "word"}[cf_name]
                out["decoded"] = {label: prefix.decode("utf-8", "replace"), "ts": ts_ms, "seq": seq}
                out["event_id"] = event_id.hex()
            elif cf_name == "incidents" and len(key) == ID_LEN:
                out["decoded"] = {"ts": split_id(key)[0]}
                out["event_id"] = key.hex()
                out["value"] = json.loads(value.decode("utf-8"))
            else:
                out["decoded"] = {"text": key.decode("utf-8", "replace")}
                if value:
                    try:
                        parsed = json.loads(value.decode("utf-8"))
                    except (UnicodeDecodeError, json.JSONDecodeError):
                        parsed = value.decode("utf-8", "replace")[:200]
                    if isinstance(parsed, dict):
                        hidden = SENSITIVE_USER_FIELDS if cf_name == "users" else (
                            SENSITIVE_TOKEN_FIELDS if cf_name == "tokens" else set())
                        parsed = {k: ("(ẩn)" if k in hidden else v) for k, v in parsed.items()}
                    out["value"] = parsed
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
            out["decoded"] = {"text": key.decode("utf-8", "replace")}
        return out

    @staticmethod
    def _hidden_key(cf_name, key):
        """Khóa chỉ mục băm token là bí mật: không đưa vào trình duyệt khóa."""
        return cf_name == "tokens" and key.startswith(b"h\x00")

    def browse_keys(self, cf_name, prefix=b"", after=None, before=None, limit=50):
        """Duyệt khóa thô của một CF theo thứ tự byte, phân trang bằng khóa biên (không trùng, không sót)."""
        if not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ValueError("limit phải trong khoảng 1-500")
        if after is not None and before is not None:
            raise ValueError("chỉ dùng after hoặc before")
        cf = self._cf_by_name(cf_name)
        lo, hi = prefix, _successor(prefix) if prefix else None
        it = cf.iter()
        rows = []
        if before is None:
            if after is not None:
                it.seek(after)
                if it.valid() and it.key() == after:
                    it.next()
            else:
                it.seek(lo)
            while it.valid() and len(rows) <= limit:
                key = it.key()
                if prefix and not key.startswith(prefix):
                    break
                if not self._hidden_key(cf_name, key):
                    rows.append((key, it.value()))
                it.next()
            has_more = len(rows) > limit
            rows = rows[:limit]
            has_prev = after is not None
        else:
            it.seek_for_prev(before)
            if it.valid() and it.key() == before:
                it.prev()
            while it.valid() and len(rows) <= limit:
                key = it.key()
                if prefix and not key.startswith(prefix):
                    break
                if not self._hidden_key(cf_name, key):
                    rows.append((key, it.value()))
                it.prev()
            has_prev = len(rows) > limit
            rows = list(reversed(rows[:limit]))
            has_more = True
        del hi
        return {
            "cf": cf_name,
            "keys": [self._decode_key(cf_name, key, value) for key, value in rows],
            "first": rows[0][0].hex() if rows else None,
            "last": rows[-1][0].hex() if rows else None,
            "has_more": has_more,
            "has_prev": has_prev,
        }

    # ================================================================ CN3 thống kê theo giờ
    def hourly_counts(self, start_ms, end_ms):
        """{(gio, muc): so} cho moi gio UTC trong [start, end]."""
        lo = META_HOUR_PREFIX + hour_bucket(max(start_ms, 0)).encode("ascii")
        hi = META_HOUR_PREFIX + hour_bucket(max(end_ms, 0)).encode("ascii") + b";"
        out = {}
        for key, value in self._scan(self.cf_meta, lo, hi):
            bucket, level = key[len(META_HOUR_PREFIX):].decode("ascii").split(":")
            out[(bucket, level)] = int(value)
        return out

    def hourly_series(self, hours=24, end_ms=None):
        end_ms = _now_ms() if end_ms is None else end_ms
        end_hour = end_ms // 3_600_000 * 3_600_000
        start_hour = end_hour - (hours - 1) * 3_600_000
        counts = self.hourly_counts(start_hour, end_hour)
        series = []
        for index in range(hours):
            ts = start_hour + index * 3_600_000
            bucket = hour_bucket(ts)
            series.append({"ts": ts, "counts": {lv: counts.get((bucket, lv), 0) for lv in LEVELS}})
        return series

    def verify_hour_counts(self):
        """So bộ đếm theo giờ với số đếm thực tế khi quét CF default. Trả về (khớp, khác biệt)."""
        actual = {}
        it = self.db.iter()
        it.seek_to_first()
        while it.valid():
            ts_ms, _ = split_id(it.key())
            level = json.loads(it.value().decode("utf-8"))["level"]
            bucket = (hour_bucket(ts_ms), level)
            actual[bucket] = actual.get(bucket, 0) + 1
            it.next()
        stored = {}
        for key, value in self._scan(self.cf_meta, META_HOUR_PREFIX, META_HOUR_PREFIX + b"\xff"):
            bucket, level = key[len(META_HOUR_PREFIX):].decode("ascii").split(":")
            stored[(bucket, level)] = int(value)
        diff = {key: (stored.get(key, 0), actual.get(key, 0))
                for key in set(stored) | set(actual) if stored.get(key, 0) != actual.get(key, 0)}
        return not diff, diff

    def dashboard(self, hours=24, end_ms=None):
        end_ms = _now_ms() if end_ms is None else end_ms
        series = self.hourly_series(hours, end_ms)
        start_ms = series[0]["ts"]
        window_end = series[-1]["ts"] + 3_600_000 - 1
        prev = self.hourly_series(hours, start_ms - 1)

        def totals(rows):
            out = dict.fromkeys(LEVELS, 0)
            for row in rows:
                for level, count in row["counts"].items():
                    out[level] += count
            return out

        current_totals, previous_totals = totals(series), totals(prev)
        lo, hi = self._time_bounds(start_ms, window_end)
        errors_by_source = {}
        for lv in (LEVEL_NUM["ERROR"], LEVEL_NUM["FATAL"]):
            for event_id in self._ids_from_index(self.cf_level, bytes([lv]), lo, hi, False):
                raw = self.db.get(event_id)
                if raw is None:
                    continue
                source = json.loads(raw.decode("utf-8"))["source"]
                errors_by_source[source] = errors_by_source.get(source, 0) + 1
        per_source = []
        for source in self.sources():
            prefix = source.encode("utf-8") + b"\x00"
            total = sum(1 for _ in self._scan(self.cf_source, prefix + lo, prefix + hi))
            if total:
                errors = errors_by_source.get(source, 0)
                per_source.append({"source": source, "total": total, "errors": errors,
                                   "error_rate": round(errors / total, 4)})
        per_source.sort(key=lambda row: (-row["errors"], -row["total"], row["source"]))
        return {
            "hours": hours,
            "start_ms": start_ms,
            "end_ms": window_end,
            "series": series,
            "totals": current_totals,
            "previous_totals": previous_totals,
            "total": sum(current_totals.values()),
            "previous_total": sum(previous_totals.values()),
            "top_error_sources": [row for row in per_source if row["errors"]][:5],
            "sources": per_source,
        }

    # ================================================================ CN4 trace
    def trace_events(self, trace_id, limit=1000):
        if not isinstance(trace_id, str) or not trace_id or "\x00" in trace_id or len(trace_id) > 256:
            raise ValueError("trace_id không hợp lệ")
        return self.query(trace_id=trace_id, limit=limit, reverse=False)

    # ================================================================ CN6 quy tắc cảnh báo
    @staticmethod
    def _validate_rule(body, existing=None):
        rule = dict(existing or {})
        allowed = {"name", "source", "min_level", "threshold", "window_minutes", "enabled"}
        unknown = set(body) - allowed
        if unknown:
            raise ValueError("trường không hỗ trợ: %s" % ", ".join(sorted(unknown)))
        rule.update(body)
        name = rule.get("name")
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 80:
            raise ValueError("tên quy tắc phải có 1-80 ký tự")
        rule["name"] = name.strip()
        source = rule.get("source") or ""
        if not isinstance(source, str) or len(source) > 256 or "\x00" in source:
            raise ValueError("nguồn không hợp lệ")
        rule["source"] = source.strip()
        level = rule.get("min_level", "ERROR")
        if not isinstance(level, str) or level.upper() not in LEVEL_NUM:
            raise ValueError("mức tối thiểu phải thuộc %s" % LEVELS)
        rule["min_level"] = level.upper()
        for field, label, maximum in (("threshold", "ngưỡng", 1_000_000), ("window_minutes", "cửa sổ thời gian", 10_080)):
            value = rule.get(field)
            if not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= maximum:
                raise ValueError("%s phải là số nguyên trong khoảng 1-%d" % (label, maximum))
        enabled = rule.get("enabled", True)
        if not isinstance(enabled, bool):
            raise ValueError("enabled phải là true hoặc false")
        rule["enabled"] = enabled
        return rule

    def list_rules(self):
        it = self.cf_rules.iter()
        it.seek_to_first()
        rules = []
        while it.valid():
            rule = json.loads(it.value().decode("utf-8"))
            rule["id"] = it.key().decode("ascii")
            rules.append(rule)
            it.next()
        rules.sort(key=lambda rule: rule.get("created_ms", 0))
        return rules

    def get_rule(self, rule_id):
        raw = self.cf_rules.get(rule_id.encode("ascii")) if isinstance(rule_id, str) and rule_id.isalnum() else None
        if raw is None:
            return None
        rule = json.loads(raw.decode("utf-8"))
        rule["id"] = rule_id
        return rule

    def save_rule(self, body, rule_id=None):
        if not isinstance(body, dict):
            raise ValueError("body phải là object JSON")
        if rule_id is None:
            if len(self.list_rules()) >= MAX_RULES:
                raise ValueError("tối đa %d quy tắc" % MAX_RULES)
            rule = self._validate_rule(body)
            rule_id = secrets.token_hex(4)
            rule["created_ms"] = _now_ms()
            rule["last_fired_ms"] = 0
        else:
            existing = self.get_rule(rule_id)
            if existing is None:
                return None
            existing.pop("id", None)
            rule = self._validate_rule(body, existing)
        self.cf_rules.put(rule_id.encode("ascii"), _json(rule))
        rule["id"] = rule_id
        return rule

    def delete_rule(self, rule_id):
        if self.get_rule(rule_id) is None:
            return False
        self.cf_rules.delete(rule_id.encode("ascii"))
        return True

    def count_matching(self, start_ms, end_ms, min_level="DEBUG", source=None):
        """Đếm sự kiện (bỏ audit và cảnh báo) trong khoảng thời gian, mức >= min_level."""
        lo, hi = self._time_bounds(start_ms, end_ms)
        min_num = LEVEL_NUM[min_level]
        total = 0
        if source:
            prefix = source.encode("utf-8") + b"\x00"
            for event_id in self._ids_from_index(self.cf_source, prefix, lo, hi, False):
                raw = self.db.get(event_id)
                if raw is not None and LEVEL_NUM[json.loads(raw.decode("utf-8"))["level"]] >= min_num:
                    total += 1
            return total
        for lv in range(min_num, len(LEVELS)):
            for event_id in self._ids_from_index(self.cf_level, bytes([lv]), lo, hi, False):
                raw = self.db.get(event_id)
                if raw is None:
                    continue
                record = json.loads(raw.decode("utf-8"))
                if record["source"] == ALERT_SOURCE or is_internal_audit_event(record):
                    continue
                total += 1
        return total

    def evaluate_rules(self, now_ms=None):
        """Đánh giá các quy tắc đang bật; ghi sự kiện cảnh báo cho quy tắc vi phạm (không báo trùng)."""
        now_ms = _now_ms() if now_ms is None else now_ms
        fired = []
        for rule in self.list_rules():
            if not rule.get("enabled", True):
                continue
            window_ms = rule["window_minutes"] * 60_000
            count = self.count_matching(now_ms - window_ms + 1, now_ms, rule["min_level"], rule.get("source") or None)
            if count < rule["threshold"]:
                continue
            if rule.get("last_fired_ms") and now_ms - rule["last_fired_ms"] < window_ms:
                continue
            rule_id = rule.pop("id")
            rule["last_fired_ms"] = now_ms
            rule["last_count"] = count
            scope = rule["source"] or "mọi nguồn"
            msg = "Cảnh báo \"%s\": %d sự kiện mức %s trở lên từ %s trong %d phút (ngưỡng %d)" % (
                rule["name"], count, rule["min_level"], scope, rule["window_minutes"], rule["threshold"])
            fields = {"rule_id": rule_id, "rule": rule["name"], "count": count, "threshold": rule["threshold"],
                      "window_minutes": rule["window_minutes"], "rule_source": rule["source"],
                      "min_level": rule["min_level"]}
            event_ids = self._write_events([("WARN", ALERT_SOURCE, msg, fields, now_ms)],
                                           extra_puts=[(rule_id.encode("ascii"), _json(rule), self.h_rules)])
            fired.append({"rule_id": rule_id, "rule": rule["name"], "count": count, "event_id": event_ids[0].hex()})
        return fired

    def active_alerts(self, now_ms=None, lookback_minutes=60):
        now_ms = _now_ms() if now_ms is None else now_ms
        rows = self.query(start_ms=now_ms - lookback_minutes * 60_000, end_ms=now_ms, source=ALERT_SOURCE, limit=50)
        return rows

    # ================================================================ CN7 token nguồn gửi log
    @staticmethod
    def _token_digest(token):
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    def list_tokens(self):
        it = self.cf_tokens.iter()
        it.seek(b"t\x00")
        tokens = []
        while it.valid() and it.key().startswith(b"t\x00"):
            record = json.loads(it.value().decode("utf-8"))
            record["id"] = it.key()[2:].decode("ascii")
            record.pop("hash", None)
            tokens.append(record)
            it.next()
        tokens.sort(key=lambda row: row.get("created_ms", 0))
        return tokens

    def create_token(self, producer, created_by=None):
        if not isinstance(producer, str) or not producer.strip() or len(producer.strip()) > 128 or "\x00" in producer:
            raise ValueError("tên nguồn gửi phải có 1-128 ký tự")
        producer = producer.strip()
        active = [row for row in self.list_tokens() if not row.get("revoked")]
        if len(active) >= MAX_TOKENS:
            raise ValueError("tối đa %d token đang hoạt động" % MAX_TOKENS)
        token = "lst_" + secrets.token_urlsafe(32)
        token_id = secrets.token_hex(4)
        digest = self._token_digest(token)
        record = {"producer": producer, "hash": digest, "created_ms": _now_ms(), "created_by": created_by,
                  "last_used_ms": None, "events_received": 0, "revoked": False}
        wb = WriteBatch(raw_mode=True)
        wb.put(b"t\x00" + token_id.encode("ascii"), _json(record), self.h_tokens)
        wb.put(b"h\x00" + bytes.fromhex(digest), token_id.encode("ascii"), self.h_tokens)
        self.db.write(wb)
        return {"id": token_id, "producer": producer, "token": token}

    def revoke_token(self, token_id):
        if not isinstance(token_id, str) or not token_id.isalnum():
            return False
        key = b"t\x00" + token_id.encode("ascii")
        raw = self.cf_tokens.get(key)
        if raw is None:
            return False
        record = json.loads(raw.decode("utf-8"))
        record["revoked"] = True
        record["revoked_ms"] = _now_ms()
        wb = WriteBatch(raw_mode=True)
        wb.put(key, _json(record), self.h_tokens)
        wb.delete(b"h\x00" + bytes.fromhex(record["hash"]), self.h_tokens)
        self.db.write(wb)
        return True

    def resolve_token(self, token):
        """Trả về (token_id, producer) nếu token hợp lệ và chưa thu hồi, ngược lại None."""
        if not isinstance(token, str) or not token.startswith("lst_") or len(token) > 200:
            return None
        digest = self._token_digest(token)
        token_id = self.cf_tokens.get(b"h\x00" + bytes.fromhex(digest))
        if token_id is None:
            return None
        raw = self.cf_tokens.get(b"t\x00" + token_id)
        if raw is None:
            return None
        record = json.loads(raw.decode("utf-8"))
        if record.get("revoked") or not hmac.compare_digest(record.get("hash", ""), digest):
            return None
        return token_id.decode("ascii"), record["producer"]

    def record_token_use(self, token_id, events):
        key = b"t\x00" + token_id.encode("ascii")
        raw = self.cf_tokens.get(key)
        if raw is None:
            return
        record = json.loads(raw.decode("utf-8"))
        record["last_used_ms"] = _now_ms()
        record["events_received"] = int(record.get("events_received", 0)) + int(events)
        self.cf_tokens.put(key, _json(record))

    # ================================================================ CN8 sao lưu tự động + lưu giữ theo mức
    def maintenance_config(self):
        raw = self.cf_meta.get(META_MAINTENANCE)
        config = json.loads(json.dumps(DEFAULT_MAINTENANCE))
        if raw is not None:
            stored = json.loads(raw.decode("utf-8"))
            config.update({k: v for k, v in stored.items() if k != "retention_days"})
            config["retention_days"].update(stored.get("retention_days") or {})
        return config

    def save_maintenance_config(self, body):
        if not isinstance(body, dict):
            raise ValueError("body phải là object JSON")
        allowed = {"backup_enabled", "backup_interval_hours", "backup_keep", "retention_enabled", "retention_days"}
        # Hai mốc thời gian do máy chủ tự ghi: chấp nhận khi client gửi lại nguyên cấu hình vừa GET, nhưng bỏ qua.
        read_only = {"last_backup_ms", "last_retention_ms"}
        unknown = set(body) - allowed - read_only
        if unknown:
            raise ValueError("trường không hỗ trợ: %s" % ", ".join(sorted(unknown)))
        config = self.maintenance_config()
        for field in ("backup_enabled", "retention_enabled"):
            if field in body:
                if not isinstance(body[field], bool):
                    raise ValueError("%s phải là true hoặc false" % field)
                config[field] = body[field]
        for field, label, low, high in (("backup_interval_hours", "chu kỳ sao lưu (giờ)", 1, 720),
                                        ("backup_keep", "số bản sao lưu giữ lại", 1, 100)):
            if field in body:
                value = body[field]
                if not isinstance(value, int) or isinstance(value, bool) or not low <= value <= high:
                    raise ValueError("%s phải là số nguyên %d-%d" % (label, low, high))
                config[field] = value
        if "retention_days" in body:
            days = body["retention_days"]
            if not isinstance(days, dict) or set(days) - set(LEVELS):
                raise ValueError("retention_days phải là object theo mức %s" % LEVELS)
            for level, value in days.items():
                if not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= 3650:
                    raise ValueError("số ngày lưu giữ của %s phải là số nguyên 1-3650" % level)
                config["retention_days"][level] = value
        self.cf_meta.put(META_MAINTENANCE, _json(config))
        return config

    def mark_maintenance(self, **stamps):
        config = self.maintenance_config()
        config.update(stamps)
        self.cf_meta.put(META_MAINTENANCE, _json(config))

    def purge_level_older_than(self, level, cutoff_ms):
        """Xóa sự kiện đúng mức `level` cũ hơn cutoff qua chỉ mục idx_level; giữ bản ghi kiểm toán."""
        if level not in LEVEL_NUM:
            raise ValueError("level phải thuộc %s" % LEVELS)
        prefix = bytes([LEVEL_NUM[level]])
        cutoff = prefix + make_id(max(cutoff_ms, 0), 0)
        with self._lock:
            it = self.cf_level.iter()
            it.seek(prefix + MIN_ID)
            return self._delete_matching(
                it, lambda key: key.startswith(prefix) and key < cutoff,
                lambda event_id, record: not is_internal_audit_event(record),
                id_of=lambda key: key[1:])

    def purge_by_level_policy(self, retention_days, now_ms=None):
        now_ms = _now_ms() if now_ms is None else now_ms
        deleted = {}
        for level in LEVELS:
            days = retention_days.get(level)
            if days:
                deleted[level] = self.purge_level_older_than(level, now_ms - int(days) * 86_400_000)
        return deleted

    # ================================================================ CN9 bộ lọc đã lưu
    FILTER_FIELDS = {"trace_id": 256, "q": 500, "last_minutes": None, "level": None, "source": 256,
                     "limit": None, "hide_audit": None, "match": None, "open_incidents": None}

    @staticmethod
    def _pref_prefix(username):
        return username.encode("utf-8") + b"\x00"

    def list_filters(self, username):
        prefix = self._pref_prefix(username)
        out = []
        for key, value in self._scan(self.cf_prefs, prefix, _successor(prefix)):
            out.append({"name": key[len(prefix):].decode("utf-8"), "filter": json.loads(value.decode("utf-8"))})
        return out

    def save_filter(self, username, name, filters):
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 60 or "\x00" in name:
            raise ValueError("tên bộ lọc phải có 1-60 ký tự")
        name = name.strip()
        if not isinstance(filters, dict):
            raise ValueError("filter phải là object JSON")
        clean = {}
        for key, value in filters.items():
            if key not in self.FILTER_FIELDS:
                raise ValueError("trường lọc không hỗ trợ: %s" % key)
            if value in (None, ""):
                continue
            maximum = self.FILTER_FIELDS[key]
            if maximum and (not isinstance(value, str) or len(value) > maximum):
                raise ValueError("%s tối đa %d ký tự" % (key, maximum))
            if key == "level" and value not in LEVEL_NUM:
                raise ValueError("level phải thuộc %s" % LEVELS)
            clean[key] = value
        key = self._pref_prefix(username) + name.encode("utf-8")
        if self.cf_prefs.get(key) is not None:
            raise ValueError("tên bộ lọc đã tồn tại")
        if len(self.list_filters(username)) >= MAX_PREFS_PER_USER:
            raise ValueError("tối đa %d bộ lọc mỗi người dùng" % MAX_PREFS_PER_USER)
        self.cf_prefs.put(key, _json(clean))
        return {"name": name, "filter": clean}

    def delete_filter(self, username, name):
        if not isinstance(name, str):
            return False
        key = self._pref_prefix(username) + name.encode("utf-8")
        if self.cf_prefs.get(key) is None:
            return False
        self.cf_prefs.delete(key)
        return True

    # ================================================================ CN11 sự cố
    def incident(self, event_id):
        raw = self.cf_incidents.get(event_id)
        if raw is None:
            return None
        return json.loads(raw.decode("utf-8"))

    def incident_status(self, event_id):
        record = self.incident(event_id)
        return record["status"] if record else "new"

    def set_incident(self, event_id, status, note=None, actor=None):
        if len(event_id) != ID_LEN:
            raise ValueError("id không hợp lệ")
        if status not in INCIDENT_STATUSES:
            raise ValueError("trạng thái phải là new, in_progress hoặc resolved")
        if note is not None and (not isinstance(note, str) or len(note) > 1000):
            raise ValueError("ghi chú tối đa 1000 ký tự")
        with self._lock:
            raw = self.db.get(event_id)
            if raw is None:
                return None
            record = json.loads(raw.decode("utf-8"))
            if LEVEL_NUM[record["level"]] < LEVEL_NUM["ERROR"]:
                raise ValueError("chỉ đánh dấu sự cố cho sự kiện ERROR hoặc FATAL")
            current = self.incident(event_id) or {"status": "new", "history": []}
            if status != current["status"] and status not in INCIDENT_TRANSITIONS[current["status"]]:
                raise ValueError("không thể chuyển từ \"%s\" sang \"%s\"" % (
                    INCIDENT_LABELS[current["status"]], INCIDENT_LABELS[status]))
            if status == current["status"] and note is None:
                raise ValueError("trạng thái không đổi; hãy chọn trạng thái khác hoặc thêm ghi chú")
            now = _now_ms()
            history = list(current.get("history") or [])[-49:]
            history.append({"ts": now, "by": actor, "from": current["status"], "to": status, "note": note})
            updated = {"status": status, "note": note if note is not None else current.get("note"),
                       "updated_ms": now, "updated_by": actor, "history": history}
            self.cf_incidents.put(event_id, _json(updated))
            return updated

    def incident_summary(self, limit_scan=20_000):
        counts = dict.fromkeys(INCIDENT_STATUSES, 0)
        it = self.cf_incidents.iter()
        it.seek_to_first()
        scanned = 0
        while it.valid() and scanned < limit_scan:
            counts[json.loads(it.value().decode("utf-8"))["status"]] += 1
            scanned += 1
            it.next()
        return counts

    # ================================================================ CN12 tra cứu chỉ mục từ (kiểm chứng)
    def word_scan_ids(self, word):
        """Cách quét thủ công: mọi sự kiện có `word` trong tập từ của nội dung (dùng để đối chiếu)."""
        word = normalize_word(word)
        it = self.db.iter()
        it.seek_to_first()
        ids = []
        while it.valid():
            if word in tokenize(json.loads(it.value().decode("utf-8")).get("msg", "")):
                ids.append(it.key())
            it.next()
        return ids


def local_time_text(ts_ms, offset_hours=7):
    return (datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=ts_ms, hours=offset_hours)).strftime(
        "%Y-%m-%d %H:%M:%S")


__all__ = ["StoreExtensions", "ALERT_SOURCE", "INCIDENT_LABELS", "INCIDENT_STATUSES", "hour_key", "local_time_text"]
