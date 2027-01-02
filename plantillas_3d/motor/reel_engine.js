import * as THREE from "../lib/three.module.js";
import { CROSSFADE_FRAG, RADIAL_GLOW_VERT } from "./shaders.js";
import { createScene as createCieloSilueta } from "./escenas/cielo_silueta_3d.js";
import { createScene as createOrbita } from "./escenas/orbita_3d.js";
import { createScene as createPlaneta } from "./escenas/planeta_3d.js";
import { createScene as createPulsoCosmico } from "./escenas/pulso_cosmico_3d.js";
import { createScene as createSuperficieAstro } from "./escenas/superficie_y_astro_3d.js";
import { createScene as createTerminalCierre } from "./escenas/terminal_cierre_cursor.js";
import { createScene as createTerminalCodigo } from "./escenas/terminal_codigo_vivo.js";
import { createScene as createTerminalGancho } from "./escenas/terminal_gancho_flujo.js";
import { createScene as createTerminalHomenaje } from "./escenas/terminal_homenaje_tipografico.js";
import { createScene as createTerminalMainframe } from "./escenas/terminal_mainframe_cintas.js";
import { createScene as createTerminalRed } from "./escenas/terminal_red_nodos.js";
import { createScene as createTerminalTorre } from "./escenas/terminal_torre_legado.js";

const TEMPLATE_REGISTRY = {
  planeta_3d: createPlaneta,
  orbita_3d: createOrbita,
  pulso_cosmico_3d: createPulsoCosmico,
  superficie_y_astro_3d: createSuperficieAstro,
  cielo_silueta_3d: createCieloSilueta,
  terminal_gancho_flujo: createTerminalGancho,
  terminal_mainframe_cintas: createTerminalMainframe,
  terminal_codigo_vivo: createTerminalCodigo,
  terminal_homenaje_tipografico: createTerminalHomenaje,
  terminal_red_nodos: createTerminalRed,
  terminal_torre_legado: createTerminalTorre,
  terminal_cierre_cursor: createTerminalCierre,
};

