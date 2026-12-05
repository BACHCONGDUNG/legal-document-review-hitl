# Rà soát độ phủ thuộc tính dân sự

Mốc baseline: `06504d7`. Mẫu chẩn đoán gồm 10 tên file đầu tiên theo thứ tự chữ cái của từng nhóm: không nhận diện Điều, có Điều nhưng không có thuộc tính và chỉ có một loại thuộc tính. Mẫu có chủ đích, không đại diện thống kê cho toàn kho.

## Kết quả mẫu

30 file đã được parse lại. Mở rộng từ vựng thêm giá trị ở 4 file. 10 file không có Điều được parser nhận diện; 20 file có mẫu từ trong nguồn nhưng nằm ngoài đoạn bộ trích xét. Đây là chỉ báo phạm vi xử lý, không xác nhận nguồn đầy đủ hoặc mọi mẫu từ đều là quy định đang áp dụng.

| Nhóm | File | Loại thuộc tính trước → sau | Giá trị thêm |
|---|---|---|---|
| NO_PARSED_ARTICLES | 01_1998_TT-NHNN17-7884.docx | 0 → 0 | — |
| NO_PARSED_ARTICLES | 01_2000_CT-UB-29554.docx | 0 → 0 | — |
| NO_PARSED_ARTICLES | 01_2001_CT-TTG-23561.docx | 0 → 0 | — |
| NO_PARSED_ARTICLES | 01_2001_TANDTC-VKSNDTC-BVHTT-80429.docx | 0 → 0 | — |
| NO_PARSED_ARTICLES | 01_2001_TTLT-BTP-BCA-TANDTC-VKSNDTC-22714.docx | 0 → 0 | — |
| NO_PARSED_ARTICLES | 01_2001_TTLT-TANDTC-VKSNDTC-BTP-27879.docx | 0 → 0 | — |
| NO_PARSED_ARTICLES | 01_2002_CT-UB-71613.docx | 0 → 0 | — |
| NO_PARSED_ARTICLES | 01_2002_TT-BTP-22588.docx | 0 → 0 | — |
| NO_PARSED_ARTICLES | 01_2003_NQ-HĐTP-19859.docx | 0 → 0 | — |
| NO_PARSED_ARTICLES | 01_2004_NQ-HĐTP-19469.docx | 0 → 0 | — |
| NO_ATTRIBUTE_PATTERN_MATCH | 01_2003_QĐ-BKHCN-21744.docx | 0 → 0 | — |
| NO_ATTRIBUTE_PATTERN_MATCH | 01_2007_QĐ-BNV-14578.docx | 0 → 0 | — |
| NO_ATTRIBUTE_PATTERN_MATCH | 01_2008_QĐ-BTP-12751.docx | 0 → 0 | — |
| NO_ATTRIBUTE_PATTERN_MATCH | 01_2009_QĐ-UBND-42369.docx | 0 → 0 | — |
| NO_ATTRIBUTE_PATTERN_MATCH | 01_2013_QĐ-UBND-33808.docx | 0 → 0 | — |
| NO_ATTRIBUTE_PATTERN_MATCH | 01_2013_QĐ-UBND-86412.docx | 0 → 0 | — |
| NO_ATTRIBUTE_PATTERN_MATCH | 01_2014_QĐ-UBND-35660.docx | 0 → 1 | actor: doanh nghiệp |
| NO_ATTRIBUTE_PATTERN_MATCH | 01_2016_QĐ-UBND-96238.docx | 0 → 0 | — |
| NO_ATTRIBUTE_PATTERN_MATCH | 01_2016_QĐ-UBND-97532.docx | 0 → 0 | — |
| NO_ATTRIBUTE_PATTERN_MATCH | 01_2017_QĐ-UBND-117945.docx | 0 → 0 | — |
| ONE_FIELD | 01_1999_QĐ-BNN-7338.docx | 1 → 2 | actor: doanh nghiệp |
| ONE_FIELD | 01_2006_QĐ-UBND-74178.docx | 1 → 1 | — |
| ONE_FIELD | 01_2008_QĐ-UBND-63192.docx | 1 → 1 | — |
| ONE_FIELD | 01_2010_QĐ-UBND-76738.docx | 1 → 1 | — |
| ONE_FIELD | 01_2016_QĐ-UBND-96230.docx | 1 → 1 | — |
| ONE_FIELD | 01_2019_TTLT-BCA-BQP-BTP-VKSNDTC-TANDTC-170188.docx | 1 → 1 | — |
| ONE_FIELD | 02_2009_QĐ-UBND-43591.docx | 1 → 2 | object: quyền sở hữu; object: quyền sở hữu; object: quyền sở hữu |
| ONE_FIELD | 02_2009_QĐ-UBND-61057.docx | 1 → 1 | — |
| ONE_FIELD | 02_2010_QĐ-UBND-44554.docx | 1 → 2 | actor: hộ gia đình |
| ONE_FIELD | 02_2012_QĐ-UBND-102319.docx | 1 → 1 | — |

