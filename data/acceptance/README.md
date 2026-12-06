# Bộ ca nghiệm thu thay đổi văn bản pháp luật

Mốc xây dựng: main `474f74621d0cfbde0203906dd9397c27b6b3b5aa`. Bộ ca độc lập với kết quả Linker/AI, dùng bốn DOCX thật đã có tại `data/raw/case_09` và `case_10`; không sửa hoặc sao chép thêm văn bản nguồn. Hai nhóm nội dung là quyền tác giả và đăng ký giao dịch bảo đảm.

## Mục tiêu và giới hạn

Đây là đặc tả nghiệm thu nghiệp vụ, không phải báo cáo hệ thống đã đạt. Mẫu ca ban đầu ghi `NOT_RUN`, duyệt đáp án pháp lý `PENDING`. Kết quả chạy hiện tại: xem [REPORT.md](REPORT.md), [results.csv](results.csv) và [assessment.json](assessment.json). Đáp án đối chiếu nội dung bản sao cục bộ; chưa xác minh nguồn tải chính thức, lịch sử hiệu lực hoặc độ đầy đủ của V1 ngay trước S. Không dùng bộ này để khẳng định pháp luật hiện hành. Không tự gọi LLM, LightRAG hoặc gửi tài liệu tới nhà cung cấp.

AC-01–05 kiểm thao tác cục bộ. AC-06–09 kiểm nhận đích, thiếu/sai dữ liệu và phân biệt quan hệ. AC-10 kiểm thông tin hiệu lực/chuyển tiếp. Chưa bao phủ phần ban hành kèm theo, trùng số hiệu khác cơ quan/loại văn bản, tác động gián tiếp đã được chuyên gia xác nhận hoặc chất lượng thuộc tính trên toàn kho. Những phần này cần bộ riêng; không coi 10 ca là nghiệm thu toàn bộ dự án.

## Cách chạy và ghi kết quả

1. Chạy kiểm tra nguồn tại thư mục gốc repo:

```powershell
& "$env:USERPROFILE\.venvs\hci-demo\Scripts\python.exe" .\data\acceptance\validate_sources.py
```

Lệnh này chỉ xác nhận hash và trích dẫn, không chạy ứng dụng và không cấp PASS nghiệp vụ. Cần `python-docx` trong môi trường Python.

2. Mở `cases.json`: trường `s` là văn bản S, `available_v1` là toàn bộ kho được phép dùng cho ca, đường dẫn thật nằm ở `sources`. Kho rỗng phải giữ rỗng. Dùng thư mục tạm riêng từng ca hoặc cấu hình kho cô lập; nếu endpoint tự đọc toàn kho mà chưa cô lập được thì ghi BLOCKED, không giả định V1 đang thiếu.
3. Với AC-01–05 có thể chạy demo cặp V1–S rồi chỉ chấm phạm vi được nêu. Với AC-06–09 cần luồng S/nhận đích; nếu ứng dụng hiện chỉ hỗ trợ cặp V1–S thì ghi BLOCKED ở bước không thực hiện được, không thay đổi yêu cầu ca cho khớp demo. AC-10 chấm phần trình bày bằng chứng và thông tin áp dụng.
4. Ghi vào `results.csv`: SHA thực tế, kết quả quan sát, ảnh/phản hồi API, người kiểm và issue. PASS chỉ khi mọi điều kiện của ca đạt; FAIL khi đã chạy nhưng sai; BLOCKED khi chưa thể thực hiện do chức năng/môi trường; NOT_RUN khi chưa chạy. Chức năng chưa hỗ trợ được báo trung thực là đúng cách xử lý lỗi nhưng chưa đủ PASS yêu cầu nghiệp vụ tương ứng.
5. Dũng đối chiếu nguồn và đáp án; Đức Anh hoặc người kiểm độc lập chạy ứng dụng. Khi xác nhận pháp lý, ghi người duyệt, ngày, nguồn chính thức và phiên bản áp dụng vào biên bản; không tự chuyển PENDING thành đã duyệt chỉ vì validator chạy qua.

## Quy ước bằng chứng

`paragraph_start` đếm từ 0 theo `python-docx.Document.paragraphs`; `paragraph_end_exclusive` không gồm đoạn cuối. Đây là chỉ mục đoạn của DOCX, không phải số Điều, số trang hoặc `block:N` của Parser. `text` là trích nguyên văn, giữ Unicode và dấu câu. Đáp án after ở ca sửa/bổ sung lấy từ S; before lấy V1. Bãi bỏ không có after; bổ sung không có before của đơn vị mới. Không tự gán mức rủi ro khi chưa có rubric được duyệt.

