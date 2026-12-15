"""Durable jobs on saved circuit copies and isolated MCP child processes."""

import asyncio
from contextlib import contextmanager, closing
from hashlib import file_digest
import json
import os
from pathlib import Path
import sqlite3
import sys
from shutil import copyfile
from uuid import uuid4

from .backends import Backend, start_backends


OUTPUTS = {
    "native_run_analysis": ("native", {}),
    "native_run_ac_sweep": ("native", {}),
    "native_run_parameter_sweep": ("native", {}),
    "native_run_grapher": ("native", {"output_path": "grapher.png"}),
    "com_simulate_ms14": ("com", {"output_dir": "simulation"}),
    "com_beautify_schematic": ("com", {"output_ms14": "layout.ms14"}),
    "com_set_component_positions": ("com", {"output_ms14": "layout.ms14"}),
    "com_update_component_params": ("com", {"output_ms14": "updated.ms14"}),
    "com_decode_ms14_file": ("com", {"output_xml": "design.xml"}),
    "com_export_ms14_spice": ("com", {"output_spice": "design.cir"}),
}


def digest(path):
    with Path(path).open("rb") as source:
        return file_digest(source, "sha256").hexdigest()


@contextmanager
def scheduler_lock(path):
    with path.open("a+b") as lock:
        lock.seek(0)
        if os.name == "nt":
            import msvcrt
            lock.seek(0)
            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                yield False
                return
        else:
            import fcntl
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                yield False
                return
        yield True


