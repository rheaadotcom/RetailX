// Receive the actual isolated ZIP responses over stdin. Never persist a dataset.
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
import {chromium} from 'playwright-core'

let input=''
for await (const chunk of process.stdin) input+=chunk
const responses=JSON.parse(input)
const browser=await chromium.launch({channel:'chrome'})
try {
  const page=await browser.newPage()
  const errors=[]
  const requests=new Set()
  page.on('console',m=>{if(m.type()==='error') errors.push(m.text().slice(0,80))})
  page.on('pageerror',e=>errors.push(e.message))
  const origin='https://dashboard.example.com'
  let stale=false
  await page.route('**/*', async route=>{
    const url=new URL(route.request().url())
    if(url.origin!==origin){
      errors.push('External dependency')
      return route.abort()
    }
    if(url.pathname.startsWith('/api/')){
      const path=url.pathname.slice(5)+url.search
      requests.add(path)
      const json=responses[path]
      if(!json){errors.push('Unknown API path');return route.abort()}
      return route.fulfill({json:stale && path==='health'?{...json,stale:true,status:'stale'}:json})
    }
    const file=/^\/(assets\/[\w.-]+|favicon\.svg)$/.test(url.pathname)?url.pathname:'/index.html'
    return route.fulfill({path:'dist'+file})
  })
  const html=await readFile('dist/index.html','utf8')
  assert.ok(html.includes('assets/'))
  const routes=['','dashboard','sales','products','customers','stores','channels','pipeline','cloud','settings']
  const charts=[2,6,3,1,2,1,2,0,0,0]
  for(const [i,path] of routes.entries()){
    await page.goto(origin+'/'+path)
    await page.getByText(/S3 snapshot published/).waitFor()
    await page.waitForFunction(()=>!document.querySelector('.rx-loading,.animate-pulse'))
    if(charts[i]) await page.locator('.recharts-surface').nth(charts[i]-1).waitFor()
    assert.equal(await page.locator('[role=alert]').count(),0)
    assert.doesNotMatch(await page.locator('body').innerText(),/Oracle connected|No data available|NaN|Invalid Date/)
    if(path==='dashboard'){
      const k=responses['dashboard/kpis']
      assert.equal(await page.locator('.rx-tile strong').first().getAttribute('title'),k.net_revenue.toLocaleString('en-US'))
    }
    console.log('Production',path||'landing','ms',Math.round(await page.evaluate(()=>performance.now())))
  }
  assert.equal(requests.size,12)
  stale=true
  await page.reload()
  await page.getByText(/Stale data/).first().waitFor()
  assert.deepEqual(errors,[])
  console.log('Production browser contract and stale state passed')
} finally {
  await browser.close()
}
