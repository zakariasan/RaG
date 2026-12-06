"""Local api same func as cli , reachable by url"""
import uuid

import uvicorn
from fastapi import FastAPI, HTTPException

from .augmentation import Augmentation
from .models import MinimalAnswer, MinimalSource
from .search import retrieve
from .generation import Generator

from typing import Optional

app = FastAPI(title="RaG against the 1337 machine")
generator: Optional[Generator] = None


@app.get('/search')
def search_api(q: str, k: int = 5) -> list[MinimalSource]:
    """Return the top-k  sources for q"""

    try:
        return retrieve(q, k)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get('/answer')
def answer_api(q: str, k: int = 5) -> MinimalAnswer:
    """Retrieve sources for q and answer with Qwen."""
    global generator

    try:
        sources = retrieve(q, k)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    if generator is None:
        from .generation import Generator
        generator = Generator()
    a = Augmentation()
    a.read_sources(sources)
    answer = generator.generate(a.build_prompt(q))
    return MinimalAnswer(
        question_id=str(uuid.uuid4()),
        question=q,
        retrieved_sources=sources,
        answer=answer
    )


def api_server(host: str = '127.0.0.1', port: int = 1337) -> None:
    """Universe of the api start from here"""
    uvicorn.run(app, host=host, port=port)
