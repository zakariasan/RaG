# task.md — how the project works (BM25, AST chunker, cache, API)

Guide with diagrams: https://claude.ai/artifact/5qv8viEz8F1bkWMVkx7SC8
Submission steps + correction walkthrough: `correction.md`
Code references below are in `rag_against_42/src/` (the submission folder). Updated 2026-12-06.

---

## 0. Still to fix in `rag_against_42/` (checked 2026-12-06)

| # | Problem | Evidence | Fix |
|---|---|---|---|
| 1 | `make lint` and `make lint-strict` fail | `flake8 .` scans `.venv`: `"pyflakes[F]" failed ... RecursionError` | add `.flake8` with `exclude = .venv,data,__pycache__,.mypy_cache` |
| 2 | `make lint-strict`: 1 mypy error | `src/generation.py:17: error: Call to untyped function "eval" in typed context [no-untyped-call]` | delete `self.model.eval()`: `from_pretrained` already returns the model in eval mode. Do **not** use `# type: ignore[no-untyped-call]`: `make lint` runs `--warn-unused-ignores` without that check and would then fail on an "unused ignore" |
| 3 | `make debug` fails | `can't open file '.../pdb'` | `uv run python -m pdb -m src` |
| 4 | no `.gitignore` in the folder | if you `git init` + push from there, `.venv/` and `data/` get committed | add one (see note below) |
| 5 | `src/api.py:39` extra `from .generation import Generator` | already imported at line 10 | remove the line |
| 6 | Makefile dataset paths | `QUESTION := data/datasets_public/public/...` | subject layout is `data/datasets/UnansweredQuestions` (README documents that). Make both match |
| 7 | message wording | `--cache must be True or False.` | the flag is `--enable_cache` |

Note on `.gitignore`: `src/index.py` reads `./.gitignore` and skips folders/files whose **name** matches a
pattern (`data/` → skips every folder named `data` inside vLLM). Measured: without a `.gitignore` 18,741 chunks,
with the old one 18,737 chunks — recall identical (private docs 0.800, code 0.530). Keep the patterns simple:
```
__pycache__/
*.py[oc]
.venv
.mypy_cache
data/
```

Checked OK in `rag_against_42/` (clean copy + private datasets): `exam_retrieval.sh` 4/4 (index 8 s,
200 questions 5 s, docs 0.800, code 0.530) · `exam_edge_cases.sh` 4/4 · `flake8 src` clean · mypy (lint flags)
`Success: no issues found in 14 source files` · README updated (own BM25, cache, API, private results).

---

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

### Why an inverted index is fast
Without it, every question would score all 18,740 chunks. With postings, a question only touches the chunks
that contain one of its tokens. A token absent from the corpus has no postings → contributes nothing →
`search "asdfghjkl"` returns an empty list instead of 10 random zero-score chunks.

### Small example
3 chunks, question `kv cache`:
```
chunk 0: "kv cache blocks kv"      dl=4   tf(kv)=2  tf(cache)=1
chunk 1: "cache config"            dl=2   tf(cache)=1
chunk 2: "lora adapter"            dl=2   (no match → never scored)
df(kv)=1 → idf high   ·   df(cache)=2 → idf lower
chunk 0 wins: it has the rare word "kv" (twice, saturated by k1); chunk 1 has only "cache", but gets
a small length bonus (dl=2 < avgdl).
```

### The tokenizer (`index.py`, `tokenizer`)
Same function for chunks and questions (otherwise nothing matches). Words `[A-Za-z0-9]+`, lowercased,
plus camelCase / acronym / digit parts, one-letter tokens dropped:
`PagedAttention` → pagedattention, paged, attention · `LoRARequest` → lorarequest, lo, ra, request ·
`get_kv_cache` → get, kv, cache. Keeping the whole word **and** the parts lets both an exact identifier
and a paraphrase match.

---

## 2. AST chunker — how `src/python_file_chunker.py` cuts a Python file

### Goal
Chunks of ≤ 2000 characters that keep whole functions/classes together, cover the whole file with no gaps,
and are expressed as character offsets `[first, last)`.

### Steps
1. **Parse** (`chunk_pfile`, line 57): `ast.parse(src)` → `tree.body` = top-level statements.
2. **Line → character** (`utils.get_offsets`, line 58): `line_offsets[n]` = index of the first character of
   line n+1. AST gives line numbers; the output needs characters.
3. **Start of each node** (lines 14-19): offset of its first line; with decorators, the first decorator line,
   so `@torch.inference_mode()` stays with its function.
4. **Cover everything** (lines 21-28): if the first node starts after the region start (comments at the top),
   add a leading piece; add the region end. Each node owns `[its start, next node's start)` → comments after a
   node stay with it, no gaps. (The loop variable named `decorators` holds the node.)
5. **Greedy packing** (lines 32-50), with one open chunk `curr`:
   - piece fits after `curr` (total ≤ max) → extend `curr`
   - piece does not fit → close `curr`, start a new one
   - piece alone > max → close `curr`; if the node has a `body` (class, def, if, with…) → **recurse** into the
     body with the same region (the `class X:` line + docstring become the leading piece); no body →
     `hard_split` by lines
6. **Last resort** (`utils.hard_split`): pack whole lines up to max; a single line longer than max is cut at
   exactly max characters. This guarantees no chunk > 2000 (one oversized source = moulinette rejects the file).

