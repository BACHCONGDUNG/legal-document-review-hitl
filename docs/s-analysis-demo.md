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

`coverage.retrieval` cho biết bước truy xuất chưa chạy, chỉ có dữ liệu cho một phần các đích, hoặc đã có dữ liệu cho tất cả các đích. Nguồn truy xuất gồm các đoạn được trích trong phân tích và tài liệu tham chiếu đã nộp.

Khi nhận S, hệ thống xét phạm vi dân sự theo từng đích và ghi `scope_check`. Căn cứ chỉ lấy từ danh mục dân sự `ung_vien_dan_su.csv`; ứng viên demo và file manifest trong danh mục tìm V1 không được tính vì không nói gì về lĩnh vực. Mỗi đích có trạng thái riêng: `IN_SCOPE` khi bản ghi dân sự khớp định danh với đích (hoặc chỉ có duy nhất một bản ghi mang số hiệu đó), kèm tên và lĩnh vực theo danh mục; `NEEDS_REVIEW` khi chưa có trong danh mục, khi trùng số hiệu mà chỉ dẫn chưa phân biệt được cơ quan hoặc ngày ban hành, hoặc khi bản trong kho đã bị bước tìm V1 loại. Đích chỉ có metadata, không có DOCX, cũng phải qua đúng phép đối chiếu định danh của bước tìm V1: nếu chỉ dẫn của S nêu cơ quan ban hành hoặc ngày khác bản ghi thì trả `NEEDS_REVIEW` kèm lý do nêu cả hai bên; nếu không mâu thuẫn thì là `IN_SCOPE` và được ghi `missing_v1` để người dùng biết cần nộp V1. Khi có nhiều bản ghi cùng số hiệu mà chỉ dẫn loại được hết trừ một bản thì bản còn lại được dùng làm căn cứ. Mỗi dòng giữ vị trí nguồn và nguyên văn chỉ dẫn tương ứng trong S, kể cả chỉ dẫn chưa xác định được đích. Trạng thái chung là `IN_SCOPE` khi có ít nhất một đích trong kho (hoặc chính S có trong danh mục) để vẫn phân tích được đích đó, kèm cảnh báo `S_SCOPE_PARTIAL` nếu còn đích cần rà soát; là `NEEDS_REVIEW` kèm `S_SCOPE_NEEDS_REVIEW` khi không có gì khớp. Danh mục chưa đủ nên hệ thống không kết luận một văn bản nằm ngoài luật dân sự và vẫn chạy tiếp phần còn lại. Cùng lúc với phạm vi, hệ thống dựng chuỗi phiên bản cho từng đích từ đồ thị kho và ghi `version_check`. Mốc thời điểm là ngày S bắt đầu áp dụng: ưu tiên ngày S có hiệu lực đọc được từ chính điều khoản hiệu lực của S, vì giữa ngày ban hành và ngày có hiệu lực có thể có một sửa đổi khác đã áp dụng; chỉ khi S không nêu ngày có hiệu lực thì mới lấy `amendment_document.document_date`. Báo cáo giữ cả hai ngày ở `amendment_document_date` và `amendment_effective_date`, nêu mốc đang dùng ở `amendment_date_basis`, căn cứ ở `amendment_date_evidence` và giải thích ở `amendment_date_note`. `subject` là `CATALOG_COPY` và `subject_note` nói rõ chuỗi mô tả bản trong kho tại lúc nhận S, chưa phải kết luận về file V1 người dùng chọn hay nộp; sau khi chọn V1, `targets[].selection.corpus_copy` đối chiếu hash của file đó với bản trong kho và trả `MATCHES_CORPUS_COPY`, `DIFFERENT_FROM_CORPUS_COPY` hoặc `NOT_IN_CORPUS`. Mỗi đích có một dòng với trạng thái `CURRENT_AT_S` khi kho chưa thấy văn bản nào tác động trước mốc, `AMENDED_BEFORE_S` hoặc `REPEALED_BEFORE_S` khi có, và `NEEDS_REVIEW` khi chưa gắn được đích vào đồ thị, các ứng viên trỏ tới nhiều văn bản khác nhau, thiếu ngày có hiệu lực, hoặc có văn bản tác động đúng vào mốc. Các văn bản tác động được nhóm theo văn bản ban hành, mỗi nhóm giữ ngày có hiệu lực, loại quan hệ, vị trí điều khoản mà chỉ dẫn nêu và nguyên văn chỉ dẫn làm bằng chứng, chia thành `amendments_before`, `amendments_same_day`, `amendments_after` và `amendments_undated`. Chính S bị loại khỏi chuỗi theo số hiệu hoặc theo hash bản trong kho; khi không đọc được số hiệu của S thì `amendment_identified` là false và các văn bản cùng mốc được giữ để rà soát. Trạng thái chung là `NEEDS_REVIEW` kèm cảnh báo `S_VERSION_NEEDS_REVIEW` khi còn đích cần rà soát. Chuỗi ở cấp văn bản; vị trí điều khoản chỉ được nêu kèm, chưa dùng để nối phiên bản của từng quy định, và kho giữ bản công bố nên hệ thống không khẳng định nguyên văn quy định đang có hiệu lực.

