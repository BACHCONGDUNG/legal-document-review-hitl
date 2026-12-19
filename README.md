# LENS — Legal Evidence Navigation System

**Hệ thống hỗ trợ phân tích và rà soát thay đổi văn bản pháp luật dân sự**

Học phần Tương tác Người – Máy (2627I_INT2041_1) · Nhóm 6

## 1. Giới thiệu dự án

LENS hỗ trợ luật sư, người làm pháp chế và người nghiên cứu luật rà soát văn bản quy phạm pháp luật tiếng Việt. Hệ thống xác định nội dung bị sửa đổi, bổ sung hoặc bãi bỏ, trình bày sự khác biệt trước và sau thay đổi, đề xuất giải thích và mức tác động kèm bằng chứng để người dùng kiểm chứng.

- **S** là văn bản chứa chỉ dẫn sửa đổi một hoặc nhiều văn bản khác.
- **V1** là phiên bản văn bản đích trước khi áp dụng chỉ dẫn trong S.
- Kho dữ liệu dân sự hỗ trợ tìm ứng viên V1, quy định liên quan và quan hệ giữa các văn bản.

## 2. Chức năng hiện tại

Giao diện chính tại cổng 8002 gồm hai chế độ.

### Phân tích văn bản sửa đổi

| Bước | Chức năng |
| --- | --- |
| 1. Tài liệu | Nộp S, nhận diện các văn bản đích, tìm ứng viên V1 trong kho, xem trước toàn văn và xác nhận từng V1. Có thể bổ sung V1 và tài liệu tham chiếu khi cần. |
| 2. Trước – sau | Phân tích cấu trúc Điều/Khoản/Điểm, liên kết chỉ dẫn với nội dung đích, đối chiếu Text Diff và giải thích thay đổi bằng quy tắc hoặc LLM. Hiển thị bằng chứng, mức tác động đề xuất và mục cần rà soát. |
| 3. Kết luận | Tổng hợp nhận định trực tiếp theo từng đích và cấp S, hiển thị quy định liên quan cần rà soát, cho người dùng đồng ý hoặc từ chối nhận định và xuất báo cáo DOCX/JSON. |

Phân tích ngữ nghĩa sử dụng tám nhóm thông tin:

- Chủ thể và đối tượng.
- Quyền, nghĩa vụ và hành vi.
- Điều kiện và ngoại lệ.
- Thời hạn và số lượng.
- Thủ tục và thẩm quyền.
- Hậu quả và chế tài.
- Định nghĩa và dẫn chiếu.
- Phạm vi, hiệu lực và chuyển tiếp.

### Sơ đồ quan hệ văn bản

- Hiển thị đồ thị toàn kho hoặc quanh một văn bản.
- Tìm kiếm theo số hiệu hoặc tên, thu phóng, di chuyển và xem thông tin nút, quan hệ cùng bằng chứng nguồn.
- Phân biệt các cạnh quan hệ văn bản (sửa đổi, bổ sung, bãi bỏ, dẫn chiếu, căn cứ) và quan hệ ngữ nghĩa có bằng chứng từ bộ quy tắc đã triển khai.
- Nhận diện các quy định liên quan để hỗ trợ rà soát tác động. Việc suy luận tác động phụ thuộc phạm vi dữ liệu và căn cứ đã kiểm tra.

Đồ thị văn bản được dựng từ kho DOCX bằng bộ trích cấu trúc và quan hệ của LENS. LightRAG là thành phần truy xuất ngữ cảnh bổ sung, cấu hình độc lập với LLM giải thích thay đổi và đồ thị đã dựng.

### Phạm vi và giới hạn

- Kho dân sự hiện có 3.694 tệp DOCX tại `data/legal-dataset-study/data/lightrag/` ở mốc PR #47. Số tệp khác số văn bản có toàn văn hợp lệ và số nút đồ thị.
- DOCX là định dạng demo đã kiểm thử chính. PDF có lớp chữ được hỗ trợ qua bộ chuyển đổi tùy chọn, chưa hỗ trợ OCR/PDF scan.
- Hệ thống ưu tiên thay đổi có thể kiểm chứng. Khi thiếu V1, căn cứ, địa chỉ điều khoản hoặc kết quả mô hình, báo cáo giữ trạng thái cần rà soát.
- Người dùng cần xác nhận phiên bản pháp lý, căn cứ hiệu lực và kết luận. Hệ thống chưa tự dựng đầy đủ V2 hay xác minh hiệu lực pháp lý thực tế.

## 3. Cài đặt và chạy từ đầu (Windows PowerShell)

### 3.1. Clone nhánh main

Chuẩn bị Git và Python 3.12. Cần kết nối mạng để tải mã nguồn, thư viện và sử dụng LLM trực tuyến.

```powershell
git clone --branch main https://github.com/BACHCONGDUNG/legal-document-review-hitl.git LENS
cd LENS
git log -1 --oneline
```

### 3.2. Tạo môi trường Python

Đặt môi trường ảo ở đường dẫn ngắn để tránh lỗi giới hạn độ dài đường dẫn trên Windows. Các lệnh tiếp theo chạy tại thư mục gốc LENS.

