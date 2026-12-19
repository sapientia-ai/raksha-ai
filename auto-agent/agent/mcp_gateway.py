"""Persistent stdio session owned by one worker task; no automatic replay."""
import asyncio
import logging
import time
import json
import queue
import threading
import atexit
from concurrent.futures import Future, TimeoutError
from mcp_integration.automotive_client import open_mcp_session
logger = logging.getLogger('capstone.mcp')

def extract_payload(response):
    if response.isError: raise RuntimeError('MCP returned an error')
    value = getattr(response, 'structuredContent', None)
    if isinstance(value, dict):
        if 'status' in value or 'execution_status' in value: return value
        if isinstance(value.get('result'), dict): return value['result']
    for item in response.content:
        if getattr(item, 'type', None) == 'text':
            try: value = json.loads(item.text)
            except ValueError: continue
            if isinstance(value, dict): return value
    raise ValueError('Missing MCP response')

class PersistentMCPGateway:
    def __init__(self, idle_seconds=300, session_factory=None):
        self.idle_seconds = idle_seconds
        self.factory = session_factory or open_mcp_session
        self.lock = threading.RLock()
        self.jobs = queue.Queue()
        self.worker = None
        self.closed = False
        atexit.register(self.close)

    def __call__(self, tool, arguments, question):
        with self.lock:
            if self.closed: raise RuntimeError('MCP gateway closed')
            if self.worker is None or not self.worker.is_alive():
                self.worker = threading.Thread(target=self._run, daemon=True, name='capstone-mcp')
                self.worker.start()
            future = Future()
            self.jobs.put((tool, arguments, question, future))
        start = time.monotonic()
        while True:
            try: return future.result(timeout=15)
            except TimeoutError:
                if future.done(): return future.result()
                logger.info('Waiting for MCP | tool=%s elapsed=%.0fs', tool, time.monotonic()-start)

    def _run(self):
        try: asyncio.run(self._serve())
        except BaseException:
            logger.exception('MCP worker terminated')
        finally:
            with self.lock:
                self.worker = None
                while True:
                    try: job = self.jobs.get_nowait()
                    except queue.Empty: break
                    if job is not None and not job[3].done(): job[3].set_exception(RuntimeError('MCP worker stopped; request not replayed'))

    async def _serve(self):
        while True:
            try: job = await asyncio.to_thread(self.jobs.get, True, 1)
            except queue.Empty:
                if self.closed: return
                continue
            if job is None: return
            try:
                start = time.monotonic()
                logger.info('Opening persistent MCP session')
                async with self.factory() as (session, initialization):
                    logger.info('MCP connected | startup=%.2fs', time.monotonic()-start)
                    while job is not None:
                        tool, arguments, question, future = job
                        args = dict(arguments)
                        if tool == 'create_investigation_case': args = {'case': args}
                        args['original_question'] = question
                        start = time.monotonic()
                        logger.info('Invoking MCP | tool=%s', tool)
                        result = extract_payload(await session.call_tool(tool, args))
                        logger.info('MCP tool completed | tool=%s elapsed=%.2fs', tool, time.monotonic()-start)
                        future.set_result(result)
                        job = None
                        try: job = await asyncio.to_thread(self.jobs.get, True, self.idle_seconds)
                        except queue.Empty:
                            logger.info('Closing idle MCP session')
                            break
                        if job is None: return
                        logger.info('Reusing persistent MCP session')
            except Exception as exc:
                logger.error('MCP session failed | type=%s; no replay', type(exc).__name__)
                if job is not None and not job[3].done(): job[3].set_exception(exc)

    def close(self):
        with self.lock:
            if self.closed: return
            self.closed = True
            self.jobs.put(None)
            worker = self.worker
        if worker and worker is not threading.current_thread(): worker.join(timeout=5)
        atexit.unregister(self.close)

# Compatibility for existing CLI callers; runtime uses its own isolated gateway.
def invoke_mcp(tool, arguments, question):
    gateway = PersistentMCPGateway()
    try: return gateway(tool, arguments, question)
    finally: gateway.close()
