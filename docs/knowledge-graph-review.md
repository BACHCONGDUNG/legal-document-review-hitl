# Bộ mẫu kiểm thử thuộc tính và quan hệ văn bản

Bộ mẫu rà soát ban đầu dùng bản chụp HCI tại `8e5793aa8a8a8f74d53d32d66eb9ae816f937fb3`, lấy từ `origin/main` trong repo cục bộ. Mỗi ca có nguyên văn, vị trí block và SHA-256 của DOCX. Nhãn kỳ vọng dựa vào nội dung trong phạm vi của ca. Mẫu được chọn có chủ đích để bắt lỗi, nên tỷ lệ khớp mẫu chỉ mô tả các ca đã chọn. Hash xác định bản chụp tệp. Nhận định về tình trạng hiệu lực của văn bản nằm ngoài phạm vi rà soát.

- [Bộ mẫu trích thuộc tính](../data/knowledge-graph-review/attribute-cases.json) giữ các nhóm thuộc tính kỳ vọng theo từng quy định và kết quả của bộ trích trên cùng đoạn.
- [Bộ mẫu quan hệ văn bản](../data/knowledge-graph-review/document-relation-cases.json) giữ 16 ca, trong đó 10 khớp kỳ vọng và 6 có sai khác. Mỗi ca ghi chiều từ văn bản chứa chỉ dẫn đến văn bản đích, phạm vi đích và kết quả xử lý. Vị trí chính là block bằng chứng đầu tiên. Chỉ dẫn kế thừa đích từ tiêu đề còn giữ block tiêu đề trong bằng chứng.

## Kết quả trên bộ mẫu thuộc tính

Lượt baseline đọc 3.694/3.694 DOCX. Có 2.928 tệp chứa ít nhất một giá trị thuộc tính có nguồn. Trong 766 tệp còn lại, 200 chưa được nhận diện cấu trúc Điều và 566 có Điều nhưng chưa khớp mẫu trong phạm vi hỗ trợ. Mã băm snapshot của lượt trích là `0468b96763f779ff61de1bcfc9f176aff7186fe6c390c2e0dedfe0874c83eb00`.

Trong 10 ca từ 5 DOCX, 4 ca khớp kỳ vọng, 3 ca khớp một phần và 3 ca sai cách gắn thuộc tính. Mẫu gồm thân có Điều/Khoản/Điểm, thân không đánh số Điều, phần kèm theo, nội dung thay thế được trích dẫn và điều khoản thi hành trong chính văn bản sửa đổi.

| Ca | Nhận định từ nguyên văn | Kết quả bộ trích |
| --- | --- | --- |
| AT-02 · BLDS, Điều 304 khoản 2 điểm b | Hai chủ thể cùng **phải** thực hiện thủ tục. “Có quyền” nằm trong cụm gọi tên một chủ thể. | Lấy “có quyền” làm từ chỉ quyền của quy định và sinh nhãn `RIGHT`. |
| AT-03 · BLDS, Điều 30 khoản 3 | Ngưỡng 24 giờ chia hai nhánh có nghĩa vụ và miễn nghĩa vụ, với ngoại lệ nằm ở nhánh thứ hai. | Ghép nghĩa vụ của nhánh từ 24 giờ với điều kiện dưới 24 giờ và ngoại lệ của nhánh sau. |
| AT-08 · BLDS, Điều 166 khoản 2 | “Chủ sở hữu không có quyền” là mệnh đề chính. Cụm “có quyền” ở sau mô tả người đang chiếm hữu. | Gán từ chỉ quyền ở mệnh đề phụ cho chủ sở hữu và sinh nhãn `RIGHT`. |
| AT-09 · BLDS, Điều 31 khoản 1 | Chủ thể, đối tượng và hành vi xuất hiện trong nguồn dù nằm ngoài mẫu từ vựng hiện tại. | Ba trường đều có cùng trạng thái `NOT_FOUND` như các trường thực sự vắng. |

## Rà soát 5 loại quan hệ văn bản

