from app.services.chunking import chunk_text


def test_empty_text_returns_no_chunks():
    assert chunk_text("") == []


def test_whitespace_only_returns_no_chunks():
    assert chunk_text("   \n\n   \t  ") == []


def test_short_text_is_a_single_chunk():
    text = "Just one short paragraph."
    chunks = chunk_text(text, chunk_size_chars=1500, overlap_chars=200)
    assert len(chunks) == 1
    assert chunks[0].content == text
    assert chunks[0].char_start == 0
    assert chunks[0].char_end == len(text)
    assert chunks[0].index == 0


def test_paragraphs_are_packed_together_under_budget():
    text = "First paragraph.\n\nSecond paragraph.\n\nThird paragraph."
    chunks = chunk_text(text, chunk_size_chars=1500, overlap_chars=0)
    assert len(chunks) == 1
    assert "First paragraph." in chunks[0].content
    assert "Third paragraph." in chunks[0].content


def test_paragraphs_split_across_chunks_when_budget_exceeded():
    para_a = "A" * 40
    para_b = "B" * 40
    text = f"{para_a}\n\n{para_b}"
    chunks = chunk_text(text, chunk_size_chars=50, overlap_chars=0)
    assert len(chunks) == 2
    assert para_a in chunks[0].content
    assert para_b in chunks[1].content


def test_oversized_paragraph_falls_back_to_sentence_splitting():
    sentence = "This is one sentence that repeats. "
    paragraph = sentence * 10  # single paragraph, no blank lines, well over budget
    chunks = chunk_text(paragraph, chunk_size_chars=100, overlap_chars=0)
    assert len(chunks) > 1
    for c in chunks:
        assert len(c.content) <= 100 + len(sentence)  # allows one sentence's slack


def test_single_sentence_longer_than_budget_hard_splits():
    text = "x" * 500  # one giant "sentence" with no punctuation at all
    chunks = chunk_text(text, chunk_size_chars=100, overlap_chars=0)
    assert len(chunks) == 5
    for c in chunks:
        assert len(c.content) <= 100
    # Reassembling the chunks (no overlap) reproduces the original text exactly.
    assert "".join(c.content for c in chunks) == text


def test_overlap_extends_chunk_start_backward():
    para_a = "A" * 100
    para_b = "B" * 100
    text = f"{para_a}\n\n{para_b}"
    chunks = chunk_text(text, chunk_size_chars=110, overlap_chars=30)
    assert len(chunks) == 2
    # Second chunk's span reaches back into the first chunk's span (overlap),
    # and its content still ends with the whole second paragraph.
    assert chunks[1].char_start < chunks[0].char_end
    assert chunks[1].content.endswith(para_b)
    # First chunk is unaffected — nothing precedes it to overlap with.
    assert chunks[0].content == para_a


def test_char_offsets_index_into_original_text():
    text = "Paragraph one here.\n\nParagraph two here."
    chunks = chunk_text(text, chunk_size_chars=25, overlap_chars=0)
    for c in chunks:
        assert text[c.char_start : c.char_end] == c.content


def test_unicode_text_is_handled():
    text = "café — naïve\n\n日本語のテキスト"
    chunks = chunk_text(text, chunk_size_chars=1500, overlap_chars=0)
    assert len(chunks) == 1
    assert "café" in chunks[0].content
    assert "日本語" in chunks[0].content


def test_chunk_indices_are_sequential():
    text = "\n\n".join(f"Paragraph number {i} with some filler text." for i in range(20))
    chunks = chunk_text(text, chunk_size_chars=60, overlap_chars=0)
    assert [c.index for c in chunks] == list(range(len(chunks)))
