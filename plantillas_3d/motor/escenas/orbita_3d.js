import * as THREE from "../../lib/three.module.js";
import { buildPlanetRig, buildStarfield } from "../helpers.js";
import { NEBULA_BG_FRAG, PLANET_VERT, RADIAL_GLOW_VERT, SUN_CORONA_FRAG, SUN_SURFACE_FRAG } from "../shaders.js";

export function createScene(params, getTexture, { width, height }) {
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(40, width / height, 0.1, 220);

  const bgMat = new THREE.ShaderMaterial({
    vertexShader: RADIAL_GLOW_VERT,
    fragmentShader: NEBULA_BG_FRAG,
    uniforms: {
      uTime: { value: 0 },
      uTintA: { value: new THREE.Color("#0a0f24") },
      uTintB: { value: new THREE.Color("#47240a") },
      uBloomPos: { value: new THREE.Vector2(0.54, 0.66) },
      uBloomColor: { value: new THREE.Color(params.estrella_color_externo || "#ff7b1c") },
      uBloomStrength: { value: 0.28 },
    },
    depthWrite: false,
  });
  const bgPlane = new THREE.Mesh(new THREE.PlaneGeometry(76, 120), bgMat);
  bgPlane.position.set(0, 0, -52);
  scene.add(bgPlane);

  const stars = buildStarfield(Number(params.semilla_estrellas || 20270303), 2400, 26, 56, 0.8);
  scene.add(stars.points);

  const systemGroup = new THREE.Group();
  systemGroup.position.set(0.0, 0.72, 0.0);
  systemGroup.rotation.x = THREE.MathUtils.degToRad(26.0);
  systemGroup.rotation.z = THREE.MathUtils.degToRad(-14.0);
  scene.add(systemGroup);

  const sunPosLocal = new THREE.Vector3(-0.62, 0.52, -0.45);
  const sunRadius = Number(params.estrella_radio ?? 1.02);
  const sunMat = new THREE.ShaderMaterial({
    vertexShader: PLANET_VERT,
    fragmentShader: SUN_SURFACE_FRAG,
    uniforms: {
      uSunMap: { value: getTexture(params.estrella_textura || "sol.jpg") },
      uTime: { value: 0 },
    },
  });
  const sunMesh = new THREE.Mesh(new THREE.SphereGeometry(sunRadius, 72, 72), sunMat);
  sunMesh.position.copy(sunPosLocal);
  systemGroup.add(sunMesh);

  const coronaMat = new THREE.ShaderMaterial({
    vertexShader: RADIAL_GLOW_VERT,
    fragmentShader: SUN_CORONA_FRAG,
    uniforms: {
      uTime: { value: 0 },
      uInnerColor: { value: new THREE.Color(params.estrella_color_interno || "#fff4cc") },
      uOuterColor: { value: new THREE.Color(params.estrella_color_externo || "#ff7b1c") },
      uRayStrength: { value: 0.46 },
    },
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  });
  const coronaPlane = new THREE.Mesh(new THREE.PlaneGeometry(sunRadius * 6.0, sunRadius * 6.0), coronaMat);
  coronaPlane.position.copy(sunPosLocal);
  systemGroup.add(coronaPlane);

  const orbitRx = Number(params.orbita_rx ?? 2.15);
  const orbitRz = Number(params.orbita_rz ?? 2.05);
  const orbitPts = [];
  for (let i = 0; i <= 160; i++) {
    const ang = (i / 160) * Math.PI * 2;
    orbitPts.push(
      new THREE.Vector3(
        sunPosLocal.x + Math.cos(ang) * orbitRx,
        sunPosLocal.y,
        sunPosLocal.z + Math.sin(ang) * orbitRz
      )
    );
  }
  const orbitGeo = new THREE.BufferGeometry().setFromPoints(orbitPts);
  const orbitMat = new THREE.LineBasicMaterial({
    color: new THREE.Color(params.orbita_color || "#fcd34d"),
    transparent: true,
    opacity: 0.36,
  });
  systemGroup.add(new THREE.Line(orbitGeo, orbitMat));

  const mainTex = getTexture(params.planeta_textura || "venus_atmosfera.jpg");
  const secTex = params.planeta_secundaria ? getTexture(params.planeta_secundaria) : null;
  const planet = buildPlanetRig({
    mainTex,
    secondaryTex: secTex,
    tint: params.planeta_tinte || "#ffffff",
    haloColor: params.planeta_halo_color || "#ffd98a",
    haloNight: params.planeta_halo_noche || "#f28533",
    extraClouds: params.planeta_nubes_extra !== false,
    withRings: Boolean(params.con_anillos),
    sunDir: new THREE.Vector3(-1, 0, 0),
  });
  planet.group.scale.setScalar(Number(params.planeta_escala ?? 0.56));
  systemGroup.add(planet.group);

  const sunWorld = new THREE.Vector3();
  const planetWorld = new THREE.Vector3();
  const dynSunDir = new THREE.Vector3();
  const startAngle = Number(params.angulo_inicio ?? -0.92);
  const sweepAngle = Number(params.angulo_barrido ?? 1.54);
  const rotSpeed = Number(params.planeta_rotacion ?? -0.34);

  return {
    scene,
    camera,
    update(t, spanDur) {
      const p = Math.max(0, Math.min(1, t / Math.max(0.5, spanDur)));
      const angle = startAngle + p * sweepAngle;
      planet.group.position.set(
        sunPosLocal.x + Math.cos(angle) * orbitRx,
        sunPosLocal.y,
        sunPosLocal.z + Math.sin(angle) * orbitRz
      );

      planet.planetMesh.rotation.y = 0.4 + t * rotSpeed;
      planet.planetMat.uniforms.uCloudShift.value = t * (rotSpeed * 0.05);
      if (planet.upperCloudsMesh && planet.upperCloudsMat) {
        planet.upperCloudsMesh.rotation.y = 1.2 + t * (rotSpeed * 1.3);
        planet.upperCloudsMat.uniforms.uShift.value = 0.2 + t * (rotSpeed * 0.07);
      }

      sunMesh.rotation.y = t * 0.14;
      sunMat.uniforms.uTime.value = t;
      coronaMat.uniforms.uTime.value = t;

      const ease = 0.5 - 0.5 * Math.cos(p * Math.PI);
      camera.position.set(-0.22 + ease * 0.78, 1.55 - ease * 0.22, 8.65 - ease * 0.55);
      camera.lookAt(0.12, 0.24, -0.35);
      camera.updateMatrixWorld();

      coronaPlane.quaternion.copy(camera.quaternion);
      coronaPlane.quaternion.premultiply(systemGroup.quaternion.clone().invert());

      systemGroup.updateMatrixWorld(true);
      sunMesh.getWorldPosition(sunWorld);
      planet.group.getWorldPosition(planetWorld);
      dynSunDir.subVectors(sunWorld, planetWorld).normalize();
      planet.setSunDir(dynSunDir);

      stars.material.uniforms.uTime.value = t;
      stars.points.rotation.y = t * 0.014;
      bgMat.uniforms.uTime.value = t;
    },
  };
}
