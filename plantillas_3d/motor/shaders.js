// Shaders GLSL reutilizables y parametrizables para todas las plantillas 3D de Estudio Reals

export const PLANET_VERT = /* glsl */ `
  varying vec2 vUv;
  varying vec3 vNormalWorld;
  varying vec3 vViewDirWorld;
  varying vec3 vWorldPos;

  void main() {
    vUv = uv;
    vec4 wp = modelMatrix * vec4(position, 1.0);
    vWorldPos = wp.xyz;
    vNormalWorld = normalize(mat3(modelMatrix) * normal);
    vViewDirWorld = normalize(cameraPosition - wp.xyz);
    gl_Position = projectionMatrix * viewMatrix * wp;
  }
`;

export const PLANET_SURFACE_FRAG = /* glsl */ `
  uniform sampler2D uMainMap;
  uniform sampler2D uSecondaryMap;
  uniform float uSecondaryMix;
  uniform vec3 uTint;
  uniform vec3 uRimColor;
  uniform vec3 uSunDir;
  uniform float uCloudShift;

  varying vec2 vUv;
  varying vec3 vNormalWorld;
  varying vec3 vViewDirWorld;

  void main() {
    vec3 N = normalize(vNormalWorld);
    vec3 V = normalize(vViewDirWorld);
    vec3 L = normalize(uSunDir);

    vec2 mainUv = vec2(fract(vUv.x + uCloudShift), vUv.y);
    vec3 mainCol = texture2D(uMainMap, mainUv).rgb;
    vec3 secCol = texture2D(uSecondaryMap, vUv).rgb;

    vec3 baseColor = mix(mainCol, mainCol * 0.72 + secCol * 0.44, clamp(uSecondaryMix, 0.0, 0.6)) * uTint;
    float contrast = smoothstep(0.16, 0.92, dot(mainCol, vec3(0.33, 0.45, 0.22)));
    baseColor *= mix(0.86, 1.16, contrast);

    float NdotL = dot(N, L);
    float directLight = pow(clamp((NdotL + 0.14) / 1.14, 0.0, 1.0), 1.16);
    float terminator = exp(-pow((NdotL + 0.02) * 4.2, 2.0));
    vec3 twilightTint = uRimColor * vec3(1.0, 0.56, 0.28) * terminator * 0.34;

    vec3 nightAmbient = baseColor * vec3(0.05, 0.038, 0.062);
    vec3 litSurface = nightAmbient + baseColor * (directLight * 1.38) + twilightTint;

    float ndv = clamp(dot(N, V), 0.0, 1.0);
    float fresnel = pow(1.0 - ndv, 3.2);
    float sunRim = smoothstep(-0.22, 0.72, NdotL);
    vec3 rimGlow = uRimColor * fresnel * sunRim * 0.92;
    vec3 darkRim = vec3(0.24, 0.38, 0.68) * fresnel * (1.0 - sunRim) * 0.20;

    gl_FragColor = vec4(litSurface + rimGlow + darkRim, 1.0);
  }
`;

export const UPPER_CLOUDS_FRAG = /* glsl */ `
  uniform sampler2D uAtmoMap;
  uniform vec3 uSunDir;
  uniform vec3 uCloudColor;
  uniform float uShift;

  varying vec2 vUv;
  varying vec3 vNormalWorld;
  varying vec3 vViewDirWorld;

  void main() {
    vec3 N = normalize(vNormalWorld);
    vec3 V = normalize(vViewDirWorld);
    vec3 L = normalize(uSunDir);

    vec2 uv1 = vec2(fract(vUv.x + uShift), vUv.y);
    vec3 tex = texture2D(uAtmoMap, uv1).rgb;
    float wisp = smoothstep(0.46, 0.88, dot(tex, vec3(0.35, 0.45, 0.2)));
    float sunMask = smoothstep(-0.12, 0.78, dot(N, L));
    float edgeFade = smoothstep(0.0, 0.42, clamp(dot(N, V), 0.0, 1.0));

    vec3 col = mix(uCloudColor * 0.88, vec3(1.0, 0.95, 0.86), wisp);
    float alpha = wisp * sunMask * edgeFade * 0.26;
    gl_FragColor = vec4(col, alpha);
  }
`;

