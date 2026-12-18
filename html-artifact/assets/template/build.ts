// Compile index.html, React, TypeScript and Tailwind into one self-contained dist/index.html.
import { readdir, rm } from "node:fs/promises";
import type { BunPlugin } from "bun";
import tailwind from "bun-plugin-tailwind";

// Images imported from TypeScript become data URLs. (CSS url() assets inline without help.)
const inlineImages: BunPlugin = {
  name: "inline-images",
  setup(build) {
    build.onLoad({ filter: /\.(svg|png|jpe?g|gif|webp|avif)$/ }, async ({ path }) => {
      const file = Bun.file(path);
      const base64 = Buffer.from(await file.arrayBuffer()).toString("base64");
      return { contents: `export default ${JSON.stringify(`data:${file.type};base64,${base64}`)};`, loader: "js" };
    });
  },
};

const outdir = "dist";
await rm(outdir, { recursive: true, force: true });

const result = await Bun.build({
  entrypoints: ["./index.html"],
  compile: true,
  target: "browser",
  outdir,
  minify: true,
  plugins: [tailwind, inlineImages],
  define: { "process.env.NODE_ENV": '"production"' },
});
if (!result.success) {
  console.error(result.logs);
  process.exit(1);
}

// Guard: exactly one file, and nothing it would fetch at runtime.
const files = await readdir(outdir, { recursive: true });
if (files.length !== 1 || files[0] !== "index.html") {
  console.error(`Expected only ${outdir}/index.html, found: ${files.join(", ")}`);
  process.exit(1);
}
const html = await Bun.file(`${outdir}/index.html`).text();
const external = [
  /<script\b[^>]*\ssrc\s*=/i,
  /<link\b[^>]*\shref\s*=\s*["']?(?!data:|#)/i,
  /url\(\s*["']?(?:https?:|\/)/i, // remote or absolute CSS url()
  /@import\s+(?:url\()?\s*["']?(?:https?:)?\/\//i,
  /\/\$bunfs\//, // an asset Bun left as a file instead of inlining
];
const hit = external.find((pattern) => pattern.test(html));
if (hit) {
  console.error(`External reference in ${outdir}/index.html (matched ${hit}). Import the asset from src/ so it inlines.`);
  process.exit(1);
}
console.log(`${outdir}/index.html: ${(html.length / 1024).toFixed(1)} KB, self-contained`);
