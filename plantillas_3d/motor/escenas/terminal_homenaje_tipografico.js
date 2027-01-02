import {
  MONO_FONT,
  clamp01,
  createTerminalCanvasScene,
  drawGlowStroke,
  drawGlowText,
  drawRoundedRectPath,
  drawTerminalBackdrop,
  easeInOutCubic,
  easeOutCubic,
  hexToRgba,
} from "../terminal_helpers.js";

/**
 * Homenaje puramente tipográfico a Grace Hopper (estrictamente sin rostro ni retrato inventado).
 */
export function createScene(params = {}, _getTexture, viewport = { width: 1080, height: 1920 }) {
  const nombre = String(params.nombre_principal || "GRACE HOPPER").trim();
  const parts = nombre.split(/\s+/);
  const firstLine = parts[0] || "GRACE";
  const secondLine = parts.slice(1).join(" ") || "HOPPER";
  const fechas = String(params.fechas || "1906 — 1992");
  const ruta = Array.isArray(params.ruta_legado) && params.ruta_legado.length >= 3
    ? params.ruta_legado
    : ["FLOW-MATIC", "CODASYL 1959", "COBOL"];
  const leyenda = String(params.leyenda || "PIONERA DE LOS COMPILADORES Y DEL CÓDIGO LEGIBLE");
  const phosphor = params.color_fosforo || "#22c55e";
  const bright = params.color_brillo || "#86efac";
  const bg = params.color_fondo || "#030805";

  return createTerminalCanvasScene(
    { width: viewport.width, height: viewport.height, scanlineStrength: 0.08, bloomStrength: 0.44 },
    (ctx, width, height, localT, dur) => {
      drawTerminalBackdrop(ctx, width, height, localT, {
        bg,
        phosphor,
        bright,
        statusLeft: "SYS://TRIBUTE_LOG",
        statusRight: "CHM // ARCHIVE-1959",
        gridStep: 56,
        gridAlpha: 0.07,
      });

      const p = clamp01(localT / dur);

      // Marco arquitectónico tipográfico CRT (puro diseño editorial)
      const frameX = 68;
      const frameY = 198;
      const frameW = width - 136;
      const frameH = 1225;

      ctx.save();
      ctx.beginPath();
      drawRoundedRectPath(ctx, frameX, frameY, frameW, frameH, 16);
      ctx.fillStyle = "rgba(2, 10, 5, 0.84)";
      ctx.fill();
      drawGlowStroke(
        ctx,
        () => {
          drawRoundedRectPath(ctx, frameX, frameY, frameW, frameH, 16);
        },
        { color: hexToRgba(bright, 0.78), glowColor: phosphor, lineWidth: 2.6, glowWidth: 10, glowAlpha: 0.24 }
      );

      // Patrón sutil de texto técnico compilado en segundo plano del panel
      ctx.save();
      ctx.beginPath();
      drawRoundedRectPath(ctx, frameX + 6, frameY + 6, frameW - 12, frameH - 12, 12);
      ctx.clip();
      ctx.font = `600 18px ${MONO_FONT}`;
      ctx.fillStyle = hexToRgba(phosphor, 0.11);
      ctx.textAlign = "left";
      const bgCode = "FLOW-MATIC  >>  COMPILER  >>  ENGLISH-LIKE STATEMENTS  >>  CODASYL 1959  >>  COBOL  >>  ";
      for (let row = 0; row < 20; row++) {
        const shift = ((localT * (row % 2 === 0 ? 34 : -28) + row * 117) % 680);
        ctx.fillText(bgCode + bgCode, frameX - 240 + shift, frameY + 46 + row * 62);
      }
      ctx.restore();

      // 1. Encabezado tipográfico animado
      const tagFull = "> HOMENAJE // ARQUITECTA DEL CÓDIGO LEGIBLE";
      const tagChars = Math.floor(easeOutCubic(clamp01(p / 0.18)) * tagFull.length);
      ctx.font = `700 24px ${MONO_FONT}`;
      ctx.fillStyle = bright;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(tagFull.slice(0, tagChars), width * 0.5, frameY + 86);

      // Adorno tipográfico ASCII superior
      ctx.font = `700 22px ${MONO_FONT}`;
      ctx.fillStyle = hexToRgba(phosphor, 0.65);
      ctx.fillText("══════════════  [ PIONERA ]  ══════════════", width * 0.5, frameY + 148);

      // 2. Lockup tipográfico monumental: GRACE / HOPPER
      const reveal1 = easeOutCubic(clamp01((p - 0.05) / 0.24));
      const reveal2 = easeOutCubic(clamp01((p - 0.14) / 0.26));
      const fillBlend = easeInOutCubic(clamp01((p - 0.28) / 0.24));

      // GRACE (barrido de izquierda a derecha)
      ctx.save();
      ctx.beginPath();
      ctx.rect(frameX + 20, frameY + 185, (frameW - 40) * reveal1, 210);
      ctx.clip();
      drawGlowText(ctx, firstLine, width * 0.5, frameY + 296, {
        font: `800 154px ${MONO_FONT}`,
        color: "#ecfdf5",
        glowColor: phosphor,
        glowWidth: 22,
        glowAlpha: 0.42,
      });
      ctx.restore();

      // HOPPER (wireframe luminoso que se rellena con fósforo verde)
      ctx.save();
      ctx.beginPath();
      ctx.rect(frameX + 20, frameY + 375, (frameW - 40) * reveal2, 210);
      ctx.clip();
      drawGlowText(ctx, secondLine, width * 0.5, frameY + 470, {
        font: `800 154px ${MONO_FONT}`,
        color: hexToRgba("#4ade80", 0.22 + 0.78 * fillBlend),
        glowColor: phosphor,
        glowWidth: 20,
        glowAlpha: 0.40,
      });
      drawGlowText(ctx, secondLine, width * 0.5, frameY + 470, {
        font: `800 154px ${MONO_FONT}`,
        color: "#dcfce7",
        glowColor: phosphor,
        glowWidth: 8,
        glowAlpha: 0.24,
        outlineOnly: true,
      });
      ctx.restore();

      // 3. Regla simétrica y fechas 1906 — 1992
      const ruleP = easeOutCubic(clamp01((p - 0.24) / 0.20));
      const ruleHalf = 360 * ruleP;
      drawGlowStroke(
        ctx,
        () => {
          ctx.moveTo(width * 0.5 - ruleHalf, frameY + 592);
          ctx.lineTo(width * 0.5 + ruleHalf, frameY + 592);
        },
        { color: bright, glowColor: phosphor, lineWidth: 2.8, glowWidth: 9, glowAlpha: 0.30 }
      );

      ctx.save();
      ctx.globalAlpha = ruleP;
      drawGlowText(ctx, fechas, width * 0.5, frameY + 654, {
        font: `800 44px ${MONO_FONT}`,
        color: bright,
        glowColor: phosphor,
        glowWidth: 10,
        glowAlpha: 0.28,
      });
      ctx.restore();

      // 4. Ruta de legado animada: FLOW-MATIC -> CODASYL 1959 -> COBOL
      const nodesY = frameY + 812;
      const boxSpecs = [
        { label: ruta[0], x: frameX + 44, w: 238, sub: "1955" },
        { label: ruta[1], x: frameX + 332, w: 280, sub: "COMITÉ" },
        { label: ruta[2], x: frameX + 662, w: 238, sub: "ESTÁNDAR" },
      ];

      // Flechas y pulsos de señal entre nodos
      for (let i = 0; i < 2; i++) {
        const a = boxSpecs[i];
        const b = boxSpecs[i + 1];
        const x1 = a.x + a.w + 4;
        const x2 = b.x - 4;
        const linkOn = easeOutCubic(clamp01((p - (0.36 + i * 0.16)) / 0.14));

        ctx.save();
        ctx.globalAlpha = linkOn;
        drawGlowStroke(
          ctx,
          () => {
            ctx.moveTo(x1, nodesY);
            ctx.lineTo(x2 - 8, nodesY);
            ctx.moveTo(x2 - 18, nodesY - 10);
            ctx.lineTo(x2 - 6, nodesY);
            ctx.lineTo(x2 - 18, nodesY + 10);
          },
          { color: bright, glowColor: phosphor, lineWidth: 3, glowWidth: 8, glowAlpha: 0.30 }
        );

        // Pulso viajando sobre la flecha
        const pulseT = (localT * 1.4 + i * 0.5) % 1;
        const px = x1 + (x2 - 10 - x1) * pulseT;
        ctx.beginPath();
        ctx.arc(px, nodesY, 6, 0, Math.PI * 2);
        ctx.fillStyle = "#ecfdf5";
        ctx.fill();
        ctx.restore();
      }

      boxSpecs.forEach((b, idx) => {
        const nodeP = easeOutCubic(clamp01((p - (0.30 + idx * 0.14)) / 0.16));
        const isLast = idx === 2;
        ctx.save();
        ctx.globalAlpha = nodeP;
        ctx.beginPath();
        drawRoundedRectPath(ctx, b.x, nodesY - 62, b.w, 124, 12);
        ctx.fillStyle = isLast ? hexToRgba(phosphor, 0.22) : "rgba(3, 16, 8, 0.92)";
        ctx.fill();
        drawGlowStroke(
          ctx,
          () => {
            drawRoundedRectPath(ctx, b.x, nodesY - 62, b.w, 124, 12);
          },
          {
            color: isLast ? "#ecfdf5" : bright,
            glowColor: phosphor,
            lineWidth: isLast ? 3.2 : 2.4,
            glowWidth: isLast ? 12 : 8,
            glowAlpha: 0.30,
          }
        );

        ctx.font = `700 18px ${MONO_FONT}`;
        ctx.fillStyle = hexToRgba(bright, 0.72);
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText(b.sub, b.x + b.w * 0.5, nodesY - 26);

        ctx.font = `800 ${isLast ? 34 : 26}px ${MONO_FONT}`;
        ctx.fillStyle = "#ecfdf5";
        ctx.fillText(b.label, b.x + b.w * 0.5, nodesY + 18);
        ctx.restore();
      });

      // 5. Bloque tipográfico inferior: conversión de binario a lenguaje humano
      const plateP = easeOutCubic(clamp01((p - 0.58) / 0.22));
      ctx.save();
      ctx.globalAlpha = plateP;
      const plX = frameX + 44;
      const plY = frameY + 960;
      const plW = frameW - 88;
      const plH = 205;

      ctx.beginPath();
      drawRoundedRectPath(ctx, plX, plY, plW, plH, 12);
      ctx.fillStyle = "rgba(1, 9, 5, 0.90)";
      ctx.fill();
      ctx.strokeStyle = hexToRgba(phosphor, 0.52);
      ctx.lineWidth = 2;
      ctx.stroke();

      const binShift = Math.floor(localT * 6) % 2 === 0 ? "01001100 01101111" : "01000011 01001111";
      ctx.font = `700 23px ${MONO_FONT}`;
      ctx.fillStyle = hexToRgba(bright, 0.90);
      ctx.textAlign = "center";
      ctx.fillText(`${binShift}   ===>   ADD · MOVE · COMPUTE`, width * 0.5, plY + 52);

      // Dividir leyenda en dos líneas equilibradas si supera 30 caracteres
      const words = leyenda.split(" ");
      let lineA = "";
      let lineB = "";
      for (const w of words) {
        if ((lineA + " " + w).trim().length <= 28) lineA = (lineA + " " + w).trim();
        else lineB = (lineB + " " + w).trim();
      }
      ctx.font = `800 30px ${MONO_FONT}`;
      ctx.fillStyle = "#dcfce7";
      ctx.fillText(lineA, width * 0.5, plY + 114);
      if (lineB) {
        ctx.fillStyle = bright;
        ctx.fillText(lineB, width * 0.5, plY + 158);
      }
      ctx.restore();

      ctx.restore();
    }
  );
}
