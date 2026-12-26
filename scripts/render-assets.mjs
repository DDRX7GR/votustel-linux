#!/usr/bin/env node
// Render the PNG assets used by GRUB, Plymouth, Calamares, GDM, and GNOME
// from the original VOTUSTEL SVG sources. Requires the dev dependency
// @resvg/resvg-js (npm install).

import { Resvg } from "@resvg/resvg-js";
import { mkdirSync, readFileSync, writeFileSync, existsSync, statSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
const BRAND = join(ROOT, "branding");
const GENERATED = join(BRAND, "generated");

function render(svgRelative, pngRelative, width) {
  const svgPath = join(BRAND, svgRelative);
  const pngPath = join(GENERATED, pngRelative);
  if (!existsSync(svgPath)) {
    throw new Error(`Missing SVG source: ${svgPath}`);
  }
  const svg = readFileSync(svgPath, "utf8").replace(/<\?xml[^>]*\?>/g, "");
  const resvg = new Resvg(svg, {
    fitTo: { mode: "width", value: width },
    font: { loadSystemFonts: false },
    background: "rgba(0,0,0,0)",
  });
  const png = resvg.render().asPng();
  mkdirSync(dirname(pngPath), { recursive: true });
  writeFileSync(pngPath, png);
  return png.length;
}

const jobs = [
  // Logos for the desktop, GDM login screen, Calamares and docs.
  ["logo/votustel-mark.svg", "logo/votustel-mark-512.png", 512],
  ["logo/votustel-mark.svg", "logo/votustel-mark-256.png", 256],
  ["logo/votustel-mark.svg", "logo/votustel-mark-128.png", 128],
  ["logo/votustel-mark.svg", "logo/votustel-mark-64.png", 64],
  ["logo/votustel-logo.svg", "logo/votustel-logo-960.png", 960],
  ["logo/votustel-logo.svg", "logo/votustel-logo-480.png", 480],
  // Wallpapers at 2560 x 1440.
  ["wallpapers/no-signal-night.svg", "wallpapers/votustel-no-signal-night.png", 2560],
  ["wallpapers/south-west-dusk.svg", "wallpapers/votustel-south-west-dusk.png", 2560],
  ["wallpapers/signal-grid.svg", "wallpapers/votustel-signal-grid.png", 2560],
  // Boot, installer, and login plates.
  ["grub/background.svg", "grub/background.png", 1920],
  ["calamares/welcome.svg", "calamares/welcome.png", 800],
  ["plymouth/watermark.svg", "plymouth/watermark.png", 620],
  // Menu icons as PNG for Calamares / GDM.
  ["icons/org.votustel.Installer.svg", "calamares/icon.png", 256],
  ["logo/votustel-mark.svg", "calamares/logo.png", 256],
  ["logo/votustel-mark.svg", "gdm/logo.png", 256],
  // Lockups replacing GNOME's Ubuntu About-page pixmaps.
  ["pixmaps/votustel-logo-light.svg", "pixmaps/ubuntu-logo-text.png", 260],
  ["pixmaps/votustel-logo-dark.svg", "pixmaps/ubuntu-logo-text-dark.png", 256],
];

for (let frame = 1; frame <= 12; frame += 1) {
  const name = String(frame).padStart(4, "0");
  jobs.push([`plymouth/animation-${name}.svg`, `plymouth/animation-${name}.png`, 96]);
}

let total = 0;
for (const [src, dst, width] of jobs) {
  total += render(src, dst, width);
}
console.log(`Rendered ${jobs.length} PNG assets (${(total / 1024).toFixed(0)} KiB) into ${GENERATED}`);
