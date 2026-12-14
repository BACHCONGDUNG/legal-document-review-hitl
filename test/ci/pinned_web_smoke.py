"""Browser contract test for pinned integration; no Docker, credentials or LLM.

The explicit retrieval double validates UI/service wiring, not retrieval quality.
"""
from contextlib import contextmanager
import argparse
import json
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic,sleep

import httpx
from playwright.sync_api import expect,sync_playwright
import uvicorn
from backend.pinned_demo import prepare_sample,make_app
from backend.app.context.document_graph import prepare_pilot,CORPUS_DIR

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'runtime/lightrag/pinned-web-contract'

class RetrievalDouble:
 ready=True
 comparison_id='browser-contract'
 def __init__(self,registry):
  self.registry=registry;self.registry_sources=set(registry.chunks)
 def query(self,text):
  return dict(chunks=[dict(file_path=c.file_source,content=c.indexed_text) for c in self.registry.chunks.values()])

@contextmanager
def web(app):
 server=uvicorn.Server(uvicorn.Config(app,log_level='warning'))
 with socket.socket() as listener:
  listener.bind(('127.0.0.1',0));listener.listen();port=listener.getsockname()[1]
  thread=Thread(target=server.run,kwargs={'sockets':[listener]},daemon=True);thread.start()
  try:
   deadline=monotonic()+15
   while not server.started and monotonic()<deadline and thread.is_alive():sleep(.025)
   if not server.started:raise RuntimeError('CONTRACT_WEB_NOT_READY')
   yield f'http://127.0.0.1:{port}'
  finally:
   server.should_exit=True;thread.join(timeout=15)
   if thread.is_alive():raise RuntimeError('CONTRACT_WEB_STOP_TIMEOUT')