## Giới hạn và hướng xử lý

- Không thay đổi Parser/Linker hoặc quy tắc xác nhận cạnh. Không coi cụm từ ngoài thân đã phân tích là thuộc tính được xác nhận.
- Phân loại nguồn ngoài phạm vi thành phần mở đầu, tiêu đề, bảng, phụ lục và trích dẫn trước khi cho phép trích thêm.
- Người review cần kiểm tra các ví dụ trong JSON; chẩn đoán tự động giữ NEEDS_HUMAN_REVIEW.
- Một thuộc tính được tìm thấy chưa đồng nghĩa bộ thuộc tính đầy đủ. Các giá trị là cụm từ nguồn, chưa xác nhận được quan hệ chủ thể–hoạt động–đối tượng.

## Chạy lại

```powershell
python -m backend.civil_semantic_cli --output-dir runtime/lightrag/attribute-baseline
python -m backend.attribute_review_cli --baseline runtime/lightrag/nam-review-20261205 --baseline-revision 06504d7 --output-dir runtime/lightrag/attribute-review-new
python -m unittest test.context_suite.test_civil_semantic_graph -q
```

Baseline nodes.json và attributes.jsonl phải được sinh bằng code tại 06504d7 với cùng corpus. Lệnh đầu chỉ dùng khi đang ở đúng baseline. Không dùng đầu ra phiên bản mới làm baseline. JSON chẩn đoán chi tiết: `data/attribute-review/review-30.json`.

## Đo toàn kho cùng snapshot

CLI quét 3.692 file ở cả hai lượt. EXTRACTED tăng từ 2.361 lên 2.375 (+14); NO_ATTRIBUTE_PATTERN_MATCH giảm từ 710 xuống 696. Số bản ghi tăng từ 86.848 lên 97.955. Hai cạnh ngữ nghĩa và một quyết định loại giữ nguyên. 621 file không có Điều chưa được xử lý bởi thay đổi từ vựng. Hai DOCX đường dẫn dài vẫn nằm ngoài phạm vi quét của CLI hiện tại.

13 kiểm thử ngữ nghĩa đạt, gồm kiểm tra từ vựng mới, offset và phủ định. Kết quả chỉ đo độ phủ mẫu nhận diện, chưa đo precision/recall bằng nhãn chuyên gia.

## Nguồn ngoài thân được phân tích

CLI xuất thêm `review-candidates.json`. Mỗi ứng viên giữ ID, đường dẫn, checksum, block nguồn, region BEFORE_BODY/AFTER_BODY, nguyên văn, trường nhận diện và offset. Tất cả có trạng thái NEEDS_REVIEW và lý do OUTSIDE_PARSED_BODY. Nội dung này chưa được tính vào files_passed, field_counts hoặc dùng làm cạnh ngữ nghĩa. Người review cần phân biệt phần mở đầu, phụ lục, trích dẫn và quy định đi kèm trước khi xác nhận.

Điều này cho phép xem được nội dung hệ thống từng bỏ qua mà không tự biến mọi cụm từ trong nguồn thành quy định có hiệu lực. Chưa thay đổi parser chung; các khối ngoài thân chưa có định danh Điều/Khoản/Điểm được giữ nguyên tình trạng đó.

## Đường dẫn dài Windows

CLI chuẩn hóa đường dẫn IO sang dạng mở rộng Windows, đồng thời dùng cùng chuẩn khi đối chiếu catalog. Có kiểm thử DOCX trong đường dẫn hơn 260 ký tự và kiểm tra ứng viên ngoài cấu trúc không làm tăng số tệp đạt hoặc số cạnh.

## Kết quả sau sửa đường dẫn và bổ sung ứng viên