export const PLANET_RING_FRAG = /* glsl */ `
  uniform vec3 uRingColor;
  uniform vec3 uSunDir;
  varying vec2 vUv;

  void main() {
    vec2 p = (vUv - 0.5) * 2.0;
    float r = length(p);
    if (r < 0.46 || r > 0.98) discard;
    float normR = (r - 0.46) / (0.98 - 0.46);
    float bands = 0.55 + 0.25 * sin(normR * 52.0) + 0.20 * cos(normR * 118.0);
    float cassiniGap = 1.0 - 0.82 * exp(-pow((normR - 0.62) * 24.0, 2.0));
    float edges = smoothstep(0.0, 0.08, normR) * smoothstep(1.0, 0.90, normR);
    float alpha = clamp(bands * cassiniGap * edges * 0.78, 0.0, 0.9);
    vec3 col = uRingColor * (0.78 + 0.36 * bands);
    gl_FragColor = vec4(col, alpha);
  }
`;

export const ATMOSPHERE_HALO_FRAG = /* glsl */ `
  uniform vec3 uSunDir;
  uniform float uPulse;
  uniform vec3 uGlowColor;
  uniform vec3 uNightColor;
  uniform float uPower;
  uniform float uIntensity;

  varying vec3 vNormalWorld;
  varying vec3 vViewDirWorld;

  void main() {
    vec3 N = normalize(vNormalWorld);
    vec3 V = normalize(vViewDirWorld);
    vec3 L = normalize(uSunDir);

    float falloff = clamp(dot(-N, V), 0.0, 1.0);
    float glow = pow(falloff, uPower);
    float sunFactor = smoothstep(-0.38, 0.72, dot(N, L));

    vec3 col = mix(uNightColor, uGlowColor, sunFactor);
    float alpha = glow * (0.12 + 0.88 * sunFactor) * uIntensity * uPulse;
    gl_FragColor = vec4(col * alpha, alpha);
  }
`;

export const SUN_SURFACE_FRAG = /* glsl */ `
  uniform sampler2D uSunMap;
  uniform float uTime;

  varying vec2 vUv;
  varying vec3 vNormalWorld;
  varying vec3 vViewDirWorld;

  void main() {
    vec3 N = normalize(vNormalWorld);
    vec3 V = normalize(vViewDirWorld);

    vec2 uvA = vec2(fract(vUv.x + uTime * 0.024), vUv.y);
    vec2 uvB = vec2(fract(vUv.x - uTime * 0.014 + 0.31), clamp(vUv.y + sin(vUv.x * 12.0 + uTime * 1.4) * 0.008, 0.0, 1.0));
    vec3 sA = texture2D(uSunMap, uvA).rgb;
    vec3 sB = texture2D(uSunMap, uvB).rgb;
    vec3 plasma = mix(sA, sB, 0.42);

    float ndv = clamp(dot(N, V), 0.0, 1.0);
    float centerHot = pow(ndv, 0.55);
    float limb = pow(1.0 - ndv, 2.2);

    vec3 col = plasma * (1.28 + 0.55 * centerHot);
    col += vec3(1.0, 0.96, 0.78) * pow(centerHot, 2.2) * 0.45;
    col += vec3(1.0, 0.45, 0.08) * limb * 0.95;

    gl_FragColor = vec4(col, 1.0);
  }
`;