def main():
 global OUT
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('--channel',default=None)
 parser.add_argument('--semantic-mode',choices=['local','mock'],default='local')
 parser.add_argument('--output-dir',type=Path,default=OUT)
 args=parser.parse_args();OUT=args.output_dir
 OUT.mkdir(parents=True,exist_ok=True)
 outcomes=[]
 with TemporaryDirectory(prefix='hci_pinned_browser_') as temporary,sync_playwright() as pw:
  folder=Path(temporary);prepared=prepare_sample(folder/'sample');sample=Path(prepared['sample_dir'])
  selection=json.loads(Path(prepared['selection_file']).read_text(encoding='utf-8'))
  _,registry=prepare_pilot(sample,selection,'browser-contract')
  browser=pw.chromium.launch(channel=args.channel,headless=True)
  try:
   for enabled in (True,False):
    app=make_app(sample,selection,folder/('enabled' if enabled else 'disabled'),RetrievalDouble(registry) if enabled else None, settings={'HCI_SEMANTIC_MODE':args.semantic_mode})
    with web(app) as base:
     page=browser.new_page(viewport={'width':1440,'height':1000});errors=[]
     page.on('pageerror',lambda error:errors.append(str(error)))
     try:
      page.goto(base)
      expect(page.locator('.scope strong')).to_contain_text('LLM mÃ´ phá»ng' if args.semantic_mode=='mock' else 'quy táº¯c cá»¥c bá»™')
      page.get_by_role('tab',name='SÆ¡ Ä‘á»“ quan há»‡ vÄƒn báº£n',exact=True).click()
      if enabled:
       graph=page.get_by_role('region',name='SÆ¡ Ä‘á»“ quan há»‡ vÄƒn báº£n phÃ¡p luáº­t')
       graph.get_by_label('TÃ¬m theo sá»‘ hiá»‡u hoáº·c tÃªn vÄƒn báº£n').fill('99/2022/NÄ-CP')
       graph.get_by_role('button',name='TÃ¬m vÄƒn báº£n',exact=True).click()
       graph.locator('.graph-results').get_by_role('button').filter(has_text='99/2022/NÄ-CP').first.click()
       graph.get_by_role('button',name='Mở thông tin văn bản').click()
       panel=graph.locator('.graph-corpus-retrieval')
       panel.get_by_role('button',name='Truy xuáº¥t ngá»¯ cáº£nh cá»§a vÄƒn báº£n',exact=True).click()
       panel.get_by_role('button',name='Má»Ÿ báº±ng chá»©ng 99/2022/NÄ-CP',exact=True).click()
       expect(panel.get_by_text('CÃ¡c Ä‘oáº¡n lÃ  á»©ng viÃªn ngá»¯ cáº£nh; chÆ°a xÃ¡c nháº­n tráº£ lá»i Ä‘Ãºng cÃ¢u há»i hoáº·c chá»©ng minh tÃ¡c Ä‘á»™ng phÃ¡p lÃ½.',exact=True)).to_be_visible()
       expect(panel.get_by_text('SHA-256',exact=False)).to_be_visible()
      page.get_by_role('tab',name='PhÃ¢n tÃ­ch vÄƒn báº£n sá»­a Ä‘á»•i',exact=True).click()
      source=next((sample/CORPUS_DIR).glob('*-56666.docx'))
      page.locator('#s-file').set_input_files(source)
      page.get_by_role('button',name='TÃ¬m vÄƒn báº£n gá»‘c',exact=True).click()
      card=page.locator('#target-lookup .result-card').filter(has=page.get_by_role('heading',name='05/2011/TT-BTP',exact=True))
      candidate=card.locator('.report-issue').filter(has_text='05_2011_TT-BTP-26170.docx')
      expect(candidate).to_have_count(1,timeout=120000)
      if enabled:expect(candidate).to_have_attribute('data-index-snapshot-match','true')
      candidate.get_by_role('button',name='DÃ¹ng phiÃªn báº£n nÃ y',exact=True).click()
      expect(page.get_by_role('heading',name='BÃ¡o cÃ¡o Ä‘á»‘i chiáº¿u',exact=True)).to_be_visible(timeout=180000)
      context=card.locator('details.target-context');context.locator('summary').first.click()
      if enabled:
       expect(context.get_by_text('Tráº¡ng thÃ¡i truy xuáº¥t: PARTIAL',exact=True)).to_be_visible()
       detail=context.locator('details:has(> button)').first;detail.locator('summary').first.click()
       detail.get_by_role('button',name='XÃ¡c minh nguá»“n trong kho',exact=True).click()
       expect(detail.get_by_text('SHA-256',exact=False)).to_be_visible()
       # Only the isolated sample copy changes; reopening must remove stale success.
       original=source.read_bytes()
       try:
        source.write_bytes(original+b'contract-drift')
        detail.get_by_role('button',name='XÃ¡c minh nguá»“n trong kho',exact=True).click()
        expect(detail.get_by_text('CSV hoáº·c DOCX Ä‘Ã£ thay Ä‘á»•i so vá»›i snapshot.',exact=False)).to_be_visible()
        expect(detail.get_by_text('SHA-256',exact=False)).to_have_count(0)
       finally:source.write_bytes(original)
      else:
       expect(context.get_by_text('ChÆ°a truy xuáº¥t Ä‘Æ°á»£c ngá»¯ cáº£nh. BÃ¡o cÃ¡o trÆ°á»›câ€“sau váº«n cÃ³ thá»ƒ xem.',exact=True)).to_be_visible()
      context.screenshot(path=OUT/('enabled.png' if enabled else 'disabled.png'))
      with page.expect_download() as download:
       page.get_by_role('button',name='Táº£i bÃ¡o cÃ¡o cáº¥p S (JSON)',exact=True).click()
      report=json.loads(download.value.path().read_text(encoding='utf-8'))
      target=next(t for t in report['targets'] if t['document_number']=='05/2011/TT-BTP')
      assert any(r['text_diff'] is not None for r in target['report']['results'])
      assert bool(target['retrieval']['retrieval_attempted'])==enabled
      if args.semantic_mode=='mock':
       assert any(row['semantic_diff'] and 'coverage' in row['semantic_diff'] for row in target['report']['results'])
       assert any(w['code'].startswith('LLM_') for w in target['report']['warnings'])
      if enabled:assert target['retrieval']['relevance_status']=='NOT_ASSESSED'
      assert not errors,errors
      outcomes.append(dict(retrieval_enabled=enabled,text_diff=True,browser_errors=errors))
     except Exception:
      page.screenshot(path=OUT/'failure.png',full_page=True)
      raise
     finally:page.close()
  finally:browser.close()
 (OUT/'summary.json').write_text(json.dumps(dict(status='PASSED',kind='EXPLICIT_RETRIEVAL_DOUBLE_NOT_PROVIDER_TEST',cases=outcomes),ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps(outcomes,ensure_ascii=False))

if __name__=='__main__':main()
