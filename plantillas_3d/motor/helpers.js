import * as THREE from "../lib/three.module.js";
import {
  ATMOSPHERE_HALO_FRAG,
  PLANET_RING_FRAG,
  PLANET_SURFACE_FRAG,
  PLANET_VERT,
  RADIAL_GLOW_VERT,
  STARFIELD_FRAG,
  STARFIELD_VERT,
  UPPER_CLOUDS_FRAG,
} from "./shaders.js";

export function mulberry32(seed) {
  let a = seed >>> 0;
  return function () {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function buildStarfield(seed, count, minR, maxR, sizeScale, upperHemisphereOnly = false) {
  const rand = mulberry32(seed);
  const positions = new Float32Array(count * 3);
  const sizes = new Float32Array(count);
  const phases = new Float32Array(count);
  const speeds = new Float32Array(count);
  const colors = new Float32Array(count * 3);

  const palette = [
    new THREE.Color("#ffffff"),
    new THREE.Color("#dbeafe"),
    new THREE.Color("#fef3c7"),
    new THREE.Color("#bfdbfe"),
    new THREE.Color("#fde68a"),
  ];

  for (let i = 0; i < count; i++) {
    const u = rand();
    const v = upperHemisphereOnly ? 0.5 + rand() * 0.5 : rand();
    const theta = u * Math.PI * 2;
    const phi = Math.acos(2 * v - 1);
    const r = minR + rand() * (maxR - minR);

    positions[i * 3] = r * Math.sin(phi) * Math.cos(theta);
    positions[i * 3 + 1] = r * Math.cos(phi);
    positions[i * 3 + 2] = r * Math.sin(phi) * Math.sin(theta);

    const mag = Math.pow(rand(), 2.5);
    sizes[i] = (1.8 + mag * 5.6) * sizeScale;
    phases[i] = rand() * Math.PI * 2;
    speeds[i] = 1.8 + rand() * 4.2;

    const c = palette[Math.floor(rand() * palette.length)];
    const bright = 0.65 + 0.35 * rand();
    colors[i * 3] = c.r * bright;
    colors[i * 3 + 1] = c.g * bright;
    colors[i * 3 + 2] = c.b * bright;
  }

  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.BufferAttribute(positions, 3));
  geo.setAttribute("aSize", new THREE.BufferAttribute(sizes, 1));
  geo.setAttribute("aPhase", new THREE.BufferAttribute(phases, 1));
  geo.setAttribute("aSpeed", new THREE.BufferAttribute(speeds, 1));
  geo.setAttribute("aColor", new THREE.BufferAttribute(colors, 3));

  const mat = new THREE.ShaderMaterial({
    vertexShader: STARFIELD_VERT,
    fragmentShader: STARFIELD_FRAG,
    uniforms: { uTime: { value: 0 } },
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  });

  return { points: new THREE.Points(geo, mat), material: mat };
}

export function buildPlanetRig({
  mainTex,
  secondaryTex,
  secondaryMix = 0.22,
  tint = "#ffffff",
  haloColor = "#ffd98a",
  haloNight = "#f28533",
  haloIntensity = 2.25,
  extraClouds = true,
  withRings = false,
  ringsColor = "#e9d5a1",
  sunDir = new THREE.Vector3(0.84, 0.34, 0.42).normalize(),
}) {
  const group = new THREE.Group();
  const sec = secondaryTex || mainTex;

  const planetMat = new THREE.ShaderMaterial({
    vertexShader: PLANET_VERT,
    fragmentShader: PLANET_SURFACE_FRAG,
    uniforms: {
      uMainMap: { value: mainTex },
      uSecondaryMap: { value: sec },
      uSecondaryMix: { value: secondaryTex ? secondaryMix : 0.0 },
      uTint: { value: new THREE.Color(tint) },
      uRimColor: { value: new THREE.Color(haloColor) },
      uSunDir: { value: sunDir.clone() },
      uCloudShift: { value: 0 },
    },
  });
  const planetMesh = new THREE.Mesh(new THREE.SphereGeometry(1.06, 96, 96), planetMat);
  group.add(planetMesh);

  let upperCloudsMesh = null;
  let upperCloudsMat = null;
  if (extraClouds) {
    upperCloudsMat = new THREE.ShaderMaterial({
      vertexShader: PLANET_VERT,
      fragmentShader: UPPER_CLOUDS_FRAG,
      uniforms: {
        uAtmoMap: { value: mainTex },
        uSunDir: { value: sunDir.clone() },
        uCloudColor: { value: new THREE.Color(haloColor) },
        uShift: { value: 0.35 },
      },
      transparent: true,
      depthWrite: false,
    });
    upperCloudsMesh = new THREE.Mesh(new THREE.SphereGeometry(1.076, 96, 96), upperCloudsMat);
    group.add(upperCloudsMesh);
  }

  if (withRings) {
    const ringMat = new THREE.ShaderMaterial({
      vertexShader: RADIAL_GLOW_VERT,
      fragmentShader: PLANET_RING_FRAG,
      uniforms: {
        uRingColor: { value: new THREE.Color(ringsColor) },
        uSunDir: { value: sunDir.clone() },
      },
      transparent: true,
      depthWrite: false,
      side: THREE.DoubleSide,
    });
    const ringMesh = new THREE.Mesh(new THREE.PlaneGeometry(4.4, 4.4), ringMat);
    ringMesh.rotation.x = Math.PI * 0.44;
    group.add(ringMesh);
  }

  const innerHaloMat = new THREE.ShaderMaterial({
    vertexShader: PLANET_VERT,
    fragmentShader: ATMOSPHERE_HALO_FRAG,
    uniforms: {
      uSunDir: { value: sunDir.clone() },
      uPulse: { value: 1.0 },
      uGlowColor: { value: new THREE.Color(haloColor) },
      uNightColor: { value: new THREE.Color(haloNight) },
      uPower: { value: 2.6 },
      uIntensity: { value: haloIntensity },
    },
    side: THREE.BackSide,
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  });
  group.add(new THREE.Mesh(new THREE.SphereGeometry(1.22, 96, 96), innerHaloMat));

  const outerHaloMat = new THREE.ShaderMaterial({
    vertexShader: PLANET_VERT,
    fragmentShader: ATMOSPHERE_HALO_FRAG,
    uniforms: {
      uSunDir: { value: sunDir.clone() },
      uPulse: { value: 1.0 },
      uGlowColor: { value: new THREE.Color(haloNight) },
      uNightColor: { value: new THREE.Color(haloNight).multiplyScalar(0.55) },
      uPower: { value: 4.2 },
      uIntensity: { value: haloIntensity * 0.72 },
    },
    side: THREE.BackSide,
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  });
  group.add(new THREE.Mesh(new THREE.SphereGeometry(1.42, 96, 96), outerHaloMat));

  function setSunDir(dir) {
    planetMat.uniforms.uSunDir.value.copy(dir);
    if (upperCloudsMat) upperCloudsMat.uniforms.uSunDir.value.copy(dir);
    innerHaloMat.uniforms.uSunDir.value.copy(dir);
    outerHaloMat.uniforms.uSunDir.value.copy(dir);
  }

  return { group, planetMesh, upperCloudsMesh, planetMat, upperCloudsMat, innerHaloMat, outerHaloMat, setSunDir };
}

export function createApolloFootprintTexture() {
  const size = 512;
  const c = document.createElement("canvas");
  c.width = size;
  c.height = size;
  const ctx = c.getContext("2d");

  ctx.fillStyle = "rgb(128,128,128)";
  ctx.fillRect(0, 0, size, size);

  ctx.save();
  ctx.translate(size * 0.5, size * 0.5);
  ctx.rotate(-0.22);

  function bootPath(scaleX, scaleY) {
    ctx.beginPath();
    ctx.moveTo(0, -172 * scaleY);
    ctx.bezierCurveTo(86 * scaleX, -172 * scaleY, 102 * scaleX, -88 * scaleY, 88 * scaleX, -10 * scaleY);
    ctx.bezierCurveTo(76 * scaleX, 50 * scaleY, 84 * scaleX, 118 * scaleY, 68 * scaleX, 152 * scaleY);
    ctx.bezierCurveTo(46 * scaleX, 184 * scaleY, -46 * scaleX, 184 * scaleY, -68 * scaleX, 152 * scaleY);
    ctx.bezierCurveTo(-84 * scaleX, 118 * scaleY, -76 * scaleX, 50 * scaleY, -88 * scaleX, -10 * scaleY);
    ctx.bezierCurveTo(-102 * scaleX, -88 * scaleY, -86 * scaleX, -172 * scaleY, 0, -172 * scaleY);
    ctx.closePath();
  }

  ctx.save();
  ctx.filter = "blur(10px)";
  bootPath(1.16, 1.09);
  ctx.fillStyle = "rgb(206,206,206)";
  ctx.fill();
  ctx.restore();

  ctx.save();
  ctx.filter = "blur(5px)";
  bootPath(0.98, 0.98);
  ctx.fillStyle = "rgb(66,66,66)";
  ctx.fill();
  ctx.restore();

  ctx.save();
  bootPath(0.93, 0.94);
  ctx.clip();
  ctx.fillStyle = "rgb(78,78,78)";
  ctx.fillRect(-140, -200, 280, 400);

  const ribs = [-140, -108, -76, -44, -12, 24, 58, 92, 126, 156];
  ribs.forEach((y) => {
    const grad = ctx.createLinearGradient(0, y - 14, 0, y + 14);
    grad.addColorStop(0.0, "rgb(112,112,112)");
    grad.addColorStop(0.32, "rgb(22,22,22)");
    grad.addColorStop(0.68, "rgb(22,22,22)");
    grad.addColorStop(1.0, "rgb(118,118,118)");
    ctx.fillStyle = grad;
    ctx.fillRect(-120, y - 14, 240, 28);
  });

  ctx.fillStyle = "rgba(132,132,132,0.55)";
  ctx.fillRect(-110, 34, 220, 14);
  ctx.restore();

  const img = ctx.getImageData(0, 0, size, size);
  const rand = mulberry32(20270707);
  for (let i = 0; i < img.data.length; i += 4) {
    const n = Math.round((rand() - 0.5) * 14);
    const v = Math.max(0, Math.min(255, img.data[i] + n));
    img.data[i] = v;
    img.data[i + 1] = v;
    img.data[i + 2] = v;
  }
  ctx.putImageData(img, 0, 0);
  ctx.restore();

  const tex = new THREE.CanvasTexture(c);
  tex.wrapS = THREE.ClampToEdgeWrapping;
  tex.wrapT = THREE.ClampToEdgeWrapping;
  tex.needsUpdate = true;
  return tex;
}

export function createStargazerSilhouetteTexture(width, height, ridgeStroke = "rgba(147, 197, 253, 0.20)", showPerson = true) {
  const c = document.createElement("canvas");
  c.width = width;
  c.height = height;
  const ctx = c.getContext("2d");
  ctx.clearRect(0, 0, width, height);

  function drawMountainLayer(baseY, amp1, amp2, seedPhase, fillStyle, strokeStyle) {
    ctx.beginPath();
    ctx.moveTo(0, height);
    const steps = 180;
    const pts = [];
    for (let i = 0; i <= steps; i++) {
      const x = (i / steps) * width;
      const nx = x / width;
      const ridge =
        Math.sin(nx * 5.2 + seedPhase) * amp1 +
        Math.sin(nx * 13.7 + seedPhase * 1.7) * (amp1 * 0.34) +
        Math.sin(nx * 31.3 + seedPhase * 2.3) * amp2 +
        Math.cos(nx * 67.0 + seedPhase) * (amp2 * 0.42);
      const peakLift = seedPhase > 2.0 ? -Math.exp(-Math.pow((nx - 0.5) * 3.8, 2)) * 95 : 0;
      const y = baseY + ridge + peakLift;
      pts.push([x, y]);
      ctx.lineTo(x, y);
    }
    ctx.lineTo(width, height);
    ctx.closePath();
    ctx.fillStyle = fillStyle;
    ctx.fill();

    if (strokeStyle) {
      ctx.beginPath();
      pts.forEach(([x, y], idx) => (idx === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y)));
      ctx.strokeStyle = strokeStyle;
      ctx.lineWidth = 2.5;
      ctx.stroke();
    }
  }

  drawMountainLayer(1355, 58, 12, 0.7, "rgba(8, 14, 32, 0.72)", null);
  drawMountainLayer(1425, 48, 10, 1.8, "rgba(5, 9, 22, 0.90)", null);
  drawMountainLayer(1470, 34, 8, 3.1, "#02040a", ridgeStroke);

  if (showPerson) {
    ctx.save();
    ctx.translate(width * 0.5, 1384);
    ctx.fillStyle = "#020308";

    ctx.beginPath();
    ctx.moveTo(-16, 12);
    ctx.quadraticCurveTo(-15, -24, -12, -58);
    ctx.quadraticCurveTo(-22, -74, -22, -108);
    ctx.quadraticCurveTo(-22, -126, -8, -133);
    ctx.quadraticCurveTo(-12, -148, -4, -158);
    ctx.quadraticCurveTo(6, -165, 16, -156);
    ctx.quadraticCurveTo(21, -146, 12, -134);
    ctx.quadraticCurveTo(24, -126, 23, -106);
    ctx.quadraticCurveTo(24, -84, 18, -64);
    ctx.quadraticCurveTo(17, -26, 20, 12);
    ctx.lineTo(7, 12);
    ctx.quadraticCurveTo(5, -22, 2, -48);
    ctx.quadraticCurveTo(-2, -48, -5, 12);
    ctx.closePath();
    ctx.fill();

    ctx.strokeStyle = ridgeStroke;
    ctx.lineWidth = 1.6;
    ctx.beginPath();
    ctx.moveTo(-21, -110);
    ctx.quadraticCurveTo(-21, -126, -8, -133);
    ctx.quadraticCurveTo(-12, -148, -4, -158);
    ctx.quadraticCurveTo(6, -165, 16, -156);
    ctx.stroke();
    ctx.restore();
  }

  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.needsUpdate = true;
  return tex;
}
