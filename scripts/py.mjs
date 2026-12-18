// Runs Python from the project's virtual environment on any OS:  node scripts/py.mjs <python args>
// Example: node scripts/py.mjs -m app.migrate   (runs inside the backend/ folder)
import { spawnSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const backend = join(root, 'backend');
const py = ['Scripts/python.exe', 'bin/python'].map((p) => join(backend, '.venv', p)).find(existsSync);
if (!py) { console.error('\nPython environment not found. Run:  npm run install:all\n'); process.exit(1); }
if (!existsSync(join(backend, '.env'))) console.error('\nNote: backend/.env is missing. Copy backend/.env.example to backend/.env and fill it in (see README, step 3).\n');
const r = spawnSync(py, process.argv.slice(2), { cwd: backend, stdio: 'inherit' });
process.exit(r.status ?? 1);
