# Chạy LightRAG cho HCI

Chạy các lệnh PowerShell từ thư mục gốc của repo. Bật Docker Desktop và dùng Python 3.12. Lệnh `docker info` cần kết nối được với Docker Engine.

## Demo web

```powershell
python -m pip install -r requirements-demo.txt
docker build -t hci-lightrag:28ff1b05 'https://github.com/HKUDS/LightRAG.git#28ff1b05f2ac3f3e6fa14dd2cd33656579bd0c9c'
Copy-Item -LiteralPath deploy/lightrag/context-provider.env.example -Destination deploy/lightrag/.env.groq-jina
```

Điền `GROQ_API_KEY` và `JINA_API_KEY` vào tệp `.env.groq-jina` trên máy chạy. Tệp này được Git bỏ qua. Chọn model và số chiều embedding phù hợp với tài khoản. Bản mẫu dùng Groq để trích xuất và Jina để tạo embedding.

```powershell
python -m backend.shared_demo --provider-env-file deploy/lightrag/.env.groq-jina --check-providers
python -m backend.shared_demo --provider-env-file deploy/lightrag/.env.groq-jina --host 127.0.0.1 --port 8002
```

Mở [demo HCI](http://127.0.0.1:8002). Nạp S của ca Ngân hàng rồi chọn **Tìm văn bản gốc** để thử đối chiếu. Mục **Index metadata thật** dùng hai bản ghi mẫu và cho thử truy xuất khi trạng thái là `READY`. Hai thao tác dùng các container riêng. Khi kết thúc, dừng web bằng Ctrl+C để backend dọn container của phiên.

Kho 2.669 DOCX có tại `data/legal-dataset-study/data/lightrag/`. Demo hiện dùng hai bản ghi metadata và Context của từng lượt đối chiếu. Xem [luồng web và API](../../docs/shared-web-demo.md) để biết cách đọc bằng chứng và trạng thái.

## Kiểm thử Context với dữ liệu mô phỏng

```powershell
python -m unittest discover -s test/context_suite -v
python -m backend.context_cli --mode contract --input test/fixtures/context_cases/synthetic_civil.json --output runtime/lightrag/context-contract.json
```

Chế độ `contract` dùng dữ liệu giả định và HTTP mô phỏng. Xem [hướng dẫn CLI chạy thật](../../docs/context-handoff.md#chạy-lightrag-thật) để kiểm chứng riêng một ca qua Docker.

## Server Compose riêng

Để chạy một server cố định cho client HCI, sao chép `.env.example` thành `.env`, điền các khóa, cấu hình nhà cung cấp và workspace. Compose dùng project `hci-lightrag`, volume theo project và cổng loopback `9622`.

```powershell
Copy-Item -LiteralPath deploy/lightrag/.env.example -Destination deploy/lightrag/.env
docker compose --env-file deploy/lightrag/.env -f deploy/lightrag/compose.yaml up -d --build
docker compose --env-file deploy/lightrag/.env -f deploy/lightrag/compose.yaml logs --tail 50 lightrag
```

Khi kiểm tra client, đặt biến `HCI_LIGHTRAG_URL`, `HCI_LIGHTRAG_WORKSPACE` và `HCI_LIGHTRAG_API_KEY` theo [mẫu backend](../../backend/.env.lightrag.example).

```powershell
docker compose --env-file deploy/lightrag/.env -f deploy/lightrag/compose.yaml down
```

## Nạp kho DOCX theo batch và tiếp tục sau khi dừng

`backend.corpus_cli` xử lý thư mục DOCX đệ quy. Mỗi tệp được định danh bằng đường dẫn tương đối ổn định; phiên bản là SHA-256 nội dung; vị trí nguồn là `block:N`. Manifest và ledger nằm dưới `runtime/lightrag/corpus-jobs/` (được Git bỏ qua), lưu trạng thái từng tệp và các batch đã được LightRAG xác nhận. Tệp đã hoàn tất được bỏ qua khi chạy lại cùng snapshot, workspace và kích thước batch. Nếu nội dung corpus đổi, lệnh từ chối tái dùng manifest cũ.

Giữ Compose workspace và volume để dữ liệu đã index còn sau khi khởi động lại container. Dùng server/workspace riêng và rỗng cho corpus này; không trỏ CLI vào kho demo đang dùng. `WORKSPACE` và `LIGHTRAG_API_KEY` trong `deploy/lightrag/.env` phải khớp `HCI_LIGHTRAG_WORKSPACE` và `HCI_LIGHTRAG_API_KEY` của tiến trình CLI. Lập chỉ mục gửi văn bản corpus tới provider/model đã chọn và có thể tiêu thụ quota hoặc phát sinh phí. Không chạy `down -v` khi còn cần dữ liệu đã nạp.

```powershell
$env:HCI_LIGHTRAG_URL = 'http://127.0.0.1:9622'
$env:HCI_LIGHTRAG_WORKSPACE = 'hci_civil_corpus'
$env:HCI_LIGHTRAG_API_KEY = '<cùng khóa server trong deploy/lightrag/.env>'
$env:HCI_LIGHTRAG_MAX_CHUNKS = '100'
$env:HCI_LIGHTRAG_PROVIDER_LABEL = 'OpenAI'
$env:HCI_LIGHTRAG_MODEL_LABEL = '<tên model đã cấu hình>'
python -m backend.corpus_cli --root data/legal-dataset-study/data/lightrag `
  --batch-size 100 --budget 86400 `
  --query 'Tìm các văn bản có quy định về nghĩa vụ lưu trữ hồ sơ'
```

Chạy lại đúng lệnh với cùng workspace, root, manifest và batch size để tiếp tục các tệp/batch còn thiếu. `--query` là tùy chọn; báo cáo chỉ coi retrieval được xác minh khi kết quả trỏ tới source ID đã index và nội dung trích dẫn khớp nguyên văn với block DOCX. `distinct_documents` và `distinct_batches` trong báo cáo cho biết kết quả đã phủ bao nhiêu văn bản và batch.

Không tự retry một POST nếu mất xác nhận. Ledger đánh dấu `INDEX_SUBMISSION_UNCERTAIN` và dừng để tránh nạp trùng; cần kiểm tra trạng thái server trước khi quyết định dùng workspace mới. Tệp lỗi parser/chunk được đếm riêng, không tính vào số đã index. Báo cáo không đưa API key vào đầu ra.

Kiểm thử hợp đồng dùng mock không thay cho nghiệm thu provider thật. Ghi snapshot ID, commit code, commit upstream, nhãn provider/model, tổng tệp, số tệp index thành công/lỗi/bỏ qua, số đoạn, câu hỏi, trích dẫn đã kiểm tra và giới hạn còn lại.

Xem [hướng dẫn chạy pilot đồ thị DOCX](../../docs/document-graph-pilot.md).
