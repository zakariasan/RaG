# task.md — RAG against the machine

Full guide (diagrams, worked examples, defense questions, HTTP API plan):
**https://claude.ai/artifact/5qv8viEz8F1bkWMVkx7SC8** (private, open with your claude.ai account)

Updated 2026-12-04 on the working tree over `43e5b9c`. All numbers below were measured
on this machine, CPU only.

---

## 1. Where we are

| Part | State | Evidence |
|---|---|---|
| Files compile, `flake8 src` | ✅ | no output |
| mypy (lint flags) | ✅ | `Success: no issues found in 13 source files` |
| `make lint` | ❌ | no `.flake8` → `flake8 .` scans `.venv`, never ends |
| `make debug` | ❌ | `python pudb -m src` looks for a file named `pudb` |
| Index ≤ 5 min | ✅ | 10.7 s, 18,737 chunks, `bm25.json` 15 MB |
| Docs recall@5 ≥ 0.80 (moulinette) | ✅ | 0.830 (R@1/3/5/10 = 0.540 / 0.760 / 0.830 / 0.880) |
| Code recall@5 ≥ 0.50 (moulinette) | ✅ | 0.657 (0.354 / 0.566 / 0.657 / 0.697) |
| 200 questions ≤ 90 s | ✅ | docs 2.5 s (100 q), code 3.3 s (99 q) |
| Own `evaluate` = moulinette | ✅ | same values at every k |
| CLI edge cases, no traceback | ✅ | 18 cases, see §5 |
| Search + answer cache (bonus 4) | ✅ | search 0.90 s → 0.22 s, answer 68 s → 0.19 s |
| Token budget for `answer` | ⚠️ | k=100 → 38,640 tokens; one query at k=99 → 41,040 > 40,960 |
| README | ⚠️ | still says `bm25s` (lines 104, 163, 216, 269), no cache section |
| HTTP API (bonus 5) | ⬜ | planned, see §7 |

## 2. To do before the defense (in order)

- [ ] **`.flake8`** at the repo root:
  ```
  [flake8]
  exclude = .venv,data,__pycache__,.mypy_cache
  ```
- [ ] **`debug` rule**: `uv run python -m pdb -m src`
- [ ] **Token budget**: cap k for `answer` / `answer_dataset` (e.g. 50 → ~19k tokens), or trim sources until the prompt fits
- [ ] **`uv remove bm25s`**, update README to describe the own `BM25` class + a cache section with the timing table
- [ ] **`make clean`**: add `rm -rf data/cache`
- [ ] **Docstrings**: `answer_dataset`, class `Augmentation`, class `Generator`, `chunk_nodes`
- [ ] **One message style**: `No Index in data/processed: run make index first`, `Index mismatch, re-index`,
      `Dataset_path Not found : …`, `--cache must be True or False.` (flag is `--enable_cache`)
- [ ] **Old index files**: `rm data/processed/*.npy data/processed/*index.json`
- [ ] Optional: `search "zzqxv"` prints `No results` instead of nothing
- [ ] Optional: rename loop variable `decorators` → `node` in `chunk_nodes`

## 3. What was done (history of this working tree)

- **Own BM25** (`src/bm25.py`) replaces `bm25s`: inverted index, Lucene idf, k1=1.5, b=0.75,
  saved as JSON. Same recall as `bm25s`.
- **Index checks**: missing index, empty index, `chunks.json`/`bm25.json` mismatch → clean messages.
- **`answer`**: output folder created only after retrieval succeeds (no empty folder left behind).
- **`search.py` cleanup**: reuse `chunk_path` / `bm_25_path`, removed the always-false `not retriever`,
  separate "empty index" message.
- **Cache (bonus 4)**: `cache_load` / `cache_save` in `utils.py`, `--enable_cache` + `--cache_dir`
  on `search`, `retrieve`, `answer`. `search_dataset` has no cache on purpose (moulinette path).
- Typos fixed: `imort json`, broken `return if …`, `ValudationError`, `sources` / `srcs`.

## 4. Concepts (short version; details in the guide)

### Pipeline
```
data/raw ─▶ walk + .gitignore ─▶ chunk (.py: AST / other: lines) ─▶ tokenizer ─▶ BM25.index
        ─▶ data/processed/chunks.json + bm25.json      (position i = same chunk in both)

question ─▶ tokenizer ─▶ BM25.top_k ─▶ chunk ids ─▶ MinimalSource list
        ─▶ search_results/*.json ─▶ moulinette / evaluate
        ─▶ Augmentation (read text, build prompt) ─▶ Qwen3-0.6B ─▶ search_results_and_answer/*.json
```
The index stores **offsets, not text**. Text is read back from `data/raw` only for the prompt.

