*This project has been created as part of the 42 curriculum by zhaouzan.*

# RAG against the machine

## Description

A Retrieval-Augmented Generation (RAG) system that answers questions about the
vLLM codebase. It indexes the vLLM repository (`data/raw/vllm-0.10.1`), retrieves
the most relevant code and documentation snippets for a question with BM25
(implemented from scratch in `src/bm25.py`), and passes them to the local model
`Qwen/Qwen3-0.6B` to generate a grounded answer. Retrieval quality is measured
with recall@k.

The pipeline has four stages:

1. **Indexing**: split every file into chunks (≤ 2000 characters) and build a BM25 index.
2. **Retrieving**: score the chunks against the question and return the top-k source locations.
3. **Augmenting**: read the text of the retrieved sources and build a chat prompt.
4. **Generating**: Qwen3-0.6B answers using only the given sources.

Two bonuses are implemented: **caching** (search and answer results) and a
**local HTTP API** (FastAPI + uvicorn).

## Instructions

Requirements: Python ≥ 3.13, [uv](https://docs.astral.sh/uv/), several GB of free
disk space (torch + model weights). Runs on CPU; uses a GPU if available.

```bash
make install      # uv sync
make run          # index + search_dataset + evaluate on the public datasets
make lint         # flake8 . && mypy . --warn-return-any (+ extra checks)
make lint-strict  # flake8 . && mypy . --strict
make debug        # run the CLI under pdb
make clean        # remove __pycache__, .mypy_cache and data/cache
make api_server   # start the local HTTP API on 127.0.0.1:1337
```

Expected layout:

```
data/raw/                                   # corpus (vLLM repository)
data/processed/                             # index produced by `index`
data/datasets/UnansweredQuestions/          # questions
data/datasets/AnsweredQuestions/            # ground truth
data/output/search_results/<Scope>/         # search_dataset output
data/output/search_results_and_answer/<Scope>/  # answer_dataset output
data/cache/                                 # cache files (bonus), safe to delete
```

All paths are CLI arguments; the defaults are only conveniences.

## Example usage

Every command: `uv run python -m src <command> [options]`.

```bash
# 1. Build the index
uv run python -m src index --max_chunk_size 2000

# 2. Single query
uv run python -m src search "How to configure LoRA?" --k 5

# 3. Whole dataset -> StudentSearchResults JSON
uv run python -m src search_dataset \
    --dataset_path data/datasets/UnansweredQuestions/dataset_docs_public.json \
    --k 10 \
    --save_directory data/output/search_results/UnansweredQuestions

# 4. Own recall@k against the ground truth
uv run python -m src evaluate \
    --student_search_results_path data/output/search_results/UnansweredQuestions/dataset_docs_public.json \
    --dataset_path data/datasets/AnsweredQuestions/dataset_docs_public.json

# 5. Answer one question
uv run python -m src answer "How do I serve a LoRA adapter with vLLM?" --k 3

# 6. Answer a whole search-results file -> StudentSearchResultsAndAnswer JSON
uv run python -m src answer_dataset \
    --student_search_results_path data/output/search_results/UnansweredQuestions/dataset_docs_public.json \
    --save_directory data/output/search_results_and_answer/UnansweredQuestions

# 7. Same search / answer with the cache (bonus)
uv run python -m src search "How to configure LoRA?" --k 5 --enable_cache
uv run python -m src answer "How do I serve a LoRA adapter with vLLM?" --enable_cache

# 8. Local HTTP API (bonus)
uv run python -m src api_server --host 127.0.0.1 --port 1337
```

| Command | Options (default) |
|---|---|
| `index` | `--max_chunk_size` (2000, must be 1..2000), `--files` (`data/raw`, a folder or one file), `--save_dir` (`data/processed/`) |
| `search` | `query`, `--k` (10, 1..100), `--save_directory` (index dir, `data/processed/`), `--load_dir` (`chunks.json`), `--enable_cache` (False), `--cache_dir` (`data/cache`) |
| `search_dataset` | `--dataset_path`, `--k` (10), `--save_directory` (`data/output/search_results/UnansweredQuestions`), `--save_processed` (index dir, `data/processed`), `--saved_file` (`chunks.json`) |
| `answer` | `query`, `--k` (3), `--save_directory` (`data/output/search_results_and_answer/query`), `--index_dir` (`data/processed`), `--out_file` (`student_search_result_and_answer.json`, file name only), `--enable_cache` (False), `--cache_dir` (`data/cache`) |
| `answer_dataset` | `--student_search_results_path`, `--save_directory` (`data/output/search_results_and_answer/UnansweredQuestions`), `--k` (3, sources per prompt; also the `k` written in the output) |
| `evaluate` | `--student_search_results_path`, `--dataset_path`, `--k` (10), `--max_context_length` (2000); always reports recall@1/3/5/10 |
| `api_server` | `--host` (`127.0.0.1`), `--port` (1337) |

Output files of `search_dataset` / `answer_dataset` keep the input file name
(e.g. `dataset_docs_public.json`) inside `--save_directory`.

Degenerate inputs (empty or punctuation-only query, `k <= 0`, non-integer `k`,
bad `--max_chunk_size`, missing files or index, index/chunks mismatch, malformed
JSON) print an error and exit with code 1; Ctrl-C exits with 130. A source that
cannot be read during `answer_dataset` is reported in that question's `answer`
and the run continues. In a dataset, a question with no usable words gets an
empty `retrieved_sources` list instead of random results.

`--dataset_path` may point to `UnansweredQuestions` or `AnsweredQuestions` files;
keep `--save_directory` scoped by dataset (`.../search_results/AnsweredQuestions`),
because the public datasets share file names.

## System architecture

```
data/raw ──> index_machine ──> chunkers ──> tokenizer ──> BM25.index (src/bm25.py)
                (walk files)    (.py: AST)                   │
                                (text: lines)                ▼
                                       data/processed/{chunks.json, bm25.json}
question ──> tokenizer ──> BM25.top_k ──> top-k MinimalSource
                                                  │
                                    Augmentation (read spans, build prompt)
                                                  │
                                    Generator (Qwen3-0.6B) ──> answer

CLI (Fire) ──┐
             ├──> same retrieve / Augmentation / Generator
HTTP API ────┘    (FastAPI app served by uvicorn)
```

| Module | Role |
|---|---|
| `src/__main__.py` | Fire CLI, top-level error handling and exit codes |
| `src/index.py` | Walk the corpus, chunk, tokenize, build and save the BM25 index |
| `src/bm25.py` | Okapi BM25: inverted index, idf, scoring, save/load as JSON |
| `src/python_file_chunker.py` | AST-based chunking for `.py` files |
| `src/txt_file_chunker.py` | Line-based chunking for Markdown and other text |
| `src/utils.py` | File reading, line offsets, size-bounded splitting, cache load/save |
| `src/search.py` | `retrieve` (with optional cache), `search`, `search_dataset` |
| `src/augmentation.py` | Load source spans and build the chat prompt |
| `src/generation.py` | Load Qwen3-0.6B and generate the answer |
| `src/answer.py` | `answer` (with optional cache), `answer_dataset` |
| `src/evaluate.py` | recall@k with IoU ≥ 0.05 |
| `src/api.py` | Local HTTP API: `/search`, `/answer` |
| `src/models.py` | pydantic models exchanged between stages |

`chunks.json` stores one `MinimalSource` (file path + character range) per chunk,
in the same order as the BM25 documents, so a BM25 document id maps directly to
a source location. Both search paths refuse an index whose two files disagree
on the number of chunks.

## Chunking strategy

Two strategies, both guaranteeing every chunk is ≤ `max_chunk_size` characters
and that chunks of a file cover it contiguously (no gaps, no overlap):

- **Python** (`ast`): the file is parsed and split at top-level statement
  boundaries (decorators stay with their function/class). Each statement owns
  the text from its first line to the start of the next statement, so comments
  between statements are kept. Consecutive small statements are merged while
  they fit. A statement that is too large (e.g. a big class) is split
  recursively at its body statements (the class line and docstring become the
  first piece); if it has no body (a long expression) it falls back to
  line-based splitting.
- **Markdown / text** (every non-`.py` file): lines are packed greedily into
  chunks up to the limit, so a chunk never cuts a line in the middle and code
  blocks and paragraphs mostly stay together. A single line longer than the
  limit is cut hard at the limit (`hard_split` in `src/utils.py`, also the
  fallback of the Python chunker). A heading-based Markdown splitter was tried
  and removed to keep one simple, predictable text path.

Which strategy runs depends only on the extension: `.py` goes to the AST chunker,
everything else to the line chunker.

Skipped files: not valid UTF-8 (images, binaries) and empty files (no chunk).
A `.py` file that fails to parse would be skipped too (none in vLLM 0.10.1).
Folder and file names matched by the `.gitignore` of the working directory are
not walked.

Measured on the whole corpus: about 18,740 chunks, largest chunk 2000
characters, chunks of every file contiguous from 0 to the end of the file.

## Retrieval method

Okapi BM25, written from scratch in `src/bm25.py` (Lucene idf, `k1 = 1.5`,
`b = 0.75`).

- **Index**: for every token, a postings list `[(chunk_id, term_frequency), ...]`
  (inverted index), the length of every chunk, the average length, and the idf
  of every token. Saved as `data/processed/bm25.json`.
- **Score** of a chunk for a question:
  `Σ idf(t) · tf · (k1 + 1) / (tf + k1 · (1 − b + b · len / avg_len))`
  with `idf(t) = ln(1 + (N − df + 0.5) / (df + 0.5))`.
  Rare tokens weigh more (idf), repeated tokens saturate (k1), and matches in
  short chunks count more than in long ones (b).
- **Query**: only the postings of the question's tokens are visited, partial
  scores are summed per chunk, and the k best chunk ids are returned. A
  question that shares no token with the corpus returns no result.

Custom tokenizer, shared by indexing and querying:

- extract alphanumeric words, lowercase them;
- additionally split `camelCase` / `PascalCase` / `HTTPServer`-style words into
  their parts (`LoRARequest` → `lorarequest`, `lo`, `ra`, `request`), so a question
  in plain words can match identifiers;
- drop 1-character tokens.

`search_dataset` loads the index once and scores every question of the file.

## Performance analysis

Measured on an Intel i7-7600U (2 cores / 4 threads, no GPU), `max_chunk_size 2000`.

| Metric | Result | Requirement |
|---|---|---|
| Indexing time, whole corpus | 8 – 20 s (reference exam script) | ≤ 300 s |
| `search_dataset`, 200 private questions (reference exam script) | 5 – 13 s | ≤ 90 s |
| Docs recall@5, private dataset (moulinette) | **0.800** | ≥ 0.80 |
| Code recall@5, private dataset (moulinette) | **0.530** | ≥ 0.50 |
| Docs recall@1 / @3 / @5 / @10, public | 0.540 / 0.760 / **0.830** / 0.880 | @5 ≥ 0.80 |
| Code recall@1 / @3 / @5 / @10, public | 0.354 / 0.566 / **0.657** / 0.697 | @5 ≥ 0.50 |
| `answer`, one question, k=3 | ~6 s model load + ~45 s generation (fp32 CPU) | — |

Our own `evaluate` command gives the same recall values as the moulinette.

Effect of chunk size on recall@5 (public datasets):

| `max_chunk_size` | chunks | docs@5 | code@5 |
|---|---|---|---|
| 2000 | 18737 | 0.830 | 0.657 |
| 1500 | 24900 | 0.810 | 0.646 |
| 1000 | 37050 | 0.830 | 0.596 |

Smaller chunks mostly hurt code questions: a function split in several pieces
spreads its identifiers, and each piece scores lower. Larger chunks are not
possible: the moulinette rejects any source longer than 2000 characters.

Prompt size sent to Qwen3-0.6B (context window 40960 tokens):

| `--k` (sources in the prompt) | prompt tokens |
|---|---|
| 3 (default) | ~1,000 – 1,200 |
| 10 | ~3,600 – 4,000 |
| 50 | ~19,000 – 20,300 |

Every source adds about 400 tokens, which is why `answer` defaults to k=3: short
prompts keep CPU generation shorter and leave the model less text to get lost in.

## Bonus: caching

Off by default, enabled with `--enable_cache` on `search` and `answer`
(location: `--cache_dir`, default `data/cache`).

| File | Key | Value |
|---|---|---|
| `search.json` | question tokens + `k` + modification time of `bm25.json` | the retrieved sources |
| `answer.json` | question + exact retrieved sources + prompt version (`PROMPT_V`) | the generated answer |

- The key uses the tokens, so `How to INSTALL vLLM?` and `how to install vllm`
  hit the same entry.
- Re-indexing changes the modification time of `bm25.json`, so old search
  entries stop matching. Changing the prompt means bumping `PROMPT_V`.
- On a search hit, neither `chunks.json` nor `bm25.json` (15 MB) is loaded.
  On an answer hit, torch and the model are never imported.
- A missing or broken cache file is treated as empty; writes go to a temporary
  file then `os.replace`, so an interrupted run never leaves half a file.
- `search_dataset` (the path graded by the moulinette) never uses the cache.

| Command (measured) | First run | Second run |
|---|---|---|
| `search "how to install vllm" --k 5 --enable_cache` | 0.90 s | 0.22 s |
| `answer "how to install vllm" --k 3 --enable_cache` | 68 s | 0.19 s |

## Bonus: local HTTP API

`make api_server` (or `uv run python -m src api_server --host 127.0.0.1 --port 1337`)
starts a FastAPI app served by uvicorn. It calls the same `retrieve`,
`Augmentation` and `Generator` as the CLI, so both give the same results.

| Route | Input | Output |
|---|---|---|
| `GET /search` | `q`, `k` (5) | list of `MinimalSource` |
| `GET /answer` | `q`, `k` (5) | `MinimalAnswer` |
| `GET /docs` | — | interactive page to try both routes |

```bash
curl "localhost:1337/search?q=how%20to%20install%20vllm&k=3"
curl "localhost:1337/answer?q=how%20to%20install%20vllm&k=3"
```

- Errors: empty query or bad `k` → HTTP 400 with the same message as the CLI;
  a non-integer `k` or a missing `q` → HTTP 422. No traceback reaches the client.
- The model is loaded once, on the first `/answer`, and kept in memory
  (load ~6 s, then ~45 s of CPU generation per answer). `/search` answers in ~0.5 s.
- Bound to `127.0.0.1` only: the API has no authentication.
- Why FastAPI: it reuses the pydantic models and type hints for validation and
  JSON, and generates the `/docs` page. Why uvicorn: FastAPI is an ASGI app and
  uvicorn is its standard ASGI server, started from Python with one call. A
  reverse proxy such as nginx is not needed for a local, single-user API.

## Design decisions

- **BM25 over TF-IDF**: length normalisation and term saturation work better on
  chunks of very different sizes (one-line config vs. 2000-char function).
- **Own BM25 instead of a library**: every part (postings, idf, scoring) can be
  explained and changed; it reaches the same recall as the `bm25s` library it
  replaced, and the index builds in seconds.
- **Character offsets, not text, in `chunks.json`**: the output format needs exact
  `file_path` + range; text is re-read from the file only when answering.
- **Identifier-aware tokenizer**: questions paraphrase, code uses `camelCase`;
  splitting identifiers lets both match.
- **Lazy import of torch/transformers**: only answer commands load the model, so
  `search` starts in about a second instead of 20–40 s. The CLI imports the API
  module only for `api_server`.
- **fp32 on CPU, bf16 only on GPU**: bf16 matmul on a CPU without native bf16 was
  far too slow to finish.
- **Greedy decoding, thinking disabled** (`enable_thinking=False`): deterministic
  answers, no long reasoning output from Qwen3.
- **Prompt**: system message restricts the model to the given sources and asks it
  to say so when they do not contain the answer.
- **Cache opt-in and never on the graded path**: a stale cache can never change
  the moulinette results.

## Challenges faced

- **CPU generation speed**: the default bf16 dtype never finished on this CPU;
  switching to fp32 made generation possible. Fewer sources (k=3) and
  `max_new_tokens=128` keep prompts and answers short.
- **Slow CLI start**: importing torch for every command made `search` take
  20–40 s; moving the import into the answer functions fixed it.
- **Chunks over the 2000-character limit**: the moulinette rejects the whole output
  for one oversized source; the recursive AST split + hard line split guarantee the
  limit.
- **Replacing `bm25s`**: the own BM25 had to give exactly the same chunk order to
  keep recall; zero-score chunks are no longer returned.
- **Degenerate inputs**: empty or punctuation-only questions produce no tokens;
  they return empty sources instead of random results, and `k <= 0`, missing
  files and malformed JSON give clear errors and a non-zero exit code.
- **Exact paths**: the grader compares `file_path` verbatim, so paths are stored
  exactly as walked from `data/raw`, relative to the project root.

## Known limitations

- Qwen3-0.6B sometimes answers from its own knowledge instead of the sources,
  can get a default value wrong even when the right chunk is retrieved, and an
  answer can stop mid-sentence at 128 new tokens.
- Docs recall@5 on the private dataset is exactly at the 0.80 threshold.
- Code questions written in plain English can miss code that uses other words
  (a lexical method only matches shared tokens); embeddings or hybrid retrieval
  would help.
- A query of more than about 1500 words is refused by Python Fire's argument
  parser (`Parser stack overflowed`).
- The Markdown/text chunker does not use Markdown structure (headings); it
  packs whole lines.

## Testing

Tested manually and with the reference exam scripts:

- `exam_retrieval.sh` (private datasets): 4/4 (indexing, throughput, docs and
  code recall@5);
- `exam_edge_cases.sh`: 4/4 (empty query, gibberish, `k=0`, missing dataset);
- `exam_answer.sh`: answers checked for grounding on picked questions;
- CLI edge cases: empty query, `k` = 0 / negative / text / float / bool / > 100,
  missing index, missing or malformed dataset, bad `--max_chunk_size`, missing
  corpus: one error line, no traceback;
- cache: repeated queries, broken cache file, re-index invalidation;
- HTTP API: both routes, 400/422 errors, port already in use.

## Resources

- Lewis et al., *Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks* (2020) — https://arxiv.org/abs/2005.11401
- Robertson & Zaragoza, *The Probabilistic Relevance Framework: BM25 and Beyond* (2009)
- bm25s (reference implementation used before the own BM25) — https://github.com/xhluca/bm25s
- Qwen3-0.6B model card — https://huggingface.co/Qwen/Qwen3-0.6B
- Hugging Face Transformers, chat templates and generation — https://huggingface.co/docs/transformers
- Python `ast` module — https://docs.python.org/3/library/ast.html
- Python Fire — https://github.com/google/python-fire
- pydantic — https://docs.pydantic.dev
- uv — https://docs.astral.sh/uv/
- FastAPI tutorial — https://fastapi.tiangolo.com/tutorial/
- FastAPI, concurrency and `async` — https://fastapi.tiangolo.com/async/
- uvicorn — https://www.uvicorn.org/
- MDN, HTTP overview and status codes — https://developer.mozilla.org/en-US/docs/Web/HTTP

### AI usage

AI (Claude) was used for:

- reviewing code and finding bugs, testing edge cases of the CLI and the API,
  running the reference exam scripts, and measuring recall and timings;
- explaining design options (BM25 details, caching keys, FastAPI vs. other
  frameworks, uvicorn vs. other servers);
- drafting this README.

All code in `src/` was written by me; every suggestion was checked, tested and
understood before being kept.
