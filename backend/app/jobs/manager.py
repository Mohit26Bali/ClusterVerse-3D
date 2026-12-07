"""A small pool of long-lived worker processes with real cancellation and timeouts.

A running scikit-learn call cannot be interrupted, so cancelling or timing out a job
kills its process and starts a replacement.
"""

import logging
import multiprocessing as mp
import os
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from multiprocessing.connection import wait
from multiprocessing.process import BaseProcess
from typing import Any, Literal

from app.jobs.worker import worker_main
from app.services.computations import Task
from app.storage.files import new_id

logger = logging.getLogger("clusterverse.jobs")

State = Literal["queued", "running", "succeeded", "failed", "cancelled", "timed_out"]
ACTIVE: tuple[State, ...] = ("queued", "running")
# Computed on the way to showing something; they must not displace the user's own results.
SUPPORT_KINDS = frozenset({"points", "k_distance"})
# Deterministic for the same file, request and versions, and free of timings a user would
# expect to be measured afresh. Clustering runs are therefore always recomputed.
REUSABLE_KINDS = frozenset(
    {"points", "k_distance", "reduction", "kmeans_trace", "dbscan_trace", "hierarchical_trace"}
)
REUSE_NOTICE = {
    "code": "RESULT_REUSED",
    "message": "Reused an identical earlier computation; its timing is from that run.",
    "details": {},
}
STARTUP_TIMEOUT_SECONDS = 180
MAX_STARTUP_FAILURES = 3
POLL_SECONDS = 0.05


@dataclass
class JobError:
    code: str
    message: str
    field: str | None = None


@dataclass
class Job:
    id: str
    session_id: str
    task: Task
    created_at: float
    state: State = "queued"
    stage: str = "queued"
    started_at: float | None = None
    finished_at: float | None = None
    result: dict[str, Any] | None = None
    error: JobError | None = None


@dataclass
class _Worker:
    process: BaseProcess
    connection: Any
    """Our end of the pipe; its class differs between operating systems."""
    spawned_at: float = field(default_factory=time.monotonic)
    ready: bool = False
    job: Job | None = None
    started: float = 0.0


class TooManyJobs(Exception):
    pass


