from app.knowledge.policy_index import PolicyIndex


def test_policy_index_sub_50ms_and_accuracy():
    idx = PolicyIndex()
    assert len(idx.clauses) >= 20

    cases = [
        ("failed UPI debit auto reversal T+1 penalty", "RBI-DPSS-629-UPI"),
        ("EMI bounce charge waiver 590 manager", "SOP-EMI-WAIVER-04"),
        ("gold loan 75% LTV cap IBJA revaluation", "RBI-GL-LTV-75"),
        ("KYC freeze salary account Video-CIP unfreeze", "RBI-KYC-VCIP-16"),
        ("senior citizen premature FD penalty", "RBI-FD-SENIOR-PREM"),
        ("unauthorized fraud 1930 zero liability", "RBI-CYBER-1930-ZERO"),
    ]
    for query, expected_clause in cases:
        res = idx.search(query, top_k=3)
        assert res["latency_ms"] < 50.0, f"Latency {res['latency_ms']}ms exceeded 50ms budget"
        clause_ids = [m["clause_id"] for m in res["matches"]]
        assert expected_clause in clause_ids, f"Expected {expected_clause} in {clause_ids}"
