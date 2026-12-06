from .models import (
    StudentSearchResults,
    MoulinetteDataset,
    MoulinetteAnsweredQuestion
)
from .utils import ft_open
import os


def iou(a: int, b: int, c: int, d: int) -> float:
    """Calculate march of hard chunk and overload"""
    inter = max(0, min(b, d) - max(a, c))
    union = max(b, d) - min(a, c)
    return inter / union if union else 0.0


def recalling(
    questions: StudentSearchResults,
    g_checker: MoulinetteDataset,
    k: int,
    truth: dict[str, MoulinetteAnsweredQuestion]
) -> float:
    """Calculate the recall@k one time"""

    if len(truth) == 0 or len(questions.search_results) == 0 or k <= 0:
        raise ValueError("empty truth, empty results or k <= 0")
    # print(questions)
    got = {
        r.question_id: r.retrieved_sources for r in questions.search_results
    }
    total = 0.0
    for q in truth.values():
        srcs = got.get(q.question_id, [])[:k]
        found = sum(any(s.file_path == t.file_path and
                        iou(s.first_character_index, s.last_character_index,
                            t.first_character_index, t.last_character_index
                            ) >= 0.05
                        for s in srcs
                        ) for t in q.sources
                    )
        total += found / len(q.sources) if q.sources else 0.0

        # elem = truth[question.question_id]
        # for src in question.retrieved_sources[:k]:
        #    if src.file_path == elem.sources[0].file_path and\
        #            iou(src.first_character_index,
        #                src.last_character_index,
        #                elem.sources[0].first_character_index,
        #                elem.sources[0].last_character_index) >= 0.05:
        #        hits += 1
        #        break
    recall = total / len(truth)

    return recall


def evaluate(
    student_search_results_path: str =
    'data/output/search_results/UnansweredQuestions/dataset_docs_public.json',
    dataset_path: str =
    'data/datasets/AnsweredQuestions/dataset_docs_public.json',
    k: int = 10,
    max_context_length: int = 2000
) -> None:
    """Check your answer protocol"""
    if not os.path.isfile(student_search_results_path):
        raise ValueError(
            f'Search results not found: {student_search_results_path} '
            '(run "make search" first)')
    if not os.path.isfile(dataset_path):
        raise ValueError(
            f'Ground truth not found: {dataset_path} '
            '(put the files in data/datasets/AnsweredQuestions/)')
    questions = StudentSearchResults.model_validate_json(
        ft_open(
            student_search_results_path))
    g_checker = MoulinetteDataset.model_validate_json(
        ft_open(dataset_path)
    )
    oversized = [s for r in questions.search_results
                 for s in r.retrieved_sources
                 if s.last_character_index - s.first_character_index
                 > max_context_length
                 ]
    print(f"Student data is valid: {len(oversized) == 0}")
    print(f"Total number of questions: {len(questions.search_results)}")
    ss = [r for r in questions.search_results
          if len(r.retrieved_sources) > 0
          ]
    print(f"Total number of questions with student sources: {len(ss)}")
    print("Evaluation Results \n ========================================")

    truth = {q.question_id: q for q in g_checker.rag_questions}
    for kk in (1, 3, 5, 10):
        out = recalling(questions, g_checker, kk, truth)
        print(f"Recall@{kk}: {out:.3f}")
