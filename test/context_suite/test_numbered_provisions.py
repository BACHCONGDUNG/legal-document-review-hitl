import unittest
from backend.app.context.numbered_provisions import extract_numbered_attributes, numbered_segments


def tree(*lines):
    return {"articles": [], "source_blocks": [{"source_ref": f"block:{i+1}", "kind": "PARAGRAPH", "text": text} for i,text in enumerate(lines)]}


class NumberedProvisionTests(unittest.TestCase):
    def test_source_offsets_and_no_invented_article_or_role(self):
        source = tree("THÔNG TƯ", "Căn cứ Luật dân sự", "I. QUY ĐỊNH CHUNG", "  1. Người thừa kế có quyền phân chia di sản.", "2. Bên thuê phải thực hiện hợp đồng thuê.", "Nơi nhận:", "Người lao động phải làm việc.")
        rows = list(extract_numbered_attributes(source, "doc"))
        self.assertEqual(len(rows), 2)
        for row in rows:
            self.assertIsNone(row["article"])
            self.assertIsNone(row["clause"])
            self.assertNotIn("semantic_role", row["values"])
            self.assertEqual(row["section_label"], "I")
            block = next(b for b in source["source_blocks"] if b["source_ref"] == row["source_ref"])
            for value in row["values"].values():
                if value["status"] == "FOUND":
                    self.assertEqual(block["text"][value["start"]:value["end"]], value["value"])
        self.assertNotIn("block:7", {r["source_ref"] for r in rows})

    def test_rejects_amendment_and_unknown_document_type(self):
        for source in [tree("THÔNG TƯ", "1. Sửa đổi quy định như sau:", "2. Người thừa kế có quyền phân chia di sản."),tree("BÁO CÁO", "1. Bên thuê phải nộp hồ sơ.", "2. Bên mua phải nộp hồ sơ.")]:
            self.assertEqual(numbered_segments(source), [])

    def test_quotes_tables_annex_and_existing_articles_are_excluded(self):
        source = tree("CHỈ THỊ", "1. Bên thuê phải nộp hồ sơ.", "“Người thừa kế có quyền", "phân chia di sản.”", "2. Bên mua phải nộp hồ sơ.", "PHỤ LỤC", "3. Người sử dụng đất phải đăng ký.")
        source["source_blocks"].insert(2, {"source_ref":"table:1","kind":"TABLE","text":"Bên bán phải giao tài sản."})
        self.assertEqual({r["source_ref"] for r in extract_numbered_attributes(source,"doc")}, {"block:2","block:5"})
        source["articles"] = [{"kind":"ARTICLE"}]
        self.assertEqual(numbered_segments(source), [])

    def test_requires_numbering_sequence(self):
        self.assertEqual(numbered_segments(tree("THÔNG TƯ", "2. Bên thuê phải nộp hồ sơ.", "1. Bên bán phải nộp hồ sơ.")), [])

if __name__ == "__main__": unittest.main()
