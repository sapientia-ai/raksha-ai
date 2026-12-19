"""Stage timing without logging questions, evidence, or model outputs."""
import logging
import time
from functools import wraps
from pathlib import Path
from logging.handlers import RotatingFileHandler
from threading import Lock

logger = logging.getLogger('capstone.rag.performance')
_lock = Lock()

def configure():
    with _lock:
        if logger.handlers:
            return
        logger.setLevel(logging.INFO)
        try:
            path = Path(__file__).resolve().parents[1] / 'data' / 'evaluation' / 'rag_performance.log'
            path.parent.mkdir(parents=True, exist_ok=True)
            handler = RotatingFileHandler(path, maxBytes=2_000_000, backupCount=2, encoding='utf-8')
            handler.setFormatter(logging.Formatter('%(asctime)s | %(process)d | %(message)s'))
            logger.addHandler(handler)
        except OSError:
            logger.warning('Performance log file unavailable; using application logging')

def timed_call(stage, fn, *args, **kwargs):
    configure()
    start = time.perf_counter()
    logger.info('START stage=%s', stage)
    try:
        result = fn(*args, **kwargs)
    except BaseException as exc:
        logger.info('END stage=%s status=error type=%s elapsed=%.3fs', stage, type(exc).__name__, time.perf_counter()-start)
        raise
    logger.info('END stage=%s status=returned elapsed=%.3fs', stage, time.perf_counter()-start)
    return result

def timed(stage):
    def decorate(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            return timed_call(stage, fn, *args, **kwargs)
        return wrapped
    return decorate
