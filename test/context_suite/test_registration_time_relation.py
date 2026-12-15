import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from backend.app.context.civil_semantic_graph import extract_attributes, relate


LAND_EVENT = (
    "Thời điểm có hiệu lực của đăng ký đối với quyền sử dụng đất là thời điểm "
    "cơ quan đăng ký ghi, cập nhật nội dung đăng ký vào Sổ địa chính."
)
REGISTERED_EFFECT = (
    "Trường hợp được đăng ký thì biện pháp bảo đảm phát sinh hiệu lực đối kháng "
    "với người thứ ba kể từ thời điểm đăng ký."
)
AUTHORITY_EFFECT = (
    "Thời điểm đăng ký tại cơ quan có thẩm quyền theo quy định của pháp luật liên quan "
    "là thời điểm biện pháp bảo đảm phát sinh hiệu lực đối kháng với người thứ ba."
)
CONTRACT_EFFECT = (
    "Biện pháp bảo đảm chỉ phát sinh hiệu lực đối kháng với người thứ ba "
    "trong trường hợp hợp đồng bảo đảm đã có hiệu lực pháp luật."
)


def make_document(identity, number, provisions, **metadata):
    blocks, articles = [], {}
    for index, provision in enumerate(provisions, 1):
        article, clause, text, *point = provision
        ref = f"block:{index}"
        blocks.append(dict(source_ref=ref, kind="PARAGRAPH", text=text))
        node = articles.setdefault(article, dict(kind="ARTICLE", label=article, segments=[], children=[]))
        segment = dict(source_ref=ref, start=0, end=len(text))
        clause_node = dict(kind="CLAUSE", label=clause, children=[], segments=[])
        if point:
            clause_node["children"].append(dict(kind="POINT", label=point[0], children=[], segments=[segment]))
        else:
            clause_node["segments"].append(segment)
        node["children"].append(clause_node)
    tree = dict(articles=list(articles.values()), source_blocks=blocks)
    return dict(document_id=identity, number=number, path=f"{identity}.docx",
                version_sha256="a" * 64,
                attributes=list(extract_attributes(tree, identity, number)), **metadata)


