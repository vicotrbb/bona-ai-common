export const meta = {
  name: 'paper-review',
  description: 'Review a paper once: run the gates, rerun the results in a clean checkout, referee it through up to three lenses, and check every finding',
  whenToUse: 'Phase 6 of the bona:paper skill, after the draft builds. Runs up to eight agents.',
  phases: [
    { title: 'Gates', detail: 'the mechanical checks, before anyone spends time reading' },
    { title: 'Rerun', detail: 'the results again, from a clean checkout' },
    { title: 'Review', detail: 'one referee per lens, with the code and the ledger' },
    { title: 'Second reader', detail: 'tries to refute each finding against the files' },
  ],
}

// Structure adapted from lab/workflows/preflight.js of daedalus-ai-common (Apache-2.0).
// args: { repo, script, skip_rerun?, despite_gates? }. Absolute paths; `script` is paper.py.
const input = args && typeof args === 'object' ? args : {}
if (!input.repo || !input.script) return { verdict: 'not-run', reason: 'needs args {repo, script}' }

const GATES = {
  type: 'object',
  properties: {
    exit_code: { type: 'integer' },
    output: { type: 'string', description: 'What the command printed, verbatim' },
    has_experiment: { type: 'boolean', description: 'paper.toml has an [experiment] table' },
    has_theorem: { type: 'boolean', description: 'a proofs/ directory exists' },
  },
  required: ['exit_code', 'output', 'has_experiment', 'has_theorem'],
}
const FINDINGS = {
  type: 'object',
  properties: {
    findings: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          severity: { enum: ['unsupported', 'overstated', 'unverifiable', 'question'] },
          where: { type: 'string', description: 'File and line' },
          claim: { type: 'string', description: 'What the paper says' },
          evidence: { type: 'string', description: 'What the files show, naming them' },
          gap: { type: 'string' },
          to_close: { type: 'string' },
        },
        required: ['severity', 'where', 'claim', 'evidence', 'gap', 'to_close'],
      },
    },
    clean: { type: 'array', items: { type: 'string' }, description: 'Checks that found nothing wrong' },
  },
  required: ['findings', 'clean'],
}
const VERDICTS = {
  type: 'object',
  properties: {
    verdicts: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          number: { type: 'integer' },
          stands: { type: 'boolean' },
          reason: { type: 'string', description: 'What you opened and what it showed' },
        },
        required: ['number', 'stands', 'reason'],
      },
    },
  },
  required: ['verdicts'],
}
const RERUN = {
  type: 'object',
  properties: {
    commit: { type: 'string' },
    machine: { type: 'string' },
    instruction_gaps: { type: 'array', items: { type: 'string' } },
    comparisons: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          claim: { type: 'string' },
          reported: { type: 'string' },
          reproduced: { type: 'string' },
          outcome: { enum: ['matches', 'differs', 'not-run'] },
          note: { type: 'string' },
        },
        required: ['claim', 'reported', 'reproduced', 'outcome'],
      },
    },
  },
  required: ['commit', 'instruction_gaps', 'comparisons'],
}

phase('Gates')
const names = 'references citations prior-art refutation statements proofs plan runs sanity numbers statistics build text'
const gates = await agent(`Run this command once and return its exit code and its output, word for word. Fix nothing and edit nothing.

python3 "${input.script}" -C "${input.repo}" check ${names}

Then say whether \`${input.repo}/paper.toml\` has an [experiment] table and whether \`${input.repo}/proofs\` exists.`,
  { label: 'gates', phase: 'Gates', schema: GATES, effort: 'low' })
if (!gates) return { verdict: 'not-run', reason: 'the gate agent returned nothing' }
if (gates.exit_code !== 0 && !input.despite_gates) {
  log('A gate did not pass, so no reviewer was started')
  return { verdict: 'gates-failed', gates }
}

const lenses = ['claims', ...(gates.has_experiment ? ['method'] : []), ...(gates.has_theorem ? ['statements'] : [])]
const rerunWanted = gates.has_experiment && !input.skip_rerun

const rerun = rerunWanted
  ? agent(`Reproduce this paper's results.\n\nRepository: \`${input.repo}\`\nClaims: the measured ones in \`claims.toml\`, those used in the abstract first.`,
      { label: 'rerun', phase: 'Rerun', agentType: 'bona:paper-replicator', schema: RERUN }).catch(() => null)
  : Promise.resolve(null)

const reviews = await pipeline(
  lenses,
  (lens) => agent(`Referee the paper in \`${input.repo}\`. Your lens: ${lens}. Other referees have the other lenses.`,
    { label: `review ${lens}`, phase: 'Review', agentType: 'bona:paper-skeptic', schema: FINDINGS }),
  async (review, lens) => {
    if (!review) return null
    if (!review.findings.length) return { lens, review, verdicts: [] }
    const checked = await agent(`A referee reported these findings about the paper in \`${input.repo}\`. Check each against the files and try to refute it: open the place it names and the evidence it cites. It stands only if you saw the gap yourself. Add no findings of your own, and answer for every number.

${review.findings.map((f, i) => `${i + 1}. [${f.severity}] ${f.where}\n   Paper: ${f.claim}\n   Files: ${f.evidence}\n   Gap: ${f.gap}`).join('\n')}`,
      { label: `check ${lens}`, phase: 'Second reader', schema: VERDICTS }).catch(() => null)
    return { lens, review, verdicts: checked ? checked.verdicts : [] }
  },
)
const reproduction = await rerun

const missing = lenses.filter((_, i) => !reviews[i])
if (rerunWanted && !reproduction) missing.push('rerun')
const findings = reviews.filter(Boolean).flatMap(({ lens, review, verdicts }) => review.findings.map((finding, i) => {
  const verdict = verdicts.find((v) => v.number === i + 1)
  // No verdict means nobody checked it, which is not the same as refuted.
  return { lens, ...finding, stands: verdict ? verdict.stands : null, reason: verdict ? verdict.reason : 'not checked' }
}))

return {
  verdict: missing.length ? 'incomplete' : 'reviewed',
  missing, findings, reproduction,
  clean: reviews.filter(Boolean).flatMap(({ lens, review }) => review.clean.map((line) => `${lens}: ${line}`)),
  gates: { exit_code: gates.exit_code },
}
