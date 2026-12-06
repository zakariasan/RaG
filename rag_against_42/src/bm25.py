import math
from collections import Counter
import json


class BM25:
    """Okapi BM25, Lucene variant (same formula as bm25s by default).

    Attributes:
        k1: term-frequency saturation.
        b: document-length normalisation (0 = none, 1 = full).
    """

    def __init__(self, k1: float = 1.5, b: float = 0.75) -> None:
        """Store the parameters; call index() before top_k().

        Args:
            k1: term-frequency saturation.
            b: length normalisation.
        """
        self.k1 = k1
        self.b = b
        self.n = 0
        self.avgdl = 0.0
        self.dl: list[int] = []
        self.postings: dict[str, list[tuple[int, int]]] = {}
        self.idf: dict[str, float] = {}

    def index(self, corpus: list[list[str]]) -> None:
        """Build the inverted index and the idf of every term.

        Args:
            corpus: token list of every chunk; position = chunk id.
        """
        self.n = len(corpus)
        if self.n == 0:
            raise ValueError("We need corpus where to make index")
        self.dl = [len(doc) for doc in corpus]
        self.avgdl = sum(self.dl) / self.n
        for i, doc in enumerate(corpus):
            for term, tf in Counter(doc).items():
                self.postings.setdefault(term, []).append((i, tf))
        self.idf = {
            t: math.log(1 + (self.n - len(p) + 0.5) / (len(p) + 0.5))
            for t, p in self.postings.items()
        }

    def top_k(self, query: list[str], k: int) -> list[int]:
        """Return the ids of the k best chunks for the query tokens.

        Args:
            query: query tokens (same tokenizer as the corpus).
            k: number of chunk ids to return.

        Returns:
            Chunk ids, best score first.
        """
        scores: dict[int, float] = {}
        for term in query:
            for i, tf in self.postings.get(term, []):
                norm = self.k1 * (
                    1 - self.b + self.b * self.dl[i] / self.avgdl)
                s = self.idf[term] * tf * (self.k1 + 1) / (tf + norm)
                scores[i] = scores.get(i, 0.0) + s
        return sorted(scores, key=lambda i: -scores[i])[:k]

    def save(self, path: str) -> None:
        """Write the index to a JSON file.

        Args:
            path: output file (e.g. data/processed/bm25.json).
        """
        state = {'k1': self.k1, 'b': self.b, 'n': self.n,
                 'avgdl': self.avgdl, 'dl': self.dl,
                 'idf': self.idf, 'postings': self.postings
                 }
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(state, f)

    @classmethod
    def load(cls, path: str) -> 'BM25':
        """Read an index written by save().

        Args:
            path: file written by save().

        Returns:
            A ready-to-query BM25.
        """
        with open(path, 'r', encoding='utf-8') as f:
            state = json.load(f)
        bm = cls(state['k1'], state['b'])
        bm.n = state['n']
        bm.avgdl = state['avgdl']
        bm.dl = state['dl']
        bm.idf = state['idf']
        bm.postings = state['postings']
        return bm
