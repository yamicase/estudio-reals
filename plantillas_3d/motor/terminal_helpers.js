import * as THREE from "../lib/three.module.js";
import { CRT_TERMINAL_FRAG, RADIAL_GLOW_VERT } from "./shaders.js";

export const MONO_FONT = '"JetBrains Mono", "Consolas", "Courier New", monospace';

export function clamp01(x) {
  return Math.max(0, Math.min(1, x));
}

export function easeOutCubic(x) {
  const t = clamp01(x);
  return 1 - Math.pow(1 - t, 3);
}

export function easeInOutCubic(x) {
  const t = clamp01(x);
  return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
}

export function easeOutBack(x) {
  const t = clamp01(x);
  const c1 = 1.70158;
  const c3 = c1 + 1;
  return 1 + c3 * Math.pow(t - 1, 3) + c1 * Math.pow(t - 1, 2);
}

export function hexToRgba(hex, alpha) {
  const clean = String(hex || "#22c55e").replace("#", "").trim();
  const full = clean.length === 3 ? clean.split("").map((c) => c + c).join("") : clean;
  const num = parseInt(full, 16);
  const r = (num >> 16) & 255;
  const g = (num >> 8) & 255;
  const b = num & 255;
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

/**
 * Envuelve un renderer 2D Canvas de 1080x1920 en una escena Three.js con shader CRT hardware.
 * Compatible 100% con el pipeline de crossfade FBO de reel_engine.js.
 */
export function createTerminalCanvasScene({ width = 1080, height = 1920, scanlineStrength = 0.085, bloomStrength = 0.42 }, drawFn) {
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext("2d");

  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.minFilter = THREE.LinearFilter;
  texture.magFilter = THREE.LinearFilter;
  texture.generateMipmaps = false;

  const scene = new THREE.Scene();
  const camera = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
  const mat = new THREE.ShaderMaterial({
    vertexShader: RADIAL_GLOW_VERT,
    fragmentShader: CRT_TERMINAL_FRAG,
    uniforms: {
      uCanvasMap: { value: texture },
      uTime: { value: 0 },
      uResolution: { value: new THREE.Vector2(width, height) },
      uScanlineStrength: { value: scanlineStrength },
      uBloomStrength: { value: bloomStrength },
    },
    depthTest: false,
    depthWrite: false,
  });
  scene.add(new THREE.Mesh(new THREE.PlaneGeometry(2, 2), mat));

  return {
    scene,
    camera,
    update(localT, dur) {
      drawFn(ctx, width, height, localT, Math.max(0.5, dur));
      texture.needsUpdate = true;
      mat.uniforms.uTime.value = localT;
    },
  };
}

/**
 * Fondo CRT verde sobre negro con rejilla técnica sutil, marcos de esquina y barra superior de telemetría.
 */
export function drawTerminalBackdrop(ctx, width, height, localT, { bg = "#030805", phosphor = "#22c55e", bright = "#86efac", statusLeft = "SYS://COBOL-59", statusRight = "CRT-GREEN // 60HZ", gridStep = 64, gridAlpha = 0.07 } = {}) {
  // Base CRT oscura con gradiente radial sutil de fósforo central
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, width, height);

  const centerGlow = ctx.createRadialGradient(width * 0.5, height * 0.44, 40, width * 0.5, height * 0.44, 860);
  centerGlow.addColorStop(0, hexToRgba(phosphor, 0.12));
  centerGlow.addColorStop(0.55, hexToRgba(phosphor, 0.035));
  centerGlow.addColorStop(1, "rgba(0, 0, 0, 0)");
  ctx.fillStyle = centerGlow;
  ctx.fillRect(0, 0, width, height);

  // Rejilla ortogonal limpia
  ctx.save();
  ctx.strokeStyle = hexToRgba(phosphor, gridAlpha);
  ctx.lineWidth = 1;
  ctx.beginPath();
  for (let x = 36; x < width; x += gridStep) {
    ctx.moveTo(x, 0);
    ctx.lineTo(x, height);
  }
  for (let y = 36; y < height; y += gridStep) {
    ctx.moveTo(0, y);
    ctx.lineTo(width, y);
  }
  ctx.stroke();

  // Esquineros retro de terminal
  const m = 44;
  const arm = 32;
  ctx.strokeStyle = hexToRgba(bright, 0.42);
  ctx.lineWidth = 3;
  ctx.beginPath();
  // TL
  ctx.moveTo(m, m + arm);
  ctx.lineTo(m, m);
  ctx.lineTo(m + arm, m);
  // TR
  ctx.moveTo(width - m - arm, m);
  ctx.lineTo(width - m, m);
  ctx.lineTo(width - m, m + arm);
  // BL
  ctx.moveTo(m, height - m - arm);
  ctx.lineTo(m, height - m);
  ctx.lineTo(m + arm, height - m);
  // BR
  ctx.moveTo(width - m - arm, height - m);
  ctx.lineTo(width - m, height - m);
  ctx.lineTo(width - m, height - m - arm);
  ctx.stroke();

  // Barra superior de estado del terminal
  const topY = 96;
  ctx.strokeStyle = hexToRgba(phosphor, 0.34);
  ctx.lineWidth = 1.5;
  ctx.beginPath();
  ctx.moveTo(64, topY + 22);
  ctx.lineTo(width - 64, topY + 22);
  ctx.stroke();

  const blinkOn = Math.floor(localT * 2.5) % 2 === 0;
  ctx.fillStyle = blinkOn ? bright : hexToRgba(phosphor, 0.45);
  ctx.beginPath();
  ctx.arc(76, topY - 4, 7, 0, Math.PI * 2);
  ctx.fill();

  ctx.font = `700 22px ${MONO_FONT}`;
  ctx.textBaseline = "middle";
  ctx.textAlign = "left";
  ctx.fillStyle = hexToRgba(bright, 0.85);
  ctx.fillText(statusLeft, 98, topY - 3);

  ctx.textAlign = "right";
  ctx.fillStyle = hexToRgba(phosphor, 0.72);
  ctx.fillText(statusRight, width - 68, topY - 3);
  ctx.restore();
}