Bộ dựng tìm thấy 3.694 DOCX. Có 3.689 tệp khớp bản ghi tải thành công và đều đọc được. Năm tệp được ghi riêng với lý do `NO_SUCCESS_RECORD`. Kiểm tra toàn vẹn corpus đã đối chiếu 16.054 trích dẫn của 15.492 cạnh với các block DOCX. Kiểm tra nguồn này xác nhận nguyên văn và vị trí. Nhãn loại và phạm vi được đối chiếu riêng trên mẫu.

| Quan hệ | Cạnh | Đích có toàn văn | Đích thiếu toàn văn | Ca mẫu |
| --- | ---: | ---: | ---: | --- |
| Sửa đổi (`AMENDS`) | 288 | 201 | 87 | RV-01 đúng đích và khoản, RV-11 mất Mục II |
| Bổ sung (`SUPPLEMENTS`) | 294 | 198 | 96 | RV-02 đúng Điều 7a, RV-12 lẫn giới từ vào nhãn điểm |
| Bãi bỏ (`REPEALS`) | 249 | 153 | 96 | RV-03 đúng điểm/khoản/điều, RV-13 và RV-14 sai hoặc thiếu phạm vi |
| Dẫn chiếu (`CITES`) | 6.398 | 3.526 | 2.872 | RV-04 dẫn chiếu thủ tục, RV-06 trùng số hiệu, RV-07 thiếu đích, RV-10 trong nội dung trích |
| Căn cứ (`BASIS`) | 8.263 | 3.110 | 5.153 | RV-05 đúng văn bản căn cứ, RV-08 thiếu DOCX đích, RV-15 sót căn cứ thứ hai |
| **Tổng** | **15.492** | **7.188** | **8.304** | |

Trong 8.304 cạnh đích thiếu toàn văn, 8.145 đích nằm ngoài danh mục và 159 đích có bản ghi danh mục. Bộ dựng giữ bằng chứng phía nguồn và ghi lý do ở đầu đích. Báo cáo cũng giữ 653 lượt cần rà soát do số hiệu có nhiều ứng viên. Ví dụ RV-06 giữ cả hai ID `15220` và `41624` cho Nghị định 105/2006/NĐ-CP. Các số liệu rà soát đếm lượt ghi nhận theo nguồn.

### Sai khác trên baseline

| Ca | Vị trí nguồn | Kỳ vọng và kết quả quan sát được |
| --- | --- | --- |
| RV-13 · Bãi bỏ | NĐ 01/2017/NĐ-CP, `block:239` | Chỉ khoản 3 Điều 50 bị bãi bỏ. Phạm vi cạnh hiện lẫn cả khoản 4 và khoản 5 từ thao tác chuyển số. |
| RV-14 · Bãi bỏ | TT 01/2023/TT-BCT, `block:57` | Khoản 1 và khoản 2 Điều 2 thuộc **Phụ lục 2** kèm theo TT 18/2020/TT-BCT. Cạnh giữ Điều/Khoản nhưng thiếu định danh phần kèm theo. |
| RV-11 · Sửa đổi | TT 04/2009/TT-BKHCN, `block:8` | Đích là điểm a khoản 2 **Mục II**. Cạnh chỉ giữ điểm a và khoản 2. |
| RV-15 · Căn cứ | QĐ 01/2010/QĐ-UBND, `block:8` | Dòng nêu hai căn cứ độc lập. Cạnh tới NĐ 88/2009/NĐ-CP có mặt, cạnh tới TT 17/2009/TT-BTNMT bị bỏ sót. |
| RV-12 · Bổ sung | NĐ 01/2017/NĐ-CP, `block:90` | Các nhãn điểm là c, d và đ. Kết quả phạm vi hiện chứa “điểm c, d và đ vào”. |
| RV-09 · Ứng viên sửa đổi/bổ sung | TT 01/2007/TT-BKHCN, `block:235–236` | Nội dung nói về sửa tài liệu đơn của người nộp. Bộ dựng giữ đúng trạng thái không có cạnh nhưng đưa tiêu đề vào hàng đợi `COMPOUND_ACTION`. |

RV-16 ghi trường hợp tiêu đề tập thể cần giữ làm ngữ cảnh. Bộ dựng ghi `COLLECTIVE_AMENDMENT_HEADING` cho tiêu đề và dùng nó để phân giải văn bản đích trên các chỉ dẫn con có phạm vi rõ.

