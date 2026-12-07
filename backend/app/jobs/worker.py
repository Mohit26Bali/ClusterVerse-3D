"""Entry point of a worker process.

Messages travel over a private pipe between processes of this application; nothing received
from users is ever unpickled.
"""

import logging
from typing import Any

from threadpoolctl import threadpool_limits

from app.ml.common import MLError

logger = logging.getLogger("clusterverse.worker")


def _warm_up() -> None:
    """Compile UMAP's numba code now instead of during a user's first projection."""
    import numpy as np

    from app.core.config import Limits
    from app.ml.reduction.umap_embedding import UMAPParams, run_umap

    X = np.random.default_rng(0).normal(size=(60, 4))
    run_umap(X, UMAPParams(n_neighbors=5), Limits())


def worker_main(connection: Any, threads: int, warm: bool) -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    from app.services.computations import execute

    with threadpool_limits(limits=threads):
        if warm:
            try:
                _warm_up()
            except Exception:
                logger.exception("Warm-up failed; continuing without it")
        try:
            connection.send(("ready",))
            while (message := connection.recv()) is not None:
                job_id, task = message

                def progress(stage: str, job_id: str = job_id) -> None:
                    connection.send(("stage", job_id, stage))

                reply: tuple[str, str, Any]
                try:
                    reply = ("done", job_id, execute(task, threads, progress))
                except MLError as error:
                    reply = ("error", job_id, (error.code, error.message, error.field))
                except MemoryError:
                    reply = (
                        "error",
                        job_id,
                        ("OUT_OF_MEMORY", "The computation ran out of memory.", None),
                    )
                except Exception:
                    logger.exception("Job %s failed", job_id)
                    reply = (
                        "error",
                        job_id,
                        ("INTERNAL_ERROR", "The computation failed unexpectedly.", None),
                    )
                connection.send(reply)
        except (EOFError, BrokenPipeError, KeyboardInterrupt):
            # The server went away.
            return
