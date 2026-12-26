import axios, { type AxiosError, type InternalAxiosRequestConfig } from 'axios'
import type { ApiErrorEnvelope, TokenResponse } from '../types/api'

const RAW_BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? ''
export const API_BASE_URL = RAW_BASE_URL.replace(/\/+$/, '')

// Access tokens live strictly in memory — never in localStorage or sessionStorage.
let accessToken: string | null = null
let onAuthCleared: (() => void) | null = null
let refreshInFlight: Promise<string | null> | null = null

export function setAccessToken(token: string | null): void {
  accessToken = token
}

export function getAccessToken(): string | null {
  return accessToken
}

export function registerAuthClearedHandler(handler: (() => void) | null): void {
  onAuthCleared = handler
}

export class ApiClientError extends Error {
  readonly status: number
  readonly code: string
  readonly correlationId?: string
  readonly details: Record<string, unknown>

  constructor(params: {
    status: number
    code: string
    message: string
    correlationId?: string
    details?: Record<string, unknown>
  }) {
    super(params.message)
    this.name = 'ApiClientError'
    this.status = params.status
    this.code = params.code
    this.correlationId = params.correlationId
    this.details = params.details ?? {}
  }
}

export function normalizeApiError(error: unknown): ApiClientError {
  if (error instanceof ApiClientError) return error
  if (axios.isAxiosError(error)) {
    const axiosErr = error as AxiosError<Partial<ApiErrorEnvelope>>
    const status = axiosErr.response?.status ?? 0
    const env = axiosErr.response?.data?.error
    if (env && typeof env.message === 'string') {
      return new ApiClientError({
        status,
        code: env.code || 'API_ERROR',
        message: env.message,
        correlationId: env.correlation_id ?? undefined,
        details: env.details ?? {},
      })
    }
    if (status === 0) {
      return new ApiClientError({
        status: 0,
        code: 'NETWORK_ERROR',
        message: 'Unable to reach the MarketPilot AI backend server.',
      })
    }
    return new ApiClientError({
      status,
      code: 'HTTP_ERROR',
      message: axiosErr.message || `Request failed with status ${status}.`,
    })
  }
  if (error instanceof Error) {
    return new ApiClientError({
      status: 0,
      code: 'UNKNOWN_ERROR',
      message: error.message,
    })
  }
  return new ApiClientError({
    status: 0,
    code: 'UNKNOWN_ERROR',
    message: 'An unexpected error occurred.',
  })
}

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  withCredentials: true,
  headers: {
    'Content-Type': 'application/json',
  },
  timeout: 30000,
})

const AUTH_NO_RETRY_PATHS = [
  '/api/v1/auth/login',
  '/api/v1/auth/register',
  '/api/v1/auth/refresh',
  '/api/v1/auth/logout',
]

function isNoRetryPath(url: string | undefined): boolean {
  if (!url) return false
  return AUTH_NO_RETRY_PATHS.some((p) => url.includes(p))
}

export async function refreshAccessToken(): Promise<string | null> {
  if (refreshInFlight) return refreshInFlight
  refreshInFlight = (async () => {
    try {
      const response = await axios.post<TokenResponse>(
        `${API_BASE_URL}/api/v1/auth/refresh`,
        undefined,
        {
          withCredentials: true,
          timeout: 15000,
          headers: { 'Content-Type': 'application/json' },
        },
      )
      const nextToken = response.data.access_token
      setAccessToken(nextToken)
      return nextToken
    } catch {
      setAccessToken(null)
      return null
    } finally {
      refreshInFlight = null
    }
  })()
  return refreshInFlight
}

apiClient.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  if (accessToken && !config.headers.Authorization) {
    config.headers.Authorization = `Bearer ${accessToken}`
  }
  return config
})

interface RetryableConfig extends InternalAxiosRequestConfig {
  _mpRetried?: boolean
}

apiClient.interceptors.response.use(
  (response) => response,
  async (error: unknown) => {
    if (axios.isAxiosError(error) && error.response?.status === 401 && error.config) {
      const cfg = error.config as RetryableConfig
      if (!cfg._mpRetried && !isNoRetryPath(cfg.url)) {
        cfg._mpRetried = true
        const nextToken = await refreshAccessToken()
        if (nextToken) {
          cfg.headers.Authorization = `Bearer ${nextToken}`
          return apiClient.request(cfg)
        }
        onAuthCleared?.()
      }
    }
    return Promise.reject(normalizeApiError(error))
  },
)
