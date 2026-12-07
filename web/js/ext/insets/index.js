// Inset frames: a thin frame and a name around each part of the country drawn away from its true place (world.json
// `insets`, map km), such as Canarias beside the Peninsula, so nobody reads it as being off the coast of Portugal.

const FRAME = "rgba(232, 220, 192, 0.75)";
const SHADE = "rgba(8, 14, 22, 0.55)";

export function install(app) {
  app.registerStaticLayer({
    id: "inset-frames",
    z: 75, // above the edge mist, under resources and the state names
    sig() { return "v1"; },
    draw(ctx, vp, w, o) {
      const boxes = w.raw.insets || [];
      if (!boxes.length) return;
      o.screen();
      for (const b of boxes) {
        const [x0, y0] = o.toScreen(b.x0, b.y0);
        const [x1, y1] = o.toScreen(b.x1, b.y1);
        ctx.lineWidth = 3;
        ctx.strokeStyle = SHADE;
        ctx.strokeRect(x0, y0, x1 - x0, y1 - y0);
        ctx.lineWidth = 1.25;
        ctx.strokeStyle = FRAME;
        ctx.setLineDash([6, 4]);
        ctx.strokeRect(x0, y0, x1 - x0, y1 - y0);
        ctx.setLineDash([]);
        const size = Math.max(10, Math.min(18, (x1 - x0) / 22));
        ctx.font = `600 ${size}px "Palatino Linotype", Palatino, Georgia, serif`;
        ctx.textBaseline = "top";
        ctx.lineWidth = 3;
        ctx.strokeStyle = SHADE;
        ctx.fillStyle = FRAME;
        const label = (b.name || "").toUpperCase();
        ctx.strokeText(label, x0 + size * 0.6, y0 + size * 0.5);
        ctx.fillText(label, x0 + size * 0.6, y0 + size * 0.5);
      }
      o.world();
    },
  });
}
