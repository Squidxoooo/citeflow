// Match the default upload path in frontend/src/extract.ts. No network requests.
import { readFile } from "node:fs/promises";
import { getDocument } from "../../frontend/node_modules/pdfjs-dist/legacy/build/pdf.mjs";

const data = new Uint8Array(await readFile(process.argv[2]));
const job = getDocument({data, enableXfa: false, maxImageSize: 16000000, verbosity: 0});
const doc = await job.promise;
const pages = [];
for (let n = 1; n <= doc.numPages; n++) {
  const page = await doc.getPage(n);
  const { items } = await page.getTextContent();
  pages.push(items.map(item => "str" in item ? item.str + (item.hasEOL ? "\n" : "") : "").join("").trim());
  page.cleanup();
}
await job.destroy();
process.stdout.write(JSON.stringify(pages));
