// Workflow logic with stub agents: node --test tests/workflows.test.mjs
import { readFileSync } from 'node:fs'
import test from 'node:test'
import assert from 'node:assert/strict'

const AsyncFunction = (async () => {}).constructor

/** Run a workflow with `replies` keyed by agent label. A missing reply is an agent that died. */
async function run(name, args, replies) {
  const source = readFileSync(new URL(`../workflows/${name}.js`, import.meta.url), 'utf8')
  assert.match(source, /^export const meta = \{/)
  const calls = []
  const agent = async (prompt, options) => {
    calls.push({ ...options, prompt })
    const reply = replies[options.label]
    if (reply instanceof Error) throw reply
    return reply ?? null
  }
  const parallel = (thunks) => Promise.all(thunks.map((t) => t().catch(() => null)))
  const pipeline = (items, ...stages) => Promise.all(items.map(async (item, i) => {
    let value = item
    try { for (const stage of stages) value = await stage(value, item, i) } catch { return null }
    return value
  }))
  const body = source.replace(/^export const meta/, 'const meta')
  const result = await new AsyncFunction('agent', 'parallel', 'pipeline', 'phase', 'log', 'args', body)(
    agent, parallel, pipeline, () => {}, () => {}, args)
  return { result, calls, labels: calls.map((c) => c.label) }
}

const args = { repo: '/r', script: '/s/paper.py', question: 'q' }
const gates = { exit_code: 0, output: '', has_experiment: true, has_theorem: true }
const finding = { severity: 'overstated', where: 'main.tex:9', claim: 'c', evidence: 'e', gap: 'g', to_close: 't' }
const one = { findings: [finding], clean: ['units'] }
const none = { findings: [], clean: [] }
const rerun = { commit: 'abc', instruction_gaps: [], comparisons: [] }

test('review: a full run uses eight agents and keeps every verdict', async () => {
  const { result, calls } = await run('paper-review', args, {
    gates, rerun, 'review claims': one, 'review method': one, 'review statements': one,
    'check claims': { verdicts: [{ number: 1, stands: true, reason: 'seen' }] },
    'check method': { verdicts: [{ number: 1, stands: false, reason: 'misread' }] },
    'check statements': { verdicts: [] },
  })
  assert.equal(calls.length, 8)
  assert.equal(result.verdict, 'reviewed')
  assert.deepEqual(result.findings.map((f) => f.stands), [true, false, null])
})

test('review: a dead referee, second reader or rerun is never a clean result', async () => {
  const { result } = await run('paper-review', args, {
    gates, 'review claims': one, 'review method': new Error('died'), 'review statements': none, 'check claims': new Error('died'),
  })
  assert.equal(result.verdict, 'incomplete')
  assert.deepEqual(result.missing, ['method', 'rerun'])
  assert.equal(result.findings[0].stands, null)
})

test('review: stops at a failed gate unless told otherwise', async () => {
  const failed = { ...gates, exit_code: 1 }
  const stopped = await run('paper-review', args, { gates: failed })
  assert.equal(stopped.result.verdict, 'gates-failed')
  assert.deepEqual(stopped.labels, ['gates'])
  const forced = await run('paper-review', { ...args, despite_gates: true }, { gates: failed })
  assert.ok(forced.labels.includes('review claims'))
})

test('review: a theory paper has no method lens and no rerun', async () => {
  const { labels } = await run('paper-review', args, { gates: { ...gates, has_experiment: false }, 'review claims': none, 'review statements': none })
  assert.deepEqual(labels, ['gates', 'review claims', 'review statements'])
})

const work = (id, overlap, read = 'abstract') => ({ id, title: id, does: 'd', read, overlap })
const overlap = { strongest_case: 's', answered_by: [], left_over: 'l', closest: [], unread: [] }

test('literature: merges the same work across angles and puts the closest first', async () => {
  const { result, calls } = await run('paper-literature', args, {
    'search 1': { works: [work('10.1/A', 'background')], queries: ['a'], gaps: [] },
    'search 2': { works: [work('https://doi.org/10.1/a', 'background', 'full text'), work('arXiv:2401.1', 'same question')], queries: ['b'], gaps: ['crossref'] },
    'search 3': { works: [], queries: [], gaps: [] }, 'search 4': { works: [], queries: [], gaps: [] }, overlap,
  })
  assert.equal(calls.length, 5)
  assert.equal(result.verdict, 'searched')
  assert.deepEqual(result.works.map((w) => [w.id, w.seen, w.read]), [['2401.1', 1, 'abstract'], ['10.1/a', 2, 'full text']])
  assert.deepEqual(result.gaps, ['crossref'])
})

test('literature: a missing angle or overlap reader makes it incomplete', async () => {
  const { result } = await run('paper-literature', args, { 'search 1': { works: [work('10.1/a', 'close')], queries: [], gaps: [] } })
  assert.equal(result.verdict, 'incomplete')
  assert.equal(result.missing.length, 4)
  assert.equal(result.missing.at(-1), 'overlap')
})

test('both refuse to start without their arguments', async () => {
  for (const name of ['paper-review', 'paper-literature']) assert.equal((await run(name, undefined, {})).result.verdict, 'not-run')
})