class JobQueue:
    def __init__(self, root, backends):
        self.root = Path(root).expanduser().resolve()
        self.backends = backends

    @contextmanager
    def db(self):
        self.root.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.root / "queue.sqlite3")) as connection, connection:
            connection.row_factory = sqlite3.Row
            connection.execute("""
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY, tool TEXT, lane TEXT, state TEXT, source TEXT,
                    spec TEXT, timeout INTEGER, attempt INTEGER DEFAULT 0, result TEXT,
                    retry_of TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)
            yield connection

    def submit(self, tool, source_path, arguments, timeout, retry_of=None):
        lane, outputs = OUTPUTS[tool]
        if not self.backends[lane].supports(tool.removeprefix("com_") if lane == "com" else tool):
            raise ValueError(f"Backend does not currently advertise {tool}")
        source = Path(source_path).expanduser()
        if not source.is_absolute() or source.suffix.lower() != ".ms14":
            raise ValueError("source_path must be an absolute .ms14 path")
        reserved = outputs.keys() | {"source_path", "ms14_path", "save_to_source", "overwrite"}
        if set(arguments) & reserved:
            raise ValueError("The queue controls input and output paths and source saves")
        identifier = uuid4().hex
        folder = self.root / identifier
        folder.mkdir(parents=True)
        snapshot = folder / "source.ms14"
        try:
            copyfile(source, snapshot)
            spec = json.dumps({"arguments": arguments, "sha256": digest(snapshot)}, allow_nan=False)
        except (OSError, ValueError):
            snapshot.unlink(missing_ok=True)
            folder.rmdir()
            raise
        with self.db() as db:
            db.execute("INSERT INTO jobs (id,tool,lane,state,source,spec,timeout,retry_of) VALUES (?,?,?,?,?,?,?,?)",
                       (identifier, tool, lane, "queued", str(snapshot), spec, timeout, retry_of))
        return self.status(identifier)

    def status(self, job_id, include_result=True):
        with self.db() as db:
            columns = "id,tool,lane,state,source,timeout,attempt,retry_of,created"
            if include_result:
                columns += ",result"
            row = db.execute(f"SELECT {columns} FROM jobs WHERE id=?", (job_id,)).fetchone()
        if row is None:
            raise ValueError("Unknown job ID")
        public = dict(row)
        public["job_id"] = public.pop("id")
        if public.get("result"):
            public["result"] = json.loads(public["result"])
        return public

    def list(self, limit):
        with self.db() as db:
            rows = db.execute("SELECT id,tool,state,attempt,created,retry_of FROM jobs ORDER BY rowid DESC LIMIT ?",
                              (limit,)).fetchall()
        return {"jobs": [dict(row) for row in rows]}

    def cancel(self, job_id):
        with self.db() as db:
            db.execute("UPDATE jobs SET state = CASE state WHEN 'queued' THEN 'cancelled' ELSE 'cancelling' END "
                       "WHERE id=? AND state IN ('queued','running')", (job_id,))
        return self.status(job_id)

    def retry(self, job_id):
        previous = self.status(job_id)
        if previous["state"] not in {"failed", "timed_out", "cancelled"}:
            raise ValueError("Retry requires a failed, cancelled, or timed-out job")
        with self.db() as db:
            spec = json.loads(db.execute("SELECT spec FROM jobs WHERE id=?", (job_id,)).fetchone()[0])
        if digest(previous["source"]) != spec["sha256"]:
            raise ValueError("Saved input no longer matches the submitted snapshot")
        return self.submit(previous["tool"], previous["source"], spec["arguments"], previous["timeout"], job_id)

    def finish(self, job_id, state, result):
        with self.db() as db:
            db.execute("UPDATE jobs SET state=CASE state WHEN 'cancelling' THEN 'cancelled' ELSE ? END,"
                       " result=CASE state WHEN 'cancelling' THEN NULL ELSE ? END WHERE id=?",
                       (state, json.dumps(result), job_id))

    async def execute(self, row):
        spec = json.loads(row["spec"])
        if digest(row["source"]) != spec["sha256"]:
            raise ValueError("Saved input no longer matches the submitted snapshot")
        folder = Path(row["source"]).parent / f"attempt-{row['attempt']}"
        folder.mkdir()
        lane, outputs = OUTPUTS[row["tool"]]
        config = self.backends[lane].config
        if lane == "native":
            config = {**config, "env": {**(config.get("env") or {}), "MULTISIM_NATIVE_DATA_DIR": str(folder)}}
        backend = Backend(lane, config, ())

        async def call(name, arguments):
            response = await backend.call_tool(name, arguments, read_timeout_seconds=row["timeout"])
            result = response.structured_content
            if result is None:
                result = json.loads(response.content[0].text)
            if response.is_error or result.get("error") or result.get("success") is False:
                raise RuntimeError(result.get("error") or str(result))
            if result.get("status") in {"failed", "interrupted", "cancelled"}:
                raise RuntimeError(str(result.get("error") or result["status"]))
            return result

        arguments = {**spec["arguments"], **{key: str(folder / file) for key, file in outputs.items()}}
        async with start_backends({lane: backend}, sys.stderr):
            if lane == "com":
                key = "source_path" if row["tool"] == "com_decode_ms14_file" else "ms14_path"
                return await call(row["tool"].removeprefix("com_"), {**arguments, key: row["source"]})
            copy = str(folder / "working.ms14")
            await call("native_open_copy", {"source_path": row["source"], "output_path": copy})
            try:
                return await call(row["tool"], arguments)
            finally:
                if not asyncio.current_task().cancelling():
                    await call("native_close_copy", {"save_changes": False, "discard_copy_path": copy})

    async def run_job(self, row):
        job_id = row["id"]
        task = asyncio.create_task(self.execute(row))
        try:
            async with asyncio.timeout(row["timeout"]):
                while not task.done():
                    if self.status(job_id)["state"] == "cancelling":
                        task.cancel()
                        break
                    await asyncio.wait({task}, timeout=0.25)
                if task.cancelling() or task.cancelled():
                    state, result = "cancelled", None
                else:
                    state, result = "succeeded", task.result()
        except TimeoutError:
            state, result = "timed_out", {"error": "Job exceeded its time limit"}
        except Exception as error:
            state, result = "failed", {"error": str(error)}
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        self.finish(job_id, state, result)

    async def run(self):
        self.root.mkdir(parents=True, exist_ok=True)
        pending = {}
        while True:
            with scheduler_lock(self.root / "scheduler.lock") as acquired:
                if acquired:
                    with self.db() as db:
                        db.execute("UPDATE jobs SET state='queued' WHERE state='running'")
                        db.execute("UPDATE jobs SET state='cancelled' WHERE state='cancelling'")
                    try:
                        while True:
                            pending = {task: lane for task, lane in pending.items() if not task.done()}
                            for lane, capacity in (("native", 1), ("com", 3)):
                                available = capacity - list(pending.values()).count(lane)
                                with self.db() as db:
                                    rows = db.execute(
                                        "UPDATE jobs SET state='running', attempt=attempt+1 WHERE id IN "
                                        "(SELECT id FROM jobs WHERE state='queued' AND lane=? ORDER BY rowid LIMIT ?) "
                                        "RETURNING *", (lane, available),
                                    ).fetchall()
                                for row in rows:
                                    pending[asyncio.create_task(self.run_job(dict(row)))] = lane
                            await asyncio.sleep(0.25)
                    finally:
                        for task in pending:
                            task.cancel()
                        await asyncio.gather(*pending, return_exceptions=True)
            await asyncio.sleep(1)