class JobManager:
    def __init__(
        self,
        workers: int,
        timeout_seconds: float,
        max_active: int,
        max_finished: int,
        warm: bool,
        max_finished_total: int,
        max_queued: int,
    ) -> None:
        self.max_finished_total = max_finished_total
        self.max_queued = max_queued
        self.size = workers
        self.timeout = timeout_seconds
        self.max_active = max_active
        self.max_finished = max_finished
        self.warm = warm
        self.threads = max(1, (os.cpu_count() or 2) // (workers + 1))
        self._context = mp.get_context("spawn")
        self._jobs: dict[str, Job] = {}
        self._queue: deque[Job] = deque()
        self._workers: list[_Worker] = []
        self._startup_failures = 0
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        with self._lock:
            self._workers = [self._spawn() for _ in range(self.size)]
        self._thread = threading.Thread(target=self._run, name="job-dispatcher", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)
        with self._lock:
            for worker in self._workers:
                self._kill(worker)
            self._workers = []

    @property
    def ready_workers(self) -> int:
        with self._lock:
            return sum(w.ready for w in self._workers)

    def submit(self, session_id: str, task: Task) -> Job:
        with self._lock:
            active = sum(
                j.session_id == session_id and j.state in ACTIVE for j in self._jobs.values()
            )
            if earlier := self._identical(session_id, task):
                return self._reuse(earlier)
            if active >= self.max_active or len(self._queue) >= self.max_queued:
                raise TooManyJobs
            job = Job(new_id("job"), session_id, task, time.time())
            self._jobs[job.id] = job
            self._queue.append(job)
            return job

    def get(self, session_id: str, job_id: str) -> Job | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return job if job and job.session_id == session_id else None

    def cancel(self, session_id: str, job_id: str) -> Job | None:
        with self._lock:
            job = self.get(session_id, job_id)
            if job is None or job.state not in ACTIVE:
                return job
            if job in self._queue:
                self._queue.remove(job)
            for index, worker in enumerate(self._workers):
                if worker.job is job:
                    self._replace(index)
            self._finish(job, "cancelled")
            return job

    def forget_session(self, session_id: str) -> None:
        with self._lock:
            for job in [j for j in self._jobs.values() if j.session_id == session_id]:
                self.cancel(session_id, job.id)
                del self._jobs[job.id]

    # Everything below runs with the lock held.

    def _identical(self, session_id: str, task: Task) -> Job | None:
        """A finished job of this session for exactly the same work. Never across sessions."""
        if task.kind not in REUSABLE_KINDS:
            return None
        return next(
            (
                j
                for j in self._jobs.values()
                if j.session_id == session_id and j.state == "succeeded" and j.task == task
            ),
            None,
        )

    def _reuse(self, earlier: Job) -> Job:
        assert earlier.result is not None
        result = earlier.result
        if "warnings" in result and REUSE_NOTICE not in result["warnings"]:
            result = {**result, "warnings": [*result["warnings"], REUSE_NOTICE]}
        now = time.time()
        job = Job(new_id("job"), earlier.session_id, earlier.task, now, result=result)
        job.started_at = now
        self._jobs[job.id] = job
        self._finish(job, "succeeded")
        return job

    def _spawn(self) -> _Worker:
        ours, theirs = self._context.Pipe()
        process = self._context.Process(
            target=worker_main, args=(theirs, self.threads, self.warm), daemon=True
        )
        process.start()
        theirs.close()
        return _Worker(process, ours)

    def _kill(self, worker: _Worker) -> None:
        worker.process.terminate()
        worker.process.join(timeout=5)
        worker.connection.close()

    def _replace(self, index: int) -> None:
        self._kill(self._workers[index])
        if self._startup_failures < MAX_STARTUP_FAILURES:
            self._workers[index] = self._spawn()
        else:
            del self._workers[index]
            logger.error("Workers keep failing to start; not replacing them")

    def _finish(self, job: Job, state: State, error: JobError | None = None) -> None:
        job.state, job.stage, job.error = state, state, error
        job.finished_at = time.time()
        self._expire(
            lambda j: (
                j.session_id == job.session_id
                and (j.task.kind in SUPPORT_KINDS) == (job.task.kind in SUPPORT_KINDS)
            ),
            self.max_finished,
        )
        self._expire(lambda _: True, self.max_finished_total)

    def _expire(self, belongs: Callable[[Job], bool], keep: int) -> None:
        """Drop the oldest finished jobs of a group beyond its allowance."""
        finished = [j for j in self._jobs.values() if j.state not in ACTIVE and belongs(j)]
        finished.sort(key=lambda j: j.finished_at or 0)
        for old in finished[:-keep]:
            del self._jobs[old.id]

    def _receive(self, worker: _Worker) -> None:
        message = worker.connection.recv()
        kind = message[0]
        if kind == "ready":
            worker.ready = True
            self._startup_failures = 0
            return
        job = worker.job
        if job is None or job.id != message[1]:
            return
        if kind == "stage":
            job.stage = message[2]
        elif kind == "done":
            job.result = message[2]
            self._finish(job, "succeeded")
            worker.job = None
        else:
            self._finish(job, "failed", JobError(*message[2]))
            worker.job = None

    def _check_health(self) -> None:
        now = time.monotonic()
        for index in range(len(self._workers) - 1, -1, -1):
            worker = self._workers[index]
            job = worker.job
            if not worker.process.is_alive():
                if not worker.ready:
                    self._startup_failures += 1
                if job:
                    self._finish(
                        job,
                        "failed",
                        JobError(
                            "WORKER_CRASHED",
                            "The computation process stopped, possibly out of memory.",
                        ),
                    )
                self._replace(index)
            elif job and now - worker.started > self.timeout:
                self._finish(
                    job,
                    "timed_out",
                    JobError("TIMEOUT", f"The job exceeded {self.timeout:g} seconds."),
                )
                self._replace(index)
            elif not worker.ready and now - worker.spawned_at > STARTUP_TIMEOUT_SECONDS:
                self._startup_failures += 1
                self._replace(index)

    def _dispatch(self) -> None:
        if not self._workers:
            while self._queue:
                self._finish(
                    self._queue.popleft(),
                    "failed",
                    JobError(
                        "NO_WORKERS", "No computation process is available. Restart the server."
                    ),
                )
        for worker in self._workers:
            if not self._queue:
                return
            if worker.ready and worker.job is None:
                job = self._queue.popleft()
                job.state, job.stage, job.started_at = "running", "starting", time.time()
                worker.job, worker.started = job, time.monotonic()
                try:
                    worker.connection.send((job.id, job.task))
                except (OSError, ValueError):
                    logger.exception("Could not send job %s to a worker", job.id)

    def _run(self) -> None:
        while not self._stop.is_set():
            with self._lock:
                connections = [w.connection for w in self._workers]
            try:
                readable = wait(connections, timeout=POLL_SECONDS) if connections else []
            except OSError:
                # A connection was closed by a cancellation while we were waiting.
                readable = []
            if not connections:
                time.sleep(POLL_SECONDS)
            with self._lock:
                try:
                    for worker in list(self._workers):
                        if worker.connection in readable and not worker.connection.closed:
                            try:
                                while worker.connection.poll():
                                    self._receive(worker)
                            except (EOFError, OSError):
                                worker.process.join(timeout=1)
                    self._check_health()
                    self._dispatch()
                except Exception:
                    logger.exception("Job dispatcher error")
