import React,{useEffect,useMemo,useState} from 'react'
import {createRoot} from 'react-dom/client'
import {defaults, Filters, Job, localDay, safeLink, selectJobs, stage, stages, statuses, Tracking} from './dashboard'
import './style.css'

type Feed={jobs:Job[];lastSuccess:string|null;run:{errors:Record<string,string>;queued:number;checked:number;failed:number}|null}
function stored<T,>(key:string,fallback:T):T {try{return JSON.parse(localStorage.getItem(key)||'null')??fallback}catch{return fallback}}
function Radar(){return <span className="radar" aria-hidden="true"><i/></span>}
function App(){
  const [feed,setFeed]=useState<Feed|null>(null),[error,setError]=useState(''),[f,setF]=useState<Filters>(defaults)
  const [track,setTrack]=useState<Tracking>(()=>stored('radar.tracking',{})),[limit,setLimit]=useState(30)
  const [filters,showFilters]=useState(false),[theme,setTheme]=useState(()=>stored('radar.dark',matchMedia('(prefers-color-scheme:dark)').matches))
  const [storageError,setStorageError]=useState(false)
  useEffect(()=>{fetch(import.meta.env.BASE_URL+'data/jobs.json',{cache:'no-cache'}).then(r=>{if(!r.ok)throw Error();return r.json()}).then(setFeed).catch(()=>setError('The job feed could not be loaded. Refresh to try again.'))},[])
  useEffect(()=>{document.documentElement.dataset.theme=theme?'dark':'light';try{localStorage.setItem('radar.dark',JSON.stringify(theme))}catch{}},[theme])
  function update<K extends keyof Filters>(k:K,v:Filters[K]){setF(old=>({...old,[k]:v}));setLimit(30)}
  function mark(j:Job,s:string){const next={...track,[j.id]:s};setTrack(next);try{localStorage.setItem('radar.tracking',JSON.stringify(next));setStorageError(false)}catch{setStorageError(true)}}
  const jobs=feed?.jobs||[],today=new Date().toLocaleDateString()
  const results=useMemo(()=>selectJobs(jobs,f,track,today),[jobs,f,track,today])
  const live=jobs.filter(j=>j.active),counts=statuses.map(s=>live.filter(j=>j.status===s).length)
  const num=(n:number)=>feed?n.toLocaleString():'—'
  function dropdown(label:string,k:'category'|'source'|'stage'|'sort',options:string[],all=true){
    return <label>{label}<select aria-label={label} value={f[k]} onChange={e=>update(k,e.target.value)}>{all&&<option value="">All</option>}{options.map(v=><option key={v}>{v}</option>)}</select></label>
  }
  return <><header><div className="wrap top"><a href="./" className="brand"><Radar/>Internship Radar</a><button aria-label="Switch color theme" className="theme" onClick={()=>setTheme(!theme)}>{theme?'☀ Light':'☾ Dark'}</button></div></header>
  <main className="wrap"><section className="overview"><div><h1>Opportunity overview</h1><p>Academic eligibility and application progress</p></div><div className="sync"><span className="dot"/>Last successful scan<br/><strong>{feed?.lastSuccess?new Date(feed.lastSuccess).toLocaleString(): 'Awaiting first scan'}</strong></div></section>
  <section className="metrics" aria-label="Discovery statistics">{[['Jobs discovered',jobs.length],['New matches today',live.filter(j=>statuses.slice(0,2).includes(j.status)&&localDay(j.discovered)===today).length],['Applications submitted',jobs.filter(j=>stages.slice(2,6).includes(stage(j,track))).length]].map(([label,value])=><div key={label}><span>{label}</span><b>{num(Number(value))}</b></div>)}</section>
  <section className="feed"><div className="feedhead"><h2>Internship feed</h2><span className="sourcecount">SimplifyJobs · Intern List</span></div>
  <div className="tabs" aria-label="Eligibility">{['Matches','All',...statuses].map((s,i)=><button aria-pressed={f.status===s} key={s} onClick={()=>update('status',s)}>{s}{i>=2&&<small>{num(counts[i-2])}</small>}</button>)}</div>
  <div className="toolbar"><input className="search" aria-label="Search internships" placeholder="Search roles, companies, or locations" value={f.search} onChange={e=>update('search',e.target.value)}/><button aria-expanded={filters} onClick={()=>showFilters(!filters)}>Filters</button>{dropdown('Sort','sort',['Newest discovered','Newest posted','Company A–Z'],false)}</div>
  {filters&&<div className="filtergrid">{(['company','location'] as const).map(k=><label key={k}>{k}<input value={f[k]} onChange={e=>update(k,e.target.value)}/></label>)}{dropdown('Category','category',[...new Set(jobs.map(j=>j.category))].sort())}{dropdown('Source','source',['SimplifyJobs','Intern List'])}{dropdown('Application status','stage',stages)}<label>Posted since<input type="date" value={f.date} onChange={e=>update('date',e.target.value)}/></label><label><input type="checkbox" checked={f.recent} onChange={e=>update('recent',e.target.checked)}/> Discovered today</label><label><input type="checkbox" checked={f.closed} onChange={e=>update('closed',e.target.checked)}/> Include closed</label><button onClick={()=>{setF(defaults);setLimit(30)}}>Reset filters</button></div>}
  {storageError&&<p role="alert">Browser storage is unavailable. Tracking changes last only for this session.</p>}
  {feed?.run&&Object.keys(feed.run.errors).length>0&&<p role="status">Source update delayed for {Object.keys(feed.run.errors).join(', ')}. Previously discovered listings are retained.</p>}
  <div className="resultcount" aria-live="polite">{error||(!feed?'Loading listings…':results.length.toLocaleString()+' internships')}{feed?.run&&<span>{feed.run.queued.toLocaleString()} awaiting checks</span>}</div>
  {feed&&!results.length&&<div className="empty"><Radar/><h3>No internships match this view</h3><button onClick={()=>{setF({...defaults,status:'All'});setLimit(30)}}>View all active internships</button></div>}
  <div className="cards">{results.slice(0,limit).map(j=><article key={j.id}><div className="cardtop"><div className="company"><span className="initial">{j.company.slice(0,1)}</span>{j.company}</div><span className={'status s'+statuses.indexOf(j.status)}>{j.pending?'Awaiting check':j.status}</span></div>
  <h3>{j.title}</h3><div className="meta">{[j.location,j.compensation,j.active?'':'Closed'].filter(Boolean).join(' · ')}</div><p>{j.explanation}</p>
  <details><summary>Qualification evidence · {j.confidence} confidence</summary>{j.quotes.length?j.quotes.map((q,i)=><blockquote key={i}>{q}</blockquote>):<p>{j.status==='Likely Eligible'?'The employer description contains no explicit academic timing passage.':'No verified employer evidence yet.'}</p>}</details>
  <div className="record">Discovered {localDay(j.discovered)} · {j.sources.join(' / ')}</div><div className="cardfoot"><select aria-label={'Application status for '+j.title} value={stage(j,track)} onChange={e=>mark(j,e.target.value)}>{stages.map(s=><option key={s}>{s}</option>)}</select>{safeLink(j.application||j.url)&&<a href={safeLink(j.application||j.url)} target="_blank" rel="noreferrer">{j.application?'Apply on company site':'Open listing'}</a>}</div></article>)}</div>
  {results.length>limit&&<button className="more" onClick={()=>setLimit(limit+30)}>Show more internships</button>}</section></main></>
}
createRoot(document.getElementById('root')!).render(<App/>)

