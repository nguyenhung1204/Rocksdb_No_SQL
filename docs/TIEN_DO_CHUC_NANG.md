# TIẾN ĐỘ BỔ SUNG CHỨC NĂNG

Mốc ban đầu: **131/131** test đạt (commit `b3d65bd`). Sau khi bổ sung: **178/178** test đạt (131 cũ + 47 mới), chạy ngày 23/11/2026 cả trên Linux (Python 3.13, 23 giây) và trên máy Windows của nhóm bằng `chay_kiem_thu.bat` (.venv Python 3.14, 67,9 giây), khi đã dừng web app. Kiểm thử tay trên Chrome: **47/47 mục đạt**; kiểm thử lại trên máy Windows của nhóm: **20/20 mục đạt**; chi tiết ở [KIEM_THU_TAY.md](KIEM_THU_TAY.md).

| STT | Chức năng | Trạng thái | Số test mới | Kết quả toàn bộ test | Kiểm thử tay | Commit |
|---|---|---|---|---|---|---|
| 1 | CN1 – Quản trị RocksDB (flush, compact, thuộc tính CF và tầng) | ✅ Hoàn thành | 4 | 178/178 đạt | Đạt (4 mục: flush/compact, phân quyền 2 vai trò, CLI rocksdb-info) | ca02821, 8d0981f, c86ddaf |
| 2 | CN2 – Trình duyệt khóa (Key Browser) | ✅ Hoàn thành | 5 | 178/178 đạt | Đạt (4 mục: duyệt/phân trang/ẩn mật khẩu, hex sai, phân quyền 2 vai trò) | ca02821, 8d0981f |
| 3 | CN3 – Dashboard + bộ đếm theo giờ | ✅ Hoàn thành | 6 | 178/178 đạt | Đạt (5 mục: 3 vai trò, đổi khoảng 7 ngày, CLI stats-hourly --verify KHỚP) | ca02821, 8d0981f, c86ddaf, f9ea792 |
| 4 | CN4 – Trace dạng dòng thời gian | ✅ Hoàn thành | 2 | 178/178 đạt | Đạt (7 bước, bước lỗi tô đỏ, trace sai → 404) | ca02821, 8d0981f |
| 5 | CN5 – Theo dõi trực tiếp (live tail) | ✅ Hoàn thành | 2 | 178/178 đạt | Đạt (dòng ERROR mới hiện ngay, INFO bị lọc; after sai → 400) | ca02821, 8d0981f |
| 6 | CN6 – Quy tắc cảnh báo | ✅ Hoàn thành | 5 | 178/178 đạt | Đạt (ngưỡng sai báo lỗi, phát sinh 1 lần không trùng, banner, viewer chỉ xem; tác vụ nền tự báo 2 quy tắc mẫu) | ca02821, 8d0981f |
| 7 | CN7 – Quản lý token nguồn gửi log | ✅ Hoàn thành | 3 | 178/178 đạt | Đạt (gửi log 201, token chỉ hiện một lần, thu hồi → 401, operator 403) | ca02821, 8d0981f |
| 8 | CN8 – Sao lưu tự động + lưu giữ theo mức | ✅ Hoàn thành | 5 | 178/178 đạt | Đạt (còn đúng 2 bản sao lưu; chỉ xóa DEBUG cũ, ERROR cũ còn; kiểm toán không giảm) | ca02821, 8d0981f |
| 9 | CN9 – Lưu bộ lọc | ✅ Hoàn thành | 3 | 178/178 đạt | Đạt (lưu, trùng tên báo lỗi, mỗi người chỉ thấy bộ lọc của mình, chọn là áp dụng) | ca02821, 8d0981f |
| 10 | CN10 – Xuất CSV theo bộ lọc | ✅ Hoàn thành | 1 | 178/178 đạt | Đạt (BOM UTF-8, 7 dòng, ngoặc kép đúng chuẩn, chống CSV injection) | 8d0981f |
| 11 | CN11 – Đánh dấu sự cố | ✅ Hoàn thành | 3 | 178/178 đạt | Đạt (Mới → Đang xử lý → Đã xử lý, về Mới bị từ chối, viewer chỉ xem) | ca02821, 8d0981f |
| 12 | CN12 – Tìm kiếm toàn văn bằng chỉ mục từ | ✅ Hoàn thành | 6 | 178/178 đạt | Đạt (cùng 265 kết quả với quét chuỗi con, 4,75 ms so với 176,64 ms; 'toan' → 'toán') | ca02821, 8d0981f, c86ddaf |
| – | Sửa 2 lỗi lõi có sẵn + 1 lỗi Windows (test lỗi Windows tính ở CN3) | ✅ Hoàn thành | 2 | 178/178 đạt | Gián tiếp qua A5–A7, CN8 | ca02821, f9ea792 |

