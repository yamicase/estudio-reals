import {
  MONO_FONT,
  clamp01,
  createTerminalCanvasScene,
  drawGlowStroke,
  drawGlowText,
  drawRoundedRectPath,
  drawTerminalBackdrop,
  drawTerminalWindow,
  easeOutCubic,
  hexToRgba,
} from "../terminal_helpers.js";

export function createScene(params = {}, _getTexture, viewport = { width: 1080, height: 1920 }) {
  const header = String(params.archivo_header || "NOMINA.CBL — PROCEDURE DIVISION");
  const prevLines = Array.isArray(params.lineas_previas) && params.lineas_previas.length
    ? params.lineas_previas
    : [
        "000100 IDENTIFICATION DIVISION.",
        "000200 PROGRAM-ID. CALC-NOMINA.",
        "000300 PROCEDURE DIVISION.",
      ];
  const mainLine = String(params.linea_principal || "ADD SALARIO TO TOTAL.");
  const phosphor = params.color_fosforo || "#22c55e";
  const bright = params.color_brillo || "#86efac";
  const bg = params.color_fondo || "#030805";

  const prevFullLen = prevLines.reduce((acc, l) => acc + l.length, 0);

  return createTerminalCanvasScene(
    { width: viewport.width, height: viewport.height, scanlineStrength: 0.085, bloomStrength: 0.42 },
    (ctx, width, height, localT, dur) => {
      drawTerminalBackdrop(ctx, width, height, localT, {
        bg,
        phosphor,
        bright,
        statusLeft: "SYS://COBOL_EDITOR",
        statusRight: "FIXED-DECIMAL // OK",
      });

      const winX = 68;
      const winY = 215;
      const winW = width - 136;
      const winH = 1190;
      drawTerminalWindow(ctx, winX, winY, winW, winH, header, {
        phosphor,
        bright,
        headerH: 60,
        bgAlpha: 0.92,
      });

      const p = clamp01(localT / dur);

      // Fase 1 (0.01..0.20): escribir líneas previas de división COBOL
      const prevProg = clamp01((p - 0.01) / 0.19);
      let charsLeft = Math.floor(prevProg * prevFullLen);
      let cursorLineIdx = -1;
      let cursorX = winX + 42;
      let cursorY = winY + 122;

      ctx.save();
      ctx.font = `700 28px ${MONO_FONT}`;
      ctx.textAlign = "left";
      ctx.textBaseline = "middle";
      prevLines.forEach((line, idx) => {
        const ly = winY + 122 + idx * 62;
        const take = Math.max(0, Math.min(line.length, charsLeft));
        const visible = line.slice(0, take);
        charsLeft -= line.length;

        // Número de línea más tenue + código más brillante
        const numPart = visible.slice(0, Math.min(6, visible.length));
        const codePart = visible.slice(6);
        ctx.fillStyle = hexToRgba(phosphor, 0.56);
        ctx.fillText(numPart, winX + 36, ly);
        const numW = ctx.measureText("000100").width;
        ctx.fillStyle = hexToRgba(bright, 0.88);
        ctx.fillText(codePart, winX + 36 + numW, ly);

        if (prevProg < 1 && take < line.length && cursorLineIdx === -1) {
          cursorLineIdx = idx;
          cursorX = winX + 36 + ctx.measureText(visible).width + 4;
          cursorY = ly;
        }
      });

      // Fase 2 (0.18..0.54): banda destacada escribiendo "ADD SALARIO TO TOTAL." gigante sincronizado con la voz
      const mainProg = clamp01((p - 0.18) / 0.36);
      const mainChars = Math.floor(mainProg * mainLine.length);
      const mainVisible = mainLine.slice(0, mainChars);

      const boxX = winX + 30;
      const boxY = winY + 345;
      const boxW = winW - 60;
      const boxH = 260;

      const boxAlpha = easeOutCubic(clamp01((p - 0.12) / 0.12));
      ctx.save();
      ctx.globalAlpha = boxAlpha;
      ctx.beginPath();
      drawRoundedRectPath(ctx, boxX, boxY, boxW, boxH, 14);
      ctx.fillStyle = hexToRgba(phosphor, 0.12);
      ctx.fill();
      drawGlowStroke(
        ctx,
        () => {
          drawRoundedRectPath(ctx, boxX, boxY, boxW, boxH, 14);
        },
        { color: bright, glowColor: phosphor, lineWidth: 2.8, glowWidth: 11, glowAlpha: 0.30 }
      );

      // Barra lateral luminosa izquierda
      ctx.fillStyle = "#4ade80";
      ctx.fillRect(boxX + 4, boxY + 14, 8, boxH - 28);

      // Cabecera de línea
      ctx.font = `700 22px ${MONO_FONT}`;
      ctx.fillStyle = hexToRgba(bright, 0.82);
      ctx.textAlign = "left";
      ctx.fillText("LINEA 000400  //  INSTRUCCIÓN LEGIBLE", boxX + 34, boxY + 46);

      // Código principal escribiéndose letra a letra en grande
      const mainFont = `800 56px ${MONO_FONT}`;
      const codeY = boxY + 150;
      const codeStartX = boxX + 36;

      drawGlowText(ctx, mainVisible, codeStartX, codeY, {
        font: mainFont,
        color: "#ecfdf5",
        glowColor: phosphor,
        align: "left",
        baseline: "middle",
        glowWidth: 16,
        glowAlpha: 0.38,
      });

      // Cursor bloque verde siguiendo la escritura o parpadeando al final
      ctx.font = mainFont;
      const typedW = ctx.measureText(mainVisible).width;
      const blink = mainProg < 1 ? true : Math.floor(localT * 4.5) % 2 === 0;
      if (p >= 0.17 && blink) {
        ctx.fillStyle = "#4ade80";
        ctx.fillRect(codeStartX + typedW + 8, codeY - 34, 30, 66);
      }

      // Etiqueta de sintaxis debajo
      if (mainProg > 0.85) {
        ctx.font = `700 21px ${MONO_FONT}`;
        ctx.fillStyle = hexToRgba(phosphor, 0.90);
        ctx.fillText("✓ SINTAXIS TIPO INGLÉS · CERO SÍMBOLOS CRÍPTICOS", boxX + 36, boxY + 224);
      }
      ctx.restore();

      // Cursor en fase 1 mientras se escriben las líneas previas
      if (cursorLineIdx !== -1 && p < 0.18) {
        ctx.fillStyle = bright;
        ctx.fillRect(cursorX, cursorY - 16, 16, 32);
      }

      // Fase 3 (0.54..0.82): monitor de ejecución decimal exacta en la parte inferior de la ventana
      const execP = easeOutCubic(clamp01((p - 0.54) / 0.24));
      const resX = winX + 30;
      const resY = winY + 665;
      const resW = winW - 60;
      const resH = 475;

      ctx.save();
      ctx.globalAlpha = 0.22 + 0.78 * execP;
      ctx.beginPath();
      drawRoundedRectPath(ctx, resX, resY, resW, resH, 14);
      ctx.fillStyle = "rgba(1, 8, 4, 0.92)";
      ctx.fill();
      ctx.strokeStyle = hexToRgba(phosphor, 0.52);
      ctx.lineWidth = 2;
      ctx.stroke();

      ctx.font = `700 24px ${MONO_FONT}`;
      ctx.fillStyle = bright;
      ctx.textAlign = "left";
      ctx.fillText("> EJECUCIÓN EN MEMORIA (ARITMÉTICA DECIMAL FIJA)", resX + 28, resY + 46);

      // Filas de registros
      const baseTotal = 18320.50;
      const salario = 2450.00;
      const shownTotal = baseTotal + salario * execP;

      const rows = [
        ["SALARIO  PIC 9(6)V99", "  2,450.00", bright],
        ["TOTAL    ANTERIOR   ", " 18,320.50", hexToRgba("#dcfce7", 0.80)],
      ];
      ctx.font = `700 30px ${MONO_FONT}`;
      rows.forEach(([label, val, col], idx) => {
        const ry = resY + 126 + idx * 68;
        ctx.fillStyle = hexToRgba(phosphor, 0.85);
        ctx.textAlign = "left";
        ctx.fillText(label, resX + 32, ry);
        ctx.fillStyle = col;
        ctx.textAlign = "right";
        ctx.fillText(val, resX + resW - 32, ry);
      });

      // Línea de suma
      ctx.strokeStyle = hexToRgba(bright, 0.55);
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(resX + 32, resY + 242);
      ctx.lineTo(resX + resW - 32, resY + 242);
      ctx.stroke();

      // Resultado acumulado en tiempo real
      ctx.font = `800 38px ${MONO_FONT}`;
      ctx.fillStyle = bright;
      ctx.textAlign = "left";
      ctx.fillText("NUEVO TOTAL", resX + 32, resY + 306);

      const formattedTotal = shownTotal.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
      drawGlowText(ctx, formattedTotal, resX + resW - 32, resY + 306, {
        font: `800 46px ${MONO_FONT}`,
        color: "#ecfdf5",
        glowColor: phosphor,
        align: "right",
        glowWidth: 12,
        glowAlpha: 0.36,
      });

      // Sello de precisión
      ctx.beginPath();
      drawRoundedRectPath(ctx, resX + 32, resY + 382, resW - 64, 58, 10);
      ctx.fillStyle = hexToRgba(phosphor, execP > 0.85 ? 0.22 : 0.08);
      ctx.fill();
      ctx.strokeStyle = hexToRgba(bright, execP > 0.85 ? 0.85 : 0.35);
      ctx.lineWidth = 2;
      ctx.stroke();

      ctx.font = `700 24px ${MONO_FONT}`;
      ctx.fillStyle = execP > 0.85 ? "#ecfdf5" : hexToRgba(bright, 0.65);
      ctx.textAlign = "center";
      ctx.fillText(
        execP > 0.85 ? "[OK] PRECISIÓN FINANCIERA · 0 ERRORES DE REDONDEO" : "[...] CALCULANDO REGISTRO DECIMAL...",
        resX + resW * 0.5,
        resY + 412
      );
      ctx.restore();

      ctx.restore();
    }
  );
}