function escapeHtml(raw) {
  return String(raw || "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function renderHookMarkup(gancho) {
  const host = document.getElementById("hook-headline");
  if (!host || !gancho || gancho.activo === false) return null;

  const frase = String(gancho.frase_grande || "").trim();
  if (!frase) return null;

  const accentWord = String(gancho.palabra_acento || "").trim();
  let formatted = escapeHtml(frase);
  if (accentWord) {
    const escapedTarget = escapeHtml(accentWord);
    const re = new RegExp(`(${escapedTarget.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")})`, "i");
    formatted = formatted.replace(re, '<span class="hook-accent">$1</span>');
  }

  const kicker = String(gancho.subtitulo || "").trim();
  const kickerHtml = kicker ? `<div class="hook-kicker">${escapeHtml(kicker)}</div>` : "";
  host.innerHTML = `${kickerHtml}<div class="hook-headline-text">${formatted}</div>`;
  return host;
}

function buildTimeline(cfg, duration, isCoverMode, onSeekTime) {
  const stage = document.getElementById("caption-stage");
  const tl = gsap.timeline({ paused: true });

  const proxy = { t: 0 };
  tl.to(
    proxy,
    {
      t: duration,
      duration,
      ease: "none",
      onUpdate: () => onSeekTime(tl.time()),
    },
    0
  );

  // Gancho del primer segundo: frase principal grande con entrada ágil en t=0.05..0.38s
  const gancho = cfg.gancho || {};
  const hookEl = renderHookMarkup(gancho);
  if (hookEl) {
    if (isCoverMode) {
      tl.set(hookEl, { opacity: 1, visibility: "visible", y: 0, scale: 1 }, 0);
    } else {
      const hookDur = Math.max(1.2, Math.min(duration, Number(gancho.duracion_seg || 2.4)));
      const fadeOutAt = Math.max(0.9, hookDur - 0.32);
      tl.set(hookEl, { opacity: 0, visibility: "hidden" }, 0);
      tl.set(hookEl, { visibility: "visible" }, 0.04);
      tl.fromTo(
        hookEl,
        { opacity: 0, y: 34, scale: 1.12 },
        { opacity: 1, y: 0, scale: 1.0, duration: 0.34, ease: "power3.out", immediateRender: false },
        0.04
      );
      tl.to(
        hookEl,
        { opacity: 0, y: -18, scale: 0.98, duration: 0.30, ease: "power2.in", immediateRender: false },
        fadeOutAt
      );
      tl.set(hookEl, { opacity: 0, visibility: "hidden" }, hookDur);
    }
  }

  // Subtítulos palabra por palabra bajados al tercio inferior (ocultos en modo portada PNG)
  const blocks = isCoverMode ? [] : cfg.subtitulos || [];
  blocks.forEach((blk, bi) => {
    const blkEl = document.createElement("div");
    blkEl.className = "caption-block";
    blkEl.id = "cap-blk-" + bi;

    const box = document.createElement("div");
    box.className = "cap-slam-box";

    const words = blk.palabras || [];
    words.forEach((w, wi) => {
      const span = document.createElement("span");
      span.className = "cap-slam-word" + (w.destacado ? " is-featured" : "");
      span.id = `cap-w-${bi}-${wi}`;
      span.textContent = String(w.word);
      box.appendChild(span);
    });

    blkEl.appendChild(box);
    stage.appendChild(blkEl);

    const nextBlk = blocks[bi + 1];
    const vStart = Math.max(0, Number(blk.start) || 0);
    const rawEnd = Number(blk.end) || vStart + 0.6;
    const vEnd = Math.max(
      vStart + 0.08,
      nextBlk ? Math.min(Number(nextBlk.start), rawEnd + 0.22) : Math.min(duration, rawEnd + 0.35)
    );

    tl.set(blkEl, { opacity: 1, visibility: "visible" }, vStart);
    tl.fromTo(
      box,
      { y: 18, opacity: 0, scale: 0.95 },
      { y: 0, opacity: 1, scale: 1, duration: 0.16, ease: "power2.out", immediateRender: false },
      vStart
    );
    words.forEach((w, wi) => {
      const wEl = document.getElementById(`cap-w-${bi}-${wi}`);
      const wStart = Math.max(vStart, Number(w.start) || vStart);
      tl.set(wEl, { opacity: wi === 0 ? 1 : 0.45, scale: 1 }, vStart);
      tl.to(wEl, { opacity: 1, scale: w.destacado ? 1.06 : 1, duration: 0.1, ease: "power2.out" }, wStart);
    });
    tl.set(blkEl, { opacity: 0, visibility: "hidden" }, vEnd);
  });

  tl.set({}, {}, duration);
  return tl;
}

async function init() {
  const rootEl = document.getElementById("root");
  const compId = rootEl.getAttribute("data-composition-id") || "reel-3d";
  const width = Number(rootEl.getAttribute("data-width")) || 1080;
  const height = Number(rootEl.getAttribute("data-height")) || 1920;

  const resp = await fetch("./config_reel_3d.json");
  const cfg = await resp.json();
  const vars = window.__hyperframes && window.__hyperframes.getVariables ? window.__hyperframes.getVariables() : {};
  const isCoverMode =
    Boolean(cfg.modo_portada) ||
    Boolean(vars.portada) ||
    new URLSearchParams(window.location.search).get("portada") === "1";
  if (isCoverMode) {
    document.body.classList.add("modo-portada");
  }
  const temaVisual = String(cfg.tema_visual || cfg.estilo || "").toLowerCase();
  if (temaVisual === "terminal_retro") {
    document.body.classList.add("tema-terminal-retro");
  }
  if (document.fonts && document.fonts.ready) {
    await document.fonts.ready;
  }
  const duration = Number(cfg.duracion) || Number(rootEl.getAttribute("data-duration")) || 20.0;
  const crossfade = Math.max(0.0, Math.min(1.0, Number(cfg.crossfade_seg ?? 0.4)));
  const escenasMeta = cfg.escenas || [];

  // Aplicar acentos visuales del estilo / tema
  const acento = (cfg.colores && cfg.colores.acento) || "#60a5fa";
  const hookAcento = (cfg.gancho && cfg.gancho.color_acento) || acento;
  document.documentElement.style.setProperty("--cap-accent", acento);
  document.documentElement.style.setProperty("--hook-accent", hookAcento);
  if (cfg.colores && cfg.colores.borde) {
    document.documentElement.style.setProperty("--cap-border", cfg.colores.borde);
  }

  const canvas = document.getElementById("space-canvas");
  const renderer = new THREE.WebGLRenderer({
    canvas,
    antialias: true,
    alpha: false,
    powerPreference: "high-performance",
    preserveDrawingBuffer: true,
  });
  renderer.setPixelRatio(1);
  renderer.setSize(width, height, false);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.12;
  renderer.autoClear = false;

  // Recolectar y cargar únicamente las texturas usadas por las escenas configuradas
  const texNames = new Set(cfg.texturas_usadas || []);
  const loader = new THREE.TextureLoader();
  const texMap = new Map();
  const maxAniso = Math.min(8, renderer.capabilities.getMaxAnisotropy());

  await Promise.all(
    Array.from(texNames).map(async (name) => {
      const tex = await loader.loadAsync(`./assets/${name}`);
      tex.colorSpace = THREE.SRGBColorSpace;
      tex.wrapS = THREE.RepeatWrapping;
      tex.wrapT = THREE.ClampToEdgeWrapping;
      tex.anisotropy = maxAniso;
      tex.needsUpdate = true;
      texMap.set(name, tex);
    })
  );

  function getTexture(name) {
    const tex = texMap.get(name);
    if (!tex) {
      throw new Error(`Textura 3D no cargada en config_reel_3d.json: ${name}`);
    }
    return tex;
  }

  const scenes = escenasMeta.map((esc) => {
    const factory = TEMPLATE_REGISTRY[esc.plantilla];
    if (!factory) {
      throw new Error(`Plantilla 3D desconocida: ${esc.plantilla}`);
    }
    return factory(esc.params || {}, getTexture, { width, height });
  });

  const rtOpts = {
    minFilter: THREE.LinearFilter,
    magFilter: THREE.LinearFilter,
    format: THREE.RGBAFormat,
    type: THREE.UnsignedByteType,
    colorSpace: THREE.SRGBColorSpace,
    depthBuffer: true,
  };
  const rtA = new THREE.WebGLRenderTarget(width, height, rtOpts);
  const rtB = new THREE.WebGLRenderTarget(width, height, rtOpts);

  const compScene = new THREE.Scene();
  const compCam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
  const compMat = new THREE.ShaderMaterial({
    vertexShader: RADIAL_GLOW_VERT,
    fragmentShader: CROSSFADE_FRAG,
    uniforms: {
      uTexA: { value: rtA.texture },
      uTexB: { value: rtB.texture },
      uMix: { value: 0 },
    },
    depthTest: false,
    depthWrite: false,
  });
  compScene.add(new THREE.Mesh(new THREE.PlaneGeometry(2, 2), compMat));

  function drawSceneToTarget(sceneObj, target) {
    renderer.setRenderTarget(target);
    renderer.clear(true, true, true);
    renderer.render(sceneObj.scene, sceneObj.camera);
    if (sceneObj.overlayScene) {
      renderer.clearDepth();
      renderer.render(sceneObj.overlayScene, sceneObj.overlayCamera);
    }
  }

  let lastRenderedTime = -1;

  function renderAt(rawTime) {
    const t = Math.max(0, Math.min(duration, Number(rawTime) || 0));
    if (Math.abs(t - lastRenderedTime) < 1e-6) return;
    lastRenderedTime = t;

    let activeIdx = escenasMeta.length - 1;
    for (let i = 0; i < escenasMeta.length; i++) {
      if (t < escenasMeta[i].end || i === escenasMeta.length - 1) {
        activeIdx = i;
        break;
      }
    }

    const currMeta = escenasMeta[activeIdx];
    const localT = Math.max(0, t - currMeta.start);
    const currDur = Math.max(0.5, currMeta.end - currMeta.start);

    if (activeIdx > 0 && crossfade > 0 && localT < crossfade) {
      const prevIdx = activeIdx - 1;
      const prevMeta = escenasMeta[prevIdx];
      const prevDur = Math.max(0.5, prevMeta.end - prevMeta.start);
      const prevLocalT = Math.max(0, t - prevMeta.start);

      scenes[prevIdx].update(prevLocalT, prevDur + crossfade);
      scenes[activeIdx].update(localT, currDur);

      drawSceneToTarget(scenes[prevIdx], rtA);
      drawSceneToTarget(scenes[activeIdx], rtB);

      const alpha = localT / crossfade;
      compMat.uniforms.uMix.value = alpha * alpha * (3.0 - 2.0 * alpha);

      renderer.setRenderTarget(null);
      renderer.clear(true, true, true);
      renderer.render(compScene, compCam);
    } else {
      scenes[activeIdx].update(localT, currDur);
      drawSceneToTarget(scenes[activeIdx], null);
    }
  }

  for (let i = 0; i < scenes.length; i++) {
    scenes[i].update(0.1, 4.0);
    await renderer.compileAsync(scenes[i].scene, scenes[i].camera);
  }
  await renderer.compileAsync(compScene, compCam);
  renderAt(0);
  const gl = renderer.getContext();
  const px = new Uint8Array(4);
  gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);

  window.addEventListener("hf-seek", (e) => {
    const t = e && e.detail ? e.detail.time : 0;
    renderAt(t);
  });

  const tl = buildTimeline(cfg, duration, isCoverMode, renderAt);
  tl.seek(0);
  window.__timelines = window.__timelines || {};
  window.__timelines[compId] = tl;
}

const compId = document.getElementById("root").getAttribute("data-composition-id") || "reel-3d";
window.__hf = window.__hf || {};
window.__hf.buildReady = window.__hf.buildReady || {};
window.__hf.buildReady[compId] = init();
