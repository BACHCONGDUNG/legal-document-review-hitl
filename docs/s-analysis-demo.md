# Luồng báo cáo cấp S trong demo dùng chung

Nộp S ở trang demo dùng chung rồi bấm **Tìm văn bản gốc**. Báo cáo tổng hợp hiển thị các đích tìm được và các mục đang chờ xử lý. Chọn ứng viên hoặc bổ sung V1 ở từng đích. Báo cáo chi tiết V1–S và bằng chứng được giữ theo đích. Có thể tải JSON tổng hợp ở bất kỳ bước nào.

| Điểm gọi | Đầu vào và kết quả |
| --- | --- |
| POST /api/demo/analyses | Multipart doc_s. Tạo analysis_id và trả báo cáo ban đầu từ Parser, nhận đích và danh mục V1. |
| POST /api/demo/analyses/{analysis_id}/targets/{target_id} | Multipart doc_s, doc_v1, candidate_id tùy chọn nếu lấy từ kho, reference_files tùy chọn. target_id là số hiệu chuẩn hóa từ báo cáo, cần mã hóa khi đưa vào URL. Trả báo cáo cấp S đã cập nhật. |
| GET /api/demo/analyses/{analysis_id} | Trả báo cáo cấp S hiện tại của lượt phân tích. |

Mỗi lượt gắn với hash byte của S. Mỗi đích có căn cứ chọn V1, hash nguồn và báo cáo ComparisonReport với ánh xạ v1/s/ref_N. Một chỉ dẫn dùng ID từ vị trí nguồn trong S. `instruction_results` liên kết ID đó với các `amendment_id` cục bộ trong từng đích, kể cả khi một chỉ dẫn tách thành nhiều thao tác. Đọc khóa cục bộ theo cặp `target_id` và `amendment_id`.

Trong báo cáo, `unresolved_amendments` giữ phần thiếu V1, cần chọn phiên bản, chưa xác định đích hoặc chưa phân tích được. Thao tác gửi sai V1 hoặc sai S trả lỗi có cấu trúc ở đích đó trong báo cáo, với HTTP 200 cho lần cập nhật thành công báo cáo. Báo cáo so sánh trước được giữ nếu thử lại thất bại. Lượt không tồn tại trả 404. Lượt đang xử lý trả 409. Cơ quan và ngày ban hành được đối chiếu với header hoặc metadata gắn hash của V1. `cited_issuer_status` ghi `NOT_STATED` khi chỉ dẫn không nêu cơ quan, `RECOGNIZED` khi đọc được hoặc `UNVERIFIED` khi chỉ dẫn có nêu nhưng chưa nhận diện được. Ca `UNVERIFIED` trả `V1_ISSUER_UNVERIFIED` và yêu cầu làm rõ trước khi đối chiếu. Nếu nhiều cơ quan trong kho cùng dùng một số hiệu, cần thêm căn cứ để ghép đúng đích.

### Truy vết danh mục V1

Mỗi snapshot có `snapshot_id` tính từ danh mục ứng viên và `candidate_count`. Ba vị trí trong JSON cho biết danh mục đã dùng ở từng bước.

| Trường | Ý nghĩa |
| --- | --- |
| `lookup_catalog` | Danh mục dùng để tìm đích và liệt kê ứng viên ban đầu. `corpus_snapshot_id` và `coverage.catalog_candidates` giữ cùng giá trị để tương thích với bên đọc cũ. |
| `targets[].selection.validation_catalog` | Danh mục đã dùng để kiểm tra V1 của báo cáo hiện được giữ cho đích. |
| `targets[].latest_attempt.validation_catalog` | Danh mục đã dùng ở lần gửi V1 gần nhất, kể cả khi lỗi. Giá trị là `null` nếu lượt dừng trước khi đọc được danh mục. `latest_attempt` là `null` nếu đích chưa có lần gửi nào. |

Mỗi lần kiểm tra V1 đọc danh mục hiện tại. Thay đổi danh mục ở mục khác vẫn cho phép dùng ứng viên còn khớp thông tin và hash đã chọn, hoặc tải lên V1 để kiểm tra theo danh mục mới. Nếu ứng viên đã chọn bị mất, đổi metadata hoặc sai hash, hệ thống trả `V1_CANDIDATE_CHANGED`. Sau một lần thử lại thất bại, `latest_attempt` phản ánh lần thử mới và `selection` vẫn giữ danh mục của báo cáo trước.

API cấp S dùng cùng dịch vụ đối chiếu với /api/compare. Mỗi đích giữ dữ liệu truy xuất theo comparison_id, gồm trạng thái, phạm vi nguồn, lỗi và bằng chứng theo amendment_id. Bằng chứng khớp với báo cáo cặp và có thể mở ngay trong thẻ đích hoặc lấy từ JSON. Khi LightRAG chưa được cấu hình hoặc chưa trả nguồn, vẫn có thể xem kết quả trước–sau. Việc kiểm tra S, V1 và danh mục liên quan diễn ra trước khi khởi động dịch vụ cho đích.

