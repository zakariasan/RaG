import json
import os

from .bm25 import BM25
from tqdm import tqdm

from .index import tokenizer
from .models import (
    RagDataset,
    MinimalSource,
    MinimalSearchResults,
    StudentSearchResults
)

from .utils import ft_open, cache_load, cache_save
from pydantic import ValidationError
from typing import Any


def retrieve(
    query: str = '',
    k: int = 10,
    save_directory: str = 'data/processed/',
    load_dir: str = 'chunks.json',
    enable_cache: bool = False,
    cache_dir: str = 'data/cache'
) -> list[MinimalSource]:
    """
    Search helper for a query in the corpus of processed/chunks.json get the
    least top-K
    """
    if isinstance(k, bool) or not isinstance(k, int) or k <= 0 or k > 100:
        raise ValueError('--k must be positive integer.')

    if not isinstance(enable_cache, bool):
        raise ValueError("--cache must be True or False.")

    query = str(query)
    tokens = tokenizer(query)
    if len(tokens) == 0:
        raise ValueError('Empty query')
    chunk_path = os.path.join(save_directory, load_dir)
    bm_25_path = os.path.join(save_directory, 'bm25.json')
    if not os.path.isfile(chunk_path) or not os.path.isfile(bm_25_path):
        raise ValueError('No Index in data/processed: run make index first')

    cache_path = os.path.join(cache_dir, 'search.json')
    key = f"{' '.join(tokens)}|{k}|{os.path.getmtime(bm_25_path)}"
    cache: dict[str, Any] = {}
    if enable_cache:
        cache = cache_load(cache_path)
        if key in cache:
            try:
                return [MinimalSource(**s) for s in cache[key]]
            except (TypeError, ValidationError):
                pass
    try:
        chunks = json.loads(ft_open(chunk_path))
        retriever = BM25.load(bm_25_path)
    except OSError:
        raise ValueError('Index not found.')
    if not chunks or chunks == []:
        raise ValueError('Index empty: run make index')
    if retriever.n != len(chunks):
        raise ValueError("Index mismatch, re-index")

    sources = [
        MinimalSource(**chunks[i]) for i in retriever.top_k(tokens, k)
    ]

    if enable_cache:
        cache[key] = [s.model_dump() for s in sources]
        cache_save(cache_path, cache)
    return sources


def search(
    query: str = '',
    k: int = 10,
    save_directory: str = 'data/processed/',
    load_dir: str = 'chunks.json',
    enable_cache: bool = False,
    cache_dir: str = 'data/cache'
) -> None:
    """
    Search for a query in the corpus of processed/chunks.json get the
    least top-K
    """
    for i in retrieve(
            query,
            k,
            save_directory,
            load_dir,
            enable_cache,
            cache_dir):
        print(f"{i.file_path} "
              f"[{i.first_character_index}:{i.last_character_index}]")


def search_dataset(
    dataset_path: str =
    'data/datasets/UnansweredQuestions/dataset_docs_public.json',
    k: int = 10,
    save_directory: str = 'data/output/search_results/UnansweredQuestions',
    save_processed: str = 'data/processed',
    saved_file: str = 'chunks.json'
) -> None:
    """search from the input datasets"""

    if isinstance(k, bool) or not isinstance(k, int) or k <= 0 or k > 100:
        raise ValueError('--k must be positive integer.')

    chunk_path = os.path.join(save_processed, saved_file)
    bm_25_path = os.path.join(save_processed, 'bm25.json')
    if not os.path.isfile(dataset_path):
        raise ValueError(
            f'Dataset_path Not found : {dataset_path} '

            'Put question file  in data/datasets/UnansweredQuestions'
        )
    if not os.path.isfile(chunk_path) or not os.path.isfile(bm_25_path):
        raise ValueError(f'No Index in {save_processed} run make index')
    try:
        ds = RagDataset.model_validate_json(ft_open(dataset_path))
        chunks = json.loads(ft_open(chunk_path))
        if not chunks or chunks == []:
            raise ValueError('Empty index :run make index')

        k = min(k, len(chunks))
        all_tokens = [tokenizer(q.question) for q in ds.rag_questions]
        keep = [i for i, t in enumerate(all_tokens) if t]
        hits: dict[int, list[int]] = {}
        if keep:
            retriever = BM25.load(bm_25_path)
            if retriever.n != len(chunks):
                raise ValueError('Index Mismatch  re-run the index.')
            hits = {qi: retriever.top_k(all_tokens[qi], k) for qi in keep}
        rows = []
        for i, q in enumerate(
            tqdm(
                ds.rag_questions,
                desc='Searching',
                unit='question')):
            # tqdm.write(f'Q: {q}\n')
            srcs = [MinimalSource(**chunks[j]) for j in hits.get(i, [])]
            rows.append(
                MinimalSearchResults(
                    question_id=q.question_id,
                    question=q.question,
                    retrieved_sources=srcs))
        out = StudentSearchResults(search_results=rows, k=k)
        os.makedirs(save_directory, exist_ok=True)
        path = os.path.join(save_directory, os.path.basename(dataset_path))

        with open(path, 'w', encoding='utf-8') as f:
            f.write(out.model_dump_json(indent=4))
    except (OSError) as e:
        raise ValueError(f"ErroR form serach dataset: {e}")
    print(f'Saved student_search_results to {path}')
