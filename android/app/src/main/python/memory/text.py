import re

STOPWORDS = {
    "what", "is", "the", "a", "an", "of", "in", "on",
    "about", "explain", "tell", "me", "do", "you",
    "know", "please", "can", "could", "define", "how",
    "does", "this", "that", "for", "to", "and",
    "are", "tag", "element"
}


def tokenize(value):
    return set(
        re.findall(r"[a-z0-9+#.]+", value.lower())
    ) - STOPWORDS
