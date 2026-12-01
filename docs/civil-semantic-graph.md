# Trích thuộc tính DOCX và nối quy định dân sự

CLI đọc DOCX từ kho cục bộ. Bộ trích v1 nhận diện cụm từ trong thân Điều, Khoản và Điểm. Mỗi bản ghi giữ ID văn bản, vị trí quy định, ID khối văn bản, đoạn trích và offset theo ký tự Python `[start, end)` trong khối. Trường thiếu căn cứ có giá trị `null` và trạng thái `NOT_FOUND`. Bộ trích v1 làm việc theo từng khối văn bản. Quy tắc bỏ qua tiêu đề, nội dung trích dẫn sửa đổi, bảng và khối chưa được parser hỗ trợ.

## Chạy lại từ gốc repo

Dùng Python 3.11 trở lên. CLI chạy ngoại tuyến bằng thư viện chuẩn. Cài dependency trong `requirements-demo.txt` để chạy các bộ test. Chọn một thư mục đầu ra mới cho mỗi lượt chạy.

```sh
python -m backend.civil_semantic_cli --verify-cases \
  --corpus data/legal-dataset-study/data/lightrag \
  --catalog data/legal-dataset-study/data/ung_vien_dan_su.csv \
  --output-dir runtime/lightrag/civil-session2

python -m unittest test.context_suite.test_civil_semantic_graph -v

for suite in unit/document_processing data_suite schema_suite context_suite demo_suite handoff_suite; do
  python -m unittest discover -s "test/$suite" -p 'test_*.py' -v || exit 1
done
```

`--verify-cases` kiểm tra bốn ca trên kho và trả mã lỗi khi một ca không đạt. Bỏ cờ này để chỉ trích thuộc tính và xét cạnh. `--corpus` quét DOCX cả trong thư mục con. `--no-catalog` dùng ID theo đường dẫn tệp. Quy tắc nối cạnh cần số hiệu văn bản từ danh mục.

| Đầu ra | Nội dung |
|---|---|
| `attributes.jsonl` | Các giá trị đã trích và nhãn ngữ nghĩa, kèm đoạn trích và offset. |
| `nodes.json` | Một bản ghi mỗi tệp, gồm SHA-256, trạng thái đọc, lý do chưa đạt, cảnh báo parser và trạng thái đối chiếu danh mục. |
| `relations.json` | Mã snapshot kho, các cạnh có dẫn chứng hai đầu và các quyết định loại hoặc yêu cầu rà soát. |
| `statistics.json` | Mẫu số, số tệp đọc được, số tệp đạt, nhóm lý do chưa đạt và số cạnh. |
| `cases.json` | Kết quả và bằng chứng cho từng ca khi bật `--verify-cases`. |

Tệp đạt khi có ít nhất một giá trị `FOUND` trong `values` truy được về DOCX. Các nhãn trong `semantic_labels` được xuất để rà soát. Tệp chỉ có nhãn vẫn được tính vào nhóm thiếu thuộc tính. `READ_ERROR` ghi lỗi đọc hoặc phân tích DOCX. `NO_PARSED_ARTICLES` nghĩa là đọc được DOCX nhưng parser chưa nhận diện được Điều trong thân chính. `NO_ATTRIBUTE_PATTERN_MATCH` nghĩa là có cấu trúc Điều nhưng bộ quy tắc chưa tìm thấy thuộc tính có căn cứ trong các đoạn được hỗ trợ. Cảnh báo và trạng thái danh mục được thống kê riêng với điều kiện đạt.

## Kết quả trên kho đầu Phiên 2

CLI dùng kho trên `main@33d8eca`. [Thống kê JSON](../data/semantic-relation-cases/results/statistics.json)

Đọc được **2.669/2.669 DOCX**. **1.726 tệp đạt (64,7%)**, vượt ngưỡng **1.335 tệp** của Phiên 2 thêm **391 tệp**. CLI xuất 75.436 bản ghi, gồm cả các bản ghi chỉ có nhãn.

| Trạng thái chưa đạt | Số tệp | Lý do |
|---|---:|---|
| `READ_ERROR` | 0 | Không phát sinh lỗi đọc DOCX. |
| `NO_GROUNDED_ATTRIBUTES` | 502 | Parser chưa nhận diện được Điều trong thân chính. |
| `NO_GROUNDED_ATTRIBUTES` | 441 | Có cấu trúc Điều, nhưng chưa khớp mẫu thuộc tính trong đoạn được hỗ trợ. |

`relation_status` trong `nodes.json` báo `HAS_RELATION`, `NEEDS_REVIEW`, `NO_RELATION_FOUND` hoặc `INSUFFICIENT_DATA`. `NO_RELATION_FOUND` áp dụng khi đã có số hiệu và thuộc tính nhưng quy tắc hiện tại chưa xác nhận được cạnh. Tệp thiếu số hiệu hoặc thuộc tính nhận `INSUFFICIENT_DATA` cùng `relation_reason`. Cạnh và quyết định loại giữ lý do riêng trong `relations.json`.

Danh mục khớp 2.665 tệp. Bốn tệp thiếu bản ghi tải thành công trong danh mục vẫn được tính vào mẫu số và chạy trích thuộc tính theo ID tệp. Ba tệp trong số đó thuộc nhóm chưa nhận diện được Điều. Một tệp có thuộc tính kèm nguồn.

