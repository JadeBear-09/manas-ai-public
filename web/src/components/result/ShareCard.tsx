"use client";

import type { AssessmentResult } from "@/lib/api";
import { useContent } from "@/lib/content";

/** Draws a 1080×1920 story-sized PNG locally in the browser. Nothing is uploaded. */
export function ShareButton({ result }: { result: AssessmentResult }) {
  const { bundle, t } = useContent();
  if (!bundle) return null;

  const draw = async () => {
    await document.fonts.ready;
    const css = getComputedStyle(document.documentElement);
    const v = (name: string) => css.getPropertyValue(name).trim();
    const serif = v("--font-fraunces") || "serif";
    const sans = v("--font-inter") || "sans-serif";
    const deva = v("--font-sanskrit-face") || "serif";

    const W = 1080;
    const H = 1920;
    const canvas = document.createElement("canvas");
    canvas.width = W;
    canvas.height = H;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const g = ctx.createLinearGradient(0, 0, 0, H);
    g.addColorStop(0, "#f7f3ec");
    g.addColorStop(1, "#e7eee8");
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, W, H);

    ctx.textAlign = "center";
    ctx.fillStyle = "#b97a2f";
    ctx.font = `500 34px ${sans}`;
    ctx.fillText(t("landing.eyebrow"), W / 2, 300);

    const typeIds = result.classification.types;
    const types = typeIds.map((id) => bundle.types[id]).filter(Boolean);
    ctx.fillStyle = "#1f2a2e";
    if (types.length) {
      ctx.font = `400 150px ${deva}`;
      ctx.fillText(types.map((x) => x.sanskrit).join(" · "), W / 2, 620);
      ctx.font = `400 92px ${serif}`;
      ctx.fillText(types.map((x) => x.name_en).join(" · "), W / 2, 780);
    } else {
      ctx.font = `400 80px ${serif}`;
      ctx.fillText(t("result.title"), W / 2, 700);
    }

    const colors: Record<string, string> = { sattva: "#5f9079", rajas: "#c2703f", tamas: "#56628a" };
    let y = 1020;
    for (const gu of bundle.gunas) {
      const g = result.gunas.find((x) => x.guna === gu.id);
      const share = g?.share ?? 0;
      const pct = g?.percent ?? Math.round(share * 100);
      ctx.textAlign = "left";
      ctx.fillStyle = "#1f2a2e";
      ctx.font = `400 52px ${serif}`;
      ctx.fillText(gu.name, 160, y);
      ctx.textAlign = "right";
      ctx.font = `400 44px ${sans}`;
      ctx.fillStyle = "#5b676a";
      ctx.fillText(`${pct}%`, W - 160, y);
      ctx.fillStyle = "#e4ddd1";
      ctx.beginPath();
      ctx.roundRect(160, y + 30, W - 320, 26, 13);
      ctx.fill();
      ctx.fillStyle = colors[gu.id] ?? "#4f7360";
      ctx.beginPath();
      ctx.roundRect(160, y + 30, Math.max(26, (W - 320) * share), 26, 13);
      ctx.fill();
      y += 190;
    }

    ctx.textAlign = "center";
    ctx.fillStyle = "#1f2a2e";
    ctx.font = `400 48px ${serif}`;
    ctx.fillText("MANAS-AI", W / 2, H - 220);
    ctx.fillStyle = "#5b676a";
    ctx.font = `400 32px ${sans}`;
    ctx.fillText(t("common.tagline"), W / 2, H - 160);
    // A shared image travels without the app around it, so it carries the prototype notice itself.
    ctx.fillStyle = "#b97a2f";
    ctx.font = `400 28px ${sans}`;
    ctx.fillText(t("result.share_disclaimer"), W / 2, H - 100);

    const link = document.createElement("a");
    link.download = "manas-prakriti.png";
    link.href = canvas.toDataURL("image/png");
    link.click();
  };

  return (
    <button
      type="button"
      onClick={() => void draw()}
      title={t("result.share_hint")}
      className="rounded-full border border-line bg-surface px-5 py-2.5 text-sm font-medium transition hover:border-ink/30"
    >
      {t("result.share")}
    </button>
  );
}
