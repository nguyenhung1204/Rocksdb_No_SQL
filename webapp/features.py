"""Trang và API của các chức năng mở rộng (CN1–CN12)."""

import csv
import io
import time

from flask import Blueprint, Response, current_app, g, jsonify, render_template, request

from logstore import LEVELS
from logstore.store import EXTRA_CFS, MAX_KEY_FIELD_LENGTH, MAX_TS_MS
from logstore.store_ext import INCIDENT_LABELS, local_time_text
from logstore.text import single_word
from .auth import current_user, login_required, roles_required

features_bp = Blueprint("features", __name__)
CF_NAMES = ("default",) + EXTRA_CFS
MAX_CSV_ROWS = 100_000


def _store():
    return current_app.extensions["logstore"]


def _json_object():
    value = request.get_json(silent=True)
    if not isinstance(value, dict):
        raise ValueError("body phải là object JSON")
    return value


def _int_arg(name, default=None):
    value = request.args.get(name)
    if value in (None, ""):
        return default
    try:
        return int(value)
    except ValueError:
        raise ValueError("tham số %s phải là số nguyên" % name)


def _hex_arg(name):
    value = request.args.get(name)
    if value in (None, ""):
        return None
    try:
        return bytes.fromhex(value)
    except ValueError:
        raise ValueError("%s phải là chuỗi hex hợp lệ" % name)


def _event_id(value):
    try:
        key = bytes.fromhex(value)
    except (TypeError, ValueError):
        raise ValueError("id không hợp lệ")
    if len(key) != 12:
        raise ValueError("id không hợp lệ")
    return key


def event_filters():
    """Đọc bộ lọc dùng chung cho /api/events, /api/events/tail và /api/export.csv."""
    args = request.args
    last_minutes = _int_arg("last_minutes")
    start, end = _int_arg("start"), _int_arg("end")
    if last_minutes is not None:
        if last_minutes <= 0 or last_minutes > 24 * 3650 * 60:
            raise ValueError("last_minutes phải lớn hơn 0 và không quá 10 năm")
        end = int(time.time() * 1000)
        start = end - last_minutes * 60_000
    if any(value is not None and not 0 <= value <= MAX_TS_MS for value in (start, end)):
        raise ValueError("start và end phải trong khoảng 0-%d" % MAX_TS_MS)
    if start is not None and end is not None and end < start:
        raise ValueError("end phải lớn hơn hoặc bằng start")
    level = (args.get("level") or "").upper() or None
    if level and level not in LEVELS:
        raise ValueError("level phải thuộc %s" % LEVELS)
    source, trace_id, contains = (args.get(key) or None for key in ("source", "trace_id", "q"))
    if any(value and len(value) > MAX_KEY_FIELD_LENGTH for value in (source, trace_id)):
        raise ValueError("source và trace_id tối đa %d ký tự" % MAX_KEY_FIELD_LENGTH)
    if contains and len(contains) > 500:
        raise ValueError("q tối đa 500 ký tự")
    match = args.get("match") or "substring"
    if match not in ("substring", "word"):
        raise ValueError("match phải là substring hoặc word")
    word = None
    if contains and match == "word":
        word = single_word(contains)
        if word is not None:
            contains = None
    return {
        "start_ms": start, "end_ms": end, "level": level, "source": source, "trace_id": trace_id,
        "contains": contains, "word": word,
        "exclude_audit": args.get("hide_audit") in {"1", "true"},
        "open_incidents": args.get("open_incidents") in {"1", "true"},
    }


def annotate_incidents(store, events):
    for event in events:
        if event.get("level") in ("ERROR", "FATAL"):
            record = store.incident(bytes.fromhex(event["id"]))
            status = record["status"] if record else "new"
            event["incident"] = {"status": status, "label": INCIDENT_LABELS[status],
                                 "note": (record or {}).get("note")}
    return events


# ===================================================================== CN1 quản trị RocksDB
@features_bp.get("/admin/rocksdb")
@roles_required("admin")
def rocksdb_page():
    return render_template("admin_rocksdb.html", user=current_user(), cf_names=CF_NAMES)


