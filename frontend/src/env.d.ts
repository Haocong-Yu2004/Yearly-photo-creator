/// <reference types="vite/client" />

declare global {
  interface Window {
    pywebview?: {
      api?: Record<string, (...args: any[]) => any>
    }
  }
}

export {}
