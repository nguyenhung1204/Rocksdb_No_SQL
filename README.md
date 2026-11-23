# LogStore RocksDB

Đồ án NoSQL, đề tài 21: xây dựng bộ lưu trữ cục bộ cho nhật ký và sự kiện bằng RocksDB, kèm ứng dụng minh họa.

LogStore lưu sự kiện trong RocksDB, tự duy trì các index theo mức độ, nguồn và `trace_id`. Ứng dụng web chạy cục bộ, có tài khoản và phân quyền; hỗ trợ thêm, tìm, sửa, xóa, nhập/xuất JSONL, retention và backup/restore bằng checkpoint.

## Chạy nhanh trên Windows

Đã kiểm tra với **Python 3.12 64-bit**. Cần Internet để tải mã nguồn và cài thư viện lần đầu; sau đó demo chạy cục bộ. Không cần cài một RocksDB server riêng: thư viện `rocksdict` cung cấp engine RocksDB nhúng, lưu dữ liệu trong thư mục trên máy.

### Chạy demo một chạm

Trong thư mục dự án có sẵn các tệp `.bat` cho buổi demo:

| Tệp | Việc làm |
|---|---|
| `chay_demo.bat` | Tự tạo `.venv` và cài thư viện ở lần đầu, rồi hỏi: **[1]** chạy với dữ liệu hiện có hoặc **[2]** tạo lại CSDL demo mới (admin, 4 tài khoản mẫu, 32 sự kiện theo 5 trace, 50.000 sự kiện tự sinh tính đến hiện tại và một bản sao lưu ban đầu). Mở http://127.0.0.1:5000 sau khi cửa sổ báo đang chạy. |
| `gui_log_demo.bat` | Mô phỏng ứng dụng khác gửi 4 sự kiện qua `/api/ingest`, rồi gửi lại lần hai để thấy cơ chế chống ghi trùng. Tra Trace ID `ORDER-2026-1042` trên web. |
| `ldb_demo.bat` | Chạy `ldb` và `sst_dump` (công cụ chính thức của RocksDB) qua WSL trên bản sao lưu mới nhất: liệt kê column family, xem bộ đếm, quét chỉ mục trace, đọc bản ghi theo mã sự kiện, xem thuộc tính tệp SST. Cần WSL Ubuntu 24.04 và `sudo apt install rocksdb-tools`. |

Nên chọn **[2]** ngay trước buổi demo để các ô "60 phút qua" và bộ lọc "1 giờ gần nhất" có dữ liệu. Mật khẩu tài khoản demo không nằm trong mã nguồn: script hỏi khi tạo, hoặc đọc `LOGSTORE_DEMO_ADMIN_PASSWORD`, `LOGSTORE_DEMO_USER_PASSWORD` từ tệp `.env.demo` cục bộ (đã bị `.gitignore` bỏ qua; `chay_demo.bat` tự tạo tệp này kèm một token ingest ngẫu nhiên ở lần đầu).

Các bước dưới đây là cách cài và chạy thủ công.

### 1. Lấy mã nguồn

Nếu đã có Git, mở PowerShell trong thư mục muốn lưu dự án:

```powershell
git clone https://github.com/nguyenhung1204/Rocksdb_No_SQL.git
cd Rocksdb_No_SQL
```

