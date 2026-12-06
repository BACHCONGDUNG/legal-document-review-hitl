# Rà soát độ phủ thuộc tính dân sự

## Kết quả hiện tại

Bộ trích xử lý đủ 3.694 DOCX. Có 2.798 file chứa ít nhất một giá trị thuộc tính truy về nguồn (75,7%), gồm 421 file được bộ trích thân không có Điều hỗ trợ. Còn 200 file chưa hỗ trợ cấu trúc và 696 file có Điều nhưng chưa khớp mẫu. Có 110.179 bản ghi thuộc tính; 3.689 file khớp catalog, 5 file chưa khớp.

EXTRACTED chỉ xác nhận tìm thấy mẫu thuộc tính trong nguồn, không xác nhận bộ thuộc tính đầy đủ, hiệu lực pháp lý hoặc mối quan hệ chủ thể–hoạt động–đối tượng. Hai cạnh ngữ nghĩa và một quyết định loại giữ nguyên.

## Quy tắc phạm vi nguồn

Nhãn mục là thông tin vị trí, không phải yêu cầu pháp lý. Không yêu cầu mục 1, mục 2, nhiều mục hoặc thứ tự tăng dần. Quy tắc LEGACY_SOURCE_BODY_V2:

- Chỉ bổ sung khi parser chung chưa có Điều. Cần tiêu đề rõ ràng của Thông tư (kể cả liên tịch, liên ngành, liên bộ), Chỉ thị hoặc Nghị quyết trong phần đầu; câu kể như “Thông tư này…” không được coi là tiêu đề.
- Loại các dòng trích dẫn trước khi xét nhãn; kết thúc ở Nơi nhận, phụ lục và dấu hiệu phần ký. Chức danh trong lời dẫn không tự kết thúc thân.
- Phạm vi thân bắt đầu theo nhãn thực tế: số, chữ, phần La Mã; hoặc lời dẫn rõ ràng kết thúc bằng “như sau:”, “yêu cầu:”, “quyết nghị:” và các mẫu được kiểm thử. Mục đơn hoặc đoạn không đánh số vẫn có thể được trích khi có căn cứ phạm vi này.
- Giữ unit_label, section_label, source_line_label và scope_evidence. Không tự gán Article/Clause/Point; các trường đó là null.
- Chỉ dẫn sửa đổi văn bản được giữ để review; thay thế tài sản hoặc bổ sung tài sản không tự bị coi là sửa đổi luật.
- Bảng, trích dẫn, phạm vi thiếu căn cứ và các cấu trúc chưa hỗ trợ vẫn để review. Bộ trích không xác minh hiệu lực pháp lý và không tự cấp semantic_role hoặc cạnh ngữ nghĩa.

extraction_scope ghi SOURCE_BODY. Parser gốc vẫn giữ trạng thái của nó; không đổi FAILED thành SUCCESS để che việc không nhận diện Điều.

## Kiểm tra trước–sau

| Mốc | File được quét | File có thuộc tính | Ghi chú |
|---|---:|---:|---|
| Baseline 06504d7 | 3.692 | 2.361 | Hai file đường dẫn dài bị bỏ sót |
| Sau từ vựng và đường dẫn dài | 3.694 | 2.377 | Chưa hỗ trợ thân không có Điều |
| PR c39d34f | 3.694 | 2.727 | Quy tắc đánh số cũ |
| Quy tắc phạm vi nguồn V2 | 3.694 | 2.798 | Không yêu cầu chuỗi 1–2 |

Hai mốc cuối cùng dùng cùng corpus_snapshot_sha256. Trong nhóm 602 file có ứng viên: 72 file được hỗ trợ thêm, 1 file chuyển về review; tăng ròng 71. File chuyển về review là 03_2011_CT-UBND-97130.docx: tiêu đề nằm trong khối bảng, chưa có tiêu đề được bộ trích đoạn văn xác nhận. Không kết luận file đó lỗi data. Danh sách thay đổi và bằng chứng: data/attribute-review/scope-rule-changes.json.

