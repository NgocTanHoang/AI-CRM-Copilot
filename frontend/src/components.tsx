import { useEffect, useRef, type ReactNode } from 'react'
import { AlertCircle, Inbox, LoaderCircle, X } from 'lucide-react'

export function Notice({ text, kind = 'error' }: { text?: string; kind?: 'error' | 'success' }) {
  return text ? <div className={'notice '+kind} role={kind === 'error' ? 'alert' : 'status'}><AlertCircle size={16}/><span>{text}</span></div> : null
}
export function Empty({ text = 'Chưa có dữ liệu' }: { text?: string }) {
  return <div className="empty"><Inbox size={21}/><span>{text}</span></div>
}
export function Loading() { return <div role="status" className="empty"><LoaderCircle className="spin" size={20}/> Đang tải…</div> }
export function PageHead({ title, description, children }: { title: string; description?: string; children?: ReactNode }) {
  return <header className="page-head"><div><h1>{title}</h1>{description && <p>{description}</p>}</div>{children}</header>
}
export function Panel({ title, header, children, className = '' }: { title?: string; header?: ReactNode; children: ReactNode; className?: string }) {
  return <section className={'panel '+className}>{(title || header) && <header className="panel-head">{title && <h2>{title}</h2>}{header}</header>}{children}</section>
}
export function Badge({ children, tone = '' }: { children: ReactNode; tone?: string }) { return <span className={'badge '+tone}>{children}</span> }
export function Kpis({ entries }: { entries: {label: string; value: ReactNode; detail?: string; icon?: ReactNode}[] }) {
  return <div className="kpis">{entries.map(({label,value,detail,icon}) => <article className="kpi" key={label}><header>{label}{icon}</header><strong>{value}</strong>{detail && <small>{detail}</small>}</article>)}</div>
}
export function Table({ headers, rows, empty, columnClasses }: { headers: ReactNode[]; rows: ReactNode[][]; empty?: string; columnClasses?: string[] }) {
  return rows.length ? <div className="table-scroll"><table><thead><tr>{headers.map((cell,i)=><th className={columnClasses?.[i]} scope="col" key={i}>{cell}</th>)}</tr></thead><tbody>
    {rows.map((row,i)=><tr key={i}>{row.map((cell,j)=><td className={columnClasses?.[j]} key={j}>{cell}</td>)}</tr>)}
  </tbody></table></div> : <Empty text={empty}/>
}
export function Drawer({ title, close, children }: { title: string; close: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const dialog = ref.current
    if (dialog && !dialog.open) dialog.showModal()
    return () => { if (dialog?.open) dialog.close() }
  }, [])
  return <dialog ref={ref} className="drawer" aria-label={title} onCancel={event=>{event.preventDefault();close()}}
    onClick={event=>{if (event.target===event.currentTarget) close()}}>
    <section className="drawer-inner"><header className="panel-head"><h2>{title}</h2><button className="icon-button" type="button" onClick={close} aria-label="Đóng"><X size={20}/></button></header>
    <div className="drawer-body">{children}</div></section>
  </dialog>
}
export function Tabs({ items, current, select }: { items: string[]; current: string; select: (value: string) => void }) {
  return <div className="tabs" aria-label="Chế độ xem">{items.map(item=><button type="button" key={item} aria-pressed={current===item} onClick={()=>select(item)}>{item}</button>)}</div>
}