coverage.retrieval là NOT_RUN nếu chưa có đích chạy truy xuất, PARTIAL nếu mới chạy hoặc xác minh ở một phần các đích, và COMPLETE nếu tất cả đích có ngữ cảnh đã xác minh. Nguồn truy xuất dùng các đoạn được trích trong phân tích và tài liệu tham chiếu đã nộp. Khi nhận S, hệ thống xét phạm vi dân sự theo từng đích và ghi `scope_check`. Căn cứ chỉ lấy từ danh mục dân sự `ung_vien_dan_su.csv`; ứng viên demo và file manifest trong danh mục tìm V1 không được tính vì không nói gì về lĩnh vực. Mỗi đích có trạng thái riêng: `IN_SCOPE` khi bản ghi dân sự khớp định danh với đích (hoặc chỉ có duy nhất một bản ghi mang số hiệu đó), kèm tên và lĩnh vực theo danh mục; `NEEDS_REVIEW` khi chưa có trong danh mục, khi trùng số hiệu mà chỉ dẫn chưa phân biệt được cơ quan hoặc ngày ban hành, hoặc khi bản trong kho đã bị bước tìm V1 loại. Đích chỉ có metadata, không có DOCX, cũng phải qua đúng phép đối chiếu định danh của bước tìm V1: nếu chỉ dẫn của S nêu cơ quan ban hành hoặc ngày khác bản ghi thì trả `NEEDS_REVIEW` kèm lý do nêu cả hai bên; nếu không mâu thuẫn thì là `IN_SCOPE` và được ghi `missing_v1` để người dùng biết cần nộp V1. Khi có nhiều bản ghi cùng số hiệu mà chỉ dẫn loại được hết trừ một bản thì bản còn lại được dùng làm căn cứ. Mỗi dòng giữ vị trí nguồn và nguyên văn chỉ dẫn tương ứng trong S, kể cả chỉ dẫn chưa xác định được đích. Trạng thái chung là `IN_SCOPE` khi có ít nhất một đích trong kho (hoặc chính S có trong danh mục) để vẫn phân tích được đích đó, kèm cảnh báo `S_SCOPE_PARTIAL` nếu còn đích cần rà soát; là `NEEDS_REVIEW` kèm `S_SCOPE_NEEDS_REVIEW` khi không có gì khớp. Danh mục chưa đủ nên hệ thống không kết luận một văn bản nằm ngoài luật dân sự và vẫn chạy tiếp phần còn lại. coverage.indirect_analysis là NOT_RUN khi chưa nạp dữ liệu quan hệ ngữ nghĩa hoặc không cạnh nào gắn với bản V1 đang dùng, và khi đó indirect_impacts là null; là PARTIAL khi đã đối chiếu Text Diff với các cạnh ngữ nghĩa gắn đúng bản V1, kèm indirect_impacts và indirect_summary. Trạng thái không bao giờ là COMPLETE vì kho quy tắc hiện chỉ có một họ quy tắc. Báo cáo là PARTIAL nếu đã có dữ kiện hữu ích nhưng tác động gián tiếp chưa chạy, hoặc FAILED nếu không nhận được dữ kiện hữu ích. Chọn V1 và xác minh được danh tính tệp vẫn để historical_version_verified là false. DOCX dẫn xuất dùng trong nghiệm thu được ghi riêng cùng hash và nguồn.

Tài liệu upload được dọn sau từng request. Báo cáo chi tiết nằm trong bộ nhớ của một tiến trình, tối đa tám lượt gần nhất với thời gian không hoạt động 30 phút. Mã lượt dùng để đọc lại báo cáo trong demo. Dùng một worker và mạng được nhóm tin cậy. Tải JSON để giữ kết quả khi hết hạn hoặc khởi động lại. Định dạng báo cáo này là hợp đồng demo để review theo SRS mục 1.8. API /api/compare và các điểm nhận đích cũ vẫn dùng hợp đồng hiện có.

Kiểm thử API nằm trong test/context_suite/test_s_analysis.py. Kiểm thử UI nhiều đích dùng DOCX thật và catalog kiểm soát ở data/acceptance/run_s_analysis_ui.py. Smoke test CI web kiểm tra cả thao tác tải báo cáo cấp S.

Chạy python data/acceptance/run_s_context_ui.py để kiểm giao diện khi chưa cấu hình truy xuất và khi LightRAG trả bằng chứng qua HTTP giả lập. Lượt này cần Playwright và Edge trên máy.

Khi cấu hình bộ xét tác động gián tiếp, báo cáo cấp S có thể hiển thị quyết định đã xét và mở bằng chứng theo từng ý giải thích. [Hợp đồng đầu vào và cách chạy ca RG-04](indirect-impact-explanation.md).