## Phân loại 602 nguồn có ứng viên

| Nhóm | Số file |
|---|---:|
| Thân nguồn được hỗ trợ | 421 |
| Cần rà cấu trúc khác | 141 |
| Chỉ dẫn sửa đổi cần review | 12 |
| Nguồn ngắn cần kiểm tra | 13 |
| Nội dung chủ yếu trong bảng | 15 |

Phân loại có thứ tự ưu tiên, không phải kết luận pháp lý. 25.485 giá trị của nhóm thân nguồn đã được đối chiếu offset với nguyên văn. Mẫu 20 file đầu tiên được lưu tại data/attribute-review/structure-sample-20.json. Đây là mẫu có chủ đích, không phải bộ nhãn độc lập để đo precision/recall.

## Bộ mẫu 30 file

Mỗi nhóm lấy 10 tên file đầu theo thứ tự chữ cái từ baseline: không nhận diện Điều, có Điều nhưng không có thuộc tính, và chỉ có một loại thuộc tính. 13 file có thêm giá trị; 9 file trong nhóm không có Điều được hỗ trợ bằng phạm vi nguồn, 1 file còn cần review. 20 file ở hai nhóm còn lại có mẫu từ ngoài phạm vi đang trích; chưa tự công nhận các mẫu đó. Nguồn, checksum, offset và trước–sau được lưu trong data/attribute-review/review-30.json.

## Ứng viên ngoài phạm vi

CLI xuất review-candidates.json với NEEDS_REVIEW, ID, đường dẫn, checksum, block, region BEFORE_BODY/AFTER_BODY, nguyên văn và offset. Ứng viên chưa được tính vào files_passed hoặc dùng làm cạnh. Lượt cuối có 68.404 bản ghi từ 3.347 file. Cần phân biệt phần mở đầu, bảng, phụ lục và trích dẫn trước khi xác nhận.

## Kiểm thử và tái lập

144 kiểm thử Context đạt (5 ca bỏ qua), 17 kiểm thử Handoff đạt. Các ca RG-04, RG-05, RG-06 và BLDS-319 giữ đúng kỳ vọng. Các ca hồi quy kiểm tra mục đơn, nhãn chữ/La Mã, thân không đánh số, phụ lục/trích dẫn không kích hoạt thân, tiêu đề giả, chức danh và thay thế tài sản. Không gọi nhà cung cấp AI.

```powershell
python -m backend.civil_semantic_cli --output-dir runtime/lightrag/attribute-run-new
python -m backend.civil_semantic_cli --verify-cases --output-dir runtime/lightrag/attribute-cases-new
python -m unittest discover -s test/context_suite -p "test_*.py" -q
python -m unittest discover -s test/handoff_suite -p "test_*.py" -q
```

Để tái lập nhóm 30 file, cần nodes.json và attributes.jsonl sinh bằng code baseline 06504d7 với cùng corpus. Để tái lập nhóm 602 file, cần nodes.json của lượt trước hỗ trợ thân nguồn (có review_candidate_count). Các snapshot được kiểm tra trước khi dùng; thư mục đầu ra phải mới.

```powershell
python -m backend.attribute_review_cli --baseline <baseline-output> --baseline-revision 06504d7 --output-dir runtime/lightrag/review-30-new
python -m backend.numbered_review_cli --baseline <pre-source-body-output> --output-dir runtime/lightrag/review-602-new
```

## Giới hạn còn lại

Các quy tắc phạm vi là heuristic có bằng chứng nguồn, chưa thay thế kiểm chứng nghiệp vụ. Chưa xử lý mọi kiểu tiêu đề, bảng hoặc quy định ban hành kèm theo. Vẫn có thể bỏ sót do cách diễn đạt, dữ liệu nguồn hoặc parser. Cần bộ nhãn độc lập trước khi tuyên bố độ chính xác. Không dùng tỷ lệ có thuộc tính làm tỷ lệ đầy đủ hoặc chính xác pháp lý.
