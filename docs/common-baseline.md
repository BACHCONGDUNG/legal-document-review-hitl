# Nền HCI và phạm vi thiết kế

## Trạng thái triển khai ngày 07/12/2026

Đối chiếu main `8e5793a` sau PR #9 và #10. Luồng demo dùng chung chạy bằng `backend.shared_demo:app`. Người dùng nộp S, nhận danh sách đích, chọn ứng viên hoặc bổ sung V1 cho từng đích và tải báo cáo cấp S. `/api/compare` tiếp tục trả ComparisonReport cho một cặp.

| Thành phần | Hiện có và phạm vi đã kiểm tra | Phần tiếp tục hoàn thiện |
| --- | --- | --- |
| Kho và nguồn | Kho HCI hiện có 3.694 DOCX. Có ID trong tên tệp, kiểm tra nguồn và báo cáo chất lượng. | Duyệt phạm vi dân sự, độ đầy đủ nguồn và lịch sử phiên bản; báo cáo độ phủ thuộc tính dùng snapshot 3.694 tệp, không thay nghiệm thu pháp lý. |
| Nhận đích từ S | Tra số hiệu, metadata, ứng viên và kiểm tra V1 đã chọn hoặc upload. | Xác minh V1 ngay trước S theo chuỗi sửa đổi và hiệu lực. |
| Đối chiếu trực tiếp | Mẫu thay toàn điều, thêm/bãi bỏ, thao tác hỗn hợp và thay cụm từ có nguồn; Text Diff theo từng mục. | Các dạng ngoài mẫu, xung đột chỉ dẫn, thứ tự áp dụng và phiên bản trung gian. |
| Điều phối cấp S | analysis_id, snapshot danh mục, hash S/V1, kết quả và lỗi theo đích, chỉ dẫn chưa xử lý, JSON tổng hợp. | Validator đầy đủ theo SRS §1.8, lưu phiên bền và kiểm chứng lịch sử V1. |
| Ngữ cảnh LightRAG | API cấp S dùng dịch vụ của /api/compare; lưu và mở ngữ cảnh, đoạn nguồn theo từng đích. Có CLI nhập kho theo lô và dùng lại chỉ mục trên web. | Luồng so sánh giới hạn ở các khối bằng chứng được chọn và tài liệu tham chiếu nộp thêm. Truy xuất phục vụ tìm B cần tích hợp riêng. |
| Thuộc tính và đồ thị | Thuộc tính có span nguồn, hỗ trợ thêm thân không có Điều và phần kèm theo; quan hệ văn bản và pilot quan hệ ngữ nghĩa. | Tích hợp ranh giới phần kèm theo vào đối chiếu trực tiếp; mở rộng và đánh giá cạnh ngữ nghĩa. |
| Semantic/Scorer | Quy tắc cục bộ giữ bằng chứng và null/review khi thiếu căn cứ. | LLM và rubric dân sự được duyệt, bộ nhãn đánh giá độc lập. |
| Hiệu lực/chuyển tiếp | Trích và hiển thị một số mẫu có nguồn trong S. | Tính phạm vi áp dụng theo thời điểm, đối tượng và ngoại lệ. |
| Tác động gián tiếp | Báo cáo cấp S đối chiếu Text Diff của từng đích với các cạnh ngữ nghĩa gắn đúng bản V1 và ghi indirect_impacts (POTENTIALLY_AFFECTED / NEEDS_REVIEW / NO_IMPACT_SHOWN); còn NOT_RUN khi không có cạnh nào gắn với V1. | Tìm B, kiểm chứng cơ chế tác động từ trước–sau, tổng hợp bằng chứng vào báo cáo cấp S. |

Báo cáo demo được giữ trong bộ nhớ tối đa tám lượt với thời gian không hoạt động 30 phút; ngữ cảnh được sao vào kết quả của từng đích. Ca web bật truy xuất ở PR #10 dùng LightRAG giả lập qua HTTP; ca tắt dùng cấu hình rỗng. Kiểm chứng provider thật của điểm nối cấp S còn cần thực hiện. Kết quả CI và các ca mẫu xác nhận phạm vi triển khai đã thử, còn yêu cầu nghiệm thu pháp lý và đánh giá toàn kho tiếp tục theo SRS.

Các mục nghiệp vụ mục tiêu của BRD/SRS tiếp tục áp dụng, gồm lựa chọn phiên bản có căn cứ, hai loại quan hệ độc lập, tác động gián tiếp và báo cáo một phần. Các ghi chú tháng 11 bên dưới giữ ý nghĩa lịch sử khi mô tả nền tại commit tương ứng. [Luồng API cấp S](s-analysis-demo.md) · [Nạp kho](corpus-ingest.md) · [Thuộc tính](attribute-coverage-review.md)

## Các mốc triển khai trước ngày 07/12/2026
## Mốc mã nguồn (lịch sử)
Mốc bắt đầu Phiên 1 là fb49c9b. Bộ tài liệu ngày 22/11/2026 mở rộng thiết kế. Thiết kế mục tiêu được mô tả trong BRD, SRS và Architecture.
## Bản demo đã kiểm tra tại mốc đầu phiên
Ứng dụng backend.demo:app nhận doc_v1, doc_s, reference_files và trả ComparisonReport.results. Có Parser/adapter, linker hẹp, Text Diff, context, Semantic Diff/Scorer bằng quy tắc và giao diện. LightRAG/model mặc định tắt. backend.main:app mặc định chưa gắn runner.
Kết quả kiểm tra trên bản tải từ fb49c9b gồm 111 test đạt, 2 expected failures và 2 test dịch vụ thật được bỏ qua. Kết quả áp dụng tại mốc đó. Chưa chạy đánh giá chất lượng pháp lý hoặc PDF xuyên luồng.
## Demo web và kho dữ liệu tại mốc tháng 11

Demo web dùng chung đã có bước nộp S, tra đích theo số hiệu, chọn hoặc bổ sung V1 và đối chiếu có Context. LightRAG dùng một kho metadata gồm hai bản ghi mẫu và instance riêng cho từng lượt đối chiếu. Kho 2.669 DOCX phục vụ bước mở rộng nạp toàn văn. Xem [hướng dẫn Docker](../deploy/lightrag/README.md) và [hợp đồng Context](context-handoff.md).

## Khoảng cách ghi nhận tại mốc tháng 11
Kho dân sự bền vững, xác minh phiên bản, tác động gián tiếp và báo cáo cấp S cần hợp đồng, fixture và kiểm tra trên HCI. Báo cáo cục bộ dùng v1/s/ref_* cần mapping sang kho và từng đích.
## Phân công
Dũng chuẩn bị nguồn/metadata, đầu vào/adapter, review dữ liệu và nghiên cứu người dùng. Đức Anh phụ trách linker, schema, context/LightRAG, Pipeline/API và tích hợp. Nam phụ trách phân tích, AI Adapter và đánh giá kỹ thuật. Tùng Dương phụ trách tương tác và frontend.
Nhận xét người dùng là chức năng mở rộng theo SRS. Nghiên cứu ngắn hạn tập trung vào lựa chọn giữ nhận xét, định danh và kiểm tra lại.
