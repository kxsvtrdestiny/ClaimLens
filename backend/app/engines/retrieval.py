import re
from collections import Counter, defaultdict
from math import log1p

TOKEN_PATTERN = re.compile(r"[\u3400-\u9fff]+|\d+(?:\.\d+)?|[^\W\d_]+|[%℃]", re.UNICODE)
HAN_PATTERN = re.compile(r"[\u3400-\u9fff]")


def tokens(text):
    for match in TOKEN_PATTERN.finditer(text.casefold()):
        token = match.group()
        if HAN_PATTERN.match(token):
            yield from token
            yield from (token[index : index + 2] for index in range(len(token) - 1))
        else:
            yield token


class EvidenceIndex:
    """BM25 index over a request's selected, current document versions."""

    def __init__(self, evidence):
        self.evidence = evidence
        self.lengths = []
        self.postings = defaultdict(list)
        for index, item in enumerate(evidence):
            terms = Counter(tokens(item.content))
            self.lengths.append(sum(terms.values()))
            for term, count in terms.items():
                self.postings[term].append((index, count))
        self.average = max(sum(self.lengths) / max(len(evidence), 1), 1)

    def search(self, text, limit=5):
        scores = defaultdict(float)
        for term in sorted(set(tokens(text))):
            postings = self.postings.get(term, ())
            frequency = len(postings)
            weight = log1p((len(self.evidence) - frequency + 0.5) / (frequency + 0.5))
            for index, count in postings:
                normalization = 1.2 * (0.25 + 0.75 * self.lengths[index] / self.average)
                scores[index] += weight * count * 2.2 / (count + normalization)
        ordered = sorted(scores, key=lambda i: (-scores[i], self.evidence[i].evidence_id))
        return [self.evidence[i] for i in ordered[:limit]]
