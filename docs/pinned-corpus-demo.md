# Kho → đồ thị → truy xuất → báo cáo theo đích

Demo này dùng một tập DOCX/CSV đã chốt và chỉ mục các đoạn đã chọn. Provider dùng cấu hình máy chủ của HCI. Không đổi architecture hay schema ComparisonReport. Thông tin truy xuất đi kèm báo cáo cấp S vẫn là sidecar; adapter chuẩn hóa ID về v1/s trước khi đưa ngữ cảnh vào bước phân tích.

## Chuẩn bị và chạy từ checkout mới

Cài requirements-demo.txt, Docker và image LightRAG theo deploy/lightrag/compose.yaml. Chuẩn bị cấu hình provider theo deploy/lightrag/context-provider.env.example; file thật nằm ngoài Git. Không gửi key qua trình duyệt.

```powershell
python -m backend.pinned_demo --prepare-sample runtime/lightrag/pinned-sample
python -m backend.pinned_demo --sample-dir runtime/lightrag/pinned-sample/sample-repo --selection-file runtime/lightrag/pinned-sample/selection.json --provider-env-file <file-env-cua-ban> --port 8005
```

Lệnh đầu chỉ sao chép bốn DOCX ID 26170, 56666, 159372, 147004 đã có trong repo, tạo CSV riêng và selection chứa hash cùng block. Không tải mạng hoặc sửa kho gốc. Thư mục đích phải mới; không ghi đè lượt cũ.

Lệnh sau tạo container/workspace riêng, index các đoạn chọn, ghi manifest nguồn và chỉ mở web sau READY. Groq–Jina dùng cùng bộ ngân sách/relay của demo hiện tại. Khi thoát có dọn đúng container của phiên. Không dùng manifest lịch sử để khẳng định server còn chạy. Nếu lần trước bị dừng cưỡng bức, kiểm tra container của phiên đó trước khi chạy lại.

Mẫu chỉ index bốn block, không phải toàn văn/toàn kho. Với selection khác, chọn các block có nội dung trả lời và giữ giới hạn độ dài; vượt giới hạn sẽ báo lỗi, không cắt ngầm. Không coi đủ bốn ID là đủ chất lượng truy xuất.

## Kiểm tra trên web

1. Chọn nút 99/2022/NĐ-CP, mở bằng chứng quanh nút, bấm truy xuất ngữ cảnh rồi mở đoạn nguồn. Hiển thị ID, đường dẫn tương đối, source_refs và hash.
2. Nộp 08_2014_TT-BTP-56666.docx làm S. Với đích 05/2011/TT-BTP, chọn 05_2011_TT-BTP-26170.docx có nhãn khớp snapshot. Cùng số hiệu chưa đủ để coi là cùng file.
3. Báo cáo đích có trước–sau, phần ngữ cảnh và nút xác minh lại nguồn. Nguồn kho chỉ gán sang ID v1/s/reference của báo cáo khi hash khớp. Các nguồn chưa được nộp kèm không tự trở thành bằng chứng của ComparisonReport.
4. Nhãn khớp snapshot chỉ chứng minh đúng file đã index; không xác minh đây là phiên bản lịch sử phù hợp ngày S có hiệu lực.

Mỗi lần query/mở nguồn đọc lại snapshot. CSV/DOCX đổi hoặc hash sai thì chặn nguồn cũ. Một văn bản có nhiều block được ánh xạ riêng theo ID, source_refs và hash quote. Chỉ mục này chỉ đọc qua web; không thêm dữ liệu bằng endpoint index.

## Tắt truy xuất

```powershell
python -m backend.pinned_demo --sample-dir runtime/lightrag/pinned-sample/sample-repo --disable-retrieval --port 8005
```

Không cần Docker/provider. Vẫn nộp S, chọn V1 và xem trước–sau. Giao diện thông báo chưa truy xuất ngữ cảnh; không gắn bằng chứng giả. Dừng phiên đang dùng cổng trước khi chạy chế độ khác.

## Xuất xứ khác với độ liên quan

`source_verified`/`VERIFIED_FOR_SCOPE` xác nhận nguồn thuộc snapshot và trích dẫn khớp nguyên văn. `relevance_status=NOT_ASSESSED` nghĩa là chưa xác nhận nguồn trả lời đúng câu hỏi. Kết quả là ứng viên ngữ cảnh, không chứng minh tác động pháp lý. Báo cáo giữ cảnh báo cần rà soát và PARTIAL khi chỉ có phạm vi chọn block.

