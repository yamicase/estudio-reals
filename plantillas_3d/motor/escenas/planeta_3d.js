import * as THREE from "../../lib/three.module.js";
import { buildPlanetRig, buildStarfield } from "../helpers.js";
import { NEBULA_BG_FRAG, RADIAL_GLOW_VERT } from "../shaders.js";

export function createScene(params, getTexture, { width, height }) {
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(38, width / height, 0.1, 200);
  const sunArr = Array.isArray(params.direccion_sol) ? params.direccion_sol : [0.84, 0.34, 0.42];
  const sunDir = new THREE.Vector3(sunArr[0], sunArr[1], sunArr[2]).normalize();

  const bgMat = new THREE.ShaderMaterial({
    vertexShader: RADIAL_GLOW_VERT,
    fragmentShader: NEBULA_BG_FRAG,
    uniforms: {
      uTime: { value: 0 },
      uTintA: { value: new THREE.Color(params.nebulosa_color_a || "#0b1329") },
      uTintB: { value: new THREE.Color(params.nebulosa_color_b || "#3d1e0c") },
      uBloomPos: { value: new THREE.Vector2(0.88, 0.82) },
      uBloomColor: { value: new THREE.Color(params.brillo_solar_color || "#ffb857") },
      uBloomStrength: { value: 0.24 },
    },
    depthWrite: false,
  });
  const bgPlane = new THREE.Mesh(new THREE.PlaneGeometry(58, 96), bgMat);
  bgPlane.position.set(0, 0, -42);
  scene.add(bgPlane);

  const seed = Number(params.semilla_estrellas || 20270101);
  const farStars = buildStarfield(seed, 2200, 24, 48, 0.82);
  const nearStars = buildStarfield(seed + 101, 700, 14, 24, 0.72);
  scene.add(farStars.points);
  scene.add(nearStars.points);

  const mainTex = getTexture(params.textura || "venus_atmosfera.jpg");
  const secTex = params.textura_secundaria ? getTexture(params.textura_secundaria) : null;

  const planet = buildPlanetRig({
    mainTex,
    secondaryTex: secTex,
    secondaryMix: Number(params.mezcla_secundaria ?? 0.22),
    tint: params.tinte || "#ffffff",
    haloColor: params.halo_color || "#ffd98a",
    haloNight: params.halo_noche || "#f28533",
    haloIntensity: Number(params.halo_intensidad ?? 2.25),
    extraClouds: params.nubes_extra !== false,
    withRings: Boolean(params.con_anillos),
    ringsColor: params.anillos_color || "#e9d5a1",
    sunDir,
  });
  // Posicionado limpio en el centro dejando espacio arriba para la frase grande del gancho y abajo para subtítulos
  planet.group.position.set(0, 0.24, 0);
  planet.group.rotation.z = THREE.MathUtils.degToRad(Number(params.inclinacion_z ?? 7.0));
  planet.group.rotation.x = THREE.MathUtils.degToRad(Number(params.inclinacion_x ?? 8.5));
  scene.add(planet.group);

  const rotSpeed = Number(params.velocidad_rotacion ?? -0.26);
  const hookPunch = params.impulso_inicial !== false;

  return {
    scene,
    camera,
    update(t, spanDur) {
      const p = Math.max(0, Math.min(1, t / Math.max(0.5, spanDur)));

      // Impulso cinematográfico en el primer segundo (0..0.95s): entrada rápida con desaceleración suave
      const hookT = Math.min(1.0, t / 0.95);
      const hookEase = 1.0 - Math.pow(1.0 - hookT, 3.0);
      const spinBurst = hookPunch ? Math.sign(rotSpeed || -1) * 0.42 * hookEase : 0.0;

      planet.planetMesh.rotation.y = 0.45 + spinBurst + t * rotSpeed;
      planet.planetMat.uniforms.uCloudShift.value = t * (rotSpeed * 0.06);
      if (planet.upperCloudsMesh && planet.upperCloudsMat) {
        planet.upperCloudsMesh.rotation.y = 1.25 + spinBurst * 1.2 + t * (rotSpeed * 1.35);
        planet.upperCloudsMat.uniforms.uShift.value = 0.35 + t * (rotSpeed * 0.09);
      }

      // Brillo atmosférico con leve destello al entrar en el primer segundo
      const hookGlowBoost = hookPunch ? 1.0 + 0.22 * Math.sin(hookT * Math.PI) : 1.0;
      planet.innerHaloMat.uniforms.uPulse.value = (0.94 + 0.08 * Math.sin(t * 1.6)) * hookGlowBoost;
      planet.outerHaloMat.uniforms.uPulse.value = (0.92 + 0.1 * Math.cos(t * 1.2 + 0.6)) * hookGlowBoost;

      farStars.material.uniforms.uTime.value = t;
      nearStars.material.uniforms.uTime.value = t;
      farStars.points.rotation.y = t * 0.020;
      nearStars.points.rotation.y = t * 0.042;
      bgMat.uniforms.uTime.value = t;

      const ease = 0.5 - 0.5 * Math.cos(p * Math.PI);
      const startZ = hookPunch ? 6.85 : 5.75;
      const midZ = 5.62;
      const camZ = hookPunch ? startZ + (midZ - startZ) * hookEase - ease * 0.36 : 5.75 - ease * 0.38;
      const camX = (hookPunch ? -0.46 + 0.22 * hookEase : -0.28) + ease * 0.54;
      const camY = 0.14 - ease * 0.05;
      camera.position.set(camX, camY, camZ);
      camera.lookAt(0.0, 0.10, 0.0);
    },
  };
}