export const RADIAL_GLOW_VERT = /* glsl */ `
  varying vec2 vUv;
  void main() {
    vUv = uv;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;

export const SUN_CORONA_FRAG = /* glsl */ `
  uniform float uTime;
  uniform vec3 uInnerColor;
  uniform vec3 uOuterColor;
  uniform float uRayStrength;

  varying vec2 vUv;

  void main() {
    vec2 p = (vUv - 0.5) * 2.0;
    float r = length(p);
    if (r > 1.0) discard;

    float angle = atan(p.y, p.x);
    float rays = 0.5
      + 0.25 * sin(angle * 7.0 + uTime * 0.75)
      + 0.15 * sin(angle * 13.0 - uTime * 1.15)
      + 0.10 * cos(angle * 19.0 + uTime * 1.6);

    float core = exp(-r * 3.1);
    float halo = pow(clamp(1.0 - r, 0.0, 1.0), 2.8);
    float rayMask = pow(clamp(1.0 - r, 0.0, 1.0), 1.9) * (0.72 + uRayStrength * rays);
    float intensity = (core * 1.45 + halo * 0.72) * rayMask;
    float pulse = 0.94 + 0.08 * sin(uTime * 2.3);

    vec3 col = mix(uOuterColor, uInnerColor, clamp(core * 1.3, 0.0, 1.0));
    float alpha = clamp(intensity * pulse, 0.0, 1.0);
    gl_FragColor = vec4(col * alpha, alpha);
  }
`;

export const COSMIC_CORE_FRAG = /* glsl */ `
  uniform float uTime;
  uniform vec3 uDeepColor;
  uniform vec3 uBrightColor;

  varying vec2 vUv;
  varying vec3 vNormalWorld;
  varying vec3 vViewDirWorld;

  float hash(vec2 p) {
    return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453123);
  }

  float noise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    return mix(
      mix(hash(i), hash(i + vec2(1.0, 0.0)), u.x),
      mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), u.x),
      u.y
    );
  }

  void main() {
    vec3 N = normalize(vNormalWorld);
    vec3 V = normalize(vViewDirWorld);
    float ndv = clamp(dot(N, V), 0.0, 1.0);

    vec2 p = vec2(vUv.x * 12.0 + uTime * 4.2, vUv.y * 8.0);
    float n1 = noise(p);
    float n2 = noise(p * 2.4 - vec2(uTime * 2.8, 0.0));
    float bands = 0.5 + 0.5 * sin(vUv.y * 28.0 + n1 * 4.5 + uTime * 3.0);

    float poleHeat = pow(clamp(abs(vUv.y * 2.0 - 1.0), 0.0, 1.0), 2.8);
    vec3 baseCol = mix(uDeepColor, uBrightColor, clamp(0.28 + 0.52 * n2 + 0.25 * bands, 0.0, 1.0));
    baseCol += vec3(0.96, 0.99, 1.0) * poleHeat * 0.80;

    float fresnel = pow(1.0 - ndv, 2.4);
    vec3 col = baseCol * (0.74 + 0.52 * ndv) + uBrightColor * fresnel * 1.10;
    gl_FragColor = vec4(col, 1.0);
  }
`;

export const PULSAR_BEAM_VERT = /* glsl */ `
  varying vec2 vUv;
  varying vec3 vNormalView;
  varying vec3 vViewDir;

  void main() {
    vUv = uv;
    vec4 mvPos = modelViewMatrix * vec4(position, 1.0);
    vNormalView = normalize(normalMatrix * normal);
    vViewDir = normalize(-mvPos.xyz);
    gl_Position = projectionMatrix * mvPos;
  }