```powershell
py -3.12 -m venv "$env:USERPROFILE\.venvs\lens"
$py = "$env:USERPROFILE\.venvs\lens\Scripts\python.exe"
& $py -m pip install -r requirements-demo.txt
& $py -m pip check
```

### 3.3. Dựng đồ thị từ kho dữ liệu

Các thư mục đầu ra phải chưa tồn tại. Giữ cùng bộ dữ liệu và phiên bản mã khi dựng cả hai loại quan hệ.

```powershell
$stamp = Get-Date -Format yyyyMMdd-HHmmss
$direct = "runtime/kg-direct-$stamp"
$semantic = "runtime/kg-semantic-$stamp"
& $py -X utf8 -m backend.document_graph_cli --mode corpus --output-dir $direct
& $py -X utf8 -m backend.civil_semantic_cli --output-dir $semantic
```

Đợi từng lệnh hoàn tất trước khi chạy lệnh tiếp theo. Kết quả được lưu trong `runtime/`, trong đó `$direct/document-graph.json` chứa đồ thị văn bản và thư mục `$semantic` chứa thuộc tính, quan hệ ngữ nghĩa cùng thống kê. Khi cập nhật parser hoặc kho dữ liệu, dựng lại bằng thư mục đầu ra mới.

### 3.4. Chạy giao diện chính ở chế độ cục bộ

```powershell
& $py -X utf8 -m backend.shared_demo --host 127.0.0.1 --port 8002 --document-graph-file "$direct/document-graph.json" --knowledge-graph-results $semantic
```

