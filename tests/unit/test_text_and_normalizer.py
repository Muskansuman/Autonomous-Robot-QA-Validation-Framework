from retrieval_platform.common.text import find_identifiers, tokenize
from retrieval_platform.ingestion.normalizer import normalize_code, normalize_text


def test_identifiers_kept_whole_and_split():
    toks = tokenize("Alarm NX-ALM-2041 on ge-0/0/1")
    assert "nx-alm-2041" in toks and "2041" in toks and "ge-0/0/1" in toks and "ge" in toks


def test_syslog_mnemonic_tokens():
    toks = tokenize("%OSPF-4-MTU_MISMATCH")
    assert "ospf-4-mtu_mismatch" in toks and "mismatch" in toks and "mtu" in toks


def test_stopwords_removed_but_not_technical_terms():
    assert tokenize("what is the MTU") == ["mtu"]


def test_find_identifiers():
    ids = find_identifiers("see NX-ALM-3012 and %BGP-3-NOTIFICATION on ge-0/0/0")
    assert "NX-ALM-3012" in ids and "%BGP-3-NOTIFICATION" in ids and "ge-0/0/0" in ids


def test_normalize_preserves_technical_tokens():
    assert normalize_text("hot-\nswappable  “ge-0/0/1” ") == 'hot-swappable "ge-0/0/1"'
    assert normalize_text("range 10- 20") == "range 10- 20"  # only lowercase word breaks are joined


def test_normalize_code_keeps_indentation():
    assert normalize_code("router ospf 1   \n router-id 1.1.1.1\n") == "router ospf 1\n router-id 1.1.1.1"
