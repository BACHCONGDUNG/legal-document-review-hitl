# Phân tích thay đổi bằng LLM trên UI 8002

Nhánh `ducanh/llm_integration` dựa trên `main` tại `cb8344e8bc2e840ef391e3c0646940fb36d05ec3`.

## Cách tích hợp

Nộp S để xác định đích, chọn hoặc bổ sung V1 rồi chạy đối chiếu. Sau Parser, Linker, Text Diff và Context, backend gửi một mục của đúng đích tới LLM. Đầu vào chứa chỉ dẫn của S, nguyên văn trước và sau đã kiểm chứng, offset thay đổi và tối đa bốn đoạn ngữ cảnh có nguồn từ V1 hoặc tài liệu tham chiếu của đích. Với bổ sung và bãi bỏ, phía vắng mặt phải được Linker xác nhận. Với nội dung sau suy ra từ quy tắc thay cụm từ (`DERIVED`), luồng giữ Text Diff và yêu cầu review nguồn.

Điểm nối nội bộ chuẩn bị từ `AmendmentItem`, `TextDiffResult` và `EvidenceRef`. Ví dụ với `AMEND`, `before.quote` chứa “trong thời hạn 30 ngày”, `after.quote` chứa “trong thời hạn 15 ngày”, và `text_diff` giữ offset của phần đổi. Kết quả model đề xuất `{"kind":"CONTENT","points":[{"group":"TIME_QUANTITY","old":"30 ngày","new":"15 ngày"}]}`. Ứng dụng xác minh từng cụm khớp nguyên văn với phía tương ứng và ít nhất một cụm chạm vùng Text Diff. Backend sinh ID, lời giải thích và bằng chứng `document_id`/`source_refs` từ tài liệu đã đọc. Mỗi mục xuất qua `SemanticDiffResult`, `ScoringResult` và cảnh báo theo `amendment_id` trong `target.report` hiện có. Schema và đường dẫn API giữ nguyên.

Các chiều phân tích gồm chủ thể/đối tượng, quyền/nghĩa vụ/hành vi, điều kiện/ngoại lệ, thời hạn/số lượng, thủ tục/thẩm quyền, hậu quả/chế tài, định nghĩa/dẫn chiếu và phạm vi/chuyển tiếp. Model đề xuất phân loại và chọn đoạn nguồn. Lời giải thích dùng mẫu câu với chính các đoạn đã xác minh. `CONTENT`, `WORDING` và `REVIEW` thể hiện ba kết quả khác nhau. Mọi nhận định từ model đều cần review. Scorer giữ rubric hiện có. Đề xuất chỉ đổi diễn đạt có `LOW` kèm cờ cần review. Đề xuất thay đổi nội dung chưa được review giữ mức tác động chưa xác định, kể cả ADD/REPEAL. Lỗi model giữ Text Diff, nguồn và kết luận quy tắc nếu có.

Điểm nối dành cho Nam là các `EvidenceRef` có `document_id`, `source_refs` và `quote` của đích. Khi dùng thêm thuộc tính hoặc quan hệ KG, cần thống nhất hợp đồng định danh và kiểm tra lại nguồn trước khi đưa vào Context. Cạnh KG có thể giúp tìm đoạn nguồn. Kết luận hiệu lực hoặc tác động gián tiếp vẫn cần căn cứ riêng. Dũng và Đức Anh kiểm tra điểm nối này cùng luồng UI và dữ liệu trước khi merge.

## Cấu hình và chạy

```powershell
Copy-Item deploy/lightrag/semantic-llm.env.example deploy/lightrag/.env.semantic-llm
python -m backend.shared_demo --host 127.0.0.1 --port 8002 --provider-env-file deploy/lightrag/.env.semantic-llm
```

- `local` chạy quy tắc hiện có và là mặc định khi chưa cấu hình.
- `mock` chạy mô phỏng có nhãn trên UI, cho phép thử luồng nộp S và xem báo cáo mà không cần API key.
- `live` dùng `HCI_SEMANTIC_PROVIDER=groq` hoặc `openai` với model hỗ trợ JSON mode. Đặt model và khóa trong `.env.semantic-llm` được Git bỏ qua hoặc trong môi trường tiến trình máy chủ. Cấu hình LightRAG và cấu hình phân tích ý nghĩa độc lập. Dữ liệu trích theo đích được gửi tới provider đã chọn ở chế độ `live`.

Mặc định tối đa bốn lượt gọi cho một lần đối chiếu đích, tối đa 25 giây cho giai đoạn gọi model, 10 giây cho một lượt, 10.000 byte UTF-8 cho nội dung prompt và 700 token đầu ra. Lượt gọi giữ ba giây cuối của deadline chung cho xử lý cục bộ. Gửi một POST mỗi mục, không retry tự động. Input vượt giới hạn được cảnh báo thay vì cắt mất nguồn. Lỗi cấu hình, timeout, quota, giới hạn đầu vào/đầu ra, JSON sai và trích dẫn sai có mã ổn định theo mục. Payload, key và body lỗi provider không xuất hiện trong log hay báo cáo.

```powershell
python -m unittest test.context_suite.test_llm_semantic test.context_suite.test_s_analysis test.context_suite.test_shared_demo test.context_suite.test_context test.handoff_suite.test_semantic_scorer_delivery test.demo_suite.test_atomic_amendments -q
python -m playwright install ffmpeg
python -m test.ci.llm_web_demo --channel msedge --output runtime/lightrag/llm-web-smoke
```

Script quay Edge trên cổng 8002 bằng fixture DOCX giả định và ghi checksum dữ liệu cùng báo cáo JSON. Có thể truyền `--provider-env-file deploy/lightrag/.env.semantic-llm` để chạy cùng luồng qua provider thật khi đã chốt dữ liệu và cấu hình.
