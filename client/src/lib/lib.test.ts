import { errorMessage } from './api'
import { clearTokens, getAccessToken, getRefreshToken, hasSession, setTokens } from './auth'
import { bulletsToMarkdown, formatSeconds, scoreTone, topicName } from './format'
import { parseBlock } from './sse'

describe('sse parseBlock', () => {
  it('reads event name and JSON data', () => {
    expect(parseBlock('event: token\ndata: {"text": "Hi "}')).toEqual({
      event: 'token',
      data: { text: 'Hi ' },
    })
  })
  it('ignores blocks without data or with broken JSON', () => {
    expect(parseBlock('event: ping')).toBeNull()
    expect(parseBlock('event: x\ndata: {oops')).toBeNull()
  })
})

describe('auth token store', () => {
  afterEach(() => {
    clearTokens()
  })
  it('keeps the access token in memory and the refresh token in localStorage', () => {
    setTokens({ access_token: 'a1', refresh_token: 'r1' })
    expect(getAccessToken()).toBe('a1')
    expect(localStorage.getItem('grillme.refresh')).toBe('r1')
    expect(hasSession()).toBe(true)
  })
  it('clears both on logout', () => {
    setTokens({ access_token: 'a1', refresh_token: 'r1' })
    clearTokens()
    expect(getAccessToken()).toBeNull()
    expect(getRefreshToken()).toBeNull()
    expect(hasSession()).toBe(false)
  })
})

describe('errorMessage', () => {
  it('uses the API detail string', () => {
    expect(errorMessage({ detail: 'Invalid email or password' }, 401)).toBe(
      'Invalid email or password',
    )
  })
  it('summarises validation errors', () => {
    const body = { detail: [{ loc: ['body', 'password'], msg: 'too short' }] }
    expect(errorMessage(body, 422)).toBe('password: too short')
  })
  it('has friendly messages for rate limits and server errors', () => {
    expect(errorMessage(undefined, 429)).toMatch(/going a bit fast/)
    expect(errorMessage(undefined, 503)).toMatch(/our side/)
  })
})

describe('format helpers', () => {
  it('maps scores to tones on 10 and 100 point scales', () => {
    expect(scoreTone(8)).toBe('good')
    expect(scoreTone(5.5)).toBe('ok')
    expect(scoreTone(3)).toBe('weak')
    expect(scoreTone(72, 100)).toBe('good')
  })
  it('formats seconds and topic names', () => {
    expect(formatSeconds(125)).toBe('2:05')
    expect(topicName('dbms')).toBe('Databases')
    expect(topicName('unknown-topic')).toBe('unknown-topic')
  })
})

it('turns typed bullets into a Markdown list', () => {
  expect(bulletsToMarkdown('• one\n  • two\n- three • four')).toBe('- one\n- two\n- three • four')
})
