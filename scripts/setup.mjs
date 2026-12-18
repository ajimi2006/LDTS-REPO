// One-time setup on any OS: creates backend/.venv, installs Python packages, installs web packages.
import { spawnSync } from 'node:child_process';
import { existsSync, copyFileSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
// shell:false everywhere except npm on Windows (npm is a .cmd file). Paths are passed as separate arguments, so folder names with spaces or brackets are fine.
const run = (cmd, args, cwd = root, shell = false) => { const r = spawnSync(cmd, args, { cwd, stdio: 'inherit', shell }); if (r.status !== 0) { console.error(`\nFailed: ${cmd} ${args.join(' ')}\n`); process.exit(1); } };

const pythonCmd = ['python3', 'python', 'py'].find((c) => spawnSync(c, ['--version']).status === 0);
if (!pythonCmd) { console.error('\nPython 3.11+ was not found. Install it from https://www.python.org/downloads/ (tick "Add Python to PATH" on Windows), then run this again.\n'); process.exit(1); }
console.log(`Using ${pythonCmd}`);
if (!existsSync(join(root, 'backend', '.venv'))) run(pythonCmd, ['-m', 'venv', join('backend', '.venv')]);
const py = ['Scripts/python.exe', 'bin/python'].map((p) => join(root, 'backend', '.venv', p)).find(existsSync);
run(py, ['-m', 'pip', 'install', '-r', join('backend', 'requirements-dev.txt')]);
run('npm', ['install'], join(root, 'web'), process.platform === 'win32');
const env = join(root, 'backend', '.env');
if (!existsSync(env)) { copyFileSync(join(root, 'backend', '.env.example'), env); console.log('\nCreated backend/.env  ->  open it and fill in DATABASE_URL and JWT_SECRET (README, step 3).'); }
console.log('\nSetup finished. Next: README step 3.');
