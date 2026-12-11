import { lazy, Suspense, useEffect, useState, type FormEvent } from 'react'
import { BrowserRouter, NavLink, Navigate, Route, Routes, useLocation, useNavigate, useParams } from 'react-router-dom'
import { Activity, ArrowRight, Box, ChevronDown, Database, LayoutDashboard, LifeBuoy, LogOut, Menu, Settings2, ShoppingBag, Sparkles, TrendingUp, Users } from 'lucide-react'
import { errorText, write, type Role, type Session } from './api'
import { Loading, Notice } from './components'
import { CrmPage } from './Crm'
import type { Resource } from './contracts'
import './App.css'

const DashboardPage = lazy(()=>import('./Dashboard').then(module=>({default:module.DashboardPage})))
const CopilotPage = lazy(()=>import('./Copilot').then(module=>({default:module.CopilotPage})))
const KnowledgePage = lazy(()=>import('./Operations').then(module=>({default:module.KnowledgePage})))
const SettingsPage = lazy(()=>import('./Operations').then(module=>({default:module.SettingsPage})))
const MonitoringPage = lazy(()=>import('./Monitoring').then(module=>({default:module.MonitoringPage})))

const roles: Record<Role,string> = { admin:'Admin', sales:'Sales', support:'Support', ai_engineer:'AI Engineer' }
const all: Role[] = ['admin','sales','support','ai_engineer']
const crm: Role[] = ['admin','sales','support']
const engineers: Role[] = ['admin','ai_engineer']
const navigation = [
  { group:'Workspace', links:[
    { path:'dashboard', label:'Dashboard', icon:LayoutDashboard, roles:all },
    { path:'copilot', label:'AI Copilot', icon:Sparkles, roles:all },
  ] },
  { group:'CRM Management', links:[
    { path:'customers', label:'Customers', icon:Users, roles:crm },
    { path:'leads', label:'Cơ hội bán hàng', icon:TrendingUp, roles:['admin','sales'] },
    { path:'orders', label:'Orders', icon:ShoppingBag, roles:crm },
    { path:'products', label:'Products', icon:Box, roles:crm },
    { path:'tickets', label:'Support Tickets', icon:LifeBuoy, roles:['admin','support'] },
  ] },
  { group:'AI Management', links:[
    { path:'knowledge', label:'Knowledge Base', icon:Database, roles:engineers },
    { path:'monitoring', label:'AI Monitoring', icon:Activity, roles:engineers },
  ] },
  { group:'System', links:[{ path:'settings', label:'Settings', icon:Settings2, roles:['admin'] }] },
]
const navLinks = navigation.flatMap(group=>group.links)
const resources: Resource[] = ['customers','leads','orders','products','tickets']
const storageKey = 'techviet.crm.auth'

