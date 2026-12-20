import assert from 'node:assert/strict'
import test from 'node:test'
import { aiApi, setToken } from '../src/lib/api.ts'
import { buildAIChatRequest, buildAIContextSelection } from '../src/ai/contextSelection.ts'

test('AI request includes only the explicitly selected context categories', () => {
  const categories = ['public_tournaments', 'registration_management']
  const request = buildAIChatRequest('Summarize registrations.', categories)

  assert.deepEqual(request, {
    message: 'Summarize registrations.',
    context: { categories: ['public_tournaments', 'registration_management'] },
  })
  assert.equal('public_tournament_ids' in request.context, false)
  assert.equal('registration_tournament_ids' in request.context, false)
})

test('AI request omits context when no categories are selected', () => {
  assert.deepEqual(buildAIChatRequest('A general question.', []), {
    message: 'A general question.',
  })
  assert.equal(buildAIContextSelection([]), undefined)
})

test('context request construction copies the selected categories', () => {
  const categories = ['assigned_scorer_matches']
  const request = buildAIChatRequest('Which matches are assigned to me?', categories)
  categories.push('organization_profiles')

  assert.deepEqual(request.context, { categories: ['assigned_scorer_matches'] })
})

test('organization selections include only positive IDs with their category', () => {
  const request = buildAIChatRequest(
    'Summarize these organizations.',
    ['organization_profiles'],
    [17, 29],
  )

  assert.deepEqual(request, {
    message: 'Summarize these organizations.',
    context: {
      categories: ['organization_profiles'],
      organization_ids: [17, 29],
    },
  })
})

test('AI chat serializes selected organization IDs without organization metadata', async (t) => {
  const token = 'synthetic-bearer-token'
  const request = buildAIChatRequest(
    'Summarize these organizations.',
    ['organization_profiles'],
    [17, 29],
  )
  let fetchArgs

  setToken(token)
  t.after(() => setToken(null))
  t.mock.method(globalThis, 'fetch', async (...args) => {
    fetchArgs = args
    return new Response(
      JSON.stringify({ reply: 'Synthetic response.', provider: 'ollama', model: 'test-model' }),
      { status: 200, headers: { 'Content-Type': 'application/json' } },
    )
  })

  await aiApi.chat(request)

  assert.equal(fetchArgs[0], '/api/v1/ai/chat')
  assert.equal(fetchArgs[1].method, 'POST')
  assert.equal(new Headers(fetchArgs[1].headers).get('Authorization'), `Bearer ${token}`)
  assert.deepEqual(JSON.parse(fetchArgs[1].body), {
    message: 'Summarize these organizations.',
    context: {
      categories: ['organization_profiles'],
      organization_ids: [17, 29],
    },
  })
})

test('organization IDs require the organization category and respect backend limits', () => {
  assert.throws(() => buildAIContextSelection([], [1]), /require the organization_profiles category/)
  assert.throws(
    () => buildAIContextSelection(['organization_profiles'], [1, 1]),
    /positive, unique integers/,
  )
  assert.throws(
    () => buildAIContextSelection(['organization_profiles'], [0]),
    /positive, unique integers/,
  )
  assert.throws(
    () => buildAIContextSelection(['organization_profiles'], [1, 2, 3, 4, 5]),
    /at most four organization IDs/,
  )
})
