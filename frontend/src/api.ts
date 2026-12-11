import { useEffect, useState } from 'react'

export type Role = 'admin' | 'sales' | 'support' | 'ai_engineer'
export type User = { id: number; username: string; full_name: string; role: Role }
export type Session = { access_token: string; token_type: string; user: User }
export type Row = Record<string, unknown>
const baseUrl = (import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000').replace(/\/$/, '')

export class ApiError extends Error {
  constructor(readonly status: number, message: string) { super(message) }
}
export function errorText(error: unknown) {
  return error instanceof Error ? error.message : 'Không thể hoàn thành thao tác.'
}
export async function requestResponse(path: string, session: Session | null, options: RequestInit = {}): Promise<Response> {
  const headers = new Headers(options.headers)
  if (session) headers.set('Authorization', `Bearer ${session.access_token}`)
  if (options.body && !(options.body instanceof FormData)) headers.set('Content-Type', 'application/json')
  let response: Response
  try {
    response = await fetch(baseUrl + path, { ...options, headers })
  } catch (error) {
    if (options.signal?.aborted) throw error
    throw new Error('Không kết nối được FastAPI. Kiểm tra địa chỉ máy chủ ' + baseUrl, {cause:error})
  }
  if (!response.ok) {
    if (response.status === 401 && session) window.dispatchEvent(new Event('crm:expired'))
    const payload = await response.json().catch(() => null)
    const detail = payload?.detail
    const message = Array.isArray(detail) ? detail.map(item => `${item.loc?.at(-1) ?? ''} ${item.msg}`).join(' · ') : detail
    throw new ApiError(response.status, typeof message === 'string' ? message : `API trả về HTTP ${response.status}`)
  }
  return response
}
export async function api<T>(path: string, session: Session | null, options: RequestInit = {}): Promise<T> {
  const response = await requestResponse(path, session, options)
  return (response.status === 204 ? undefined : await response.json()) as T
}
export function write<T>(path: string, session: Session | null, method: string, data?: unknown) {
  return api<T>(path, session, { method, body: data === undefined ? undefined : data instanceof FormData ? data : JSON.stringify(data) })
}
export function useResource<T>(path: string | null, session: Session) {
  const [version, setVersion] = useState(0)
  const key = [path, version].join(':')
  const [response, setResponse] = useState<{key: string; data?: T; error?: string}>()
  useEffect(() => {
    if (!path) return
    const controller = new AbortController()
    api<T>(path, session, { signal: controller.signal }).then(data => {
      if (!controller.signal.aborted) setResponse({ key, data })
    }).catch(error => {
      if (!controller.signal.aborted) setResponse({ key, error: errorText(error) })
    })
    return () => controller.abort()
  }, [path, session, key])
  const current = response?.key === key ? response : undefined
  return { data: current?.data, error: current?.error, loading: Boolean(path && !current), reload: () => setVersion(v => v + 1) }
}
export const providers = [
  ['mock','Mock'], ['openrouter','OpenRouter'], ['openrouter_secondary','OpenRouter phụ'],
  ['groq','Groq'], ['cerebras','Cerebras'], ['nvidia','NVIDIA NIM'], ['gemini','Gemini'], ['openai','OpenAI'],
] as const
export const dateText = (date: unknown) => typeof date === 'string' && !Number.isNaN(Date.parse(date))
  ? new Intl.DateTimeFormat('vi-VN', {dateStyle:'short', timeStyle:'short', timeZone:'Asia/Ho_Chi_Minh'}).format(new Date(date)) : '—'
export const money = (value: unknown) => typeof value === 'number' ? new Intl.NumberFormat('vi-VN', {style:'currency',currency:'VND'}).format(value) : '—'
export const usd = (value: unknown) => typeof value === 'number' ? '$' + value.toFixed(6) : '—'
export const percent = (value: number) => new Intl.NumberFormat('vi-VN',{style:'percent',maximumFractionDigits:1}).format(value)
