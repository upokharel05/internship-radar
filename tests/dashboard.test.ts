import test from 'node:test'
import assert from 'node:assert/strict'
import {defaults,selectJobs,safeLink,stage} from '../src/dashboard.ts'
import type { Job } from '../src/dashboard.ts'
const job = {id:'a',aliases:['old'],title:'Software intern',company:'Acme',location:'Remote',category:'SWE',status:'Eligible',active:true,posted:'2026-12-01',discovered:'2026-12-02',sources:['Intern List']} as Job
test('default feed includes active matches and orders newer first',()=>{
  const rows=[job,{...job,id:'b',discovered:'2026-12-03'},{...job,id:'c',active:false},{...job,id:'d',status:'Needs Review'}]
  assert.deepEqual(selectJobs(rows,defaults,{},'').map(j=>j.id),['b','a'])
})
test('application tracking survives merged source identities',()=>assert.equal(stage(job,{old:'Applied'}),'Applied'))
test('combined filters use independent fields',()=>{
  assert.equal(selectJobs([job],{...defaults,search:'acme',location:'remote',source:'Intern List',stage:'Applied'},{a:'Applied'},'').length,1)
  assert.equal(selectJobs([job],{...defaults,date:'2026-12-02'},{},'').length,0)
})
test('application URLs reject unsafe protocols',()=>assert.equal(safeLink('javascript:alert(1)'),undefined))

