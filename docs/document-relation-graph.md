# Demo đồ thị quan hệ văn bản trên web

Đồ thị dựng quan hệ trực tiếp và quan hệ sử dụng mốc đăng ký từ DOCX của nhóm theo BRD §8.7 và SRS §1.9.
Nút có ID nguồn, số hiệu, tên, trạng thái toàn văn và hash bản chụp khi có.
Các cạnh đi từ văn bản chứa chỉ dẫn hoặc dẫn chiếu tới văn bản được nhắc tới.
Mỗi cạnh giữ nguyên văn, vị trí block và phạm vi điều khoản khi quy tắc nhận ra.

## Dựng dữ liệu và mở demo tại cổng 8002

Từ gốc repo, chạy PowerShell với Python 3.11 trở lên.

```powershell
python -m pip install -r requirements-demo.txt
$run = 'runtime/lightrag/document-relation-graph'
python -m backend.document_graph_cli --mode corpus --output-dir $run
python -m backend.shared_demo --host 127.0.0.1 --port 8002
```

Mở [web demo](http://127.0.0.1:8002/). Mục **Đồ thị quan hệ văn bản pháp luật**
nằm trước form nộp S. **Toàn bộ đồ thị** vẽ mọi nút và cạnh bằng Canvas.
Lọc theo loại cạnh, kéo để di chuyển, dùng bản đồ nhỏ để chuyển vùng và **Vừa khung**
để trở lại toàn kho. Có thể mở toàn màn hình hoặc chọn văn bản từ kết quả tìm kiếm.
Khi khung vẽ có tiêu điểm, dùng phím mũi tên để di chuyển, phím cộng/trừ để thu phóng
và phím 0 để về vừa khung. Bộ lọc cạnh luôn giữ các nút văn bản.
Sau khi chọn, dùng **Xem bằng chứng quanh nút** để mở đồ thị lân cận. Tìm theo số hiệu hoặc tên, chọn kết quả và bấm nhãn cạnh
để mở nguyên văn cùng `document_id`, `block:N` và đường dẫn DOCX. Danh sách cạnh có
phân trang và ghi rõ chiều đi, đến. Văn bản đứng riêng vẫn được trả về khi tìm.

Lệnh dựng yêu cầu một thư mục đầu ra mới. Nếu dựng lại, chọn thư mục mới rồi
khởi động lại web với `--document-graph-file <thư-mục-mới>/document-graph.json`.
Khi thiếu file đồ thị, trang hiển thị trạng thái chưa dựng và vẫn cho nộp S.

- `document-graph.json` chứa nút, cạnh, số liệu và hash CSV đầu vào.
- `build-report.json` ghi số file đã đọc, cảnh báo Parser theo block, file
  không khớp danh mục, nhóm số hiệu mơ hồ và tham chiếu cần rà soát.

## Quy tắc định danh và giới hạn

- Chỉ đọc DOCX có đúng một dòng `success` trỏ tới file. Giữ nút riêng khi
  cùng số hiệu nhưng khác nội dung hoặc phiên bản báo cáo. Bản trùng hash, số
  hiệu và ngày ban hành được gộp, kèm danh sách ID/đường dẫn thay thế.
- Khi một số hiệu có nhiều ứng viên, giữ nguyên đoạn nguồn trong báo cáo rà
  soát. Khi ngoài danh mục hoặc thiếu DOCX, vẫn có thể ghi cạnh có căn cứ từ
  văn bản nguồn và tạo nút ghi rõ thiếu toàn văn.
- Năm loại cạnh trực tiếp là sửa đổi, bổ sung, bãi bỏ, dẫn chiếu và căn cứ. Kết quả do
  quy tắc nhận dạng từ chữ và cấu trúc hiện có. Các chỉ dẫn ghép, câu không
  đủ dấu hiệu và ranh giới trích dẫn chưa rõ cần kiểm tra thủ công. Hash chỉ
  xác định bản chụp file. Phiên bản pháp lý và hiệu lực cần đối chiếu riêng.

## Thuộc tính và cạnh ngữ nghĩa

Mỗi nút có trường `semantics` với phương pháp `SOURCE_RULES_V1`, trạng thái,
tóm tắt nhãn và danh sách nhãn có nguồn. Mở **Ngữ nghĩa văn bản** ở phần chi tiết
để xem quy định nghĩa vụ, quyền, cấm, điều kiện, ngoại lệ, giải thích khái niệm,
đề cập thủ tục, mốc thời gian và địa bàn được nhận diện từ chữ trong thân DOCX.
Mỗi nhãn giữ vị trí ký tự và tham chiếu tới đoạn trong `provisions`.
Vai trò xác định/sử dụng mốc đăng ký được gán thêm bằng quy tắc điều khoản hiện có.
Trạng thái `ASSIGNED` biểu thị có nhãn khớp quy tắc. `NOT_FOUND` biểu thị
chưa khớp mẫu. `UNAVAILABLE` biểu thị thiếu toàn văn đọc được.
Các nhãn phản ánh câu chữ nhận diện được. Chất lượng diễn giải pháp lý cần reviewer
đối chiếu ngữ cảnh, đặc biệt phủ định, trích dẫn và điều kiện qua nhiều đoạn.
Phần mô tả entity xuất sang LightRAG cũng chứa tóm tắt nhãn này.

Trong **Quanh một văn bản**, mở nhóm thuộc tính để xem từng giá trị, Điều/Khoản/Điểm,
khối nguồn và nguyên văn. Mỗi nút có chín trường cơ bản. Trạng thái `NOT_FOUND`
ghi nhận bộ trích chưa tìm thấy giá trị, còn `UNAVAILABLE` ghi nhận thiếu nguồn
đọc được. Trường bổ sung `semantic_role` chỉ xuất hiện khi mẫu vai trò khớp
đúng điều khoản. Bộ trích dùng lần khớp đầu tiên của mỗi trường trong từng đoạn.

Tìm **99/2022/NĐ-CP**, chọn đúng văn bản và mở **Xem bằng chứng quanh nút**.
Chọn cạnh **Áp dụng mốc đăng ký** để xem bên đặt mốc, bên dùng mốc, phạm vi và
nguyên văn ở cả hai đầu. Quy tắc hiện xét đăng ký biện pháp bảo đảm bằng quyền
sử dụng đất. Các trường hợp bị loại hoặc cần rà soát nằm ở
`build-report.json` trong `semantic_decisions`.

## Xuất bản lên LightRAG

Dùng một dịch vụ LightRAG v1.5.7 bền vững cho bản chụp kho, có embedding đã cấu hình.
Đặt `HCI_LIGHTRAG_URL`, `HCI_LIGHTRAG_WORKSPACE` và `HCI_LIGHTRAG_API_KEY`
theo dịch vụ đang chạy. Dùng thư mục đã dựng bằng chế độ `corpus`.

```sh
python -m backend.document_graph_cli --mode publish --output-dir runtime/lightrag/document-relation-graph
```

Lệnh tạo một entity cho mỗi phiên bản DOCX, kể cả văn bản đứng riêng. Tên entity
gồm số hiệu, ID danh mục và hash. Mô tả hiển thị trạng thái, số lượng và tối đa
ba ví dụ ngắn mỗi trường. Tất cả giá trị và đoạn gốc nằm trong trình xem của dự án.
Chỉ cạnh ngữ nghĩa `SUPPORTED` được xuất lên LightRAG. LightRAG lưu một đường nối
vô hướng cho một cặp, nên mô tả cạnh giữ từng chiều nghiệp vụ và căn cứ tương ứng.
Lệnh đọc lại từng nút và cặp qua `/graphs`, in số đã xác minh. Chạy lại cùng bản
chụp sẽ tiếp tục phần còn thiếu. Khi đổi bản chụp, chọn workspace mới để giữ kết quả cũ.

## Truy xuất LightRAG

Đồ thị văn bản dùng dữ liệu đã dựng sẵn. Để bật truy xuất cho web, thêm
`--provider-env-file <đường-dẫn-cấu-hình-local>` vào lệnh khởi động. Web giữ
phần bằng chứng LightRAG cho metadata mẫu và lượt đối chiếu.

Chế độ `--mode real` của CLI giữ bộ thử hai DOCX và ba đoạn trích, với kiểm
tra ID, nguyên văn và vị trí nguồn. Xem [lệnh chạy thật](document-graph-pilot.md#2-chạy-trên-máy-thành-viên)
và [cách cấu hình web dùng chung](shared-web-demo.md). Kết quả truy xuất thật
được lưu riêng với dữ liệu đồ thị.

## Kiểm tra tự động đồ thị trên GitHub

Workflow Project checks giữ job **Python tests**. Hai job bổ sung chạy cùng
workflow khi push hoặc mở PR hướng main.

- **Web demo checks** dựng đồ thị nhỏ từ DOCX thật, mở Chromium, kiểm tra Canvas
  có hình, lọc và tìm văn bản, đọc đúng block:22, rồi nộp S mẫu qua giao diện.
  Báo cáo ghi thời gian vẽ lần đầu. Khi lỗi, tải ảnh và trace từ tab Actions.
- **Corpus integrity** dựng lại toàn kho khi đổi dữ liệu, mã dựng đồ thị,
  giao diện hoặc CI. Job kiểm tra ánh xạ ID/đường dẫn, hash DOCX và nguyên văn
  cạnh. Với PR/push, job ghi file bị xóa và báo lỗi nếu bản ghi từng thành công
  bị hạ trạng thái. Phần hiệu năng xác nhận 120 lượt kéo/zoom mô phỏng dùng lại
  lớp đã vẽ. Báo cáo không đo tốc độ khung hình của trình duyệt.

Lượt LightRAG thật chạy riêng trong Actions → **LightRAG live pilot** → **Run workflow**.
Thiết lập secrets GROQ_API_KEY và JINA_API_KEY. Có thể đặt thêm các biến repository
GROQ_MODEL, JINA_EMBEDDING_MODEL và JINA_EMBEDDING_DIM nếu dùng model khác
cấu hình mẫu. Kết quả truy xuất thật nằm trong artifact lightrag-live-result.
