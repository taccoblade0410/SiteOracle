import json
import sys
from .engine import screen
from .pack import inventory


def main():
    for line in sys.stdin:
        request_id = None
        try:
            req = json.loads(line)
            request_id = req["id"]
            def emit(event, **data):
                print(json.dumps(dict(id=request_id,event=event,**data)),flush=True)
            params = req["params"]
            if req["method"]=="validate_pack":
                manifest,_=inventory(params["pack"])
                emit("done",manifest=manifest)
            elif req["method"]=="screen":
                path=screen(params["pack"],params["project"],params["config"],
                            lambda phase,pct:emit("progress",phase=phase,pct=pct))
                emit("done",directory=str(path))
            else:
                raise ValueError("Unknown method")
        except Exception as exc:
            print(json.dumps(dict(id=request_id,event="error",code="JOB_FAILED",message=str(exc))),flush=True)
