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

/**
 * Metáfora visual: un bloque antiguo inamovible ("COBOL · 1959") sosteniendo
 * una torre moderna de capas apiladas que tambalea con física oscilatoria.
 */
export function createScene(params = {}, _getTexture, viewport = { width: 1080, height: 1920 }) {
  const bloqueBase = String(params.bloque_base || "COBOL · 1959");
  const capas = Array.isArray(params.capas_torre) && params.capas_torre.length
    ? params.capas_torre
    : ["CORE BATCH", "APIs REST", "NUBE / CLOUD", "PAGOS 24/7", "APPS MÓVILES"];
  const amplitud = Number(params.amplitud_tambaleo ?? 1.0);
  const phosphor = params.color_fosforo || "#22c55e";
  const bright = params.color_brillo || "#86efac";
  const bg = params.color_fondo || "#030805";

  return createTerminalCanvasScene(
    { width: viewport.width, height: viewport.height, scanlineStrength: 0.08, bloomStrength: 0.42 },
    (ctx, width, height, localT, dur) => {
      drawTerminalBackdrop(ctx, width, height, localT, {
        bg,
        phosphor,
        bright,
        statusLeft: "SYS://STACK_BALANCE",
        statusRight: "WARNING: LEGACY DEPENDENCY",
        gridStep: 60,
        gridAlpha: 0.065,
      });

      const p = clamp01(localT / dur);
      const centerX = width * 0.5;
      const groundY = 1396;

      // Encabezado superior con alerta de tambaleo
      const wobblePhase = Math.sin(localT * 2.85) + 0.28 * Math.sin(localT * 6.4 + 0.6);
      const warnBlink = Math.abs(wobblePhase) > 0.72 && Math.floor(localT * 8) % 2 === 0;
      ctx.font = `700 24px ${MONO_FONT}`;
      ctx.fillStyle = warnBlink ? "#ecfdf5" : bright;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(
        warnBlink ? "[!] ALTA CARGA SOBRE EL NÚCLEO LEGADO" : "> ARQUITECTURA MODERNA SOBRE BLOQUE ANTIGUO",
        centerX,
        208
      );

      // Línea base del suelo con marcas de regla
      ctx.strokeStyle = hexToRgba(phosphor, 0.55);
      ctx.lineWidth = 2.5;
      ctx.beginPath();
      ctx.moveTo(92, groundY);
      ctx.lineTo(width - 92, groundY);
      ctx.stroke();
      for (let tx = 110; tx <= width - 110; tx += 36) {
        ctx.beginPath();
        ctx.moveTo(tx, groundY);
        ctx.lineTo(tx, groundY + (tx % 72 === 0 ? 14 : 7));
        ctx.stroke();
      }

      // 1. BLOQUE ANTIGUO EN LA BASE (totalmente inmóvil, macizo y remachado)
      const baseW = 368;
      const baseH = 212;
      const baseX = centerX - baseW * 0.5;
      const baseY = groundY - baseH;

      ctx.save();
      ctx.beginPath();
      drawRoundedRectPath(ctx, baseX, baseY, baseW, baseH, 8);
      ctx.fillStyle = "rgba(3, 20, 10, 0.96)";
      ctx.fill();

      // Trama diagonal pesada de bloque industrial antiguo
      ctx.save();
      ctx.beginPath();
      drawRoundedRectPath(ctx, baseX + 6, baseY + 6, baseW - 12, baseH - 12, 6);
      ctx.clip();
      ctx.strokeStyle = hexToRgba(phosphor, 0.16);
      ctx.lineWidth = 2;
      for (let d = -baseH; d < baseW + baseH; d += 26) {
        ctx.beginPath();
        ctx.moveTo(baseX + d, baseY);
        ctx.lineTo(baseX + d - baseH, baseY + baseH);
        ctx.stroke();
      }
      ctx.restore();

      // Doble borde macizo del bloque antiguo
      drawGlowStroke(
        ctx,
        () => {
          drawRoundedRectPath(ctx, baseX, baseY, baseW, baseH, 8);
        },
        { color: "#ecfdf5", glowColor: phosphor, lineWidth: 4.2, glowWidth: 14, glowAlpha: 0.36 }
      );
      ctx.strokeStyle = hexToRgba(bright, 0.65);
      ctx.lineWidth = 2;
      ctx.strokeRect(baseX + 12, baseY + 12, baseW - 24, baseH - 24);

      // 4 remaches metálicos en las esquinas
      [
        [baseX + 26, baseY + 26],
        [baseX + baseW - 26, baseY + 26],
        [baseX + 26, baseY + baseH - 26],
        [baseX + baseW - 26, baseY + baseH - 26],
      ].forEach(([rx, ry]) => {
        ctx.beginPath();
        ctx.arc(rx, ry, 6, 0, Math.PI * 2);
        ctx.fillStyle = bright;
        ctx.fill();
      });

      const baseParts = bloqueBase.split("·").map((s) => s.trim());
      drawGlowText(ctx, baseParts[0] || "COBOL", centerX, baseY + 84, {
        font: `800 62px ${MONO_FONT}`,
        color: "#ecfdf5",
        glowColor: phosphor,
        glowWidth: 14,
        glowAlpha: 0.38,
      });
      ctx.font = `700 24px ${MONO_FONT}`;
      ctx.fillStyle = bright;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(`BLOQUE BASE · ${baseParts[1] || "1959"}`, centerX, baseY + 150);
      ctx.restore();

      // Punto de apoyo angosto entre el bloque antiguo y la torre moderna
      const pivotY = baseY;
      ctx.fillStyle = "#4ade80";
      ctx.fillRect(centerX - 66, pivotY - 12, 132, 12);

      // Líneas de tensión mecánica en el punto de apoyo
      const stressMag = Math.abs(wobblePhase);
      for (let side of [-1, 1]) {
        const activeSide = (side < 0 && wobblePhase < 0) || (side > 0 && wobblePhase > 0);
        const alpha = activeSide ? 0.45 + 0.55 * clamp01(stressMag) : 0.16;
        ctx.strokeStyle = hexToRgba("#dcfce7", alpha);
        ctx.lineWidth = 2.6;
        for (let k = 0; k < 3; k++) {
          const sx = centerX + side * (115 + k * 24);
          const sy = pivotY - 14 - k * 14;
          ctx.beginPath();
          ctx.moveTo(sx, sy);
          ctx.lineTo(sx + side * 26, sy - 10);
          ctx.stroke();
        }
      }

      // 2. TORRE MODERNA TAMBALEANDO ENCADENADA ENCIMA DEL BLOQUE BASE
      // Cada bloque pivota sobre el anterior con oscilación creciente hacia arriba
      const ramp = 0.55 + 0.45 * easeOutCubic(clamp01(localT / 1.2));
      const tierH = 132;
      const tierGap = 14;
      const tierWidths = [410, 444, 466, 440, 484];
      const tierOffsets = [-12, 18, -16, 14, -8];

      ctx.save();
      ctx.translate(centerX, pivotY - 12);

      capas.forEach((label, idx) => {
        const w = tierWidths[idx % tierWidths.length];
        const xOff = tierOffsets[idx % tierOffsets.length];
        const tierAngle =
          (Math.sin(localT * 2.85 - idx * 0.34) * (0.036 + idx * 0.008) +
            Math.sin(localT * 6.4 - idx * 0.5) * (0.008 + idx * 0.0025)) *
          amplitud *
          ramp;

        ctx.rotate(tierAngle);

        // Dibujar bloque moderno (ligeramente más ancho y aireado que la base)
        const bx = -w * 0.5 + xOff;
        const by = -tierH;
        const isTop = idx === capas.length - 1;

        ctx.beginPath();
        drawRoundedRectPath(ctx, bx, by, w, tierH, 12);
        ctx.fillStyle = isTop ? "rgba(6, 26, 14, 0.94)" : "rgba(2, 13, 7, 0.92)";
        ctx.fill();

        drawGlowStroke(
          ctx,
          () => {
            drawRoundedRectPath(ctx, bx, by, w, tierH, 12);
          },
          {
            color: isTop ? "#dcfce7" : hexToRgba(bright, 0.80),
            glowColor: phosphor,
            lineWidth: isTop ? 3.2 : 2.4,
            glowWidth: isTop ? 12 : 8,
            glowAlpha: isTop ? 0.32 : 0.22,
          }
        );

        // Detalles internos de tarjeta moderna (micro-ventanas / barras)
        ctx.fillStyle = hexToRgba(phosphor, 0.22);
        ctx.fillRect(bx + 18, by + 18, 12, tierH - 36);

        ctx.font = `700 18px ${MONO_FONT}`;
        ctx.fillStyle = hexToRgba(bright, 0.72);
        ctx.textAlign = "left";
        ctx.textBaseline = "middle";
        ctx.fillText(`CAPA 0${idx + 1}`, bx + 44, by + 36);

        ctx.font = `800 36px ${MONO_FONT}`;
        ctx.fillStyle = "#ecfdf5";
        ctx.fillText(label, bx + 44, by + 84);

        // Indicador de inclinación en cada capa
        const deg = (tierAngle * 180) / Math.PI;
        ctx.font = `700 20px ${MONO_FONT}`;
        ctx.fillStyle = Math.abs(deg) > 2.2 ? "#ecfdf5" : hexToRgba(phosphor, 0.80);
        ctx.textAlign = "right";
        ctx.fillText(`${deg >= 0 ? "+" : ""}${deg.toFixed(1)}°`, bx + w - 22, by + 36);

        // Desplazar pivote hacia la parte superior de esta capa para la siguiente
        ctx.translate(xOff * 0.45, -(tierH + tierGap));
      });
      ctx.restore();

      // Indicador visual de péndulo / balanceo abajo del suelo (bien sobre subtítulos)
      const gaugeW = 460;
      const gaugeY = 1440;
      ctx.strokeStyle = hexToRgba(phosphor, 0.45);
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(centerX - gaugeW * 0.5, gaugeY);
      ctx.lineTo(centerX + gaugeW * 0.5, gaugeY);
      ctx.stroke();

      const needleX = centerX + clamp01((wobblePhase + 1.3) / 2.6) * gaugeW - gaugeW * 0.5;
      ctx.fillStyle = "#4ade80";
      ctx.beginPath();
      ctx.arc(needleX, gaugeY, 8, 0, Math.PI * 2);
      ctx.fill();
    }
  );
}
