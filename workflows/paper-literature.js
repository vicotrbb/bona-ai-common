export const meta = {
  name: 'paper-literature',
  description: 'Search the literature for a research question from four angles, then argue that it has already been done',
  whenToUse: 'Phase 2 of the bona:paper skill. Runs five agents.',
  phases: [
    { title: 'Search', detail: 'four librarians, one angle each, blind to each other' },
    { title: 'Overlap', detail: 'one reader opens the closest works and argues the question is answered' },
  ],
}

// args: { repo, script, question, angles? }. Absolute paths; `script` is paper.py.
const input = args && typeof args === 'object' ? args : {}
if (!input.repo || !input.script || !input.question) {
  return { verdict: 'not-run', reason: 'needs args {repo, script, question}' }
}

const ANGLES = (Array.isArray(input.angles) && input.angles.length ? input.angles : [
  "the field's own terms for the problem",
  'a neighbouring field that solves the same problem under another name',
  'the mechanism or proof technique, described plainly',
  'surveys, benchmarks and the strongest current baselines',
])
if (ANGLES.length > 5) log(`Only the first 5 of ${ANGLES.length} angles are searched`)
const angles = ANGLES.slice(0, 5)

const WORK = {
  type: 'object',
  properties: {
    id: { type: 'string', description: 'DOI or arXiv id copied from a result' },
    title: { type: 'string' },
    year: { type: 'integer' },
    does: { type: 'string', description: 'What it does, from the text you read' },
    read: { enum: ['abstract', 'full text'] },
    overlap: { enum: ['same question', 'close', 'background'] },
  },
  required: ['id', 'title', 'does', 'read', 'overlap'],
}
const FOUND = {
  type: 'object',
  properties: {
    works: { type: 'array', items: WORK, description: 'At most 12, closest first' },
    queries: { type: 'array', items: { type: 'string' } },
    gaps: { type: 'array', items: { type: 'string' }, description: 'Indexes that did not answer, texts behind a paywall' },
    recalled: { type: 'array', items: { type: 'string' }, description: 'Remembered but not found' },
  },
  required: ['works', 'queries', 'gaps'],
}
const OVERLAP = {
  type: 'object',
  properties: {
    strongest_case: { type: 'string', description: 'The best argument that this has been done, naming the works' },
    answered_by: { type: 'array', items: { type: 'string' }, description: 'Ids that already answer the question, if any' },
    left_over: { type: 'string', description: 'What no opened work covers' },
    closest: { type: 'array', items: WORK },
    unread: { type: 'array', items: { type: 'string' }, description: 'Ids you could not open in full' },
  },
  required: ['strongest_case', 'answered_by', 'left_over', 'closest', 'unread'],
}
const place = `Paper repository: \`${input.repo}\`. Search tool: \`python3 "${input.script}" -C "${input.repo}" search "<query>"\`.`

phase('Search')
const found = await parallel(angles.map((angle, i) => () =>
  agent(`Research question: ${input.question}\n\nYour angle: ${angle}\n\n${place}\n\nOther librarians cover the other angles.`,
    { label: `search ${i + 1}`, phase: 'Search', agentType: 'bona:paper-librarian', schema: FOUND })))

const missing = angles.filter((_, i) => !found[i])
const reports = found.filter(Boolean)
const works = new Map()
for (const work of reports.flatMap((r) => r.works)) {
  const key = work.id.toLowerCase().replace(/^(https?:\/\/(dx\.)?doi\.org\/|doi:|arxiv:)/, '')
  const old = works.get(key)
  works.set(key, { ...(old && old.read === 'full text' ? old : work), id: key, seen: (old ? old.seen : 0) + 1 })
}
const gaps = reports.flatMap((r) => r.gaps)
const queries = reports.flatMap((r) => r.queries)
const recalled = reports.flatMap((r) => r.recalled || [])
if (!works.size) return { verdict: 'incomplete', missing, works: [], queries, gaps, recalled, overlap: null }

const rank = { 'same question': 0, close: 1, background: 2 }
const ordered = [...works.values()].sort((a, b) => rank[a.overlap] - rank[b.overlap] || b.seen - a.seen)

phase('Overlap')
const overlap = await agent(`Research question: ${input.question}

Argue, as strongly as the texts allow, that this question has already been answered. Open the closest works below in full where you can, follow what they cite and what cites them, and search again if a work points at something nearer. Then say what is left over. If nothing is left, say so plainly: that is a useful result.

${place}

Works found, closest first:
${ordered.slice(0, 25).map((w) => `- ${w.id}: ${w.title} (${w.year || 'n.d.'}). ${w.does} [${w.overlap}, read: ${w.read}]`).join('\n')}`,
  { label: 'overlap', phase: 'Overlap', agentType: 'bona:paper-librarian', schema: OVERLAP })

return {
  verdict: missing.length || !overlap ? 'incomplete' : 'searched',
  missing: overlap ? missing : [...missing, 'overlap'],
  works: ordered, overlap, queries, gaps, recalled,
}
