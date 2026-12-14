// A copy of the layout picture that GitHub's front page will show.
//
//     (cd DIR_WITH_SHARP && node ../web/small_picture.mjs IN.png OUT.png)
//
// The README shows the layout from the project's website. GitHub fetches
// a picture from another site through its own proxy, and the proxy
// refuses anything over 5 MB ("Content length exceeded"). The viewer's
// picture of this chip is several times that. This makes a narrower copy
// and keeps narrowing until it is well under the limit, or fails.
import { createRequire } from "node:module";
import { statSync } from "node:fs";

const require = createRequire(process.cwd() + "/");    // sharp is installed where this is run from
const sharp = require("sharp");

export const PROXY_LIMIT = 5 * 1024 * 1024;
export const WANTED = 3 * 1024 * 1024;                  // room to spare under the proxy's limit
export const WIDTHS = [1600, 1280, 1024, 800, 640];

const [src, dst] = process.argv.slice(2);
if (!src || !dst) {
  console.error("usage: node small_picture.mjs IN.png OUT.png");
  process.exit(2);
}
const before = statSync(src).size;
for (const width of WIDTHS) {
  await sharp(src, { limitInputPixels: false })
    .resize({ width, withoutEnlargement: true })
    .png({ compressionLevel: 9 })
    .toFile(dst);
  const after = statSync(dst).size;
  console.log(`${width} px wide: ${after} bytes (the original is ${before})`);
  if (after <= WANTED) process.exit(0);
}
console.error(`no width down to ${WIDTHS.at(-1)} px gave a picture under ${WANTED} bytes`);
process.exit(1);
