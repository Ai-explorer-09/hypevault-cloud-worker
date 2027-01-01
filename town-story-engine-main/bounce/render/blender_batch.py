"""Persistent single-process Blender batch renderer for segmented stories.

Runs blender_render.py sequentially across multiple baked segments inside a single
Blender process, avoiding per-segment startup and GPU driver warmup overhead.
"""
import json
import os
import runpy
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
RENDER_PY = os.path.join(HERE, "blender_render.py")


def _reset_project_modules():
    root_norm = os.path.normcase(os.path.abspath(ROOT))
    for k, m in list(sys.modules.items()):
        fp = getattr(m, "__file__", None)
        if fp and os.path.normcase(os.path.abspath(fp)).startswith(root_norm):
            sys.modules.pop(k, None)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    manifest_path = os.path.abspath(argv[0])
    extra = argv[1:]
    jobs = json.load(open(manifest_path, encoding="utf8"))

    orig_path = list(sys.path)
    for idx, job in enumerate(jobs):
        bake = os.path.abspath(job["bake"])
        outdir = os.path.abspath(job["outdir"])
        done_marker = os.path.join(os.path.dirname(outdir), ".done")
        if os.path.exists(done_marker):
            os.remove(done_marker)

        bpy.app.handlers.frame_change_pre.clear()
        sys.path[:] = list(orig_path)
        _reset_project_modules()

        sys.argv = ["blender", "-b", "--", bake, outdir] + extra
        runpy.run_path(RENDER_PY, run_name="__main__")
        with open(done_marker, "w", encoding="utf8") as fh:
            fh.write("ok\n")
        print(f"BATCH_SEG_OK {job.get('seg', idx)}", flush=True)

    print(f"BATCH_RENDERED {len(jobs)}", flush=True)


if __name__ == "__main__":
    main()
