# correction.md — submission + correction, step by step

Guide (concepts, diagrams, defense answers): https://claude.ai/artifact/5qv8viEz8F1bkWMVkx7SC8
Source: the correction page `Intra Projects RAG against the machine Edit.pdf` + `exams/exam_scripts_instructions.md`.
Dry run: 2026-12-04/05 on a clean clone with the private datasets (results in each step).

---

## Part A — What you push (submission)

The evaluator clones your repo, runs `uv sync`, then brings the data themselves.
**Push code + config only. No data, no outputs, no correction material.**

### Must be in the repo
| File | Why |
|---|---|
| `src/` (all `.py`, including `api.py`) | the module, `uv run python -m src ...` |
| `pyproject.toml` + `uv.lock` | `uv sync` from the repo root |
| `Makefile` | install, run, debug, clean, lint (+ api_server) |
| `README.md` | italic first line + required sections |
| `.gitignore` | keeps data/outputs out |
| `.flake8` | so `make lint` does not scan `.venv` (**missing today**) |
| `.python-version` | fine to keep |

### Must NOT be in the repo
| Path | Why |
|---|---|
| `corr/` | moulinette binary, **private datasets**, vllm zip: "contains only the requested files" fails |
| `data/` (raw, processed, datasets, output) | subject X: no large data / generated outputs |
| `.venv/`, `__pycache__/`, `.mypy_cache/`, `data/cache/` | generated |
| `documents/` (subject pdf/md), `task.md`, `correction.md` | not requested; keep them locally |

### Commands
```sh
# 1. stop tracking what must not be submitted (files stay on your disk)
git rm -r --cached corr documents task.md
cat >> .gitignore <<'EOF'
corr/
documents/
task.md
correction.md
data/
EOF

# 2. .flake8 (create it), then
make lint                      # must end with: Success: no issues found

# 3. add the API files and commit
git add .flake8 .gitignore Makefile pyproject.toml uv.lock src/
git status                     # only code/config listed
git commit -m "chore: submission cleanup, flake8 config, local HTTP API"
```

### History note
`corr/` (36 MB, private datasets) is inside the history of `main` (commit `bed589c`).
Removing it now cleans the files, not the history. For the submission repo you can push one
clean commit instead of the whole history:
```sh
git checkout --orphan submit           # new branch, no history, same files
git commit -m "RAG against the machine"
git push <vogsphere-remote> submit:main
```
`origin` today is GitHub (`zakariasan/RaG`). The evaluated repo is the **vogsphere** URL on the intra page:
`git remote add vogsphere <url from intra>` then push there.

### Final check of the submission (do it, it is what the evaluator does)
```sh
cd /tmp && rm -rf check && git clone <vogsphere url> check && cd check
ls -a                          # src Makefile README.md pyproject.toml uv.lock .gitignore .flake8 (.python-version)
uv sync                        # no error
make lint                      # Success
grep -rnE "^[[:space:]]*(import|from)[[:space:]]+moulinette" . --include="*.py"   # nothing
```

---

## Part B — Evaluator workspace (what they build)

```
correction/
├── student/                 ← your repo cloned here
│   └── data/raw/vllm-0.10.1 ← they unzip vllm-0.10.1.zip here (index reads data/raw)
├── data/datasets/private/   ← unzip datasets_private.zip here (exam scripts read it from the root)
├── exams/scripts/           ← exam_retrieval.sh, exam_answer.sh, exam_edge_cases.sh
└── moulinette-ubuntu
```
```sh
mkdir correction && cd correction
git clone <repo> student
unzip exams.zip && unzip moulinette.zip && chmod +x moulinette-ubuntu exams/scripts/*.sh
mkdir -p data/datasets && unzip datasets_private.zip -d data/datasets/
mkdir -p student/data/raw && unzip vllm-0.10.1.zip -d student/data/raw/
cd student && uv sync && cd ..
```

---

## Part C — The correction, question by question

Every mandatory question is pass/fail. **One fail = no bonus.**