### Kết quả sau hiệu chỉnh trên cùng snapshot

Chạy lại bản chụp `8e5793a` với thay đổi ở [bộ trích quan hệ](../backend/app/context/document_graph.py), dùng lại danh mục và DOCX của lượt baseline. Cả 16 ca quan hệ đều khớp nhãn kỳ vọng ở chế độ `--strict`. Sáu ca từng lệch là RV-09 và RV-11 đến RV-15.

| Chỉ số toàn kho | Baseline | Sau hiệu chỉnh |
| --- | ---: | ---: |
| DOCX đọc được | 3.689 | 3.689 |
| Sửa đổi | 288 | 288 |
| Bổ sung | 294 | 294 |
| Bãi bỏ | 249 | 249 |
| Dẫn chiếu | 6.398 | 6.398 |
| Căn cứ | 8.263 | 9.132 |
| **Tổng cạnh** | **15.492** | **16.361** |
| Trích dẫn đối chiếu đúng block DOCX | 16.054 | 16.923 |

Bộ dựng thêm 881 cạnh căn cứ, chủ yếu từ các mục độc lập phân cách bằng dấu chấm phẩy trong cùng block. 12 cạnh căn cứ cũ chuyển sang `RELATION_OR_TARGET_UNRESOLVED` tại chính block nguồn. Nhóm này gồm dẫn chiếu nằm trong nội dung mô tả và một danh sách quyết định viết rút gọn sau dấu hai chấm. Có 238 cạnh cũ được cập nhật phạm vi. Kiểm thử hồi quy bao gồm số hiệu trùng, thiếu toàn văn, nội dung trích dẫn, mã tiểu mục nhiều cấp và phạm vi của quy chuẩn kèm theo. Số cạnh tăng là kết quả của bộ quy tắc. Mức độ chính xác trên toàn kho cần một lượt gán nhãn riêng.

Đã chạy smoke test bằng Chrome trên cổng 8002 với lượt dựng 16.358 cạnh, trước lần chỉnh cuối cho căn cứ đi cùng văn bản không có số hiệu. Luồng tìm văn bản, mở bằng chứng `dataset:56666 · block:22`, nộp S mẫu và tải báo cáo S nhiều đích đều chạy qua. Sau lần chỉnh cuối, bộ test Python chạy 409 ca, với 5 ca bỏ qua và 1 ca thất bại dự kiến.

## Kiểm tra lại

Chạy các kiểm thử tự động cho 16 ca quan hệ văn bản, 8 ca quan hệ ngữ nghĩa và 10 ca thuộc tính từ gốc repo. Bộ test nằm trong Context suite mà CI đang chạy, dùng `unittest` và in mã ca RV, SR hoặc AT khi có sai khác.

```sh
python -m unittest test.context_suite.test_knowledge_graph_samples -v
```

Test RV dựng kho nhỏ từ nguyên văn đã rà soát và chạy bộ dựng quan hệ thật. Test SR chạy CLI trên sáu DOCX đã ghim SHA-256, kiểm tra trạng thái và bằng chứng hai đầu. Test AT đối chiếu vị trí, nguyên văn, giá trị trích và các sai khác đã ghi trong mẫu. Với bản chưa có bộ đọc thân đánh số mục hoặc phần kèm theo, test AT-04 và AT-05 kiểm tra phạm vi nguồn và bộ trích từ chính đoạn đó. Các ca thuộc tính từng khớp một phần hoặc sai vẫn là các ca cần cải thiện độ chính xác.

Chạy ở gốc bản chụp `8e5793a` với Python 3.11 trở lên. Đặt `review_workspace` thành đường dẫn tuyệt đối của checkout chứa báo cáo và hai bộ mẫu. Để tái lập kết quả sau hiệu chỉnh, áp dụng thay đổi ở `backend/app/context/document_graph.py` vào bản chụp trước khi chạy. Hai lệnh dựng cần thư mục đầu ra mới.

```sh
python -m backend.document_graph_cli --mode corpus --output-dir runtime/review-direct
python -m backend.civil_semantic_cli --output-dir runtime/review-attributes
python -m test.ci.corpus_integrity --graph-dir runtime/review-direct
PYTHONPATH="$PWD" python "$review_workspace/test/ci/verify_knowledge_graph_review.py" \
  --samples "$review_workspace/data/knowledge-graph-review" \
  --graph-dir runtime/review-direct
```

