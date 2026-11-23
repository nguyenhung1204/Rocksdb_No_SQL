# QUY TẮC CHUNG KHI BỔ SUNG CHỨC NĂNG LOGSTORE

Tệp này là quy tắc chung cho mọi phiên làm việc. Mỗi phiên phải đọc tệp này trước khi sửa mã.

## 1. Bối cảnh dự án

Bạn đang làm việc trên repository `Rocksdb_No_SQL` (nhánh `main`), đồ án môn Dữ liệu NoSQL, đề tài: **Tìm hiểu RocksDB và xây dựng kho nhật ký sự kiện cục bộ (LogStore)**. Giảng viên nhận xét **web còn ít chức năng**. Nhiệm vụ của bạn là bổ sung 12 chức năng dưới đây, mỗi chức năng phải có kiểm thử tự động và được kiểm thử tay trên trình duyệt trước khi được ghi nhận là hoàn thành.

Hiện trạng của mã nguồn (đọc kỹ trước khi sửa):

- `logstore/store.py`: lớp `LogStore`, toàn bộ thao tác với RocksDB qua thư viện `rocksdict`. Có 7 column family: `default` (bản ghi chính), `idx_level`, `idx_source`, `idx_trace`, `meta`, `users`, `idx_ingest`.
  - Mã sự kiện 12 byte `struct.Struct(">QI")`: 8 byte thời điểm (ms) + 4 byte số thứ tự.
  - Mọi lần ghi dùng một `WriteBatch`, gồm dữ liệu, chỉ mục và bộ đếm, để bảo đảm tính nguyên tử.
- `webapp/`: ứng dụng Flask chạy trên Waitress.
  - Gồm các tệp `api.py` (REST API), `auth.py` (đăng nhập, 3 vai trò viewer/operator/admin, CSRF), `login_throttle.py` và `maintenance.py`.
  - Nhật ký kiểm toán là các bản ghi đánh dấu riêng trong luồng sự kiện.
- `templates/`: `base.html`, `index.html` (trang Sự kiện), `users.html`, `audit.html`, `login.html`, `setup.html`.
- `cli.py` (14 lệnh), `bench.py`, `tao_du_lieu_demo.py`, các tệp `chay_demo.bat`, `chay_kiem_thu.bat`, `gui_log_demo.bat`, `ldb_demo.bat`.
- `tests/unit` và `tests/integration`: hiện có **131 bài kiểm thử, tất cả đều đạt**. Chạy bằng lệnh:
  `python -m unittest discover -s tests -v`
- Môi trường chính: Windows, Python 3.14, rocksdict 0.3.29 (RocksDB 9.8.4). Mã nguồn cũng phải chạy được trên Python 3.12.
- Giao diện và mọi thông báo lỗi đều viết **tiếng Việt có dấu**.

## 2. Quy tắc bắt buộc

1. **Không làm hỏng chức năng cũ.** Sau mỗi chức năng, chạy lại toàn bộ bộ kiểm thử. Nếu có bài nào thất bại thì sửa cho đạt hết rồi mới làm tiếp. Không được xóa hay nới lỏng bài kiểm thử cũ chỉ để cho qua.
2. **Giữ đúng kiến trúc:**
   - Chỉ `LogStore` được gọi tới RocksDB. Web và CLI phải đi qua `LogStore`.
   - Dữ liệu, chỉ mục và bộ đếm mới phải ghi trong **cùng một WriteBatch** với sự kiện.
   - Column family mới phải được khai báo cùng chỗ với các CF hiện có và được tạo tự động khi mở CSDL cũ (`create_missing_column_families`).
3. **Bảo mật và phân quyền:**
   - Mọi API thay đổi dữ liệu phải kiểm tra vai trò và CSRF như các API hiện có.
   - Thao tác quản trị (flush, compact, token, quy tắc cảnh báo, lịch sao lưu) **chỉ admin** được dùng.
   - Mọi thao tác thay đổi dữ liệu đều phải ghi vào nhật ký kiểm toán.
4. **Thư viện:** không thêm thư viện Python mới nếu không thật cần. Biểu đồ vẽ bằng SVG hoặc canvas thuần, không dùng CDN, vì ứng dụng phải chạy được khi không có mạng.
5. **Tương thích rocksdict:** trước khi dùng một hàm của rocksdict (ví dụ `property_value`, `property_int_value`, `live_files_metadata`, `flush`, `compact_range`), hãy kiểm tra hàm đó có trong bản 0.3.29 đã cài hay không. Nếu không có thì chọn cách thay thế và ghi chú lại.
6. **Commit:** mỗi chức năng là một commit riêng, message tiếng Việt, ví dụ: `Thêm trang quản trị RocksDB (flush, compact, thuộc tính CF)`.
7. **Không commit:** `.env.demo`, mật khẩu, token, thư mục `data/`, `.venv/`, `kiem_thu_ket_qua.txt`.

## 3. Định nghĩa "HOÀN THÀNH" (Definition of Done)

Một chức năng **chỉ được ghi là ✅ Hoàn thành** khi đạt đủ cả 6 điều kiện:

