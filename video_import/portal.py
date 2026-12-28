"""An isolated, visible, in-memory browser. Only a user opens a login window."""
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit,urljoin,parse_qs
import re,atexit
pool=ThreadPoolExecutor(1)
sessions={}
browser=None
driver=None
sites={'哔哩哔哩':'https://www.bilibili.com/','抖音':'https://www.douyin.com/','小红书':'https://www.xiaohongshu.com/explore'}
def site_for(url):
 return next((k for k,v in sites.items() if urlsplit(url).hostname==urlsplit(v).hostname),None)
def command(site,action,url='',lang='zh'):
 if site not in sites:raise ValueError('请选择受支持的平台')
 return pool.submit(run,site,action,url,lang).result(timeout=110)
def run(site,action,url,lang):
 global driver,browser
 from playwright.sync_api import sync_playwright
 from . import full
 home=sites[site];context=sessions.get(site)
 if context and (not browser.is_connected() or not context.pages):
  sessions.pop(site,None);context=None
 if action=='close':
  if context:context.close();sessions.pop(site,None)
  return {'open':False}
 if action=='login':
  if not browser or not browser.is_connected():
   if driver is None:driver=sync_playwright().start()
   browser=driver.chromium.launch(channel='msedge',headless=False)
  if not context:
   context=browser.new_context(accept_downloads=False);sessions[site]=context
   page=context.new_page();page.goto('https://passport.bilibili.com/login' if site=='哔哩哔哩' else home,wait_until='commit',timeout=18000)
  context.pages[0].bring_to_front()
  return {'open':True}
 if action=='status':
  login=False
  if context and site=='小红书':
   try:login=context.pages[0].locator('#login-btn').first.is_visible()
   except Exception:login=False
  return {'open':bool(context),'loginPrompt':login}
 if not context or site_for(url)!=site:raise ValueError('请先打开平台登录窗口，完成登录后保持窗口开启。')
 from . import session_reader
 return session_reader.read(context,site,url,lang)