### Worked example (max = 2000)
```
imports          [0, 300)      → curr = (0, 300)
def small()      [300, 900)    → 900 − 0 ≤ 2000 → curr = (0, 900)
class Big        [900, 6000)   → 5100 > 2000 → emit (0, 900), recurse into Big.body
    header       [900, 1000)   → class line + docstring → curr = (900, 1000)
    def a()      [1000, 2500)  → 2500 − 900 ≤ 2000 → curr = (900, 2500)
    def b()      [2500, 6000)  → 3500 > 2000 → emit (900, 2500), recurse into b's body
                                 (a single statement still too big → hard_split by lines)
def tail()       [6000, 6400)  → curr = (6000, 6400) → emitted at the end
```

### Text / Markdown (`txt_file_chunker.py`)
Whole file → `hard_split`: pack whole lines up to max. Never cuts a line unless the line itself is > max.

### Chunk size trade-off (asked at the defense)
Too small → functions cut in pieces, fewer words per chunk, lower BM25 scores (code R@5 0.596 at 1000 vs 0.657 at
2000). Too large → more noise per chunk, more tokens in the prompt, and > 2000 is rejected by the moulinette.

---

## 3. Cache (bonus 4) — what we do and why it is faster

### Where the time goes without cache
| Command | Cost |
|---|---|
| `search` | Python start + load `chunks.json` (3 MB) + `bm25.json` (15 MB, ~0.5 s) + score |
| `answer` | the same + import torch/transformers + load Qwen (~6 s) + generate (~45 s on CPU) |

### What the cache stores (`utils.cache_load` / `cache_save`, `--enable_cache`, `--cache_dir`)
| File | Key | Value | Code |
|---|---|---|---|
| `data/cache/search.json` | `tokens joined \| k \| mtime of bm25.json` | list of sources | `search.py:47-54`, `71-73` |
| `data/cache/answer.json` | `question \| file:first:last of each source \| PROMPT_V` | answer text | `answer.py:44-57` |

### Why it is faster
- **search hit**: return before opening `chunks.json` and `bm25.json` → 0.90 s → 0.22 s (what is left is Python start).
- **answer hit**: the check happens **before** `from .generation import Generator` → torch and Qwen are never
  loaded, nothing is generated → 68 s → 0.19 s.

### Why it stays correct
- tokens in the key → `How to INSTALL vLLM?` = `how to install vllm` (same entry)
- `mtime(bm25.json)` in the key → re-index = new keys, old entries ignored
- exact sources + `PROMPT_V` in the answer key → other sources or a changed prompt = new answer
- broken file → `{}`; broken entry → normal search; write to `.tmp` then `os.replace` (atomic); write error → ignored
- `search_dataset` (graded path) never uses the cache; the cache is off unless `--enable_cache`

### Demo
```sh
rm -rf data/cache
time uv run python -m src search "how to install vllm" --k 5 --enable_cache   # ~0.9 s
time uv run python -m src search "how to install vllm" --k 5 --enable_cache   # ~0.2 s
time uv run python -m src answer "how to install vllm" --k 3 --enable_cache   # ~68 s
time uv run python -m src answer "how to install vllm" --k 3 --enable_cache   # ~0.2 s
```

---

## 4. HTTP API (bonus 5) — `src/api.py`

### Role
A second entry point next to the CLI. It calls the same `retrieve`, `Augmentation`, `Generator`, so CLI and
API give the same results. Nothing in indexing or search changed.

### Layers
- **FastAPI** (`app`, line 14): maps URLs to functions, reads `q` and `k` from the URL using the type hints
  (`k=abc` → 422 automatically), returns pydantic models as JSON, `/docs` demo page.
- **uvicorn** (`api_server`, line 54): opens the port, parses HTTP, calls the app.
- **nginx**: not used — it cannot run Python, it only sits in front of a server for HTTPS / public traffic.

### Routes
| Route | Does | Errors |
|---|---|---|
| `GET /search?q=&k=5` | `retrieve(q, k)` | `ValueError` → 400 (same text as CLI); bad type / missing q → 422 |
| `GET /answer?q=&k=5` | `retrieve` → `Augmentation` → `generator.generate` → `MinimalAnswer` | same |

### How it is faster than the CLI for answers
`generator` is a module-level variable (line 15). `global generator` (line 31) + `if generator is None` (line 38)
→ Qwen is loaded on the first `/answer` only and stays in memory while the server runs. The CLI loads it on
every `answer` command. Measured: load 6 s once, then ~45 s of generation per answer (the generation itself
is the slow part on a 2-core CPU, the API cannot remove that).

### Start from the CLI
`__main__.py:12-14`: a small `api_server` wrapper imports `api.py` only when that command runs, so `index` /
`search` do not import FastAPI (keeps the graded commands fast).

### Use
```sh
make api_server                                           # http://127.0.0.1:1337
curl "localhost:1337/search?q=how%20to%20install%20vllm&k=3"
curl "localhost:1337/answer?q=how%20to%20install%20vllm&k=3"
curl -i "localhost:1337/search?q=&k=3"                    # 400 Empty query
# browser: http://127.0.0.1:1337/docs
```

### Choices
`127.0.0.1` (no login, so not reachable from the network) · one process (each process would load its own
Qwen) · plain `def` routes, no threads/locks/async (one local user; FastAPI runs `def` routes in a thread pool
by itself, so a long answer does not block `/search`).