function readSession(): Session | null {
  try {
    const value: Session = JSON.parse(sessionStorage.getItem(storageKey) || 'null')
    return value?.access_token && value?.user && all.includes(value.user.role) ? value : null
  } catch { return null }
}
function Brand() {
  return <div className="brand"><span className="brand-mark"><Sparkles size={18}/></span><div><b>TechViet</b><small>CRM COPILOT</small></div></div>
}
function Login({ onLogin }: {onLogin: (session: Session)=>void}) {
  const [busy,setBusy]=useState(''); const [error,setError]=useState('')
  const navigate=useNavigate()
  async function submit(endpoint: string, data: object, label: string) {
    setBusy(label); setError('')
    try { onLogin(await write<Session>('/api/auth/'+endpoint,null,'POST',data)); navigate('/dashboard',{replace:true}) }
    catch (err) { setError(errorText(err)) }
    finally { setBusy('') }
  }
  function login(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    void submit('login',{username:fields.get('username'),password:fields.get('password')},'login')
  }
  return <main className="login-page"><Brand/><section className="login-card">
    <h1>Đăng nhập workspace</h1><p>Quản lý khách hàng, đơn hàng và Copilot của TechViet.</p>
    <Notice text={error}/>
    <form className="form-stack" onSubmit={login}>
      <label>Tên đăng nhập<input required maxLength={80} name="username" autoComplete="username" /></label>
      <label>Mật khẩu<input required maxLength={200} name="password" type="password" autoComplete="current-password" /></label>
      <button type="submit" className="button primary" disabled={Boolean(busy)}>{busy==='login'?'Đang đăng nhập…':'Đăng nhập'}<ArrowRight size={15}/></button>
    </form>
    <div className="login-demo"><h2>Tài khoản demo</h2><div>{all.map(role=><button className="button" key={role} disabled={Boolean(busy)}
      onClick={()=>void submit('demo-login',{role},role)}>{busy===role?'Đang kết nối…':roles[role]}</button>)}</div></div>
  </section></main>
}
function CrmRoute({ resource, session }: {resource:Resource;session:Session}) {
  const {id}=useParams()
  return <CrmPage key={resource} resource={resource} session={session} id={id} />
}
function Shell({ session, onLogin, onLogout }: {session:Session;onLogin:(session:Session)=>void;onLogout:()=>void}) {
  const { pathname } = useLocation()
  const navigate=useNavigate()
  const [menu,setMenu]=useState(false); const [mobile,setMobile]=useState(false)
  const [changing,setChanging]=useState(false); const [error,setError]=useState('')
  const current=navLinks.find(link=>link.path===pathname.split('/')[1])
  const role=session.user.role
  const engineer=engineers.includes(role)
  async function switchRole(next: Role) {
    setChanging(true);setError('')
    try { onLogin(await write<Session>('/api/auth/demo-login',null,'POST',{role:next})); setMenu(false); navigate('/dashboard') }
    catch (err) { setError(errorText(err)) }
    finally { setChanging(false) }
  }
  if (current && !current.roles.includes(role)) return <Navigate to="/dashboard" replace/>
  return <div className="workspace">
    <aside className={'sidebar'+(mobile?' mobile-open':'')}>
      <Brand/>
      <div className="workspace-picker"><span className="workspace-icon">TV</span><span><b>TechViet Retail</b><small>Workspace nội bộ</small></span></div>
      <nav aria-label="Điều hướng chính">{navigation.map(group=>{
        const links=group.links.filter(link=>link.roles.includes(role))
        return links.length>0 && <div className="nav-group" key={group.group}><div className="nav-label">{group.group}</div>
          {links.map(link=><NavLink key={link.path} to={'/'+link.path} onClick={()=>setMobile(false)}><link.icon size={17}/><span>{link.label}</span></NavLink>)}</div>
      })}</nav>
      <div className="sidebar-account"><span className="avatar">{roles[role].slice(0,2)}</span><span><b>{session.user.full_name}</b><small>{roles[role]}</small></span>
        <button className="icon-button" aria-label="Đăng xuất" onClick={onLogout}><LogOut size={16}/></button></div>
    </aside>
    <div className="workspace-body">
      <header className="topbar"><div className="breadcrumb"><button className="icon-button menu-mobile" type="button" aria-label="Menu" aria-expanded={mobile} onClick={()=>setMobile(!mobile)}><Menu size={18}/></button>
        <span>Workspace</span><span className="crumb-divider">/</span><b>{current?.label ?? 'Dashboard'}</b></div>
        <div className="account-menu"><button className="button compact" aria-expanded={menu} onClick={()=>setMenu(!menu)}><span className="role-dot"/>{roles[role]}<ChevronDown size={14}/></button>
          {menu && <div className="role-menu"><h2>Đổi tài khoản demo</h2><Notice text={error}/>{all.map(next=><button type="button" disabled={changing||next===role} key={next} onClick={()=>void switchRole(next)}>{roles[next]}</button>)}</div>}
        </div></header>
      <main className={current?.path==='copilot'?'main main-chat':'main'}>
        <Suspense fallback={<Loading/>}><Routes>
          <Route path="/dashboard" element={<DashboardPage session={session}/>}/>
          <Route path="/copilot" element={<CopilotPage session={session} engineer={engineer}/>}/>
          {resources.map(resource=><Route key={resource} path={'/'+resource+'/:id?'} element={<CrmRoute session={session} resource={resource}/>}/>)}
          <Route path="/knowledge" element={<KnowledgePage session={session}/>}/>
          <Route path="/monitoring" element={<MonitoringPage session={session}/>}/>
          <Route path="/settings" element={<SettingsPage session={session}/>}/>
          <Route path="*" element={<Navigate to="/dashboard" replace/>}/>
        </Routes></Suspense>
      </main>
    </div>
  </div>
}
export default function App() {
  const [session,setSession]=useState<Session|null>(readSession)
  function save(next: Session) { sessionStorage.setItem(storageKey,JSON.stringify(next)); setSession(next) }
  function logout(){ sessionStorage.removeItem(storageKey); setSession(null) }
  useEffect(()=>{
    window.addEventListener('crm:expired',logout)
    return ()=>window.removeEventListener('crm:expired',logout)
  },[])
  return <BrowserRouter>{session ? <Shell key={session.user.id} session={session} onLogin={save} onLogout={logout}/> :
    <Routes><Route path="/login" element={<Login onLogin={save}/>}/><Route path="*" element={<Navigate to="/login" replace/>}/></Routes>
  }</BrowserRouter>
}