`;

export const PULSAR_BEAM_FRAG = /* glsl */ `
  uniform float uTime;
  uniform float uDirection;
  uniform vec3 uBeamColor;

  varying vec2 vUv;
  varying vec3 vNormalView;
  varying vec3 vViewDir;

  void main() {
    float dist = uDirection > 0.0 ? vUv.y : (1.0 - vUv.y);
    float edgeSoft = pow(clamp(abs(dot(normalize(vNormalView), normalize(vViewDir))), 0.0, 1.0), 1.5);
    float lengthFade = smoothstep(0.0, 0.08, dist) * pow(clamp(1.0 - dist, 0.0, 1.0), 1.55);

    float stream = 0.72 + 0.28 * sin(dist * 24.0 - uTime * 11.0 + vUv.x * 6.2831);
    float coreHot = pow(edgeSoft, 2.4) * pow(clamp(1.0 - dist, 0.0, 1.0), 1.1);

    vec3 col = mix(uBeamColor, vec3(0.95, 0.99, 1.0), clamp(coreHot * 1.2, 0.0, 1.0));
    float alpha = edgeSoft * lengthFade * stream * 0.85;
    gl_FragColor = vec4(col * alpha * 1.35, alpha);
  }
`;

export const PULSE_WAVE_FRAG = /* glsl */ `
  uniform float uProgress;
  uniform vec3 uColor;

  varying vec2 vUv;

  void main() {
    vec2 p = (vUv - 0.5) * 2.0;
    float r = length(p);
    if (r > 1.0) discard;

    float ringRadius = mix(0.14, 0.96, uProgress);
    float thickness = mix(0.055, 0.022, uProgress);
    float ring = exp(-pow((r - ringRadius) / max(0.005, thickness), 2.0));
    float fade = smoothstep(0.0, 0.14, uProgress) * pow(clamp(1.0 - uProgress, 0.0, 1.0), 1.45);

    float alpha = ring * fade * 0.72;
    gl_FragColor = vec4(uColor * alpha * 1.3, alpha);
  }
`;

export const EARTH_SURFACE_FRAG = /* glsl */ `
  uniform sampler2D uDayMap;
  uniform sampler2D uCloudMap;
  uniform float uHasClouds;
  uniform vec3 uSunDir;
  uniform vec3 uHaloColor;
  uniform float uCloudShift;

  varying vec2 vUv;
  varying vec3 vNormalWorld;
  varying vec3 vViewDirWorld;

  void main() {
    vec3 N = normalize(vNormalWorld);
    vec3 V = normalize(vViewDirWorld);
    vec3 L = normalize(uSunDir);

    vec3 dayCol = texture2D(uDayMap, vUv).rgb;
    vec2 cUv = vec2(fract(vUv.x + uCloudShift), vUv.y);
    float clouds = uHasClouds > 0.5 ? texture2D(uCloudMap, cUv).r : 0.0;

    vec3 surface = mix(dayCol, vec3(0.96, 0.98, 1.0), clamp(clouds * 0.88, 0.0, 1.0));
    float NdotL = dot(N, L);
    float light = pow(clamp((NdotL + 0.10) / 1.10, 0.0, 1.0), 1.08);

    vec3 H = normalize(L + V);
    float oceanMask = smoothstep(0.08, 0.25, dayCol.b - max(dayCol.r, dayCol.g)) * (1.0 - clouds);
    float spec = pow(clamp(dot(N, H), 0.0, 1.0), 28.0) * oceanMask * light * 0.35;

    float ndv = clamp(dot(N, V), 0.0, 1.0);
    float fresnel = pow(1.0 - ndv, 3.0);
    float sunRim = smoothstep(-0.22, 0.72, NdotL);
    vec3 rayleigh = uHaloColor * fresnel * sunRim * 0.95;

    vec3 nightSide = surface * vec3(0.025, 0.04, 0.08);
    vec3 finalCol = nightSide + surface * (light * 1.32) + vec3(0.85, 0.94, 1.0) * spec + rayleigh;
    gl_FragColor = vec4(finalCol, 1.0);
  }