### Chunking (subject VI.1: two strategies, ≤ 2000 chars)
- **Python** (`chunk_pfile` / `chunk_nodes`): `ast.parse` → top-level nodes. Each node owns
  `[its first line (decorator included), next node's start)`, so no gaps. Greedy packing:
  extend the open chunk while ≤ max; if one node is too big, recurse into its `body`
  (class header + docstring become the first piece); no body → `hard_split`.
- **Text / Markdown** (`chunk_txt_file` → `hard_split`): pack whole lines up to max;
  a single line longer than max is cut at max characters. This is the guarantee that no chunk exceeds 2000.
- 2000 chars: 18,737 chunks, R@5 0.830 / 0.657. 1000 chars: 37,050 chunks, 0.830 / 0.596.

### Tokenizer (`index.py`)
Same function for chunks and questions. Words `[A-Za-z0-9]+`, lowercased, plus camelCase /
acronym / digit parts, one-letter tokens dropped.
`PagedAttention` → pagedattention, paged, attention · `HTTPServer` → httpserver, http, server ·
`get_kv_cache` → get, kv, cache · `How to INSTALL vLLM?` → how, to, install, vllm, llm

### BM25 (`bm25.py`)
```
idf(t)      = ln(1 + (N − df + 0.5) / (df + 0.5))
score(q, d) = Σ idf(t) · tf · (k1 + 1) / (tf + k1 · (1 − b + b · dl / avgdl))
```
idf: rare words weigh more · k1: repeated words saturate · b: short chunks favoured.
`top_k` only visits postings of the query terms → nonsense query = no results.

### Evaluation (`evaluate.py`)
Hit = same `file_path` **and** IoU ≥ 0.05. recall@k(q) = truth sources found in top k / truth sources.
Mean over truth questions, missing question = 0. One source > 2000 chars → `valid: False`.
Never rename question ids (moulinette crashes on unknown ids).

### Answering (`augmentation.py`, `generation.py`, `answer.py`)
Prompt = system ("use ONLY the sources, say so if missing") + user (`[1]: path` + chunk text … + question).
Qwen3-0.6B, float32 on CPU, `enable_thinking=False`, greedy (`do_sample=False`), `max_new_tokens=128`.
Context window 40,960 tokens. Measured prompt sizes: k=3 → 1,207 · k=10 → 3,878 · k=50 → 19,094 · k=100 → 38,640.

### Cache (bonus 4)
| File | Key | Invalidated by |
|---|---|---|
| `data/cache/search.json` | `tokens \| k \| mtime(bm25.json)` | new words, other k, re-index |
| `data/cache/answer.json` | `question \| file:first:last of sources \| PROMPT_V` | other sources, prompt change (bump `PROMPT_V`) |

Broken file → `{}`; broken entry → normal search; atomic write (`.tmp` + `os.replace`);
write errors ignored; on an answer hit `Generator` is never imported.

## 5. Test documentation

Run from the repo root, in order. "Expect" = what was measured on 2026-12-04.

### 5.1 Install, lint, clean
```sh
make install          # expect: uv sync, no error
make lint             # expect (after .flake8): "Success: no issues found"
make clean            # expect: __pycache__ and .mypy_cache gone
```

### 5.2 Index
```sh
time make index
# expect: Ingestion complete! Indexed 18737 chunks under data/processed/   (~11 s)
```

### 5.3 Search
```sh
uv run python -m src search "how to install vllm" --k 5
# expect first line: data/raw/vllm-0.10.1/docs/getting_started/quickstart.md [0:1991]
uv run python -m src search "zzqxv"          # expect: nothing, exit 0
```

### 5.4 Batch search + recall
```sh
time make search      # expect: 2 files in data/output/search_results/UnansweredQuestions/, ~3 s each
make evaluate         # expect: docs Recall@5 0.830, code Recall@5 0.657
./moulinette-ubuntu evaluate_student_search_results \
  data/output/search_results/UnansweredQuestions/dataset_docs_public.json \
  data/datasets/AnsweredQuestions/dataset_docs_public.json --k 10 --max_context_length 2000
# expect: Student data is valid: True, Recall@5: 0.830   (code file: 0.657)
```

### 5.5 Answer
```sh
uv run python -m src answer "how to install vllm" --k 3
# expect: "Answer for the query : …" + saved file in data/output/search_results_and_answer/query/ (~68 s on CPU)
make answer           # answers both datasets with a progress bar
```

### 5.6 Cache
```sh
rm -rf data/cache
time uv run python -m src search "how to install vllm" --k 5 --enable_cache   # ~0.90 s
time uv run python -m src search "how to install vllm" --k 5 --enable_cache   # ~0.22 s
time uv run python -m src search "How to INSTALL vLLM?" --k 5 --enable_cache  # ~0.2 s (same tokens)
echo garbage > data/cache/search.json
uv run python -m src search "vllm" --enable_cache                             # still works
time uv run python -m src answer "how to install vllm" --k 3 --enable_cache   # 68 s, then 0.19 s
```

