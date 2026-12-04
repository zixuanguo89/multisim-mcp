import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from multisim_unified_mcp.jobs import JobQueue


class AvailableBackend:
    def supports(self, _):
        return True


class JobQueueTest(unittest.IsolatedAsyncioTestCase):
    async def test_restart_reschedules_and_preserves_input_and_attempt_number(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source.ms14"
            source.write_bytes(b"original")
            backends = {"native": AvailableBackend()}
            queue = JobQueue(root / "jobs", backends)
            job = queue.submit("native_run_analysis", str(source), {}, 5)["job_id"]
            source.write_bytes(b"changed")
            started = asyncio.Event()

            async def interrupted(_row):
                started.set()
                await asyncio.Event().wait()

            queue.execute = interrupted
            scheduler = asyncio.create_task(queue.run())
            await asyncio.wait_for(started.wait(), 5)
            scheduler.cancel()
            await asyncio.gather(scheduler, return_exceptions=True)
            self.assertEqual(queue.status(job)["state"], "running")

            reopened = JobQueue(root / "jobs", backends)

            async def complete(row):
                self.assertEqual(Path(row["source"]).read_bytes(), b"original")
                return {"points": 1}

            reopened.execute = complete
            scheduler = asyncio.create_task(reopened.run())
            try:
                async with asyncio.timeout(5):
                    while reopened.status(job)["state"] != "succeeded":
                        await asyncio.sleep(0.02)
                self.assertEqual(reopened.status(job)["attempt"], 2)
            finally:
                scheduler.cancel()
                await asyncio.gather(scheduler, return_exceptions=True)

    async def test_running_cancellation_releases_worker_before_terminal_state(self):
        with TemporaryDirectory() as temp:
            source = Path(temp) / "source.ms14"
            source.write_bytes(b"fixture")
            queue = JobQueue(Path(temp) / "jobs", {"com": AvailableBackend()})
            job = queue.submit("com_export_ms14_spice", str(source), {}, 5)["job_id"]
            started, released = asyncio.Event(), asyncio.Event()

            async def execute(_row):
                try:
                    started.set()
                    await asyncio.Event().wait()
                finally:
                    released.set()

            queue.execute = execute
            scheduler = asyncio.create_task(queue.run())
            try:
                await asyncio.wait_for(started.wait(), 5)
                self.assertEqual(queue.cancel(job)["state"], "cancelling")
                async with asyncio.timeout(5):
                    while queue.status(job)["state"] != "cancelled":
                        await asyncio.sleep(0.02)
                self.assertTrue(released.is_set())
                self.assertEqual(queue.retry(job)["retry_of"], job)
            finally:
                scheduler.cancel()
                await asyncio.gather(scheduler, return_exceptions=True)