`coverage.indirect_analysis` cho biết mức độ hoàn thành trong phạm vi đồ thị đã kiểm chứng. `NOT_RUN` đi cùng `indirect_impacts: null` khi chưa có đối chiếu hoặc chưa xác minh được snapshot của đồ thị. `PARTIAL` đi cùng lý do khi có đích, vị trí hoặc nhóm cạnh chưa kiểm tra được. `COMPLETE` chỉ áp dụng cho các đích và cạnh thuộc phạm vi đã nạp. Các snapshot thực tế được ghi trong `coverage.indirect_snapshot_ids`. Một danh sách rỗng cho biết bước đối chiếu đã chạy trong phạm vi được ghi. `COMPLETE` không có nghĩa là đã phủ hết kho văn bản dân sự, nên giao diện luôn in kèm một dòng phạm vi ghi rõ "đã xét các cạnh quan hệ đã kiểm chứng trong kho đã nạp" cùng mã bản chụp; khi chưa có cạnh nào gắn với bản V1 đang dùng, giao diện nói rõ là chưa có dữ liệu quan hệ cho văn bản đó.

Mỗi nhận định trong `indirect_impacts` và `indirect_references` luôn giữ `review_status: NEEDS_REVIEW` vì kết luận cuối thuộc về người rà soát, nhưng `impact_status` ghi lại đúng kết luận của quy tắc: `POTENTIALLY_AFFECTED` hoặc `NEEDS_REVIEW` khi cạnh có quy tắc đánh giá (`impact_basis: RULE_VERIFIED`), `NOT_ASSESSED` khi quan hệ chỉ là dẫn chiếu trực tiếp và chưa có quy tắc (`impact_basis: NO_RULE_FOR_RELATION`), và `REFERENCE_ONLY` cho đầu chỉ dẫn chiếu tới quy định vừa đổi.

Dẫn chiếu dừng ở mức Chương hoặc Mục cũng được nêu, nhưng tách riêng bằng `citation_scope: SECTION` và
`cited_section`. Hệ thống đọc các tiêu đề Chương và Mục trong bản chụp V1 để biết phần được dẫn chiếu gồm
những Điều nào, rồi chỉ nêu khi đơn vị vừa thay đổi nằm trong danh sách đó; lý do ghi rõ phần đó gồm những
Điều nào. Dẫn chiếu mức Chương hoặc Mục mà phần đó không chứa đơn vị bị sửa thì không được nêu.