`;

export const TERRAIN_VERT = /* glsl */ `
  uniform vec2 uFootCenter;
  uniform vec2 uFootSize;
  uniform float uHasFootprint;

  varying vec2 vUv;
  varying vec2 vFootUv;
  varying vec3 vWorldPos;
  varying vec3 vNormalGeo;
  varying float vFootMask;

  float crater(vec2 p, vec2 c, float r, float depth) {
    float d = length(p - c) / r;
    float bowl = -depth * smoothstep(1.0, 0.0, d) * smoothstep(1.0, 0.32, d);
    float rim = depth * 0.30 * exp(-pow((d - 0.96) * 5.5, 2.0));
    return bowl + rim;
  }

  float terrainHeight(vec2 p) {
    float h = 0.0;
    h += crater(p, vec2(-2.9, 2.6), 1.45, 0.24);
    h += crater(p, vec2(2.8, 3.0), 1.65, 0.28);
    h += crater(p, vec2(-1.6, 5.4), 2.0, 0.30);
    h += crater(p, vec2(2.1, 6.0), 1.6, 0.24);
    h += crater(p, vec2(-3.5, -0.4), 1.2, 0.16);
    h += crater(p, vec2(3.2, -0.8), 1.15, 0.16);
    h += 0.042 * sin(p.x * 1.3) * cos(p.y * 1.0);
    float distBack = max(0.0, p.y - 2.6);
    h -= distBack * distBack * 0.017;

    if (uHasFootprint > 0.5) {
      vec2 fUv = (p - uFootCenter) / uFootSize + 0.5;
      float inBox = step(0.0, fUv.x) * step(fUv.x, 1.0) * step(0.0, fUv.y) * step(fUv.y, 1.0);
      float edgeSoft = smoothstep(0.0, 0.25, min(min(fUv.x, 1.0 - fUv.x), min(fUv.y, 1.0 - fUv.y))) * inBox;
      h = mix(h, 0.03, edgeSoft * 0.88);
    }
    return h;
  }

  void main() {
    vUv = uv;
    vec3 pos = position;
    vec2 p = pos.xy;

    float h = terrainHeight(p);
    float eps = 0.08;
    float hx = terrainHeight(p + vec2(eps, 0.0));
    float hy = terrainHeight(p + vec2(0.0, eps));
    vec3 localN = normalize(vec3(h - hx, h - hy, eps));

    vec2 fUv = (p - uFootCenter) / uFootSize + 0.5;
    vFootUv = fUv;
    vFootMask = uHasFootprint * step(0.0, fUv.x) * step(fUv.x, 1.0) * step(0.0, fUv.y) * step(fUv.y, 1.0);

    pos.z += h;
    vec4 wp = modelMatrix * vec4(pos, 1.0);
    vWorldPos = wp.xyz;
    vNormalGeo = normalize(mat3(modelMatrix) * localN);
    gl_Position = projectionMatrix * viewMatrix * wp;
  }
