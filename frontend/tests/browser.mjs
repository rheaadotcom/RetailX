// Run from frontend with a local API and Vite running. No warehouse writes.
import { chromium } from 'playwright-core'
import assert from 'node:assert/strict'
import { readFile, mkdir } from 'node:fs/promises'
import { join } from 'node:path'

const base = process.env.QA_URL || 'http://localhost:5173'
const browser = await chromium.launch({ channel: process.env.QA_CHANNEL || 'chrome' })
const page = await browser.newPage({viewport:{width:1440,height:960}})
const routes = ['','dashboard','sales','products','customers','stores','channels','pipeline','cloud','settings']
const plots = [2,6,3,1,2,1,2,0,0,0]
const errors = [], counts = {}
let faults = false
page.on('pageerror', e => errors.push(e.message))
page.on('console', m => { if (!faults && m.type()==='error') errors.push(m.text().slice(0,120)) })
page.on('request', r => {
  const path = r.url().split('/api/')[1]
  if(path) counts[path] = (counts[path] || 0) + 1
})
page.setDefaultTimeout(55000)
const at = selector => page.locator(selector)
const button = name => page.getByRole('button', {name,exact:true})
async function ready(path) {
  await at(path ? '.rx-shell main' : '.rx-home').waitFor()
  await page.waitForFunction(()=>!document.querySelector('.rx-loading,.animate-pulse,[aria-label="Checking Oracle"]'))
  await page.evaluate(()=>document.fonts.ready)
  if (plots[routes.indexOf(path)]) await at('.recharts-surface').nth(plots[routes.indexOf(path)]-1).waitFor()
  assert.equal(await at('main [role=alert]').count(),0)
}
async function open(path) {
  await page.goto(base+'/'+path)
  await ready(path)
}
async function matrix() {
  const dir = process.env.QA_SHOTS
  if(dir) await mkdir(dir,{recursive:true})
  const captures = {1920:'dashboard',1440:'',1024:'products',768:'pipeline',390:'customers',360:'dashboard'}
  const widths = [1920,1440,1024,768,390,360]
  const defects=[]
  for (const path of routes) {
    for(const key of Object.keys(counts)) delete counts[key]
    await page.setViewportSize({width:1440,height:960})
    await open(path)
    const ms = await page.evaluate(()=>Math.round(performance.now()))
    const repeated = Object.entries(counts).filter(([,v])=>v>1)
    console.log(path || 'landing','ready ms',ms,'requests',Object.keys(counts).length,'duplicates',repeated)
    assert.equal(repeated.length,0)
    for(const theme of ['light','dark']){
      await page.evaluate(t=>document.documentElement.dataset.theme=t,theme)
      for (const width of widths) {
        await page.setViewportSize({width,height:width<600?844:1024})
        await page.waitForTimeout(310)
        const issues = await page.evaluate(expected=>{
          const issues=[]
          if(document.documentElement.scrollWidth>innerWidth) issues.push('overflow')
          if(document.querySelectorAll('.recharts-surface').length!==expected) issues.push('chart count')
          for(const e of document.querySelectorAll('.recharts-surface,.rx-card,.rx-stage,.rx-platform section,.rx-settings section,.rx-header button,.rx-tile i')){
            const r=e.getBoundingClientRect()
            if(e.matches('.recharts-surface')&&(!r.width || !r.height)) issues.push('zero chart')
            if(r.width && (r.x < -1 || r.right>innerWidth+1)) issues.push('offscreen '+e.getAttribute('class'))
          }
          for(const group of document.querySelectorAll('.rx-tiles,.rx-grid,.rx-header,.rx-stages,.rx-heading,.rx-settings,.rx-key')){
            const boxes = Array.from(group.children,x=>x.getBoundingClientRect()).filter(r=>r.width&&r.height)
            if(boxes.some((r,i)=>boxes.slice(i+1).some(t=>Math.min(r.right,t.right)>Math.max(r.left,t.left)+1 && Math.min(r.bottom,t.bottom)>Math.max(r.top,t.top)+1))) issues.push('overlap '+group.className)
          }
          if(/NaN|undefined|Invalid Date/.test(document.body.innerText)) issues.push('invalid text')
          return issues
        },plots[routes.indexOf(path)])
        if (issues.length) defects.push([path,width,theme,issues])
        if(dir && captures[width]===path && theme===([360,1024,768].includes(width)?'dark':'light'))
          await page.screenshot({path:join(dir,(path||'landing')+'-'+width+'-'+theme+'.png'),fullPage:path!=='products'})
      }
    }
  }
  assert.deepEqual(defects,[])
  console.log('120 render checks passed')
}

