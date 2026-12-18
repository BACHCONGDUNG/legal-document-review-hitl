# Phân tích thay đổi bằng LLM trên UI 8002

Nhánh `ducanh/llm_integration` dựa trên `main` tại `cb8344e8bc2e840ef391e3c0646940fb36d05ec3`.

## Cách tích hợp

Nộp S để xác định đích, chọn hoặc bổ sung V1 rồi chạy đối chiếu. Sau Parser, Linker, Text Diff và Context, backend gửi một mục của đúng đích tới LLM. Đầu vào chứa chỉ dẫn của S, nguyên văn trước và sau đã kiểm chứng, offset thay đổi và tối đa bốn đoạn ngữ cảnh có nguồn từ V1 hoặc tài liệu tham chiếu của đích. Với bổ sung và bãi bỏ, phía vắng mặt phải được Linker xác nhận. Với nội dung sau suy ra từ quy tắc thay cụm từ (`DERIVED`), luồng giữ Text Diff và yêu cầu review nguồn.

Điểm nối nội bộ chuẩn bị từ `AmendmentItem`, `TextDiffResult` và `EvidenceRef`. Ví dụ với `AMEND`, `before.quote` chứa “trong thời hạn 30 ngày”, `after.quote` chứa “trong thời hạn 15 ngày”, và `text_diff` giữ offset của phần đổi. Kết quả model đề xuất `{"kind":"CONTENT","points":[{"group":"TIME_QUANTITY","old":"30 ngày","new":"15 ngày","explanation":"Chủ thể có ít thời gian hơn để thực hiện nghĩa vụ trong đoạn.","context_indices":[]}]}`. Ứng dụng xác minh từng cụm khớp nguyên văn với phía tương ứng và ánh xạ từng điểm đến vùng Text Diff được bao phủ. Backend sinh ID và bằng chứng `document_id`/`source_refs` từ tài liệu đã đọc. Mỗi mục xuất qua `SemanticDiffResult`, `ScoringResult` và cảnh báo theo `amendment_id` trong `target.report` hiện có. Đường dẫn API giữ nguyên, schema chỉ thêm trường tùy chọn.

Các chiều phân tích gồm chủ thể/đối tượng, quyền/nghĩa vụ/hành vi, điều kiện/ngoại lệ, thời hạn/số lượng, thủ tục/thẩm quyền, hậu quả/chế tài, định nghĩa/dẫn chiếu và phạm vi/chuyển tiếp. Mỗi điểm trả `explanation` (hệ quả cụ thể và giới hạn) và `context_indices` (chỉ số từ 0 trong `context_evidence`, hoặc `[]`). Backend nối các chỉ số về đúng `EvidenceRef` đã gửi, loại tham chiếu ngoài danh sách và kiểm tra trích dẫn số Điều/Khoản/Điểm theo nguồn của điểm. Kiểm tra nguồn không xác nhận suy luận pháp lý, nên giải thích luôn hiển thị là đề xuất cần review.

`SemanticDiffResult.coverage` là trường tùy chọn, giữ tương thích với báo cáo cũ. Text Diff vẫn giữ nguyên văn bản và offset. Các vùng thay đổi dài được chia thành phần tối đa 280 ký tự mỗi phía, ưu tiên ranh giới khoảng trắng hoặc dòng. `regions` ghi mã phần ổn định (`r1.1`...), chỉ số Text Diff gốc và offset tuyệt đối. Model chọn `region_ids`, backend tự lấy nguyên văn từ S/V1 đã xác minh; các phần của một thay thế dài cùng thuộc chỉ dẫn gốc, không suy ra căn chỉnh pháp lý riêng. Từng nhận định được kiểm tra độc lập, `rejected_points` ghi lỗi an toàn của nhận định bị loại. `text_diff_indices` ghi các vùng gốc được phủ đủ bởi hợp các phần đã chọn; `unexplained_indices` giữ vùng chưa phủ đủ. UI hiển thị cả phần đã liên kết bằng chứng và phần còn cần review. Báo cáo cũ không có `regions` vẫn được đọc theo hợp đồng cũ. `WORDING` chỉ được chấp nhận nếu phủ hết vùng và toàn bộ mục tương đương theo danh sách phép sửa đã xác minh (sửa chính tả cụ thể và hai cách ghi hạn chót đã hỗ trợ). Mọi khác biệt khác, kể cả chủ thể, quyền/nghĩa vụ, phủ định, điều kiện, ngoại lệ, toán tử kết hợp và số lượng, đều giữ mức tác động chưa xác định. Lỗi model giữ Text Diff, nguồn và kết luận quy tắc nếu có. `DERIVED` có cảnh báo riêng `LLM_DERIVED_UNSUPPORTED`.