`;

export const TERRAIN_FRAG = /* glsl */ `
  uniform sampler2D uGroundMap;
  uniform sampler2D uFootprintMap;
  uniform vec3 uGroundTint;
  uniform vec3 uSunDir;
  uniform vec3 uHorizonGlowColor;
  uniform float uHorizonGlowStrength;

  varying vec2 vUv;
  varying vec2 vFootUv;
  varying vec3 vWorldPos;
  varying vec3 vNormalGeo;
  varying float vFootMask;

  void main() {
    vec2 uvMacro = vUv * vec2(2.4, 2.8);
    vec2 uvFine = vUv * vec2(10.0, 12.0) + vec2(0.37, 0.19);
    vec3 gMacro = texture2D(uGroundMap, uvMacro).rgb;
    vec3 gFine = texture2D(uGroundMap, uvFine).rgb;
    vec3 albedo = mix(gMacro, gFine, 0.46) * uGroundTint;

    vec3 N = normalize(vNormalGeo);

    float mC = texture2D(uGroundMap, uvFine).r;
    float mR = texture2D(uGroundMap, uvFine + vec2(0.004, 0.0)).r;
    float mU = texture2D(uGroundMap, uvFine + vec2(0.0, 0.004)).r;
    N = normalize(N + vec3((mC - mR) * 1.35, 0.0, (mC - mU) * 1.35));

    float fCenter = 0.5;
    float footBlend = 0.0;
    if (vFootMask > 0.5) {
      vec2 edgeD = min(vFootUv, 1.0 - vFootUv);
      footBlend = smoothstep(0.0, 0.08, min(edgeD.x, edgeD.y));
      float eps = 0.004;
      fCenter = texture2D(uFootprintMap, vFootUv).r;
      float fL = texture2D(uFootprintMap, clamp(vFootUv - vec2(eps, 0.0), 0.0, 1.0)).r;
      float fR = texture2D(uFootprintMap, clamp(vFootUv + vec2(eps, 0.0), 0.0, 1.0)).r;
      float fD = texture2D(uFootprintMap, clamp(vFootUv - vec2(0.0, eps), 0.0, 1.0)).r;
      float fU = texture2D(uFootprintMap, clamp(vFootUv + vec2(0.0, eps), 0.0, 1.0)).r;
      vec3 footPerturb = vec3((fL - fR) * 5.2, 0.0, (fU - fD) * 5.2) * footBlend;
      N = normalize(N + footPerturb);
    }

    vec3 L = normalize(uSunDir);
    float NdotL = clamp(dot(N, L), 0.0, 1.0);
    float cavityAO = mix(1.0, smoothstep(0.06, 0.62, fCenter), footBlend);
    float rimHighlight = mix(0.0, smoothstep(0.56, 0.86, fCenter) * 0.30, footBlend);

    float shade = pow(NdotL, 0.90) * (0.24 + 0.76 * cavityAO) + rimHighlight;
    vec3 col = albedo * (0.055 + shade * 1.46);

    float distFog = smoothstep(-5.0, -10.5, vWorldPos.z);
    col = mix(col, uHorizonGlowColor * 0.45, distFog * clamp(uHorizonGlowStrength, 0.0, 1.0));
    float horizonFade = smoothstep(-10.8, -5.8, vWorldPos.z);
    col *= mix(horizonFade, 1.0, clamp(uHorizonGlowStrength * 0.55, 0.0, 0.55));

    float bottomShade = smoothstep(4.2, 1.5, vWorldPos.z);
    col *= (0.36 + 0.64 * bottomShade);

    gl_FragColor = vec4(col, 1.0);
  }
`;

export const MILKY_WAY_DOME_FRAG = /* glsl */ `
  uniform sampler2D uMilkyWayMap;
  uniform vec3 uSkyBaseColor;
  uniform vec3 uBlueBandColor;
  uniform vec3 uGoldBandColor;
  uniform float uTime;

  varying vec2 vUv;

  float hash(vec2 p) {
    return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453123);
  }

  float noise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    return mix(
      mix(hash(i), hash(i + vec2(1.0, 0.0)), u.x),
      mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), u.x),
      u.y
    );
  }

  float fbm(vec2 p) {
    float v = 0.0;
    float a = 0.5;
    for (int i = 0; i < 5; i++) {
      v += a * noise(p);
      p = p * 2.04 + vec2(2.3, 7.1);
      a *= 0.5;
    }
    return v;
  }

  void main() {
    vec2 o = vec2(0.008, 0.012);
    vec3 blurTex = (
      texture2D(uMilkyWayMap, vUv).rgb * 0.36 +
      texture2D(uMilkyWayMap, vUv + vec2(o.x, 0.0)).rgb * 0.16 +
      texture2D(uMilkyWayMap, vUv - vec2(o.x, 0.0)).rgb * 0.16 +
      texture2D(uMilkyWayMap, vUv + vec2(0.0, o.y)).rgb * 0.16 +
      texture2D(uMilkyWayMap, vUv - vec2(0.0, o.y)).rgb * 0.16
    );
    float texLum = clamp(dot(blurTex, vec3(0.3, 0.5, 0.2)) * 4.5, 0.0, 1.0);

    float yDist = abs(vUv.y - 0.5);
    float bandWide = exp(-pow(yDist * 5.4, 2.0));
    float bandCore = exp(-pow(yDist * 12.5, 2.0));
    float f1 = fbm(vUv * vec2(15.0, 9.0) + vec2(uTime * 0.006, 0.0));
    float f2 = fbm(vUv * vec2(28.0, 16.0) - vec2(uTime * 0.004, 0.0) + vec2(4.1, 1.8));
    float darkRift = smoothstep(0.42, 0.68, f2) * exp(-pow(yDist * 14.0, 2.0));

    vec3 galacticBlue = uBlueBandColor * bandWide * (0.28 + 0.85 * pow(clamp(f1, 0.0, 1.0), 1.25) + 0.45 * texLum);
    vec3 galacticGold = uGoldBandColor * bandCore * (0.25 + 0.95 * pow(clamp(f1, 0.0, 1.0), 1.2)) * (0.45 + 0.75 * texLum);
    vec3 coreBloom = mix(uGoldBandColor, vec3(1.0, 0.92, 0.78), 0.45) * exp(-pow((vUv.x - 0.5) * 4.5, 2.0)) * bandCore * 0.75;

    vec3 col = uSkyBaseColor + galacticBlue * 0.62 + galacticGold * 0.95 + coreBloom;
    col *= (1.0 - 0.72 * darkRift);
    gl_FragColor = vec4(col, 1.0);
  }