Một dẫn chiếu mức Chương/Mục chỉ kết luận được khi chính thao tác sửa đổi đó đã có nhận định **có đổi nghĩa**
gắn với nguồn: mọi khía cạnh thay đổi đều kèm đoạn trích đã đối chiếu với hai văn bản. Khi đó nhận định mang
`impact_status: POTENTIALLY_AFFECTED` với `impact_basis: CITATION_SECTION_MEANING_CHANGED` và
`limits: ['CITATION_SECTION_SCOPE']`, lý do nói rõ dẫn chiếu chỉ dừng ở mức chương hoặc mục nên mức tin cậy
thấp hơn dẫn chiếu tới đúng điều khoản, và giao diện in thêm một dòng nói điều đó. `review_status` vẫn là
`NEEDS_REVIEW`: người rà soát vẫn phải mở quy định liên quan để kết luận. Khi thao tác chưa có nhận định có
đổi nghĩa, kết quả giữ nguyên `NOT_ASSESSED` với `impact_basis: NO_RULE_FOR_RELATION`.

Vì ngân sách gọi mô hình cho mỗi đích chỉ đủ cho vài thao tác đầu, thứ tự gọi được xếp lại: thao tác nằm ở
một Điều mà kho đã có quy định phụ thuộc (dẫn chiếu có địa chỉ, dẫn chiếu mức Chương/Mục đã phân giải, hoặc
cạnh ngữ nghĩa) được phân tích trước. Thứ tự trong báo cáo vẫn giữ nguyên theo S; chỉ ngân sách đổi chỗ, và
nếu không đọc được đồ thị thì thứ tự cũ được dùng.

Ba giới hạn của bước đọc dẫn chiếu mức Chương/Mục được xử lý theo hướng nêu ra thay vì đoán:

- Một câu dẫn chiếu nhiều Chương hoặc Mục được phân giải thành **tất cả** các phần nó nêu, mỗi phần là một
  mục rà soát riêng, nên "Chương II và Chương III" không bị thu lại còn một chương. Dạng câu mà bộ đọc chưa
  tách được (còn chữ khác xen giữa danh sách, hoặc nhiều Mục mà không nêu rõ Chương của từng Mục) thì được
  ghi là chưa phân giải được qua `INDIRECT_ANALYSIS_LIMIT` và không được nhận như một địa chỉ đơn.
- Tiêu đề Chương và Mục chỉ lấy từ vùng cấu trúc `SECTION_HEADING` mà bộ phân tích văn bản xác định, nên một
  dòng "Chương …" nằm trong đoạn trích dẫn của một điều vẫn thuộc điều đó và không kéo các Điều phía sau
  sang chương khác. Số chương xuất hiện hai lần được đánh dấu là chưa chắc chắn và không phân giải được gì
  dưới chương đó. Khi phần được dẫn chiếu không xác định được trong bản chụp V1 — không có trong văn bản,
  hoặc chương bị đánh dấu chưa chắc chắn — `INDIRECT_ANALYSIS_LIMIT` ghi rõ phần nào của văn bản nào, khác
  với trường hợp phần đó có thật nhưng không chứa đơn vị bị sửa, vốn chỉ đơn giản là không được nêu.
- Cửa sổ xét phủ định dừng ở dấu phẩy gần nhất, nhưng nếu giữa dấu phẩy và cụm dẫn chiếu chỉ còn từ nối thì
  mệnh đề trước dấu phẩy cũng được xét: "Không thực hiện, theo quy định tại Chương II …" được giữ là chưa
  chắc chắn và ghi lý do, thay vì nhận như một dẫn chiếu khẳng định. Phủ định nằm xa hơn, có nội dung khác
  xen giữa, vẫn không chặn dẫn chiếu; giới hạn này được ghi rõ ở đây.

Báo cáo cấp S chỉ liệt kê quy định có bằng chứng dẫn chiếu đúng đơn vị đã thay đổi hoặc sử dụng đúng phần diễn đạt trong quy tắc ngữ nghĩa đã xác minh. Mỗi mục giữ chỉ dẫn trong S, câu dẫn được dùng, bản chụp và đơn vị bị sửa trong V1, kết quả trước và sau, bằng chứng tạo cạnh và vị trí quy định cần rà soát trong B. Trạng thái `NEEDS_REVIEW` yêu cầu người dùng xem xét tác động pháp lý. Các chỉ dẫn chưa xác định được vị trí hoặc phiên bản có lý do riêng trong báo cáo. SHA-256 xác định bản chụp tệp. Việc xác minh phiên bản hiệu lực lịch sử vẫn cần căn cứ bổ sung.

