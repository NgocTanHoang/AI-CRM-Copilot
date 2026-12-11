import { requestResponse, type Session } from './api'
import type { ChatResult } from './contracts'

type ChatInput = { message: string; conversation_id: number | null; provider_override: string | null }
type StreamData = Partial<Pick<ChatResult, 'sql_table' | 'citations' | 'pending_action'>>
type StreamCallbacks = {
  status: (label: string) => void
  data: (data: StreamData) => void
  delta: (text: string) => void
}

export async function streamChat(session: Session, input: ChatInput, signal: AbortSignal, handlers: StreamCallbacks) {
  const response = await requestResponse('/api/copilot/chat/stream', session, {
    method: 'POST', body: JSON.stringify(input), headers: {Accept:'text/event-stream'}, signal,
  })
  if (!response.body) throw new Error('Không thể mở luồng phản hồi Copilot.')
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  let result: ChatResult | undefined
  try {
    while (true) {
      const { value, done } = await reader.read()
      if (done) break
      buffer += value
      const frames = buffer.split(/\r?\n\r?\n/)
      buffer = frames.pop() ?? ''
      for (const frame of frames) {
        const lines = frame.split(/\r?\n/)
        const event = lines.find(line=>line.startsWith('event:'))?.slice(6).trim()
        const data = lines.filter(line=>line.startsWith('data:')).map(line=>line.slice(5).trimStart()).join('\n')
        if (!event || !data) continue
        const payload = JSON.parse(data)
        if (event === 'status') handlers.status(payload.label)
        else if (event === 'data') handlers.data(payload)
        else if (event === 'delta') handlers.delta(payload.text)
        else if (event === 'error') throw new Error(payload.message)
        else if (event === 'done') result = payload as ChatResult
      }
    }
  } finally {
    await reader.cancel().catch(()=>undefined)
    reader.releaseLock()
  }
  if (!result) throw new Error('Luồng Copilot đã ngắt trước khi hoàn tất.')
  return result
}
