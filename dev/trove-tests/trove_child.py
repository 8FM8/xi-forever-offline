"""XITrove M3 test helper: a SECOND PROCESS for the lock and concurrency tests of test_trove_restore.py.

One line of JSON on standard input says what to do (never on the command line: the job can carry the test database's
configuration):

  {"do": "hold", "kit": ..., "what": "backup"|"restore", "age": seconds}
        takes the kit's busy lock, prints "held", keeps it until a line arrives on standard input (or until the
        process is killed), prints "released". "age" makes the note in the lock file look that old.
  {"do": "recover"|"rollback", "kit": ..., "cfg": {...}, "go": path}
        waits until the file `go` exists (so that several of these start at the same moment), then runs
        launcher_trove.recover / rollback_world and prints {"outcome": ...} or {"refused": code, "text": ...}.
  {"do": "restore", "kit": ..., "cfg": {...}, "dump": path, "hold_at": step}
        runs launcher_trove.restore_world; when it reaches the named step it prints "at" and waits there until it is
        killed - "the launcher's process ended at this step", with a real process.
"""
import json, os, sys, time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import launcher_trove as trove            # noqa: E402


def main():
    job = json.loads(sys.stdin.readline())
    kit = job["kit"]
    if job["do"] == "hold":
        with trove._Busy(kit, job.get("what", "backup")):
            if job.get("age"):
                fd, note = trove._busy["fd"], dict(trove._busy["info"], since=time.time() - job["age"])
                os.lseek(fd, 0, os.SEEK_SET)
                os.ftruncate(fd, 0)
                os.write(fd, json.dumps(note).encode("utf-8"))
            print("held", flush=True)
            sys.stdin.readline()
        print("released", flush=True)
        return 0
    if job["do"] in ("recover", "rollback"):
        for _ in range(6000):
            if os.path.exists(job["go"]):
                break
            time.sleep(0.01)
        action = trove.recover if job["do"] == "recover" else trove.rollback_world
        try:
            out = action(job["cfg"], kit=kit, running=False, restart=lambda: None, log=lambda line: None)
            print(json.dumps({"outcome": out["outcome"]}), flush=True)
        except trove.TroveRefusal as e:
            print(json.dumps({"refused": e.code, "text": str(e)}), flush=True)
        return 0
    if job["do"] == "restore":
        def at(step):
            if step == job["hold_at"]:
                print("at", flush=True)
                time.sleep(3600)
        try:
            out = trove.restore_world(job["cfg"], job["dump"], kit=kit, confirm=lambda info: True, running=False, log=lambda line: None, hooks={"on": at})
            print(json.dumps({"outcome": out["outcome"]}), flush=True)
        except trove.TroveRefusal as e:
            print(json.dumps({"refused": e.code, "text": str(e)}), flush=True)
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
