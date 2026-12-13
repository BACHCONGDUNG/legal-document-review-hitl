# Kết quả chạy nghiệm thu cục bộ

Bản ứng dụng: `474f74621d0cfbde0203906dd9397c27b6b3b5aa`. **3 ca PASS ở backend/API, 6 ca FAIL, 1 ca BLOCKED. Chưa nghiệm thu UI toàn luồng hoặc tính đúng pháp lý của lịch sử V1.** Không sửa logic ứng dụng, không sửa đáp án mong đợi để khớp kết quả.

## Phương pháp và phạm vi

Chạy API thật trong tiến trình bằng FastAPI TestClient, không cần mở cổng. `backend.demo` dùng runner cục bộ; `backend.shared_demo` dùng service thật với `settings={}` và fallback cục bộ. Không thay runner bằng đáp án giả, không dựng provider giả. Provider thiếu cấu hình được ghi rõ `REAL_SERVICE_CONFIGURATION_REQUIRED`. Script chặn socket ra ngoài, chỉ cho loopback phục vụ Windows asyncio; lượt hoàn tất không ghi nhận lần thử kết nối ra ngoài.

Để thực hiện tiền điều kiện thiếu V1/kho trống, harness thay riêng hàm nạp catalog bằng danh sách Candidate của các nguồn được ca cho phép. Đường dẫn/hash gắn file thật, số hiệu lấy từ bộ ca; không giả phản hồi lookup hoặc Linker. Đây là nghiệm thu với kho kiểm soát, không phải khảo sát độ bao phủ của kho sản xuất. `verify-correct` chỉ xác minh nhận dạng theo header/hash catalog, không chứng minh lịch sử pháp lý.

Các phản hồi HTTP nguyên bản nằm ở `evidence/`; `run.json` ghim SHA ứng dụng, Python, hash script và bộ ca. `results.csv` và `assessment.json` là kết quả chấm sau khi đối chiếu bằng chứng. Các trạng thái `execution: NOT_RUN` trong `cases.json` mô tả mẫu ca ban đầu; kết quả chạy hiện tại phải đọc ở `results.csv`, không dùng trường mẫu đó như lịch sử chạy. Đáp án pháp lý vẫn PENDING.

## Kết quả từng ca

| Ca | Kết quả | Quan sát |
| --- | --- | --- |
| AC-01 | FAIL | Nhận đúng Điều 10 nhưng before/after null; QUOTED_TARGET_MISMATCH vì đoạn trích bắt đầu bằng khoản 1 thay vì nhãn Điều 10. |
| AC-02 | FAIL | Nhận ADD nhưng chưa tạo Điều 19a; UNSUPPORTED_LOCATOR do có cả Điều 19a và Điều 19 trong chỉ dẫn. |
| AC-03 | FAIL | Chỉ tạo một mục AMEND cho lệnh hỗn hợp; không tách khoản 6,6a,6b; before/after null, UNSUPPORTED_LOCATOR. |
| AC-04 | FAIL | Chỉ tạo một mục AMEND; chưa tách REPEAL khoản 2; before/after null, UNSUPPORTED_LOCATOR. |
| AC-05 | FAIL | Giữ đủ ba chỉ dẫn nhưng cả ba UNSUPPORTED_LOCATOR; không tạo vị trí thay, before/after. |
| AC-06 | PASS | API nhận đúng 05/2011 và 22/2010; trạng thái NEEDS_CONFIRMATION/NEEDS_V1; giữ 20/17 chỉ dẫn. Đích có V1 tạo 5 text_diff; chỉ dẫn bãi bỏ Điều 7 của đích thiếu V1 được giữ. PASS giới hạn backend, không xác nhận UI/pháp lý. |
| AC-07 | BLOCKED | Kho rỗng: API vẫn nhận hai đích NEEDS_V1; không tạo before giả. Chưa kiểm thao tác người dùng bổ sung V1 và giữ S trên trình duyệt nên chưa đủ PASS toàn ca. /api/compare chỉ S trả 422; đây là endpoint cặp, không phải bằng chứng luồng nhận đích bị lỗi. |
| AC-08 | PASS | Kho chỉ có 100/2006: hai đích đều NEEDS_V1. verify-v1 từ chối bằng 422 V1_IDENTITY_MISMATCH; shared compare sai cặp FAILED, 37 OTHER_DOCUMENT, không before/after. PASS giới hạn backend. |
| AC-09 | PASS | API chỉ gom hai đích TT-BTP từ Điều 1/2; không thêm các nghị định ở phần Căn cứ. Có source_refs/quote/scope_quote. Không có kết luận tác động gián tiếp đã xác nhận. PASS giới hạn backend. |
| AC-10 | FAIL | Cả 37 mục của shared pair10 có effect_info=[]; phản hồi không trình bày mốc 15/04/2014 hay điều khoản chuyển tiếp như dữ liệu hiệu lực có bằng chứng. Không thấy tuyên bố V1 đã đúng lịch sử. |

## Khác biệt giữa hai demo

