export const statuses = ['Eligible','Likely Eligible','Needs Review','Ineligible','Unable to Verify']
export const stages = ['Not applied','Interested','Applied','Interviewing','Rejected','Offer received','Not interested']
export interface Job {
  id:string; aliases:string[]; title:string; company:string; location:string; category:string; posted:string; discovered:string;
  application:string; url:string; compensation:string; status:string; confidence:string; explanation:string;
  quotes:string[]; sources:string[]; active:boolean; pending:boolean
}
export type Tracking = Record<string,string>
export function stage(j:Job, track:Tracking) {
  return [j.id,...j.aliases].map(id=>track[id]).find(v=>stages.includes(v)) || stages[0]
}
export function localDay(value:string) { return new Date(value).toLocaleDateString() }
export const defaults = {search:'',status:'Matches',company:'',location:'',category:'',source:'',stage:'',date:'',recent:false,closed:false,sort:'Newest discovered'}
export type Filters = typeof defaults
export function selectJobs(jobs:Job[], f:Filters, track:Tracking, today:string) {
  const match = (a:string,b:string)=>a.toLowerCase().includes(b.toLowerCase().trim())
  return jobs.filter(j=> (f.closed || j.active) && (f.status === 'All' || (f.status === 'Matches' ? statuses.slice(0,2).includes(j.status) : j.status === f.status))
    && match([j.title,j.company,j.category,j.location].join(' '),f.search) && match(j.company,f.company) && match(j.location,f.location)
    && (!f.category || j.category===f.category) && (!f.source || j.sources.includes(f.source)) && (!f.stage || stage(j,track)===f.stage)
    && (!f.date || j.posted>=f.date) && (!f.recent || localDay(j.discovered)===today))
    .sort((a,b)=> f.sort==='Company A–Z' ? a.company.localeCompare(b.company) : f.sort==='Newest posted' ? b.posted.localeCompare(a.posted) :
      b.discovered.localeCompare(a.discovered) || b.posted.localeCompare(a.posted))
}
export function safeLink(value:string) {
  try {const u=new URL(value); return ['https:','http:'].includes(u.protocol) ? u.href : undefined} catch {return undefined}
}