async function stages() {
  const buttons=at('.rx-stages button')
  assert.equal(await buttons.count(),7)
  for(const b of await buttons.all()){
    await b.click()
    assert.equal(await b.getAttribute('aria-pressed'),'true')
    assert.equal(await at('.rx-stage h3').innerText(),await b.innerText())
  }
}
async function interactions(){
  await open('')
  for(const a of await at('.rx-home header nav a').all()){
    await a.click()
    assert.equal(new URL(page.url()).hash,await a.getAttribute('href'))
  }
  await stages()
  await at('.rx-hero a').click()
  await ready('dashboard')
  await button('Expand sidebar').click()
  await page.reload()
  await button('Collapse sidebar').click()
  await at('.rx-rail a').first().hover()
  await at('.rx-rail a span').first().waitFor()
  await page.keyboard.press('Control+k')
  await at('dialog[open] input').fill('zzzzz')
  await page.getByText('No matching modules').waitFor()
  await button('Close search').click()
  await button('Search modules').click()
  await at('dialog[open] input').fill('product')
  await page.keyboard.press('Enter')
  await at('main input').waitFor()
  await at('.rx-breadcrumb a').click()
  await at('.rx-tiles').waitFor()
  for (const path of routes.slice(1)) {
    await at('.rx-rail a[href="/'+path+'"]').click()
    await page.waitForURL(base+'/'+path)
    await page.waitForTimeout(310)
    await ready(path)
    if (path==='pipeline') await stages()
    if (path==='settings') break
    for (const select of await at('main select').all()) {
      for(const v of await select.locator('option').evaluateAll(list=>list.map(o=>o.value))){
        await select.selectOption(v)
        assert.equal(await select.inputValue(),v)
        if(v==='monthly'){
          await at('.rx-key b').first().waitFor()
          assert.match(await at('.rx-details').innerText(),/No previous month/)
        }
        if(['7','14'].includes(v) && await select.getAttribute('aria-label')==='Revenue trend period'){
          const legend=await select.locator('../..').locator('.rx-key').innerText()
          assert.match(legend,v==='7'?/Oct 24/:/Oct 17/)
        }
      }
      await select.selectOption({index:0})
    }
    for(const chart of await at('.rx-plot,.rx-ring').all()){
      await chart.scrollIntoViewIfNeeded()
      const chartBox=await chart.boundingBox()
      if(await chart.locator('.recharts-sector').count()){
        await page.mouse.move(chartBox.x+chartBox.width/2+66,chartBox.y+chartBox.height/2-12)
      } else await chart.hover()
      await chart.locator('.recharts-tooltip-wrapper').waitFor({state:'visible',timeout:5000})
      assert.ok((await chart.locator('.recharts-tooltip-wrapper').innerText()).trim())
    }
    if(['products','stores'].includes(path)){
      const input=at('main input')
      const id=await at('tbody td').nth(1).innerText()
      await input.fill(id.toLowerCase())
      assert.equal(await at('tbody tr').count(),1)
      await input.fill('not-found')
      await page.getByText('No matching records').waitFor()
      await input.fill('')
    }
    for (const th of await at('th:has(button)').all()){
      for(const direction of ['ascending','descending']){
        await th.locator('button').click()
        assert.equal(await th.getAttribute('aria-sort'),direction)
        const nums=await th.evaluate(h=>Array.from(h.closest('table').tBodies[0].rows,r=>Number(r.cells[h.cellIndex].innerText.replace(/[,%]/g,''))))
        if(nums.every(Number.isFinite)) assert.deepEqual(nums,nums.toSorted((x,y)=>direction==='ascending'?x-y:y-x))
      }
    }
    await at('.rx-header button[title]').first().click()
    await at('.rx-toast').waitFor()
    assert.match(await at('.rx-toast').innerText(),path==='cloud'?/saved snapshots/:/refreshed/)
    const [d]=await Promise.all([page.waitForEvent('download'),at('.rx-export').click()])
    assert.equal(d.suggestedFilename(),'RetailX-'+path+'.csv')
    const csv=await readFile(await d.path(),'utf8')
    assert.ok(csv.includes('"source"') && csv.split('\n').length>1)
    assert.doesNotMatch(csv,/customer_id|transaction_id|email|password|s3:\/\//i)
    if (path==='products') assert.equal(csv.split('\n').length,101)
    console.log(path,'CSV data rows',csv.split('\n').length-1)
  }
  await button('Test connection').click()
  await page.getByText(/Last checked/).waitFor()
  for(const theme of ['dark','light','system']){
    await page.getByRole('button',{name:new RegExp('^'+theme+'$','i')}).click()
    if(theme==='system') await page.emulateMedia({colorScheme:'dark'})
    await at('html[data-theme='+(theme==='light'?'light':'dark')+']').waitFor()
  }
  for(const v of ['5','15','1']) await at('main select').selectOption(v)
  await page.reload()
  await ready('settings')
  assert.equal(await at('main select').inputValue(),'1')
  await at('main select').selectOption('0')
  await page.setViewportSize({width:360,height:800})
  await button('Open navigation').click()
  await button('Close navigation').click()
  for(const path of routes.slice(1)){
    await button('Open navigation').click()
    await at('dialog[open] a[href="/'+path+'"]').click()
    await page.waitForURL(base+'/'+path)
    await at('.rx-drawer[open]').waitFor({state:'hidden'})
  }
  await page.goto(base+'/not-found')
  await page.waitForURL(base+'/dashboard')
  console.log('Navigation and controls passed')
}

async function failures(){
  faults=true
  await page.route('**/api/**',r=>r.abort('connectionrefused'))
  await page.goto(base+'/products')
  await at('.rx-loading').first().waitFor()
  await at('main [role=alert]').first().waitFor()
  await at('[aria-label$="unavailable"]').first().waitFor()
  await page.unrouteAll({behavior:'wait'})
  await at('main [role=alert] button').first().click()
  await ready('products')
  await page.route('**/api/products/top*',r=>r.fulfill({json:[]}))
  await page.reload()
  await page.getByText('No data available').first().waitFor()
  await page.unrouteAll({behavior:'wait'})
  await page.route('**/api/dashboard/kpis',async r=>{
    const response=await r.fetch()
    await r.fulfill({json:{...await response.json(),net_revenue:null}})
  })
  await page.goto(base+'/dashboard')
  await at('main [role=alert]').first().waitFor()
  await page.unrouteAll({behavior:'wait'})
  await at('main [role=alert] button').first().click()
  await ready('dashboard')
  await open('channels')
  await page.route('**/api/payments/performance',r=>r.fulfill({status:503,json:{detail:'internal test detail'}}))
  await button('Refresh data').click()
  await page.getByText('Some data could not be refreshed').waitFor()
  assert.doesNotMatch(await at('body').innerText(),/internal test detail/)
  const [d]=await Promise.all([page.waitForEvent('download'),at('.rx-export').click()])
  assert.match(d.suggestedFilename(),/-partial.csv/)
  await page.getByText(/Partial CSV/).waitFor()
  await page.unrouteAll({behavior:'wait'})
  await page.route('**/api/warehouse/status',async route=>{
    await new Promise(resolve=>setTimeout(resolve,23000))
    await route.abort().catch(()=>{})
  })
  await page.goto(base+'/pipeline')
  const start=Date.now()
  await page.getByText(/Warehouse unavailable/).waitFor({timeout:65000})
  console.log('Warehouse timeout after retry ms',Date.now()-start)
  await page.unrouteAll()
  await button('Retry').click()
  await page.getByText('Total Gold facts').waitFor()
  console.log('Failures and recovery passed')
}
try{
  console.log('Chrome',browser.version())
  const checks={matrix,interactions,failures}
  for(const check of process.argv.length>2?process.argv.slice(2):Object.keys(checks)) await checks[check]()
  assert.deepEqual(errors,[])
}finally{
  if(errors.length) console.error(errors)
  await browser.close()
}
