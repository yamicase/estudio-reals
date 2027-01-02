import {
  MONO_FONT,
  clamp01,
  createTerminalCanvasScene,
  drawGlowStroke,
  drawGlowText,
  drawRoundedRectPath,
  drawTerminalBackdrop,
  easeOutCubic,
  hexToRgba,
} from "../terminal_helpers.js";

export function createScene(params = {}, _getTexture, viewport = { width: 1080, height: 1920 }) {
  const targetYear = parseInt(String(params.anio || "1959"), 10) || 1959;
  const etiquetaUnidad = String(params.etiqueta_unidad || "MAINFRAME // CODASYL-59");
  const velocidadCintas = Number(params.velocidad_cintas ?? 1.6);
  const mostrarLeds = params.mostrar_leds !== false;
  const phosphor = params.color_fosforo || "#22c55e";
  const bright = params.color_brillo || "#86efac";
  const bg = params.color_fondo || "#030805";

  function drawTapeReel(ctx, cx, cy, outerR, angle, tapeFillRatio) {
    ctx.save();
    ctx.translate(cx, cy);

    // Base oscura del carrete
    ctx.beginPath();
    ctx.arc(0, 0, outerR, 0, Math.PI * 2);
    ctx.fillStyle = "rgba(2, 12, 6, 0.92)";
    ctx.fill();

    // Rollo de cinta magnética enrollada (anillos concéntricos)
    const tapeOuter = outerR * (0.52 + 0.36 * tapeFillRatio);
    ctx.beginPath();
    ctx.arc(0, 0, tapeOuter, 0, Math.PI * 2);
    ctx.fillStyle = hexToRgba(phosphor, 0.16);
    ctx.fill();
    for (let r = outerR * 0.44; r <= tapeOuter; r += 12) {
      ctx.beginPath();
      ctx.arc(0, 0, r, 0, Math.PI * 2);
      ctx.strokeStyle = hexToRgba(phosphor, 0.32);
      ctx.lineWidth = 1.6;
      ctx.stroke();
    }

    // Aro exterior luminoso
    drawGlowStroke(
      ctx,
      () => {
        ctx.arc(0, 0, outerR, 0, Math.PI * 2);
      },
      { color: bright, glowColor: phosphor, lineWidth: 3.6, glowWidth: 11, glowAlpha: 0.28 }
    );

    // 3 ventanas / radios del carrete rotando
    ctx.save();
    ctx.rotate(angle);
    for (let s = 0; s < 3; s++) {
      const a0 = (s * Math.PI * 2) / 3 + 0.18;
      const a1 = a0 + 1.38;
      ctx.beginPath();
      ctx.arc(0, 0, outerR * 0.86, a0, a1);
      ctx.arc(0, 0, outerR * 0.42, a1, a0, true);
      ctx.closePath();
      ctx.fillStyle = "rgba(3, 10, 6, 0.86)";
      ctx.fill();
      ctx.strokeStyle = hexToRgba(bright, 0.85);
      ctx.lineWidth = 2.6;
      ctx.stroke();

      // Marca reflectante en el brazo del carrete para hacer el giro inconfundible
      const armA = (s * Math.PI * 2) / 3 - 0.14;
      ctx.beginPath();
      ctx.moveTo(Math.cos(armA) * outerR * 0.44, Math.sin(armA) * outerR * 0.44);
      ctx.lineTo(Math.cos(armA) * outerR * 0.90, Math.sin(armA) * outerR * 0.90);
      ctx.strokeStyle = "#dcfce7";
      ctx.lineWidth = 4;
      ctx.stroke();
    }

    // Eje central con 3 pasadores
    ctx.beginPath();
    ctx.arc(0, 0, outerR * 0.28, 0, Math.PI * 2);
    ctx.fillStyle = "rgba(4, 24, 12, 0.95)";
    ctx.fill();
    ctx.strokeStyle = bright;
    ctx.lineWidth = 3;
    ctx.stroke();

    for (let p = 0; p < 3; p++) {
      const pa = (p * Math.PI * 2) / 3;
      ctx.beginPath();
      ctx.arc(Math.cos(pa) * outerR * 0.15, Math.sin(pa) * outerR * 0.15, 5.5, 0, Math.PI * 2);
      ctx.fillStyle = "#dcfce7";
      ctx.fill();
    }
    ctx.restore();
    ctx.restore();
  }

  return createTerminalCanvasScene(
    { width: viewport.width, height: viewport.height, scanlineStrength: 0.085, bloomStrength: 0.42 },
    (ctx, width, height, localT, dur) => {
      drawTerminalBackdrop(ctx, width, height, localT, {
        bg,
        phosphor,
        bright,
        statusLeft: etiquetaUnidad,
        statusRight: "TAPE-DRIVE: ONLINE",
      });

      // 1. Año gigante "1959" arriba con rápido conteo de entrada
      const rollP = easeOutCubic(clamp01(localT / 0.45));
      const shownYear = Math.round(targetYear - 12 * (1 - rollP));
      drawGlowText(ctx, String(shownYear), width * 0.5, 272, {
        font: `800 176px ${MONO_FONT}`,
        color: "#ecfdf5",
        glowColor: phosphor,
        glowWidth: 22,
        glowAlpha: 0.40,
      });

      ctx.font = `700 26px ${MONO_FONT}`;
      ctx.fillStyle = bright;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText("COMPUTACIÓN EMPRESARIAL · LENGUAJE COMÚN", width * 0.5, 386);

      // 2. Gabinete de mainframe vintage (y = 448..1410)
      const cabX = 104;
      const cabY = 448;
      const cabW = width - 208;
      const cabH = 950;

      ctx.save();
      ctx.beginPath();
      drawRoundedRectPath(ctx, cabX, cabY, cabW, cabH, 20);
      ctx.fillStyle = "rgba(2, 11, 5, 0.90)";
      ctx.fill();
      drawGlowStroke(
        ctx,
        () => {
          drawRoundedRectPath(ctx, cabX, cabY, cabW, cabH, 20);
        },
        { color: bright, glowColor: phosphor, lineWidth: 3.2, glowWidth: 12, glowAlpha: 0.25 }
      );

      // Placa superior del gabinete
      ctx.fillStyle = hexToRgba(phosphor, 0.14);
      ctx.fillRect(cabX + 18, cabY + 18, cabW - 36, 56);
      ctx.strokeStyle = hexToRgba(phosphor, 0.55);
      ctx.lineWidth = 2;
      ctx.strokeRect(cabX + 18, cabY + 18, cabW - 36, 56);
      ctx.font = `700 24px ${MONO_FONT}`;
      ctx.fillStyle = "#dcfce7";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText("UNIT-01  ·  MAGNETIC TAPE MAINFRAME", width * 0.5, cabY + 47);

      // Ventana superior de carretes de cinta
      const bayX = cabX + 34;
      const bayY = cabY + 96;
      const bayW = cabW - 68;
      const bayH = 505;
      ctx.beginPath();
      drawRoundedRectPath(ctx, bayX, bayY, bayW, bayH, 14);
      ctx.fillStyle = "rgba(1, 7, 4, 0.92)";
      ctx.fill();
      ctx.strokeStyle = hexToRgba(phosphor, 0.60);
      ctx.lineWidth = 2.4;
      ctx.stroke();

      // Columnas de vacío (donde la cinta hace lazos flexibles)
      const colW = 62;
      const colH = 205;
      const leftColX = bayX + 34;
      const rightColX = bayX + bayW - 34 - colW;
      const colY = bayY + 270;
      [leftColX, rightColX].forEach((cx) => {
        ctx.fillStyle = hexToRgba(phosphor, 0.06);
        ctx.fillRect(cx, colY, colW, colH);
        ctx.strokeStyle = hexToRgba(phosphor, 0.42);
        ctx.lineWidth = 1.8;
        ctx.strokeRect(cx, colY, colW, colH);
      });

      const leftReelX = width * 0.5 - 196;
      const rightReelX = width * 0.5 + 196;
      const reelY = bayY + 178;
      const reelR = 142;

      // Posición de la cinta en las columnas de vacío (oscilación realista de arrastre)
      const progress = clamp01(localT / dur);
      const bobL = Math.sin(localT * 6.5) * 18;
      const bobR = Math.cos(localT * 6.5) * 18;
      const headX = width * 0.5;
      const headY = bayY + 370;

      // Trazado continuo de la cinta magnética
      drawGlowStroke(
        ctx,
        () => {
          ctx.moveTo(leftReelX - reelR * 0.62, reelY + reelR * 0.62);
          ctx.lineTo(leftColX + 14, colY + 12);
          ctx.lineTo(leftColX + 14, colY + 150 + bobL);
          ctx.quadraticCurveTo(leftColX + colW * 0.5, colY + 192 + bobL, leftColX + colW - 14, colY + 150 + bobL);
          ctx.lineTo(leftColX + colW - 14, headY - 22);
          ctx.lineTo(headX - 88, headY - 22);
          ctx.lineTo(headX + 88, headY - 22);
          ctx.lineTo(rightColX + 14, headY - 22);
          ctx.lineTo(rightColX + 14, colY + 150 + bobR);
          ctx.quadraticCurveTo(rightColX + colW * 0.5, colY + 192 + bobR, rightColX + colW - 14, colY + 150 + bobR);
          ctx.lineTo(rightColX + colW - 14, colY + 12);
          ctx.lineTo(rightReelX + reelR * 0.62, reelY + reelR * 0.62);
        },
        { color: "#4ade80", glowColor: phosphor, lineWidth: 3.4, glowWidth: 10, glowAlpha: 0.30 }
      );

      // Rodillos guía girando
      const rollers = [
        [leftColX + colW - 14, headY - 22],
        [rightColX + 14, headY - 22],
        [headX - 88, headY - 22],
        [headX + 88, headY - 22],
      ];
      rollers.forEach(([rx, ry]) => {
        ctx.beginPath();
        ctx.arc(rx, ry, 13, 0, Math.PI * 2);
        ctx.fillStyle = "#031209";
        ctx.fill();
        ctx.strokeStyle = bright;
        ctx.lineWidth = 2.2;
        ctx.stroke();
      });

      // Cabezal magnético central R/W con pulsos de lectura
      ctx.beginPath();
      drawRoundedRectPath(ctx, headX - 78, headY - 18, 156, 78, 8);
      ctx.fillStyle = "rgba(5, 28, 14, 0.94)";
      ctx.fill();
      ctx.strokeStyle = bright;
      ctx.lineWidth = 2.4;
      ctx.stroke();

      const rwPulse = 0.5 + 0.5 * Math.sin(localT * 14);
      ctx.fillStyle = hexToRgba("#dcfce7", 0.55 + 0.45 * rwPulse);
      ctx.font = `700 20px ${MONO_FONT}`;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText("R/W HEAD", headX, headY + 12);
      ctx.fillStyle = hexToRgba(bright, 0.8);
      ctx.font = `700 18px ${MONO_FONT}`;
      const bits = ((Math.floor(localT * 18) * 197) >>> 0).toString(2).padStart(8, "0").slice(-8);
      ctx.fillText(bits, headX, headY + 40);

      // Dos carretes de cinta girando (velocidad ligeramente distinta según llenado)
      const angleL = localT * velocidadCintas * 2.25;
      const angleR = localT * velocidadCintas * 2.65 + 0.8;
      drawTapeReel(ctx, leftReelX, reelY, reelR, angleL, 0.82 - 0.28 * progress);
      drawTapeReel(ctx, rightReelX, reelY, reelR, angleR, 0.42 + 0.28 * progress);

      // 3. Panel de consola inferior: matriz de LEDs + osciloscopio vivo
      const panY = bayY + bayH + 28;
      const panH = cabY + cabH - panY - 28;

      // Sub-panel izquierdo: LEDs de registro
      const ledBoxW = bayW * 0.55;
      ctx.beginPath();
      drawRoundedRectPath(ctx, bayX, panY, ledBoxW, panH, 12);
      ctx.fillStyle = "rgba(1, 8, 4, 0.90)";
      ctx.fill();
      ctx.strokeStyle = hexToRgba(phosphor, 0.48);
      ctx.lineWidth = 2;
      ctx.stroke();

      ctx.font = `700 19px ${MONO_FONT}`;
      ctx.fillStyle = bright;
      ctx.textAlign = "left";
      ctx.textBaseline = "middle";
      ctx.fillText("REGISTROS // STATUS", bayX + 20, panY + 30);

      if (mostrarLeds) {
        const labels = ["PWR", "RUN", "TAPE", "PAR", "MEM", "ALU", "IO", "COBOL", "B0", "B1", "B2", "B3", "B4", "B5", "B6", "B7"];
        const cols = 4;
        const rows = 4;
        const startX = bayX + 38;
        const startY = panY + 78;
        const dx = (ledBoxW - 76) / (cols - 1);
        const dy = 56;
        for (let i = 0; i < labels.length; i++) {
          const r = Math.floor(i / cols);
          const c = i % cols;
          const lx = startX + c * dx;
          const ly = startY + r * dy;
          const isAlwaysOn = i === 0 || i === 1 || i === 7;
          const blink = ((Math.floor(localT * (4.5 + (i % 3) * 1.7)) + i * 7) % 5) < 2;
          const active = isAlwaysOn || blink;

          ctx.beginPath();
          ctx.arc(lx, ly, 10, 0, Math.PI * 2);
          ctx.fillStyle = active ? "#4ade80" : "rgba(34, 197, 94, 0.14)";
          ctx.fill();
          ctx.strokeStyle = active ? "#dcfce7" : hexToRgba(phosphor, 0.45);
          ctx.lineWidth = 2;
          ctx.stroke();

          ctx.font = `700 15px ${MONO_FONT}`;
          ctx.fillStyle = active ? "#dcfce7" : hexToRgba(phosphor, 0.52);
          ctx.textAlign = "center";
          ctx.fillText(labels[i], lx, ly + 23);
        }
      }

      // Sub-panel derecho: osciloscopio de señal de cinta
      const oscX = bayX + ledBoxW + 22;
      const oscW = bayW - ledBoxW - 22;
      ctx.beginPath();
      drawRoundedRectPath(ctx, oscX, panY, oscW, panH, 12);
      ctx.fillStyle = "rgba(1, 8, 4, 0.90)";
      ctx.fill();
      ctx.strokeStyle = hexToRgba(phosphor, 0.48);
      ctx.lineWidth = 2;
      ctx.stroke();

      ctx.font = `700 19px ${MONO_FONT}`;
      ctx.fillStyle = bright;
      ctx.textAlign = "left";
      ctx.fillText("SEÑAL LECTURA", oscX + 20, panY + 30);

      // Grilla interna osciloscopio
      const gX = oscX + 18;
      const gY = panY + 56;
      const gW = oscW - 36;
      const gH = panH - 102;
      ctx.strokeStyle = hexToRgba(phosphor, 0.22);
      ctx.lineWidth = 1;
      ctx.strokeRect(gX, gY, gW, gH);
      ctx.beginPath();
      ctx.moveTo(gX, gY + gH * 0.5);
      ctx.lineTo(gX + gW, gY + gH * 0.5);
      ctx.stroke();

      drawGlowStroke(
        ctx,
        () => {
          const steps = 64;
          for (let s = 0; s <= steps; s++) {
            const u = s / steps;
            const wx = gX + u * gW;
            const amp = 0.42 + 0.52 * Math.sin(u * Math.PI);
            const wy =
              gY +
              gH * 0.5 +
              (Math.sin(u * 22 - localT * 10) * 0.55 + Math.sin(u * 48 + localT * 16) * 0.25) * (gH * 0.42 * amp);
            if (s === 0) ctx.moveTo(wx, wy);
            else ctx.lineTo(wx, wy);
          }
        },
        { color: "#86efac", glowColor: phosphor, lineWidth: 2.8, glowWidth: 8, glowAlpha: 0.30 }
      );

      ctx.font = `700 18px ${MONO_FONT}`;
      ctx.fillStyle = hexToRgba("#dcfce7", 0.82);
      ctx.textAlign = "center";
      ctx.fillText("COBOL // CODASYL", oscX + oscW * 0.5, panY + panH - 22);

      ctx.restore();
    }
  );
}
