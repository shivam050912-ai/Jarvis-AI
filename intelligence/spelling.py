"""Conservative offline spelling correction for user search prompts."""
from dataclasses import dataclass
from pathlib import Path
import re


@dataclass(frozen=True)
class SpellingResult:
    original: str
    corrected: str
    changes: tuple = ()


class SpellCorrector:
    """Correct clear English typos without changing short acronyms or names.

    This uses a bundled general-language frequency list and conservative
    edit-distance scoring. It does not call an online spelling service.
    """
    _TOKEN = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)?")
    # Spelling decisions use a general-language frequency list and edit
    # distance. No subject names or query-specific typo shortcuts are stored.

    def __init__(self, dictionary_path=None, min_frequency=5):
        if not isinstance(min_frequency, int) or isinstance(min_frequency, bool) or min_frequency < 1:
            raise ValueError("min_frequency must be a positive integer")
        path = Path(dictionary_path) if dictionary_path else Path(__file__).parent / "data" / "en_words.txt"
        self.frequencies = {}
        if path.is_file():
            for line in path.read_text(encoding="utf-8").splitlines():
                parts = line.split()
                if len(parts) == 2 and parts[1].isdigit() and parts[0].isalpha():
                    frequency = int(parts[1])
                    if frequency >= min_frequency:
                        self.frequencies[parts[0].casefold()] = frequency
        self._by_first = {}
        self._by_last = {}
        for word in self.frequencies:
            self._by_first.setdefault((word[0], len(word)), []).append(word)
            self._by_last.setdefault((word[-1], len(word)), []).append(word)

    @staticmethod
    def _distance(first, second, limit):
        """Optimal-string-alignment distance with adjacent transpositions."""
        if abs(len(first) - len(second)) > limit:
            return limit + 1
        previous_previous = None
        previous = list(range(len(second) + 1))
        for i, char_a in enumerate(first, 1):
            current = [i]
            row_min = i
            for j, char_b in enumerate(second, 1):
                cost = 0 if char_a == char_b else 1
                value = min(
                    previous[j] + 1,
                    current[j - 1] + 1,
                    previous[j - 1] + cost,
                )
                if (
                    previous_previous is not None and i > 1 and j > 1
                    and char_a == second[j - 2] and first[i - 2] == char_b
                ):
                    value = min(value, previous_previous[j - 2] + 1)
                current.append(value)
                row_min = min(row_min, value)
            if row_min > limit:
                return limit + 1
            previous_previous, previous = previous, current
        return previous[-1]

    def _suggest(self, word):
        if len(word) < 4 or word in self.frequencies:
            return None
        # Do not "correct" a valid regular plural to its more frequent
        # singular form merely because the bundled list lacks the plural.
        if len(word) > 4 and word.endswith("s") and not word.endswith("ss"):
            singular = word[:-1]
            if singular in self.frequencies:
                return None
        # Preserve productive prefixes and lexical endings. A common root is
        # not evidence that the longer form is misspelled (asexual/sexual).
        for prefix in ("a", "an", "anti", "dis", "in", "im", "non", "pre", "post", "re", "sub", "un"):
            if word.startswith(prefix) and word[len(prefix):] in self.frequencies:
                return None
        if word.endswith("os") and (
            word[:-1] in self.frequencies or word[:-2] in self.frequencies
        ):
            return None
        if len(word) > 6 and word.endswith("ies"):
            singular = word[:-3] + "y"
            if singular in self.frequencies:
                return None
        # A single edit is deliberately conservative. Uncertain longer typos
        # are left intact for provider-side spelling and fuzzy retrieval.
        limit = 1
        candidate_set = set()
        for size in range(max(2, len(word) - limit), len(word) + limit + 1):
            if limit == 1:
                candidate_set.update(self._by_first.get((word[0], size), ()))
                candidate_set.update(self._by_last.get((word[-1], size), ()))
            else:
                candidate_set.update(
                    candidate for candidate in self.frequencies
                    if len(candidate) == size and candidate[:2] == word[:2]
                )
        if not candidate_set:
            return None

        ranked = []
        for candidate in candidate_set:
            distance = self._distance(word, candidate, limit)
            if distance <= limit:
                ranked.append((distance, -self.frequencies[candidate], candidate))
        if not ranked:
            return None
        ranked.sort()
        best_distance, _best_frequency, best_word = ranked[0]
        nearest = [item for item in ranked if item[0] == best_distance]
        if len(nearest) > 1:
            first_frequency = self.frequencies[best_word]
            second_frequency = self.frequencies[nearest[1][2]]
            if first_frequency < second_frequency * 3:
                return None
        return best_word

    def correct(self, text):
        if not isinstance(text, str):
            raise TypeError("Text must be a string")
        changes = []
        matches = list(self._TOKEN.finditer(text))
        output = []
        cursor = 0
        for match in matches:
            output.append(text[cursor:match.start()])
            original = match.group(0)
            word = original.casefold()
            replacement = original

            # Do not autocorrect capitalized proper-name tokens into common
            # English words. Lowercase unknown words use the generic scorer.
            if not original.isupper() and not original[:1].isupper() and word not in self.frequencies:
                candidate = self._suggest(word)
                if candidate:
                    replacement = candidate

            if replacement != original:
                changes.append((original, replacement))
            output.append(replacement)
            cursor = match.end()
        output.append(text[cursor:])
        corrected = "".join(output)
        return SpellingResult(text, corrected, tuple(changes))
