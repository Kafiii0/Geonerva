import type maplibregl from "maplibre-gl";

function createCanvas(size: number): [HTMLCanvasElement, CanvasRenderingContext2D] {
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext("2d");
  if (!ctx) {
    throw new Error("Canvas 2D context tidak tersedia.");
  }
  return [canvas, ctx];
}

function drawVolcanoIcon(fillColor: string, craterColor: string, size = 56): ImageData {
  const [, ctx] = createCanvas(size);
  const cx = size / 2;
  const cy = size / 2;

  // White badge backdrop for crisp contrast on light map
  ctx.beginPath();
  ctx.arc(cx, cy, size * 0.44, 0, Math.PI * 2);
  ctx.fillStyle = "#FFFFFF";
  ctx.fill();
  ctx.lineWidth = 3;
  ctx.strokeStyle = fillColor;
  ctx.stroke();

  // Mountain cone with flat crater top
  ctx.beginPath();
  ctx.moveTo(cx - size * 0.25, cy + size * 0.2);
  ctx.lineTo(cx - size * 0.08, cy - size * 0.08);
  ctx.lineTo(cx + size * 0.08, cy - size * 0.08);
  ctx.lineTo(cx + size * 0.25, cy + size * 0.2);
  ctx.closePath();
  ctx.fillStyle = fillColor;
  ctx.fill();

  // Crater glow / plume arc above summit
  ctx.beginPath();
  ctx.arc(cx, cy - size * 0.16, size * 0.075, 0, Math.PI * 2);
  ctx.fillStyle = craterColor;
  ctx.fill();

  ctx.beginPath();
  ctx.arc(cx - size * 0.06, cy - size * 0.25, size * 0.045, 0, Math.PI * 2);
  ctx.fillStyle = craterColor;
  ctx.globalAlpha = 0.75;
  ctx.fill();
  ctx.globalAlpha = 1;

  return ctx.getImageData(0, 0, size, size);
}

function drawQuakeIcon(size = 52): ImageData {
  const [, ctx] = createCanvas(size);
  const cx = size / 2;
  const cy = size / 2;

  // Outer seismic wave ring
  ctx.beginPath();
  ctx.arc(cx, cy, size * 0.4, 0, Math.PI * 2);
  ctx.fillStyle = "rgba(37, 99, 235, 0.14)";
  ctx.fill();
  ctx.lineWidth = 2.5;
  ctx.strokeStyle = "#2563EB";
  ctx.stroke();

  // Inner wave ring
  ctx.beginPath();
  ctx.arc(cx, cy, size * 0.25, 0, Math.PI * 2);
  ctx.lineWidth = 2.2;
  ctx.strokeStyle = "#1D4ED8";
  ctx.stroke();

  // Sharp epicenter diamond
  const d = size * 0.13;
  ctx.beginPath();
  ctx.moveTo(cx, cy - d);
  ctx.lineTo(cx + d, cy);
  ctx.lineTo(cx, cy + d);
  ctx.lineTo(cx - d, cy);
  ctx.closePath();
  ctx.fillStyle = "#2563EB";
  ctx.fill();
  ctx.lineWidth = 2;
  ctx.strokeStyle = "#FFFFFF";
  ctx.stroke();

  return ctx.getImageData(0, 0, size, size);
}

function drawShelterIcon(size = 52): ImageData {
  const [, ctx] = createCanvas(size);
  const cx = size / 2;
  const cy = size / 2;

  // Rounded badge
  ctx.beginPath();
  ctx.arc(cx, cy, size * 0.42, 0, Math.PI * 2);
  ctx.fillStyle = "#0F766E";
  ctx.fill();
  ctx.lineWidth = 3;
  ctx.strokeStyle = "#FFFFFF";
  ctx.stroke();

  // Shelter tent / roof
  ctx.beginPath();
  ctx.moveTo(cx, cy - size * 0.18);
  ctx.lineTo(cx + size * 0.21, cy + size * 0.14);
  ctx.lineTo(cx - size * 0.21, cy + size * 0.14);
  ctx.closePath();
  ctx.fillStyle = "#FFFFFF";
  ctx.fill();

  // Doorway notch
  ctx.beginPath();
  ctx.moveTo(cx, cy - size * 0.01);
  ctx.lineTo(cx + size * 0.06, cy + size * 0.14);
  ctx.lineTo(cx - size * 0.06, cy + size * 0.14);
  ctx.closePath();
  ctx.fillStyle = "#0F766E";
  ctx.fill();

  return ctx.getImageData(0, 0, size, size);
}

function drawHotspotIcon(size = 44): ImageData {
  const [, ctx] = createCanvas(size);
  const cx = size / 2;
  const cy = size / 2;

  ctx.beginPath();
  ctx.arc(cx, cy, size * 0.34, 0, Math.PI * 2);
  ctx.fillStyle = "rgba(239, 68, 68, 0.22)";
  ctx.fill();
  ctx.lineWidth = 2;
  ctx.strokeStyle = "#EF4444";
  ctx.stroke();

  ctx.beginPath();
  ctx.moveTo(cx, cy - size * 0.22);
  ctx.lineTo(cx + size * 0.14, cy + size * 0.14);
  ctx.lineTo(cx, cy + size * 0.06);
  ctx.lineTo(cx - size * 0.14, cy + size * 0.14);
  ctx.closePath();
  ctx.fillStyle = "#F97316";
  ctx.fill();
  ctx.lineWidth = 1.5;
  ctx.strokeStyle = "#FFFFFF";
  ctx.stroke();

  return ctx.getImageData(0, 0, size, size);
}

export function registerMapIcons(map: maplibregl.Map): void {
  const icons: Array<[string, ImageData]> = [
    ["volcano-lvl-4", drawVolcanoIcon("#DC2626", "#FCA5A5")],
    ["volcano-lvl-3", drawVolcanoIcon("#EA580C", "#FDBA74")],
    ["volcano-lvl-2", drawVolcanoIcon("#D97706", "#FDE68A")],
    ["volcano-lvl-1", drawVolcanoIcon("#0F766E", "#5EEAD4")],
    ["quake-marker", drawQuakeIcon()],
    ["shelter-marker", drawShelterIcon()],
    ["hotspot-marker", drawHotspotIcon()]
  ];

  for (const [name, data] of icons) {
    if (!map.hasImage(name)) {
      map.addImage(name, data, { pixelRatio: 2 });
    }
  }
}
