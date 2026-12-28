import {build} from 'esbuild'
import fs from 'node:fs'
import path from 'node:path'
import {execFileSync} from 'node:child_process'
const rev='a27af8b2726eccfcbdbffc1c79b5100248bb81bc', root='.scratch/dsh11'
const git=(...args)=>execFileSync('git',['-C',root,...args],{encoding:'utf8'}).trim()
if(git('rev-parse','HEAD')!==rev||git('status','--porcelain')) throw Error('DSH checkout mismatch')
const alias={zod:'zod-dsh'}
for(const file of git('ls-files','packages/**/package.json','vendor/*/package.json').split('\n')){
  if(!/^(packages\/[^/]+|vendor)\/[^/]+\/package.json$/.test(file))continue
  const dir=path.resolve(root,path.dirname(file))
  const pkg=JSON.parse(fs.readFileSync(path.join(dir,'package.json')))
  if(pkg.name&&fs.existsSync(path.join(dir,'src/index.ts')))alias[pkg.name]=path.join(dir,'src')
}
const result=await build({entryPoints:['dsh_host.mjs'],plugins:[{name:'inline-version',setup(b){
    b.onLoad({filter:/attribution\.ts$/},({path})=>({loader:'ts',contents:fs.readFileSync(path,'utf8').replace("createRequire(import.meta.url)('../package.json')","require('../package.json')")}))
  }}],platform:'node',format:'esm',bundle:true,target:'node24',alias,metafile:true,
  outfile:'build/dsh/loop.mjs',legalComments:'inline',logLimit:5,minify:true})
console.log([...new Set(Object.keys(result.metafile.inputs).filter(p=>p.startsWith('node_modules')).map(p=>p.split('/')[1]))])
const binary='build/dsh/node.exe'
if(!fs.existsSync(binary)||!fs.readFileSync(binary).equals(fs.readFileSync(process.execPath)))
  fs.copyFileSync(process.execPath,binary)
fs.copyFileSync('node_modules/zod-dsh/LICENSE','build/dsh/Zod-LICENSE.txt')
fs.copyFileSync(root+'/LICENSE','build/dsh/DSH-LICENSE.txt')
for(const dep of ['cordis','cosmokit','schemastery'])
  fs.copyFileSync(root+'/vendor/'+dep+'/LICENSE','build/dsh/'+dep+'-LICENSE.txt')
for(const dep of ['@modelcontextprotocol/client','@modelcontextprotocol/core','pkce-challenge','jose','eventsource','eventsource-parser']){
  const base='node_modules/'+dep+'/LICENSE'
  fs.copyFileSync(fs.existsSync(base)?base:base+'.md','build/dsh/'+dep.replace('/','-')+'-LICENSE.txt')
}
