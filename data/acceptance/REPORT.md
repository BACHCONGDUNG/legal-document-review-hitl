# Kết quả nghiệm thu sau cải tiến thao tác nguyên tử

**10 ca PASS theo phạm vi nghiệm thu cục bộ, 0 ca FAIL, 0 ca BLOCKED.** Không đồng nghĩa đã nghiệm thu pháp lý hoặc UI toàn luồng.

Ứng dụng dựa trên main `474f74621d0cfbde0203906dd9397c27b6b3b5aa` cộng thay đổi cục bộ chưa commit. Hash diff và từng file ứng dụng nằm tại `evidence/run.json`; không chỉ dựa vào SHA main để tái tạo bản chạy. Đáp án nguồn trong `cases.json` không thay đổi; nguồn và lịch sử V1 vẫn chờ duyệt pháp lý. Báo cáo trước các đợt sửa được giữ ở [baseline/REPORT.md](baseline/REPORT.md).

## Phương pháp

Chạy API thật trong tiến trình bằng TestClient. Demo cũ dùng runner cục bộ; demo dùng chung chạy service thật với settings rỗng và fallback cục bộ, không provider giả. Kho kiểm soát thay riêng hàm nạp catalog bằng Candidate của các DOCX thật được ca cho phép; không giả phản hồi nghiệp vụ. Socket ra ngoài bị chặn, loopback được phép cho Windows asyncio; lượt hoàn tất không có lần thử kết nối ra ngoài. Lượt API không chạy trình duyệt. Lượt riêng đã dùng Edge headless có sẵn để kiểm hiển thị hiệu lực ca10, chỉ cho request localhost. Không gửi văn bản tới API trả phí.

## Từng ca

| Ca | Kết quả | Quan sát |
| --- | --- | --- |
| AC-01 | PASS | Sau sửa: định vị Điều 10, before/after có nội dung, after QUOTED khớp hai khoản S; có Text Diff và bằng chứng. PASS ở backend, pháp lý lịch sử vẫn PENDING. |
| AC-02 | PASS | Điều 19a được nhận là ADD, trước không tồn tại; nội dung mới nguyên văn, vị trí sau Điều 19, bằng chứng anchor và Text Diff đầy đủ. |
| AC-03 | PASS | Tách AMEND khoản 6 và ADD khoản 6a,6b; ghép đúng ba phần trích dẫn; ba ID riêng dùng chung bằng chứng chỉ dẫn; cả ba có Text Diff. |
| AC-04 | PASS | Tách AMEND khoản 1 và REPEAL khoản 2; phần bãi bỏ có before, after=None và ABSENT, có Text Diff, không báo hoàn tất pháp lý. |
| AC-05 | PASS | Đã xử lý phạm vi văn bản: Cục Bản quyền tác giả… có 19 lần khớp nguyên văn, 19 vị trí/diff riêng; hai cụm Bộ/Sở không khớp nguyên văn và được giữ PHRASE_NOT_FOUND, không tự chuẩn hóa để thay. PASS phạm vi backend, không kết luận pháp lý không tác động. |
| AC-06 | PASS | API nhận đúng 05/2011 và 22/2010; trạng thái NEEDS_CONFIRMATION/NEEDS_V1; giữ 20/17 chỉ dẫn. Đích có V1 tạo 11 text_diff; chỉ dẫn bãi bỏ Điều 7 của đích thiếu V1 được giữ. PASS giới hạn backend, không xác nhận UI/pháp lý. |
| AC-07 | PASS | PASS với V1 dẫn xuất riêng từ toàn văn VBPL có số hiệu đọc được: catalog rỗng, xác minh upload 200, so sánh PARTIAL có Text Diff, giữ S nguyên hash và hai đích. Bản raw thiếu số hiệu vẫn bị từ chối an toàn. Chưa xác minh lịch sử V1/phụ lục. |
| AC-08 | PASS | Kho chỉ có 100/2006: hai đích đều NEEDS_V1. verify-v1 từ chối bằng 422 V1_IDENTITY_MISMATCH; shared compare sai cặp FAILED, 46 OTHER_DOCUMENT, không before/after. PASS giới hạn backend. |
| AC-09 | PASS | API chỉ gom hai đích TT-BTP từ Điều 1/2; không thêm các nghị định ở phần Căn cứ. Có source_refs/quote/scope_quote. Không có kết luận tác động gián tiếp đã xác nhận. PASS giới hạn backend. |
| AC-10 | PASS | Có trích dẫn hiệu lực 15/04/2014 và chuyển tiếp Điều 3 khoản 3, dừng trước khoản 4; EffectInfo có nguồn và needs_review. Edge UI đã hiển thị mốc, hai điểm chuyển tiếp và cảnh báo chưa xác minh lịch sử V1; không nhập nội dung này vào after_text. |

