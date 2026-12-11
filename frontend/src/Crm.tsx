import { useState, type FormEvent } from 'react'
import { ArrowUpRight, Plus, Search, Sparkles } from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'
import { dateText, errorText, money, useResource, write, type Row, type Session } from './api'
import { Badge, Drawer, Empty, Kpis, Loading, Notice, PageHead, Panel, Table } from './components'
import type { Entity, Resource } from './contracts'

const stages=['New','Qualified','Proposal','Won','Lost']
const orderStates=['pending','shipping','completed','cancelled']
const ticketStates=['open','in_progress','resolved']
const tiers=['Standard','VIP','Enterprise']
const categories=['Laptop','Smartphone','Accessory']
const labels: Record<string,string> = {
  id:'ID',full_name:'Khách hàng',email:'Email',phone:'Điện thoại',company:'Công ty',tier:'Hạng',
  created_at:'Ngày tạo',order_code:'Mã đơn',customer_id:'Mã khách hàng',total_amount:'Tổng tiền',
  status:'Trạng thái',payment_status:'Thanh toán',sku:'SKU',name:'Sản phẩm',category:'Danh mục',
  price_vnd:'Giá',stock_qty:'Tồn kho',warranty_months:'Bảo hành (tháng)',ticket_code:'Mã phiếu',
  subject:'Tiêu đề',description:'Mô tả',priority:'Ưu tiên',sentiment:'Cảm xúc',created_by_ai:'Nguồn tạo',
  assigned_department:'Bộ phận',assigned_to:'Người phụ trách',estimated_value:'Giá trị dự kiến',
  lead_score:'Điểm tiềm năng',stage:'Giai đoạn',need_summary:'Nhu cầu',contact_name:'Người liên hệ',
  contact_info:'Thông tin liên hệ',quantity:'Số lượng',unit_price:'Đơn giá',
}
type Field = {name:string; type?:'number'|'email'|'textarea'; choices?:string[]; required?:boolean; initial?:string; nullable?:boolean}
const resources: Record<Resource,{title:string;desc:string; primary:string; columns:string[]; filter:string; values:string[]}> = {
  customers:{title:'Customers',desc:'Hồ sơ, phân hạng và lịch sử khách hàng.',primary:'full_name',columns:['full_name','company','email','phone','tier'],filter:'tier',values:tiers},
  orders:{title:'Orders',desc:'Đơn hàng, giao nhận và thanh toán.',primary:'order_code',columns:['order_code','customer_id','status','payment_status','total_amount','created_at'],filter:'status',values:orderStates},
  products:{title:'Products',desc:'Danh mục sản phẩm, giá bán, tồn kho và bảo hành.',primary:'name',columns:['name','sku','category','price_vnd','stock_qty','warranty_months','status'],filter:'category',values:categories},
  tickets:{title:'Support Tickets',desc:'Theo dõi tiến độ và ưu tiên của các yêu cầu hỗ trợ.',primary:'subject',columns:['subject','ticket_code','priority','sentiment','status','created_by_ai'],filter:'status',values:ticketStates},
  leads:{title:'Cơ hội bán hàng',desc:'Theo dõi cơ hội bán hàng và điểm tiềm năng qua từng giai đoạn.',primary:'contact_name',columns:[],filter:'tier',values:['Cold','Warm','Hot']},
}
const customerFields: Field[] = [{name:'full_name',required:true},{name:'email',type:'email',nullable:true},{name:'phone',nullable:true},{name:'company',nullable:true},{name:'tier',choices:tiers,initial:'Standard'}]