`;

export const STARFIELD_VERT = /* glsl */ `
  attribute float aSize;
  attribute float aPhase;
  attribute float aSpeed;
  attribute vec3 aColor;

  uniform float uTime;

  varying vec3 vColor;
  varying float vTwinkle;

  void main() {
    vColor = aColor;
    float wave = 0.58 + 0.42 * sin(uTime * aSpeed + aPhase);
    vTwinkle = wave;
    vec4 mvPos = modelViewMatrix * vec4(position, 1.0);
    gl_PointSize = clamp(aSize * (165.0 / max(12.0, -mvPos.z)) * (0.84 + 0.16 * wave), 1.4, 8.2);
    gl_Position = projectionMatrix * mvPos;
  }
`;

export const STARFIELD_FRAG = /* glsl */ `
  varying vec3 vColor;
  varying float vTwinkle;

  void main() {
    vec2 c = gl_PointCoord - vec2(0.5);
    float d = length(c);
    if (d > 0.5) discard;
    float core = clamp(1.0 - d * 2.0, 0.0, 1.0);
    float alpha = pow(core, 3.0) * vTwinkle;
    gl_FragColor = vec4(vColor * (0.95 + 0.65 * core), alpha);
  }
`;

export const NEBULA_BG_FRAG = /* glsl */ `
  uniform float uTime;
  uniform vec3 uTintA;
  uniform vec3 uTintB;
  uniform vec2 uBloomPos;
  uniform vec3 uBloomColor;
  uniform float uBloomStrength;

  varying vec2 vUv;

  float hash(vec2 p) {
    return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453123);
  }

  float noise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    return mix(
      mix(hash(i), hash(i + vec2(1.0, 0.0)), u.x),
      mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), u.x),
      u.y
    );
  }

  float fbm(vec2 p) {
    float v = 0.0;
    float a = 0.5;
    for (int i = 0; i < 4; i++) {
      v += a * noise(p);
      p = p * 2.03 + vec2(1.7, 9.2);
      a *= 0.5;
    }
    return v;
  }

  void main() {
    vec2 uv = vUv;
    vec2 drift = vec2(uTime * 0.012, -uTime * 0.006);
    float n1 = fbm(uv * vec2(2.4, 3.6) + drift);
    float n2 = fbm(uv * vec2(4.2, 5.5) - drift * 1.4 + vec2(3.1, 1.4));

    vec3 deepSpace = vec3(0.007, 0.012, 0.026);
    vec3 dust1 = uTintA * smoothstep(0.32, 0.84, n1) * 0.52;
    vec3 dust2 = uTintB * smoothstep(0.45, 0.88, n2) * 0.34;
    float bloom = exp(-distance(uv, uBloomPos) * 3.0) * uBloomStrength;

    gl_FragColor = vec4(deepSpace + dust1 + dust2 + uBloomColor * bloom, 1.0);
  }
