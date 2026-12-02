from app.embed import document_text, query_text


def test_document_text_uses_the_passage_prefix():
    text = document_text("Horse", "Figure", "China", "Earthenware", "", "Horses|Animals")
    assert text == "passage: Horse. Figure. China. Earthenware. Horses, Animals."


def test_document_text_skips_blank_fields():
    text = document_text("  ", "Coin", "", "Gold", "James Longacre", "")
    assert text == "passage: Coin. Gold. James Longacre."


def test_document_text_turns_tag_pipes_into_commas():
    assert "|" not in document_text("A", "B", "", "", "", "x|y|z")


def test_query_text_uses_the_query_prefix():
    assert query_text("  armor for a child ") == "query: armor for a child"