### 5.7 Edge cases (measured, all exit cleanly)
| Command | Output | Exit |
|---|---|---|
| `search ""` | `ERROR414: Empty query` | 1 |
| `search vllm --k 0` / `-3` / `abc` / `1.5` / `True` / `101` | `ERROR414: --k must be positive integer.` | 1 |
| `search vllm --save_directory /nope` | `ERROR414: No Index in data/processed: run make index first` | 1 |
| `search vllm --enable_cache yes` | `ERROR414: --cache must be True or False.` | 1 |
| `search_dataset` on `{bad` | `Error404: invalid json/dataset: … Invalid JSON` | 1 |
| `search_dataset` on `{"rag_questions":[]}` | empty result file saved | 0 |
| `search_dataset --dataset_path /nope.json` | `ERROR414: Dataset_path Not found : /nope.json …` | 1 |
| `evaluate` with a broken results file | `Error404: invalid json/dataset: …` | 1 |
| `index --max_chunk_size 0` | `ERROR414: --max_chunk_size must be an integer in 1..2000` | 1 |
| `index --files /nope` | `ERROR414: Corpus not found: /nope put the vllm in data/raw` | 1 |
| `answer_dataset --student_search_results_path /nope.json` | `ERROR414: Search results not found: …` | 1 |
| `answer` with no index | `ERROR414: …run make index…`, no folder left | 1 |
| `foo` | Fire usage help | 2 |

### 5.8 Final checklist
- [ ] `make lint` → Success
- [ ] `make debug` → pdb prompt
- [ ] `make run` → index, search, evaluate without stopping
- [ ] moulinette: valid True, docs ≥ 0.80, code ≥ 0.50
- [ ] every edge case = one clean line
- [ ] `answer` k capped under the token limit
- [ ] README: own BM25 + cache + timings
- [ ] `bm25s` gone from `pyproject.toml` / `uv.lock`
- [ ] `git status`: no data, outputs or weights

## 6. Bonus (graded only if the whole mandatory part passes)

| # | Bonus | State | Effort |
|---|---|---|---|
| 4 | Caching | ✅ done | — |
| 5 | Local HTTP API | ⬜ | easy, ~50 lines |
| 1 | Embeddings (all-MiniLM-L6-v2) | ⬜ | medium, keep index ≤ 5 min |
| 2 | Hybrid (RRF: Σ 1/(60 + rank)) | ⬜ | small once 1 exists |
| 3 | Incremental indexing | ⬜ | hardest (global idf/avgdl, chunk id remap) |

## 7. Bonus 5 — HTTP API plan (full version in the guide, section 12)

**Layers**: FastAPI = framework (routes, validation, JSON) · uvicorn = ASGI server (opens the port,
parses HTTP, calls the app) · nginx = reverse proxy (HTTPS, public traffic) → **not needed**:
it cannot run Python, it is a system install `uv sync` can't provide, and a local API has no TLS / public traffic.
Production would be `client → nginx → uvicorn → FastAPI`.

**Decisions**: bind `127.0.0.1` · 1 worker (each loads Qwen ≈ 2.4 GB) · routes with `def`
(blocking CPU work runs in a thread pool) · `threading.Lock` around `generate` · index at startup,
model on first `/answer` · 400 bad input, 404 no index, never 500.

**Steps**
- [ ] `uv add fastapi uvicorn`
- [ ] split `answer_one(query, k, …) -> MinimalAnswer` out of `answer()`
- [ ] `src/api.py`: `GET /health`, `GET /search?q=&k=`, `POST /answer {question, k}`
- [ ] `serve --host 127.0.0.1 --port 8000` in the Fire dict, `make serve`
- [ ] flake8 + mypy on `api.py`, README section with curl examples

**Tests**
```sh
curl -s localhost:8000/health
curl -s 'localhost:8000/search?q=how%20to%20install%20vllm&k=3'
curl -s -X POST localhost:8000/answer -H 'Content-Type: application/json' \
     -d '{"question": "how to install vllm", "k": 3}'
curl -s -o /dev/null -w '%{http_code}\n' 'localhost:8000/search?q=vllm&k=0'   # 422
# browser: http://127.0.0.1:8000/docs
```

**Learn**: MDN HTTP overview + status codes · FastAPI tutorial, "Concurrency and async/await",
"Lifespan events", "Testing", "Deployments concepts" · uvicorn.org · ASGI spec ·
nginx beginner's guide · pydantic Fields · curl manual. Links in the guide, section 12.
