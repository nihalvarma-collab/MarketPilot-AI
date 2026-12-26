import '@testing-library/jest-dom/vitest'
import { configure } from '@testing-library/react'

// Lazy-loaded route chunks (e.g. Dashboard + Recharts) can exceed 1s under parallel jsdom workers.
configure({ asyncUtilTimeout: 3000 })

// Node 26 exposes an uninitialized global localStorage when --localstorage-file is omitted,
// shadowing jsdom's Storage instance. Provide a clean in-memory Storage shim for tests.
function createMemoryStorage(): Storage {
  const store = new Map<string, string>()
  return {
    get length() {
      return store.size
    },
    clear() {
      store.clear()
    },
    getItem(key: string) {
      return store.get(key) ?? null
    },
    key(index: number) {
      return Array.from(store.keys())[index] ?? null
    },
    removeItem(key: string) {
      store.delete(key)
    },
    setItem(key: string, value: string) {
      store.set(key, String(value))
    },
  }
}

if (typeof window !== 'undefined') {
  if (!window.localStorage || typeof window.localStorage.clear !== 'function') {
    const ls = createMemoryStorage()
    Object.defineProperty(window, 'localStorage', { value: ls, configurable: true, writable: true })
    Object.defineProperty(globalThis, 'localStorage', { value: ls, configurable: true, writable: true })
  }
  if (!window.sessionStorage || typeof window.sessionStorage.clear !== 'function') {
    const ss = createMemoryStorage()
    Object.defineProperty(window, 'sessionStorage', { value: ss, configurable: true, writable: true })
    Object.defineProperty(globalThis, 'sessionStorage', { value: ss, configurable: true, writable: true })
  }
}

// Recharts ResponsiveContainer relies on ResizeObserver, which jsdom does not ship.
class ResizeObserverMock {
  observe() {}
  unobserve() {}
  disconnect() {}
}

if (typeof window !== 'undefined' && !('ResizeObserver' in window)) {
  Object.defineProperty(window, 'ResizeObserver', {
    writable: true,
    value: ResizeObserverMock,
  })
}
