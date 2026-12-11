import type { Row } from './api'

export type Resource = 'customers' | 'orders' | 'products' | 'tickets' | 'leads'
export type Entity = Row & { id: number }
export type Dashboard = {
  total_customers: number; revenue: number; active_leads: number; open_tickets: number
  monthly_revenue: { month: string; revenue: number }[]
  ticket_status: { status: string; count: number }[]
  recent_orders: Row[]; recent_ai_activity: Row[]
}
export type Chunk = { source_file: string; chunk_index: number; content: string; similarity_score?: number }
export type DocumentInfo = { filename: string; chunk_count: number; status: string }
export type SqlTable = { sql?: string; columns: string[]; rows: (string | number | null)[][]; row_count: number; execution_ms: number; truncated?: boolean }
export type Step = { tool: string; input: Row; output: Row; execution_ms: number }
export type Trace = { trace_id: string; steps: Step[]; latency_ms?: number; ttft_ms?: number; provider?: string; model?: string; prompt_tokens?: number; completion_tokens?: number; estimated_cost_usd?: number; attempts?: Row[] }
export type Pending = {
  action_id: string; tool: string; arguments: Row; lead_score?: number; tier?: string
  preview_fields?: { label: string; value: string }[]
}
export type ChatResult = {
  id: number; message_id?: number; conversation_id: number; answer: string; intent: string; log_id: number; trace_id: string
  citations: Chunk[]; sql_table: SqlTable | null; pending_action: Pending | null; tool_trace?: Trace
  trace_summary: Pick<Trace,'provider'|'model'|'latency_ms'>
  metrics?: { latency_ms: number; ttft_ms?: number | null }
  action_status?: 'confirmed' | 'cancelled'; action_result?: Row | null; user_feedback?: 1 | -1 | null
}
export type Conversation = { id: number; title: string; updated_at: string }
export type ChatMessage = { id: number; role: 'assistant' | 'user'; content: string; metadata: Partial<ChatResult>; created_at?: string }
export type History = { id: number; messages: ChatMessage[] }
export type Log = {
  id: number; trace_id: string; user_query: string; intent: string; model_name: string | null; provider: string | null
  tool_called: string | null; latency_ms: number | null; status: string; error_message: string | null; created_at: string
  user_feedback: number | null; hallucination_label: 'grounded' | 'hallucinated' | null; feedback_note: string | null
  evaluation_note: string | null; steps: Step[]; prompt_tokens: number; completion_tokens: number; estimated_cost_usd: number
}
export type ProviderMetrics = { provider: string; requests: number; avg_latency_ms: number; success_rate: number; estimated_cost_usd: number }
export type Overview = { total_requests: number; avg_latency_ms: number; p95_latency_ms: number; success_rate: number; estimated_cost_usd: number
  request_volume: {date: string; provider: string; requests: number}[]; tool_distribution: Record<string,number>; providers: ProviderMetrics[] }
export type Runtime = { default_provider: string; temperature: number; rag_top_k: number; max_output_tokens: number; auto_fallback: boolean; confirm_write: boolean }
export type SettingsResponse = Runtime & { providers: Record<string, boolean> }