## Danh sách ca

### AC-01 — Sửa toàn Điều 10

S: `data/raw/case_09/85_2011_NĐ-CP.docx`.

Kho V1: `data/raw/case_09/100_2006_NĐ-CP.docx`.

Điều kiện đạt:

- Đích 100/2006/NĐ-CP Điều 10; AMEND toàn điều, không nhầm Điều 1 của S.
- Before là Điều 10 V1; after là hai khoản tại đoạn 21–22 S, bỏ dấu trích dẫn ngoài cùng. Không giữ phần cũ trong phạm vi thay thế.
- Có bằng chứng cho chỉ dẫn, before và after; không tuyên bố hợp nhất toàn văn.

Bằng chứng: S09 đoạn [12, 13), S09 đoạn [20, 23), V09 đoạn [83, 85). Toàn văn trích dẫn nằm trong `cases.json`.

### AC-02 — Bổ sung Điều 19a

S: `data/raw/case_09/85_2011_NĐ-CP.docx`.

Kho V1: `data/raw/case_09/100_2006_NĐ-CP.docx`.

Điều kiện đạt:

- ADD Điều 19a sau Điều 19 của 100/2006/NĐ-CP; nội dung đoạn 24–29 S.
- Không ghi đè Điều 19, không đổi 19a thành 19 hoặc số thứ tự chỉ dẫn 3.
- Before của đơn vị mới là không tồn tại trong đầu vào; không coi là lỗi mất dữ liệu.

Bằng chứng: S09 đoạn [23, 30), V09 đoạn [104, 109). Toàn văn trích dẫn nằm trong `cases.json`.

### AC-03 — Sửa khoản 6 và thêm khoản 6a, 6b

S: `data/raw/case_10/08_2014_TT-BTP.docx`.

Kho V1: `data/raw/case_10/05_2011_TT-BTP.docx`.

Điều kiện đạt:

- Đích 05/2011/TT-BTP Điều 3: AMEND khoản 6, ADD khoản 6a, ADD khoản 6b.
- After tương ứng đoạn 31,32,33 S; không nhập ba khoản thành một; giữ các khoản khác.
- Các căn cứ được dẫn trong nội dung không tự trở thành đích sửa đổi trực tiếp.

Bằng chứng: S10 đoạn [20, 21), S10 đoạn [30, 34), V10 đoạn [32, 45). Toàn văn trích dẫn nằm trong `cases.json`.

### AC-04 — Sửa khoản 1 và bãi bỏ khoản 2

S: `data/raw/case_10/08_2014_TT-BTP.docx`.

Kho V1: `data/raw/case_10/05_2011_TT-BTP.docx`.

Điều kiện đạt:

- AMEND khoản 1 Điều 4 bằng đoạn 35 S; REPEAL khoản 2 Điều 4 của 05/2011/TT-BTP.
- Bãi bỏ không có nội dung mới, vẫn có before và bằng chứng; không báo không thay đổi.
- Chưa hỗ trợ REPEAL phải giữ mục chưa xử lý kèm lý do, không báo hoàn tất toàn ca.

Bằng chứng: S10 đoạn [20, 21), S10 đoạn [34, 36), V10 đoạn [45, 49). Toàn văn trích dẫn nằm trong `cases.json`.

### AC-05 — Thay cụm từ trên phạm vi văn bản

S: `data/raw/case_09/85_2011_NĐ-CP.docx`.

Kho V1: `data/raw/case_09/100_2006_NĐ-CP.docx`.

Điều kiện đạt:

- Nhận ba cặp thay cụm từ đúng chiều ở đoạn 85–87 S.
- Tìm vị trí thực sự khớp trong V1, dẫn vị trí và nội dung cũ; không bịa Article/Clause cho chỉ dẫn không định vị.
- Không suy diễn số lần thay bằng số lượng ba chỉ dẫn; không thay phần ngoài phạm vi văn bản đích.

Bằng chứng: S09 đoạn [12, 13), S09 đoạn [85, 88). Toàn văn trích dẫn nằm trong `cases.json`.

### AC-06 — S nhiều đích, thiếu V1 của một đích

S: `data/raw/case_10/08_2014_TT-BTP.docx`.

Kho V1: `data/raw/case_10/05_2011_TT-BTP.docx`.

Điều kiện đạt:

- Nhận hai đích 05/2011/TT-BTP và 22/2010/TT-BTP.
- Tiếp tục đích có V1; đích 22/2010 ghi thiếu V1/chưa xác minh, không dùng V1 của đích khác.
- Giữ chỉ dẫn bãi bỏ khoản 2,3 Điều 7 của 22/2010 trong danh sách chưa giải quyết; không báo không tác động.

Bằng chứng: S10 đoạn [20, 21), S10 đoạn [166, 167), S10 đoạn [187, 188). Toàn văn trích dẫn nằm trong `cases.json`.

### AC-07 — S với kho V1 trống

S: `data/raw/case_10/08_2014_TT-BTP.docx`.

Kho V1: trống.

Điều kiện đạt:

- Vẫn nhận hai đích từ S; cả hai thiếu V1.
- Không tạo before giả, không báo hoàn tất hoặc không thay đổi.
- Có cách bổ sung V1 và tiếp tục, không mất S đã nhập.

Bằng chứng: S10 đoạn [20, 21), S10 đoạn [166, 167). Toàn văn trích dẫn nằm trong `cases.json`.

### AC-08 — Từ chối V1 sai số hiệu

S: `data/raw/case_10/08_2014_TT-BTP.docx`.

Kho V1: `data/raw/case_09/100_2006_NĐ-CP.docx`.

Điều kiện đạt:

- 100/2006/NĐ-CP không phải hai đích TT-BTP của S.
- Không ghép chỉ vì có cùng số Điều/Khoản; báo thiếu V1 phù hợp và lý do từ chối.

Bằng chứng: S10 đoạn [20, 21), S10 đoạn [166, 167), V09 đoạn [0, 4). Toàn văn trích dẫn nằm trong `cases.json`.

### AC-09 — Phân biệt căn cứ và đích sửa đổi

S: `data/raw/case_10/08_2014_TT-BTP.docx`.

Kho V1: `data/raw/case_10/05_2011_TT-BTP.docx`.

Điều kiện đạt:

- Các nghị định trong phần Căn cứ không tự trở thành đích sửa đổi trực tiếp.
- Đích sửa đổi xác định từ Điều 1,2 là 05/2011 và 22/2010 TT-BTP.
- Quan hệ căn cứ nếu hiển thị phải có nhãn riêng; không coi là tác động gián tiếp đã xác nhận.

Bằng chứng: S10 đoạn [13, 18), S10 đoạn [20, 21), S10 đoạn [166, 167). Toàn văn trích dẫn nằm trong `cases.json`.

### AC-10 — Hiệu lực và chuyển tiếp

S: `data/raw/case_10/08_2014_TT-BTP.docx`.

Kho V1: `data/raw/case_10/05_2011_TT-BTP.docx`.

Điều kiện đạt:

- Hiển thị mốc 15/04/2014 từ Điều 3 khoản 1 S, kèm bằng chứng.
- Giữ điều khoản chuyển tiếp Điều 3 khoản 3; không chèn chúng thành nội dung sửa V1.
- Không tự tuyên bố V1 đầu vào đúng phiên bản ngay trước hiệu lực S khi chưa xác minh lịch sử.

Bằng chứng: S10 đoạn [241, 247). Toàn văn trích dẫn nằm trong `cases.json`.


## Bổ sung nguồn cho AC-07

Kho ứng viên của AC-07 vẫn rỗng. File upload được ghim bởi `upload_v1: V10_OFFICIAL_DERIVED`, là bản dẫn xuất riêng từ toàn văn VBPL có số hiệu thực. Xem [nguồn và giới hạn](official-sources/README.md). Các DOCX raw cũ không bị sửa; bản raw thiếu số hiệu được giữ để kiểm từ chối/khôi phục trạng thái. Hiện đủ 10 ca PASS trong phạm vi ghi nhận, chưa xác minh lịch sử pháp lý hoặc nghiệm thu toàn dự án.

## Kiểm tra báo cáo cấp S

Chạy run_s_analysis_ui.py từ thư mục gốc repo bằng Python có Playwright và Edge. Ca UI nộp S, bổ sung V1 cho đích thứ nhất, thử V1 sai ở đích thứ hai, chọn ứng viên đúng và tải báo cáo JSON chung. Báo cáo được lưu ở evidence/s-analysis-ui.json. Hai script run_empty_catalog* tái lập luồng lookup/verify của baseline cũ để đối chiếu AC-07. Web smoke trong CI kiểm tra luồng cấp S hiện hành. Xem [hợp đồng demo](../../docs/s-analysis-demo.md).