export function drawGlowText(ctx, text, x, y, { font, color = "#86efac", glowColor = "#22c55e", align = "center", baseline = "middle", glowWidth = 14, glowAlpha = 0.28, outlineOnly = false } = {}) {
  ctx.save();
  ctx.font = font;
  ctx.textAlign = align;
  ctx.textBaseline = baseline;

  // Halo suave en 2 pasadas sin shadowBlur costoso
  ctx.lineJoin = "round";
  ctx.strokeStyle = hexToRgba(glowColor, glowAlpha * 0.55);
  ctx.lineWidth = glowWidth;
  ctx.strokeText(text, x, y);

  ctx.strokeStyle = hexToRgba(glowColor, glowAlpha);
  ctx.lineWidth = Math.max(3, glowWidth * 0.42);
  ctx.strokeText(text, x, y);

  if (outlineOnly) {
    ctx.strokeStyle = color;
    ctx.lineWidth = 3.5;
    ctx.strokeText(text, x, y);
  } else {
    ctx.fillStyle = color;
    ctx.fillText(text, x, y);
  }
  ctx.restore();
}

export function drawGlowStroke(ctx, drawPathFn, { color = "#4ade80", glowColor = "#22c55e", lineWidth = 3.5, glowWidth = 11, glowAlpha = 0.26 } = {}) {
  ctx.save();
  ctx.lineCap = "round";
  ctx.lineJoin = "round";

  ctx.beginPath();
  drawPathFn();
  ctx.strokeStyle = hexToRgba(glowColor, glowAlpha);
  ctx.lineWidth = glowWidth;
  ctx.stroke();

  ctx.beginPath();
  drawPathFn();
  ctx.strokeStyle = color;
  ctx.lineWidth = lineWidth;
  ctx.stroke();
  ctx.restore();
}

export function drawRoundedRectPath(ctx, x, y, w, h, r) {
  const rr = Math.min(r, w * 0.5, h * 0.5);
  ctx.moveTo(x + rr, y);
  ctx.lineTo(x + w - rr, y);
  ctx.quadraticCurveTo(x + w, y, x + w, y + rr);
  ctx.lineTo(x + w, y + h - rr);
  ctx.quadraticCurveTo(x + w, y + h, x + w - rr, y + h);
  ctx.lineTo(x + rr, y + h);
  ctx.quadraticCurveTo(x, y + h, x, y + h - rr);
  ctx.lineTo(x, y + rr);
  ctx.quadraticCurveTo(x, y, x + rr, y);
  ctx.closePath();
}

export function drawTerminalWindow(ctx, x, y, w, h, title, { phosphor = "#22c55e", bright = "#86efac", headerH = 54, bgAlpha = 0.88 } = {}) {
  ctx.save();
  ctx.beginPath();
  drawRoundedRectPath(ctx, x, y, w, h, 14);
  ctx.fillStyle = `rgba(2, 10, 5, ${bgAlpha})`;
  ctx.fill();

  drawGlowStroke(ctx, () => drawRoundedRectPath(ctx, x, y, w, h, 14), {
    color: hexToRgba(bright, 0.82),
    glowColor: phosphor,
    lineWidth: 2.8,
    glowWidth: 10,
    glowAlpha: 0.24,
  });

  // Cabecera
  ctx.fillStyle = hexToRgba(phosphor, 0.14);
  ctx.fillRect(x + 2, y + 2, w - 4, headerH);
  ctx.strokeStyle = hexToRgba(phosphor, 0.55);
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(x, y + headerH);
  ctx.lineTo(x + w, y + headerH);
  ctx.stroke();

  // 3 indicadores retro
  for (let i = 0; i < 3; i++) {
    ctx.fillStyle = i === 0 ? bright : hexToRgba(phosphor, 0.45);
    ctx.beginPath();
    ctx.arc(x + 28 + i * 24, y + headerH * 0.5, 6.5, 0, Math.PI * 2);
    ctx.fill();
  }

  ctx.font = `700 22px ${MONO_FONT}`;
  ctx.fillStyle = bright;
  ctx.textAlign = "left";
  ctx.textBaseline = "middle";
  ctx.fillText(title, x + 108, y + headerH * 0.5 + 1);
  ctx.restore();
}