@features_bp.get("/api/admin/rocksdb")
@roles_required("admin")
def rocksdb_info():
    return jsonify(_store().rocksdb_info())


def _maintenance_target():
    body = request.get_json(silent=True) or {}
    if not isinstance(body, dict):
        raise ValueError("body phải là object JSON")
    name = body.get("cf") or None
    if name is not None and name not in CF_NAMES:
        raise ValueError("column family không tồn tại")
    return name


def _level_snapshot(info, name):
    rows = info["column_families"]
    names = [name] if name else list(rows)
    return {cf: {"files_per_level": rows[cf]["files_per_level"], "memtable_bytes": rows[cf]["memtable_bytes"],
                 "sst_size_bytes": rows[cf]["sst_size_bytes"]} for cf in names}


@features_bp.post("/api/admin/rocksdb/flush")
@roles_required("admin")
def rocksdb_flush():
    name = _maintenance_target()
    store = _store()
    before = _level_snapshot(store.rocksdb_info(), name)
    done = store.flush_cf(name)
    after = _level_snapshot(store.rocksdb_info(), name)
    g.audit_target = name or "all"
    return jsonify({"action": "flush", "column_families": done, "before": before, "after": after})


@features_bp.post("/api/admin/rocksdb/compact")
@roles_required("admin")
def rocksdb_compact():
    name = _maintenance_target()
    store = _store()
    before = _level_snapshot(store.rocksdb_info(), name)
    started = time.perf_counter()
    done = store.compact_cf(name)
    took = round((time.perf_counter() - started) * 1000, 1)
    after = _level_snapshot(store.rocksdb_info(), name)
    g.audit_target = name or "all"
    return jsonify({"action": "compact", "column_families": done, "took_ms": took, "before": before, "after": after})


# ===================================================================== CN2 trình duyệt khóa
@features_bp.get("/admin/keys")
@roles_required("admin")
def keys_page():
    return render_template("admin_keys.html", user=current_user(), cf_names=CF_NAMES)


@features_bp.get("/api/admin/keys")
@roles_required("admin")
def keys_browse():
    name = request.args.get("cf", "default")
    if name not in CF_NAMES:
        raise ValueError("column family không tồn tại")
    prefix_text = request.args.get("prefix")
    prefix_hex = _hex_arg("prefix_hex")
    if prefix_text and prefix_hex is not None:
        raise ValueError("chỉ dùng prefix hoặc prefix_hex")
    if prefix_text and len(prefix_text) > 256:
        raise ValueError("prefix tối đa 256 ký tự")
    prefix = prefix_hex if prefix_hex is not None else (prefix_text or "").encode("utf-8")
    after, before = _hex_arg("after"), _hex_arg("before")
    limit = _int_arg("limit", 50)
    return jsonify(_store().browse_keys(name, prefix, after=after, before=before, limit=limit))


# ===================================================================== CN3 dashboard
@features_bp.get("/dashboard")
@login_required
def dashboard_page():
    return render_template("dashboard.html", user=current_user(), levels=LEVELS)


@features_bp.get("/api/dashboard")
@login_required
def dashboard_data():
    hours = _int_arg("hours", 24)
    if hours not in (6, 24, 72, 168):
        raise ValueError("hours phải là 6, 24, 72 hoặc 168")
    store = _store()
    result = store.dashboard(hours)
    result["incidents"] = store.incident_summary()
    return jsonify(result)


# ===================================================================== CN4 trace dạng dòng thời gian
@features_bp.get("/trace/<path:trace_id>")
@login_required
def trace_page(trace_id):
    store = _store()
    try:
        events = store.trace_events(trace_id)
    except ValueError:
        events = []
    steps = []
    for index, event in enumerate(events):
        gap = event["ts"] - events[index - 1]["ts"] if index else 0
        steps.append({**event, "gap_ms": gap, "offset_ms": event["ts"] - events[0]["ts"],
                      "time_text": local_time_text(event["ts"])})
    total_ms = events[-1]["ts"] - events[0]["ts"] if events else 0
    status = 200 if events else 404
    return render_template("trace.html", user=current_user(), trace_id=trace_id, steps=steps,
                           total_ms=total_ms, sources=sorted({e["source"] for e in events}),
                           errors=sum(1 for e in events if e["level"] in ("ERROR", "FATAL"))), status


