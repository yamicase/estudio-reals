import { mulberry32 } from "../helpers.js";
import {
  MONO_FONT,
  clamp01,
  createTerminalCanvasScene,
  drawGlowStroke,
  drawGlowText,
  drawRoundedRectPath,
  drawTerminalBackdrop,
  easeOutBack,
  easeOutCubic,
  hexToRgba,
} from "../terminal_helpers.js";

export function createScene(params = {}, _getTexture, viewport = { width: 1080, height: 1920 }) {
  const cifra = String(params.cifra_gigante || "+60 AÑOS");
  const etiquetaSup = String(params.etiqueta_superior || "SYS://GLOBAL_FINANCE_CORE");
  const subtituloHero = String(params.subtitulo_hero || "MOVIENDO EL DINERO DEL MUNDO");
  const simbolos = Array.isArray(params.simbolos_flujo) && params.simbolos_flujo.length ? params.simbolos_flujo : ["$", "€", "¥", "01", "TX"];
  const phosphor = params.color_fosforo || "#22c55e";
  const bright = params.color_brillo || "#86efac";
  const bg = params.color_fondo || "#030805";
  const impulsoInicial = params.impulso_inicial !== false;
  const seed = Number(params.semilla || 195901);

  const rand = mulberry32(seed);

  // Columnas de flujo binario/financiero en segundo plano
  const streams = Array.from({ length: 16 }, (_, idx) => ({
    x: 68 + idx * 62 + (rand() - 0.5) * 18,
    speed: 170 + rand() * 230,
    phase: rand() * 1920,
    alpha: 0.12 + rand() * 0.16,
    tokens: Array.from({ length: 12 }, () => {
      const pick = rand();
      if (pick < 0.35) return `$${(Math.floor(rand() * 900) + 100).toString()}`;
      if (pick < 0.65) return `${Math.floor(rand() * 2)}${Math.floor(rand() * 2)}${Math.floor(rand() * 2)}${Math.floor(rand() * 2)}`;
      return `TX${Math.floor(rand() * 90 + 10)}`;
    }),
  }));

  // 34 monedas digitales vectoriales en 3 planos de profundidad
  const coins = Array.from({ length: 34 }, (_, i) => {
    const lane = i % 7;
    const layer = i < 11 ? 0 : i < 23 ? 1 : 2; // 0=fondo, 1=medio, 2=frente
    const radius = layer === 0 ? 32 : layer === 1 ? 44 : 58;
    const baseX = 96 + lane * 148 + (rand() - 0.5) * 56;
    return {
      baseX,
      yOffset: (i * 63 + rand() * 80) % 2150,
      speedY: (layer === 0 ? 190 : layer === 1 ? 285 : 395) * (0.88 + rand() * 0.28),
      swayAmp: 12 + rand() * 22,
      swayFreq: 1.1 + rand() * 1.4,
      spinSpeed: (2.2 + rand() * 2.6) * (rand() > 0.5 ? 1 : -1),
      spinPhase: rand() * Math.PI * 2,
      radius,
      layer,
      symbol: simbolos[i % simbolos.length],
    };
  });

  function drawDigitalCoin(ctx, coin, x, y, localT) {
    const spin = Math.cos(localT * coin.spinSpeed + coin.spinPhase);
    const scaleX = Math.max(0.20, Math.abs(spin));
    const r = coin.radius;
    const alpha = coin.layer === 0 ? 0.50 : coin.layer === 1 ? 0.80 : 0.98;

    ctx.save();
    ctx.translate(x, y);
    ctx.scale(scaleX, 1);

    // Relleno oscuro CRT para legibilidad sobre el flujo
    ctx.beginPath();
    ctx.arc(0, 0, r, 0, Math.PI * 2);
    ctx.fillStyle = `rgba(3, 14, 7, ${0.78 * alpha})`;
    ctx.fill();

    // Borde exterior con brillo
    drawGlowStroke(
      ctx,
      () => {
        ctx.arc(0, 0, r, 0, Math.PI * 2);
      },
      {
        color: hexToRgba(bright, alpha),
        glowColor: phosphor,
        lineWidth: coin.layer === 2 ? 3.2 : 2.2,
        glowWidth: coin.layer === 2 ? 10 : 6,
        glowAlpha: 0.26 * alpha,
      }
    );

    // Aro interno discontinuo
    ctx.save();
    ctx.setLineDash([7, 5]);
    ctx.strokeStyle = hexToRgba(phosphor, 0.72 * alpha);
    ctx.lineWidth = 1.8;
    ctx.beginPath();
    ctx.arc(0, 0, r * 0.76, 0, Math.PI * 2);
    ctx.stroke();
    ctx.restore();

    // Símbolo central
    const fSize = Math.round(r * (coin.symbol.length > 1 ? 0.66 : 0.95));
    ctx.font = `800 ${fSize}px ${MONO_FONT}`;
    ctx.fillStyle = hexToRgba("#dcfce7", alpha);
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(coin.symbol, 0, 2);
    ctx.restore();
  }

  return createTerminalCanvasScene(
    { width: viewport.width, height: viewport.height, scanlineStrength: 0.08, bloomStrength: 0.44 },
    (ctx, width, height, localT, dur) => {
      drawTerminalBackdrop(ctx, width, height, localT, {
        bg,
        phosphor,
        bright,
        statusLeft: etiquetaSup,
        statusRight: "UPTIME: >60 YRS",
        gridStep: 68,
        gridAlpha: 0.065,
      });

      // 1. Columnas de datos financieros cayendo en fondo
      ctx.save();
      ctx.font = `600 20px ${MONO_FONT}`;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      for (const st of streams) {
        for (let k = 0; k < st.tokens.length; k++) {
          const y = ((st.phase + k * 165 + localT * st.speed) % (height + 160)) - 80;
          ctx.fillStyle = hexToRgba(phosphor, st.alpha * (0.65 + 0.35 * Math.sin(localT * 3 + k)));
          ctx.fillText(st.tokens[k], st.x, y);
        }
      }
      ctx.restore();

      // 2. Monedas de capa trasera y media (detrás del titular gigante)
      const boost = impulsoInicial ? 1.0 + 0.85 * Math.pow(1 - clamp01(localT / 0.85), 2) : 1.0;
      for (const c of coins) {
        if (c.layer === 2) continue;
        const y = ((c.yOffset + localT * c.speedY * boost) % (height + 220)) - 110;
        const x = c.baseX + Math.sin(localT * c.swayFreq + c.spinPhase) * c.swayAmp;
        drawDigitalCoin(ctx, c, x, y, localT);
      }

      // 3. Monedas frontales que rodean los laterales sin tapar el texto central
      for (const c of coins) {
        if (c.layer !== 2) continue;
        const y = ((c.yOffset + localT * c.speedY * boost) % (height + 220)) - 110;
        let x = c.baseX + Math.sin(localT * c.swayFreq + c.spinPhase) * c.swayAmp;
        // Desviar ligeramente del centro del titular hero para máxima legibilidad
        if (y > 460 && y < 930 && Math.abs(x - width * 0.5) < 335) {
          x = x < width * 0.5 ? 115 : width - 115;
        }
        drawDigitalCoin(ctx, c, x, y, localT);
      }

      // 4. Panel central con contraste sutil y titular gigante "+60 AÑOS"
      const enter = impulsoInicial ? easeOutBack(clamp01(localT / 0.48)) : 1.0;
      const heroScale = impulsoInicial ? 1.24 - 0.24 * clamp01(enter) + 0.015 * Math.sin(localT * 2.2) : 1.0;
      const heroAlpha = impulsoInicial ? easeOutCubic(clamp01(localT / 0.22)) : 1.0;

      ctx.save();
      ctx.globalAlpha = heroAlpha;
      ctx.translate(width * 0.5, 680);
      ctx.scale(heroScale, heroScale);

      // Respaldo oscuro translúcido para que "+60 AÑOS" reviente en contraste
      ctx.beginPath();
      drawRoundedRectPath(ctx, -455, -215, 910, 410, 22);
      ctx.fillStyle = "rgba(2, 10, 5, 0.84)";
      ctx.fill();

      drawGlowStroke(
        ctx,
        () => {
          drawRoundedRectPath(ctx, -455, -215, 910, 410, 22);
        },
        {
          color: hexToRgba(bright, 0.72),
          glowColor: phosphor,
          lineWidth: 2.6,
          glowWidth: 12,
          glowAlpha: 0.28,
        }
      );

      // Micro-etiqueta superior del gancho
      ctx.font = `700 26px ${MONO_FONT}`;
      ctx.fillStyle = bright;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText("> ACTIVO EN PRODUCCIÓN", 0, -148);

      // Cifra gigante "+60 AÑOS"
      drawGlowText(ctx, cifra, 0, -10, {
        font: `800 176px ${MONO_FONT}`,
        color: "#ecfdf5",
        glowColor: phosphor,
        glowWidth: 22,
        glowAlpha: 0.42,
      });

      // Línea separadora luminosa
      ctx.strokeStyle = hexToRgba(bright, 0.52);
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(-360, 96);
      ctx.lineTo(360, 96);
      ctx.stroke();

      // Subtítulo claro del gancho
      drawGlowText(ctx, subtituloHero, 0, 146, {
        font: `700 32px ${MONO_FONT}`,
        color: bright,
        glowColor: phosphor,
        glowWidth: 8,
        glowAlpha: 0.24,
      });
      ctx.restore();

      // 5. Monitor de flujo financiero vivo (y = 1130..1365, bien encima de los subtítulos)
      const panelX = 96;
      const panelY = 1130;
      const panelW = width - 192;
      const panelH = 225;

      ctx.save();
      ctx.beginPath();
      drawRoundedRectPath(ctx, panelX, panelY, panelW, panelH, 14);
      ctx.fillStyle = "rgba(2, 10, 5, 0.86)";
      ctx.fill();
      ctx.strokeStyle = hexToRgba(phosphor, 0.55);
      ctx.lineWidth = 2;
      ctx.stroke();

      ctx.font = `700 22px ${MONO_FONT}`;
      ctx.fillStyle = bright;
      ctx.textAlign = "left";
      ctx.textBaseline = "middle";
      ctx.fillText("FLUJO FINANCIERO GLOBAL // EN TIEMPO REAL", panelX + 26, panelY + 34);

      const txCount = Math.floor(1420000 + localT * 48317).toLocaleString("en-US");
      ctx.textAlign = "right";
      ctx.fillStyle = "#dcfce7";
      ctx.fillText(`TX: ${txCount}`, panelX + panelW - 26, panelY + 34);

      // Barras animadas de transacciones
      const bars = 26;
      const gap = 10;
      const barAreaW = panelW - 52;
      const barW = (barAreaW - gap * (bars - 1)) / bars;
      for (let b = 0; b < bars; b++) {
        const wave = 0.28 + 0.72 * Math.abs(Math.sin(localT * 4.4 + b * 0.45) * Math.cos(localT * 1.9 - b * 0.22));
        const bh = Math.round(18 + wave * 112);
        const bx = panelX + 26 + b * (barW + gap);
        const by = panelY + panelH - 26 - bh;
        ctx.fillStyle = b % 4 === 0 ? bright : hexToRgba(phosphor, 0.72);
        ctx.fillRect(bx, by, barW, bh);
      }
      ctx.restore();

      // Barra de progreso sutil de escena arriba
      const prog = clamp01(localT / dur);
      ctx.fillStyle = hexToRgba(bright, 0.55);
      ctx.fillRect(64, 118, (width - 128) * prog, 3);
    }
  );
}
