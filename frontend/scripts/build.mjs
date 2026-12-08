import console from 'node:console';
import { createHash } from 'node:crypto';
import { readFile, readdir } from 'node:fs/promises';
import { join } from 'node:path';
import process from 'node:process';
import { fileURLToPath, URL } from 'node:url';

const frontend = fileURLToPath(new URL('../', import.meta.url));
const approved = join(frontend, '..', 'artifacts', 'frontend-active');

async function verifyFiles(directory, expected, prefix = '') {
  for (const entry of await readdir(directory, { withFileTypes: true })) {
    const path = join(directory, entry.name);
    const name = prefix + entry.name;
    if (entry.isDirectory()) {
      await verifyFiles(path, expected, name + '/');
      continue;
    }
    if (!entry.isFile() || !expected.has(name)) {
      throw new Error('Unexpected file in approved frontend: ' + name);
    }
    const digest = createHash('sha256')
      .update(await readFile(path))
      .digest('hex');
    if (digest !== expected.get(name)) {
      throw new Error('Approved frontend file has changed: ' + name);
    }
    expected.delete(name);
  }
}

try {
  const manifest = await readFile(
    join(frontend, 'approved-build.sha256'),
    'utf8',
  );
  const expected = new Map(
    manifest
      .trimEnd()
      .split(/\r?\n/)
      .map((line) => [line.slice(66), line.slice(0, 64)]),
  );
  const count = expected.size;
  if (!expected.has('index.html'))
    throw new Error('Invalid approved frontend manifest.');
  await verifyFiles(approved, expected);
  if (expected.size) {
    throw new Error(
      'Approved frontend files are missing: ' + [...expected.keys()].join(', '),
    );
  }
  console.info('Approved frontend verified (' + count + ' files): ' + approved);
} catch (error) {
  console.error(error.message);
  console.error(
    'Restore the approved snapshot at artifacts/frontend-active before serving the site.',
  );
  process.exitCode = 1;
}
