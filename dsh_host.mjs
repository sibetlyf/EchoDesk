// Dedicated DSH runtime. Only opaque step identifiers cross this boundary.
import {createInterface} from 'node:readline'
import {Context} from '@deepseek-ai/cordis'
import LlmRuntime,{createUserMessage,LlmAdapter} from '@deepseek-ai/dsh-llm'
import SessionStore from '@deepseek-ai/dsh-session-store'
import SessionData from '@deepseek-ai/dsh-session-data-persisted'
import Projection from '@deepseek-ai/dsh-session-projection'
import SystemPrompt from '@deepseek-ai/dsh-system-prompt'
import {createMcpToolDefinition} from '@deepseek-ai/dsh-mcp-client/tools'
import ToolRuntime from '@deepseek-ai/dsh-tools'
import * as Native from '@deepseek-ai/dsh-tool-registry-native'
import AgentRegistry from '@deepseek-ai/dsh-agent'
import AgentLoop from '@deepseek-ai/dsh-agent-loop'

const lines=createInterface({input:process.stdin})[Symbol.asyncIterator]()
const send=data=>process.stdout.write(JSON.stringify(data)+'\n')
async function receive(){
  const {value,done}=await lines.next()
  if(done)process.exit(0)
  return JSON.parse(value)
}
class MeetingAdapter extends LlmAdapter {
  async resolveModel(provider,model){return {provider,id:model,name:model}}
  async *stream({messages}){
    const prev=messages.at(-1)
    if(prev?.role==='tool'&&prev.isError)throw Error('tool failed')
    send({op:'plan',after:prev?.role})
    const {name,id}=await receive()
    const block=name?{type:'tool-call',name,id,arguments:'{}'}:{type:'text',text:'done'}
    yield {type:'block-start',index:0,blockType:block.type}
    yield name?{type:'tool-call-delta',index:0,id,name,argumentsDelta:'{}'}:{type:'text-delta',index:0,text:'done'}
    yield {type:'block-end',index:0,block}
    yield {type:'finish',reason:{kind:name?'tool-calls':'stop'}}
  }
}
async function run({tools}){
  let serial=0
  async function rpc(method,params={}){
    const id=++serial
    send({op:'mcp',jsonrpc:'2.0',id,method,params})
    const reply=await receive()
    if(reply.jsonrpc!=='2.0'||reply.id!==id||reply.error)throw Error('MCP protocol failure')
    return reply.result
  }
  if(!tools){
    await rpc('initialize',{protocolVersion:'2025-06-18',capabilities:{},clientInfo:{name:'EchoDesk',version:'1.12'}})
    send({op:'mcp',jsonrpc:'2.0',method:'notifications/initialized'})
    tools=(await rpc('tools/list')).tools
  }
  const ctx=new Context(), fibers=[]
  try {
    for(const plugin of [LlmRuntime,SessionStore,SessionData,Projection,SystemPrompt,ToolRuntime,Native,AgentRegistry,AgentLoop])
      fibers.push(await ctx.plugin(plugin,{}))
    ctx.llm.registerAdapter(['echo'],new MeetingAdapter())
    for(const tool of tools)ctx.tools.register(createMcpToolDefinition(ctx,{
      ...tool,rawName:tool.name,
      call:args=>rpc('tools/call',{name:tool.name,arguments:args})
    }))
    const {agent}=await ctx.agents.create({sessionId:'echo',agentOptions:{provider:'echo',model:'meeting'}})
    const idle=new Promise(resolve=>ctx.on('agent/status',e=>{
      if(e.agent===agent&&e.status==='idle')resolve()
    }))
    agent.followup(createUserMessage({content:[{type:'text',text:'plan'}],source:{kind:'user'}}))
    await idle
  } finally {for(const fiber of fibers.reverse())fiber.dispose()}
  send({op:'done'})
}
while(true)await run(await receive())