1. Mã nguồn đã viết xong: lõi trong `LogStore` (nếu cần), API, giao diện và lệnh CLI (nếu phù hợp).
2. Có **kiểm thử đơn vị** cho phần lõi, gồm cả trường hợp đúng, trường hợp sai và trường hợp biên.
3. Có **kiểm thử tích hợp** cho API: đúng quyền thì thành công; sai quyền thì trả 403; thiếu CSRF thì bị từ chối; dữ liệu sai thì trả 400 với thông báo tiếng Việt; có ghi kiểm toán.
4. **Toàn bộ** bộ kiểm thử (cũ + mới) chạy đạt 100%.
5. **Kiểm thử tay trên trình duyệt** theo kịch bản ở mục 5, trên CSDL demo tạo bằng `tao_du_lieu_demo.py`, ghi rõ kết quả thực tế quan sát được.
6. Đã cập nhật bảng tiến độ trong `docs/TIEN_DO_CHUC_NANG.md` với các cột: STT, Chức năng, Trạng thái, Số test mới, Kết quả chạy toàn bộ test (ví dụ "158/158 đạt"), Kiểm thử tay (đạt/không và ghi chú), Commit.

Trạng thái chỉ được dùng một trong ba giá trị: `⏳ Đang làm`, `⚠️ Làm xong nhưng chưa kiểm thử đạt`, `✅ Hoàn thành`. **Tuyệt đối không ghi ✅ khi chưa chạy test hoặc test còn lỗi.** Nếu một chức năng không làm được hết, ghi `⚠️` kèm lý do cụ thể.

## 4. Kiểm thử tay trên trình duyệt (bắt buộc, làm sau cùng)

Chuẩn bị:
1. Tạo CSDL demo mới bằng `tao_du_lieu_demo.py --reset`.
2. Chạy ứng dụng bằng `chay_demo.bat` (hoặc `python app.py`).
3. Kiểm thử lần lượt bằng ba tài khoản: admin, operator (`lan.nguyen`) và viewer (`an.le`).

**A. Chức năng cũ (kiểm thử hồi quy, không được hỏng):**
1. Khởi tạo admin trên CSDL trống. Đăng nhập đúng và sai; sai quá 5 lần thì bị tạm khóa.
2. Tra cứu theo thời gian, mức, nguồn, trace và từ khóa; phân trang không trùng dòng.
3. Xem chi tiết, sửa và xóa sự kiện; bản ghi kiểm toán không sửa và không xóa được.
4. Ghi sự kiện mới.
5. Sao lưu, rồi khôi phục: tổng số sự kiện quay về đúng lúc sao lưu.
6. Xuất JSONL và nhập JSONL; tệp lỗi một dòng thì cả tệp bị từ chối.
7. Sinh 5.000 sự kiện; dọn dữ liệu cũ.
8. Quản lý người dùng: tạo, đổi vai trò, khóa, đặt lại mật khẩu, xóa. Không tự khóa và không tự hạ quyền được tài khoản đang dùng.
9. Trang kiểm toán hiển thị đủ các thao tác vừa làm.
10. Chạy `gui_log_demo.bat`: lần gửi lại báo trùng, không ghi thêm.
11. Các lệnh CLI chính: `query`, `count`, `backup`, `export`, `import`.
12. Hai địa chỉ kiểm tra sức khỏe trả về 200.

**B. Chức năng mới (CN1 → CN12):**
- Thực hiện từng kịch bản tương ứng ở mục 4.
- Với mỗi chức năng, thử với cả 3 vai trò để xác nhận phân quyền.
- Chụp ảnh màn hình mỗi chức năng, lưu vào `docs/anh_chuc_nang/` với tên có số thứ tự (ví dụ `cn01_quan_tri_rocksdb.png`), để đưa vào báo cáo.

Ghi kết quả kiểm thử tay vào `docs/KIEM_THU_TAY.md` theo bảng: STT, Chức năng, Vai trò, Các bước, Kết quả mong đợi, Kết quả thực tế, Đạt/Không đạt.

## Ghi chú API rocksdict

Đã kiểm tra trên rocksdict 0.3.29 (RocksDB 9.8.4), có đủ các hàm cần dùng:

| Hàm | Có | Cách dùng trong LogStore |
|---|---|---|
| `property_int_value(name)` | Có, trên `Rdict` và từng CF | `rocksdb.estimate-num-keys`, `rocksdb.total-sst-files-size`, `rocksdb.cur-size-all-mem-tables`, `rocksdb.num-files-at-level0..6` |
| `property_value(name)` | Có | `rocksdb.levelstats` (chuỗi bảng) |
| `live_files()` | Có (không phải `live_files_metadata`) | đếm tệp SST đang sống trên trang Quản trị RocksDB |
| `flush()` | Có, trên `Rdict` và từng CF | Flush memtable theo CF |
| `compact_range(None, None)` | Có, trên `Rdict` và từng CF | Compact toàn bộ khoảng khóa |
| `latest_sequence_number()` | Có | hiển thị sequence number |

Lưu ý tài khoản demo: `an.le` là **operator** (không phải viewer). Viewer trong dữ liệu demo là `minh.tran` và `thao.pham`.