class RegistrationTimeRelationTests(unittest.TestCase):
    def setUp(self):
        self.source = make_document("dataset:source", "42/2020/NĐ-CP", [("8", "4", LAND_EVENT)])

    def target(self, text, *context, **metadata):
        return make_document("dataset:target", "43/2020/NĐ-CP",
                             [("19", "2", text), *context], **metadata)

    def test_registration_relation_matches_content_at_new_locators(self):
        target = self.target(REGISTERED_EFFECT)
        edge, = relate([target, self.source])
        self.assertEqual(edge["status"], "SUPPORTED")
        self.assertEqual(edge["direction"], "SOURCE_SETS_EVENT_USED_BY_TARGET")
        self.assertEqual((edge["source_id"], edge["target_id"]), ("dataset:source", "dataset:target"))
        self.assertEqual((edge["source"]["article"], edge["target"]["article"]), ("8", "19"))
        self.assertEqual((edge["source"]["quote"], edge["target"]["quote"]), (LAND_EVENT, REGISTERED_EFFECT))
        self.assertEqual(edge["impact_status"], "NOT_ASSESSED")
        self.assertEqual(edge["scope"]["asset"], "quyền sử dụng đất")

    def test_contract_condition_must_come_from_the_same_article(self):
        unrelated = self.target(AUTHORITY_EFFECT, ("20", "1", CONTRACT_EFFECT))
        same_article = self.target(AUTHORITY_EFFECT, ("19", "1", CONTRACT_EFFECT))
        pending, = relate([self.source, unrelated])
        confirmed, = relate([self.source, same_article])
        self.assertEqual((pending["status"], pending["context_evidence"]), ("NEEDS_REVIEW", []))
        self.assertEqual(confirmed["status"], "SUPPORTED")
        context, = confirmed["context_evidence"]
        self.assertEqual((context["article"], context["quote"]), ("19", CONTRACT_EFFECT))

    def test_holding_event_rejects_an_otherwise_similar_clause(self):
        target = self.target(
            "Cầm giữ tài sản phát sinh hiệu lực đối kháng với người thứ ba "
            "kể từ thời điểm bên cầm giữ chiếm giữ tài sản."
        )
        edge, = relate([self.source, target])
        self.assertEqual(edge["status"], "REJECTED")

    def test_shared_words_and_negated_statements_do_not_create_edges(self):
        for text in (
            "Quy định về quyền sử dụng đất, đăng ký biện pháp bảo đảm và hiệu lực đối kháng với người thứ ba.",
            "Thế chấp tài sản chưa phát sinh hiệu lực đối kháng với người thứ ba kể từ thời điểm đăng ký.",
            "Bảo lưu quyền sở hữu không phát sinh hiệu lực đối kháng với người thứ ba kể từ thời điểm đăng ký.",
        ):
            with self.subTest(text=text):
                self.assertEqual(relate([self.source, self.target(text)]), [])

    def test_denied_source_or_specific_registration_object_is_not_confirmed(self):
        denied = LAND_EVENT.replace("là thời điểm", "không phải là thời điểm")
        source = make_document("dataset:source", "42/2020/NĐ-CP", [("8", "4", denied)])
        self.assertEqual(relate([source, self.target(REGISTERED_EFFECT)]), [])
        for text in (
            AUTHORITY_EFFECT.replace("là thời điểm", "không phải là thời điểm"),
            REGISTERED_EFFECT.replace("đăng ký.", "đăng ký tàu bay."),
        ):
            with self.subTest(text=text):
                self.assertEqual(relate([self.source, self.target(text, ("19", "1", CONTRACT_EFFECT))]), [])

    def test_inline_quotation_is_not_confirmed_as_a_provision(self):
        target = self.target(f'Ví dụ được nêu: “{REGISTERED_EFFECT}”')
        self.assertEqual(relate([self.source, target]), [])

    def test_exception_and_multiple_triggers_require_review(self):
        for text in (
            "Áp dụng ngoại lệ, trừ trường hợp thế chấp tài sản phát sinh hiệu lực đối kháng "
            "với người thứ ba kể từ thời điểm đăng ký.",
            REGISTERED_EFFECT + " Cầm giữ tài sản phát sinh hiệu lực đối kháng với người thứ ba "
            "kể từ thời điểm bên cầm giữ chiếm giữ tài sản.",
        ):
            with self.subTest(text=text):
                self.assertEqual([edge["status"] for edge in relate([self.source, self.target(text)])],
                                 ["NEEDS_REVIEW"])

    def test_additional_collateral_definition_is_pending_for_an_unqualified_consumer(self):
        source = make_document("dataset:source", "41/2020/NĐ-CP", [("8", "4",
            "Trường hợp bổ sung tài sản thế chấp là quyền sử dụng đất mà không ký kết hợp đồng mới thì "
            "thời điểm có hiệu lực của việc đăng ký được xác định là thời điểm Văn phòng đăng ký đất đai "
            "ghi nội dung đăng ký thay đổi vào Sổ địa chính.")])
        decision, = relate([source, self.target(REGISTERED_EFFECT)])
        self.assertEqual(decision["status"], "NEEDS_REVIEW")

    def test_ambiguous_identity_and_same_document_are_not_confirmed(self):
        ambiguous, = relate([self.source, self.target(REGISTERED_EFFECT, identity_review="AMBIGUOUS")])
        self.assertEqual(ambiguous["status"], "NEEDS_REVIEW")
        document = make_document("dataset:both", "45/2020/NĐ-CP",
                                 [("8", "4", LAND_EVENT), ("19", "2", REGISTERED_EFFECT)])
        self.assertEqual(relate([document]), [])

    def test_catalog_windows_that_cannot_overlap_are_pending(self):
        source = {**self.source, "catalog_effective_to": "31/12/2020"}
        target = self.target(REGISTERED_EFFECT, catalog_effective_from="2022-01-01")
        self.assertEqual([edge["status"] for edge in relate([source, target])], ["NEEDS_REVIEW"])

    def test_repeated_article_label_cannot_validate_the_contract_condition(self):
        target = self.target(AUTHORITY_EFFECT, ("19", "1", CONTRACT_EFFECT),
                             parser_warnings=["DUPLICATE_ARTICLE"])
        result, = relate([self.source, target])
        self.assertEqual((result["status"], result["context_evidence"]), ("NEEDS_REVIEW", []))

    def test_generic_target_point_needs_evidence_about_inherited_scope(self):
        target = make_document("dataset:target", "43/2020/NĐ-CP",
                               [("19", "2", REGISTERED_EFFECT, "a")])
        self.assertEqual([edge["status"] for edge in relate([self.source, target])], ["NEEDS_REVIEW"])

    def test_corpus_keeps_an_alternate_snapshot_with_no_role_in_the_identity_check(self):
        import json
        from docx import Document

        from backend.civil_semantic_cli import run

        with TemporaryDirectory() as temp:
            root = Path(temp)
            for filename, text in (("source.docx", LAND_EVENT),
                                   ("alternate.docx", "1. Nội dung khác."),
                                   ("target.docx", REGISTERED_EFFECT)):
                document = Document()
                document.add_paragraph("Điều 8. Nội dung")
                document.add_paragraph(text if text.startswith("1.") else f"1. {text}")
                document.save(root / filename)
            catalog = root / "catalog.csv"
            catalog.write_text(
                "id,so_ky_hieu,download_status,download_path\n"
                "source,42/2020/NĐ-CP,success,source.docx\n"
                "alternate,42/2020/NĐ-CP,success,alternate.docx\n"
                "target,43/2020/NĐ-CP,success,target.docx\n",
                encoding="utf-8",
            )
            result_path = root / "output"
            run(root, catalog, result_path)
            result = json.loads((result_path / "relations.json").read_text(encoding="utf-8"))
        self.assertEqual(result["edges"], [])
        self.assertEqual([item["status"] for item in result["other_decisions"]], ["NEEDS_REVIEW"])
