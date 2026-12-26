import { describe, expect, it, vi, beforeEach } from 'vitest'
import axios, { AxiosError, AxiosHeaders } from 'axios'
import {
  ApiClientError,
  getAccessToken,
  normalizeApiError,
  setAccessToken,
} from '../services/apiClient'
import { hasPermission } from '../lib/constants'
import { createIdempotencyKey, formatCurrency, slugify } from '../lib/format'

describe('apiClient & security helpers', () => {
  beforeEach(() => {
    setAccessToken(null)
    window.localStorage.clear()
    vi.restoreAllMocks()
  })

  it('keeps access tokens strictly in memory and never persists them in localStorage', () => {
    setAccessToken('header.payload.signature')
    expect(getAccessToken()).toBe('header.payload.signature')
    expect(window.localStorage.length).toBe(0)
    expect(window.sessionStorage.length).toBe(0)

    setAccessToken(null)
    expect(getAccessToken()).toBeNull()
  })

  it('normalizes backend error envelopes with code and correlation ID', () => {
    const axiosErr = new AxiosError(
      'Conflict',
      'ERR_BAD_REQUEST',
      undefined,
      undefined,
      {
        status: 409,
        statusText: 'Conflict',
        headers: new AxiosHeaders(),
        config: { headers: new AxiosHeaders() },
        data: {
          error: {
            code: 'APPROVAL_PAYLOAD_MISMATCH',
            message: 'Payload hash mismatch.',
            correlation_id: 'req_abc123',
            details: { approval_id: 'ap-1' },
          },
        },
      },
    )
    vi.spyOn(axios, 'isAxiosError').mockReturnValue(true)

    const normalized = normalizeApiError(axiosErr)
    expect(normalized).toBeInstanceOf(ApiClientError)
    expect(normalized.status).toBe(409)
    expect(normalized.code).toBe('APPROVAL_PAYLOAD_MISMATCH')
    expect(normalized.message).toBe('Payload hash mismatch.')
    expect(normalized.correlationId).toBe('req_abc123')
  })

  it('matches backend RBAC permission boundaries', () => {
    expect(hasPermission('viewer', 'run_campaigns')).toBe(false)
    expect(hasPermission('marketer', 'run_campaigns')).toBe(true)
    expect(hasPermission('marketer', 'approve_actions')).toBe(false)
    expect(hasPermission('approver', 'approve_actions')).toBe(true)
    expect(hasPermission('approver', 'run_campaigns')).toBe(false)
    expect(hasPermission('admin', 'manage_org')).toBe(false)
    expect(hasPermission('owner', 'manage_org')).toBe(true)
  })

  it('generates distinct idempotency keys and formats currency/slugs', () => {
    const k1 = createIdempotencyKey('ui-wf')
    const k2 = createIdempotencyKey('ui-wf')
    expect(k1.startsWith('ui-wf-')).toBe(true)
    expect(k1).not.toBe(k2)
    expect(formatCurrency('5000.00')).toBe('$5,000.00')
    expect(slugify('BrewNest Coffee Co.!')).toBe('brewnest-coffee-co')
  })
})
