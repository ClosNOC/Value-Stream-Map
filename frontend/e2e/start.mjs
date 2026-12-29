// Starts the real program for the browser tests, with the built pages, the security rules and a
// data folder of its own, and trades its one-time code for the key.
//   node e2e/start.mjs [port] [folder]
import { spawn } from 'node:child_process'
import { mkdirSync, rmSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'

const port = process.argv[2] ?? '8010'
const data = join(import.meta.dirname, '..', 'test-results', process.argv[3] ?? 'data')
rmSync(data, { recursive: true, force: true })
mkdirSync(join(data, 'fake-claude'), { recursive: true })
const backend = join(import.meta.dirname, '..', '..', 'backend')
const python = process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python'
const program = spawn(join(backend, python), ['-m', 'vsm.launch', '--no-browser', '--port', port], {
  cwd: backend, stdio: ['ignore', 'pipe', 'inherit'],
  env: {
    ...process.env, VSM_DATA_DIR: data, VSM_DATABASE_URL: '', PYTHONPATH: join(backend, 'src'),
    // The tests must never touch the real assistants' settings on this computer.
    VSM_CLAUDE_DESKTOP_CONFIG: join(data, 'fake-claude', 'claude_desktop_config.json'),
    VSM_CLAUDE_COMMAND: 'no-claude-code-in-tests',
  },
})
let said = ''
program.stdout.on('data', async (part) => {
  const before = said
  said += part
  const code = said.match(/#code=(\S+)\s/)?.[1]
  if (!code || /#code=\S+\s/.test(before)) return
  if (process.argv[2]) { writeFileSync(join(data, 'code'), code); return } // the test uses the code itself
  for (;;) {
    try {
      const answer = await fetch(`http://127.0.0.1:${port}/api/session`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ code }) })
      writeFileSync(join(data, 'key'), (await answer.json()).key)
      return
    } catch { await new Promise((done) => setTimeout(done, 200)) }
  }
})
process.on('SIGTERM', () => program.kill())