## Kiểm chứng quy tắc nối cạnh

Quy tắc `LAND_SECURITY_REGISTRATION_TIME` chỉ xử lý phần giao nhau về mốc đăng ký biện pháp bảo đảm bằng **quyền sử dụng đất**. Cạnh đi từ điều khoản đặt mốc đăng ký đến điều khoản dùng mốc đó để xác định hiệu lực đối kháng với người thứ ba. Bộ nối cần số hiệu, vị trí Điều/Khoản/Điểm và đoạn nguồn khớp với vai trò đã định. Khi thiếu điều kiện hiệu lực hợp đồng ở khoản 1 Điều 23 Nghị định 21/2021/NĐ-CP, CLI trả `NEEDS_REVIEW`. [BRD §8.7](brd.md#87-hai-loại-quan-hệ-giữa-các-văn-bản) · [SRS §1.9](srs.md#19-đặc-tả-mục-tiêu-cho-nút-và-hai-loại-quan-hệ) · [Hướng dẫn gán nhãn §4.8](data-annotation-guide-hci.md#48-thuộc-tính-và-hai-loại-quan-hệ-giữa-các-văn-bản) · [Kế hoạch kiểm thử RG](test_evaluation_plan.md#ca-kiểm-chứng-hai-loại-quan-hệ--27112026)

| Ca và kết quả | Đầu đặt mốc | Đầu dùng mốc hoặc ứng viên | Kiểm tra |
|---|---|---|---|
| RG-04 · `SUPPORTED` | NĐ 99/2022, điểm a khoản 1 Điều 6, `block:60`. “ghi, cập nhật nội dung đăng ký vào Sổ địa chính” | NĐ 21/2021, khoản 2 Điều 23, `block:121`. “thời điểm đăng ký tại cơ quan có thẩm quyền […] là thời điểm biện pháp bảo đảm phát sinh hiệu lực đối kháng” | Kiểm tra số hiệu đối ứng trong toàn bộ khối văn bản parser đọc từ hai DOCX. Khoản 1 Điều 23, `block:120`, yêu cầu hợp đồng bảo đảm đã có hiệu lực pháp luật. |
| RG-05 · `REJECTED` | NĐ 99/2022, điểm a khoản 1 Điều 6, `block:60`. “ghi, cập nhật nội dung đăng ký vào Sổ địa chính” | NĐ 21/2021, khoản 5 Điều 23, `block:128`. “tài sản ký quỹ được gửi vào tài khoản phong tỏa” | Mốc phát sinh hiệu lực đối kháng của ký quỹ là sự kiện gửi tài sản. |
| RG-06 · `NO_IMPACT_SHOWN` | NĐ 99/2022, điểm a khoản 1 Điều 6, `block:60` | NĐ 21/2021, khoản 2 Điều 23, `block:121` | Chỉ kiểm tra chỉ dẫn đổi tên Sở ở khoản 1 Điều 10 tại điểm đ khoản 10 Điều 11 NĐ 18/2026. Chỉ dẫn riêng ở khoản 3 Điều 11 có sửa Điều 6 và nằm ngoài phạm vi ca này. |
| BLDS-319 · `SUPPORTED` | NĐ 99/2022, điểm a khoản 1 Điều 6, `block:60`. “ghi, cập nhật nội dung đăng ký vào Sổ địa chính” | BLDS 2015, khoản 2 Điều 319, `block:1456`. “Thế chấp tài sản phát sinh hiệu lực đối kháng với người thứ ba kể từ thời điểm đăng ký” | Phạm vi cạnh là thế chấp quyền sử dụng đất. |

Cả hai cạnh và ứng viên ký quỹ đều lấy hai đầu trực tiếp từ ba DOCX của kho. Phiên bản nguồn của từng đầu được ghi bằng đường dẫn và SHA-256. Chỉ dẫn RG-06 được đối chiếu theo chú thích 11 của văn bản hợp nhất. Phiên bản gốc trong kho ghi mốc cập nhật vào Sổ địa chính. Văn bản hợp nhất ghi cập nhật vào Cơ sở dữ liệu sau sửa đổi. Kết quả trên kho gắn với bản DOCX đã chạy. Thay phiên bản, loại tài sản, sự kiện pháp lý hoặc xét tác động của một chỉ dẫn khác cần đối chiếu lại. Các ca này kiểm tra quy tắc trong phạm vi đã nêu. Bộ quy tắc chưa phân giải vai trò qua nhiều khối hoặc tính độ chính xác cạnh trên toàn kho.

[NĐ 99/2022 trong kho](../data/legal-dataset-study/data/lightrag/99_2022_NĐ-CP.docx) · [NĐ 21/2021 trong kho](../data/legal-dataset-study/data/lightrag/21_2021_NĐ-CP.docx) · [BLDS 2015 trong kho](../data/legal-dataset-study/data/lightrag/91_2015_QH13.docx) · [Chỉ dẫn đổi tên](https://datafiles.chinhphu.vn/cpp/files/vbpq/2026/4/2161-vbhn-btp.pdf#page=13) · [Các ca kiểm chứng](../data/semantic-relation-cases/results/cases.json) · [Kết quả cạnh](../data/semantic-relation-cases/results/relations.json)
