import os

from .augmentation import Augmentation, PROMPT_V

from .utils import ft_open, cache_load, cache_save

from tqdm import tqdm
from .models import (
    MinimalAnswer,
    StudentSearchResultsAndAnswer,
    StudentSearchResults
)

from .search import retrieve

import uuid
from typing import Any


def answer(
    query: str = '',
    k: int = 3,
    save_directory: str =
    'data/output/search_results_and_answer/query',
    index_dir: str = 'data/processed',
    out_file: str = 'student_search_result_and_answer.json',
    enable_cache: bool = False,
    cache_dir: str = 'data/cache'
) -> None:
    """Answer the query from retreved data"""

    query = str(query)
    sources = retrieve(
        query,
        k=k,
        save_directory=index_dir,
        enable_cache=enable_cache, cache_dir=cache_dir)

    ids = ','.join(
        f'{s.file_path}:{s.first_character_index}:{s.last_character_index}'
        for s in sources
    )

    key = f'{query.strip().lower()}|{ids}|{PROMPT_V}'

    cache_path = os.path.join(cache_dir, 'answer.json')
    cache: dict[str, Any] = {} if not enable_cache else cache_load(cache_path)

    ans = cache.get(key)
    if not isinstance(ans, str):
        from .generation import Generator
        g = Generator()
        a = Augmentation()
        a.read_sources(sources)
        msg = a.build_prompt(query)
        ans = g.generate(msg)
        if enable_cache:
            cache[key] = ans
            cache_save(cache_path, cache)

    os.makedirs(save_directory, exist_ok=True)
    search_res = MinimalAnswer(
        question_id=str(uuid.uuid4()),
        question=query,
        retrieved_sources=sources,
        answer=ans
    )

    out = StudentSearchResultsAndAnswer(
        search_results=[search_res],
        k=k
    )

    path = os.path.join(
        save_directory, os.path.basename(out_file)
    )

    with open(path, 'w', encoding='utf-8') as f:
        f.write(out.model_dump_json(indent=4))

    print(f"Answer for the query : {ans}")
    print(f'Saved student_search_result_and_answer to {path}')


def answer_dataset(
    student_search_results_path: str =
    'data/output/search_results/UnansweredQuestions/dataset_docs_public.json',
    save_directory: str =
    'data/output/search_results_and_answer/UnansweredQuestions',
    k: int = 3
) -> None:

    if isinstance(k, bool) or not isinstance(k, int) or k <= 0:
        raise ValueError('--k must be positive.')
    if not os.path.isfile(student_search_results_path):
        raise ValueError(
            f'Search results not found: {student_search_results_path} '
            '(run "make search" first)')
    from .generation import Generator

    os.makedirs(save_directory, exist_ok=True)
    questions = StudentSearchResults.model_validate_json(
        ft_open(student_search_results_path)
    )

    print(f'Loaded {len(questions.search_results)} questions')

    a = Augmentation()
    g = Generator()

    question_ans = []
    for question in tqdm(
            questions.search_results,
            desc='Answering',
            unit='question'
    ):
        try:
            a.read_sources(question.retrieved_sources[:k])
            msg = a.build_prompt(question.question)
            ans = g.generate(msg)
        except OSError as e:
            ans = f'Could not read sources: {e}'
        question_ans.append(MinimalAnswer(
            **question.model_dump(),
            answer=ans
        ))
        tqdm.write(f'Q: {question.question}\nA: {ans}\n')

    out = StudentSearchResultsAndAnswer(
        search_results=question_ans,
        k=k
        )

    path = os.path.join(
        save_directory, os.path.basename(student_search_results_path)
    )

    with open(path, 'w', encoding='utf-8') as f:
        f.write(out.model_dump_json(indent=4))
    print(
        f'Processed {len(question_ans)} '
        f'of {len(questions.search_results)} questions'
    )
    print(f'Saved student_search_results_and_answer to {path}')
