import { useState, type FormEvent } from 'react'
import { CartesianGrid, Cell, Legend, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { dateText, errorText, percent, providers, usd, useResource, write, type Session } from './api'
import { Badge, Drawer, Empty, Kpis, Loading, Notice, PageHead, Panel, Table, Tabs } from './components'
import { TraceView } from './Copilot'
import type { Log, Overview, ProviderMetrics } from './contracts'

const tabs=['Overview','Execution Logs','Provider Comparison','Evaluation']
const colors=['#5564d9','#47a88d','#d88a55','#8c7cd9','#3e93be','#b2719e','#8893a2','#87934b']
const tools=['search_policy','query_crm_db','create_crm_ticket','create_lead']
const latency=(value:number|null)=>value==null?'—':`${Math.round(value)} ms`

function Charts({ data }: {data:Overview}) {
  const dates=new Map<string,Record<string,string|number>>()
  const keys=[...new Set(data.request_volume.map(row=>row.provider))]
  data.request_volume.forEach(row=>{
    const day=dates.get(row.date) ?? {date:row.date}
    day[row.provider]=row.requests;dates.set(row.date,day)
  })
  const volume=[...dates.values()].sort((a,b)=>String(a.date).localeCompare(String(b.date))).map(day=>{
    keys.forEach(key=>{day[key]??=0});return day
  })
  const slices=Object.entries(data.tool_distribution).map(([name,value])=>({name,value}))
  return <>
    <Kpis entries={[
      {label:'Total requests',value:data.total_requests},{label:'Avg / P95 latency',value:latency(data.avg_latency_ms),detail:'P95 · '+latency(data.p95_latency_ms)},
      {label:'Success rate',value:percent(data.success_rate)},{label:'Estimated cost',value:usd(data.estimated_cost_usd)},
    ]}/>
    <div className="panel-grid">
      <Panel title="Request Volume"><div className="chart">{volume.length?
        <ResponsiveContainer width="100%" height="100%"><LineChart data={volume} margin={{top:12,right:17,bottom:0,left:0}}>
          <CartesianGrid vertical={false} stroke="#e8eaf0"/><XAxis dataKey="date" tickFormatter={date=>String(date).slice(5)} tickLine={false}/><YAxis width={36} allowDecimals={false} tickLine={false}/>
          <Tooltip/><Legend/>{keys.map((key,i)=><Line key={key} dataKey={key} stroke={colors[i%colors.length]} strokeWidth={2} dot={false} isAnimationActive={false}/>)}
        </LineChart></ResponsiveContainer>:<Empty/>}</div></Panel>
      <Panel title="Tool Distribution"><div className="chart">{slices.length?
        <ResponsiveContainer width="100%" height="100%"><PieChart><Pie data={slices} dataKey="value" innerRadius="48%" outerRadius="75%" stroke="white" isAnimationActive={false}>
          {slices.map((slice,i)=><Cell key={slice.name} fill={colors[i%colors.length]}/>)}</Pie><Tooltip/><Legend/></PieChart></ResponsiveContainer>:<Empty/>}</div></Panel>
    </div>
  </>
}
function EvaluationForm({ session, log, updated }: {session:Session;log:Log;updated:()=>void}) {
  const [label,setLabel]=useState(log.hallucination_label??'grounded')
  const [note,setNote]=useState(log.evaluation_note??'')
  const [busy,setBusy]=useState(false);const [message,setMessage]=useState('');const [error,setError]=useState('')
  async function evaluate(event:FormEvent) {
    event.preventDefault();setBusy(true);setError('');setMessage('')
    try {
      await write('/api/monitoring/evaluate',session,'POST',{log_id:log.id,hallucination_label:label,feedback_note:note.trim() || null})
      setMessage('Đã lưu đánh giá.');updated()
    } catch (err) {setError(errorText(err))} finally {setBusy(false)}
  }
  return <form className="form-stack" onSubmit={evaluate}>
    <h3>Đánh giá phản hồi</h3>
    <label>Nhãn đánh giá<select value={label} onChange={e=>setLabel(e.target.value as 'grounded'|'hallucinated')}><option value="grounded">Grounded</option><option value="hallucinated">Hallucinated</option></select></label>
    <label>Ghi chú đánh giá<textarea rows={3} maxLength={1000} value={note} onChange={e=>setNote(e.target.value)}/></label>
    <Notice text={error}/><Notice text={message} kind="success"/>
    <button className="button primary" disabled={busy}>{busy?'Đang lưu…':'Lưu đánh giá'}</button>
  </form>
}
function LogDrawer({ session, id, evaluation, close, updated }: {session:Session;id:number;evaluation:boolean;close:()=>void;updated:()=>void}) {
  const {data:log,error,loading}=useResource<Log>(`/api/monitoring/logs/${id}`,session)
  return <Drawer title={evaluation?'Đánh giá lượt Copilot':'Execution Trace'} close={close}>
    <Notice text={error}/>{loading&&<Loading/>}{log&&<div className="detail-stack">
      <p className="pre-line">{log.user_query}</p>
      <div className="row-actions"><Badge tone={log.status==='error'?'negative':'positive'}>{log.status}</Badge><Badge>{dateText(log.created_at)}</Badge></div>
      <Notice text={log.error_message??undefined}/>
      <dl className="facts"><div><dt>Phản hồi người dùng</dt><dd>{log.user_feedback===-1?'Dislike':log.user_feedback===1?'Like':'—'}</dd></div>
        <div><dt>Ghi chú người dùng</dt><dd>{log.feedback_note??'—'}</dd></div></dl>
      {evaluation && <EvaluationForm session={session} log={log} updated={updated}/>}
      <TraceView intent={log.intent} trace={{trace_id:log.trace_id,steps:log.steps,provider:log.provider??undefined,model:log.model_name??undefined,
        latency_ms:log.latency_ms??undefined,prompt_tokens:log.prompt_tokens,completion_tokens:log.completion_tokens,estimated_cost_usd:log.estimated_cost_usd}}/>
    </div>}
  </Drawer>
}
function Logs({ session, evaluation }: {session:Session;evaluation:boolean}) {
  const [provider,setProvider]=useState('');const [tool,setTool]=useState('');const [status,setStatus]=useState('')
  const [feedback,setFeedback]=useState(evaluation?'dislike':'');const [selected,setSelected]=useState<number|null>(null)
  const params=new URLSearchParams({limit:'500'})
  if (provider) params.set('provider',provider)
  if (tool) params.set('tool',tool)
  if (status) params.set('status',status)
  if (feedback==='flagged'||feedback==='dislike') params.set('flagged','true')
  const {data,error,loading,reload}=useResource<Log[]>('/api/monitoring/logs?'+params,session)
  const rows=(data??[]).filter(log=>feedback==='dislike'?log.user_feedback===-1:feedback==='like'?log.user_feedback===1:feedback==='none'?log.user_feedback==null:true)
  return <><div className="toolbar">
    <select value={provider} aria-label="Lọc provider" onChange={e=>setProvider(e.target.value)}><option value="">Mọi provider</option>{providers.map(([id,label])=><option key={id} value={id}>{label}</option>)}</select>
    <select value={tool} aria-label="Lọc công cụ" onChange={e=>setTool(e.target.value)}><option value="">Mọi công cụ</option>{tools.map(id=><option key={id}>{id}</option>)}</select>
    <select value={status} aria-label="Lọc trạng thái" onChange={e=>setStatus(e.target.value)}><option value="">Mọi trạng thái</option><option value="success">Success</option><option value="error">Error</option></select>
    <select value={feedback} aria-label="Lọc phản hồi" onChange={e=>setFeedback(e.target.value)}><option value="">Mọi phản hồi</option>
      <option value="dislike">Dislike</option><option value="like">Like</option><option value="flagged">Được gắn cờ</option><option value="none">Chưa phản hồi</option></select>
    <span className="toolbar-count">{data&&`${rows.length} lượt`}</span>
  </div><Notice text={error}/><Panel>{loading?<Loading/>:
    <Table headers={['Yêu cầu','Provider','Công cụ','Trạng thái','Latency',evaluation?'Đánh giá':'Feedback']}
      rows={rows.map(log=>[
        <div><button className="text-button log-query" onClick={()=>setSelected(log.id)}>{log.user_query}</button><small className="muted">{dateText(log.created_at)}</small></div>,
        log.provider??'—',log.tool_called??'—',<Badge tone={log.status==='error'?'negative':'positive'}>{log.status}</Badge>,latency(log.latency_ms),
        evaluation?<Badge tone={log.hallucination_label==='hallucinated'?'negative':''}>{log.hallucination_label??'Chờ đánh giá'}</Badge>:
          log.user_feedback===-1?<Badge tone="negative">Dislike</Badge>:log.user_feedback===1?<Badge tone="positive">Like</Badge>:'—',
      ])} empty="Không tìm thấy lượt phù hợp."/>}</Panel>
  {selected!=null&&<LogDrawer key={selected} session={session} id={selected} evaluation={evaluation} close={()=>setSelected(null)} updated={reload}/>}</>
}
function OverviewTab({session}: {session:Session}) {
  const {data,error,loading}=useResource<Overview>('/api/monitoring/overview',session)
  return <><Notice text={error}/>{loading&&<Loading/>}{data&&<Charts data={data}/>}</>
}
function Comparison({session}: {session:Session}) {
  const {data,error,loading}=useResource<ProviderMetrics[]>('/api/monitoring/provider-comparison',session)
  return <><Notice text={error}/><Panel title="Provider Comparison">{loading?<Loading/>:<Table headers={['Provider','Requests','Avg latency','Success rate','Estimated cost']}
    rows={(data??[]).map(row=>[<strong>{row.provider}</strong>,row.requests,latency(row.avg_latency_ms),percent(row.success_rate),usd(row.estimated_cost_usd)])}/>}</Panel></>
}
export function MonitoringPage({session}: {session:Session}) {
  const [tab,setTab]=useState(tabs[0])
  return <div className="page"><PageHead title="AI Monitoring" description="Theo dõi hiệu năng, chi phí và chất lượng phản hồi Copilot."/>
    <Tabs items={tabs} current={tab} select={setTab}/>
    {tab===tabs[0]?<OverviewTab session={session}/>:tab===tabs[2]?<Comparison session={session}/>:<Logs key={tab} session={session} evaluation={tab===tabs[3]}/>}
  </div>
}
