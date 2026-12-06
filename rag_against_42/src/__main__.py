import sys

import fire
from pydantic import ValidationError

from .index import index
from .search import (search, search_dataset)
from .evaluate import evaluate
from .answer import answer, answer_dataset


def api_server(host: str = '127.0.0.1', port: int = 1337) -> None:
    """Universe of the api start from here"""
    from .api import api_server as run
    run(host, port)


if __name__ == '__main__':
    try:
        fire.Fire(
            {
                'index': index,
                'search': search,
                'search_dataset': search_dataset,
                'evaluate': evaluate,
                'answer': answer,
                'answer_dataset': answer_dataset,
                'api_server': api_server
            })
    except ValidationError as e:
        print(f"Error404: invalid json/dataset: {e}")
        sys.exit(1)

    except Exception as e:
        print(f"ERROR414: {e}")
        sys.exit(1)

    except KeyboardInterrupt:
        print('KeyboardInterrupt -_-!')
        sys.exit(130)