function text(value: unknown) { return value === null || value === undefined || value === '' ? '—' : String(value) }
function tone(value: unknown) {
  if (['urgent','high','negative','cancelled','Lost','error','Hot'].includes(String(value))) return 'negative'
  if (['completed','resolved','active','positive','paid','Won'].includes(String(value))) return 'positive'
  if (['shipping','pending','in_progress','medium','Warm','VIP'].includes(String(value))) return 'warning'
  return ''
}
const enumLabels: Record<string,Record<string,string>> = {
  category:{warranty_repair:'Bảo hành & Sửa chữa',delivery:'Giao vận',refund:'Đổi trả & Hoàn tiền',general:'Hỗ trợ chung',support:'Hỗ trợ kỹ thuật',billing:'Hóa đơn & Thanh toán',returns:'Đổi trả & Hoàn tiền'},
  priority:{urgent:'Khẩn cấp',high:'Cao',medium:'Trung bình',low:'Thấp'},
  sentiment:{negative:'Tiêu cực',neutral:'Trung tính',positive:'Tích cực'},
  status:{open:'Đang mở',in_progress:'Đang xử lý',resolved:'Đã giải quyết',pending:'Chờ xử lý',shipping:'Đang giao',completed:'Hoàn tất',cancelled:'Đã hủy',active:'Đang kinh doanh',discontinued:'Ngừng kinh doanh'},
  assigned_department:{support:'Chăm sóc khách hàng',technical_support:'Kỹ thuật & Bảo hành',sales:'Kinh doanh',logistics:'Giao vận',finance:'Tài chính',repair:'Sửa chữa'},
  stage:{New:'Mới',Qualified:'Đã xác thực',Proposal:'Đã báo giá',Won:'Thành công',Lost:'Thất bại'},
  tier:{Cold:'Lạnh',Warm:'Ấm',Hot:'Nóng',Standard:'Tiêu chuẩn',VIP:'VIP',Enterprise:'Doanh nghiệp'},
}
function labelValue(field:string, value:unknown) {
  const key = String(value ?? '')
  return enumLabels[field]?.[key] ?? text(value).replaceAll('_',' ')
}
function Cell({ field, value }: {field:string;value:unknown}) {
  if (['total_amount','price_vnd','estimated_value','unit_price'].includes(field)) return money(value)
  if (field==='created_at') return dateText(value)
  if (field==='created_by_ai') return <Badge tone={value ? 'accent' : ''}>{value ? 'Tạo bởi AI Copilot' : 'Thủ công'}</Badge>
  if (['category','assigned_department'].includes(field)) return labelValue(field, value)
  if (['tier','status','payment_status','priority','sentiment','stage'].includes(field)) return <Badge tone={tone(value)}>{labelValue(field, value)}</Badge>
  return text(value)
}
function Records({ fields, rows }: {fields:string[];rows:Row[]}) {
  return <Table headers={fields.map(field=>labels[field]||field)} rows={rows.map(row=>fields.map(field=><Cell field={field} value={row[field]}/>))}/>
}
function EntityForm({ fields, record, save, cancel }: {fields:Field[];record?:Entity;save:(data:Row)=>Promise<void>;cancel:()=>void}) {
  const [saving,setSaving]=useState(false); const [error,setError]=useState('')
  async function submit(event:FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form=new FormData(event.currentTarget)
    const payload: Row={}
    for (const field of fields) {
      const raw=String(form.get(field.name) ?? '').trim()
      payload[field.name]=raw==='' && field.nullable ? null : field.type==='number' ? Number(raw) : raw
    }
    setSaving(true);setError('')
    try { await save(payload) } catch(err) { setError(errorText(err)) } finally {setSaving(false)}
  }
  return <form onSubmit={submit} className="form-stack"><Notice text={error}/>
    {fields.map(field=>{
      const value=record?.[field.name]
      const initial=value == null ? field.initial ?? '' : String(value)
      return <label key={field.name}>{labels[field.name]}{field.choices
        ? <select name={field.name} required={field.required} defaultValue={initial || field.choices[0]}>{field.choices.map(choice=><option value={choice} key={choice}>{labelValue(field.name, choice)}</option>)}</select>
        : field.type==='textarea'
          ? <textarea name={field.name} required={field.required} defaultValue={initial} rows={3}/>
          : <input name={field.name} required={field.required} type={field.type ?? 'text'} min={field.type==='number'?0:undefined} defaultValue={initial}/>}</label>
    })}
    <div className="actions"><button type="button" className="button" onClick={cancel}>Hủy</button><button className="button primary" disabled={saving}>{saving?'Đang lưu…':'Lưu thay đổi'}</button></div>
  </form>
}
function EditControls({ resource, record, session, updated }: {resource:Resource;record:Entity;session:Session;updated:()=>void}) {
  const [edit,setEdit]=useState(false)
  const role=session.user.role
  const fields: Field[] = resource==='customers' && ['admin','sales'].includes(role) ? customerFields
    : resource==='products' && role==='admin' ? [{name:'stock_qty',type:'number',required:true}]
    : resource==='orders' && role!=='support' ? [{name:'status',choices:orderStates},{name:'payment_status',choices:['paid','unpaid','refunded']}]
    : resource==='tickets' ? [{name:'status',choices:ticketStates}]
    : resource==='leads' ? [{name:'stage',choices:stages}] : []
  if (!fields.length) return null
  return edit ? <EntityForm fields={fields} record={record} cancel={()=>setEdit(false)} save={async data=>{
    await write(`/api/crm/${resource}/${record.id}`,session,'PATCH',data);setEdit(false);updated()
  }}/> : <button className="button" type="button" onClick={()=>setEdit(true)}>{resource==='products'?'Cập nhật tồn kho':resource==='leads'?'Chuyển giai đoạn':resource==='customers'?'Sửa hồ sơ':'Đổi trạng thái'}</button>
}
const detailFields: Record<Resource,string[]> = {
  customers:['full_name','email','phone','company','tier','created_at'],
  orders:['order_code','status','payment_status','total_amount','created_at'],
  products:['name','sku','category','price_vnd','stock_qty','warranty_months','status'],
  tickets:['ticket_code','category','priority','sentiment','status','assigned_department','assigned_to','created_by_ai','created_at'],
  leads:['contact_name','contact_info','company','estimated_value','lead_score','tier','stage','assigned_to'],
}
const asRows = (value:unknown) => Array.isArray(value) ? value as Row[] : []
function Score({ record }: {record:Entity}) {
  const raw=record.score_breakdown_json
  let scores: Row
  try { scores=typeof raw==='string' ? JSON.parse(raw) ?? {} : (raw as Row) ?? {} } catch { scores={} }
  return <Panel title="Bảng điểm tiềm năng"><Table headers={['Tiêu chí','Điểm']} rows={Object.entries(scores).map(([name,value])=>[
    ({need:'Nhu cầu',budget:'Ngân sách',timeline:'Thời gian',time:'Thời gian',value:'Giá trị dự kiến'} as Record<string,string>)[name]||name,text(value),
  ])}/></Panel>
}
function CustomerSummary({ id, session }: {id:number;session:Session}) {
  const [busy,setBusy]=useState(false);const [error,setError]=useState('');const [answer,setAnswer]=useState('')
  async function summarize() {
    setBusy(true);setError('')
    try { const result=await write<{summary:string}>(`/api/crm/customers/${id}/summary`,session,'POST');setAnswer(result.summary) }
    catch (err) {setError(errorText(err))} finally {setBusy(false)}
  }
  return <Panel title="Tóm tắt khách hàng"><div className="section-pad form-stack">
    <button className="button" type="button" disabled={busy} onClick={()=>void summarize()}><Sparkles size={15}/>{busy?'Đang tóm tắt…':'AI Customer Summary'}</button>
    <Notice text={error}/>{answer && <p className="pre-line">{answer}</p>}
  </div></Panel>
}
function Detail({ session, resource, id, close, updated }: {session:Session;resource:Resource;id:string;close:()=>void;updated:()=>void}) {
  const {data:record,error,loading,reload}=useResource<Entity>(`/api/crm/${resource}/${encodeURIComponent(id)}`,session)
  return <Drawer title={record ? text(record[resources[resource].primary]) : 'Chi tiết bản ghi'} close={close}>
    <Notice text={error}/>{loading && <Loading/>}{record && <div className="detail-stack">
      {resource==='tickets' && <>
        <div className="ticket-desc p-3"><dt>Mô tả</dt><p className="pre-line">{text(record.description)}</p></div>
        {Boolean(record.customer) && <div className="ticket-desc p-3"><dt>Khách hàng liên kết</dt>
          <Link className="record-link" to={`/customers/${String((record.customer as Row).id)}`}>{text((record.customer as Row).full_name)}{ (record.customer as Row).company ? ` · ${text((record.customer as Row).company)}` : ''}</Link></div>}
      </>}
      {resource==='leads' && <div className="ticket-desc p-3"><dt>Nhu cầu</dt><p className="pre-line">{text(record.need_summary)}</p></div>}
      <dl className={'facts'+(resource==='tickets' || resource==='leads'?' compact-facts':'')}>{detailFields[resource].map(field=><div key={field}><dt>{labels[field]}</dt><dd><Cell field={field} value={record[field]}/></dd></div>)}
      {resource==='customers' && <div><dt>Tổng chi tiêu</dt><dd>{money(record.total_spend)}</dd></div>}</dl>
      <EditControls resource={resource} record={record} session={session} updated={()=>{reload();updated()}}/>
      {resource==='customers' && <>
        <CustomerSummary id={record.id} session={session}/>
        <Panel title="Lịch sử đơn hàng"><Records fields={['order_code','status','total_amount']} rows={asRows(record.orders)}/></Panel>
        {Array.isArray(record.tickets) && <Panel title="Ticket"><Records fields={['ticket_code','subject','status']} rows={asRows(record.tickets)}/></Panel>}
        {Array.isArray(record.leads) && <Panel title="Lead"><Records fields={['contact_name','stage','lead_score']} rows={asRows(record.leads)}/></Panel>}
      </>}
      {resource==='orders' && <>
        {record.customer && <Panel title="Khách hàng"><div className="section-pad">{text((record.customer as Row).full_name)} · {text((record.customer as Row).company)}</div></Panel>}
        <Panel title="Sản phẩm trong đơn"><Records fields={['sku','name','quantity','unit_price']} rows={asRows(record.order_items)}/></Panel>
      </>}
      {resource==='leads' && <Score record={record}/>}
    </div>}
  </Drawer>
}
export function CrmPage({ resource, session, id }: {resource:Resource;session:Session;id?:string}) {
  const navigate=useNavigate()
  const info=resources[resource]
  const {data,error,loading,reload}=useResource<Entity[]>(`/api/crm/${resource}?limit=500`,session)
  const [search,setSearch]=useState(''); const [filter,setFilter]=useState('');const [creating,setCreating]=useState(false)
  const [moveError,setMoveError]=useState('');const [moving,setMoving]=useState<number|null>(null)
  const items=(data ?? []).filter(row=>(!filter || row[info.filter]===filter) &&
    Object.values(row).some(value=>String(value ?? '').toLocaleLowerCase('vi').includes(search.trim().toLocaleLowerCase('vi'))))
  const canCreate=resource==='customers' && ['admin','sales'].includes(session.user.role)
  async function move(id:number,stage:string) {
    const record=items.find(item=>item.id===id)
    if (!record || record.stage===stage || moving!==null) return
    setMoving(id);setMoveError('')
    try { await write(`/api/crm/leads/${id}`,session,'PATCH',{stage});reload() }
    catch(error) {setMoveError(errorText(error))} finally {setMoving(null)}
  }
  return <div className="page"><PageHead title={info.title} description={info.desc}>
    {canCreate && <button className="button primary" onClick={()=>setCreating(true)}><Plus size={16}/> Thêm khách hàng</button>}
  </PageHead><Notice text={error || moveError}/>
    {resource==='tickets' && data && <Kpis entries={['open','in_progress','resolved','urgent'].map((status,i)=>({
      label:['Đang mở','Đang xử lý','Đã giải quyết','Khẩn cấp'][i],value:data.filter(row=>i===3 ? row.priority===status : row.status===status).length,
    }))}/>}
    <div className="toolbar"><label className="search-field"><Search size={16}/><input aria-label="Tìm kiếm" placeholder={resource==='orders'?'Tìm theo mã đơn…':'Tìm kiếm…'} value={search} onChange={e=>setSearch(e.target.value)}/></label>
      <select aria-label={labels[info.filter]} value={filter} onChange={e=>setFilter(e.target.value)}><option value="">Tất cả {labels[info.filter].toLowerCase()}</option>
        {info.values.map(value=><option value={value} key={value}>{labelValue(info.filter, value)}</option>)}</select><span className="toolbar-count">{data ? `${items.length} bản ghi` : ''}</span>
    </div>
    {loading?<Loading/>:resource==='leads' ? <div className="kanban">
      {stages.map(stage=>{
        const cards=items.filter(row=>row.stage===stage)
        return <section className="kanban-column" key={stage} onDragOver={event=>event.preventDefault()} onDrop={event=>{
          event.preventDefault();void move(Number(event.dataTransfer.getData('text/plain')),stage)
        }}><h2>{labelValue('stage', stage)}<Badge>{cards.length}</Badge></h2>
          {cards.map(row=><article className="lead-card" draggable={moving!==row.id} key={row.id} onDragStart={event=>event.dataTransfer.setData('text/plain',String(row.id))}>
            <Link to={`/leads/${row.id}`}><strong>{text(row.company||row.contact_name)}</strong><ArrowUpRight size={14}/></Link>
            <small>{text(row.contact_name)}</small><p>{money(row.estimated_value)}</p><div><Badge tone={tone(row.tier)}>{labelValue('tier', row.tier)}</Badge><span>{text(row.lead_score)}/100</span></div>
          </article>)}{cards.length===0 && <div className="kanban-empty">Chưa có cơ hội</div>}
        </section>
      })}
    </div> : <Panel>{error ? <Empty text="Không tải được dữ liệu."/> : <Table headers={info.columns.map(field=>labels[field] || field)}
      rows={items.map(row=>info.columns.map((field,i)=>i===0?<Link className="record-link" to={`/${resource}/${row.id}`}>{text(row[field])}</Link>:<Cell field={field} value={row[field]}/>))}
      empty="Không có bản ghi phù hợp."/>}</Panel>}
    {creating && <Drawer title="Thêm khách hàng" close={()=>setCreating(false)}><EntityForm fields={customerFields} cancel={()=>setCreating(false)} save={async data=>{
      const entry=await write<Entity>('/api/crm/customers',session,'POST',data)
      setCreating(false);reload();navigate(`/customers/${entry.id}`)
    }}/></Drawer>}
    {id && <Detail key={id} id={id} resource={resource} session={session} close={()=>navigate('/'+resource)} updated={reload}/>}
  </div>
}