Điểm nối dành cho Nam là các `EvidenceRef` có `document_id`, `source_refs` và `quote` của đích. Khi dùng thêm thuộc tính hoặc quan hệ KG, cần thống nhất hợp đồng định danh và kiểm tra lại nguồn trước khi đưa vào Context. Cạnh KG có thể giúp tìm đoạn nguồn. Kết luận hiệu lực hoặc tác động gián tiếp vẫn cần căn cứ riêng. Dũng và Đức Anh kiểm tra điểm nối này cùng luồng UI và dữ liệu trước khi merge.

## Cấu hình và chạy

```powershell
Copy-Item deploy/lightrag/semantic-llm.env.example deploy/lightrag/.env.semantic-llm
python -m backend.shared_demo --host 127.0.0.1 --port 8002 --provider-env-file deploy/lightrag/.env.semantic-llm
```

- `local` chạy quy tắc hiện có và là mặc định khi chưa cấu hình.
- `mock` chạy mô phỏng có nhãn trên UI, cho phép thử luồng nộp S và xem báo cáo mà không cần API key.
- `live` dùng `HCI_SEMANTIC_PROVIDER=groq` hoặc `openai` với model hỗ trợ JSON mode. Đặt model và khóa trong `.env.semantic-llm` được Git bỏ qua hoặc trong môi trường tiến trình máy chủ. Cấu hình LightRAG và cấu hình phân tích ý nghĩa độc lập. Dữ liệu trích theo đích được gửi tới provider đã chọn ở chế độ `live`.

Sau khi Text Diff và Context được chuẩn bị cho cả đích, backend chọn các mục có thay đổi và bằng chứng hợp lệ theo thứ tự ưu tiên. Mặc định `HCI_SEMANTIC_MAX_CALLS=100` (1–200), `HCI_SEMANTIC_WORKERS=3` (1–8), `HCI_SEMANTIC_TIMEOUT_SECONDS=60` (1–60), `HCI_SEMANTIC_MAX_RETRIES=6` (0–30), `HCI_SEMANTIC_INPUT_BYTES=16000` (2.500–16.000) và `HCI_SEMANTIC_OUTPUT_TOKENS=1200` (200–1.200). Số lượt gọi thực tế phụ thuộc số mục đủ điều kiện; mục thiếu nguồn hoặc không có vùng đổi không chiếm lượt gọi. Thời gian lô dựa trên số nhóm chạy đồng thời và timeout từng lượt, giới hạn bởi deadline chung `LEGAL_DEADLINE_SECONDS` (mặc định 900 giây, đặt trong môi trường tiến trình). Các báo cáo giữ nguyên schema. UI có thể đọc tiến độ qua endpoint riêng theo mã lượt chạy ngẫu nhiên, không chứa văn bản hay khóa. Lượt chính được xử lý trước; nếu còn ngân sách, chỉ thử lại tối đa một lần trên các mục timeout, sai định dạng, sai nguồn hoặc lỗi kết nối/provider tạm thời, không thử lại mục đã có nhận định hợp lệ. Tổng lượt HTTP trực tiếp không vượt `MAX_CALLS` (mỗi lượt trực tiếp chỉ gửi một request). Cảnh báo theo mục ghi thời gian, kích thước input và mã nguyên nhân an toàn như `ENVELOPE_SCHEMA`, `INVALID_JSON`, `POINT_SCHEMA`, `UNKNOWN_OR_DUPLICATE_REGION_ID`, `QUOTE_NOT_UNIQUE`, `REQUEST_DEADLINE`; khi thử lại ghi cả hai kết quả. Kết quả và cảnh báo gắn theo ID thao tác, giữ thứ tự báo cáo. Lỗi từng mục giữ Text Diff; các mục còn lại tiếp tục chạy. UI báo số mục đã xử lý, độ bao phủ đầy đủ/một phần và số mục chưa có giải thích được xác minh. Trong lúc chờ, thanh tiến độ hiển thị số mục đã xử lý, số có kết quả và số mục đủ điều kiện. Thống kê cuối lượt dựa trên báo cáo. Payload, key và body lỗi provider không xuất hiện trong log hoặc báo cáo.

