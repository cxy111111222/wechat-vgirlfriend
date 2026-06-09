"""Test avatar photo upload + head job."""

from __future__ import annotations

import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

API = "http://127.0.0.1:8000"


def main() -> int:
    front = next(Path(ROOT / ".work/conversations").rglob("front.jpg"), None)
    print("photo:", front)

    with httpx.Client(timeout=300) as c:
        h = c.get(f"{API}/health").json()
        print("health:", h)

        conv = c.get(f"{API}/api/v1/conversations/primary").json()
        cid = conv["id"]
        print("conversation:", cid, "avatar_status:", conv.get("avatar_status"))

        if not front:
            print("FAIL: no front.jpg in .work/conversations")
            return 1

        t0 = time.time()
        with front.open("rb") as f:
            r = c.post(
                f"{API}/api/v1/conversations/{cid}/avatar-from-photo",
                files={"front": ("front.jpg", f, "image/jpeg")},
            )
        print("upload:", r.status_code, f"({time.time() - t0:.1f}s)")
        if r.status_code != 200:
            print(r.text[:500])
            return 1

        job_id = r.json()["job_id"]
        print("job_id:", job_id)

        for _ in range(10):
            j = c.get(f"{API}/api/v1/jobs/{job_id}").json()
            print("job:", j.get("status"), j.get("error_code"), j.get("head_glb_url"))
            if j.get("status") in ("done", "failed"):
                conv2 = c.get(f"{API}/api/v1/conversations/primary").json()
                print("conv after:", conv2.get("avatar_status"), conv2.get("avatar_glb_url"))
                glb = conv2.get("avatar_glb_url")
                if glb:
                    gr = c.get(f"{API}{glb}")
                    print("glb size:", len(gr.content), "bytes")
                return 0 if j.get("status") == "done" else 1
            time.sleep(1)

    print("FAIL: job did not finish")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
