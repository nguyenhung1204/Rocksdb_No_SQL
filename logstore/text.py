"""Tách từ cho chỉ mục toàn văn (CF idx_word).

Mỗi từ được chuẩn hóa Unicode NFC, chuyển về chữ thường; ngoài dạng có dấu còn
lưu thêm dạng bỏ dấu để tìm "thanh toan" vẫn ra "thanh toán".
"""

import re
import unicodedata

WORD_RE = re.compile(r"\w+", re.UNICODE)
MIN_WORD_LENGTH = 2
MAX_WORD_LENGTH = 64
STOP_WORDS = frozenset({
    "va", "và", "la", "là", "cua", "của", "cho", "the", "and", "for", "with", "of", "to", "in", "on", "at",
    "a", "an", "is", "by", "da", "đã", "duoc", "được", "khi",
})


def strip_accents(text):
    text = text.replace("đ", "d").replace("Đ", "D")
    decomposed = unicodedata.normalize("NFD", text)
    return unicodedata.normalize("NFC", "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn"))


def normalize_word(word):
    return unicodedata.normalize("NFC", word).lower()


def tokenize(text):
    """Trả về tập từ đã chuẩn hóa (có dấu và bỏ dấu) dùng làm khóa chỉ mục."""
    if not isinstance(text, str) or not text:
        return set()
    words = set()
    for raw in WORD_RE.findall(unicodedata.normalize("NFC", text)):
        word = raw.lower()
        if not MIN_WORD_LENGTH <= len(word) <= MAX_WORD_LENGTH:
            continue
        for variant in (word, strip_accents(word)):
            if variant not in STOP_WORDS and MIN_WORD_LENGTH <= len(variant):
                words.add(variant)
    return words


def single_word(query):
    """Nếu query là đúng một từ có thể tra chỉ mục thì trả về từ đã chuẩn hóa, ngược lại None."""
    if not isinstance(query, str):
        return None
    query = query.strip()
    found = WORD_RE.findall(unicodedata.normalize("NFC", query))
    if len(found) != 1 or found[0] != unicodedata.normalize("NFC", query):
        return None
    word = found[0].lower()
    if not MIN_WORD_LENGTH <= len(word) <= MAX_WORD_LENGTH or word in STOP_WORDS:
        return None
    return word