## Thay đổi triển khai

- `atomic_amendments.py`: phân tích một tập mẫu chỉ dẫn thành các thao tác riêng, giữ nguyên chỉ dẫn và bằng chứng nguồn. Hỗ trợ danh sách khoản, tổ hợp sửa/thêm/bãi bỏ cấp khoản; thêm điều có nhãn và vị trí “vào sau Điều”. Chỉ ghép nội dung khi các nhãn trong trích dẫn khớp duy nhất với tập đơn vị cần sửa/thêm. Không tách nội dung quy định bằng dấu phẩy hoặc chữ “và”.
- `amendment_linker.py`: ghép từng thao tác với V1 đã xác minh nhận dạng; không thêm đơn vị đã tồn tại, không chèn nếu không có duy nhất cấp cha/anchor, không bịa ID cho đơn vị mới. Chỉ dẫn hỗn hợp chưa phân tích được giữ UNRESOLVED. Ca thay toàn điều có trích dẫn bắt đầu bằng khoản được giữ như đợt sửa trước.
- `demo_runner.py`: tính diff cho ADD bằng vế cũ rỗng đã xác định và cho REPEAL bằng vế mới rỗng đã xác định. Báo cáo vẫn giữ before=None của ADD và after=None/ABSENT của REPEAL, không nhầm với nội dung chưa biết. Semantic/Scorer cho ADD/REPEAL để null và cần review; không tự đưa ra kết luận ngữ nghĩa.

Các thao tác con dùng ID riêng, chia sẻ `instruction.source_refs` và quote để truy ngược cùng một chỉ dẫn. Chưa thay schema công khai hoặc tự chế ID đơn vị mới như thể đã có trong V1. Chưa tạo bản hợp nhất toàn văn.

## Kết quả quan sát

Demo dùng chung: S09 từ 16 chỉ dẫn ban đầu tạo 38 mục, 35 mục có Text Diff (sau cải tiến nguyên tử nhưng trước thay cụm từ: 20 mục, 16 Text Diff). S10 tạo 46 mục thao tác từ 37 chỉ dẫn, 11 mục có Text Diff (trước: 5). Cả hai vẫn PARTIAL, không phải hoàn tất toàn văn bản. Lookup vẫn giữ 20/17 chỉ dẫn của hai đích TT-BTP; số chỉ dẫn không đồng nghĩa số thao tác con.

Demo cũ vẫn chưa xác minh được số hiệu V1 của hai bản sao nguồn theo mẫu header yêu cầu, nên FAILED; demo dùng chung dùng nhận dạng hash catalog và xử lý được phần cục bộ. Nhận dạng file không xác minh lịch sử hiệu lực V1. HTTP 200 không đồng nghĩa report SUCCESS.

## Giới hạn còn lại