`;

export const SKY_HORIZON_FRAG = /* glsl */ `
  uniform vec3 uSkyTop;
  uniform vec3 uHorizonColor;
  uniform float uGlowStrength;
  uniform vec2 uSunScreenPos;

  varying vec2 vUv;

  void main() {
    float horiz = exp(-pow((vUv.y - 0.42) * 4.2, 2.0));
    float sunGlow = exp(-distance(vUv, uSunScreenPos) * 4.6) * uGlowStrength;
    vec3 col = mix(uSkyTop, uHorizonColor * 0.65, horiz * uGlowStrength * 0.55);
    col += uHorizonColor * sunGlow * 0.95;
    gl_FragColor = vec4(col, 1.0);
  }
`;

export const CROSSFADE_FRAG = /* glsl */ `
  uniform sampler2D uTexA;
  uniform sampler2D uTexB;
  uniform float uMix;

  varying vec2 vUv;

  void main() {
    vec4 colA = texture2D(uTexA, vUv);
    vec4 colB = texture2D(uTexB, vUv);
    gl_FragColor = mix(colA, colB, clamp(uMix, 0.0, 1.0));
  }
`;

export const CRT_TERMINAL_FRAG = /* glsl */ `
  uniform sampler2D uCanvasMap;
  uniform float uTime;
  uniform vec2 uResolution;
  uniform float uScanlineStrength;
  uniform float uBloomStrength;

  varying vec2 vUv;

  void main() {
    vec2 px = 1.0 / max(uResolution, vec2(1.0));
    vec3 base = texture2D(uCanvasMap, vUv).rgb;

    // Micro phosphor bloom (8-tap hardware GPU glow, keeps typography crisp)
    vec3 bloom = vec3(0.0);
    vec2 o1 = px * 2.4;
    vec2 o2 = px * 5.2;
    bloom += texture2D(uCanvasMap, vUv + vec2(o1.x, 0.0)).rgb;
    bloom += texture2D(uCanvasMap, vUv - vec2(o1.x, 0.0)).rgb;
    bloom += texture2D(uCanvasMap, vUv + vec2(0.0, o1.y)).rgb;
    bloom += texture2D(uCanvasMap, vUv - vec2(0.0, o1.y)).rgb;
    bloom += texture2D(uCanvasMap, vUv + vec2(o2.x, o2.y)).rgb * 0.65;
    bloom += texture2D(uCanvasMap, vUv - vec2(o2.x, o2.y)).rgb * 0.65;
    bloom += texture2D(uCanvasMap, vUv + vec2(o2.x, -o2.y)).rgb * 0.65;
    bloom += texture2D(uCanvasMap, vUv + vec2(-o2.x, o2.y)).rgb * 0.65;
    bloom /= 6.6;

    vec3 col = base + bloom * vec3(0.32, 1.0, 0.48) * uBloomStrength;

    // Fine CRT scanlines + slow vertical phosphor refresh bar
    float scan = 0.5 + 0.5 * sin(vUv.y * uResolution.y * 1.5707963);
    col *= 1.0 - uScanlineStrength * (1.0 - scan);

    float sweepY = fract(1.0 - uTime * 0.14);
    float sweepBar = exp(-pow((vUv.y - sweepY) * 16.0, 2.0));
    col += vec3(0.014, 0.062, 0.028) * sweepBar;

    // Subtle CRT glass corner vignette
    vec2 centered = (vUv - 0.5) * 2.0;
    float edgeDist = clamp(dot(centered, centered) * 0.32, 0.0, 1.0);
    col *= 1.0 - edgeDist * 0.44;

    gl_FragColor = vec4(col, 1.0);
  }
`;