Lệnh cuối đối chiếu hash và nguyên văn của mẫu thuộc tính, rồi đối chiếu kết quả của 16 ca quan hệ với cả nhãn kỳ vọng và lần chạy baseline. Thêm `--strict` để nhận mã thoát 1 khi còn sai khác với nhãn quan hệ. Các ca kiểm nhóm thuộc tính cần đọc nguyên văn và so các bản ghi ở `attributes.jsonl`, dùng `expected.groups` trong mẫu làm chuẩn.

Trên baseline, Context chạy 157 ca (bỏ qua 5), Demo chạy 53 ca và Handoff chạy 17 ca. Bốn ca pilot RG-04, RG-05, RG-06 và BLDS-319 đạt ở lượt riêng dùng `--verify-cases`.

## Phần 3 · Quan hệ ngữ nghĩa về mốc đăng ký

Quy tắc `LAND_SECURITY_REGISTRATION_TIME` tìm vai trò từ nội dung của quy định trong thân DOCX. Nhận diện vai trò độc lập với số hiệu và nhãn Điều/Khoản/Điểm. Các định danh, vị trí, nguyên văn và hash bản chụp được giữ ở cả hai đầu để đối chiếu. Chiều của quy tắc theo pilot là **quy định xác định mốc → quy định sử dụng mốc**. Kết quả dùng để xem xét liên hệ trong phạm vi quyền sử dụng đất, với `impact_status=NOT_ASSESSED`.

| Trạng thái | Điều kiện của quy tắc |
| --- | --- |
| `SUPPORTED` | Nguồn nêu mốc ghi nhận đăng ký đối với quyền sử dụng đất. Đích nêu rằng mốc đăng ký xác định thời điểm phát sinh hiệu lực đối kháng. Với câu dùng “đăng ký tại cơ quan có thẩm quyền”, điều kiện về hiệu lực hợp đồng phải có nguồn trong cùng Điều và cùng bản chụp. |
| `REJECTED` | Quy định đích nêu sự kiện khác, chẳng hạn gửi tài sản ký quỹ vào tài khoản phong tỏa hoặc nắm giữ, chiếm giữ tài sản. |
| `NEEDS_REVIEW` | Còn điều kiện về bổ sung tài sản, nhánh thay thế, ngoại lệ, loại biện pháp hoặc phạm vi từ Điều/Khoản cha chưa giải được. Cùng trạng thái áp dụng cho bản chụp lịch sử, vị trí hoặc định danh mơ hồ và thời gian ghi ở danh mục có dấu hiệu không giao nhau. |

Bộ trích bỏ trích dẫn sửa đổi, vai trò nằm trong dấu ngoặc kép và mệnh đề phủ định rõ ràng. Các dòng chỉ trùng chủ đề hoặc từ khóa chưa đủ vào tập ứng viên. Phạm vi hỗ trợ hiện tập trung vào câu hoặc đoạn có dấu hiệu rõ trong thân Điều/Khoản/Điểm. Với mục đích xác nhận điều kiện cùng Điều, văn bản có cảnh báo trùng nhãn Điều được chuyển sang rà soát. Hash và ngày từ danh mục chỉ cung cấp bằng chứng định danh và dấu hiệu thời gian của bản chụp.

### Bộ mẫu ngoài pilot

[Tám ca có nguyên văn và hash](../data/knowledge-graph-review/semantic-relation-cases.json) được gán nhãn từ sáu DOCX. Ví dụ SR-01 nối điểm a khoản 1 Điều 6 NĐ 99/2022 tới khoản 2 Điều 298 BLDS 2015 dựa vào thời điểm đăng ký. SR-02 và SR-03 bị loại vì đích dùng mốc chiếm giữ hoặc nắm giữ. SR-06 giữ Điều/Khoản/Điểm của quy định đăng ký thay đổi khi bổ sung tài sản thế chấp. SR-07 giữ hai đoạn dùng thuật ngữ giao dịch bảo đảm để tiếp tục đối chiếu phiên bản và thời gian.