### Q1 — Preliminaries & setup
Checked: repo has only requested files · Python 3.10+ · uv · `pyproject.toml` + `uv.lock` · `src/` ·
`Makefile` · `README.md` · `uv sync` works · no moulinette import.
```sh
cd student && uv sync
grep -rnE "^[[:space:]]*(import|from)[[:space:]]+moulinette" . --include="*.py"
```
Dry run: `uv sync` ✅, grep empty ✅, **`corr/` committed ❌** → fixed by Part A.

### Q2 — Launch the pipeline (background, ~8 min)
```sh
./exams/scripts/exam_retrieval.sh --student-path ./student --moulinette-path ./moulinette-ubuntu
```
Runs: `index --max_chunk_size 2000` → `search_dataset` on private docs + code (`--k 10`) → moulinette.
Results are read in Q7–Q10. Dry run: **4/4 PASS**.

### Q3 — Code quality & pydantic models
Checked:
- pydantic for data models (service classes may be plain) → `src/models.py`
- `make lint` = flake8 + mypy → **must pass**
- Makefile rules: install, run, debug, clean, lint
- try/except, context managers (`with open`), tqdm progress bars
- the 8 models: MinimalSource · UnansweredQuestion · AnsweredQuestion · RagDataset ·
  MinimalSearchResults · MinimalAnswer · StudentSearchResults · StudentSearchResultsAndAnswer
- search output = `StudentSearchResults`, answer output = `StudentSearchResultsAndAnswer`
```sh
make lint
make debug        # must open pdb
make clean
```
Dry run: models ✅ · flake8 src + mypy ✅ (`Success: no issues found in 14 source files`) ·
**`make lint` ❌ (no `.flake8` → crashes in `.venv`)** · **`make debug` ❌ (`python pdb -m src`)**.
Fix: `.flake8` with `exclude = .venv,data,corr,__pycache__,.mypy_cache` · `debug: uv run python -m pdb -m src`.

### Q4 — Chunking strategies
Checked: ≥ 2 strategies · default 2000 · `--max_chunk_size` · explain small vs large chunks.
Show: `src/python_file_chunker.py` (AST: functions/classes, recurse into big bodies, fallback line split)
and `src/txt_file_chunker.py` → `hard_split` (whole lines up to the limit).
Answer "too small / too large":
- too small → a function or section is cut in pieces, each piece has few words, BM25 matches less,
  code recall drops (1000 chars: code R@5 0.596 vs 0.657 at 2000)
- too large → more noise per chunk, more tokens in the prompt, and > 2000 is rejected by the moulinette
  (one oversized source = whole file invalid)

### Q5 — Retrieval (live demo)
```sh
uv run python -m src search "How to configure OpenAI server?" --k 10
```
Dry run: top 10 includes `docs/serving/openai_compatible_server.md`, `getting_started/quickstart.md`,
`examples/online_serving/openai_*.py` ✅.
Explain: tokenizer (lowercase + camelCase parts) → BM25 (idf × saturated tf × length norm) over the
inverted index → top-k chunk ids → `file_path [first:last]`.

### Q6 — Answer generation (live demo)
```sh
uv run python -m src answer "How to configure OpenAI server?" --k 10
```
Checked: Qwen/Qwen3-0.6B is the default · context within token limits · answer based on retrieved sources.
Dry run: works ✅ (k=10 ≈ 3,900 prompt tokens; limit 40,960). ~1 min on CPU.

### Q7 / Q8 — Recall@5 on private datasets (from Q2 output)
| Dataset | Needs | Dry run |
|---|---|---|
| Docs (100 q) | ≥ 0.80 | **0.800** ✅ (exactly at the threshold) |
| Code (100 q) | ≥ 0.50 | 0.530 ✅ |
Results are deterministic. **Do not touch chunker / tokenizer / BM25 before the defense.**

### Q9 / Q10 — Indexing time / throughput (from Q2 output, `summary.log`)
| Test | Limit | Dry run |
|---|---|---|
| Indexing | ≤ 300 s | 20 s ✅ |
| 200 questions | ≤ 90 s | 13 s ✅ |

