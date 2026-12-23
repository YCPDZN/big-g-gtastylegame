"""Runs work on every core, for the London tools."""
import os
import pickle
import sys
import traceback


def spread(work, jobs):
    """Runs the jobs on every core. The workers are copies of this process, so they know what it knows.
    (Not multiprocessing: its workers would wait for ever for the file that called them to finish being imported.)"""
    n = min(os.cpu_count() or 1, len(jobs))
    if n < 2 or not hasattr(os, "fork"):
        return [work(j) for j in jobs]
    sys.stdout.flush()
    pipes, out = [], [None] * len(jobs)
    for w in range(n):
        r, s = os.pipe()
        pid = os.fork()
        if pid == 0:
            try:
                with os.fdopen(s, "wb") as f:
                    pickle.dump([(i, work(jobs[i])) for i in range(w, len(jobs), n)], f, -1)
                os._exit(0)
            except BaseException:
                traceback.print_exc()
                os._exit(1)
        os.close(s)
        pipes.append((pid, r))
    for pid, r in pipes:
        with os.fdopen(r, "rb") as f:
            data = f.read()
        if os.waitpid(pid, 0)[1]:
            raise RuntimeError("a worker failed: see above")
        for i, v in pickle.loads(data):
            out[i] = v
    return out