```powershell
python -m unittest test.context_suite.test_llm_semantic test.context_suite.test_s_analysis test.context_suite.test_shared_demo test.context_suite.test_context test.handoff_suite.test_semantic_scorer_delivery test.demo_suite.test_atomic_amendments -q
python -m playwright install ffmpeg
python -m test.ci.llm_web_demo --channel msedge --output runtime/lightrag/llm-web-smoke
```

Script quay Edge trên cổng 8002 bằng fixture DOCX giả định và ghi checksum dữ liệu cùng báo cáo JSON. Có thể truyền `--provider-env-file deploy/lightrag/.env.semantic-llm` để chạy cùng luồng qua provider thật khi đã chốt dữ liệu và cấu hình.

## Báo cáo bàn giao ngày 11/12/2026

### Video UI 8002

Video ghi lại commit triển khai `cefddfb66559eada7f5b4a3fc56ecdc0e439a358`. Trình tự là nộp S, tìm hai đích, chọn file V1 cho từng đích, mở giải thích và bằng chứng của thay đổi **30 → 15 ngày**, sau đó xem đích thứ hai có Text Diff và trạng thái **cần kiểm tra**. Chế độ trong video là `LLM_MOCK`. Tệp `llm-mock-ui-8002.webm` được bàn giao riêng. Link xem chung sẽ được bổ sung khi nhóm có nơi lưu video.

Fixture giả định được tạo bởi `source_docx()` trong kiểm thử. S sửa hai đích `91/2090/NĐ-CP` và `92/2090/NĐ-CP`. SHA-256 của các tệp trong lượt quay:

| Tệp | SHA-256 |
| --- | --- |
| `s-synthetic.docx` | `9f8912211c99dd4b46520e59cdf94c89d18ab8f9d65ac272acd6c4bf2d3c35de` |
| `v1-91-synthetic.docx` | `699d7be049db0dee62a726a194e0746cab3816ac3fe7cfe85433958267c82733` |
| `v1-92-synthetic.docx` | `82d2fa7e0ae865eb34f806bdf1c03b100e3f7e245bdfcd45f70ce1ffb356db2b` |

### Kết quả từng ca

Lệnh kiểm thử trong phần cấu hình chạy **62 test, tất cả đạt**. Luồng Playwright qua UI 8002 cũng hoàn tất và tạo được video.