# ===================================================================== CN5 live tail
@features_bp.get("/api/events/tail")
@login_required
def events_tail():
    filters = event_filters()
    store = _store()
    after_text = request.args.get("after")
    limit = _int_arg("limit", 200)
    if not 1 <= limit <= 500:
        raise ValueError("limit phải trong khoảng 1-500")
    if not after_text:
        latest = store.query(limit=1)
        return jsonify({"events": [], "last": latest[0]["id"] if latest else "00" * 12})
    after = _event_id(after_text)
    filters.pop("start_ms"), filters.pop("end_ms")
    rows = store.query(after_id=after, reverse=False, limit=limit, **filters)
    annotate_incidents(store, rows)
    return jsonify({"events": rows, "last": rows[-1]["id"] if rows else after_text.lower()})


# ===================================================================== CN6 quy tắc cảnh báo
@features_bp.get("/alerts")
@login_required
def alerts_page():
    return render_template("alerts.html", user=current_user(), levels=LEVELS)


@features_bp.get("/api/alerts/rules")
@login_required
def rules_list():
    return jsonify({"rules": _store().list_rules()})


@features_bp.post("/api/alerts/rules")
@roles_required("admin")
def rules_create():
    rule = _store().save_rule(_json_object())
    g.audit_target = rule["id"]
    return jsonify(rule), 201


@features_bp.put("/api/alerts/rules/<rule_id>")
@roles_required("admin")
def rules_update(rule_id):
    rule = _store().save_rule(_json_object(), rule_id)
    if rule is None:
        return jsonify({"error": "không tìm thấy quy tắc"}), 404
    return jsonify(rule)


@features_bp.delete("/api/alerts/rules/<rule_id>")
@roles_required("admin")
def rules_delete(rule_id):
    if not _store().delete_rule(rule_id):
        return jsonify({"error": "không tìm thấy quy tắc"}), 404
    return jsonify({"deleted": rule_id})


@features_bp.post("/api/alerts/check")
@roles_required("admin")
def alerts_check():
    fired = _store().evaluate_rules()
    return jsonify({"fired": fired, "checked_at": int(time.time() * 1000)})


@features_bp.get("/api/alerts/active")
@login_required
def alerts_active():
    minutes = _int_arg("minutes", 60)
    if not 1 <= minutes <= 10_080:
        raise ValueError("minutes phải trong khoảng 1-10080")
    return jsonify({"alerts": _store().active_alerts(lookback_minutes=minutes)})


# ===================================================================== CN7 token nguồn gửi log
@features_bp.get("/admin/tokens")
@roles_required("admin")
def tokens_page():
    return render_template("admin_tokens.html", user=current_user())


@features_bp.get("/api/admin/tokens")
@roles_required("admin")
def tokens_list():
    return jsonify({"tokens": _store().list_tokens()})


@features_bp.post("/api/admin/tokens")
@roles_required("admin")
def tokens_create():
    body = _json_object()
    created = _store().create_token(body.get("producer"), created_by=current_user()["username"])
    g.audit_target = "%s (%s)" % (created["producer"], created["id"])
    return jsonify(created), 201


@features_bp.delete("/api/admin/tokens/<token_id>")
@roles_required("admin")
def tokens_revoke(token_id):
    if not _store().revoke_token(token_id):
        return jsonify({"error": "không tìm thấy token"}), 404
    return jsonify({"revoked": token_id})


# ===================================================================== CN8 cấu hình bảo trì
@features_bp.get("/admin/config")
@roles_required("admin")
def config_page():
    return render_template("admin_config.html", user=current_user(), levels=LEVELS)


@features_bp.get("/api/admin/maintenance")
@roles_required("admin")
def maintenance_get():
    return jsonify(_store().maintenance_config())


