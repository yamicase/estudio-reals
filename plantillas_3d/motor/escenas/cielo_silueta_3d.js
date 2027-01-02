import * as THREE from "../../lib/three.module.js";
import { buildStarfield, createStargazerSilhouetteTexture } from "../helpers.js";
import { MILKY_WAY_DOME_FRAG, RADIAL_GLOW_VERT } from "../shaders.js";

export function createScene(params, getTexture, { width, height }) {
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(46, width / height, 0.1, 220);
  camera.position.set(0, 0, 5);
  camera.lookAt(0, 0, 0);

  const domePivot = new THREE.Group();
  domePivot.rotation.z = THREE.MathUtils.degToRad(68.0);
  domePivot.rotation.x = THREE.MathUtils.degToRad(14.0);
  scene.add(domePivot);

  const domeMat = new THREE.ShaderMaterial({
    vertexShader: RADIAL_GLOW_VERT,
    fragmentShader: MILKY_WAY_DOME_FRAG,
    uniforms: {
      uMilkyWayMap: { value: getTexture(params.cielo_textura || "via_lactea.jpg") },
      uSkyBaseColor: { value: new THREE.Color(params.color_cielo_fondo || "#02040a") },
      uBlueBandColor: { value: new THREE.Color(params.color_banda_azul || "#1c47ad") },
      uGoldBandColor: { value: new THREE.Color(params.color_banda_dorada || "#ffa342") },
      uTime: { value: 0 },
    },
    side: THREE.BackSide,
    depthWrite: false,
  });
  const domeMesh = new THREE.Mesh(new THREE.SphereGeometry(68, 64, 48), domeMat);
  domePivot.add(domeMesh);

  const seed = Number(params.semilla_estrellas || 20270808);
  const starsDeep = buildStarfield(seed, 3200, 26, 54, 0.86);
  const starsBright = buildStarfield(seed + 101, 1100, 16, 30, 0.96);
  scene.add(starsDeep.points);
  scene.add(starsBright.points);

  let meteorMesh = null;
  let meteorMat = null;
  if (params.con_estrella_fugaz !== false) {
    meteorMat = new THREE.ShaderMaterial({
      vertexShader: RADIAL_GLOW_VERT,
      fragmentShader: /* glsl */ `
        uniform float uAlpha;
        varying vec2 vUv;
        void main() {
          float trail = pow(clamp(vUv.x, 0.0, 1.0), 2.4);
          float core = exp(-pow((vUv.y - 0.5) * 5.0, 2.0));
          float a = trail * core * uAlpha;
          gl_FragColor = vec4(vec3(0.92, 0.97, 1.0) * a * 1.4, a);
        }
      `,
      uniforms: { uAlpha: { value: 0 } },
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    meteorMesh = new THREE.Mesh(new THREE.PlaneGeometry(1.5, 0.032), meteorMat);
    meteorMesh.rotation.z = THREE.MathUtils.degToRad(-28.0);
    scene.add(meteorMesh);
  }

  let overlayScene = null;
  let overlayCamera = null;
  if (params.mostrar_silueta !== false) {
    const silTex = createStargazerSilhouetteTexture(
      width,
      height,
      params.color_borde_montana || "rgba(147, 197, 253, 0.20)",
      true
    );
    overlayScene = new THREE.Scene();
    overlayCamera = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
    overlayScene.add(
      new THREE.Mesh(
        new THREE.PlaneGeometry(2, 2),
        new THREE.MeshBasicMaterial({ map: silTex, transparent: true, depthTest: false, depthWrite: false })
      )
    );
  }

  const skySpeed = Number(params.velocidad_cielo ?? 0.022);

  return {
    scene,
    camera,
    overlayScene,
    overlayCamera,
    update(t) {
      domeMesh.rotation.y = -0.35 + t * skySpeed;
      domeMat.uniforms.uTime.value = t;

      starsDeep.points.rotation.y = t * (skySpeed * 0.82);
      starsDeep.points.rotation.z = t * (skySpeed * 0.36);
      starsDeep.material.uniforms.uTime.value = t;

      starsBright.points.rotation.y = t * (skySpeed * 1.25);
      starsBright.points.rotation.z = t * (skySpeed * 0.55);
      starsBright.material.uniforms.uTime.value = t;

      if (meteorMesh && meteorMat) {
        const mStart = 1.3;
        const mDur = 1.15;
        if (t >= mStart && t <= mStart + mDur) {
          const mp = (t - mStart) / mDur;
          meteorMesh.position.set(-2.2 + mp * 4.4, 2.8 - mp * 2.1, -6.5);
          meteorMat.uniforms.uAlpha.value = Math.sin(mp * Math.PI) * 0.85;
        } else {
          meteorMat.uniforms.uAlpha.value = 0;
        }
      }
    },
  };
}