Độ liên quan của kết quả cần được đánh giá bằng bộ câu hỏi có nhãn và provider của HCI. Kiểm thử HTTP mô phỏng chỉ xác nhận điểm nối và kiểm tra nguồn.

Đồ thị một văn bản/một nút của dự án và đồ thị thực thể bên trong LightRAG là hai biểu diễn khác nhau. CLI không tự tạo cạnh ngữ nghĩa mới. Có thể nạp semantic cases đã được kiểm chứng qua --semantic-cases-file; chưa nghiệm thu chuỗi tác động gián tiếp S → V1 → B. Semantic diff vẫn dùng baseline hiện tại.

## LLM trong luồng dùng snapshot

Tệp truyền qua `--provider-env-file` có thể chứa đồng thời cấu hình LightRAG và các biến `HCI_SEMANTIC_*` theo [hướng dẫn LLM](llm-integration.md). `make_app(..., settings=...)` và dịch vụ pinned truyền cùng semantic model vào runner sau bước Context. Mặc định `local` giữ phân tích quy tắc. Chế độ `mock` dùng để kiểm tra điểm nối, chế độ `live` gọi provider đã cấu hình. `--disable-retrieval` vẫn giữ cấu hình semantic model và báo trạng thái chưa truy xuất.

## Kiểm thử tái lập

```powershell
python -m unittest test.context_suite.test_pinned_corpus test.context_suite.test_pinned_demo -v
python -m test.ci.pinned_web_smoke
# Nếu dùng Edge trên máy Windows:
python -m test.ci.pinned_web_smoke --channel msedge
python -m test.ci.pinned_web_smoke --channel msedge --semantic-mode mock --output-dir runtime/lightrag/pinned-llm-contract
```

Browser contract test chạy API/UI thật với retrieval double ghi rõ trong summary. Kiểm tra bật/tắt, trước–sau, mở đúng nguồn và gỡ xác minh cũ khi snapshot đổi. Không gọi provider, không chứng minh chất lượng model. Lượt LightRAG thật trước đây được báo cáo riêng; không cộng contract test vào kết quả retrieval thật.

## Đối chiếu dữ liệu đầu vào

Đối chiếu byte SHA-256 ngày 11/12/2026 trên 12 DOCX cần kiểm tra. Tất cả khớp manifest, giữ nguyên file và CSV HCI.

| ID | SHA-256 DOCX | Kết quả |
| --- | --- | --- |
| 171299 | `37f64de469272c19f70bc81e0f5f8334e58a9ec209c813e1a39aeea52dc739b3` | Khớp |
| 128926 | `6e15139b81865dee7869d015dc4d953da1d9a106214ce74b0cbeb68f6f75e31e` | Khớp |
| 138470 | `2d14cffb8b83cd112042c60ad6b99bc229ebc92edb9798bddbda44d44bafd7ba` | Khớp |
| 174366 | `31756a3a8a6f7424fb20b29eac626933ce7407d992e3e4468e6c11dc2c9efb0d` | Khớp |
| bbcde560-5353-11f1-b312-a130b2d24eaf | `c2797af2e43792188fa176f15b49a56f88abec562aa7f46a145ea030d3a9cfe9` | Khớp |
| 127706 | `98df71e2b37fa8b468bc0306e8d84211ae1fe5b7bd80e8f01cc665a23612c456` | Khớp |
| 165018 | `c55b456aa89adc9bdc065a4bde0d02fb58a997a49efb674060e92397b372dfd8` | Khớp |
| 170350 | `d34ed6975411e5056f7d355593fa7fa4eeaf9a148ec3a4e72fa71f3c8364ab4e` | Khớp |
| 118459 | `7490b23d8179504cede1a54c501ea49b2dcd75c1bdc7c95055d04ed2b36d76c4` | Khớp |
| 136337 | `8eb571dd0ece496220632ac53100c31c91d704d6f6c7e7069c34bf74af9a3cb2` | Khớp |
| 147838 | `b43ccc9f814a9714194a0a42fa2a58402b498eff6e4b4d2253590b3aef175f94` | Khớp |
| 98397 | `9912d1a6611bc9caebe0b3f9bc0fe2e5b1dbfb14046b90bbdbf96c1ac5902539` | Khớp |
