import { Activity, CircleDollarSign, LifeBuoy, Target, Users } from 'lucide-react'
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { dateText, money, useResource, type Session } from './api'
import { Badge, Empty, Kpis, Loading, Notice, PageHead, Panel, Table } from './components'
import type { Dashboard } from './contracts'

export function DashboardPage({ session }: {session:Session}) {
  const {data,error,loading}=useResource<Dashboard>('/api/crm/dashboard',session)
  const statusTotal=data?.ticket_status.reduce((sum,item)=>sum+item.count,0) || 0
  return <div className="page"><PageHead title="Dashboard" description="Kết quả kinh doanh, chăm sóc khách hàng và hoạt động Copilot."/>
    <Notice text={error}/>{loading && <Loading/>}{data && <>
      <Kpis entries={[
        {label:'Doanh thu',value:money(data.revenue),icon:<CircleDollarSign size={17}/>,detail:'Từ đơn hàng đã hoàn tất'},
        {label:'Khách hàng',value:data.total_customers,icon:<Users size={17}/>},
        {label:'Lead đang mở',value:data.active_leads,icon:<Target size={17}/>},
        {label:'Ticket đang mở',value:data.open_tickets,icon:<LifeBuoy size={17}/>},
      ]}/>
      <div className="panel-grid"><Panel title="Doanh thu theo tháng"><div className="chart">{data.monthly_revenue.length ?
        <ResponsiveContainer width="100%" height="100%"><LineChart data={data.monthly_revenue} margin={{top:16,right:18,left:9,bottom:0}}>
          <CartesianGrid stroke="#e8eaf0" vertical={false}/><XAxis dataKey="month" tickLine={false} axisLine={false}/>
          <YAxis tickLine={false} axisLine={false} tickFormatter={amount=>`${amount/1_000_000} tr`}/>
          <Tooltip formatter={amount=>[money(amount),'Doanh thu']}/><Line dataKey="revenue" stroke="#5564d9" strokeWidth={2.5} connectNulls dot={{r:3}} isAnimationActive={false}/>
        </LineChart></ResponsiveContainer> : <Empty/>}</div></Panel>
        <Panel title="Ticket theo trạng thái"><div className="ticket-breakdown">
          {['open','in_progress','resolved'].map((status,i)=>{
            const value=data.ticket_status.find(row=>row.status===status)?.count ?? 0
            return <div className="breakdown-row" key={status}><div><span>{['Đang mở','Đang xử lý','Đã giải quyết'][i]}</span><b>{value}</b></div>
              <div className="progress-track"><span style={{width:`${statusTotal?value/statusTotal*100:0}%`}}/></div></div>
          })}
        </div></Panel></div>
      <div className="panel-grid"><Panel title="Đơn hàng gần đây"><Table headers={['Mã đơn','Trạng thái','Tổng tiền']} rows={data.recent_orders.map(row=>[
        <strong>{String(row.order_code)}</strong>,<Badge>{String(row.status)}</Badge>,money(row.total_amount),
      ])}/></Panel><Panel title="Hoạt động AI gần đây">{data.recent_ai_activity.length ? data.recent_ai_activity.map((row,i)=>
        <div className="activity-row" key={i}><Activity size={15}/><span>{String(row.tool_called ?? 'Copilot')}</span><Badge tone={row.status==='error'?'negative':''}>{String(row.status)}</Badge><time>{dateText(row.created_at)}</time></div>) : <Empty/>}</Panel></div>
    </>}
  </div>
}
