import { useState, type FormEvent } from 'react'
import { FileText, RefreshCw, Search, Trash2, Upload } from 'lucide-react'
import { errorText, providers, useResource, write, type Session } from './api'
import { Badge, Drawer, Empty, Loading, Notice, PageHead, Panel, Table, Tabs } from './components'
import { ChunkCard } from './Copilot'
import type { Chunk, DocumentInfo, Runtime, SettingsResponse } from './contracts'

function DocumentChunks({ name, session, close }: {name:string;session:Session;close:()=>void}) {
  const {data,error,loading}=useResource<Chunk[]>(`/api/knowledge/documents/${encodeURIComponent(name)}/chunks`,session)
  return <Drawer title={name} close={close}><Notice text={error}/>{loading?<Loading/>:
    data?.length?<div className="chunk-list">{data.map((chunk,i)=><ChunkCard chunk={chunk} key={i}/>)}</div>:<Empty text="Tài liệu chưa có đoạn đã lập chỉ mục."/>}</Drawer>
}
function Playground({ session }: {session:Session}) {
  const [results,setResults]=useState<Chunk[]|null>(null)
  const [busy,setBusy]=useState(false); const [error,setError]=useState('')
  async function search(event:FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const fields=new FormData(event.currentTarget)
    const query=String(fields.get('query') ?? '').trim()
    if (!query) return
    setBusy(true);setError('')
    try {setResults(await write<Chunk[]>('/api/knowledge/playground',session,'POST',{query,top_k:Number(fields.get('top_k'))}))}
    catch (err) {setError(errorText(err))} finally {setBusy(false)}
  }
  return <Panel title="Semantic Search Playground"><div className="section-pad form-stack">
    <form className="search-playground" onSubmit={search}>
      <label>Câu hỏi<input required name="query" placeholder="Ví dụ: thời hạn đổi trả laptop" maxLength={4000}/></label>
      <label>Top-K<input name="top_k" type="number" min={1} max={10} defaultValue={3} required/></label>
      <button className="button primary" disabled={busy}><Search size={15}/>{busy?'Đang tìm…':'Tìm đoạn liên quan'}</button>
    </form>
    <Notice text={error}/>
    {results && (results.length?<div className="chunk-list">{results.map((hit,i)=><ChunkCard key={i} chunk={hit}/>)}</div>:<Empty text="Không tìm thấy đoạn phù hợp."/>)}
  </div></Panel>
}
export function KnowledgePage({ session }: {session:Session}) {
  const [tab,setTab]=useState('Documents'); const [selected,setSelected]=useState<string|null>(null)
  const [remove,setRemove]=useState<string|null>(null); const [busy,setBusy]=useState(''); const [error,setError]=useState('');const [notice,setNotice]=useState('')
  const docs=useResource<DocumentInfo[]>('/api/knowledge/documents',session)
  async function operation(action:'upload'|'reindex'|'delete', file:File|string) {
    const name=typeof file==='string'?file:file.name
    const path=`/api/knowledge/documents/${encodeURIComponent(name)}`
    setBusy(name);setError('');setNotice('')
    try {
      if (action==='upload' && file instanceof File) {
        const form=new FormData();form.append('file',file)
        await write('/api/knowledge/upload',session,'POST',form)
      } else if (action==='reindex') await write(path+'/reindex',session,'POST')
      else if (action==='delete') { await write(path,session,'DELETE');setRemove(null) }
      setNotice(action==='delete'?`Đã xóa ${name}.`:`Đã lập chỉ mục ${name}.`);docs.reload()
    } catch (err) {setError(errorText(err))} finally {setBusy('')}
  }
  return <div className="page"><PageHead title="Knowledge Base" description="Quản lý tài liệu chính sách và thử truy xuất đoạn liên quan."/>
    <Tabs items={['Documents','Semantic Search Playground']} current={tab} select={setTab}/>
    {tab==='Documents'?<>
      <Notice text={docs.error}/><Notice text={!remove ? error : ''}/><Notice text={notice} kind="success"/>
      <Panel title="Tài liệu đã lập chỉ mục" header={<label className={'button primary upload '+(busy?'disabled':'')}><Upload size={15}/> {busy?'Đang xử lý…':'Upload file'}
        <input aria-label="Upload file" type="file" accept=".txt,.md,.pdf,.docx" disabled={Boolean(busy)} onChange={event=>{
          const file=event.currentTarget.files?.[0]
          event.currentTarget.value=''
          if (file) {
            if (file.size>10*1024*1024) {setNotice('');setError('Tệp vượt quá 10 MB.'); return}
            void operation('upload',file)
          }
        }}/></label>}>
        <p className="section-caption">TXT, Markdown, PDF có lớp văn bản hoặc DOCX · tối đa 10 MB</p>
        {docs.loading?<Loading/>:<Table headers={['Tài liệu','Số đoạn','Trạng thái','Thao tác']}
          rows={(docs.data??[]).map(doc=>[
            <button className="text-button" onClick={()=>setSelected(doc.filename)}><FileText size={16}/>{doc.filename}</button>,
            doc.chunk_count,<Badge tone="positive">{doc.status}</Badge>,
            <div className="row-actions"><button className="button compact" disabled={Boolean(busy)} onClick={()=>void operation('reindex',doc.filename)}><RefreshCw size={14}/> Re-index</button>
              <button className="icon-button danger" title="Xóa tài liệu" aria-label={`Xóa ${doc.filename}`} disabled={Boolean(busy)} onClick={()=>setRemove(doc.filename)}><Trash2 size={16}/></button></div>,
          ])} empty="Chưa có tài liệu được lập chỉ mục."/>}
      </Panel></>:<Playground session={session}/>}
    {selected && <DocumentChunks name={selected} session={session} close={()=>setSelected(null)}/>}
    {remove && <Drawer title="Xóa tài liệu" close={()=>{if(!busy)setRemove(null)}}><div className="form-stack">
      <p>Xóa <strong>{remove}</strong> và toàn bộ đoạn đã lập chỉ mục?</p><Notice text={error}/>
      <div className="actions"><button className="button" disabled={Boolean(busy)} onClick={()=>setRemove(null)}>Hủy</button>
        <button className="button destructive" disabled={Boolean(busy)} onClick={()=>void operation('delete',remove)}>Xóa tài liệu</button></div></div></Drawer>}
  </div>
}
function RuntimeForm({ settings, session }: {settings:SettingsResponse;session:Session}) {
  const [form,setForm]=useState<Runtime>({
    default_provider:settings.default_provider,temperature:settings.temperature,rag_top_k:settings.rag_top_k,
    max_output_tokens:settings.max_output_tokens,auto_fallback:settings.auto_fallback,confirm_write:settings.confirm_write,
  })
  const [saving,setSaving]=useState(false);const [error,setError]=useState('');const [success,setSuccess]=useState('')
  function change<K extends keyof Runtime>(key:K, value:Runtime[K]) {
    setForm(previous=>({...previous,[key]:value}));setSuccess('')
  }
  async function save(event:FormEvent) {
    event.preventDefault();setSaving(true);setError('');setSuccess('')
    try {setForm(await write<Runtime>('/api/settings',session,'PUT',form));setSuccess('Đã lưu. Cấu hình áp dụng từ lượt Copilot tiếp theo.')}
    catch (err) {setError(errorText(err))} finally {setSaving(false)}
  }
  return <div className="panel-grid settings-grid">
    <Panel title="Cấu hình Copilot"><form className="section-pad form-stack settings-form" onSubmit={save}>
      <label>Default Provider<select value={form.default_provider} onChange={e=>change('default_provider',e.target.value)}>
        {providers.map(([id,label])=><option value={id} key={id}>{label}</option>)}</select></label>
      <label>Temperature <output>{form.temperature.toFixed(1)}</output><input type="range" min={0} max={2} step={0.1} value={form.temperature} onChange={e=>change('temperature',Number(e.target.value))}/></label>
      <div className="field-grid"><label>RAG Top-K<input required type="number" min={1} max={10} value={form.rag_top_k || ''} onChange={e=>change('rag_top_k',Number(e.target.value))}/></label>
      <label>Max Output Tokens<input required type="number" min={128} max={8192} value={form.max_output_tokens || ''} onChange={e=>change('max_output_tokens',Number(e.target.value))}/></label></div>
      <label className="switch-row"><span>Auto Fallback<small>Thử provider dự phòng khi lần gọi thất bại.</small></span><input type="checkbox" checked={form.auto_fallback} onChange={e=>change('auto_fallback',e.target.checked)}/></label>
      <label className="switch-row"><span>Require Confirmation<small>Xác nhận trước khi Copilot ghi ticket hoặc lead.</small></span><input type="checkbox" checked={form.confirm_write} onChange={e=>change('confirm_write',e.target.checked)}/></label>
      <Notice text={error}/><Notice text={success} kind="success"/>
      <div className="actions"><button className="button primary" disabled={saving}>{saving?'Đang lưu…':'Lưu cấu hình'}</button></div>
    </form></Panel>
    <Panel title="Nhà cung cấp đã cấu hình"><div className="provider-list">{providers.map(([id,label])=><div key={id}><b>{label}</b>
      <Badge tone={settings.providers[id]?'positive':''}>{settings.providers[id]?'Đã cấu hình':'Chưa cấu hình'}</Badge></div>)}</div></Panel>
  </div>
}
export function SettingsPage({ session }: {session:Session}) {
  const {data,error,loading}=useResource<SettingsResponse>('/api/settings',session)
  return <div className="page"><PageHead title="Settings" description="Thiết lập provider và quy tắc chạy Copilot cho workspace."/>
    <Notice text={error}/>{loading&&<Loading/>}{data&&<RuntimeForm settings={data} session={session}/>}</div>
}
