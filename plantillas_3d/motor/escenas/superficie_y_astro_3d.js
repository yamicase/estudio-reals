import * as THREE from "../../lib/three.module.js";
import { buildStarfield, createApolloFootprintTexture } from "../helpers.js";
import {
  ATMOSPHERE_HALO_FRAG,
  EARTH_SURFACE_FRAG,
  PLANET_VERT,
  RADIAL_GLOW_VERT,
  SKY_HORIZON_FRAG,
  SUN_CORONA_FRAG,
  SUN_SURFACE_FRAG,
  TERRAIN_FRAG,
  TERRAIN_VERT,
} from "../shaders.js";

export function createScene(params, getTexture, { width, height }) {
  const scene = new THREE.Scene();
  const skyTopColor = new THREE.Color(params.cielo_color || "#010206");
  scene.background = skyTopColor;
  const camera = new THREE.PerspectiveCamera(42, width / height, 0.1, 220);

  const horizonGlowStrength = Number(params.horizonte_brillo_fuerza ?? 0.0);
  const horizonGlowColor = new THREE.Color(params.horizonte_brillo_color || "#000000");

  // Fondo atmosférico opcional (p. ej. atardecer azul marciano sobre el horizonte rojo)
  if (horizonGlowStrength > 0.01) {
    const skyMat = new THREE.ShaderMaterial({
      vertexShader: RADIAL_GLOW_VERT,
      fragmentShader: SKY_HORIZON_FRAG,
      uniforms: {
        uSkyTop: { value: skyTopColor },
        uHorizonColor: { value: horizonGlowColor },
        uGlowStrength: { value: horizonGlowStrength },
        uSunScreenPos: { value: new THREE.Vector2(0.52, 0.72) },
      },
      depthWrite: false,
    });
    const skyBg = new THREE.Mesh(new THREE.PlaneGeometry(90, 140), skyMat);
    skyBg.position.set(0, 10, -68);
    scene.add(skyBg);
  }

  const stars = buildStarfield(Number(params.semilla_estrellas || 20270606), 2600, 28, 60, 0.85, true);
  stars.points.position.set(0, -1.0, 0);
  scene.add(stars.points);

  // Astro 3D en el cielo (Tierra rotando, otro planeta o Sol en atardecer marciano azul)
  const astroGroup = new THREE.Group();
  const astroY = Number(params.astro_pos_y ?? 1.45);
  astroGroup.position.set(0.18, astroY, -10.2);
  astroGroup.rotation.z = THREE.MathUtils.degToRad(22.0);
  scene.add(astroGroup);

  const astroRadius = Number(params.astro_radio ?? 1.12);
  const isSunAstro = Boolean(params.astro_es_sol);
  let astroMesh = null;
  let astroMat = null;
  let astroHaloMat = null;
  let sunCoronaPlane = null;
  let sunCoronaMat = null;

  if (isSunAstro) {
    astroMat = new THREE.ShaderMaterial({
      vertexShader: PLANET_VERT,
      fragmentShader: SUN_SURFACE_FRAG,
      uniforms: {
        uSunMap: { value: getTexture(params.astro_textura || "sol.jpg") },
        uTime: { value: 0 },
      },
    });
    astroMesh = new THREE.Mesh(new THREE.SphereGeometry(astroRadius, 64, 64), astroMat);
    astroGroup.add(astroMesh);

    sunCoronaMat = new THREE.ShaderMaterial({
      vertexShader: RADIAL_GLOW_VERT,
      fragmentShader: SUN_CORONA_FRAG,
      uniforms: {
        uTime: { value: 0 },
        uInnerColor: { value: new THREE.Color("#f0f9ff") },
        uOuterColor: { value: new THREE.Color(params.astro_halo_color || "#60a5fa") },
        uRayStrength: { value: 0.16 },
      },
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    sunCoronaPlane = new THREE.Mesh(new THREE.PlaneGeometry(astroRadius * 11.5, astroRadius * 11.5), sunCoronaMat);
    sunCoronaPlane.position.copy(astroGroup.position);
    scene.add(sunCoronaPlane);
  } else {
    const astroSunDir = new THREE.Vector3(-0.78, 0.34, 0.52).normalize();
    const dayTex = getTexture(params.astro_textura || "tierra_dia.jpg");
    const cloudTex = params.astro_nubes ? getTexture(params.astro_nubes) : dayTex;
    astroMat = new THREE.ShaderMaterial({
      vertexShader: PLANET_VERT,
      fragmentShader: EARTH_SURFACE_FRAG,
      uniforms: {
        uDayMap: { value: dayTex },
        uCloudMap: { value: cloudTex },
        uHasClouds: { value: params.astro_nubes ? 1.0 : 0.0 },
        uSunDir: { value: astroSunDir.clone() },
        uHaloColor: { value: new THREE.Color(params.astro_halo_color || "#60a5fa") },
        uCloudShift: { value: 0 },
      },
    });
    astroMesh = new THREE.Mesh(new THREE.SphereGeometry(astroRadius, 72, 72), astroMat);
    astroGroup.add(astroMesh);

    astroHaloMat = new THREE.ShaderMaterial({
      vertexShader: PLANET_VERT,
      fragmentShader: ATMOSPHERE_HALO_FRAG,
      uniforms: {
        uSunDir: { value: astroSunDir.clone() },
        uPulse: { value: 1.0 },
        uGlowColor: { value: new THREE.Color(params.astro_halo_color || "#60a5fa") },
        uNightColor: { value: new THREE.Color(params.astro_halo_noche || "#1d4ed8") },
        uPower: { value: 2.9 },
        uIntensity: { value: 2.35 },
      },
      side: THREE.BackSide,
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    astroGroup.add(new THREE.Mesh(new THREE.SphereGeometry(astroRadius * 1.17, 64, 64), astroHaloMat));
  }

  // Terreno planetario 3D fijo (con huella Apollo opcional)
  const groundTex = getTexture(params.suelo_textura || "luna.jpg");
  groundTex.wrapS = THREE.MirroredRepeatWrapping;
  groundTex.wrapT = THREE.MirroredRepeatWrapping;
  const hasFootprint = params.con_huella !== false;
  const footprintTex = createApolloFootprintTexture();

  const terrainSunDir = new THREE.Vector3(-0.84, 0.32, -0.42).normalize();
  const terrainMat = new THREE.ShaderMaterial({
    vertexShader: TERRAIN_VERT,
    fragmentShader: TERRAIN_FRAG,
    uniforms: {
      uGroundMap: { value: groundTex },
      uFootprintMap: { value: footprintTex },
      uGroundTint: { value: new THREE.Color(params.suelo_tinte || "#f2f5ff") },
      uFootCenter: { value: new THREE.Vector2(0.0, 0.78) },
      uFootSize: { value: new THREE.Vector2(2.15, 2.15) },
      uHasFootprint: { value: hasFootprint ? 1.0 : 0.0 },
      uSunDir: { value: terrainSunDir.clone() },
      uHorizonGlowColor: { value: horizonGlowColor },
      uHorizonGlowStrength: { value: horizonGlowStrength },
    },
  });
  const terrainMesh = new THREE.Mesh(new THREE.PlaneGeometry(18, 22, 160, 160), terrainMat);
  terrainMesh.rotation.x = -Math.PI / 2;
  terrainMesh.position.set(0, -1.18, -1.4);
  scene.add(terrainMesh);

  const astroRot = Number(params.astro_velocidad_rotacion ?? 0.28);
  const camForward = Number(params.camara_avance ?? 1.15);

  return {
    scene,
    camera,
    update(t, spanDur) {
      const p = Math.max(0, Math.min(1, t / Math.max(0.5, spanDur)));
      const ease = 0.5 - 0.5 * Math.cos(p * Math.PI);

      if (isSunAstro) {
        astroMesh.rotation.y = t * 0.14;
        astroMat.uniforms.uTime.value = t;
        sunCoronaMat.uniforms.uTime.value = t;
        // El Sol desciende muy suavemente hacia el horizonte en atardeceres
        const yNow = astroY - ease * 0.35;
        astroGroup.position.y = yNow;
        sunCoronaPlane.position.y = yNow;
      } else {
        astroMesh.rotation.y = -1.75 + t * astroRot;
        astroMat.uniforms.uCloudShift.value = t * (astroRot * 0.09);
        astroHaloMat.uniforms.uPulse.value = 0.96 + 0.06 * Math.sin(t * 1.4);
      }

      stars.material.uniforms.uTime.value = t;

      const camX = -0.20 + ease * 0.30;
      const camY = 1.62 - ease * 0.30;
      const camZ = 4.35 - ease * camForward;
      camera.position.set(camX, camY, camZ);
      camera.lookAt(0.02, -0.22 - ease * 0.14, -2.05);
      camera.updateMatrixWorld();

      if (sunCoronaPlane) {
        sunCoronaPlane.quaternion.copy(camera.quaternion);
      }
    },
  };
}