| Ca | Kết quả quan sát | Cách chạy |
| --- | --- | --- |
| Sửa thời hạn từ 30 thành 15 ngày | `TIME_QUANTITY`, có trích V1 và S, mức tác động chưa xác định | Mock trên UI 8002 |
| Thay điều kiện lập biên bản | Kiểm thử hợp đồng nhận đúng `CONDITIONS_EXCEPTIONS` với hai đoạn nguồn. Trên UI, mock trả cần review và giữ Text Diff | Phản hồi model giả lập, mock trên UI 8002 |
| Bổ sung Điều 2a | Phía trước vắng mặt, căn cứ từ chỉ dẫn và nội dung bổ sung của S, mức tác động chưa xác định | Mock qua pipeline DOCX |
| Bãi bỏ khoản 1 | Giữ nguyên văn V1 và chỉ dẫn S, phía sau vắng mặt, mức tác động chưa xác định | Mock qua pipeline DOCX |
| Sửa chính tả `thởi hạn` → `thời hạn` | Đề xuất chỉ đổi diễn đạt, `LOW` theo rubric, giữ cờ cần review | Mock qua pipeline DOCX |
| Nội dung sau chỉ suy ra từ chỉ dẫn | `LLM_NEEDS_SOURCE`, còn Text Diff, cần review căn cứ | Mock qua pipeline DOCX |
| S sửa hai đích, provider bị lỗi ở đích thứ hai | Mỗi đích nhận đúng file V1. Lỗi `429` ở đích thứ hai giữ Text Diff và báo cáo của đích thứ nhất | API cấp S với provider giả lập |
| JSON sai, trích bịa, trích vùng không đổi, thiếu cấu hình hoặc timeout | Trả cảnh báo theo từng mục và giữ đối chiếu cục bộ | Kiểm thử hợp đồng |

### Nghiệm thu còn lại

#### Chạy lại live trên PR #15

Đã chạy lại một lượt trên UI 8002 với Groq `openai/gpt-oss-20b`, commit ứng dụng `a345a46`. Cả hai đích trả `LLM_LIVE_RESULT`. Đích 91/2090/NĐ-CP nhận đúng `TIME_QUANTITY` (30 → 15 ngày), phủ 1/1 vùng. Bản sửa có quy tắc kiểm tra toàn cặp và sửa phân loại `WORDING` hoặc `REVIEW` sai khi nguồn chỉ thay số ngày. Đích 92/2090/NĐ-CP nhận ra điều kiện hồ sơ đầy đủ, phủ 4/4 vùng, gắn nhóm quyền/nghĩa vụ. Cả hai giữ cờ cần review. Nhận định rằng việc rút ngắn hạn sẽ tăng tốc xử lý hồ sơ là suy luận của model, chưa được đoạn nguồn xác nhận.

Dữ liệu là fixture giả định `source_docx()` trong `test_llm_semantic.py`. SHA-256 của S là `0400700aca1985d331bb19c484758486340e3b1898c091ecb7f2ad1475dfac8d`. Báo cáo JSON chứa thêm SHA-256 của hai V1 và trích dẫn từng đích. Báo cáo JSON và video live được bàn giao riêng, không đính kèm vào Git. Bộ test LLM chạy 8/8 đạt. Cần Dũng review lại kết quả và bổ sung link video trên Coreach khi có nơi lưu chung.

- Theo [review PR #15](https://github.com/BACHCONGDUNG/legal-document-review-hitl/pull/15), bổ sung ca kết hợp lỗi chính tả với đổi thời hạn, ca model chỉ xử lý một vùng, ca có dẫn nguồn ngữ cảnh, chỉ số nguồn sai và căn cứ ngoài nguồn. Video mock được giữ riêng để bàn giao. Cập nhật báo cáo Coreach bằng link PR và link video live sau khi nhóm có nơi lưu video.

- Chốt model và bộ ca nhỏ với nhóm. Chạy `live`, lưu provider/model, SHA, phiên bản DOCX, kết quả và căn cứ từng ca. Hiện máy thiếu cấu hình và khóa provider cho lượt chạy này, nên mục nghiệm thu `live` và video `live` còn mở.
- Dũng và Đức Anh đối chiếu đúng đích, đúng nguồn, tiêu chí chấm tác động và cách trình bày trên UI. Nam kiểm tra hợp đồng định danh/vị trí cho thuộc tính và quan hệ KG trước khi cung cấp thêm ngữ cảnh.
- Các nhận định ngữ nghĩa là đề xuất cần review. Báo cáo hiện xác nhận được luồng chạy, nguồn trích và cách xử lý thiếu dữ liệu hoặc lỗi. Chất lượng diễn giải của model thật và độ bao phủ trên văn bản thật cần đánh giá trong lượt kế tiếp.