Tài liệu upload được dọn sau từng request. Báo cáo chi tiết nằm trong bộ nhớ của một tiến trình, tối đa tám lượt gần nhất với thời gian không hoạt động 30 phút. Mã lượt dùng để đọc lại báo cáo trong demo. Dùng một worker và mạng được nhóm tin cậy. Tải JSON để giữ kết quả khi hết hạn hoặc khởi động lại. Định dạng báo cáo này là hợp đồng demo để review theo SRS mục 1.8. API /api/compare và các điểm nhận đích cũ vẫn dùng hợp đồng hiện có.

Kiểm thử API nằm trong test/context_suite/test_s_analysis.py. Kiểm thử UI nhiều đích dùng DOCX thật và catalog kiểm soát ở data/acceptance/run_s_analysis_ui.py. Smoke test CI web kiểm tra cả thao tác tải báo cáo cấp S.

Chạy python data/acceptance/run_s_context_ui.py để kiểm giao diện khi chưa cấu hình truy xuất và khi LightRAG trả bằng chứng qua HTTP giả lập. Lượt này cần Playwright và Edge trên máy.

Bước diễn giải dùng đoạn nguồn đã kiểm chứng của các kết quả đủ điều kiện. Khi V1 sửa quy định sử dụng mốc, quy định xác định mốc được lưu riêng trong `indirect_references` làm căn cứ đối chiếu. Các mục này không đi vào danh sách quy định phụ thuộc cần rà soát. [Hợp đồng đầu vào và cách chạy ca RG-04](indirect-impact-explanation.md).

#### Phạm vi cạnh ngữ nghĩa trên UI

Trong lượt dựng toàn kho dùng cho demo, bộ quy tắc chỉ sinh cạnh ngữ nghĩa cho một dạng liên hệ
(`LAND_SECURITY_REGISTRATION_TIME`). Một đầu phải xác định mốc ghi nhận đăng ký đối với quyền sử
dụng đất, đầu kia phải dùng chính mốc đăng ký để xác định thời điểm phát sinh hiệu lực đối kháng.
Nếu quy định nêu đăng ký tại cơ quan có thẩm quyền, căn cứ về hiệu lực hợp đồng bảo đảm phải có
trong cùng Điều và cùng bản chụp. Hai đầu cạnh phải có định danh, vị trí và đoạn nguồn kiểm chứng được.

Lượt dựng kho trước khi mở rộng quy tắc xét 22 cặp, trong đó 3 cặp `SUPPORTED`, 11 cặp
`NEEDS_REVIEW` và 8 cặp `REJECTED`. Quy tắc hiện nhận diện thêm trường hợp một câu nêu rõ
hai nhánh độc lập. Ví dụ, khoản 1 Điều 297 Bộ luật Dân sự nêu các mốc đăng ký hoặc nắm giữ,
chiếm giữ tài sản. Cạnh với Nghị định 99/2022/NĐ-CP chỉ gắn vào trích đoạn của nhánh đăng ký.
UI cho mở toàn bộ câu gốc để người rà soát thấy phạm vi của cạnh và các nhánh còn lại.
Khi dựng lại cùng kho, kết quả là 4 cặp `SUPPORTED`, 10 cặp `NEEDS_REVIEW` và 8 cặp `REJECTED`.
Dẫn chiếu Chương/Mục ở ca
`08/2014/TT-BTP` được hiển thị trong danh sách quy định cần rà soát với quan hệ `CITES`,
nên không làm tăng số cạnh `SEMANTIC`. Xem thêm [kiểm chứng đồ thị](knowledge-graph-review.md).