Nếu chưa có Git, mở [repository trên GitHub](https://github.com/nguyenhung1204/Rocksdb_No_SQL), chọn **Code → Download ZIP**, giải nén rồi mở PowerShell tại thư mục có `app.py` và `requirements.txt` (thường là `Rocksdb_No_SQL-main`).

### 2. Tạo môi trường và cài thư viện

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Nếu máy không có lệnh `py` nhưng đã cài Python 3.12 64-bit, dùng `python --version` để kiểm tra rồi thay lệnh đầu bằng `python -m venv .venv`. Các lệnh còn lại giữ nguyên. Gọi trực tiếp Python của `.venv` nên không cần kích hoạt môi trường hay đổi Execution Policy của PowerShell.

### 3. Chạy web và tạo dữ liệu mẫu

```powershell
.\.venv\Scripts\python.exe app.py
```

Mở **[http://127.0.0.1:5000](http://127.0.0.1:5000)**. Giữ cửa sổ PowerShell này mở khi sử dụng.

1. Lần chạy đầu chuyển đến `/setup`: tự đặt tên admin và mật khẩu **tối thiểu 10 ký tự**, rồi đăng nhập.
2. Vào **Người dùng** (`/users`) trên thanh bên, nhập mật khẩu tạm riêng cho các tài khoản mẫu và bấm **Nạp dữ liệu người dùng và nghiệp vụ mẫu**.
3. Trên DB mới, thao tác này thêm **4 hồ sơ người dùng, 32 sự kiện thuộc 5 trace**. Quay về dashboard để tra cứu `DEMO-ORDER-001` hoặc `DEMO-ORDER-003`.

Repository chứa mã nguồn; không kèm DB đã tạo sẵn hoặc mật khẩu đăng nhập. App tự tạo các column family và thư mục cần thiết khi mở DB, không phải chạy migration hay kết nối máy chủ CSDL từ xa.

## Dừng, chạy lại và giữ dữ liệu

- Dừng server bằng **Ctrl+C** trong PowerShell.
- Lần sau mở PowerShell tại thư mục dự án và chạy lại `.\.venv\Scripts\python.exe app.py`; không cần tạo lại `.venv`, cài lại thư viện hoặc nạp demo.
- Mặc định DB ở `data/webdb`, checkpoint ở `data/backups`; tài khoản và sự kiện được giữ trên ổ đĩa qua các lần chạy. Giữ thư mục `data/` nếu muốn giữ dữ liệu.
- Để bắt đầu lại từ DB trắng, dừng app rồi **đổi tên** thư mục `data` thành một tên chưa tồn tại, ví dụ `data-saved`. Chạy app lại để tạo `data` mới. Nếu từng đặt `LOGSTORE_PATH`, hãy kiểm tra thư mục DB đang dùng trước khi thực hiện.

Ứng dụng chạy bằng Waitress, tự tạo khóa phiên mới mỗi lần chạy nên có thể cần đăng nhập lại sau khi khởi động. Nếu muốn giữ phiên, đặt `LOGSTORE_SECRET_KEY` bằng chuỗi bí mật ngẫu nhiên của riêng nhóm và dùng lại cùng giá trị trong các lần chạy; không đưa giá trị này lên GitHub. App mặc định chỉ lắng nghe tại `127.0.0.1`; có thể đổi `LOGSTORE_HOST`, `LOGSTORE_PORT` và `LOGSTORE_THREADS` nếu cần.

## Chạy bằng Docker Compose

Đây là cách chạy đóng gói thêm bên cạnh hướng dẫn Python ở trên. Cài Docker Desktop, mở PowerShell tại thư mục dự án, rồi tạo tệp cấu hình riêng:

```powershell
Copy-Item .env.example .env
py -c "import secrets; print(secrets.token_urlsafe(48))"
```

Dán chuỗi vừa tạo vào `LOGSTORE_SECRET_KEY` trong `.env`. Nếu dùng `/api/ingest`, tạo chuỗi ngẫu nhiên riêng và đặt vào `LOGSTORE_INGEST_TOKEN`; nếu để trống, API ingest bị tắt. Khi có nhiều nguồn gửi log, dùng `LOGSTORE_INGEST_TOKENS` làm JSON map tên nguồn → token và bỏ giá trị ở `LOGSTORE_INGEST_TOKEN`. Không commit `.env` hoặc chia sẻ các giá trị này.

```powershell
docker compose up --build -d
docker compose ps
docker compose logs -f logstore
```

Mở **[http://127.0.0.1:5000](http://127.0.0.1:5000)** rồi tạo tài khoản admin như cách chạy local. Docker health check dùng `/health/ready`; `/health/live` chỉ xác nhận tiến trình còn phản hồi. DB và checkpoint nằm trong volume `logstore-data`, nên vẫn còn sau khi thay container. `docker compose down` dừng app và giữ volume; chỉ dùng `docker compose down -v` khi muốn xóa cả dữ liệu. Cổng chỉ được công bố trên loopback máy host. Nếu tự đổi bind host để cho máy khác truy cập, cần tự cấu hình TLS, firewall và secret phù hợp trước khi mở mạng.

Mẫu Compose đặt `LOGSTORE_COOKIE_SECURE=false` vì nó chỉ dùng HTTP trên loopback. Khi đặt sau reverse proxy có HTTPS, hãy bật `LOGSTORE_COOKIE_SECURE=true` trước khi cho người dùng đăng nhập.

## Lỗi thường gặp khi cài/chạy

| Hiện tượng | Cách xử lý |
|---|---|
| Không tìm thấy `py` hoặc `python` | Cài Python 3.12 **64-bit**, bật tùy chọn thêm Python vào PATH rồi mở lại PowerShell. Nếu chỉ thiếu `py`, dùng `python -m venv .venv` sau khi kiểm tra phiên bản. |
| `ModuleNotFoundError: flask` / `rocksdict` | Chạy lại `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`, sau đó dùng đúng `.\.venv\Scripts\python.exe app.py`. |
| Không có wheel tương thích / lỗi build `rocksdict` | Kiểm tra đang dùng Python 3.12 64-bit và nâng cấp pip bằng lệnh ở trên. Nếu `.venv` được tạo từ Python khác, đổi tên môi trường cũ rồi tạo lại bằng `py -3.12 -m venv .venv`. Cài thư viện lần đầu cần Internet. |
| Lỗi `LOCK`, DB đang bị tiến trình khác mở | Dừng cửa sổ app/CLI còn chạy trên cùng thư mục DB rồi thử lại. Không xóa file `LOCK` để ép mở DB. |
| Cổng 5000 đang được sử dụng | Nếu app đã chạy, mở địa chỉ ở trên. Nếu là chương trình khác, dừng đúng chương trình đó rồi chạy lại; có thể xem tiến trình bằng `Get-NetTCPConnection -LocalPort 5000 -State Listen`. |
| Chạy từ sai thư mục / không tìm thấy `app.py` | Mở PowerShell tại thư mục chứa `app.py`, `cli.py`, `requirements.txt`. Luôn chạy tại đây để các đường dẫn dữ liệu tương đối trỏ đúng chỗ. |

## Cấu trúc dự án

```text
Rocksdb_No_SQL/
├── logstore/                  # Lõi RocksDB, key schema, index, truy vấn, retention
│   ├── store.py
│   ├── store_ext.py            # Chức năng mở rộng: quản trị, khóa, dashboard, cảnh báo, token, sự cố...
│   ├── text.py                 # Tách từ tiếng Việt cho chỉ mục toàn văn idx_word
│   ├── gen.py                  # Sinh nhật ký tổng hợp
│   └── demo.py                 # Hồ sơ giả lập và luồng nghiệp vụ liên kết
├── webapp/                    # Flask app factory, xác thực, REST API
│   ├── __init__.py
│   ├── auth.py
│   ├── api.py
│   ├── features.py             # Trang và API của 12 chức năng mở rộng
│   └── maintenance.py          # Retention, xoay vòng checkpoint, tác vụ nền tự động
├── templates/                  # Giao diện đăng nhập, dashboard, quản lý người dùng
├── tests/
│   ├── unit/                   # Kiểm thử LogStore
│   └── integration/            # Kiểm thử Flask và CLI
├── docs/
│   ├── handbook/               # Cách phối hợp và chạy demo
│   ├── report-preparation/     # Dàn ý báo cáo bám rubric
│   ├── defense/                # Câu hỏi bảo vệ
│   └── superpowers/             # Đặc tả và kế hoạch hoàn thiện demo
├── app.py                      # Chạy ứng dụng web
├── cli.py                      # Công cụ dòng lệnh
├── bench.py                    # So sánh benchmark RocksDB và SQLite
├── examples/
│   └── emit_logs.py            # Ví dụ ứng dụng khác gửi log qua Bearer token
├── Dockerfile                  # Image chạy Waitress dưới user không phải root
├── docker-compose.yml          # Chạy local kèm volume dữ liệu và health check
├── .env.example                # Mẫu cấu hình; tự tạo secret trước khi chạy
└── requirements.txt
```

Thư mục `data/` chứa dữ liệu phát sinh khi chạy, không chứa mã nguồn. `.gitignore` bỏ qua `data/`, `backups/`, `.venv/` và Python cache. Không đưa DB, checkpoint hoặc mật khẩu thật lên repository.

## Chức năng mở rộng (CN1–CN12)

Thanh menu bên trái có thêm **Dashboard**, **Cảnh báo** cho mọi vai trò và nhóm **Quản trị** chỉ dành cho admin. Tiến độ và kết quả kiểm thử từng chức năng: [docs/TIEN_DO_CHUC_NANG.md](docs/TIEN_DO_CHUC_NANG.md); kiểm thử tay: [docs/KIEM_THU_TAY.md](docs/KIEM_THU_TAY.md); ảnh: `docs/anh_chuc_nang/`.

| # | Chức năng | Ở đâu | Vai trò | Cách dùng |
|---|---|---|---|---|
| CN1 | Quản trị RocksDB | `/admin/rocksdb`, `cli.py rocksdb-info` | admin | Xem số khóa, SST, memtable, số tệp L0–L6 của từng column family; bấm **Flush memtable** hoặc **Compact** (tất cả hoặc một CF) để thấy số tệp trước → sau. |
| CN2 | Trình duyệt khóa | `/admin/keys` | admin | Chọn CF, nhập tiền tố văn bản hoặc hex (vd `idx_level` + hex `03` = các lỗi ERROR), duyệt từng trang theo thứ tự byte; bấm mã sự kiện để nhảy tới bản ghi chính. Băm mật khẩu, băm token luôn ẩn. |
| CN3 | Dashboard | `/dashboard`, `cli.py stats-hourly --verify` | mọi vai trò | Biểu đồ cột chồng số sự kiện theo giờ (6 giờ–7 ngày) từ bộ đếm theo giờ trong CF `meta`, so sánh khoảng trước, top 5 nguồn lỗi, tỷ lệ lỗi theo nguồn. |
| CN4 | Trace dạng dòng thời gian | `/trace/<trace_id>` | mọi vai trò | Bấm mã trace trên trang Sự kiện: các bước theo thời gian, khoảng cách giữa các bước, tổng thời gian, bước lỗi tô đỏ. |
| CN5 | Theo dõi trực tiếp | nút **Theo dõi trực tiếp** trên trang Sự kiện | mọi vai trò | Cứ 2,5 giây gọi `GET /api/events/tail?after=<id>`, chèn sự kiện mới lên đầu bảng; tôn trọng bộ lọc đang chọn. |
| CN6 | Quy tắc cảnh báo | `/alerts` | admin tạo/sửa/xóa; mọi vai trò xem | Quy tắc gồm nguồn, mức tối thiểu, ngưỡng, cửa sổ phút. Tác vụ nền (mỗi phút) hoặc nút **Kiểm tra ngay** ghi sự kiện WARN của `alert-engine`, không báo trùng trong cùng cửa sổ; banner hiện trên Sự kiện và Dashboard. |
| CN7 | Token nguồn gửi log | `/admin/tokens` | admin | Tạo token cho một ứng dụng (chỉ hiện một lần, CSDL chỉ lưu SHA-256), xem lần dùng cuối và số sự kiện, thu hồi. Token biến môi trường vẫn dùng được. |
| CN8 | Sao lưu tự động, lưu giữ theo mức | `/admin/config` | admin | Bật sao lưu theo chu kỳ và số bản giữ lại; số ngày lưu giữ riêng cho DEBUG/INFO/WARN/ERROR/FATAL (dọn qua `idx_level`, giữ bản ghi kiểm toán). Có nút chạy ngay. |
| CN9 | Lưu bộ lọc | trang Sự kiện | mọi vai trò | **Lưu bộ lọc hiện tại** đặt tên; mỗi người chỉ thấy bộ lọc của mình (CF `prefs`). |
| CN10 | Xuất CSV | nút **Xuất CSV theo bộ lọc** | mọi vai trò | CSV UTF-8 có BOM (Excel đọc đúng tiếng Việt), giờ Việt Nam, chống CSV injection. |
| CN11 | Đánh dấu sự cố | hộp thoại Chi tiết của sự kiện ERROR/FATAL | operator, admin đổi; viewer xem | Mới → Đang xử lý → Đã xử lý (mở lại được), ghi chú, lịch sử; bộ lọc **Chỉ lỗi chưa xử lý** (CF `incidents`). |
| CN12 | Tìm kiếm toàn văn | **Kiểu tìm: Từ hoàn chỉnh (chỉ mục)** | mọi vai trò | Chỉ mục `idx_word` (`từ + 0x00 + event_id`), có cả dạng bỏ dấu ("toan" tìm ra "toán"). `cli.py rebuild-word-index` dựng lại chỉ mục. |

Tác vụ nền tự động (cảnh báo, sao lưu, lưu giữ theo mức) chạy trong `python app.py`; đổi chu kỳ bằng `LOGSTORE_AUTO_INTERVAL_SECONDS` (mặc định 60, `0` để tắt). `tao_du_lieu_demo.py` tạo sẵn 2 quy tắc cảnh báo, 1 token cho `checkout-service` (in ra màn hình một lần), vài sự cố và bộ lọc mẫu.

## Kịch bản trình diễn

1. Tạo admin ở `/setup` rồi đăng nhập.
2. Trong “Người dùng”, chọn mật khẩu tạm tối thiểu 10 ký tự và bấm “Nạp dữ liệu người dùng và nghiệp vụ mẫu”. Hệ thống thêm 4 nhân sự giả lập (operator/viewer) cùng 32 sự kiện thuộc 5 trace liên kết; có đơn hàng thành công, thanh toán thử lại, giao dịch bị từ chối, thao tác vận hành và checkpoint.
3. Sinh thêm khoảng 5.000 log tổng hợp nếu cần; bảng thống kê hiển thị bản ghi, dung lượng và số key theo column family.
4. Tra cứu `DEMO-ORDER-001` theo trace ID để thấy một đơn hàng đi qua nhiều dịch vụ; thử `DEMO-ORDER-003` để xem xử lý lỗi và hoàn kho. Khi có Trace ID, giao diện tìm toàn bộ thời gian của trace (bỏ qua bộ lọc "1 giờ gần nhất"). Bấm Trace ID trong bảng hoặc nút **Chi tiết** để xem đầy đủ `fields` của sự kiện.
5. Tra cứu theo thời gian, mức, nguồn hoặc từ khóa; tạo/sửa/xóa sự kiện thử.
6. Vào “Người dùng”, xem hồ sơ/vai trò rồi đăng nhập bằng một tài khoản mẫu để kiểm tra quyền chỉ đọc hoặc thao tác.
7. Xuất JSONL, nhập lại tệp đó, tạo checkpoint, thêm sự kiện rồi restore để xem trạng thái quay về snapshot. Nhập lại sẽ tạo sự kiện mới với ID mới; restore cũng khôi phục tài khoản/quyền về thời điểm checkpoint.

Các thao tác xóa và khôi phục cần xác nhận trong giao diện. Hãy dùng dữ liệu thử, không dùng DB muốn giữ.

## Đối chiếu thang điểm ở giai đoạn demo

| Nhóm yêu cầu | Trạng thái trong bản demo |
|---|---|
| Tạo/populate DB, truy vấn cơ bản và nâng cao | Có CLI, REST API, index theo mức/nguồn/trace và bộ lọc thời gian/nội dung |
| Import/export, backup/restore | Có trên web và CLI; có kiểm thử JSONL và checkpoint |
| GUI, kết nối RocksDB với ứng dụng, CRUD và quản trị người dùng | Có dashboard Flask, đăng nhập/phân quyền và các thao tác dữ liệu |
| Lý thuyết, nghiên cứu công cụ, benchmark chính thức, báo cáo/slide và minh chứng đóng góp | Chưa hoàn thành trong lượt này; dàn ý báo cáo đã sửa theo yêu cầu 50–60 trang. Cần nhóm bổ sung nghiên cứu có trích dẫn, số đo trên máy nhóm, ảnh demo, phân công và sản phẩm Word/PPT theo yêu cầu cô |

Giao diện web đáp ứng phần demo GUI trong ứng dụng. Nếu cô yêu cầu một công cụ GUI RocksDB độc lập ngoài ứng dụng, nhóm cần xác nhận cách tính điểm với giảng viên; RocksDB là engine nhúng nên không kèm một giao diện quản trị desktop như một số hệ DB khác.

## Tài khoản và vai trò

| Vai trò | Quyền |
|---|---|
| `admin` | Tra cứu, sửa dữ liệu, quản lý người dùng, tạo và khôi phục backup |
| `operator` | Ghi/sửa/xóa sự kiện, nhập/xuất, retention và tạo backup |
| `viewer` | Chỉ tra cứu sự kiện và thống kê |

Admin đầu tiên được tạo một lần khi DB chưa có tài khoản. API ghi yêu cầu phiên đăng nhập và CSRF token. Người dùng bị khóa không thể đăng nhập.

Bốn tài khoản mẫu có tên, email `.test`, phòng ban và quyền `operator`/`viewer`; tất cả dùng mật khẩu tạm do admin nhập lúc nạp. Dữ liệu nhận diện đều giả, không lấy từ người thật. Nạp lại an toàn: không ghi đè tài khoản đang có và không tạo trùng các trace mẫu. Chỉ nạp sau khi đã tạo admin.

| Tài khoản | Nhân sự giả lập | Bộ phận | Vai trò |
|---|---|---|---|
| `lan.nguyen` | Nguyễn Thị Lan | SRE · Vận hành | `operator` |
| `an.le` | Lê Hoàng An | Hỗ trợ ứng dụng | `operator` |
| `minh.tran` | Trần Minh Quân | Giám sát hệ thống | `viewer` |
| `thao.pham` | Phạm Thu Thảo | Kiểm toán nội bộ | `viewer` |

Nếu seed qua CLI thay vì giao diện, dừng app trước vì RocksDB khóa thư mục DB theo tiến trình. Tài khoản demo chỉ phục vụ chạy cục bộ trong lớp học.

## CLI

**Dừng web app trước** khi chạy CLI trên cùng DB. Các tùy chọn toàn cục như `--db` đặt trước tên lệnh. Ví dụ dưới đây dùng `data/webdb`, cùng DB mặc định của web; từng lệnh là một thao tác độc lập:

```powershell
.\.venv\Scripts\python.exe cli.py --db data\webdb gen --n 5000 --hours 24
.\.venv\Scripts\python.exe cli.py --db data\webdb stats
.\.venv\Scripts\python.exe cli.py --db data\webdb query --last 2h --level ERROR
.\.venv\Scripts\python.exe cli.py --db data\webdb query --trace-id DEMO-ORDER-001
.\.venv\Scripts\python.exe cli.py --db data\webdb query --source payment-service --contains timeout
.\.venv\Scripts\python.exe cli.py --db data\webdb query --source payment-service --json
.\.venv\Scripts\python.exe cli.py --db data\webdb add ERROR demo-app "Loi thu nghiem"
.\.venv\Scripts\python.exe cli.py --db data\webdb count
.\.venv\Scripts\python.exe cli.py --db data\webdb purge --older-than 12h --compact
.\.venv\Scripts\python.exe cli.py --db data\webdb backup data\backups\checkpoint-1
.\.venv\Scripts\python.exe cli.py --db data\webdb export data\events.jsonl
.\.venv\Scripts\python.exe cli.py --db data\webdb import data\events.jsonl
.\.venv\Scripts\python.exe cli.py restore data\backups\checkpoint-1 data\restored-db
```

Restore tạo thư mục DB mới; thư mục đích không được tồn tại. JSONL lưu `level`, `source`, `msg`, `fields` và timestamp. Khi nhập, RocksDB cấp ID mới cho mỗi sự kiện.

CLI cũng có `seed-demo --password`: tự nhập mật khẩu tạm riêng thay vì lưu sẵn trong mã nguồn. Hãy tạo admin qua `/setup` **trước khi** seed bằng CLI, rồi dừng web app; `/setup` chỉ dùng được khi DB chưa có tài khoản. Cách nạp trên `/users` ở phần chạy nhanh tránh nhầm thứ tự này.

## Khôi phục DB và chạy lại sau restore

Restore trên web sao checkpoint sang thư mục mới `data/restores/restore-...`, chuyển ứng dụng sang DB đó và ghi lại đường dẫn đang hoạt động trong `data/.logstore-state.json`. Khi app khởi động lại, nó tự mở DB đã restore cùng thư mục backup tương ứng. Nếu đã cấu hình `LOGSTORE_PATH` hoặc `LOGSTORE_BACKUP_PATH`, giá trị cấu hình tường minh được ưu tiên hơn manifest; hãy bỏ cấu hình đó hoặc cập nhật nó tới đường dẫn restore trước khi khởi động lại để tiếp tục dùng DB vừa khôi phục. Muốn chuyển hẳn về DB mặc định, dừng app và xóa `data/.logstore-state.json`; đừng xóa thư mục DB nếu cần giữ dữ liệu.

## Retention và xoay vòng checkpoint

Retention tự động mặc định tắt (`LOGSTORE_RETENTION_HOURS=0`). Đặt số giờ lớn hơn 0 để bật; `LOGSTORE_RETENTION_INTERVAL_SECONDS` đặt chu kỳ chạy (1–86.400 giây, mặc định 3.600). Worker chỉ chạy khi khởi động bằng `app.py`, dùng DB hiện đang hoạt động sau restore và ghi số event đã xóa vào log ứng dụng. Event audit chuẩn được giữ lại. Vì retention xóa dữ liệu, hãy kiểm tra cấu hình và tạo backup trước khi bật.

Xoay vòng backup cũng mặc định tắt (`LOGSTORE_BACKUP_RETENTION_COUNT=0`). Đặt số dương để sau mỗi checkpoint tạo thành công, giữ lại số checkpoint hợp lệ mới nhất trong `LOGSTORE_BACKUP_PATH`; chỉ thư mục có tên backup hợp lệ và manifest RocksDB đúng định dạng mới được xét xóa. Nếu bước xoay vòng lỗi, checkpoint vừa tạo vẫn được giữ.

## Nhật ký kiểm toán và giới hạn đăng nhập

Trang `/audit` và API `GET /api/audit` chỉ dành cho admin. API nhận `limit` từ 1 đến 100 và `cursor` từ phản hồi trước đó; nó chỉ trả các audit event chuẩn, kể cả khi các event mẫu thông thường dùng cùng `audit-service` source. Phản hồi chỉ có thời điểm, actor, action, target và mã kết quả. Audit chỉ ghi thao tác thực sự thành công; `/setup` sau khi đã có tài khoản không tạo bản ghi. Mỗi lần đăng nhập sai được ghi `session.login_failed` (actor `anonymous`, target là tên đăng nhập đã thử); các lần bị chặn 429 không ghi thêm để tránh làm phình DB. Ingest ghi actor `ingest:<producer>`. Bảng tra cứu trên dashboard mặc định ẩn audit (bỏ chọn "Ẩn nhật ký kiểm toán" hoặc dùng `hide_audit=0`). Audit lưu trong cùng RocksDB nên restore checkpoint cũ có thể làm lùi nhật ký; đây không phải kho audit độc lập chống sửa đổi.

Đăng nhập bị giới hạn tạm thời sau 5 lần sai cho cùng tài khoản hoặc 25 lần sai từ cùng địa chỉ client trong cửa sổ 60 giây. Thời gian chờ là 60 giây và phản hồi HTTP 429 có `Retry-After`. Bộ đếm nằm trong bộ nhớ tiến trình, được giới hạn kích thước và tự hết hạn; khởi động lại app sẽ xóa bộ đếm. Đăng nhập thành công xóa trạng thái thất bại của tài khoản đó.

## Gửi log từ một ứng dụng khác

`POST /api/ingest` nhận một sự kiện hoặc một danh sách JSON tối đa 100.000 sự kiện. Gửi `Authorization: Bearer <token>`. Mỗi bản ghi cần `source_event_id` ổn định do ứng dụng nguồn cấp. Cặp producer + ID này giúp retry trả lại ID event cũ thay vì ghi trùng; dùng lại ID với nội dung khác nhận HTTP 409. Mapping bị xóa khi event bị xóa hoặc hết hạn retention. Endpoint không cần phiên trình duyệt/CSRF nhưng vẫn kiểm tra Bearer token và giới hạn request 10 MB.

Với một nguồn duy nhất, đặt `LOGSTORE_INGEST_TOKEN`. Với nhiều nguồn, đặt `LOGSTORE_INGEST_TOKENS` thành JSON object như `{"checkout-service":"secret-a","payment-service":"secret-b"}`; giá trị token phải khác nhau. Server suy ra tên producer từ token đã xác thực, không lấy tên producer từ request. Cấu hình nhiều nguồn và token legacy không thể bật đồng thời.

Mở PowerShell thứ nhất, tạo token tạm và chạy app:

```powershell
$env:LOGSTORE_INGEST_TOKEN = [guid]::NewGuid().ToString("N")
Write-Host $env:LOGSTORE_INGEST_TOKEN
.\.venv\Scripts\python.exe app.py
```

Mở PowerShell thứ hai, dán đúng token đã in rồi chạy client mẫu trong thư mục gốc dự án:

```powershell
$env:LOGSTORE_INGEST_TOKEN = "<dan-token-tu-cua-so-thu-nhat>"
.\.venv\Scripts\python.exe examples\emit_logs.py
```

Mẫu gửi bốn sự kiện thuộc cùng `trace_id=ORDER-2026-1042`. Chạy lại script sẽ không tạo event trùng vì mỗi bản ghi giữ nguyên `source_event_id`. Tìm trace đó trên dashboard. Server sẽ ghi thêm một audit event cho lần ingest thành công. Token chỉ dùng cục bộ; không commit token lên GitHub hoặc mở app ra Internet.

## Benchmark RocksDB và SQLite

```powershell
$result = Join-Path $env:TEMP 'logstore-benchmark.json'
.\.venv\Scripts\python.exe bench.py --n 200000 --single 5000 --write-repeat 5 --repeat 1000 --json $result
Copy-Item $result docs/benchmark-results/benchmark-run.json
```

Benchmark tạo DB tạm riêng, so sánh ghi theo lô/ghi từng sự kiện, truy vấn, đọc theo ID, dung lượng, retention và quét chuỗi con không phân biệt hoa/thường cho từ khóa ASCII `timeout`, giới hạn 100 kết quả. Quét chuỗi con hiện không có inverted index; phép đo có thể dừng sau khi tìm đủ 100 kết quả nên không đại diện cho trường hợp xấu nhất khi từ khóa hiếm hoặc không khớp. Ghi theo lô mặc định chạy trên 5 DB mới độc lập và báo min/median/max; truy vấn mặc định chạy 1.000 mẫu mỗi loại, báo p50/p95/p99 cùng số mẫu. JSON ghi hệ điều hành, CPU, bộ nhớ, Python, workload và điều kiện đo. Có thể giảm thời gian chạy để kiểm tra nhanh bằng `--write-repeat 2 --repeat 30`. SQLite dùng WAL với `synchronous=NORMAL`; RocksDB mặc định không fsync từng lần ghi. [Kết quả đo 200.000 event trên máy hiện tại](docs/benchmark-results/2026-10-27-local-operations.md) kèm dữ liệu JSON thô. Kết quả tùy workload; không kết luận RocksDB nhanh hơn SQLite trong mọi thao tác.

## Kiểm thử

**Dừng web app trước khi chạy kiểm thử**: một số bài kiểm thử import entry point của ứng dụng và mở DB mặc định, nên có thể gặp `LOCK` nếu web vẫn đang chạy.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Kiểm thử được chia thành `tests/unit` cho lớp lưu trữ và `tests/integration` cho web app/CLI. Bộ kiểm thử bao gồm truy vấn index, độ nhất quán khi sửa/xóa/retention, đăng nhập và quyền, nhập/xuất, checkpoint/restore cùng các tình huống giới hạn.

## Mô hình lưu trữ

Event ID có 12 byte: timestamp mili giây big-endian (8 byte) và số thứ tự (4 byte). RocksDB sắp xếp key theo byte, vì vậy DB có thể quét sự kiện theo thời gian.

Timestamp hợp lệ nằm trong khoảng 0 đến 253.402.300.799.999 ms (hết năm 9999); API web và ingest còn từ chối `ts` vượt quá hiện tại hơn 24 giờ để mọi sự kiện đều truy vấn và hết hạn được. `source` và `fields.trace_id` tối đa 256 ký tự vì chúng nằm trong key index.

Nếu log đến muộn, hệ thống giữ timestamp của sự kiện và cấp sequence chưa dùng tại mili-giây đó. Vì vậy các key luôn được RocksDB sắp xếp theo thời điểm sự kiện, kể cả khi thứ tự ghi nhận khác thứ tự phát sinh.

| Column family | Vai trò |
|---|---|
| `default` | Sự kiện JSON theo event ID |
| `idx_level` | Index theo mức độ |
| `idx_source` | Index theo nguồn |
| `idx_trace` | Index theo trace ID |
| `meta` | Danh mục nguồn và bộ đếm tổng/số lượng theo mức độ |
| `users` | Tài khoản, password hash, vai trò và trạng thái |
| `idx_ingest` | Ánh xạ `producer + source_event_id` → event ID (và chiều ngược lại) để ingest retry không ghi trùng |
| `idx_word` | Chỉ mục từ `từ + 0x00 + event_id` cho tìm kiếm toàn văn |
| `incidents` | Trạng thái xử lý sự cố theo event ID |
| `rules` | Quy tắc cảnh báo |
| `tokens` | Token nguồn gửi log (chỉ lưu băm SHA-256) |
| `prefs` | Bộ lọc đã lưu theo người dùng |

CF `meta` còn chứa bộ đếm theo giờ `\x00hour:<yyyymmddhh UTC>:<mức>` và cấu hình bảo trì; bộ đếm theo giờ được cập nhật trong cùng `WriteBatch` với sự kiện.

Ghi, sửa, xóa sự kiện cập nhật bản ghi chính, index và bộ đếm trong một `WriteBatch`. Bộ đếm tổng/số lượng theo mức độ được nạp trực tiếp từ metadata; DB cũ tự tạo bộ đếm một lần khi mở lại. Retention quét ID trace theo iterator và xóa range theo từng nhóm; ánh xạ ingest của sự kiện hết hạn được tìm qua key ngược đã sắp theo thời gian, không giữ danh sách ID trong RAM. JSONL import xác thực toàn bộ vào tệp tạm rồi ghi bằng một `WriteBatch` nguyên tử; kích thước upload web được giới hạn 10 MB để chặn dữ liệu đầu vào quá lớn. Export duyệt một snapshot RocksDB bằng iterator dạng stream và dừng ở một triệu sự kiện. JSONL bỏ qua bản ghi audit hệ thống chuẩn từ `audit-service` để tệp có thể nhập lại mà không cho phép giả mạo audit; những sự kiện khác được giữ nguyên, kể cả bản ghi cũ có field `_audit` trùng tên. Checkpoint vẫn giữ toàn bộ audit. App lưu manifest đường dẫn để mở đúng DB sau khi chạy lại, trừ khi đường dẫn được cấu hình tường minh.

## Hạn chế cần nêu khi bảo vệ

- RocksDB khóa thư mục dữ liệu bằng file `LOCK`, nên chỉ một tiến trình được mở cùng DB. Dừng app web trước khi dùng CLI trên đúng thư mục DB đó.
- Tìm theo **từ hoàn chỉnh** dùng chỉ mục `idx_word`; tìm **chuỗi con** (một phần của từ, cụm nhiều từ) vẫn phải quét nội dung. Chỉ mục từ làm tốc độ ghi theo lô giảm vì mỗi sự kiện ghi thêm vài khóa.
- Dashboard dùng bộ đếm theo giờ; tỷ lệ lỗi theo nguồn vẫn quét index `idx_source`/`idx_level` trong khoảng được hỏi.
- Mật khẩu demo đã được băm, nhưng đây vẫn là ứng dụng chạy cục bộ cho đồ án, không phải cấu hình triển khai Internet.
- API nhập giới hạn 10 MB và 100.000 sự kiện mỗi tệp; xuất web giới hạn 1.000.000 sự kiện. CLI cũng giới hạn import 100.000 sự kiện.
- API tra cứu hiển thị tối đa 1.000 sự kiện mỗi trang; giao diện có nút trang trước/sau. Chỉ những route ghi mới chờ khóa ứng dụng; thao tác đọc dùng khả năng đọc đồng thời của RocksDB.
- Bộ đếm và audit event nằm trong cùng RocksDB nên được backup/restore cùng kho sự kiện; retention thường giữ lại audit event chuẩn từ `audit-service`. Nếu cần audit chống can thiệp độc lập, cần chuyển audit sang hệ thống lưu trữ riêng.
- Số liệu benchmark trong ghi chú nhóm cũ là từ máy khác. Báo cáo chỉ dùng số nhóm tự chạy, kèm cấu hình máy và điều kiện đo.

## Tài liệu trong dự án

- [Hướng dẫn nhóm và thao tác demo](docs/handbook/group-workflow.md)
- [Dàn ý báo cáo theo yêu cầu 50–60 trang](docs/report-preparation/outline.md)
- [Câu hỏi ôn bảo vệ](docs/defense/questions.md)