Demo cũ `backend.demo` trả HTTP 200 nhưng report FAILED: 16/16 chỉ dẫn case09 và 37/37 case10 đều chưa xác minh V1, không có text_diff. Đây không phải HTTP 200 đồng nghĩa thành công.

Demo dùng chung nhận dạng V1 qua header hoặc hash catalog (`shared_service.py:198`, `target_lookup.py:409`); chạy cùng nguồn cho PARTIAL, có 4/16 và 5/37 mục text_diff. Các chỉ dẫn còn lại được giữ kèm lý do. Không được từ kết quả demo cũ kết luận toàn bộ hệ thống không chạy được.

Bản sao V1 hiện có không cung cấp số hiệu theo mẫu `Số: ...` mà Linker demo cũ yêu cầu. Fallback catalog chỉ xác minh file thuộc bản đã đăng ký; không xác minh nó là phiên bản ngay trước S. Đây vừa là hạn chế nhận dạng của demo cũ vừa là giới hạn nguồn, không nên sửa bằng cách bỏ kiểm tra danh tính hoặc đoán theo tên file.

## Những phần cần sửa, theo thứ tự

- **ACC-01 — Thay toàn điều với nội dung trích bắt đầu bằng khoản.** `backend/app/document_processing/amendment_linker.py:220` yêu cầu nhãn nội dung mới bắt đầu bằng Điều khi sửa toàn điều. S09 thực tế chỉ trích hai khoản. Cần dùng phạm vi chỉ dẫn và bằng chứng của trích dẫn để xác minh phép thay toàn điều, không gắn nhầm thành sửa khoản 1, không bỏ kiểm tra nhãn chung cho mọi trường hợp.
- **ACC-02 — Tách đơn vị được thêm khỏi vị trí chèn.** `amendment_linker.py:201` đếm Điều 19a và Điều 19 thành nhiều đích. Cần mô hình ADD có đơn vị mới, nội dung mới và vị trí chèn sau Điều 19; không buộc đơn vị mới đã tồn tại trong V1. ADD hiện chưa được triển khai hoàn chỉnh, xem nhánh UNSUPPORTED_OPERATION tại dòng 212.
- **ACC-03 — Tách thao tác hỗn hợp.** `_operation` tại dòng 120 chọn một thao tác cho cả chỉ dẫn; phần định vị tại dòng 201 không xử lý danh sách khoản. Cần tách AMEND/ADD/REPEAL với cùng bằng chứng chỉ dẫn, định vị và nội dung tương ứng; giữ thao tác chưa hỗ trợ ở trạng thái chưa xử lý, không làm mất phần bãi bỏ/bổ sung. AC-03/04 chứng minh lỗi hiện tại; cần kiểm hồi quy cả các lệnh nhiều khoản khác.
- **ACC-04 — Thay cụm từ phạm vi toàn văn bản.** `PHRASE` tại dòng 19 chỉ nhận mẫu có “tại <vị trí>”; dòng 201 yêu cầu đúng một Điều. Cần nhận phạm vi văn bản từ câu dẫn, tìm các lần khớp có bằng chứng và phân biệt không khớp/khớp nhiều/không đủ phạm vi. Không dùng replace toàn bộ một cách mù quáng.
- **ACC-05 — Trích hiệu lực và điều khoản chuyển tiếp.** `amendment_linker.py:191` khởi tạo effect_info rỗng; lượt chạy không có dữ liệu hiệu lực có cấu trúc. Cần trích riêng từ S, gắn bằng chứng và giới hạn áp dụng; không biến mốc hiệu lực S thành xác nhận V1 đúng lịch sử.
- **ACC-06 — Hoàn tất nghiệm thu thao tác trên trình duyệt.** API lookup kho trống đã đạt phần nhận đích. Cần chạy UI: nộp S, thấy hai đích thiếu V1, bổ sung V1 đúng ở một đích, so sánh tiếp, kiểm S và đích còn lại không bị mất. `frontend/src/pages/demo.js:330–415` có đường thao tác này nhưng chưa chạy trình duyệt trong lượt này; không coi đọc code là PASS UI.

Ưu tiên ACC-01 trước để có một ca AMEND rõ ràng vượt qua, rồi ACC-02/03 và ACC-04; ACC-05 xử lý dữ liệu hiệu lực riêng. Không cần gọi provider để giải quyết các lỗi định vị/thao tác này. Chưa tự mở issue trên GitHub hoặc thay đổi main.

## Chạy lại

```powershell
& "$env:USERPROFILE\.venvs\hci-demo\Scripts\python.exe" .\data\acceptance\validate_sources.py
& "$env:USERPROFILE\.venvs\hci-demo\Scripts\python.exe" .\data\acceptance\run_local.py
```

Lệnh thứ hai ghi đè phản hồi trong `evidence/`. Phải chấm lại `results.csv` và `assessment.json` sau khi thay đổi ứng dụng; script không tự cấp PASS và không tự cập nhật bản chấm. Nguồn thay đổi checksum phải đối chiếu lại đáp án trước khi chạy. Không dùng 3/10 như độ chính xác chung vì các ca có phạm vi khác nhau và chưa kiểm UI/pháp lý.
