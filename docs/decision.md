# Tài liệu HCI

**Đối chiếu triển khai ngày 07/12/2026.** Main `8e5793a` đã có demo S nhiều đích, các mẫu ADD/REPEAL và ngữ cảnh LightRAG theo từng đích. Xem [trạng thái hiện tại](common-baseline.md) và [hợp đồng demo cấp S](s-analysis-demo.md). Các phân công, quyết định và kết quả mang ngày/commit tháng 11 bên dưới được đọc theo mốc lịch sử. Nghiệm thu phiên bản pháp lý, LLM và tác động gián tiếp tiếp tục theo BRD/SRS.

## Quyết định thực thi được xác định qua main ngày 07/12/2026

- Demo cấp S dùng ba điểm gọi POST /api/demo/analyses, GET /api/demo/analyses/{analysis_id} và POST /api/demo/analyses/{analysis_id}/targets/{target_id}. ComparisonReport tiếp tục là hợp đồng từng đích.
- ID chỉ dẫn cấp S dựa trên vị trí nguồn; kết quả cục bộ được định danh bằng target_id và amendment_id. Binding giữ hash S, V1 và snapshot danh mục để kiểm tra khi gửi lại.
- API cấp S và /api/compare dùng chung dịch vụ đối chiếu. Ngữ cảnh retrieval được lưu vào từng đích; cấu hình thiếu giữ kết quả cục bộ và thông báo truy xuất.
- CLI nhập kho có manifest và cơ chế chạy tiếp. Báo cáo demo cấp S lưu trong bộ nhớ một worker; lựa chọn lưu bền của sản phẩm còn mở.
- Chọn hoặc upload đúng file giữ historical_version_verified=false. Trích hiệu lực/chuyển tiếp cung cấp bằng chứng để rà soát.
- Các công nghệ model/rubric và cơ chế tìm–kiểm chứng B tiếp tục cần quyết định. Màu nút hoặc độ phủ thuộc tính chưa xác nhận đúng phiên bản và tác động.

Nội dung được duy trì tại [module-owner-decisions-hci.md](module-owner-decisions-hci.md).

## Bổ sung nghiệp vụ hai loại quan hệ — 27/11/2026

Căn cứ yêu cầu Dũng đã chốt trong lần cập nhật tài liệu này; không ghi thành xác nhận mới của Đức Anh hoặc bằng chứng code đã hoàn thành. [BRD §8.7](brd.md#87-hai-loại-quan-hệ-giữa-các-văn-bản) quy định nghiệp vụ; [SRS §1.9](srs.md#19-đặc-tả-mục-tiêu-cho-nút-và-hai-loại-quan-hệ) quy định dữ liệu mục tiêu.

- Giữ hai loại cạnh độc lập: quan hệ văn bản A nhắc B là cạnh có hướng; quan hệ ngữ nghĩa dựa trên quy định/thuộc tính có nguồn của cả hai là cạnh vô hướng (cập nhật 15/12/2026 theo yêu cầu của Dũng). Ưu tiên dựng quan hệ văn bản trước; một cặp nút có thể mang cả hai loại.
- Nút vẫn là văn bản; thuộc tính ngữ nghĩa truy về quy định cụ thể. S → V1 là quan hệ văn bản, cần kiểm chứng đúng đích/phiên bản và thao tác. Có cạnh chưa chứng minh có tác động.
- Tách trạng thái nguồn nút, xác minh cạnh, kiểm chứng tác động và hoàn tất lượt chạy. Giữ dữ liệu thiếu/chưa rõ để rà soát, không tự xác nhận từ similarity, màu hoặc hash.
- Không thay `architecture.md`, phân công LK-01, code, runtime schema hoặc API trong PR tài liệu này. Pilot đồ thị từ hai DOCX và ba bản ghi index không chứng minh đã có kho quan hệ ngữ nghĩa hoặc luồng chỉ S tự tìm V1.

**Còn mở, cần owner/nghiệp vụ chốt trước triển khai:** nghĩa thống nhất A → B ở cạnh ngữ nghĩa (phụ thuộc hay tác động), tiêu chí xanh/vàng/đỏ và chuyển màu, thuật toán/ngưỡng tìm liên hệ, contract/validator/fixture chi tiết. Không mặc định tạo cạnh ngược hoặc lan truyền tác động khi chưa có quy ước và căn cứ.

## Chuỗi phiên bản theo thời điểm — 16/12/2026

- Chuỗi phiên bản dựng ở cấp văn bản từ các cạnh AMENDS/SUPPLEMENTS/REPEALS đã phân giải vào kho (571 cạnh, đều có ngày hiệu lực ở hai đầu). Không dựng chuỗi ở cấp quy định: `scope` của cạnh là danh sách vị trí nhắc tới trong câu chỉ dẫn, không phải địa chỉ quy định đã phân giải, nên chỉ được nêu kèm để rà soát.
- Mốc thời điểm ưu tiên ngày S có hiệu lực theo điều khoản hiệu lực của chính S, kèm nguyên văn làm bằng chứng; thiếu thì lấy ngày ban hành và ghi rõ rủi ro bỏ sót sửa đổi có hiệu lực trong khoảng giữa hai ngày. Không có cả hai thì trả cần rà soát thay vì đoán. Báo cáo giữ cả hai ngày để người đọc tự kiểm.
- Chuỗi được tính lúc nhận S nên chỉ nói về bản trong kho. Sau khi người dùng chọn hoặc nộp V1, `selection.corpus_copy` đối chiếu hash file đó với bản trong kho; khác bản thì nói rõ chuỗi không mô tả file này.
- Văn bản tác động đúng vào mốc không được xếp vào nhóm trước mốc. Khi S không đọc được số hiệu và hash của S không khớp bản nào trong kho thì không loại trừ được chính S, nên các văn bản cùng mốc được giữ để rà soát.
- Kho giữ bản công bố, chưa hợp nhất sửa đổi, nên hệ thống chỉ nói V1 có thể không phải bản ngay trước S, không dựng và không khẳng định nguyên văn quy định đang có hiệu lực.
