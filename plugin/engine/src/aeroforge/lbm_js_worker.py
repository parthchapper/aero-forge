"""Planning off the page's main thread. The planner (zone, levels, budget; about 18 s for the
airplane) runs in a Web Worker built from a Blob of the same source the page holds (a worker
cannot load a .js file from file://). The worker returns the plan, the levels and the size
numbers; the big typed arrays are transferred, not copied. If a worker cannot be made, the same
code runs on the main thread (the page freezes while it does, and says so)."""

from aeroforge.lbm_js_levels import levels_js
from aeroforge.lbm_js_voxel import VOXEL_JS
from aeroforge.lbm_js_zone import zone_js
from aeroforge.lbm_lattice import js_lattice

GLUE = r"""
function lbmCollect(o, seen, out) {  // every ArrayBuffer inside a result, once
  if (!o || typeof o !== "object") return;
  if (ArrayBuffer.isView(o)) {
    if (!seen.has(o.buffer)) { seen.add(o.buffer); out.push(o.buffer); }
    return;
  }
  for (const k in o) lbmCollect(o[k], seen, out);
}
function lbmPlanNow(meshes, alpha, cfg, onTry) {  // -> {plan, B, ex}
  const R = lbmResolve(lbmAlign(meshes, alpha), cfg, onTry);
  return {plan: R.plan, B: R.B, ex: R.ex};
}
self.onmessage = e => {
  try {
    const m = e.data, R = lbmPlanNow(m.meshes, m.alpha, m.cfg,
      (p, ex) => self.postMessage({progress: {hf: p.hf, mb: ex.bytes / 1e6, ok: ex.ok}}));
    const tr = []; lbmCollect(R, new Set(), tr);
    self.postMessage({R}, tr);
  } catch (err) { self.postMessage({error: String(err && err.message || err)}); }
};
"""

JOB_JS = r"""
// a planning job: {promise, cancel}; progress(text) is called per try; path = "worker" | "main"
function lbmPlanJob(meshes, alpha, cfg, progress) {
  let worker = null, cancelled = false;
  const promise = new Promise((ok, no) => {
    const fail = e => no(e instanceof Error ? e : new Error(String(e)));
    try {
      const url = URL.createObjectURL(new Blob([LBM_WORKER_SRC], {type: "text/javascript"}));
      worker = new Worker(url); lbm.planPath = "worker";
      worker.onmessage = e => {
        if (e.data.progress) progress(e.data.progress);
        else if (e.data.error) fail(e.data.error);
        else { worker.terminate(); ok(e.data.R); }
      };
      worker.onerror = e => { worker.terminate(); worker = null;
        if (!cancelled) { lbm.planPath = "main"; setTimeout(() => {
          try { ok(lbmPlanNow(meshes, alpha, cfg, (p, ex) => progress({hf: p.hf,
            mb: ex.bytes / 1e6, ok: ex.ok}))); } catch (err) { fail(err); } }, 30); } };
      worker.postMessage({meshes, alpha, cfg});
    } catch (err) {
      lbm.planPath = "main";
      setTimeout(() => { try { ok(lbmPlanNow(meshes, alpha, cfg, () => 0)); }
        catch (e2) { fail(e2); } }, 30);
    }
  });
  return {promise, cancel() { cancelled = true; if (worker) worker.terminate(); }};
}
"""


def worker_source() -> str:
    """Everything the worker runs, as one script."""
    return "\n".join((js_lattice(), VOXEL_JS, levels_js(), zone_js(), GLUE))