### Kết quả trên snapshot của PR #17

| Chỉ số | Baseline | Sau cải tiến |
| --- | ---: | ---: |
| DOCX đọc được | 3.694 | 3.694 |
| DOCX có ít nhất một thuộc tính có nguồn | 2.928 | 2.936 |
| DOCX chưa có thuộc tính có căn cứ | 766 | 758 |
| Quan hệ đủ căn cứ theo quy tắc | 2 | 3 |
| Cặp cần rà soát | 0 | 11 |
| Cặp bị loại | 1 | 8 |

Lượt trích toàn kho sau cải tiến có độ bao phủ thuộc tính 79,48%, tính theo số DOCX có ít nhất một thuộc tính có căn cứ. Còn 758 DOCX chưa có thuộc tính có căn cứ theo bộ trích hiện tại.

Ba cặp `SUPPORTED`, tám cặp `REJECTED` và 11 cặp `NEEDS_REVIEW` là 22 quyết định trong phạm vi quy tắc `LAND_SECURITY_REGISTRATION_TIME`. Chúng chỉ phản ánh những cặp quy tắc hiện tại tìm được. Mức độ bao phủ các loại quan hệ ngữ nghĩa khác trong kho chưa được đo. Trạng thái đánh giá tác động pháp lý là `NOT_ASSESSED`.

Trong đợt rà soát theo mẫu, cả tám ca ngoài pilot khớp kỳ vọng, gồm một ca đủ căn cứ, hai ca bị loại và năm ca cần rà soát. Bốn ca pilot RG-04, RG-05, RG-06 và BLDS-319 đạt ở lượt kiểm tra riêng.

### Duyệt lại AT-05 và cập nhật địa chỉ

Quy định kèm theo Quyết định 19/2011/QĐ-UBND có Điều 1, khoản 1 (Phạm vi điều chỉnh), tiếp theo là các nhãn 1.1., 1.2., 1.3. Duyệt địa chỉ AT-05 thành Điều 1 / khoản 1 / điểm 1.1. `source_item` chỉ giữ nhãn nguồn tương ứng với `point` và không tạo thêm cấp địa chỉ. Giữ nguyên hash DOCX, block:33 và khoảng ký tự của bằng chứng.

Sau khi hợp nhất thay đổi parser nhận diện điểm dạng số hoặc chữ kèm số, **bắt buộc dựng lại cả `runtime/kg-direct` và `runtime/kg-semantic` từ cùng bản mã và cùng kho DOCX** trước khi sử dụng UI. Các địa chỉ điều khoản cũ có thể lệch với địa chỉ hiện tại, ảnh hưởng đến dẫn chiếu và tác động gián tiếp.

### Chạy toàn kho và mở UI

Chạy từ gốc repo với Python 3.11 trở lên và các thư viện trong `requirements-demo.txt`. Chọn thư mục đầu ra mới cho mỗi lần dựng. Hai CLI mặc định đọc DOCX và danh mục CSV trong `data/legal-dataset-study/data`. Dựng cả hai kết quả từ cùng một checkout và giữ nguyên dữ liệu nguồn trong lúc chạy.

```sh
python -m backend.document_graph_cli --mode corpus --output-dir runtime/kg-direct
python -m backend.civil_semantic_cli --output-dir runtime/kg-semantic
python -m backend.shared_demo --port 8002 --document-graph-file runtime/kg-direct/document-graph.json --knowledge-graph-results runtime/kg-semantic
```

`--knowledge-graph-results` nhận thư mục kết quả toàn kho chứa `attribute-index.json`, `attributes.jsonl`, `nodes.json` và `relations.json`. Xem số liệu của lần chạy trong `statistics.json`. Đồ thị và kết quả trích phải khớp bản chụp DOCX và danh mục. Tùy chọn `--semantic-graph-cases` dành cho dữ liệu pilot RG-04 và được dùng trong một lần khởi động riêng.

