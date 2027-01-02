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

/**
 * Cierre minimalista retro-terminal: "¿Aprenderías COBOL?" escribiéndose
 * con un cursor de bloque verde parpadeando de forma nítida.
 */
export function createScene(params = {}, _getTexture, viewport = { width: 1080, height: 1920 }) {
  const prompt = String(params.prompt || "C:\\LEGACY>");
  const pregunta = String(params.pregunta || "¿Aprenderías COBOL?");
  const subtexto = String(params.subtexto || "COMENTA SÍ O NO");
  const cursorHz = Number(params.cursor_parpadeo_hz ?? 2.0);
  const phosphor = params.color_fosforo || "#22c55e";
  const bright = params.color_brillo || "#86efac";
  const bg = params.color_fondo || "#030805";

  // Separar en 2 líneas naturales ("¿Aprenderías" / "COBOL?") para impacto máximo en vertical
  const words = pregunta.trim().split(/\s+/);
  const line1 = words.length > 1 ? words.slice(0, -1).join(" ") : pregunta;
  const line2 = words.length > 1 ? words[words.length - 1] : "";

  return createTerminalCanvasScene(
    { width: viewport.width, height: viewport.height, scanlineStrength: 0.085, bloomStrength: 0.45 },
    (ctx, width, height, localT, dur) => {
      drawTerminalBackdrop(ctx, width, height, localT, {
        bg,
        phosphor,
        bright,
        statusLeft: "SYS://SESSION_PROMPT",
        statusRight: "AWAITING INPUT...",
      });

      const p = clamp01(localT / dur);

      const winX = 68;
      const winY = 230;
      const winW = width - 136;
      const winH = 1160;
      drawTerminalWindow(ctx, winX, winY, winW, winH, "TERMINAL // LEGACY_ENCUESTA.CBL", {
        phosphor,
        bright,
        headerH: 60,
        bgAlpha: 0.92,
      });

      // 1. Comando inicial arriba
      const cmdFull = `${prompt} RUN ENCUESTA.CBL`;
      const cmdProg = clamp01(p / 0.16);
      const cmdShown = cmdFull.slice(0, Math.floor(cmdProg * cmdFull.length));

      ctx.font = `700 28px ${MONO_FONT}`;
      ctx.fillStyle = bright;
      ctx.textAlign = "left";
      ctx.textBaseline = "middle";
      ctx.fillText(cmdShown, winX + 42, winY + 132);

      if (p > 0.15) {
        ctx.font = `700 24px ${MONO_FONT}`;
        ctx.fillStyle = hexToRgba(phosphor, 0.82);
        ctx.fillText("> EXPERTOS DISPONIBLES: EN DESCENSO", winX + 42, winY + 188);
        ctx.fillText("> SISTEMAS ACTIVOS    : CRÍTICOS 24/7", winX + 42, winY + 232);
      }

      // Separador sutil
      ctx.strokeStyle = hexToRgba(phosphor, 0.35);
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(winX + 42, winY + 286);
      ctx.lineTo(winX + winW - 42, winY + 286);
      ctx.stroke();

      // 2. Pregunta gigante "¿Aprenderías / COBOL?" escribiéndose + cursor bloque parpadeando
      const totalChars = line1.length + line2.length;
      const typeP = clamp01((p - 0.12) / 0.34);
      const shownChars = Math.floor(typeP * totalChars);

      const vis1 = line1.slice(0, Math.min(line1.length, shownChars));
      const vis2 = shownChars > line1.length ? line2.slice(0, shownChars - line1.length) : "";

      const font1 = `800 84px ${MONO_FONT}`;
      const font2 = `800 132px ${MONO_FONT}`;
      const y1 = winY + 468;
      const y2 = winY + 622;

      if (vis1) {
        drawGlowText(ctx, vis1, width * 0.5, y1, {
          font: font1,
          color: "#dcfce7",
          glowColor: phosphor,
          glowWidth: 16,
          glowAlpha: 0.34,
        });
      }

      if (vis2) {
        drawGlowText(ctx, vis2, width * 0.5 - 38, y2, {
          font: font2,
          color: "#4ade80",
          glowColor: phosphor,
          glowWidth: 22,
          glowAlpha: 0.44,
        });
      }

      // Cursor bloque verde parpadeando de forma inconfundible
      const typingDone = shownChars >= totalChars;
      const cursorVisible = !typingDone ? true : Math.floor(localT * cursorHz * 2) % 2 === 0;

      if (p >= 0.13 && cursorVisible) {
        let cx;
        let cy;
        let cw;
        let ch;
        if (shownChars <= line1.length) {
          ctx.font = font1;
          const w1 = ctx.measureText(vis1).width;
          cx = width * 0.5 + w1 * 0.5 + 14;
          cy = y1 - 44;
          cw = 44;
          ch = 84;
        } else {
          ctx.font = font2;
          const w2 = ctx.measureText(vis2).width;
          cx = width * 0.5 - 38 + w2 * 0.5 + 16;
          cy = y2 - 64;
          cw = 62;
          ch = 118;
        }
        ctx.fillStyle = "#4ade80";
        ctx.fillRect(cx, cy, cw, ch);
        drawGlowStroke(
          ctx,
          () => {
            ctx.rect(cx, cy, cw, ch);
          },
          { color: "#ecfdf5", glowColor: phosphor, lineWidth: 2.5, glowWidth: 14, glowAlpha: 0.42 }
        );
      }

      // 3. Prompt interactivo inferior (fade-in tras completar la pregunta)
      const ctaAlpha = easeOutCubic(clamp01((p - 0.58) / 0.18));
      ctx.save();
      ctx.globalAlpha = ctaAlpha;

      const pillX = winX + 86;
      const pillY = winY + 835;
      const pillW = winW - 172;
      const pillH = 114;

      ctx.beginPath();
      drawRoundedRectPath(ctx, pillX, pillY, pillW, pillH, 14);
      ctx.fillStyle = hexToRgba(phosphor, 0.14);
      ctx.fill();
      drawGlowStroke(
        ctx,
        () => {
          drawRoundedRectPath(ctx, pillX, pillY, pillW, pillH, 14);
        },
        { color: bright, glowColor: phosphor, lineWidth: 2.6, glowWidth: 10, glowAlpha: 0.28 }
      );

      ctx.font = `800 36px ${MONO_FONT}`;
      ctx.fillStyle = "#ecfdf5";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText("> [S] SÍ   /   [N] NO", width * 0.5, pillY + 58);

      ctx.font = `700 25px ${MONO_FONT}`;
      ctx.fillStyle = bright;
      ctx.fillText(subtexto, width * 0.5, winY + 1018);
      ctx.restore();
    }
  );
}
