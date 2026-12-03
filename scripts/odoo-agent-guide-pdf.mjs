#!/usr/bin/env node
// Print a user-guide page to an A4 PDF with Playwright. Called by
// odoo-agent-guide.py render; refuses to print when the IBM Plex fonts did not
// load or when something is wider than the page.
import { createRequire } from 'node:module';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

// A4 with 14mm side margins leaves 182mm. At this scale the page lays out at
// about 820 CSS px, the guide's reading column, so the PDF matches the page.
const MARGIN = { top: '14mm', bottom: '16mm', left: '14mm', right: '14mm' };
const PRINTABLE_PX = ((210 - 28) / 25.4) * 96;
const SCALE = 0.84;
const LAYOUT_PX = Math.floor(PRINTABLE_PX / SCALE);

function fail(message) {
  process.stderr.write(`odoo-agent-guide: ${message}\n`);
  process.exit(1);
}

function loadPlaywright() {
  // The issue worktree's own dependencies first, then the harness checkout's.
  const roots = [process.cwd(), path.dirname(fileURLToPath(import.meta.url))];
  for (const root of roots) {
    const requireFrom = createRequire(path.join(path.resolve(root), 'noop.js'));
    for (const name of ['playwright', '@playwright/test']) {
      try { return requireFrom(name); } catch { /* try the next one */ }
    }
  }
  fail('Playwright is not installed. Run npm ci in the issue worktree.');
}

const [htmlArg, pdfArg] = process.argv.slice(2);
if (!htmlArg || !pdfArg) fail('usage: odoo-agent-guide-pdf.mjs <guide.html> <out.pdf>');
const htmlPath = path.resolve(htmlArg);
const pdfPath = path.resolve(pdfArg);
if (!fs.existsSync(htmlPath)) fail(`no such guide: ${htmlPath}`);

const { chromium } = loadPlaywright();
const channel = process.env.ODOO_BROWSER_CHANNEL || undefined;
const browser = await chromium.launch({ channel });
try {
  const page = await browser.newPage({ viewport: { width: LAYOUT_PX, height: 1100 } });
  await page.emulateMedia({ media: 'print' });
  await page.goto(pathToFileURL(htmlPath).href, { waitUntil: 'networkidle', timeout: 60000 });
  await page.evaluate(() => document.fonts.ready);

  const missingFonts = await page.evaluate(() => {
    const loaded = new Set([...document.fonts]
      .filter((face) => face.status === 'loaded')
      .map((face) => face.family.replace(/["']/g, '')));
    const needed = ['IBM Plex Sans'];
    if (document.querySelector('.eyebrow')) needed.push('IBM Plex Mono');
    if (/[؀-ۿ]/.test(document.body.innerText)) needed.push('IBM Plex Sans Arabic');
    return needed.filter((family) => !loaded.has(family));
  });
  if (missingFonts.length) {
    fail(`fonts did not load: ${missingFonts.join(', ')}. The guide needs network access to fonts.googleapis.com.`);
  }

  const tooWide = await page.evaluate(() => {
    const limit = document.documentElement.clientWidth + 1;
    return [...document.querySelectorAll('main *')]
      .filter((el) => el.getBoundingClientRect().right > limit)
      .filter((el) => !el.parentElement || el.parentElement.getBoundingClientRect().right <= limit)
      .slice(0, 5)
      .map((el) => `<${el.tagName.toLowerCase()}> ${el.textContent.trim().replace(/\s+/g, ' ').slice(0, 60)}`);
  });
  if (tooWide.length) {
    fail(`wider than the page, shorten or split it:\n  ${tooWide.join('\n  ')}`);
  }

  const footerTemplate = '<div style="width:100%;margin:0 14mm;font:7pt Helvetica,Arial,sans-serif;color:#000;'
    + 'display:flex;justify-content:space-between"><span class="title"></span>'
    + '<span><span class="pageNumber"></span> / <span class="totalPages"></span></span></div>';
  fs.mkdirSync(path.dirname(pdfPath), { recursive: true });
  const pdf = await page.pdf({
    path: pdfPath,
    format: 'A4',
    scale: SCALE,
    margin: MARGIN,
    printBackground: true,
    displayHeaderFooter: true,
    headerTemplate: '<span></span>',
    footerTemplate,
    outline: true,
    tagged: true,
  });
  const pages = (pdf.toString('latin1').match(/\/Type\s*\/Page(?![a-zA-Z])/g) || []).length;
  process.stdout.write(JSON.stringify({ pdf: pdfPath, pages, bytes: pdf.length }) + '\n');
} finally {
  await browser.close();
}
