// Print the Step 12 notes to PDF: the research note (app/report, 4-5 pages) and the engineering
// note (app/engineering, 4 pages); also the project summary (app/summary, 3-4 pages). Serves the static build in out/,
// refuses to print if any A4 sheet's content overflows, prints with Chromium and checks the
// page count. Run after `npm run build`. `--note engineering` picks the note (default report);
// `--png <folder>` also writes each sheet as an image, for checking the layout;
// `--figures <folder>` writes each [data-figure] as an image, for the README.
import { createReadStream, existsSync, statSync, writeFileSync } from "node:fs";
import { createServer } from "node:http";
import { extname, join, resolve } from "node:path";
import { chromium } from "@playwright/test";

const OUT = resolve("out");
const arg = (flag) => (process.argv.includes(flag) ? process.argv[process.argv.indexOf(flag) + 1] : null);
const NOTES = {
  report: { file: "principles-lab-research-note.pdf", pages: [4, 5] },
  engineering: { file: "principles-lab-agent-harness.pdf", pages: [4, 4] },
  summary: { file: "principles-lab-summary.pdf", pages: [3, 4] },
};
const NOTE = arg("--note") ?? "report";
if (!NOTES[NOTE]) { console.error(`Unknown note ${NOTE}; one of ${Object.keys(NOTES).join(", ")}.`); process.exit(1); }
const PDF = resolve("..", "docs", NOTES[NOTE].file);
const PNG = arg("--png") ? resolve(arg("--png")) : null;
const FIGURES = arg("--figures") ? resolve(arg("--figures")) : null;
const PAGES = NOTES[NOTE].pages;
const TYPES = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".woff2": "font/woff2", ".json": "application/json", ".txt": "text/plain" };

if (!existsSync(join(OUT, NOTE, "index.html"))) {
  console.error(`No build with /${NOTE}/ in web/out: run \`npm run build\` first.`);
  process.exit(1);
}

const server = createServer((req, res) => {
  let path = join(OUT, decodeURIComponent(new URL(req.url, "http://x").pathname));
  if (existsSync(path) && statSync(path).isDirectory()) path = join(path, "index.html");
  if (!path.startsWith(OUT) || !existsSync(path)) { res.writeHead(404).end(); return; }
  res.writeHead(200, { "Content-Type": TYPES[extname(path)] ?? "application/octet-stream" });
  createReadStream(path).pipe(res);
}).listen(0, "127.0.0.1");
await new Promise((r) => server.once("listening", r));
const url = `http://127.0.0.1:${server.address().port}/${NOTE}/`;

const browser = await chromium.launch();
try {
  const page = await browser.newPage({ colorScheme: "light", deviceScaleFactor: FIGURES ? 2.5 : PNG ? 1.6 : 1 });
  await page.goto(url, { waitUntil: "networkidle" });
  await page.evaluate(() => document.fonts.ready);
  if (PNG) {
    await page.emulateMedia({ media: "print" }); // the site's sticky header is not printed
    const sheets = await page.$$(".sheet");
    for (let i = 0; i < sheets.length; i++) await sheets[i].screenshot({ path: join(PNG, `sheet-${i + 1}.png`) });
  }
  const overflow = await page.$$eval(".sheet-body", (els) =>
    els.map((el, i) => ({ page: i + 1, over: el.scrollHeight - el.clientHeight })).filter((x) => x.over > 1));
  if (overflow.length) {
    console.error("Sheets overflow their page (px over):", JSON.stringify(overflow));
    process.exitCode = 1;
  } else {
    const pdf = await page.pdf({ format: "A4", printBackground: true, preferCSSPageSize: true });
    const count = (pdf.toString("latin1").match(/\/Type\s*\/Page[^s]/g) ?? []).length;
    if (count < PAGES[0] || count > PAGES[1]) {
      console.error(`The note printed to ${count} pages; it must be ${PAGES[0]} to ${PAGES[1]}.`);
      process.exitCode = 1;
    } else {
      writeFileSync(PDF, pdf);
      console.log(`${PDF} · ${count} pages · ${(pdf.length / 1024).toFixed(0)} KB`);
      if (FIGURES) {
        // After printing, because the white margin around each figure moves the layout.
        await page.emulateMedia({ media: "print" });
        await page.addStyleTag({ content: ".sheet, .sheet-body { height: auto !important; overflow: visible !important; } [data-figure] { padding: 12px !important; background: #fff; }" });
        for (const f of await page.$$("[data-figure]")) {
          await f.screenshot({ path: join(FIGURES, `${await f.getAttribute("data-figure")}.png`) });
        }
      }
    }
  }
} finally {
  await browser.close();
  server.close();
}
