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
  const nucleo = String(params.nucleo || "COBOL CORE");
  const nodos = Array.isArray(params.nodos) && params.nodos.length >= 3
    ? params.nodos
    : ["BANCOS", "ASEGURADORAS", "GOBIERNOS"];
  const subetiquetas = Array.isArray(params.subetiquetas) && params.subetiquetas.length >= 3
    ? params.subetiquetas
    : ["CAJEROS · PAGOS", "PÓLIZAS · RECLAMOS", "IMPUESTOS · REGISTROS"];
  const densidad = Math.max(8, Math.min(36, Number(params.densidad_paquetes ?? 18)));
  const phosphor = params.color_fosforo || "#22c55e";
  const bright = params.color_brillo || "#86efac";
  const bg = params.color_fondo || "#030805";

  function drawSectorIcon(ctx, kind, cx, cy, color) {
    ctx.save();
    ctx.translate(cx, cy);
    ctx.strokeStyle = color;
    ctx.lineWidth = 2.6;
    ctx.lineJoin = "round";
    ctx.lineCap = "round";
    if (kind === 0) {
      // Banco: frontón + 3 columnas + base
      ctx.beginPath();
      ctx.moveTo(-26, -6);
      ctx.lineTo(0, -24);
      ctx.lineTo(26, -6);
      ctx.closePath();
      ctx.stroke();
      [-16, 0, 16].forEach((x) => {
        ctx.beginPath();
        ctx.moveTo(x, -4);
        ctx.lineTo(x, 16);
        ctx.stroke();
      });
      ctx.beginPath();
      ctx.moveTo(-28, 18);
      ctx.lineTo(28, 18);
      ctx.stroke();
    } else if (kind === 1) {
      // Aseguradora: escudo geométrico + marca de verificación
      ctx.beginPath();
      ctx.moveTo(0, -24);
      ctx.lineTo(22, -14);
      ctx.lineTo(20, 6);
      ctx.quadraticCurveTo(14, 20, 0, 26);
      ctx.quadraticCurveTo(-14, 20, -20, 6);
      ctx.lineTo(-22, -14);
      ctx.closePath();
      ctx.stroke();
      ctx.beginPath();
      ctx.moveTo(-9, 1);
      ctx.lineTo(-2, 8);
      ctx.lineTo(11, -7);
      ctx.stroke();
    } else {
      // Gobierno: cúpula + columnas + base
      ctx.beginPath();
      ctx.arc(0, -4, 16, Math.PI, 0);
      ctx.stroke();
      ctx.beginPath();
      ctx.moveTo(0, -26);
      ctx.lineTo(0, -20);
      ctx.moveTo(-24, -4);
      ctx.lineTo(24, -4);
      ctx.moveTo(-16, -4);
      ctx.lineTo(-16, 16);
      ctx.moveTo(0, -4);
      ctx.lineTo(0, 16);
      ctx.moveTo(16, -4);
      ctx.lineTo(16, 16);
      ctx.moveTo(-28, 18);
      ctx.lineTo(28, 18);
      ctx.stroke();
    }
    ctx.restore();
  }

  function quadPoint(p0, pc, p1, t) {
    const u = 1 - t;
    return {
      x: u * u * p0.x + 2 * u * t * pc.x + t * t * p1.x,
      y: u * u * p0.y + 2 * u * t * pc.y + t * t * p1.y,
    };
  }

  return createTerminalCanvasScene(
    { width: viewport.width, height: viewport.height, scanlineStrength: 0.08, bloomStrength: 0.44 },
    (ctx, width, height, localT, dur) => {
      drawTerminalBackdrop(ctx, width, height, localT, {
        bg,
        phosphor,
        bright,
        statusLeft: "SYS://CRITICAL_NET",
        statusRight: "NODES: 3 SECTORS // LIVE",
        gridStep: 60,
        gridAlpha: 0.065,
      });

      const p = clamp01(localT / dur);
      const hub = { x: width * 0.5, y: 820 };

      // Encabezado superior de red
      ctx.font = `700 25px ${MONO_FONT}`;
      ctx.fillStyle = bright;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText("> INFRAESTRUCTURA CRÍTICA EN MOVIMIENTO", width * 0.5, 206);

      // Ondas de radar concéntricas emanando del núcleo COBOL
      for (let rIdx = 0; rIdx < 4; rIdx++) {
        const phase = (localT * 0.42 + rIdx * 0.25) % 1;
        const rad = 115 + phase * 425;
        const alpha = (1 - phase) * 0.28;
        ctx.beginPath();
        ctx.arc(hub.x, hub.y, rad, 0, Math.PI * 2);
        ctx.strokeStyle = hexToRgba(phosphor, alpha);
        ctx.lineWidth = 2;
        ctx.stroke();
      }

      // 3 nodos sectoriales con márgenes generosos
      const sectors = [
        { x: width * 0.5, y: 390, w: 420, h: 162, title: nodos[0], sub: subetiquetas[0], kind: 0 },
        { x: 274, y: 1230, w: 400, h: 166, title: nodos[1], sub: subetiquetas[1], kind: 1 },
        { x: width - 274, y: 1230, w: 400, h: 166, title: nodos[2], sub: subetiquetas[2], kind: 2 },
      ];

      // 6 rutas bidireccionales: 3 radiales (núcleo <-> sector) + 3 perimetrales (sector <-> sector)
      const routes = [
        { a: hub, c: { x: hub.x - 42, y: 605 }, b: { x: sectors[0].x, y: sectors[0].y + 82 } },
        { a: hub, c: { x: hub.x + 42, y: 605 }, b: { x: sectors[0].x, y: sectors[0].y + 82 } },
        { a: hub, c: { x: 350, y: 970 }, b: { x: sectors[1].x + 56, y: sectors[1].y - 84 } },
        { a: hub, c: { x: width - 350, y: 970 }, b: { x: sectors[2].x - 56, y: sectors[2].y - 84 } },
        { a: { x: sectors[0].x - 160, y: sectors[0].y + 80 }, c: { x: 145, y: 790 }, b: { x: sectors[1].x - 52, y: sectors[1].y - 84 } },
        { a: { x: sectors[0].x + 160, y: sectors[0].y + 80 }, c: { x: width - 145, y: 790 }, b: { x: sectors[2].x + 52, y: sectors[2].y - 84 } },
        { a: { x: sectors[1].x + 200, y: sectors[1].y }, c: { x: width * 0.5, y: 1320 }, b: { x: sectors[2].x - 200, y: sectors[2].y } },
      ];

      // Dibujar enlaces de red
      routes.forEach((rt, idx) => {
        const isRadial = idx < 4;
        drawGlowStroke(
          ctx,
          () => {
            ctx.moveTo(rt.a.x, rt.a.y);
            ctx.quadraticCurveTo(rt.c.x, rt.c.y, rt.b.x, rt.b.y);
          },
          {
            color: hexToRgba(isRadial ? bright : phosphor, isRadial ? 0.65 : 0.42),
            glowColor: phosphor,
            lineWidth: isRadial ? 2.8 : 2.0,
            glowWidth: isRadial ? 9 : 6,
            glowAlpha: 0.20,
          }
        );
      });

      // Paquetes de datos luminosos viajando continuamente por los enlaces
      const packetTags = ["TX", "$", "01", "OK", "ACK", "DB"];
      for (let i = 0; i < densidad; i++) {
        const rt = routes[i % routes.length];
        const dir = i % 2 === 0 ? 1 : -1;
        const speed = 0.46 + (i % 4) * 0.14;
        const rawT = (localT * speed + i * 0.19) % 1;
        const t = dir > 0 ? rawT : 1 - rawT;

        // Estela del paquete
        for (let step = 4; step >= 0; step--) {
          const tt = clamp01(t - dir * step * 0.022);
          const pt = quadPoint(rt.a, rt.c, rt.b, tt);
          const r = step === 0 ? 8.5 : 6.2 - step * 1.0;
          const a = step === 0 ? 0.98 : 0.45 - step * 0.08;
          ctx.beginPath();
          ctx.arc(pt.x, pt.y, Math.max(2, r), 0, Math.PI * 2);
          ctx.fillStyle = step === 0 ? "#ecfdf5" : hexToRgba(bright, a);
          ctx.fill();
        }

        if (i % 3 === 0) {
          const pt = quadPoint(rt.a, rt.c, rt.b, t);
          ctx.font = `700 17px ${MONO_FONT}`;
          ctx.fillStyle = hexToRgba("#dcfce7", 0.90);
          ctx.textAlign = "center";
          ctx.fillText(packetTags[i % packetTags.length], pt.x, pt.y - 18);
        }
      }

      // Núcleo central COBOL octogonal con aro giratorio
      const hubR = 112;
      ctx.save();
      ctx.translate(hub.x, hub.y);

      // Aro externo discontinuo rotando
      ctx.save();
      ctx.rotate(localT * 0.75);
      ctx.setLineDash([14, 10]);
      ctx.strokeStyle = hexToRgba(bright, 0.72);
      ctx.lineWidth = 3;
      ctx.beginPath();
      ctx.arc(0, 0, hubR + 24, 0, Math.PI * 2);
      ctx.stroke();
      ctx.restore();

      // Octágono sólido CRT
      const drawOct = (radius) => {
        for (let k = 0; k < 8; k++) {
          const a = (k * Math.PI) / 4 + Math.PI / 8;
          const px = Math.cos(a) * radius;
          const py = Math.sin(a) * radius;
          if (k === 0) ctx.moveTo(px, py);
          else ctx.lineTo(px, py);
        }
        ctx.closePath();
      };
      ctx.beginPath();
      drawOct(hubR);
      ctx.fillStyle = "rgba(3, 18, 9, 0.95)";
      ctx.fill();
      drawGlowStroke(ctx, () => drawOct(hubR), {
        color: "#ecfdf5",
        glowColor: phosphor,
        lineWidth: 3.8,
        glowWidth: 16,
        glowAlpha: 0.40,
      });

      const hubParts = nucleo.split(" ");
      drawGlowText(ctx, hubParts[0] || "COBOL", 0, -14, {
        font: `800 44px ${MONO_FONT}`,
        color: "#ecfdf5",
        glowColor: phosphor,
        glowWidth: 12,
        glowAlpha: 0.36,
      });
      ctx.font = `700 22px ${MONO_FONT}`;
      ctx.fillStyle = bright;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(hubParts.slice(1).join(" ") || "CORE 24/7", 0, 32);
      ctx.restore();

      // Tarjetas de los 3 sectores (BANCOS, ASEGURADORAS, GOBIERNOS)
      sectors.forEach((sec, idx) => {
        const enter = easeOutCubic(clamp01((p - idx * 0.08) / 0.22));
        const pulse = 0.72 + 0.28 * Math.sin(localT * 3.8 + idx * 2.1);

        ctx.save();
        ctx.globalAlpha = enter;
        const bx = sec.x - sec.w * 0.5;
        const by = sec.y - sec.h * 0.5;

        ctx.beginPath();
        drawRoundedRectPath(ctx, bx, by, sec.w, sec.h, 16);
        ctx.fillStyle = "rgba(2, 12, 6, 0.94)";
        ctx.fill();
        drawGlowStroke(
          ctx,
          () => {
            drawRoundedRectPath(ctx, bx, by, sec.w, sec.h, 16);
          },
          {
            color: hexToRgba(bright, 0.75 + 0.25 * pulse),
            glowColor: phosphor,
            lineWidth: 3,
            glowWidth: 12,
            glowAlpha: 0.28 * pulse,
          }
        );

        drawSectorIcon(ctx, sec.kind, sec.x, by + 44, "#dcfce7");

        drawGlowText(ctx, sec.title, sec.x, by + 102, {
          font: `800 36px ${MONO_FONT}`,
          color: "#ecfdf5",
          glowColor: phosphor,
          glowWidth: 10,
          glowAlpha: 0.30,
        });

        ctx.font = `700 20px ${MONO_FONT}`;
        ctx.fillStyle = bright;
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText(sec.sub, sec.x, by + 140);
        ctx.restore();
      });

      // Indicador inferior de tráfico (encima de subtítulos)
      const ops = Math.floor(840000 + localT * 61294).toLocaleString("en-US");
      ctx.font = `700 23px ${MONO_FONT}`;
      ctx.fillStyle = hexToRgba(bright, 0.85);
      ctx.textAlign = "center";
      ctx.fillText(`OPERACIONES DIARIAS ACTIVAS  //  ${ops} TX`, width * 0.5, 1412);
    }
  );
}
