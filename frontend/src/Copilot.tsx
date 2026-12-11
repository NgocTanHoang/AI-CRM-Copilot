import { useEffect, useRef, useState, type FormEvent } from 'react'
import { ArrowUp, ChevronRight, FileText, LoaderCircle, MessageSquare, Plus, Sparkles, Square, ThumbsDown, ThumbsUp, Workflow } from 'lucide-react'
import { Link, useSearchParams } from 'react-router-dom'
import ReactMarkdown from 'react-markdown'
import { dateText, errorText, providers, usd, useResource, write, type Row, type Session } from './api'
import { Badge, Empty, Loading, Notice, Table } from './components'
import type { ChatMessage, ChatResult, Chunk, Conversation, History, SqlTable, Trace } from './contracts'
import { formatSqlCell } from './sqlFormatting'
import { streamChat } from './copilotStream'

const suggested=[
  'Chính sách đổi trả laptop như thế nào?',
  'Kiểm tra tồn kho SKU TV-001',
  'Đơn hàng DH001 đang ở trạng thái nào?',
]
export function ChunkCard({ chunk }: {chunk:Chunk}) {
  return <article className="chunk"><header><FileText size={15}/><b>{chunk.source_file}</b>
    <Badge>Đoạn {chunk.chunk_index + 1}</Badge>{typeof chunk.similarity_score==='number' && <Badge tone="accent">{chunk.similarity_score.toFixed(3)}</Badge>}</header>
    <p>{chunk.content}</p></article>
}
export function DataResult({ table }: {table:SqlTable}) {
  const cells = table.rows.map(row => table.columns.map((column, index) => formatSqlCell(column, row[index])))
  const columnClasses = table.columns.map((_, index) =>
    cells.some(row => row[index].numeric) ? 'sql-number text-right tabular-nums whitespace-nowrap' : '',
  )
  return <div className="result-table"><div className="result-caption">{table.row_count} dòng{table.truncated?' · Đã giới hạn kết quả':''}</div>
    <Table headers={table.columns} columnClasses={columnClasses} rows={cells.map(row => row.map(cell =>
      cell.title ? <span title={cell.title} className="whitespace-nowrap">{cell.text}</span> : cell.text,
    ))} empty="Không tìm thấy bản ghi."/></div>
}
export function TraceView({ trace, intent }: {trace:Trace;intent?:string}) {
  return <div className="trace-body">
    <dl className="facts trace-facts">
      <div><dt>Trace ID</dt><dd className="mono break">{trace.trace_id}</dd></div>
      {intent && <div><dt>Intent</dt><dd>{intent}</dd></div>}
      <div><dt>Provider</dt><dd>{trace.provider ?? '—'}</dd></div>
      <div><dt>Model</dt><dd>{trace.model ?? '—'}</dd></div>
      <div><dt>Latency</dt><dd>{typeof trace.latency_ms==='number'?`${trace.latency_ms.toFixed(1)} ms`:'—'}</dd></div>
      {typeof trace.ttft_ms==='number' && <div><dt>TTFT</dt><dd>{trace.ttft_ms.toFixed(1)} ms</dd></div>}
      <div><dt>Tokens</dt><dd>{trace.prompt_tokens ?? 0} vào / {trace.completion_tokens ?? 0} ra</dd></div>
      <div><dt>Chi phí</dt><dd>{usd(trace.estimated_cost_usd)}</dd></div>
    </dl>
    {trace.steps.length===0 && <p className="muted">Trace này chưa có bước gọi công cụ.</p>}
    {trace.steps.map((step,i)=>{
      const sql=step.output.sql
      const citations=step.output.citations as Chunk[] | undefined
      return <details className="trace-step" key={i} open={i===0 || undefined}>
        <summary><span>{i+1}. {step.tool}</span><small>{step.execution_ms.toFixed(1)} ms</small></summary>
        {typeof step.output.sql_generation_ms === 'number' && typeof step.output.execution_ms === 'number' &&
          <p className="muted">Sinh SQL {step.output.sql_generation_ms.toFixed(1)} ms · SQLite {step.output.execution_ms.toFixed(1)} ms</p>}
        {typeof sql==='string' && <pre><code>{sql}</code></pre>}
        {citations?.map((chunk,j)=><ChunkCard key={j} chunk={chunk}/>)}
        <details><summary>Đầu vào và đầu ra</summary><pre>{JSON.stringify({input:step.input,output:step.output},null,2)}</pre></details>
      </details>
    })}
    {trace.attempts?.length ? <details className="trace-step"><summary>Các lần gọi provider</summary><pre>{JSON.stringify(trace.attempts,null,2)}</pre></details> : null}
  </div>
}
type ActionReply = {status:'confirmed'|'cancelled';result:Row|null}
type LocalTurn = {user:ChatMessage; assistant:ChatMessage}
function Reply({ item, session, activeTrace, selectTrace }: {item:ChatMessage;session:Session;activeTrace:boolean;selectTrace?:()=>void}) {
  const meta=item.metadata
  const [vote,setVote]=useState<1|-1|null>(meta.user_feedback ?? null)
  const [decision,setDecision]=useState<ActionReply | undefined>()
  const [error,setError]=useState('');const [busy,setBusy]=useState(false)
  const action=meta.pending_action
  const status=decision?.status ?? meta.action_status
  const result=decision?.result ?? meta.action_result
  async function feedback(value:1|-1) {
    setBusy(true);setError('')
    try { await write('/api/monitoring/feedback',session,'POST',{log_id:meta.log_id,user_feedback:value});setVote(value) }
    catch (err) {setError(errorText(err))} finally {setBusy(false)}
  }
  async function confirm(confirmed:boolean) {
    if (!action) return
    setBusy(true);setError('')
    try { setDecision(await write<ActionReply>('/api/copilot/confirm-action',session,'POST',{action_id:action.action_id,confirmed})) }
    catch (err) {setError(errorText(err))} finally {setBusy(false)}
  }
  return <article className="assistant"><div className="assistant-icon"><Sparkles size={16}/></div><div className="assistant-body">
    <header><b>TechViet Copilot</b>{meta.trace_summary?.provider && <Badge>{meta.trace_summary.provider}</Badge>}</header>
    <div className="markdown"><ReactMarkdown>{item.content.replace(/^\s*\*Nguồn: [^\r\n]+\*\s*$/gmi, '\n').trim()}</ReactMarkdown></div>
    {meta.sql_table && <DataResult table={meta.sql_table}/>}
    {Boolean(meta.citations?.length) && <details className="citation-group"><summary>{meta.citations?.length} đoạn trích từ kho tri thức</summary>
      {meta.citations?.map((chunk,i)=><ChunkCard key={i} chunk={chunk}/>)}</details>}
    {action && !status && <section className="pending"><b>{action.tool==='create_lead'?'Xác nhận tạo Lead':'Xác nhận tạo Ticket'}</b>
      {action.preview_fields?.length ? <dl className="pending-fields">{action.preview_fields.map(f=><div key={f.label}><dt>{f.label}</dt><dd className="pre-line">{f.value}</dd></div>)}</dl> :
        <p>{String(action.arguments.subject ?? action.arguments.need_summary ?? '')}</p>}
      {action.lead_score != null && <Badge tone="accent">{action.tier} · {action.lead_score}/100</Badge>}
      <div className="actions"><button className="button primary" disabled={busy} onClick={()=>void confirm(true)}>Xác nhận</button>
        <button className="button" disabled={busy} onClick={()=>void confirm(false)}>Hủy bỏ</button></div>
    </section>}
    {status && <div className="confirmed-row"><Badge tone={status==='confirmed'?'positive':''}>{status==='confirmed'?
      (result?.ticket_code ? `Đã tạo phiếu ${String(result.ticket_code)}` : result?.id ? `Đã tạo Lead #${String(result.id)}` : 'Đã ghi CRM') : 'Đã hủy'}</Badge>
      {status==='confirmed' && action?.tool==='create_crm_ticket' && <Link className="button compact" to={result?.id ? `/tickets/${String(result.id)}` : '/tickets'}>Mở Support Tickets</Link>}
      {status==='confirmed' && action?.tool==='create_lead' && <Link className="button compact" to={result?.id ? `/leads/${String(result.id)}` : '/leads'}>Mở Leads & Deals</Link>}
    </div>}
    <Notice text={error}/>
    <div className="reply-actions">
      {meta.log_id && <><button aria-label="Like" aria-pressed={vote===1} className="icon-button" disabled={busy} onClick={()=>void feedback(1)}><ThumbsUp size={15}/></button>
        <button aria-label="Dislike" aria-pressed={vote===-1} className="icon-button" disabled={busy} onClick={()=>void feedback(-1)}><ThumbsDown size={15}/></button></>}
      {selectTrace && <button className="button compact" aria-pressed={activeTrace} onClick={selectTrace}><Workflow size={14}/> Trace</button>}
    </div>
  </div></article>
}
export function CopilotPage({ session, engineer }: {session:Session;engineer:boolean}) {
  const [params, setParams]=useSearchParams()
  const conversation=Number(params.get('conversation')) || null
  const index=useResource<Conversation[]>('/api/copilot/conversations',session)
  const history=useResource<History>(conversation?'/api/copilot/conversations/'+conversation:null,session)
  const [message,setMessage]=useState('');const [provider,setProvider]=useState('');const [error,setError]=useState('')
  const [busy,setBusy]=useState(false);const [waiting,setWaiting]=useState('')
  const [progress,setProgress]=useState('')
  const [partial,setPartial]=useState('')
  const [preview,setPreview]=useState<Partial<ChatResult>>({})
  const controller=useRef<AbortController|null>(null)
  useEffect(()=>()=>controller.current?.abort(),[])
  const [local,setLocal]=useState<Record<number,LocalTurn[]>>({})
  const [traceId,setTraceId]=useState<string|null>(null)
  const [narrowTrace,setNarrowTrace]=useState(false)
  const messageList=useRef<HTMLDivElement>(null)
  const serverMessages=history.data?.messages ?? []
  const known=new Set(serverMessages.map(item=>item.id))
  const messages=[...serverMessages,...(conversation?local[conversation]??[]:[]).filter(turn=>!known.has(turn.assistant.id)).flatMap(turn=>[turn.user,turn.assistant])]
  const latest=messages.filter(item=>item.metadata.tool_trace)
  const focused=latest.find(item=>item.metadata.trace_id===traceId) ?? latest.at(-1)
  const focusTrace=focused?.metadata.tool_trace
  const latestId=messages.at(-1)?.id
  useEffect(()=>{
    const list=messageList.current
    if (list) list.scrollTop=list.scrollHeight
  },[conversation,latestId,waiting,partial,preview])
  function choose(id:number|null) {
    if (busy) return
    setParams(id?{conversation:String(id)}:{})
    setTraceId(null);setNarrowTrace(false);setMessage('');setError('')
  }
  async function send(event:FormEvent) {
    event.preventDefault()
    const question=message.trim()
    if (!question || busy) return
    const abort = new AbortController()
    controller.current=abort
    setBusy(true);setError('');setWaiting(question);setPartial('');setPreview({})
    setProgress('Đang phân tích yêu cầu...')
    try {
      const response=await streamChat(session,{conversation_id:conversation,message:question,provider_override:provider || null},abort.signal,{
        status:setProgress,
        data:data=>setPreview(previous=>({...previous,...data})),
        delta:text=>setPartial(previous=>previous+text),
      })
      const turn: LocalTurn = {
        user:{id:-response.id,role:'user',content:question,metadata:{}},
        assistant:{id:response.id,role:'assistant',content:response.answer,metadata:response},
      }
      setLocal(previous=>({...previous,[response.conversation_id]:[...(previous[response.conversation_id]??[]),turn]}))
      if (!conversation) setParams({conversation:String(response.conversation_id)},{replace:true})
      setMessage('');setTraceId(response.trace_id);index.reload()
    } catch (err) {if (!abort.signal.aborted) setError(errorText(err))}
    finally {controller.current=null;setBusy(false);setWaiting('');setPartial('');setPreview({})}
  }
  return <div className={'copilot '+(engineer?'with-trace':'')}>
    <aside className="conversation-panel"><header><h2>Hội thoại</h2></header>
      <button className="button new-chat" disabled={busy} onClick={()=>choose(null)}><Plus size={16}/> New chat</button>
      <Notice text={index.error}/>
      {index.loading && <Loading/>}
      {(index.data??[]).map(item=><button className={'conversation '+(item.id===conversation?'active':'')} type="button" key={item.id} disabled={busy}
        title={dateText(item.updated_at)} aria-current={item.id===conversation?'true':undefined} onClick={()=>choose(item.id)}><MessageSquare size={15}/><span>{item.title}</span><ChevronRight size={13}/></button>)}
      {index.data?.length===0 && <p className="muted">Chưa có hội thoại.</p>}
    </aside>
    <section className="chat-panel"><header className="chat-header"><h2><Sparkles size={17}/> TechViet Copilot</h2>
      <label className="provider-field">Provider <select value={provider} onChange={e=>setProvider(e.target.value)} disabled={busy}><option value="">Auto</option>
        {providers.map(([id,label])=><option value={id} key={id}>{label}</option>)}</select></label></header>
      <div className="message-list" ref={messageList}>
        <Notice text={history.error}/>
        {history.loading && !messages.length && <Loading/>}
        {!conversation && !waiting && <div className="welcome"><span className="brand-mark"><Sparkles size={22}/></span><h1>Bạn cần tra cứu gì?</h1>
          <p>Hỏi về chính sách, đơn hàng hoặc tồn kho TechViet.</p><div className="suggestions">{suggested.map(prompt=><button key={prompt} onClick={()=>setMessage(prompt)} className="button"><span>{prompt}</span><ChevronRight size={16}/></button>)}</div></div>}
        {messages.map(item=>item.role==='user'?<div key={item.id} className="user-message">{item.content}</div>:
          <Reply key={item.id} item={item} session={session} activeTrace={focused?.id===item.id}
            selectTrace={engineer && item.metadata.tool_trace ? ()=>{setTraceId(item.metadata.trace_id??null);setNarrowTrace(true)} : undefined}/>)}
        {waiting && <><div className="user-message">{waiting}</div><article className="assistant">
          <div className="assistant-icon"><Sparkles size={16}/></div><div className="assistant-body">
            <header><b>TechViet Copilot</b></header>
            <p role="status" className="stream-progress"><LoaderCircle size={14}/>{progress}</p>
            {partial ? <div className="markdown streaming"><ReactMarkdown>{partial}</ReactMarkdown></div> :
              <div className="stream-skeleton" aria-hidden="true"><span className="animate-pulse"/><span className="animate-pulse"/><span className="animate-pulse"/></div>}
            {preview.sql_table && <DataResult table={preview.sql_table}/>}
            {Boolean(preview.citations?.length) && <details className="citation-group"><summary>{preview.citations?.length} đoạn trích từ kho tri thức</summary>
              {preview.citations?.map((chunk,i)=><ChunkCard key={i} chunk={chunk}/>)}</details>}
            {preview.pending_action && <section className="pending"><b>{preview.pending_action.tool==='create_lead'?'Xác nhận tạo Lead':'Xác nhận tạo Ticket'}</b>
              {preview.pending_action.preview_fields?.length ? <dl className="pending-fields">{preview.pending_action.preview_fields.map(f=><div key={f.label}><dt>{f.label}</dt><dd className="pre-line">{f.value}</dd></div>)}</dl> :
                <p>{String(preview.pending_action.arguments.subject ?? preview.pending_action.arguments.need_summary ?? '')}</p>}
              <span className="muted">Đang hoàn tất phản hồi để xác nhận…</span></section>}
          </div></article></>}
      </div>
      <div className="composer-wrap"><Notice text={error}/><form onSubmit={send} className="composer">
        <textarea aria-label="Tin nhắn" rows={2} maxLength={4000} value={message} onChange={e=>setMessage(e.target.value)}
          onKeyDown={e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.nativeEvent.isComposing){e.preventDefault();e.currentTarget.form?.requestSubmit()}}}
          placeholder="Nhập câu hỏi cho Copilot…"/>
        {busy?<button type="button" className="button primary send" aria-label="Dừng" onClick={()=>controller.current?.abort()}><Square size={15}/></button>:
          <button className="button primary send" aria-label="Gửi" disabled={!message.trim()}><ArrowUp size={18}/></button>}
      </form></div>
    </section>
    {engineer && <aside className={'trace-panel '+(narrowTrace?'trace-open':'')}><header><Workflow size={17}/><h2>Execution Trace</h2>
      {narrowTrace && <button className="button compact close-trace" onClick={()=>setNarrowTrace(false)}>Đóng</button>}</header>
      {focusTrace ? <TraceView trace={focusTrace} intent={focused?.metadata.intent}/> : <Empty text="Gửi câu hỏi để xem các bước thực thi."/>}</aside>}
  </div>
}
