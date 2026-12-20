import assert from 'node:assert/strict'
import test from 'node:test'
import { aiApi, ApiError, setToken, tournamentsApi } from '../src/lib/api.ts'

test('AI chat uses the authenticated POST helper and serializes only the request contract', async (t) => {
  const token = 'synthetic-bearer-token'
  const chatRequest = {
    message: 'Summarize this tournament.',
    context: {
      categories: ['public_tournaments'],
      public_tournament_ids: [42],
    },
  }
  const chatResponse = {
    reply: 'A synthetic tournament.',
    provider: 'ollama',
    model: 'qwen3:1.7b',
  }
  let fetchArgs

  setToken(token)
  t.after(() => setToken(null))
  t.mock.method(globalThis, 'fetch', async (...args) => {
    fetchArgs = args
    return new Response(JSON.stringify(chatResponse), {
      status: 200,
      headers: { 'Content-Type': 'application/json' },
    })
  })

  const result = await aiApi.chat(chatRequest)

  assert.equal(fetchArgs[0], '/api/v1/ai/chat')
  assert.equal(fetchArgs[1].method, 'POST')
  assert.equal(new Headers(fetchArgs[1].headers).get('Authorization'), `Bearer ${token}`)
  assert.equal(new Headers(fetchArgs[1].headers).get('Content-Type'), 'application/json')
  assert.deepEqual(JSON.parse(fetchArgs[1].body), chatRequest)
  assert.deepEqual(Object.keys(JSON.parse(fetchArgs[1].body)), ['message', 'context'])
  assert.equal(fetchArgs[1].body.includes(token), false)
  assert.deepEqual(result, chatResponse)
})

test('AI chat preserves normalized API errors', async (t) => {
  let serializedBody
  t.mock.method(globalThis, 'fetch', async (_input, init) => {
    serializedBody = init.body
    return new Response(JSON.stringify({ detail: 'Requested context is unavailable.' }), {
      status: 404,
      statusText: 'Not Found',
      headers: { 'Content-Type': 'application/json' },
    })
  })

  await assert.rejects(
    aiApi.chat({ message: 'Summarize this.' }),
    (error) =>
      error instanceof ApiError &&
      error.status === 404 &&
      error.message === 'Requested context is unavailable.',
  )
  assert.deepEqual(JSON.parse(serializedBody), { message: 'Summarize this.' })
})

test('AI chat rejects invalid selections without modifying or sending them', async (t) => {
  let fetchCalls = 0
  t.mock.method(globalThis, 'fetch', async () => {
    fetchCalls += 1
    return new Response('{}', { status: 200 })
  })

  const sparseIds = []
  sparseIds.length = 1
  const invalidRequests = [
    { message: '   ' },
    { message: 'x'.repeat(4001) },
    { message: 'x', user_id: 7 },
    { message: 'x', context: { categories: ['invalid'] } },
    { message: 'x', context: { categories: null } },
    {
      message: 'x',
      context: {
        categories: ['public_tournaments'],
        public_tournament_ids: null,
      },
    },
    { message: 'x', context: { categories: [], user_id: 7 } },
    {
      message: 'x',
      context: {
        categories: ['public_tournaments'],
        owned_tournament_ids: [1],
      },
    },
    {
      message: 'x',
      context: {
        categories: ['public_tournaments'],
        public_tournament_ids: [1, 1],
      },
    },
    {
      message: 'x',
      context: {
        categories: ['public_tournaments'],
        public_tournament_ids: [0],
      },
    },
    {
      message: 'x',
      context: {
        categories: ['public_tournaments'],
        public_tournament_ids: [1.5],
      },
    },
    {
      message: 'x',
      context: {
        categories: ['public_tournaments'],
        public_tournament_ids: sparseIds,
      },
    },
    {
      message: 'x',
      context: {
        categories: ['public_tournaments'],
        public_tournament_ids: [1, 2, 3, 4, 5],
      },
    },
    {
      message: 'x',
      context: {
        categories: [
          'public_tournaments',
          'owned_tournaments',
          'registration_management',
          'assigned_scorer_matches',
          'organization_profiles',
          'public_tournaments',
        ],
      },
    },
  ]

  for (const request of invalidRequests) {
    await assert.rejects(aiApi.chat(request))
  }
  assert.equal(fetchCalls, 0)
})

test('tournamentsApi.scorers fetches minimal scorer list with auth header', async (t) => {
  const token = 'synthetic-bearer-token'
  const scorers = [{ id: 5, name: 'Referee Hasan', role: 'scorer' }]
  let fetchArgs

  setToken(token)
  t.after(() => setToken(null))
  t.mock.method(globalThis, 'fetch', async (...args) => {
    fetchArgs = args
    return new Response(JSON.stringify(scorers), {
      status: 200,
      headers: { 'Content-Type': 'application/json' },
    })
  })

  const result = await tournamentsApi.scorers(42)

  assert.equal(fetchArgs[0], '/api/v1/tournaments/42/scorers')
  assert.equal(new Headers(fetchArgs[1].headers).get('Authorization'), `Bearer ${token}`)
  assert.deepEqual(result, scorers)
})