- AC-05 đã đạt cho phép thay nguyên văn không có locator và có câu dẫn xác minh văn bản. Chưa hỗ trợ mọi cách diễn đạt phạm vi, cụm từ qua nhiều block hoặc tự chuẩn hóa dấu/chính tả. Vị trí không có duy nhất đơn vị cấu trúc giữ để review.
- AC-10 đã đạt trích xuất/hiển thị theo nguồn thật. Chưa có bộ máy tính hiệu lực, xác minh lịch sử V1 hoặc quyết định điều khoản chuyển tiếp áp dụng cho từng thao tác.
- AC-07 đã đạt với đầu vào upload dẫn xuất có số hiệu lấy từ VBPL, catalog vẫn rỗng. V1 raw cũ không tự được nâng thành nguồn đã xác minh.
- Mẫu thao tác nguyên tử mới giới hạn ở cấp khoản và thêm điều sau điều; chưa hỗ trợ mọi kiểu điểm thập phân, danh sách điều, lặp lại từ “khoản” trong danh sách hoặc cách diễn đạt vị trí chèn khác. Trường hợp chưa phân tích chắc chắn phải giữ để review.
- Chưa giải quyết xung đột giữa nhiều chỉ dẫn cùng nhắm một đơn vị, phiên bản trung gian, phạm vi ban hành kèm theo trong pipeline so sánh hoặc tính toán hiệu lực theo thời điểm. Không áp dụng tuần tự để tự tạo bản hợp nhất.
- Mỗi PASS là đáp ứng phạm vi ca tại backend với nguồn cục bộ; không dùng tỷ lệ 9/10 làm độ chính xác chung của dự án.

## Kiểm thử và chạy lại

40 kiểm thử demo đạt; bộ nhận đích có 9 kiểm thử đạt, 3 bỏ qua theo điều kiện sẵn có (không tính là đã đạt). Bằng chứng nguyên bản nằm ở `evidence/`, bản chấm ở `results.csv` và `assessment.json`.

```powershell
& "$env:USERPROFILE\.venvs\hci-demo\Scripts\python.exe" .\data\acceptance\validate_sources.py
& "$env:USERPROFILE\.venvs\hci-demo\Scripts\python.exe" .\data\acceptance\run_local.py
```

Chạy lại sẽ ghi đè phản hồi evidence, không tự chấm lại results.csv. Phải đối chiếu và cập nhật bản chấm sau mỗi thay đổi ứng dụng. Chưa commit/push, chưa thay main.

## Bổ sung thay cụm từ phạm vi văn bản

Chỉ nhận mẫu lệnh thay nguyên văn không kèm locator, kế thừa đích từ câu dẫn đã xác minh. Không đọc số hiệu/tên văn bản nằm trong cụm từ được trích làm đích sửa đổi. Mỗi lần khớp có block nguồn và offset [start,end), chọn duy nhất đơn vị sâu nhất sở hữu block để tránh đếm lặp Điều/khoản. Before/after là block chứa lần khớp; mỗi mục chỉ thay một lần trên bản gốc, không phải các bước nối tiếp để tạo bản hợp nhất. Các lần khớp cùng block vì vậy có chung before nhưng offset khác nhau.

19 lần thay Cục Bản quyền tác giả… đã được đếm độc lập từ DOCX nguồn và đối chiếu với 19 mục có diff. Hai cụm còn lại không khớp nguyên văn được báo PHRASE_NOT_FOUND, không phải kết luận không có thay đổi pháp lý. Lần khớp ngoài cấu trúc xác định được được giữ PHRASE_OWNER_NOT_UNIQUE. Hơn 500 lần khớp cho một chỉ dẫn thì báo PHRASE_MATCH_LIMIT và chưa áp dụng chỉ dẫn đó; không cắt bớt rồi báo hoàn thành.

45 kiểm thử demo đã đạt trước khi bổ sung giới hạn số lần khớp; bộ 6 kiểm thử thay cụm từ, gồm giới hạn mới, đã đạt sau cùng. Bộ nhận đích đạt 9, bỏ qua 3. Nguồn, mã và bằng chứng được ghim lại tại evidence/run.json.

## Bổ sung hiệu lực và chuyển tiếp