@features_bp.put("/api/admin/maintenance")
@roles_required("admin")
def maintenance_update():
    return jsonify(_store().save_maintenance_config(_json_object()))


@features_bp.post("/api/admin/maintenance/run")
@roles_required("admin")
def maintenance_run():
    from .maintenance import create_checkpoint
    body = _json_object()
    action = body.get("action")
    store = _store()
    if action == "backup":
        config = store.maintenance_config()
        name, removed = create_checkpoint(current_app, store, keep=config["backup_keep"])
        store.mark_maintenance(last_backup_ms=int(time.time() * 1000))
        g.audit_target = "backup:" + name
        return jsonify({"action": "backup", "name": name, "pruned": removed})
    if action == "retention":
        config = store.maintenance_config()
        deleted = store.purge_by_level_policy(config["retention_days"])
        store.mark_maintenance(last_retention_ms=int(time.time() * 1000))
        g.audit_target = "retention"
        return jsonify({"action": "retention", "deleted": deleted, "total_deleted": sum(deleted.values())})
    raise ValueError("action phải là backup hoặc retention")


# ===================================================================== CN9 bộ lọc đã lưu
@features_bp.get("/api/filters")
@login_required
def filters_list():
    return jsonify({"filters": _store().list_filters(current_user()["username"])})


@features_bp.post("/api/filters")
@login_required
def filters_create():
    body = _json_object()
    saved = _store().save_filter(current_user()["username"], body.get("name"), body.get("filter"))
    g.audit_target = saved["name"]
    return jsonify(saved), 201


@features_bp.delete("/api/filters/<path:name>")
@login_required
def filters_delete(name):
    if not _store().delete_filter(current_user()["username"], name):
        return jsonify({"error": "không tìm thấy bộ lọc"}), 404
    return jsonify({"deleted": name})


# ===================================================================== CN10 xuất CSV
def _csv_safe(value):
    text = "" if value is None else str(value)
    if text[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


@features_bp.get("/api/export.csv")
@login_required
def export_csv():
    filters = event_filters()
    limit = _int_arg("limit", MAX_CSV_ROWS)
    if not 1 <= limit <= MAX_CSV_ROWS:
        raise ValueError("limit phải trong khoảng 1-%d" % MAX_CSV_ROWS)
    rows = _store().query(limit=limit, **filters)
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(["Thời điểm (giờ Việt Nam)", "Mức", "Nguồn", "Trace ID", "Nội dung", "ID"])
    for event in rows:
        writer.writerow([local_time_text(event["ts"]), event["level"], _csv_safe(event["source"]),
                         _csv_safe((event.get("fields") or {}).get("trace_id", "")), _csv_safe(event["msg"]),
                         event["id"]])
    data = "﻿" + buffer.getvalue()
    return Response(data.encode("utf-8"), content_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": "attachment; filename=logstore-su-kien.csv",
                             "X-Row-Count": str(len(rows))})


# ===================================================================== CN11 sự cố
@features_bp.put("/api/incidents/<event_id>")
@roles_required("admin", "operator")
def incidents_update(event_id):
    body = _json_object()
    unknown = set(body) - {"status", "note"}
    if unknown:
        raise ValueError("trường không hỗ trợ: %s" % ", ".join(sorted(unknown)))
    note = body.get("note")
    if isinstance(note, str):
        note = note.strip() or None
    updated = _store().set_incident(_event_id(event_id), body.get("status"), note, current_user()["username"])
    if updated is None:
        return jsonify({"error": "không tìm thấy sự kiện"}), 404
    return jsonify({"id": event_id, **updated, "label": INCIDENT_LABELS[updated["status"]]})


@features_bp.get("/api/incidents/<event_id>")
@login_required
def incidents_get(event_id):
    record = _store().incident(_event_id(event_id))
    status = record["status"] if record else "new"
    return jsonify({"id": event_id, "status": status, "label": INCIDENT_LABELS[status],
                    "note": (record or {}).get("note"), "history": (record or {}).get("history", [])})
