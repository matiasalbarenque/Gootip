import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const tsc = fileURLToPath(import.meta.resolve('typescript/bin/tsc'));
const buildArgs = [tsc, '-p', 'tsconfig.build.json', '--noEmitOnError'];
const children = new Set();
let stopping = false;

function stop(exitCode) {
  if (stopping) return;

  stopping = true;
  process.exitCode = exitCode;
  for (const child of children) child.kill('SIGTERM');
}

function run(args) {
  const child = spawn(process.execPath, args, { stdio: 'inherit' });
  children.add(child);

  return new Promise((resolve) => {
    child.once('error', (error) => console.error(error));
    child.once('close', (code) => {
      children.delete(child);
      resolve(code ?? 1);
    });
  });
}

process.once('SIGINT', () => stop(130));
process.once('SIGTERM', () => stop(143));

const buildExitCode = await run(buildArgs);
if (buildExitCode !== 0) stop(buildExitCode);

if (!stopping) {
  const exitCode = await Promise.race([
    run([...buildArgs, '--watch', '--preserveWatchOutput']),
    run(['--watch', '--watch-preserve-output', 'dist/build/server.js']),
  ]);
  stop(exitCode);
}