Đã quét đủ 3.694/3.694 DOCX; 3.689 file khớp catalog, 5 file chưa khớp. Có 2.377 file EXTRACTED, tăng 2 file so với lượt trước nhờ đọc được đường dẫn dài. Số file không có Điều vẫn 621, không khớp thuộc tính vẫn 696. Xuất 80.344 bản ghi ứng viên từ 3.387 file. Các ứng viên có thể nằm ở phần mở đầu, phụ lục hoặc nội dung trích dẫn, không được tính là thuộc tính đã xác nhận. Số cạnh vẫn là 2. Đã kiểm tra toàn bộ offset giá trị trong bản ghi ứng viên khớp nguyên văn đi kèm.

## Phân loại 602 nguồn không có Điều nhưng có ứng viên

| Nhóm | Số file | Xử lý |
|---|---:|---|
| Thân đánh số được hỗ trợ | 350 | Trích theo nhãn mục gốc, không gán Điều/Khoản |
| Cần rà cấu trúc khác | 199 | Giữ ứng viên để review |
| Có chỉ dẫn sửa đổi | 25 | Chưa tự trích phần thay thế |
| Nguồn ngắn cần kiểm tra | 13 | Chưa kết luận lỗi data chỉ theo độ dài |
| Nội dung chủ yếu trong bảng | 15 | Giữ ứng viên, chưa suy ra cấu trúc bảng |

Phân loại có thứ tự ưu tiên, không phải các kết luận pháp lý. Đã đối chiếu 20.475 giá trị với vị trí nguyên văn của bộ trích cấu trúc đánh số. Chọn 20 file đầu tiên được hỗ trợ để rà đoạn nguồn trong `data/attribute-review/structure-sample-20.json`; đây là mẫu có chủ đích, không phải đánh giá precision/recall độc lập.

## Quy tắc cấu trúc đánh số

- Chỉ dùng khi parser chưa nhận diện Điều, có tiêu đề Thông tư, Chỉ thị hoặc Nghị quyết và có mục 1 đứng trước mục 2.
- Bắt đầu tại mục 1; giữ nhãn mục và phần La Mã đúng nguồn; không tự chuyển thành Điều/Khoản/Điểm.
- Dừng tại phần ký, Nơi nhận hoặc phụ lục. Bỏ khối bảng, dòng trích dẫn và các dòng trong ngoặc kép chưa đóng.
- Văn bản có dòng chỉ dẫn sửa đổi, bổ sung, thay thế hoặc bãi bỏ được giữ để review.
- Thuộc tính ghi `extraction_scope=NUMBERED_BODY`; không cấp semantic_role nên không tự sinh cạnh mới.
- Trạng thái parser gốc được giữ. EXTRACTED chỉ xác nhận có mẫu thuộc tính trong nguồn, không xác nhận hiệu lực, độ đầy đủ hay quan hệ giữa các cụm từ.

```powershell
python -m backend.numbered_review_cli --baseline runtime/lightrag/attribute-full-extended --output-dir runtime/lightrag/numbered-review-new
python -m unittest test.context_suite.test_numbered_provisions test.context_suite.test_civil_semantic_graph -q
```

## Kết quả cuối

Cùng snapshot 3.694 DOCX sau sửa đường dẫn: số file có thuộc tính tăng từ 2.377 lên 2.727 (+350), tương đương 73,8% corpus. Còn 271 file chưa hỗ trợ cấu trúc và 696 file có Điều nhưng chưa khớp mẫu. Số bản ghi thuộc tính là 107.831. Hai cạnh ngữ nghĩa và một quyết định loại giữ nguyên. Parser chung vẫn báo FAILED ở 621 file vì không có Điều; 350 file trong số đó được bộ trích riêng nhận diện NUMBERED_BODY, không sửa trạng thái parser để che giới hạn.

Phần còn lại có 70.752 bản ghi ứng viên từ 3.363 file, giữ NEEDS_REVIEW. Không dùng số ứng viên để tăng tỷ lệ đạt. 138 ca Context đạt (5 ca bỏ qua), 17 ca Handoff đạt. Bốn ca ngữ nghĩa chuẩn giữ nguyên kỳ vọng. Không gọi nhà cung cấp AI trong lượt kiểm tra này.

Phạm vi bàn giao đã hoàn thành: công cụ rà 30 file, phân loại 602 file, mẫu 20 nguồn thật, mở rộng từ vựng, hỗ trợ cấu trúc đánh số, xử lý đường dẫn dài và kiểm tra hồi quy. Chưa tuyên bố trích đầy đủ toàn corpus hoặc xác nhận hiệu lực pháp lý. Các nhóm cấu trúc khác, bảng, phần ban hành kèm theo và độ chính xác theo nhãn chuyên gia cần phiên phát triển tiếp theo.
