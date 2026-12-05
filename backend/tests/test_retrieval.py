from types import SimpleNamespace

from app.engines.retrieval import EvidenceIndex


def test_bm25_ranks_chinese_and_numeric_tokens_and_ignores_nonmatches():
    evidence = [
        SimpleNamespace(evidence_id="example", content="库存统计本月处理 42 份申请"),
        SimpleNamespace(evidence_id="numbers", content="本批次包含 12 份申请"),
        SimpleNamespace(evidence_id="irrelevant", content="unrelated material"),
    ]
    index = EvidenceIndex(evidence)
    assert index.search("本月处理 42 份申请")[:2] == evidence[:2]
    assert index.search("无法命中的关键词") == []
