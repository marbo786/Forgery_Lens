import { copyFile, mkdir, readFile } from 'node:fs/promises';

const output = new URL('../public/data/', import.meta.url);
await mkdir(output, { recursive: true });

// results.json is published for download (the page links to it); the app itself imports the data at build time.
for (const name of ['results.json']) {
  const source = new URL('../data/' + name, import.meta.url);
  JSON.parse(await readFile(source, 'utf8'));
  await copyFile(source, new URL(name, output));
}