Tổng số test mới: 47 (30 test đơn vị lõi, 15 test tích hợp web, 2 test benchmark).

## Lỗi có sẵn được sửa

1. **Sự kiện đến trễ bị cấp trùng ID trong cùng một lô ghi.** Khi một lô có hai sự kiện cùng mili giây nhưng thời điểm sớm hơn sự kiện mới nhất, hàm cấp ID chỉ dò ID đã có trong CSDL mà không xét các ID vừa cấp trong lô chưa ghi xuống, nên sự kiện sau ghi đè sự kiện trước và bộ đếm lệch. Đã sửa bằng cách dò thêm tập ID đang chờ ghi. Test: `test_late_events_in_one_batch_never_share_an_id`.
2. **Bộ đếm theo mức tăng sai khi dọn dữ liệu có lẫn bản ghi kiểm toán.** Đường dọn giữ lại kiểm toán cộng ngược dấu nên số theo mức tăng trong khi tổng giảm. Đã sửa và gom về một hàm xóa chung `_delete_matching`, dùng lại cho dọn theo mức (CN8). Test: `test_audit_preserving_purge_keeps_level_counters_exact`.

3. **Bộ đếm theo giờ lỗi trên Windows với thời điểm năm 9999** (lỗi phát sinh trong lần bổ sung này, chỉ lộ ra khi chạy `chay_kiem_thu.bat` trên Windows: 176/177 đạt). `datetime.fromtimestamp` trên Windows báo `OSError` với thời điểm rất lớn; đã đổi sang `epoch + timedelta`. Test: `test_hour_bucket_handles_whole_timestamp_range`. Chạy lại trên Windows: 178/178 đạt.

## Kết quả đo tìm theo từ (CN12)

Chạy `python bench.py --n 200000 --repeat 100 --write-repeat 3` (chi tiết trong [ket_qua_bench_cn12.txt](ket_qua_bench_cn12.txt)), trung vị p50 trên 205.000 sự kiện, giới hạn 100 dòng:

| Từ khóa | Qua chỉ mục `idx_word` | Quét chuỗi con | Số dòng |
|---|---|---|---|
| `timeout` (phổ biến) | 1,112 ms | 49,342 ms | 100 |
| `549262` (hiếm) | 0,015 ms | 472,652 ms | 1 |
| không có trong dữ liệu | 0,004 ms | 475,866 ms | 0 |

Đánh đổi: mỗi sự kiện ghi thêm khóa chỉ mục từ nên tốc độ ghi theo lô của LogStore còn khoảng 40.000 sự kiện/giây và dung lượng sau dồn dữ liệu (35,4 MB) tương đương SQLite (35,9 MB) trên cùng tải. Các số liệu ở Chương 4 của báo cáo được đo trước khi có chỉ mục từ, nên cần ghi rõ điều kiện này nếu dùng số mới.

## Ghi chú

- Commit được chia theo tầng (lõi lưu trữ, web, CLI/benchmark/demo, tài liệu) thay vì mỗi chức năng một commit, vì 12 chức năng dùng chung các tệp `store.py`, `store_ext.py`, `features.py` và `index.html`; cột Commit ghi các commit chứa mã của từng chức năng.
- Phải dừng web app trước khi chạy bộ test: `tests/integration` import `app.py`, mà `app.py` mở CSDL mặc định nên bị khóa `LOCK` nếu app đang chạy (hành vi có sẵn).
- Tài khoản `an.le` là operator; viewer của dữ liệu demo là `minh.tran` và `thao.pham`.
- Đã kiểm thử tay trên cả Linux (47 mục) và máy Windows của nhóm (20 mục, gồm mở CSDL cũ bằng code mới, `chay_demo.bat`, `gui_log_demo.bat`). `ldb_demo.bat` cần cài `rocksdb-tools` trong WSL trước buổi demo.
