# KIỂM THỬ TAY TRÊN TRÌNH DUYỆT

Ngày thực hiện: 23/11/2026. Kiểm thử trên trình duyệt Google Chrome thật, thao tác qua Playwright theo đúng các bước người dùng làm trên giao diện; cột *Kết quả thực tế* là giá trị đọc lại từ trang sau khi thao tác.

Chuẩn bị: `python tao_du_lieu_demo.py --reset` (50.032 sự kiện, 2 quy tắc cảnh báo, 1 token mẫu, 3 sự cố, 3 bộ lọc), chạy `python app.py` (cổng 5000, tác vụ nền 15 giây/lần). Mục A1 dùng thêm một ứng dụng với CSDL trống ở cổng 5001.

Tài khoản: `admin` (admin), `lan.nguyen` (operator), `minh.tran` (viewer). Ảnh chụp lưu trong `docs/anh_chuc_nang/`.

**Kết quả: 47/47 mục đạt.**

| STT | Chức năng | Vai trò | Các bước | Kết quả mong đợi | Kết quả thực tế | Đạt/Không đạt |
|---|---|---|---|---|---|---|
| 1 | A1 Khởi tạo admin trên CSDL trống | khách | Mở / trên CSDL trống → điền form khởi tạo | Chuyển tới /setup, tạo xong thì vào trang Sự kiện | url đầu=/setup: True; sau khi tạo: http://127.0.0.1:5001/ | Đạt |
| 2 | A1 Đăng nhập sai bị tạm khóa | khách | Đăng nhập sai 6 lần liên tiếp | 5 lần đầu báo sai mật khẩu (401), lần 6 bị giới hạn (429) | mã HTTP: [401, 401, 401, 401, 401, 429]; thông báo: True | Đạt |
| 3 | A1 Đăng nhập đúng | admin | Đăng nhập bằng mật khẩu demo | Vào trang Sự kiện, tên tài khoản hiện ở thanh bên | tiêu đề: Sự kiện; tài khoản: admin | Đạt |
| 4 | A1 Đăng nhập đúng | lan.nguyen | Đăng nhập bằng mật khẩu demo | Vào trang Sự kiện, tên tài khoản hiện ở thanh bên | tiêu đề: Sự kiện; tài khoản: lan.nguyen | Đạt |
| 5 | A1 Đăng nhập đúng | minh.tran | Đăng nhập bằng mật khẩu demo | Vào trang Sự kiện, tên tài khoản hiện ở thanh bên | tiêu đề: Sự kiện; tài khoản: minh.tran | Đạt |
| 6 | A2 Tra cứu và phân trang | admin | Bộ lọc Tất cả, 20 dòng/trang → Trang tiếp | Hai trang không trùng dòng, giảm dần theo thời gian | trang 1: 20 dòng, trang 2: 20 dòng, trùng 0; giảm dần: True | Đạt |
| 7 | A2 Lọc theo trace, mức, nguồn | admin | Trace DEMO-ORDER-003; sau đó ERROR + payment-service trong 24 giờ | Trace có 7 sự kiện; mọi dòng lọc đều ERROR/FATAL của payment-service | trace: 7 dòng; lọc mức+nguồn: 200 dòng, sai điều kiện: 0 | Đạt |
| 8 | A3 Xem chi tiết, sửa, xóa | admin | Ghi sự kiện KT-A3 → Chi tiết → Sửa mức WARN, nội dung → Xóa | Sau sửa hiện WARN và nội dung mới; sau xóa trace rỗng; bản ghi kiểm toán sửa/xóa bị từ chối | sau sửa: [['WARN', 'Sự kiện đã sửa']]; sau xóa: 0 dòng; sửa audit=400, xóa audit=400 | Đạt |
| 9 | A4 Ghi sự kiện mới | admin | Khối Ghi sự kiện: ERROR, nguồn kiem-thu, trace KT-A4 | Báo đã ghi kèm mã sự kiện; tra cứu trace thấy 1 dòng | trạng thái: Đã ghi sự kiện 000001a2071c558900000000; tra cứu: 1 dòng | Đạt |
| 10 | A4 Viewer không có khối ghi | minh.tran | Mở trang Sự kiện bằng viewer | Không có khối Ghi sự kiện, Dữ liệu và sao lưu | số khối ghi: 0 | Đạt |
| 11 | A5 Sao lưu rồi khôi phục | admin | Tạo bản sao lưu → ghi thêm 5 sự kiện → khôi phục bản vừa tạo | Tổng số sự kiện quay về đúng lúc sao lưu (cộng bản ghi kiểm toán của thao tác sao lưu) | trước sao lưu: 50040; sau khôi phục: 50041; Đã chuyển sang bản sao lưu backup-20261123-063348- | Đạt |
| 12 | A6 Xuất và nhập JSONL | admin | Xuất JSONL; nhập tệp có 1 dòng lỗi; nhập tệp đúng 3 dòng | Tệp lỗi bị từ chối cả tệp (0 dòng được ghi); tệp đúng ghi 3 sự kiện | xuất 50033 dòng; tệp lỗi: "dòng 4: level phải thuộc ['DEBUG', 'INFO', 'W", ghi 0; tệp đúng: "Đã nhập 3 sự kiện", ghi 3 | Đạt |
| 13 | A7 Sinh dữ liệu và dọn dữ liệu cũ | admin | Sinh 5.000 sự kiện; xóa log cũ hơn 23 giờ | Tổng tăng 5.000 (+ kiểm toán); số đã xóa khớp với tổng giảm | Đã sinh 5.000 sự kiện mẫu; Đã xóa 2.128 sự kiện; tổng 50045 → 55046 → 52919 | Đạt |
| 14 | A8 Quản lý người dùng | admin | Tạo kt.user → đổi vai trò → khóa → đặt lại mật khẩu → xóa; thử tự khóa, tự hạ quyền | Các thao tác 201/200; tự khóa và tự hạ quyền bị từ chối 400 | tạo 201, đổi vai trò 200, khóa 200, đặt mật khẩu 200, xóa 200; tự khóa 400, tự hạ quyền 400 (không thể giảm quyền hoặc vô hiệu hóa tà) | Đạt |
| 15 | A8 Operator không quản lý được người dùng | lan.nguyen | Gọi GET /api/users bằng operator | 403 | HTTP 403 | Đạt |
| 16 | A9 Trang kiểm toán | admin | Tạo thêm 1 bản sao lưu, mở Nhật ký kiểm toán sau các thao tác trên | Có đủ các thao tác vừa làm | thiếu: [] | Đạt |
| 17 | A10 Gửi log qua API, gửi lại không trùng | ứng dụng ngoài | Chạy chương trình ví dụ gửi 4 sự kiện hai lần | Lần 1 ghi mới 4; lần 2 ghi mới 0, trùng 4 |   - Ghi mới : 4 \|   - Bị trùng: 0 (đã gửi trước đó, LogStore trả lại đúng ID cũ, không ghi thêm) \|   - Ghi mới : 0 \|   - Bị trùng: 4 (đã gửi trước đó, | Đạt |
| 18 | A11 Lệnh CLI chính | dòng lệnh | query, count, backup, export, import trên bản sao checkpoint | Mọi lệnh thoát mã 0; query trace trả 7 sự kiện | mã thoát [0, 0, 0, 0, 0]; query: 7 kết quả | Đạt |
| 19 | CN1/CN3 Lệnh CLI mới | dòng lệnh | rocksdb-info; stats-hourly --hours 6 --verify | In bảng CF/tầng; bộ đếm theo giờ KHỚP | rocksdb-info mã 0; Kiểm tra nhất quán: KHỚP | Đạt |
| 20 | A12 Kiểm tra sức khỏe | khách | GET /health/live và /health/ready | Cả hai 200 | live 200, ready 200 | Đạt |
| 21 | CN1 Quản trị RocksDB: flush, compact | admin | Sinh 3.000 sự kiện → Flush memtable → Compact (tất cả CF) | Sau flush có tệp ở L0; sau compact L0 = 0; khối 'Kết quả thao tác' hiện trước → sau | Đã flush 12 column family; L0 sau flush = 28; sau compact = 0; Compact lúc 13:34:16 · 154,3 ms default: L0 2 → 0 tệp · tổng | Đạt |
| 22 | CN1 Phân quyền trang RocksDB | lan.nguyen | Mở /admin/rocksdb và gọi API flush | 403, menu không có mục Quản trị | trang 403, API 403, mục RocksDB trên menu: 0 | Đạt |
| 23 | CN1 Phân quyền trang RocksDB | minh.tran | Mở /admin/rocksdb và gọi API flush | 403, menu không có mục Quản trị | trang 403, API 403, mục RocksDB trên menu: 0 | Đạt |
| 24 | CN2 Trình duyệt khóa | admin | idx_trace tiền tố DEMO-ORDER-003 → bấm mã sự kiện; idx_level hex 03 hai trang; CF users | 7 khóa trace; nhảy tới bản ghi chính; trang 2 tiếp nối trang 1, tăng dần, không trùng; băm mật khẩu bị ẩn | trace 7 khóa; nhảy tới bản ghi chính của DEMO-ORDER-003: True; trang 1 50, trang 2 50, trùng 0, tăng dần True; mật khẩu ẩn: True | Đạt |
| 25 | CN2 Tiền tố hex sai | admin | Gọi API với prefix_hex=zz | 400 kèm thông báo tiếng Việt | HTTP 400: prefix_hex phải là chuỗi hex hợp lệ | Đạt |
| 26 | CN2 Phân quyền trình duyệt khóa | lan.nguyen | Mở /admin/keys | 403 | HTTP 403 | Đạt |
| 27 | CN2 Phân quyền trình duyệt khóa | minh.tran | Mở /admin/keys | 403 | HTTP 403 | Đạt |
| 28 | CN3 Dashboard | admin | Mở Dashboard 24 giờ | Có tổng sự kiện, biểu đồ cột chồng theo giờ, top nguồn lỗi | tổng 55939; 106 cột màu; 5 nguồn lỗi | Đạt |
| 29 | CN3 Dashboard | lan.nguyen | Mở Dashboard 24 giờ | Có tổng sự kiện, biểu đồ cột chồng theo giờ, top nguồn lỗi | tổng 55939; 106 cột màu; 5 nguồn lỗi | Đạt |
| 30 | CN3 Dashboard | minh.tran | Mở Dashboard 24 giờ | Có tổng sự kiện, biểu đồ cột chồng theo giờ, top nguồn lỗi | tổng 55939; 106 cột màu; 5 nguồn lỗi | Đạt |
| 31 | CN3 Dashboard đổi khoảng 7 ngày | admin | Chọn khoảng 7 ngày | Biểu đồ vẽ lại 168 giờ | phụ đề: Từ 14:00:00 16/11/2026 đến 13:59:59 23/11/2026 | Đạt |
| 32 | CN4 Trace dạng dòng thời gian | minh.tran | Tra trace DEMO-ORDER-003 → bấm mã trace trong bảng; mở trace không tồn tại | 7 bước theo thời gian, bước lỗi tô đỏ, có tổng thời gian; trace không tồn tại báo 'Không tìm thấy trace' (404) | url /trace/KHONG-TON-TAI; 7 bước, 1 bước đỏ; 7 bước qua 5 nguồn · tổng thời gian 5 phút 30 giây; trace sai: HTTP 404 | Đạt |
| 33 | CN5 Theo dõi trực tiếp | lan.nguyen | Lọc ERROR → bật Theo dõi trực tiếp → admin ghi 1 INFO và 1 ERROR | Trong vài giây dòng ERROR mới hiện lên đầu bảng; dòng INFO không hiện (tôn trọng bộ lọc) | nút đang bật: true; dòng đầu: 13:34:47 23/11/2026 	ERROR	live-tail	—	LIVE lỗi mới phải hiệ; có INFO: False | Đạt |
| 34 | CN5 Tham số after sai | lan.nguyen | GET /api/events/tail?after=xyz | 400 | HTTP 400 | Đạt |
| 35 | CN6 Quy tắc cảnh báo | admin | Thêm quy tắc ngưỡng 0 (sai) → ngưỡng 2 cho kho-demo → ghi 2 lỗi → Kiểm tra ngay (2 lần) | Ngưỡng 0 báo lỗi tiếng Việt; lần 1 phát sinh cảnh báo; lần 2 không báo trùng; banner hiện trên trang Sự kiện | sai: "ngưỡng phải là số nguyên trong khoảng 1-1000000"; Phát sinh 1 cảnh báo: Kho báo lỗi liên tục (2) \| lần 2: "Đã kiểm tra: không có quy tắc nào vượt ngưỡng" \| banner: 3 cảnh báo trong 60 phút qua | Đạt |
| 36 | CN6 Viewer chỉ xem | minh.tran | Mở trang Cảnh báo, thử tạo quy tắc qua API | Thấy quy tắc, không có form và nút kiểm tra; API 403 | số quy tắc 3; form 0; nút kiểm tra 0; API 403 | Đạt |
| 37 | CN7 Quản lý token nguồn gửi | admin | Tạo token kho-app → gửi log; token mẫu checkout-service gửi log; tải lại trang; thu hồi → gửi lại; token sai | Gửi bằng token mới 201; token chỉ hiện một lần; danh sách có số sự kiện; sau thu hồi 401; token sai 401 | token mới 201, token mẫu 201; còn hiện token sau tải lại: False; thu hồi → 401; sai → 401 | Đạt |
| 38 | CN7 Phân quyền token | lan.nguyen | Mở /admin/tokens | 403 | HTTP 403 | Đạt |
| 39 | CN8 Sao lưu tự động, lưu giữ theo mức | admin | Giữ 2 bản, DEBUG 1 ngày → Lưu → Sao lưu ngay 3 lần → ghi DEBUG và ERROR 3 ngày tuổi → Dọn ngay | Chỉ còn 2 bản sao lưu; DEBUG cũ bị xóa, ERROR cũ (giữ 30 ngày) còn; bản ghi kiểm toán không giảm | Đã lưu cấu hình; còn 2 bản; Đã xóa 1 sự kiện: DEBUG 1 · ERROR 0 · FA; còn lại: ['lỗi 3 ngày']; kiểm toán 39 → 40 | Đạt |
| 40 | CN9 Lưu bộ lọc | admin + lan.nguyen | admin lưu bộ lọc ERROR + payment-service, lưu trùng tên; lan.nguyen mở danh sách và chọn bộ lọc của mình | Lưu được; tên trùng báo lỗi; mỗi người chỉ thấy bộ lọc của mình; chọn bộ lọc thì áp dụng ngay | Đã lưu bộ lọc "Kiểm thử lỗi thanh toán"; trùng: "tên bộ lọc đã tồn tại"; admin thấy ['Kiểm thử lỗi thanh toán', 'Lỗi thanh toán', 'Timeout 1 giờ qua']; lan thấy ['Lỗi chưa xử lý']; áp dụng: ('ERROR', True) | Đạt |
| 41 | CN10 Xuất CSV theo bộ lọc | minh.tran | Lọc trace DEMO-ORDER-003 → Xuất CSV; lọc trace KT-CSV có dấu phẩy, ngoặc kép, xuống dòng, bắt đầu bằng = | Có BOM UTF-8; 7 dòng dữ liệu; tiếng Việt đúng; ô đặc biệt được đặt trong ngoặc kép và thêm dấu ' chống CSV injection | BOM True; 7 dòng; dòng đầu: Gửi thông báo thanh toán thất ; ô đặc biệt: '\'=1+2, "trích dẫn"\nxuống dòng' | Đạt |
| 42 | CN11 Đánh dấu sự cố | lan.nguyen | Lọc 'Chỉ lỗi chưa xử lý' → mở lỗi đầu → Đang xử lý + ghi chú → thử về Mới → Đã xử lý | Trạng thái đổi Mới → Đang xử lý → Đã xử lý; về Mới bị từ chối; lỗi đã xử lý không còn trong bộ lọc | 'Không đồng bộ được tồn kho lần': Đang xử lý → Đã xử lý; về Mới: "không thể chuyển từ "Đang xử lý" sang "Mới""; còn trong bộ lọc: False | Đạt |
| 43 | CN11 Viewer chỉ xem trạng thái | minh.tran | Mở chi tiết lỗi thanh toán DEMO-ORDER-003; gọi API đổi trạng thái | Thấy trạng thái, không có nút cập nhật; API 403 | trạng thái Đang xử lý; nút 0; API 403 | Đạt |
| 44 | CN12 Tìm kiếm toàn văn bằng chỉ mục | admin | Từ khóa timeout: kiểu Từ hoàn chỉnh rồi Chuỗi con; từ khóa không dấu 'toan' | Kiểu từ dùng chỉ mục và trả cùng tập kết quả với quét chuỗi con (cho từ trọn vẹn); 'toan' tìm ra 'toán' | từ: 218 kết quả · 3,73 ms \| chuỗi con: 218 kết quả · 178,83 ms \| trùng khớp: True \| 'toan' → Cảnh báo "Lỗi thanh toán tăng đột biến": | Đạt |
| 45 | Giao diện co giãn 1440px | admin | Mở 8 trang mới/cập nhật ở độ rộng 1440px | Không trang nào tràn ngang | trang tràn ngang: không có | Đạt |
| 46 | Giao diện co giãn 768px | admin | Mở 8 trang mới/cập nhật ở độ rộng 768px | Không trang nào tràn ngang | trang tràn ngang: không có | Đạt |
| 47 | Giao diện co giãn 390px | admin | Mở 8 trang mới/cập nhật ở độ rộng 390px | Không trang nào tràn ngang | trang tràn ngang: không có | Đạt |

Ghi chú: tác vụ nền đánh giá cảnh báo đã tự phát sinh cảnh báo cho 2 quy tắc mẫu trong lúc chạy (nhật ký kiểm toán có 2 bản ghi `system / alert.fired`).

## Kiểm thử lại trên máy Windows của nhóm

Ngày thực hiện: 23/11/2026, máy Windows 11 của nhóm, Python trong `.venv`. Thao tác bằng trình duyệt trong ứng dụng Claude desktop (tab riêng, không dùng Playwright), chạy các tệp `.bat` bằng cách bấm đúp trong File Explorer như người dùng.

**Kết quả: 20/20 mục đạt.**

| STT | Chức năng | Vai trò | Các bước | Kết quả mong đợi | Kết quả thực tế | Đạt/Không đạt |
|---|---|---|---|---|---|---|
| W1 | Mở CSDL cũ bằng code mới | dòng lệnh | Giữ nguyên `data/webdb` tạo ngày 17/11 (trước khi có 12 chức năng), chạy `cli.py count`, `stats-hourly --verify`, `rocksdb-info` rồi `app.py` | Tự tạo 5 column family mới, dựng bộ đếm theo giờ và chỉ mục từ; dữ liệu cũ còn nguyên | 50.040 sự kiện; bộ đếm theo giờ KHỚP; 12 column family, `idx_word` khoảng 413.709 khóa; web mở bình thường | Đạt |
| W2 | API 12 chức năng trên CSDL cũ | admin | Gọi API RocksDB, khóa, dashboard, tìm theo từ, quy tắc, token, bảo trì, bộ lọc, CSV; thử POST thiếu CSRF | Mọi API 200; thiếu CSRF bị chặn | tất cả 200; thiếu CSRF → 400 | Đạt |
| W3 | `chay_demo.bat` tạo CSDL demo | người dùng | Bấm đúp `chay_demo.bat` khi chưa có `data/webdb` (cùng nhánh với lựa chọn [2]) | Tạo CSDL demo rồi chạy web | tạo trong 2,7 giây: 5 tài khoản, 50.032 sự kiện, 2 quy tắc, 3 sự cố, 3 bộ lọc, 1 token; web chạy cổng 5000 | Đạt |
| W4 | Đăng nhập bằng giao diện | admin, lan.nguyen, minh.tran | Gõ tên và mật khẩu demo, bấm Đăng nhập; đăng xuất | Vào trang Sự kiện, thanh bên hiện đúng vai trò; phiên của CSDL cũ không dùng được với CSDL mới | đạt cho cả 3 tài khoản; menu viewer/operator chỉ có Sự kiện, Dashboard, Cảnh báo | Đạt |
| W5 | CN1 Quản trị RocksDB | admin | Mở /admin/rocksdb; flush `default`, compact `idx_level`; CF không tồn tại | Bảng 12 CF, số tệp theo tầng; thao tác 200; CF sai 400 | 612.270 khóa ước tính, 29 SST; flush/compact 200; CF sai 400 | Đạt |
| W6 | CN2 Trình duyệt khóa | admin | Duyệt CF `default`, trang tiếp; duyệt CF `tokens` | Có giải mã khóa 12 byte; trang 2 tiếp nối; không lộ băm token | 50 khóa/trang, trang 2 tiếp nối; không có chuỗi băm 64 ký tự hex | Đạt |
| W7 | CN3 Dashboard | admin | Mở Dashboard; gọi API 6/24/72/168 giờ và 5 giờ | Biểu đồ cột chồng theo giờ; đủ số cột; 5 giờ bị từ chối | 6/24/72/168 cột; 5 giờ → 400; banner cảnh báo hiện | Đạt |
| W8 | CN4 Trace dạng dòng thời gian | admin | Mở /trace/DEMO-ORDER-001 và một trace không tồn tại | 7 bước có khoảng cách thời gian; trace sai 404 | 7 bước qua 6 nguồn, tổng 8 phút 30 giây; trace sai 404 | Đạt |
| W9 | CN5 Theo dõi trực tiếp | admin | Bật Theo dõi trực tiếp, chạy `gui_log_demo.bat` | Sự kiện mới tự hiện, không cần tải lại | trang báo "vừa nhận 4 sự kiện lúc 14:42:57" | Đạt |
| W10 | `gui_log_demo.bat` | ứng dụng ngoài | Bấm đúp tệp | Lần 1 ghi 4; lần 2 trùng 4, ghi 0 | Ghi mới 4 / trùng 0; lần 2 ghi mới 0 / trùng 4, cùng ID | Đạt |
| W11 | CN6 Quy tắc cảnh báo | admin | Tạo quy tắc ngưỡng 1 cho nguồn kt-windows, ngưỡng 0 (sai); Kiểm tra ngay; sửa; xóa | Tạo được, sai báo 400, phát sinh cảnh báo và hiện trên trang | tạo 201, ngưỡng 0 → 400, cảnh báo "KT windows" phát sinh và hiện ở banner; sửa 200, xóa 200 | Đạt |
| W12 | CN7 Token nguồn gửi | admin | Tạo token kt-windows → gửi log 2 lần → thu hồi → gửi lại | Gửi 201, lần 2 trùng; đếm số sự kiện; sau thu hồi 401 | 201; trùng 1, ghi 0; events_received 1; sau thu hồi 401 | Đạt |
| W13 | CN8 Cấu hình bảo trì | admin | Bấm Lưu cấu hình; Sao lưu ngay; Dọn theo mức; số bản giữ lại = 0 | Lưu được; tạo bản sao lưu; dọn theo mức; giá trị sai 400 | "Đã lưu cấu hình"; tạo backup-20261123-144120-…; xóa 5 DEBUG cũ; giá trị 0 → 400 | Đạt |
| W14 | CN9 Bộ lọc đã lưu | admin, minh.tran | Chọn "Lỗi thanh toán"; lưu và xóa bộ lọc mới (cả viewer) | Áp dụng ngay; mỗi người có bộ lọc riêng | bảng chỉ còn ERROR của payment-service; admin thấy 2 bộ lọc của mình; viewer lưu 201, xóa 200 | Đạt |
| W15 | CN10 Xuất CSV | admin, minh.tran | Gọi /api/export.csv?level=ERROR | Có BOM UTF-8, lọc đúng | 3 byte đầu EF BB BF; viewer 200 | Đạt |
| W16 | CN11 Sự cố | admin, lan.nguyen | Mở chi tiết lỗi → Đang xử lý + ghi chú; về Mới; Đã xử lý; bộ lọc "Chỉ lỗi chưa xử lý" | Lịch sử ghi người, giờ, ghi chú; về Mới bị từ chối; lỗi đã xử lý không còn trong bộ lọc | hộp chi tiết hiện lịch sử "admin: Mới → Đang xử lý · Kiem thu tren Windows"; về Mới 400; operator cập nhật 200 | Đạt |
| W17 | CN12 Tìm theo từ | admin | Từ "timeout" kiểu từ; "kiem" (không dấu); cụm 2 từ | Dùng chỉ mục cho 1 từ; cụm nhiều từ chuyển sang quét | `word-index`; "kiem" tìm ra "Kiem thu Windows…"; cụm 2 từ → `substring` | Đạt |
| W18 | Phân quyền viewer | minh.tran | Gọi 11 API quản trị/ghi; mở trang Cảnh báo | 403 cho mọi API quản trị, quy tắc, cập nhật sự cố; trang Cảnh báo không có form | 11/11 trả 403; không có nút Kiểm tra ngay và form thêm quy tắc | Đạt |
| W19 | Phân quyền operator | lan.nguyen | Gọi API RocksDB, token, bảo trì, quy tắc; cập nhật sự cố | Quản trị 403; sự cố 200 | 5 API quản trị 403; sự cố 200 | Đạt |
| W20 | `ldb_demo.sh` trên bản sao lưu mới | dòng lệnh | Chạy `scripts/ldb_demo.sh` với `ldb`/`sst_dump` 8.9.1 trên bản sao lưu vừa tạo | Đọc được 12 CF, bộ đếm, chỉ mục trace, bản ghi gốc, thuộc tính SST | đủ 6 bước, thoát mã 0; `sst_dump` đọc SST của `idx_word` (411.917 mục, LZ4) | Đạt |

Hai chỗ chưa gọn phát hiện trong lượt này và đã sửa (có test): header `Content-Type` của CSV bị lặp `charset=utf-8`; API `PUT /api/admin/maintenance` từ chối khi client gửi lại nguyên cấu hình vừa đọc (có hai trường chỉ-đọc `last_backup_ms`, `last_retention_ms`), nay các trường này được bỏ qua.

Lưu ý khi demo: `ldb_demo.bat` cần gói `rocksdb-tools` trong WSL (máy hiện chưa cài, tệp `.bat` báo "Hãy cài: sudo apt install rocksdb-tools"); mục W20 chạy cùng kịch bản trên máy Linux với cùng phiên bản 8.9.1.
