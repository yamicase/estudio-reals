import * as THREE from "../../lib/three.module.js";
import { buildStarfield, mulberry32 } from "../helpers.js";
import {
  COSMIC_CORE_FRAG,
  NEBULA_BG_FRAG,
  PLANET_VERT,
  PULSAR_BEAM_FRAG,
  PULSAR_BEAM_VERT,
  PULSE_WAVE_FRAG,
  RADIAL_GLOW_VERT,
  SUN_CORONA_FRAG,
} from "../shaders.js";

export function createScene(params, _getTexture, { width, height }) {
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(40, width / height, 0.1, 200);

  const bgMat = new THREE.ShaderMaterial({
    vertexShader: RADIAL_GLOW_VERT,
    fragmentShader: NEBULA_BG_FRAG,
    uniforms: {
      uTime: { value: 0 },
      uTintA: { value: new THREE.Color(params.nebulosa_color_a || "#0a2447") },
      uTintB: { value: new THREE.Color(params.nebulosa_color_b || "#2e1a42") },
      uBloomPos: { value: new THREE.Vector2(0.5, 0.62) },
      uBloomColor: { value: new THREE.Color(params.color_corona_externa || "#0ea5e9") },
      uBloomStrength: { value: 0.34 },
    },
    depthWrite: false,
  });
  const bgPlane = new THREE.Mesh(new THREE.PlaneGeometry(70, 110), bgMat);
  bgPlane.position.set(0, 0, -48);
  scene.add(bgPlane);

  const seed = Number(params.semilla_estrellas || 20270404);
  const stars = buildStarfield(seed, 2400, 24, 52, 0.8);
  scene.add(stars.points);

  const root = new THREE.Group();
  root.position.set(0, 0.62, 0);
  root.rotation.z = THREE.MathUtils.degToRad(14.0);
  root.rotation.x = THREE.MathUtils.degToRad(18.0);
  scene.add(root);

  const spinGroup = new THREE.Group();
  root.add(spinGroup);

  const axisGroup = new THREE.Group();
  axisGroup.rotation.z = THREE.MathUtils.degToRad(Number(params.inclinacion_magnetica ?? 30.0));
  spinGroup.add(axisGroup);

  const coreRadius = Number(params.radio_nucleo ?? 0.36);
  const coreMat = new THREE.ShaderMaterial({
    vertexShader: PLANET_VERT,
    fragmentShader: COSMIC_CORE_FRAG,
    uniforms: {
      uTime: { value: 0 },
      uDeepColor: { value: new THREE.Color(params.color_nucleo_oscuro || "#146be0") },
      uBrightColor: { value: new THREE.Color(params.color_nucleo_brillante || "#8cebff") },
    },
  });
  axisGroup.add(new THREE.Mesh(new THREE.SphereGeometry(coreRadius, 64, 64), coreMat));

  const glowMat = new THREE.ShaderMaterial({
    vertexShader: RADIAL_GLOW_VERT,
    fragmentShader: SUN_CORONA_FRAG,
    uniforms: {
      uTime: { value: 0 },
      uInnerColor: { value: new THREE.Color(params.color_corona_interna || "#e0f7ff") },
      uOuterColor: { value: new THREE.Color(params.color_corona_externa || "#0ea5e9") },
      uRayStrength: { value: 0.24 },
    },
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  });
  const glowBillboard = new THREE.Mesh(new THREE.PlaneGeometry(coreRadius * 7.8, coreRadius * 7.8), glowMat);
  glowBillboard.position.copy(root.position);
  scene.add(glowBillboard);

  const beamMats = [];
  if (params.mostrar_haces !== false) {
    const beamColor = new THREE.Color(params.color_haces || "#38bdf8");
    const beamLen = 5.4;
    const northGeo = new THREE.CylinderGeometry(0.76, 0.08, beamLen, 40, 1, true);
    northGeo.translate(0, beamLen * 0.5 + coreRadius * 0.45, 0);
    const northMat = new THREE.ShaderMaterial({
      vertexShader: PULSAR_BEAM_VERT,
      fragmentShader: PULSAR_BEAM_FRAG,
      uniforms: { uTime: { value: 0 }, uDirection: { value: 1.0 }, uBeamColor: { value: beamColor.clone() } },
      transparent: true,
      depthWrite: false,
      side: THREE.DoubleSide,
      blending: THREE.AdditiveBlending,
    });
    axisGroup.add(new THREE.Mesh(northGeo, northMat));
    beamMats.push(northMat);

    const southGeo = new THREE.CylinderGeometry(0.08, 0.76, beamLen, 40, 1, true);
    southGeo.translate(0, -(beamLen * 0.5 + coreRadius * 0.45), 0);
    const southMat = new THREE.ShaderMaterial({
      vertexShader: PULSAR_BEAM_VERT,
      fragmentShader: PULSAR_BEAM_FRAG,
      uniforms: { uTime: { value: 0 }, uDirection: { value: -1.0 }, uBeamColor: { value: beamColor.clone() } },
      transparent: true,
      depthWrite: false,
      side: THREE.DoubleSide,
      blending: THREE.AdditiveBlending,
    });
    axisGroup.add(new THREE.Mesh(southGeo, southMat));
    beamMats.push(southMat);
  }

  // Disco ecuatorial de partículas / polvo arremolinado
  const ringPts = buildStarfield(seed + 101, 950, 0.85, 2.25, 0.68);
  const posAttr = ringPts.points.geometry.getAttribute("position");
  const colAttr = ringPts.points.geometry.getAttribute("aColor");
  const rand = mulberry32(seed + 102);
  const cWaveA = new THREE.Color(params.color_ondas_a || "#38bdf8");
  const cWaveB = new THREE.Color(params.color_ondas_b || "#a5f3fc");
  for (let i = 0; i < posAttr.count; i++) {
    const r = 0.74 + Math.pow(rand(), 1.32) * 1.58;
    const ang = rand() * Math.PI * 2;
    const y = (rand() - 0.5) * 0.22 * (r / 1.4);
    posAttr.setXYZ(i, Math.cos(ang) * r, y, Math.sin(ang) * r);
    const c = i % 2 === 0 ? cWaveA : cWaveB;
    colAttr.setXYZ(i, c.r, c.g, c.b);
  }
  posAttr.needsUpdate = true;
  colAttr.needsUpdate = true;
  root.add(ringPts.points);

  const numWaves = Math.max(2, Math.min(6, Number(params.num_ondas ?? 4)));
  const wavePlanes = [];
  for (let i = 0; i < numWaves; i++) {
    const wMat = new THREE.ShaderMaterial({
      vertexShader: RADIAL_GLOW_VERT,
      fragmentShader: PULSE_WAVE_FRAG,
      uniforms: {
        uProgress: { value: i / numWaves },
        uColor: { value: i % 2 === 0 ? cWaveA.clone() : cWaveB.clone() },
      },
      transparent: true,
      depthWrite: false,
      side: THREE.DoubleSide,
      blending: THREE.AdditiveBlending,
    });
    const mesh = new THREE.Mesh(new THREE.PlaneGeometry(5.8, 5.8), wMat);
    mesh.position.copy(root.position);
    scene.add(mesh);
    wavePlanes.push({ mesh, mat: wMat, phase: i / numWaves });
  }

  const spinSpeed = Number(params.velocidad_giro ?? 2.55);

  return {
    scene,
    camera,
    update(t, spanDur) {
      const p = Math.max(0, Math.min(1, t / Math.max(0.5, spanDur)));
      spinGroup.rotation.y = t * spinSpeed;
      ringPts.points.rotation.y = -t * 0.88;
      ringPts.material.uniforms.uTime.value = t;

      coreMat.uniforms.uTime.value = t;
      glowMat.uniforms.uTime.value = t;
      beamMats.forEach((m) => {
        m.uniforms.uTime.value = t;
      });

      const ease = 0.5 - 0.5 * Math.cos(p * Math.PI);
      camera.position.set(Math.sin(p * Math.PI * 0.7) * 0.65, 0.55 - ease * 0.12, 6.2 - ease * 0.55);
      camera.lookAt(0, 0.18, 0);
      camera.updateMatrixWorld();

      glowBillboard.quaternion.copy(camera.quaternion);
      wavePlanes.forEach((w) => {
        w.mat.uniforms.uProgress.value = (t * 0.55 + w.phase) % 1.0;
        w.mesh.quaternion.copy(camera.quaternion);
      });

      stars.material.uniforms.uTime.value = t;
      stars.points.rotation.y = t * 0.015;
      bgMat.uniforms.uTime.value = t;
    },
  };
}
