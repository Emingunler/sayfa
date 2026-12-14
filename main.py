import json
import sys
from pathlib import Path


def worker(request, response):
    try:
        from converters.jobs import assemble, convert_to_folder
        job = json.loads(Path(request).read_text(encoding="utf-8"))
        if job["action"] == "assemble":
            paths = assemble(job["sources"], job["destination"])
        else:
            paths = convert_to_folder(job["sources"][0], job["destination"], job["target"])
        data = {"files": paths}
    except Exception as exc:
        data = {"error": str(exc) or type(exc).__name__}
    Path(response).write_text(json.dumps(data), encoding="utf-8")
    return int("error" in data)


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()
    if len(sys.argv) == 4 and sys.argv[1] == "--worker":
        sys.exit(worker(*sys.argv[2:]))
    from studio.window import launch
    sys.exit(launch())