### Q11 — Answer quality (2 of 3)
```sh
./exams/scripts/exam_answer.sh --student-path ./student --moulinette-path ./moulinette-ubuntu
```
Lists questions whose sources were retrieved correctly (dry run: 82/100 valid), evaluator picks 3.
Pass: coherent · mostly grounded · on topic. Dry run with 3 questions: 2 good, 1 partly wrong
(QWenBlock defaults) → pass. Answers can stop mid-sentence (`max_new_tokens=128`); 256 would help.

### Q12 — Student understanding (4 of 5)
1. **What is RAG, why useful?** — the model answers from documents retrieved at question time,
   instead of only its training memory → up-to-date, grounded, checkable sources, works with a small model.
2. **Walk through the pipeline.** — walk files (.gitignore) → chunk (AST / lines, ≤ 2000) → tokenize →
   BM25 index (chunks.json + bm25.json, same order) → question tokenized → top-k ids → MinimalSource →
   read chunk text → prompt (system "use ONLY the sources" + numbered sources + question) → Qwen3 →
   JSON (StudentSearchResultsAndAnswer).
3. **TF-IDF vs BM25.** — both: term frequency × rarity (idf). BM25 adds tf saturation (k1: the 10th
   repeat adds little) and length normalisation (b: matches in short chunks count more).
4. **Choices and trade-offs.** — own BM25 (explainable, same recall as bm25s, 11–20 s index) · AST chunking
   keeps functions whole · offsets instead of text (format needs them, text read from the real file) ·
   tokenizer keeps whole word + camelCase parts (exact identifier or paraphrase both match) ·
   greedy decoding + no thinking (deterministic, budget not wasted) · cache opt-in, never on the graded path.
5. **What would you improve?** — embeddings / hybrid for code questions (lexical gap) · heading-aware
   Markdown chunks · longer answers · token-based context trimming.

### Q13 — README (5 of 6)
System architecture · chunking strategy · retrieval method · performance analysis · design decisions ·
example usage. Dry run: all 6 sections present ✅. To update: still says `bm25s` (own BM25 now);
bonuses must be documented (cache, HTTP API) with their results.

### Q14 — System reliability (all 4)
```sh
./exams/scripts/exam_edge_cases.sh --student-path ./student
```
Tests: `search "" --k 10` · `search "asdfghjkl zxcvbnm qwertyuiop" --k 10` · `answer "What is vLLM?" --k 0` ·
`search_dataset --dataset_path /nonexistent/dataset.json --k 10`. Dry run: **4/4 PASS**, no traceback.

### Bonus (only if every question above passes) — one star each, must be demonstrated
| # | Bonus | State | Demo |
|---|---|---|---|
| 4 | Caching | ✅ | `search "how to install vllm" --k 5 --enable_cache` twice: 0.90 s → 0.22 s; `answer … --enable_cache` twice: 68 s → 0.19 s |
| 5 | Local HTTP API | ✅ | `make api_server` → `curl "localhost:1337/search?q=…&k=3"`, `/answer?q=…`, errors 400/422, browser `/docs` |
| 1–3 | Embeddings, hybrid, incremental | ⬜ | not implemented — say so |

HTTP API facts (measured): model loaded once (6 s), each answer ~45 s of CPU generation.
`/search` 0.5 s · empty q → 400 `Empty query` · `k=0` → 400 · `k=abc` → 422 · port in use → clean error.

---

## Part D — Status today (what still blocks)

- [ ] `corr/`, `documents/`, `task.md` removed from git (Part A)
- [ ] `.flake8` created → `make lint` Success
- [ ] `debug: uv run python -m pdb -m src`
- [x] `clean: rm -rf data/cache`
- [ ] `src/api.py`: remove the extra `from .generation import Generator` inside the `if`
- [ ] README: own BM25 instead of bm25s, cache + HTTP API sections with timings
- [ ] push to the **vogsphere** remote, re-clone, run Part A final check
