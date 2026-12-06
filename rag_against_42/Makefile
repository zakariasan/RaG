.PHONY: install run index search evaluate answer debug clean lint lint-strict api_server

PY := uv run python -m src
QUESTION  := data/datasets_public/public/UnansweredQuestions
ANS  := data/datasets_public/public/AnsweredQuestions
SR := data/output/search_results/UnansweredQuestions

install:
	uv sync

api_server:
	uv run python -m src api_server

index:
	$(PY) index --max_chunk_size 2000

search:
	$(PY) search_dataset --dataset_path $(QUESTION)/dataset_docs_public.json --k 10 --save_directory $(SR)
	$(PY) search_dataset --dataset_path $(QUESTION)/dataset_code_public.json --k 10 --save_directory $(SR)

evaluate:
	$(PY) evaluate --student_search_results_path $(SR)/dataset_docs_public.json --dataset_path $(ANS)/dataset_docs_public.json
	$(PY) evaluate --student_search_results_path $(SR)/dataset_code_public.json --dataset_path $(ANS)/dataset_code_public.json


answer:
	$(PY) answer_dataset --student_search_results_path $(SR)/dataset_docs_public.json
	$(PY) answer_dataset --student_search_results_path $(SR)/dataset_code_public.json

run: index search evaluate


debug:
	uv run python pdb -m src

clean:
	find . -name "__pycache__" -type d -exec rm -rf {} +
	rm -rf .mypy_cache
	rm -rf data/cache

lint:
	uv run flake8 .
	uv run mypy . --warn-return-any --warn-unused-ignores \
		--ignore-missing-imports \
		--disallow-untyped-defs \
		--check-untyped-defs

lint-strict:
	uv run flake8  . 
	uv run mypy  .  --strict
