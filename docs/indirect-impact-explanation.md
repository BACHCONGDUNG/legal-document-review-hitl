# Diễn giải tác động gián tiếp trong báo cáo cấp S

Nhánh `ducanh/indirect_impact_explanation` tách từ `01f74cfd1decd727d576f8a452df68387b6b0233` sau [PR #22](https://github.com/BACHCONGDUNG/legal-document-review-hitl/pull/22), rồi tích hợp thay đổi ở [PR #23](https://github.com/BACHCONGDUNG/legal-document-review-hitl/pull/23). Nam phụ trách tìm B và xét từng quy định. Phần này diễn giải kết quả xét đã có. Với `--knowledge-graph-results`, backend sử dụng kết quả xét của PR #23 và các đầu cạnh đã qua kiểm tra nguồn của đồ thị. Hợp đồng bàn giao dưới đây đang chờ Nam xác nhận cho bộ xét của Nam.

## Điểm nối đề xuất với Nam

Truyền `impact_evaluator` vào `backend.shared_demo.create_app` để cấp kết quả từ bộ xét khác, như bộ thử RG-04. Hàm nhận `(target_id, comparison_report, source_bindings, source_blocks)` sau khi báo cáo cặp của đích có dữ liệu dùng được. Hàm trả về các `ImpactAssessment`, mỗi phần tử cho một chỉ dẫn và một quy định B. Trả `None` nếu đích chưa được xét, hoặc danh sách rỗng nếu đã xét và không có quy định B để bàn giao. Hook chạy nội bộ ở backend.

| Trường | Ý nghĩa |
| --- | --- |
| `instruction_id`, `text_diff` | ID chỉ dẫn cấp S có dạng `s:block:N` và toàn bộ `TextDiffResult` lấy từ báo cáo cặp. `text_diff.amendment_id` định danh thao tác nếu một chỉ dẫn có nhiều thao tác. Backend kiểm tra ID chỉ dẫn, ID thao tác và nội dung diff khớp báo cáo của đích đang chạy. |
| `edge_id`, `related_provision` | ID cạnh hoặc quyết định xét và định danh quy định B, gồm `document_id`, `number`, `locator`, `version_sha256`. |
| `status`, `reason`, `limits` | Trạng thái, căn cứ và giới hạn do phía xét cạnh cung cấp. Trạng thái dùng `POTENTIALLY_AFFECTED`, `NEEDS_REVIEW` hoặc `NO_IMPACT_SHOWN`. Báo cáo giữ chính xác những trường này. |
| `evidence[]` | Mỗi đoạn có ID duy nhất, `purpose` (`S_INSTRUCTION`, `S_AFTER`, `V1_BEFORE`, `B_USAGE` hoặc `B_REFERENCE`), `document_id`, `version_sha256`, `source_ref`, `locator`, `quote` và `block_text`. Có thể gửi danh sách thiếu đoạn nếu còn thiếu nguồn. |
| `simulated_s` | Đặt `true` khi S là tài liệu mô phỏng. UI và JSON giữ nhãn này. |

S và V1 dùng ID cục bộ `s` và `v1`. `source_blocks` chứa các block thực tế của hai file trong lượt so sánh. B dùng ID của kho và bản chụp do bộ xét cung cấp. Bộ xét phải lấy `block_text` và hash của B từ cùng bản chụp đã đối chiếu. Với đồ thị PR #23, cửa sổ nguồn B là phần nguyên văn đã được kiểm ở đầu cạnh. Backend so quote với cửa sổ nguồn, ID và phiên bản tương ứng. `block_text` chỉ dùng để xác minh và được loại khỏi prompt lẫn báo cáo. Mô-đun kiểm cả đoạn trước và sau nằm trong bằng chứng của thao tác và chạm vùng Text Diff.

Cạnh dẫn chiếu không mang vai trò ngữ nghĩa, nên cửa sổ nguồn của A là chính đơn vị bị sửa. Một đơn vị có thể dài nhiều đoạn, trong khi mô hình phải trả lại nguyên văn cửa sổ, nên `changed_window()` cắt cửa sổ về đúng các câu mà Text Diff chạm tới, giữ nhãn khoản hoặc điểm mở đầu câu. Nếu đoạn cắt được đọc thấy hai lần trong đơn vị thì giữ nguyên cả đơn vị, vì một cửa sổ trùng lặp không khớp ngược lại được với vùng sửa. Prompt gửi đúng cửa sổ ấy kèm ID của nó, không gửi thêm bản sao nguyên đơn vị, để mô hình không có đoạn khác để chọn nhầm.

## Hiển thị và xử lý thiếu căn cứ

- Báo cáo cấp S trả `indirect_impacts` theo đích và chỉ dẫn. Mỗi phần giữ trạng thái xét cạnh cùng `explanation.state` là `EXPLAINED` hoặc `NEEDS_REVIEW`. Phạm vi tổng hợp hiện là `PARTIAL` khi có kết quả xét được bàn giao. Trạng thái `NOT_RUN` và `indirect_impacts: null` giữ nguyên khi chưa nối bộ xét.
- LLM dùng `SemanticModel.request` và cấu hình backend hiện có. LLM chọn ID cho chỉ dẫn S, đoạn trước, đoạn sau và đoạn B sử dụng. Backend kiểm kiểu, vai trò và ID rồi dựng ba ý từ trích đoạn đã xác minh và lý do của quy tắc. Phản hồi có thêm câu tự do hoặc dùng ID ngoài nguồn bị từ chối.
- Thiếu bằng chứng, phản hồi sai, provider lỗi hoặc hết ngân sách đều giữ trạng thái, lý do và nguồn hợp lệ của quy tắc. Người dùng mở được nguồn hiện có trong thẻ tác động gián tiếp. Lượt diễn giải có giới hạn tối đa theo `max_calls` và tối đa 15 giây trong thời hạn của lượt so sánh. Không retry provider. Ngân sách này dành riêng cho bước diễn giải, ngoài bước semantic trực tiếp đang có.

## Kiểm chứng và kết luận cấp S

C1 nhận A trước/sau, Text Diff và đoạn B định danh từ nguồn đã kiểm tra. LLM trả ID, nguyên văn, quan hệ đề xuất, cờ chạm vùng sửa và trạng thái đề xuất. Backend đối chiếu các đoạn với vị trí, phiên bản, vùng sửa và vai trò của cạnh. Phản hồi mâu thuẫn hoặc thiếu căn cứ được ghi `verification.status = NEEDS_REVIEW`. Trường `status` của quy tắc vẫn lưu để truy vết.

C2 nhận các nhận định đã kiểm chứng, lấy tối đa tám ID theo lượt tổng hợp. Backend dựng từng câu và gắn ID bằng chứng thuộc đúng nhận định. Nội dung trả về nằm trong `indirect_conclusion`. Mục cần rà soát vẫn xem được trong kết quả theo quy tắc, kèm nguyên văn và vị trí nguồn còn có. Mỗi cập nhật đối chiếu tính lại kết luận cấp S. Đọc lại báo cáo dùng kết quả đã lưu.

Kết luận của quy tắc được lấy từ đúng trường: luồng rà soát đồ thị giữ `status` ở `NEEDS_REVIEW` vì quyết định cuối thuộc về người rà soát, còn kết luận của `verify_change` nằm ở `impact_status` với `impact_basis = RULE_VERIFIED`. C1 kiểm chứng theo kết luận đó, nên một nhận định `POTENTIALLY_AFFECTED` vẫn vào được kết luận cấp S trong khi người dùng vẫn phải rà soát. Nhận định không có quy tắc đánh giá (`impact_basis = NO_RULE_FOR_RELATION`) không có kết luận để kiểm chứng nên được tính vào phần cần rà soát. Dẫn chiếu cấp Chương/Mục vẫn mở được chỉ dẫn, đoạn trước–sau và câu dẫn trong B nếu có. Khi chưa xác minh B sử dụng phần thay đổi, kết quả chỉ xuất hiện trong danh sách cần rà soát.

Mỗi câu trong `indirect_conclusion.statements` giữ `impact_id` và `impact_basis` của đúng nhận định. Một thao tác có thể liên quan đến nhiều quy định B. Giao diện dùng `impact_id` để tìm đúng nhận định và `amendment_id` để mở thẻ “Trước – sau” của thao tác gốc.

`indirect_conclusion.mode` ghi chế độ thực thi của lượt tổng hợp: `LLM_MOCK`, `LLM_HTTP_SIMULATED` hoặc `LLM_LIVE`. Giao diện in nhãn chế độ ngay tại phần kết luận, vì nhãn "S mô phỏng" chỉ nói về nguồn S chứ không nói về chế độ gọi mô hình.

## Chạy lại ca RG-04

Ca này dùng `rg04-s-mo-phong.docx` để thay “Sổ địa chính” bằng “Cơ sở dữ liệu” trong điểm a khoản 1 Điều 6 của bản V1 `99_2022_NĐ-CP-159372.docx`. B là khoản 2 Điều 23 trong `21_2021_NĐ-CP-147004.docx`. Hai DOCX trong kho được kiểm hash và trích đoạn. Script lấy cạnh RG-04 có sẵn và đưa Text Diff thực tế của S mô phỏng qua `verify_change` của PR #22.

```powershell
python -m pip install -r requirements-ci-web.txt
python -m unittest -v test.context_suite.test_indirect_explanation test.context_suite.test_civil_semantic_graph
python -m playwright install --only-shell chromium
python -m test.ci.indirect_impact_web --port 8002 --output-dir runtime/lightrag/indirect-explanation/check
```

Để quay video, chạy `python -m playwright install ffmpeg` rồi thêm `--record` vào lệnh cuối. Script xuất video và `run.json` chứa SHA commit, hash tài liệu và kết quả từng đường chạy.

| Đường chạy | Kỳ vọng |
| --- | --- |
| Đủ bằng chứng | Mock chọn bốn ID hợp lệ. UI hiển thị ba ý và mở trích đoạn theo từng ý. |
| Thiếu bằng chứng | Cố ý bỏ đoạn B. UI giữ `POTENTIALLY_AFFECTED`, hiện cần kiểm tra và cho mở các đoạn S/V1 còn lại. |
| Lỗi LLM | HTTP giả lập 503 qua transport LLM hiện có. Nhà cung cấp báo 500, 502, 503 hoặc 504 được gọi lại đúng một lần trong cùng hạn thời gian, hết lần đó mới trả `LLM_PROVIDER_ERROR`; các mã từ chối như 401, 403, 429 không gọi lại. UI giữ quyết định quy tắc, thông báo lượt diễn giải lỗi và cho mở nguồn đã có. |
| Hai đầu cạnh theo PR #25 | Sửa phía xác định mốc thì mở đoạn sử dụng mốc ở `21/2021/NĐ-CP`, `block:121`. S mô phỏng sửa chiều ngược ở khoản 2 Điều 23 của `21/2021/NĐ-CP` thì mở đoạn xác định mốc ở `99/2022/NĐ-CP`, `block:60`, với nhãn căn cứ đối chiếu. Kết quả xét chiều ngược giữ `NEEDS_REVIEW`. |

Mẫu thử kiểm luồng bàn giao và hiển thị. Kết quả tìm B trên toàn kho, lịch sử hiệu lực và áp dụng cho hồ sơ thật cần đánh giá riêng. Chưa có nghiệm thu provider thật trong ca này. Các thay đổi chưa có đủ đoạn S/V1 trước–sau, chẳng hạn nội dung sau chỉ được suy ra, tiếp tục hiện phần quy tắc để rà soát.