`effect_extractor.py` đọc phần thi hành/hiệu lực/chuyển tiếp của S, loại nội dung QUOTATION/QUOTED_CONTENT, chỉ nhận các mẫu nêu hiệu lực của chính văn bản này và mục chuyển tiếp có nhãn rõ. Trích dẫn giữ nguyên văn và source_refs; chuyển tiếp dừng trước khoản tiếp theo. Không suy ngày áp dụng từ ngày ký hoặc ngày được dẫn ở căn cứ. Không chuyển thông tin hiệu lực của văn bản đích trong trích dẫn thành hiệu lực của S.

Dùng EffectInfo đã có, không thay schema công khai. Thông tin được gắn vào các mục như bối cảnh của S với phạm vi từng thao tác chưa xác minh; tất cả needs_review=True. Không tự chuẩn hóa thành lịch hiệu lực, không tự tính ngày theo “sau N ngày”, không ghép điều khoản này vào before/after của V1. Nếu không trích được theo mẫu thì cảnh báo EFFECT_INFO_NOT_EXTRACTED, không kết luận không có quy định hiệu lực. Chưa có điểm trả EffectInfo cấp S khi không nhận được bất kỳ AmendmentItem nào.

UI có mục “Hiệu lực và chuyển tiếp trích từ S · cần kiểm tra”. Đã chạy Edge headless với case10 và đối chiếu mốc 15/04/2014, cả hai điểm chuyển tiếp, ranh giới trước khoản 4 và cảnh báo lịch sử V1. Xem [ảnh kiểm tra](evidence/effect-ui.png), [biên bản UI](evidence/effect-ui.json), script run_effect_ui.py. Đây không phải nghiệm thu toàn bộ UI hoặc AC-07.

50 kiểm thử demo đã đạt sau tích hợp (gồm nguồn thật, loại câu trong trích dẫn và ranh giới chuyển tiếp); node --check demo.js đạt. Bản ứng dụng/UI và script được ghim hash. AC-07 được kiểm tiếp ở phần cập nhật nguồn bên dưới; không coi dự án đã nghiệm thu toàn diện hoặc đáp án pháp lý đã được duyệt.

## AC-07: mở chặn bằng đầu vào có nguồn nhận dạng

Đã đối chiếu https://vbpl.vn/botuphap/Pages/vbpq-toanvan.aspx?ItemID=26170: nguồn hiển thị có số hiệu trong phần đầu. Giữ nguyên raw/corpus cũ; thêm bản dẫn xuất riêng từ văn bản hiển thị, URL, snapshot chữ và hash trong official-sources/. Snapshot này không phải HTML/PDF gốc; layout/ranh giới đoạn thay đổi, phụ lục được dẫn qua liên kết chưa bao gồm. Không xác nhận phiên bản lịch sử.

Tiêu chí AC-07 và kho rỗng giữ nguyên. Ghim thêm sources.V10_OFFICIAL_DERIVED và upload_v1 cho ca này để chỉ rõ file nộp ở đường thành công. Đây là bổ sung đầu vào có xuất xứ, không sửa DOCX cũ hoặc bỏ xác minh. Chạy Edge: nhận đúng hai đích NEEDS_V1; upload xác minh 200 bằng số hiệu thật trong file, không dùng catalog; compare trả PARTIAL có Text Diff; đích còn lại vẫn cho bổ sung V1; S gửi lại giữ nguyên hash. Biên bản/screenshot: evidence/empty-catalog-official-ui.json và .png; script run_empty_catalog_official_ui.py.

Đường kiểm tra raw cũ vẫn lưu riêng: thiếu số hiệu, verify trả 422, không gọi compare sai, S và hai đích vẫn còn. Xem evidence/empty-catalog-ui.json. Vì vậy không tuyên bố mọi file raw đã dùng được khi thiếu catalog.

Trạng thái 10/10 chỉ áp dụng bộ ca hẹp với đầu vào và phạm vi đã ghi, trong đó AC-07 sử dụng nguồn dẫn xuất mới. Không phải nghiệm thu toàn bộ hệ thống, không phải độ chính xác toàn corpus, không phải xác minh pháp lý lịch sử V1. Lượt này không sửa logic sản phẩm, không commit/push.