1. Mở [UI tại cổng 8002](http://127.0.0.1:8002/) và chọn **Sơ đồ quan hệ văn bản**.
2. Tìm số hiệu `99/2022/NĐ-CP`, chọn văn bản trong kết quả rồi bấm **Mở thông tin văn bản**.
3. Bấm **Xem thuộc tính cùng nguồn**. Mở một dòng để kiểm tra giá trị trích, nguyên văn, vị trí trong DOCX và thông tin bản chụp. Các quyết định bị loại hoặc cần rà soát của văn bản xuất hiện trong **Quyết định ngữ nghĩa cần xem** khi có dữ liệu.
4. Chọn bộ lọc **Quan hệ ngữ nghĩa** và bấm một cạnh để mở bằng chứng ở hai đầu cạnh (đầu xác định mốc và đầu sử dụng mốc). Đồ thị hiển thị cạnh ngữ nghĩa khi trạng thái là `SUPPORTED` và bằng chứng đã qua kiểm tra.

### Tái lập phần 3

Dùng kết quả toàn kho vừa dựng để đối chiếu tám ca ngoài pilot. Chạy riêng lượt pilot để kiểm tra bốn ca đã ghim nguồn.

```sh
python -m backend.civil_semantic_cli --verify-cases --output-dir runtime/review-semantic-pilot
python -m test.ci.verify_knowledge_graph_review --samples data/knowledge-graph-review --semantic-relations runtime/kg-semantic/relations.json --strict
```

## Rà soát quy định liên quan theo từng chỉ dẫn sửa đổi

Báo cáo cấp S dùng câu dẫn của khoản hoặc tiêu đề Điều bao ngoài nếu chỉ dẫn con thiếu số hiệu và ngữ cảnh xác định được đích. Khi đối chiếu V1, vị trí phải khớp duy nhất theo Điều, Khoản, Điểm. Giao diện giữ trích đoạn chỉ dẫn, câu dẫn được dùng và vị trí nguồn. Chỉ dẫn mơ hồ, vị trí thiếu hoặc trùng và phạm vi Mẫu hay Phụ lục chưa hỗ trợ được ghi riêng cùng lý do.

Cạnh dẫn chiếu đi từ B tới V1. Bước kiểm tra đọc lại câu dẫn chiếu của B và đối chiếu vị trí trong đúng bản chụp. Cạnh ngữ nghĩa nối quy định xác định mốc đăng ký với quy định sử dụng mốc. Khi V1 xác định mốc, hệ thống kiểm tra quy định B sử dụng mốc đó. Thay đổi chữ phải chạm phần xác định mốc trong đoạn đã kiểm chứng. Khi đạt điều kiện, người dùng mở được chỉ dẫn trong S, vị trí bị sửa trong V1, phần trước và sau, vị trí liên quan trong B và căn cứ kèm theo. Trạng thái hiển thị là **Cần rà soát**.

| Ca | Phần đã đối chiếu | Kỳ vọng |
| --- | --- | --- |
| RG-07 | Điểm a khoản 1 Điều 6 của 99/2022/NĐ-CP và khoản 2 Điều 23 của 21/2021/NĐ-CP | Có mục cần rà soát với bằng chứng S, V1, B và điều kiện áp dụng. |
| RG-06 | Chỉ dẫn thay tên tại khoản 1 Điều 10 của 99/2022/NĐ-CP và cạnh dùng mốc tại Điều 6 | Không có mục cần rà soát từ chỉ dẫn này. |
| Dẫn chiếu trực tiếp | Cùng điểm a, khác điểm, khác khoản hoặc chỉ ghi số Điều | Chỉ nhận dẫn chiếu đủ rõ tới phần đã sửa. |
| Khác bản chụp | Số hiệu V1 khớp nhưng SHA-256 khác | Ghi giới hạn, giữ bằng chứng trực tiếp và không dùng cạnh của phiên bản khác. |

Test dùng V1 và B có hash được ghim trong kho. Hai tệp S sinh từ dữ liệu ca chỉ chứa chỉ dẫn cần thử. RG-07 giữ nguyên các phần ngoài thay đổi được kiểm tra để xác định liên hệ với đúng mốc đăng ký. Các tệp S này phục vụ kiểm thử theo phạm vi ca.

```sh
python -m unittest test.context_suite.test_indirect_review -v
python -m test.ci.indirect_review_smoke
python -m test.ci.indirect_review_smoke --chromium-channel chrome --video runtime/rg06-rg07.webm
```
