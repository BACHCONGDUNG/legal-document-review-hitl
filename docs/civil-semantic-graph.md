# Pilot quan hệ ngữ nghĩa dân sự

Chuyển quy tắc và CLI từ [HCI PR #3](https://github.com/BACHCONGDUNG/legal-document-review-hitl/pull/3) tại 3847de2f9ad997c244e118c9999887b4d5914732. Pilot xuất kết quả riêng. Chiều cạnh ngữ nghĩa dùng trong pilot là **quy định xác định mốc → quy định sử dụng mốc**. Quy ước áp dụng cho sản phẩm còn cần thống nhất theo BRD §8.7 và SRS §1.9. Web có thể thêm RG-04 vào đồ thị hci PR #23 bằng cờ `--semantic-graph-cases` với kết quả `cases.json`.

Chạy từ gốc hci sau khi cài requirements-demo.txt. Chọn thư mục mới mỗi lượt.

~~~powershell
python -m backend.civil_semantic_cli --verify-cases --output-dir runtime/lightrag/civil-semantic-cases
~~~

CLI khớp đường dẫn chính xác với CSV và kiểm tra ID, số hiệu, SHA-256 của ba DOCX trong sources.json trước khi thử. Kết quả giữ Điều/Khoản/Điểm, vị trí block, khoảng ký tự và nguyên văn của hai đầu cạnh. Nhiều ứng viên cùng số hiệu hoặc thiếu định danh/bản chụp được xếp vào diện rà soát. Hash xác định bản chụp đã đọc. Phiên bản pháp lý và hiệu lực cần kiểm chứng riêng.

| Ca | Kỳ vọng |
| --- | --- |
| RG-04 | Khoản 2 Điều 23 NĐ 21/2021 dùng mốc đăng ký do điểm a khoản 1 Điều 6 NĐ 99/2022 xác định. Hai DOCX được kiểm tra số hiệu đối ứng. |
| RG-05 | Khoản 5 Điều 23 dùng mốc gửi tài sản ký quỹ. Quy tắc từ chối gán quan hệ với mốc đăng ký quyền sử dụng đất. |
| RG-06 | Chỉ dẫn đổi tên cơ quan tại Điều 10 không chạm quy định nguồn tại Điều 6. Trả NO_IMPACT_SHOWN trong phạm vi chỉ dẫn đang xét. |
| BLDS-319 | Khoản 2 Điều 319 dùng mốc đăng ký để xác định hiệu lực đối kháng. |

RG-06 dùng đoạn chỉ dẫn và vị trí nguồn chuyển từ fixture HCI. Đoạn này là tham chiếu ngoài kho DOCX hci. Pilot đối chiếu vị trí Điều 10 với cạnh dựa trên Điều 6 và giữ giới hạn kiểm chứng trong kết quả. Đánh giá tác động dương tính cần ca có nội dung trước/sau đã đối chiếu và quy định B sử dụng đúng phần thay đổi. Bộ [ca báo cáo cấp S](../data/semantic-relation-cases/impact-report-cases.json) giữ RG-06 và bổ sung RG-07. Hồ sơ RG-07 tách trích đoạn Công báo, bản chụp V1/B trong kho và nhận định tác động có điều kiện.

Kết quả sinh trong runtime gồm attributes.jsonl, nodes.json, relations.json, statistics.json và cases.json. Bỏ cờ --verify-cases để khảo sát toàn thư mục. Báo cáo toàn kho có thể lớn.

## Mở RG-04 trên web 8002

~~~powershell
python -m backend.civil_semantic_cli --verify-cases --output-dir runtime/lightrag/semantic-rg04
python -m backend.shared_demo --port 8002 --document-graph-file runtime/lightrag/document-relation-graph/document-graph.json --semantic-graph-cases runtime/lightrag/semantic-rg04/cases.json
~~~

Tìm **99/2022/NĐ-CP**, mở **Quanh một văn bản**, rồi chọn cạnh **Quan hệ ngữ nghĩa**. Hai đầu cần khớp ID và số hiệu của nút, checksum của đồ thị và DOCX hiện có, vị trí và nguyên văn đã trích trong CLI. Nếu kiểm tra thất bại, web hiển thị lý do rà soát và vẫn mở các cạnh trực tiếp.

Bộ lọc **Quan hệ trực tiếp** gom sửa đổi, bổ sung, bãi bỏ, dẫn chiếu và căn cứ. Khi mở bằng chứng, tên từng quan hệ vẫn được giữ. Cạnh **Quan hệ ngữ nghĩa** là cạnh vô hướng, hiển thị dấu ↔. Hai đầu chỉ ghi bên xác định mốc và bên sử dụng mốc để đọc bằng chứng, không phải chiều tác động.

## Xét một chỉ dẫn sửa đổi trên cạnh đã có

`verify_change(edge, change)` nhận một cạnh `SUPPORTED` và một chỉ dẫn đã liên kết. Khi chỉ dẫn mang `before_text`, `after_text` và `TextDiffResult`, hàm trả lời đúng một câu hỏi: thay đổi có chạm vào đoạn chữ tạo nên cạnh hay không.

Các bước kiểm, dừng ở bước đầu tiên không thỏa:

1. Cạnh phải `SUPPORTED`, đúng văn bản đích và đúng bản chụp của V1.
2. Phạm vi của chỉ dẫn phải được xác định. `applicability` khác `APPLIES`, thao tác `UNRESOLVED`, mã rà soát về đích (`UNSUPPORTED_LOCATOR`, `TARGET_NOT_UNIQUE`, `UNSUPPORTED_COMPOUND_INSTRUCTION`, `QUOTED_TARGET_MISMATCH`, `TARGET_OTHER_DOCUMENT`) hoặc chỉ dẫn không nêu Điều thì trả `NEEDS_REVIEW`. Ngược lại, S nêu rõ sửa cả Điều hoặc cả khoản là một phạm vi hợp lệ: các khoản và điểm bên trong vẫn được xét.
3. Vị trí chỉ dẫn phải trùng vị trí quy định tạo cạnh. So Điều, khoản rồi điểm; chỉ so các cấp mà cả hai bên đều nêu, nên chỉ dẫn sửa cả khoản vẫn chạm tới điểm nằm trong khoản đó. Lệch ở bất kỳ cấp nào thì trả `NO_IMPACT_SHOWN` trong phạm vi chỉ dẫn đang xét. Câu chữ hay lặp giữa các điểm liền nhau, nên vị trí mới là thứ phân định.
4. Nguyên văn vai trò của cạnh phải xuất hiện **đúng một lần** trong `before_text`; nhiều hoặc không có thì `NEEDS_REVIEW`.
5. Không có vùng Text Diff nào giao với khoảng vai trò thì `NO_IMPACT_SHOWN`. Phần chèn ngay tại biên của khoảng vẫn được tính là chạm.
6. Chạy lại mẫu vai trò trên `after_text`. Không nhận dạng được vai trò cũ thì `NEEDS_REVIEW`.
7. Vai trò vẫn nhận dạng được nhưng nguyên văn **không đổi** thì `NEEDS_REVIEW`; quy tắc chỉ đọc được phần chữ của chính nó nên không kết luận thay cho người rà soát.
8. Nguyên văn vai trò đã khác thì `POTENTIALLY_AFFECTED`.

Kết quả giữ `role_before`, `role_after`, các vùng Text Diff đã chạm, quy định ở đầu kia của cạnh và danh sách `limits`. Mọi trích dẫn là chuỗi con của nguồn đã nộp, nên bấm vào bằng chứng vẫn mở đúng vị trí. `POTENTIALLY_AFFECTED` nói rằng cách áp dụng của quy định kia **có thể** đổi theo; đây không phải kết luận pháp lý và chưa thay cho đối chiếu hồ sơ áp dụng thực tế.

Kiểm thử: `python -m unittest test.context_suite.test_civil_semantic_graph -v`.

## Nối vào báo cáo cấp S

Báo cáo cấp S chỉ dùng các cạnh đã qua kiểm tra nguồn của Knowledge Graph (`rule_edges`). Với mỗi đích đã có báo cáo đối chiếu, hệ thống giữ lại các cạnh có `source.version_sha256` trùng `content_sha256` của bản V1 đang dùng, rồi gọi `verify_change` cho từng chỉ dẫn của đích đó. Chỉ dẫn thuộc văn bản khác (`applicability = OTHER_DOCUMENT`) không được xét.

Mỗi nhận định trong `indirect_impacts` ghi `target_id`, `amendment_id`, `target_locator`, chỉ dẫn nguồn trong S, quy định bị sửa ở V1, quy định liên quan ở B và lý do. `coverage.indirect_analysis` là `NOT_RUN` khi chưa có cạnh nào gắn với bản V1 đang dùng, `PARTIAL` khi còn vị trí hoặc cạnh chưa xét được, và `COMPLETE` khi đã xét hết các cạnh đã kiểm chứng trong kho đã nạp — không phải là phủ hết kho văn bản dân sự, vì kho quy tắc hiện chỉ có một họ quy tắc. `POTENTIALLY_AFFECTED` nghĩa là người rà soát cần mở quy định của B, không phải kết luận pháp lý.

## Cạnh ngữ nghĩa không có hướng

Theo chốt nghiệp vụ ngày 15/12/2026: chỉ quan hệ trực tiếp (V1 nhắc đến B) mới là cạnh có hướng. Cạnh ngữ nghĩa chỉ nối hai quy định có liên hệ về nghĩa, nên kết quả của quy tắc mang `directed: false` thay cho trường `direction` cũ. Hai đầu `source` và `target` vẫn được giữ để ghi bên nào xác định mốc và bên nào sử dụng mốc, phục vụ đọc bằng chứng.

Hệ quả cho phân tích tác động: `verify_change` nhận chỉ dẫn sửa ở bất kỳ đầu nào của cạnh. Đầu trùng với văn bản bị sửa là quy định bị sửa, đầu còn lại là quy định liên quan cần rà soát. Nhờ vậy khi S sửa 21/2021/NĐ-CP Điều 23 khoản 2, hệ thống vẫn chỉ ra 99/2022/NĐ-CP Điều 6 khoản 1 điểm a, chứ không chỉ chạy theo một chiều như trước.

Tra cứu hai chiều không có nghĩa là bằng chứng đối xứng. Quy tắc chỉ có căn cứ theo chiều quy định xác định mốc làm đổi cách áp dụng của quy định sử dụng mốc. Vì vậy chỉ thay đổi ở phía xác định mốc mới có thể cho `POTENTIALLY_AFFECTED`; thay đổi ở phía sử dụng mốc trả `NEEDS_REVIEW` và nêu quy định ở đầu kia là căn cứ cần mở ra đối chiếu.
