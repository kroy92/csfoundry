"""How alike two texts' wording is, for expect_text_match. Plain code, no judge.

The score is the cosine similarity of the two texts' word counts (class 12 vectors): each text is a vector of
word counts, and the score is the cosine of the angle between the two vectors, from 0 to 1.
"""

import math
import re


def word_counts(text):
    """How many times each word is in the text, in small letters, like {"leave": 2, "days": 1}."""
    counts = {}
    for word in re.findall(r"\w+", text.lower()):
        counts[word] = counts.get(word, 0) + 1
    return counts


def cosine_similarity(text_a, text_b):
    """How alike two texts' wording is: 0 (no word in common) to 1 (the same words, equally often)."""
    counts_a = word_counts(text_a)
    counts_b = word_counts(text_b)
    # cos(angle) = (a . b) / (|a| |b|), and |a| |b| is the square root of (|a| squared times |b| squared).
    # One square root at the end keeps the sums exact, so two texts with the same words score exactly 1.
    dot = 0
    for word in counts_a:
        dot = dot + counts_a[word] * counts_b.get(word, 0)
    squared_a = squared_length(counts_a)
    squared_b = squared_length(counts_b)
    if squared_a == 0 or squared_b == 0:
        return 0.0
    return dot / math.sqrt(squared_a * squared_b)


def squared_length(counts):
    """The squared length of a vector of word counts: the sum of the squared counts."""
    total = 0
    for word in counts:
        total = total + counts[word] * counts[word]
    return total


def shortened(text):
    """At most 200 characters of a text, so a long answer does not fill a reason."""
    if len(text) > 200:
        return text[:200] + "..."
    return text