Mở [LENS tại cổng 8002](http://127.0.0.1:8002). Chế độ mặc định sử dụng quy tắc cục bộ, không cần API key hoặc Docker để chạy đối chiếu và xem đồ thị đã dựng. Dừng máy chủ bằng Ctrl+C.

### 3.5. Bật LLM thật để giải thích thay đổi

Sao chép cấu hình mẫu nếu chưa có tệp local:

```powershell
if (-not (Test-Path deploy/lightrag/.env.semantic-llm)) {
    Copy-Item deploy/lightrag/semantic-llm.env.example deploy/lightrag/.env.semantic-llm
}
notepad deploy/lightrag/.env.semantic-llm
```

Ví dụ cấu hình cho API tương thích OpenAI, bao gồm dịch vụ trung gian nếu hỗ trợ JSON mode. Điền Base URL, model và API key thực tế theo tài khoản của nhóm.

```dotenv
HCI_SEMANTIC_MODE=live
HCI_SEMANTIC_PROVIDER=custom
HCI_SEMANTIC_BASE_URL=https://api.example.com/v1
HCI_SEMANTIC_MODEL=TEN_MODEL
HCI_SEMANTIC_API_KEY=API_KEY_CUA_BAN
HCI_SEMANTIC_MAX_CALLS=100
HCI_SEMANTIC_INPUT_BYTES=16000
HCI_SEMANTIC_OUTPUT_TOKENS=1200
HCI_SEMANTIC_TIMEOUT_SECONDS=60
HCI_SEMANTIC_WORKERS=3
HCI_SEMANTIC_MAX_RETRIES=6
```

Với nhà cung cấp OpenAI hoặc Groq trực tiếp, có thể chọn `openai` hoặc `groq` và model tương ứng. Tệp cấu hình local được Git bỏ qua. Chế độ live gửi các trích đoạn liên quan tới nhà cung cấp và có thể phát sinh chi phí. Số lượt gọi, thời gian và độ bao phủ được báo trong kết quả, kết luận vẫn cần người dùng rà soát.

Dừng server cũ nếu đang chạy rồi khởi động:

```powershell
& $py -X utf8 -m backend.shared_demo --host 127.0.0.1 --port 8002 --document-graph-file "$direct/document-graph.json" --knowledge-graph-results $semantic --provider-env-file deploy/lightrag/.env.semantic-llm
```

Mở lại [giao diện LENS](http://127.0.0.1:8002). Khi cần thử mà không dùng API thật, có thể đặt `HCI_SEMANTIC_MODE=mock` trong tệp cấu hình. UI phân biệt trạng thái mô phỏng và LLM thật.

### 3.6. Bật LightRAG (tùy chọn)

Bật Docker Desktop và kiểm tra `docker info`. Để dùng truy xuất LightRAG với web, chuẩn bị image và cấu hình nhà cung cấp LLM/embedding theo hướng dẫn [LightRAG](deploy/lightrag/README.md).

```powershell
docker build -t hci-lightrag:28ff1b05 'https://github.com/HKUDS/LightRAG.git#28ff1b05f2ac3f3e6fa14dd2cd33656579bd0c9c'
```

Sao chép `deploy/lightrag/context-provider.env.example` thành một tệp cấu hình local, điền thông tin nhà cung cấp truy xuất. Nếu cần đồng thời LLM phân tích và LightRAG, bổ sung các biến `HCI_SEMANTIC_*` từ mục 3.5 vào cùng tệp cấu hình và truyền tệp đó qua `--provider-env-file`. Có thể kiểm tra cấu hình truy xuất trước khi khởi động bằng `--check-providers`.

Server Compose độc lập dùng cổng 9622 và có quy trình nạp chỉ mục riêng. Xem tài liệu LightRAG để cấu hình workspace, lưu trữ và nạp corpus. Việc bật server hoặc dựng đồ thị không đồng nghĩa đã index toàn bộ DOCX.

### 3.7. Mở lại sau khi tắt máy hoặc cập nhật main

Tại thư mục LENS:

```powershell
git switch main
git fetch origin
git pull --ff-only origin main
$py = "$env:USERPROFILE\.venvs\lens\Scripts\python.exe"
$direct = (Get-ChildItem runtime -Directory -Filter 'kg-direct-*' | Sort-Object LastWriteTime -Descending | Select-Object -First 1).FullName
$semantic = (Get-ChildItem runtime -Directory -Filter 'kg-semantic-*' | Sort-Object LastWriteTime -Descending | Select-Object -First 1).FullName
```

Kiểm tra các thư mục kết quả thuộc cùng mốc dựng và phù hợp với mã/dữ liệu hiện tại. Nếu chưa có hoặc đã thay đổi parser/corpus, thực hiện lại mục 3.3. Sau đó dùng lệnh khởi động mục 3.4 hoặc 3.5. Cài lại requirements nếu có thay đổi phụ thuộc.

## 4. Ca demo và các điểm vào

Ca thử trong kho dân sự: chọn S `08_2014_TT-BTP-56666.docx` tại `data/legal-dataset-study/data/lightrag/`. Tìm hai văn bản đích 05/2011/TT-BTP và 22/2010/TT-BTP, xem trước và xác nhận từng V1 phù hợp. Quan sát kết quả trước/sau, kết luận và bằng chứng. Thử đánh dấu nhận định rồi tải báo cáo DOCX ở bước 3.

| Điểm vào | Vai trò |
| --- | --- |
| [8002](http://127.0.0.1:8002) | Giao diện LENS chính, phân tích nhiều đích và đồ thị. |
| [8002/docs](http://127.0.0.1:8002/docs) | OpenAPI của demo dùng chung. |
| [8001](http://127.0.0.1:8001) | Demo đối chiếu V1–S riêng, khởi động bằng `backend.demo:app`. |
| [9622](http://127.0.0.1:9622) | Server LightRAG Compose khi được cấu hình và khởi động. |

Demo 8001 nhận `doc_v1`, `doc_s` và `reference_files` tùy chọn qua POST `/api/compare`. Giao diện 8002 sử dụng luồng báo cáo cấp S cùng API tìm đích, chọn V1, xem bằng chứng và xuất báo cáo.

## 5. Kiểm thử

```powershell
foreach ($suite in 'unit/document_processing', 'data_suite', 'schema_suite', 'context_suite', 'demo_suite', 'handoff_suite') {
    & $py -m unittest discover -s "test/$suite" -p "test_*.py" -v
    if ($LASTEXITCODE -ne 0) { break }
}
```

Các kiểm thử giao diện, kiểm tra tính toàn vẹn corpus và Python tests được thực hiện thêm qua GitHub Actions. Xem [kế hoạch kiểm thử và đánh giá](docs/test_evaluation_plan.md).

## 6. Tài liệu dự án

- [Yêu cầu nghiệp vụ (BRD)](docs/brd.md)
- [Đặc tả yêu cầu và API (SRS)](docs/srs.md)
- [Kiến trúc](docs/architecture.md)
- [Phân công theo module](docs/module.md)
- [Luồng phân tích cấp S](docs/s-analysis-demo.md)
- [Demo web dùng chung](docs/shared-web-demo.md)
- [Tích hợp LLM](docs/llm-integration.md)
- [Đồ thị quan hệ văn bản](docs/document-relation-graph.md)
- [Quan hệ ngữ nghĩa dân sự](docs/civil-semantic-graph.md)
- [Phân tích tác động gián tiếp](docs/indirect-impact-explanation.md)
- [Hướng dẫn Docker và LightRAG](deploy/lightrag/README.md)
- [Nghiên cứu người dùng](docs/user-research.md)
- [Quy trình phát triển](docs/workflow.md)

## 7. Nhóm thực hiện

**Học phần:** 2627I_INT2041_1 — Nhóm 6
**Nhóm trưởng:** Bạch Công Dũng

| Thành viên | Đóng góp chính | Tỷ lệ |
| --- | --- | ---: |
| Bạch Công Dũng | Điều phối, nghiệp vụ, dữ liệu, bộ xử lý văn bản và tích hợp báo cáo. | 25% |
| Dương Đức Anh | Backend, Pipeline, liên kết văn bản đích, LightRAG và tích hợp LLM. | 25% |
| Vương Thành Nam | Thuộc tính, quan hệ văn bản và ngữ nghĩa, lịch sử phiên bản và phân tích quan hệ liên quan. | 25% |
| Lê Tùng Dương | Thiết kế tương tác, giao diện phân tích ba bước, đồ thị và kiểm thử UI. | 25% |
