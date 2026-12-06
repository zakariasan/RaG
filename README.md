## 1. BM25 — what it is and how `src/bm25.py` implements it

### The idea
A question and a chunk "match" when they share words. Not all shared words are equal:
- **rare words matter more** (`preemption` says a lot, `the` / `vllm` say little) → **idf**
- **repeating a word helps, but less and less** (10× "cache" is not 10× better than 1×) → **k1 saturation**
- **a match in a short chunk counts more than in a long chunk** → **b length normalisation**

TF-IDF has only the first idea (and raw tf). BM25 adds the other two.

### The formula
```
idf(t)      = ln( 1 + (N − df(t) + 0.5) / (df(t) + 0.5) )
score(q, d) = Σ over query tokens t:  idf(t) · tf(t,d) · (k1 + 1) / ( tf(t,d) + k1 · (1 − b + b · dl(d) / avgdl) )
```
N = number of chunks · df(t) = chunks containing t · tf(t,d) = times t appears in chunk d ·
dl(d) = tokens in d · avgdl = average dl · k1 = 1.5 · b = 0.75.

### In the code
| Step | Where | What happens |
|---|---|---|
| tokens of every chunk | `index.py`, `index()` | `corpus_tokens[i] = tokenizer(text of chunk i)` — position i = chunk i of `chunks.json` |
| lengths | `bm25.py` `index()` | `self.dl = [len(doc) ...]`, `self.avgdl = sum / n` |
| inverted index | `bm25.py:41-42` | `Counter(doc)` gives tf per token; `postings[term].append((chunk_id, tf))` |
| idf | `bm25.py:43-45` | `math.log(1 + (n − len(p) + 0.5) / (len(p) + 0.5))`, `len(p)` = df |
| save / load | `bm25.py` `save` / `load` | JSON with k1, b, n, avgdl, dl, idf, postings (≈ 15 MB) |
| scoring | `bm25.py:60-63` | for each query token, for each `(i, tf)` in its postings: `norm = k1·(1 − b + b·dl[i]/avgdl)`, `s = idf·tf·(k1+1)/(tf+norm)`, `scores[i] += s` |
| ranking | `bm25.py:65` | `sorted(scores, key=-score)[:k]` → chunk ids |
| ids → sources | `search.py:68` | `MinimalSource(**chunks[i])` |

	1.the part of folder[:] the perpuse of it why we have in the code base,
	2.how tokenizer works what is his role can work without the tokenizer
	3.the part of bm25 the choice and how does it works in the code base
	 3.chunk nodes parts in the code base
	5. BM 25 class how does it work and sub methods
	6. meaning IoU calculate what for what are need it for correction
	7. How we implement the llm in this project.
	8. why spilitin system and user in the prompt helps us do what if we just put it directly
	9.Thinking mode off: the 0.6B model would spend its token budget on a <think> block. why?? thi happend to the ll
