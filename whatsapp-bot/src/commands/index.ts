import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import type { Command } from './types.js';

const HERE = path.dirname(fileURLToPath(import.meta.url));

/**
 * Auto-discovers every command file in this folder. To add a command, drop a file
 * next to this one that `export default defineCommand({...})`. That's it.
 */
export async function loadCommands(dir = HERE): Promise<Command[]> {
  const files = fs
    .readdirSync(dir)
    .filter((f) => /\.(ts|js)$/.test(f) && !f.endsWith('.d.ts') && !/^(index|types)\./.test(f))
    .sort();
  const out: Command[] = [];
  for (const f of files) {
    const mod = (await import(pathToFileURL(path.join(dir, f)).href)) as { default?: Command };
    const c = mod.default;
    if (!c || typeof c.run !== 'function') continue;
    if (out.some((o) => o.name === c.name)) throw new Error(`duplicate command name: ${c.name}`);
    out.push(c);
  }
  return out;
}
