"""JS of the LBM flow view's run loop and controls: the overlay canvas, Run / Pause / Reset, the
steps-per-second counter, the settling note, the display toggles, and the two hooks into the
Wind tunnel tab (`tunnelframe` when the alpha slider moves, `tunneltab` when the tab is shown or
hidden). Steps per frame adapt to keep a frame near LBMCFG.frame_ms."""

UI_JS = r"""
function lbmCanvas() {  // transparent WebGPU canvas over the three.js one; the mouse passes through
  const c = document.createElement("canvas");
  c.style.cssText = "position:absolute;left:0;top:0;width:100%;height:100%;pointer-events:none;"
    + "z-index:1;display:none";
  view.appendChild(c); lbm.canvas = c;
  lbm.ctx = c.getContext("webgpu");
  lbm.ctx.configure({device: lbm.device, format: lbm.fmt, alphaMode: "premultiplied"});
  lbmResize();
}
function lbmResize() {
  if (!lbm.canvas) return;
  const s = LBMCFG.render_scale * Math.min(window.devicePixelRatio || 1, 2);
  lbm.canvas.width = Math.max(2, Math.round(view.clientWidth * s));
  lbm.canvas.height = Math.max(2, Math.round(view.clientHeight * s));
  lbm.dirty = true;
}
function lbmDispatch(pass, bind, d) {
  pass.setBindGroup(0, bind); pass.dispatchWorkgroups(Math.ceil(d.n[0] / 4), Math.ceil(d.n[1] / 4),
    Math.ceil(d.n[2] / 4));
}
function lbmSteps(enc, K) {  // K lattice steps, then the display fields and the tracers
  const d = lbm.dom, G = lbm.G, P = lbm.P, pass = enc.beginComputePass();
  pass.setPipeline(P.step);
  for (let s = 0; s < K; s++) { lbmDispatch(pass, lbm.par ? G.stepB : G.stepA, d); lbm.par ^= 1; }
  pass.setPipeline(P.mom); lbmDispatch(pass, lbm.par ? G.momB : G.momA, d);
  pass.setPipeline(P.fields); lbmDispatch(pass, G.fields, d);
  if (lbm.showT) {
    pass.setPipeline(P.adv); pass.setBindGroup(0, G.adv);
    pass.dispatchWorkgroups(Math.ceil(LBMCFG.tracers / 64));
  }
  pass.end();
}
function lbmSubmit(K) {
  const dev = lbm.device, enc = dev.createCommandEncoder();
  lbmWriteView();
  if (K > 0) { if (lbm.showT) lbmWriteTracers(K); lbmSteps(enc, K); lbm.frame++; }
  const r = enc.beginRenderPass({colorAttachments: [{view: lbm.ctx.getCurrentTexture().createView(),
    clearValue: {r: 0, g: 0, b: 0, a: 0}, loadOp: "clear", storeOp: "store"}]});
  r.setPipeline(lbm.P.volume); r.setBindGroup(0, lbm.G.volume); r.draw(3);
  if (lbm.showT) { r.setPipeline(lbm.P.sprites); r.setBindGroup(0, lbm.G.sprites);
    r.draw(6, LBMCFG.tracers); }
  r.end(); dev.queue.submit([enc.finish()]);
}
function lbmStatus() {
  lbmEl("lbm-sps").textContent = lbm.sps.toFixed(0) + " steps/s · step " + lbm.steps;
  const per = lbm.settleSteps / LBMCFG.settle_passes, done = (lbm.steps - lbm.settleFrom) / per;
  lbmEl("lbm-settle").textContent = done < LBMCFG.settle_passes
    ? "settling: the flow has passed the airplane " + done.toFixed(1) + " of "
      + LBMCFG.settle_passes + " times; read the picture after that"
    : "settled (flow has passed the airplane " + LBMCFG.settle_passes + " times)";
}
function lbmLoop() {
  if (!lbm.visible || !lbm.ok) { lbm.looping = false; return; }
  lbm.looping = true;
  const K = lbm.running ? lbm.K : 0;
  if (K === 0 && !lbm.dirty) { requestAnimationFrame(lbmLoop); return; }
  lbm.dirty = false;
  const t0 = performance.now();
  lbmSubmit(K);
  lbm.device.queue.onSubmittedWorkDone().then(() => {
    const dt = performance.now() - t0;
    if (K > 0) {
      lbm.steps += K; lbm.sps = lbm.sps ? 0.8 * lbm.sps + 0.2 * K * 1000 / dt : K * 1000 / dt;
      lbm.K = Math.max(1, Math.min(LBMCFG.max_steps_per_frame, 2 * K + 1,
        Math.round(K * LBMCFG.frame_ms / dt)));
    }
    lbmStatus(); requestAnimationFrame(lbmLoop);
  });
}
function lbmReset() {
  const enc = lbm.device.createCommandEncoder(), pass = enc.beginComputePass();
  lbmWriteParams(); pass.setPipeline(lbm.P.init); lbmDispatch(pass, lbm.G.init, lbm.dom);
  pass.end();
  lbm.device.queue.submit([enc.finish()]);
  lbm.par = 0; lbm.steps = 0; lbm.settleFrom = 0; lbm.frame = 0; lbm.sps = 0; lbm.dirty = true;
}
function lbmControls() {
  const on = (id, ev, fn) => lbmEl(id).addEventListener(ev, fn);
  on("lbm-run", "click", () => { lbm.running = true; });
  on("lbm-pause", "click", () => { lbm.running = false; });
  on("lbm-reset", "click", lbmReset);
  on("lbm-showp", "change", e => { lbm.showP = e.target.checked; lbm.dirty = true; });
  on("lbm-showv", "change", e => { lbm.showV = e.target.checked; lbm.dirty = true; });
  on("lbm-showt", "change", e => {
    lbm.showT = e.target.checked; lbm.frame = 0; lbm.dirty = true;
  });
  on("lbm-op", "input", e => { lbm.opacity = +e.target.value; lbm.dirty = true; });
  on("lbm-vt", "input", e => { lbm.vortThr = +e.target.value; lbm.dirty = true; });
  controls.addEventListener("change", () => { lbm.dirty = true; });
  window.addEventListener("resize", lbmResize);
}
async function lbmEnter() {
  if (!lbm.tried) {
    lbm.tried = true; lbmNote("starting the flow simulation (voxelising the airplane)…");
    try {
      if (await lbmSetup()) {
        lbmCanvas(); lbmControls(); lbmReset(); lbm.ok = true; window.lbmActive = true;
        lines.visible = false; lbmNote("");
        const c = lbm.dom;
        const mc = (c.n[0] * c.n[1] * c.n[2] / 1e6).toFixed(2);
        lbmEl("lbm-grid").textContent = c.n.join(" x ") + " cells (" + mc + " M), cell "
          + (c.h * 1000).toFixed(1) + " mm, chord " + (T.c_ref_m / c.h).toFixed(1) + " cells";
      }
    } catch (err) { lbmFallback("The flow simulation could not start: " + err.message + "."); }
  }
  if (lbm.ok) { lbm.canvas.style.display = lbm.visible ? "" : "none"; lbm.dirty = true;
    if (lbm.visible && !lbm.looping) lbmLoop(); }
}
window.addEventListener("tunnelframe", e => {
  lbm.dir = e.detail.fs;
  if (lbm.ok) { lbmWriteParams(); lbm.settleFrom = lbm.steps; lbm.dirty = true; }
});
window.addEventListener("tunneltab", e => {
  lbm.visible = e.detail.on;
  if (e.detail.on) lbmEnter(); else if (lbm.canvas) lbm.canvas.style.display = "none";
});
"""
