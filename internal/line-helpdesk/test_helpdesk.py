import base64
import hashlib
import hmac
import json
import os
import unittest
from datetime import date, timedelta
from unittest.mock import patch, MagicMock
from flask import Flask, request
import main
from core import decide

class RoutingTests(unittest.TestCase):
    def route(self,t,pending=False):
        return decide(t,pending,main.CATALOG,main.LEGACY,{'流感疫苗資訊'},date(2026,10,3))
    def test_faq_and_unknown(self):
        self.assertEqual(self.route('請問診所電話？')[0],'answer')
        self.assertIn(self.route('小孩藥可以加倍嗎')[0],('suggest','unknown'))
        self.assertEqual(self.route('專人服務')[0],'handoff')
    def test_pending_silences_menus_but_not_emergencies(self):
        for q in ['診所電話','醫師介紹','專人服務','流感疫苗資訊']:
            self.assertEqual(self.route(q,True)[0],'silent')
        self.assertEqual(self.route('孩子呼吸困難',True)[0],'urgent')
    def test_passthrough_and_legacy(self):
        self.assertEqual(self.route('流感疫苗資訊')[0],'passthrough')
        self.assertEqual(self.route('醫師介紹')[1],main.LEGACY['醫師介紹'])
    def test_unauthorized_cannot_close_case(self):
        with patch.dict(os.environ,{'ADMIN_USER_IDS':'owner'}):
            self.assertIn('僅供',main.admin_command('stranger','/客服 結案 ABCD'))
    def test_pilot_gate(self):
        with patch.dict(os.environ,{'BOT_MODE':'pilot','ADMIN_USER_IDS':'owner','PILOT_USER_IDS':'tester'}):
            self.assertTrue(main.enabled_for('tester'))
            self.assertFalse(main.enabled_for('patient'))
    def test_latest_notice_button_answered_for_everyone(self):
        # pilot／off：一般民眾點「最新門診異動」也要有公告（後台該組關鍵字回應已關），且不碰 Firestore
        ev = {'type':'message','source':{'type':'user','userId':'Upatient'},'message':{'type':'text','text':'最新門診異動'},'replyToken':'t'}
        for mode in ('pilot', 'off'):
            with patch('main.database') as db, patch('main.reply') as rep, patch.dict(os.environ,{'BOT_MODE':mode,'ADMIN_USER_IDS':'owner'}):
                main.process_event(ev)
                db.assert_not_called()
                text = rep.call_args.args[1][0]['text']
                # 公告標題由官網決定（例：「看診醫師異動」），不寫死字樣：比對程式對同一句應回的公告內容
                expected = main.CATALOG.notice_answer('最新門診異動', main.now().astimezone(main.TAIPEI).date())['text']
                self.assertEqual(text, expected, mode)
                self.assertTrue(text.startswith('目前沒有門診異動') or any(n['title'] in text for n in main.CATALOG._schedule_notices(main.now().astimezone(main.TAIPEI).date())), mode)
        # 若仍設為後台回答（passthrough），程式不重複回
        with patch('main.database'), patch('main.reply') as rep, patch.dict(os.environ,{'BOT_MODE':'pilot','OA_PASSTHROUGH_KEYWORDS':'["最新門診異動"]'}):
            main.process_event(ev)
            rep.assert_not_called()
        # 其他文字在 pilot 對一般民眾維持不回（原行為）
        with patch('main.database'), patch('main.reply') as rep, patch.dict(os.environ,{'BOT_MODE':'pilot'}):
            main.process_event(dict(ev, message={'type':'text','text':'診所電話'}))
            rep.assert_not_called()
    def test_bad_passthrough_env_falls_back(self):
        for raw in ('流感疫苗資訊', '{"a":1}', '[1,2]'):
            with patch.dict(os.environ,{'OA_PASSTHROUGH_KEYWORDS':raw}):
                self.assertEqual(main.passthrough_keywords(), set(main.DEFAULT_PASSTHROUGH))
        with patch.dict(os.environ,{'OA_PASSTHROUGH_KEYWORDS':'["流感疫苗資訊"]'}):
            self.assertEqual(main.passthrough_keywords(), {'流感疫苗資訊'})
    def test_suggestion_buttons_fit_line_limits(self):
        hits=self.route('有流感疫苗嗎')[1]
        msg=main.suggestion_message(hits)
        items=msg['quickReply']['items']
        self.assertEqual(items[-1],main.STAFF_BUTTON)
        for it in items:
            self.assertLessEqual(len(it['action']['label']),20)
            self.assertLessEqual(len(it['action']['text']),300)
        self.assertEqual(items[0]['action']['text'],hits[0]['title'])
    def test_pending_window(self):
        fresh={'status':'pending','pending_since':main.now()-timedelta(hours=1)}
        old={'status':'pending','pending_since':main.now()-timedelta(hours=25)}
        self.assertTrue(main.pending_active(fresh))
        self.assertFalse(main.pending_active(old))
        with patch.dict(os.environ,{'PENDING_HOURS':'0'}):
            self.assertTrue(main.pending_active(old))
        self.assertFalse(main.pending_active({'status':'bot'}))

class HTTPTests(unittest.TestCase):
    def setUp(self):
        self.app=Flask(__name__)
    def invoke(self,body,sig=True):
        raw=json.dumps(body).encode()
        signature=base64.b64encode(hmac.new(b'testsecret',raw,hashlib.sha256).digest()).decode() if sig else 'bad'
        with patch.dict(os.environ,{'LINE_CHANNEL_SECRET':'testsecret','LINE_CHANNEL_ACCESS_TOKEN':'testtoken'}):
            with self.app.test_request_context('/',method='POST',data=raw,headers={'X-Line-Signature':signature}):
                return main.linebot(request)
    def test_empty_verification(self):
        self.assertEqual(self.invoke({'events':[]})[1],200)
    def test_signature_before_processing(self):
        with patch('main.process_event') as process:
            self.assertEqual(self.invoke({'events':[{}]},False)[1],400)
            process.assert_not_called()
    def test_all_events_processed_despite_one_failure(self):
        with patch('main.process_event',side_effect=[ValueError(),None]) as process:
            self.assertEqual(self.invoke({'events':[{'id':1},{'id':2}]})[1],503)
            self.assertEqual(process.call_count,2)
    def test_nonmessage_and_group_ignored(self):
        with patch('main.database') as db:
            main.process_event({'type':'follow','source':{'type':'user','userId':'Utest'}})
            main.process_event({'type':'message','source':{'type':'group','userId':'Utest'}})
            db.assert_not_called()

class TransactionTests(unittest.TestCase):
    def test_handoff_persisted_before_reply(self):
        tx=MagicMock(); er=MagicMock(); sr=MagicMock()
        er.get.return_value.exists=False
        sr.get.return_value.to_dict.return_value={}
        result=main.plan_event.to_wrap(tx,er,sr,'Utest','專人服務',{'webhookEventId':'evt1'})
        self.assertIn('已登記',result[0]['text'])
        session=tx.set.call_args_list[0].args[1]
        self.assertEqual(session['status'],'pending')
        self.assertEqual(len(session['case_id']),16)
    def test_duplicate_done_event_silent(self):
        tx=MagicMock(); er=MagicMock(); sr=MagicMock()
        er.get.return_value.exists=True
        er.get.return_value.to_dict.return_value={'done':True,'messages':[]}
        self.assertEqual(main.plan_event.to_wrap(tx,er,sr,'Utest','q',{'webhookEventId':'evt1'}),[])
        tx.set.assert_not_called()
    def test_failed_delivery_retains_response_for_retry(self):
        tx=MagicMock(); er=MagicMock(); sr=MagicMock()
        er.get.return_value.exists=True
        er.get.return_value.to_dict.return_value={'done':False,'messages':[main.message('已登記')]}
        self.assertEqual(main.plan_event.to_wrap(tx,er,sr,'Utest','q',{'webhookEventId':'evt1'}),[main.message('已登記')])
    def test_pending_question_silent_and_recorded(self):
        tx=MagicMock(); er=MagicMock(); sr=MagicMock()
        er.get.return_value.exists=False
        sr.get.return_value.to_dict.return_value={'status':'pending','case_id':'ABC','pending_since':main.now()}
        self.assertEqual(main.plan_event.to_wrap(tx,er,sr,'Utest','診所電話',{'webhookEventId':'evt2'}),[])
        self.assertEqual(tx.update.call_args.args[1]['latest_question'],'診所電話')
    def plan(self,text,state):
        tx=MagicMock(); er=MagicMock(); sr=MagicMock()
        er.get.return_value.exists=False
        sr.get.return_value.to_dict.return_value=state
        return tx,main.plan_event.to_wrap(tx,er,sr,'Utest',text,{'webhookEventId':'evt9'})
    def test_unanswerable_question_opens_case_automatically(self):
        tx,result=self.plan('這題沒有設定987654321',{})
        self.assertIn('已登記待處理',result[0]['text'])
        session=tx.set.call_args_list[0].args[1]
        self.assertEqual((session['status'],session['question']),('pending','這題沒有設定987654321'))
    def test_related_questions_still_offered_before_handoff(self):
        tx,result=self.plan('有流感疫苗嗎',{})
        self.assertTrue(result[0]['text'].startswith(main.REPLIES['suggest_head']))
        self.assertFalse([c for c in tx.set.call_args_list if c.args[1].get('status')=='pending'])
    def test_auto_handoff_can_be_turned_off(self):
        with patch.dict(os.environ,{'AUTO_HANDOFF':'off'}):
            tx,result=self.plan('這題沒有設定987654321',{})
        self.assertEqual(result[0]['text'],main.REPLIES['unknown'])
        self.assertEqual(result[0]['quickReply']['items'],[main.STAFF_BUTTON])
        self.assertFalse([c for c in tx.set.call_args_list if c.args[1].get('status')=='pending'])
    def test_unanswerable_while_waiting_stays_silent(self):
        tx,result=self.plan('這題沒有設定987654321',{'status':'pending','case_id':'ABC','pending_since':main.now()})
        self.assertEqual(result,[])
    def test_urgent_while_pending_replies_and_records(self):
        tx,result=self.plan('孩子嘴唇發紫',{'status':'pending','case_id':'ABC','pending_since':main.now()})
        self.assertIn('119',result[0]['text'])
        self.assertEqual(tx.update.call_args.args[1]['latest_question'],'孩子嘴唇發紫')
    def test_user_can_end_case(self):
        tx,result=self.plan('結束專人服務',{'status':'pending','case_id':'ABC','pending_since':main.now()})
        self.assertEqual(result[0]['text'],main.REPLIES['resumed'])
        self.assertEqual(tx.update.call_args.args[1]['status'],'bot')
        self.assertEqual(tx.update.call_args.args[1]['closed_by'],'user')
    def test_expired_case_answers_and_rehandoff_keeps_case_id(self):
        old={'status':'pending','case_id':'ABC','pending_since':main.now()-timedelta(hours=30)}
        _,result=self.plan('診所電話',dict(old))
        self.assertIn('06-2516086',result[0]['text'])
        tx,result=self.plan('專人服務',dict(old))
        self.assertIn('ABC',result[0]['text'])
        tx.set.assert_called_once()   # only the event record; session is updated, not replaced
        self.assertIn('pending_since',tx.update.call_args.args[1])
    def test_sticker_ignored_image_handed_over(self):
        with patch('main.database') as db, patch('main.reply') as rep, patch.dict(os.environ,{'BOT_MODE':'live'}):
            main.process_event({'type':'message','source':{'type':'user','userId':'Utest'},'message':{'type':'sticker'},'replyToken':'t'})
            db.assert_not_called(); rep.assert_not_called()
        tx,result=self.plan(main.NONTEXT,{})
        self.assertIn('已登記待處理',result[0]['text'])   # staff can see the image in the chat
        with patch.dict(os.environ,{'AUTO_HANDOFF':'off'}):
            tx,result=self.plan(main.NONTEXT,{})
        self.assertEqual(result[0]['text'],main.REPLIES['nontext'])

    def test_close_clears_question_and_reenables_bot(self):
        tx=MagicMock(); sr=MagicMock()
        sr.get.return_value.to_dict.return_value={'status':'pending','case_id':'ABC'}
        self.assertTrue(main.close_case.to_wrap(tx,sr,'ABC','owner'))
        self.assertEqual(tx.update.call_args.args[1]['status'],'bot')
        self.assertEqual(tx.update.call_args.args[1]['question'],main.firestore.DELETE_FIELD)
    def test_stale_close_does_not_close_new_case(self):
        tx=MagicMock(); sr=MagicMock()
        sr.get.return_value.to_dict.return_value={'status':'pending','case_id':'NEW'}
        self.assertFalse(main.close_case.to_wrap(tx,sr,'OLD','owner'))
        tx.update.assert_not_called()

class UsageStatsTests(unittest.TestCase):
    """院長 2026-11-30：只記每日各分類次數，不記問句、不記使用者 ID"""
    DAY = main.datetime(2026, 12, 5, 10, tzinfo=main.TAIPEI)
    def plan(self, text, state=None, exists=False, prior=None):
        tx=MagicMock(); er=MagicMock(); sr=MagicMock(); st=MagicMock()
        er.get.return_value.exists=exists
        er.get.return_value.to_dict.return_value=prior or {}
        sr.get.return_value.to_dict.return_value=state or {}
        main.plan_event.to_wrap(tx,er,sr,'Utest',text,{'webhookEventId':'evt'},(st,self.DAY))
        return [c.args[1] for c in tx.set.call_args_list if c.args[0] is st]
    def test_categories(self):
        for text, key in [('請問診所電話？','05_answered'), ('有流感疫苗嗎','05_suggest'), ('這題沒有設定987654321','05_unknown'),
                          (main.NONTEXT,'05_nontext'), ('專人服務','05_handoff'), ('孩子嘴唇發紫','05_urgent'), ('高燒不退','05_soon')]:
            writes = self.plan(text)
            self.assertEqual(len(writes), 1, text)
            self.assertEqual(list(writes[0]), [key], text)
    def test_no_text_or_user_id_stored(self):
        for w in self.plan('這題沒有設定987654321'):
            self.assertNotIn('987654321', repr(w)); self.assertNotIn('Utest', repr(w))
    def test_unknown_counted_as_gap_even_when_handed_over(self):
        self.assertEqual(list(self.plan('這題沒有設定987654321')[0]), ['05_unknown'])
    def test_silent_and_redelivery_not_counted(self):
        self.assertEqual(self.plan('診所電話', {'status':'pending','case_id':'ABC','pending_since':main.now()}), [])
        self.assertEqual(self.plan('診所電話', exists=True, prior={'done':True,'messages':[]}), [])
        self.assertEqual(self.plan('好的'), [])
    def test_report(self):
        doc = {'01_answered':6, '02_answered':2, '01_unknown':1, '03_suggest':1}
        with patch('main.collection') as col, patch.dict(os.environ,{'ADMIN_USER_IDS':'owner'}):
            col.return_value.document.return_value.get.return_value.to_dict.return_value = doc
            text = main.admin_command('owner','/客服 統計 2026-12')
            col.return_value.document.assert_called_with('2026-12')
        self.assertIn('總計 10 則', text)
        self.assertIn('直接回答 8（80.0%）', text)
        self.assertIn('查無答案 1（10.0%）', text)
        with patch('main.collection') as col, patch.dict(os.environ,{'ADMIN_USER_IDS':'owner'}):
            col.return_value.document.return_value.get.return_value.to_dict.return_value = None
            self.assertIn('尚無統計資料', main.admin_command('owner','/客服 統計 2026-11'))
            self.assertIn('用法', main.admin_command('owner','/客服 統計 2026-13'))
        with patch.dict(os.environ,{'ADMIN_USER_IDS':'owner'}):
            self.assertIn('僅供', main.admin_command('stranger','/客服 統計'))

class SegmentTests(unittest.TestCase):
    """提醒訂閱（院長 2026-12-10）：家長自選 6 個標籤；postback 帶目標狀態，重送結果相同；封鎖即刪除。"""
    def ev(self, kind, uid='Upatient', **kw):
        return dict({'type':kind,'source':{'type':'user','userId':uid},'replyToken':'t','webhookEventId':'e1'}, **kw)
    def test_six_tags_and_aliases(self):
        self.assertEqual([k for k,_,_ in main.SEGMENTS], ['age_0_1','age_1_6','age_school','vaccine','allergy','weight'])
        for alias in ('疫苗','過敏','減重','0-1歲','1-6歲','學齡','vaccine','疫苗與流感提醒'):
            self.assertIn(alias, main.SEGMENT_ALIAS)
    def test_card_reflects_state_and_fits_limits(self):
        card = main.segment_card(['vaccine'])
        flat = json.dumps(card, ensure_ascii=False)
        self.assertIn('目前訂閱：疫苗與流感提醒', flat)
        self.assertIn('seg:off:vaccine', flat); self.assertIn('seg:on:allergy', flat); self.assertIn('seg:clear', flat)
        self.assertNotIn('seg:clear', json.dumps(main.segment_card([]), ensure_ascii=False))
        def buttons(node):
            if isinstance(node, dict):
                if node.get('type') == 'button': yield node
                for v in node.values(): yield from buttons(v)
            elif isinstance(node, list):
                for v in node: yield from buttons(v)
        bs = list(buttons(card))
        self.assertEqual(len(bs), 7)
        for b in bs:
            self.assertLessEqual(len(b['action']['label']), 40); self.assertLessEqual(len(b['action']['data']), 300)
        self.assertLessEqual(len(card['altText']), 400)
    def test_gate(self):
        with patch.dict(os.environ,{'BOT_MODE':'pilot','PILOT_USER_IDS':'Utester'}):
            os.environ.pop('SUBSCRIBE_MODE', None)
            self.assertTrue(main.subscribe_enabled('Utester')); self.assertFalse(main.subscribe_enabled('Upatient'))
            with patch.dict(os.environ,{'SUBSCRIBE_MODE':'all'}):
                self.assertTrue(main.subscribe_enabled('Upatient'))
        with patch.dict(os.environ,{'BOT_MODE':'live','SUBSCRIBE_MODE':'off'}):
            self.assertFalse(main.subscribe_enabled('Upatient'))
    def test_keyword_shows_card_even_in_pilot_when_all(self):
        with patch('main.subscription_ref') as ref, patch('main.reply') as rep, patch.dict(os.environ,{'BOT_MODE':'pilot','SUBSCRIBE_MODE':'all'}):
            ref.return_value.get.return_value.to_dict.return_value = {'tags':['allergy','retired_tag']}
            main.process_event(self.ev('message', message={'type':'text','text':'提醒訂閱'}))
            msg = rep.call_args.args[1][0]
            self.assertEqual(msg['type'], 'flex'); self.assertIn('目前訂閱：過敏氣喘', msg['altText'])
            self.assertNotIn('retired_tag', json.dumps(msg))
        with patch('main.subscription_ref') as ref, patch('main.reply') as rep, patch.dict(os.environ,{'BOT_MODE':'pilot','SUBSCRIBE_MODE':'bot'}):
            main.process_event(self.ev('message', message={'type':'text','text':'提醒訂閱'}))
            ref.assert_not_called(); rep.assert_not_called()
    def test_postback_sets_target_state(self):
        with patch('main.subscription_ref') as ref, patch('main.reply') as rep, patch.dict(os.environ,{'SUBSCRIBE_MODE':'all'}):
            ref.return_value.get.return_value.to_dict.return_value = {'tags':['vaccine']}
            main.process_event(self.ev('postback', postback={'data':'seg:on:vaccine'}))
            written = ref.return_value.set.call_args
            self.assertEqual(written.kwargs, {'merge':True})
            self.assertEqual(set(written.args[0]), {'tags','updated_at'})
            self.assertIn('Upatient', ref.call_args.args)
            self.assertIn('目前訂閱：疫苗與流感提醒', rep.call_args.args[1][0]['altText'])
            ref.reset_mock()
            main.process_event(self.ev('postback', postback={'data':'seg:clear'}))
            ref.return_value.delete.assert_called_once()
            ref.reset_mock()
            for bad in ('seg:on:diagnosis_asthma', 'seg:on', 'seg:maybe:vaccine'):
                main.process_event(self.ev('postback', postback={'data':bad}))
            ref.return_value.set.assert_not_called(); ref.return_value.delete.assert_not_called()
            ref.reset_mock()
            main.process_event(self.ev('postback', postback={'data':'other:thing'}))
            ref.assert_not_called()
    def test_unfollow_deletes(self):
        with patch('main.subscription_ref') as ref, patch('main.reply') as rep:
            main.process_event(self.ev('unfollow'))
            ref.assert_called_once_with('Upatient'); ref.return_value.delete.assert_called_once(); rep.assert_not_called()
    def test_admin_counts_and_audience(self):
        rows = [MagicMock(id='U1'), MagicMock(id='U2'), MagicMock(id='U3')]
        rows[0].to_dict.return_value = {'tags':['vaccine','age_0_1']}
        rows[1].to_dict.return_value = {'tags':['vaccine']}
        rows[2].to_dict.return_value = {'tags':[]}
        with patch('main.collection') as col, patch.dict(os.environ,{'ADMIN_USER_IDS':'owner'}):
            col.return_value.stream.return_value = rows
            text = main.admin_command('owner','/客服 分眾')
            self.assertIn('共 2 人', text); self.assertIn('疫苗｜疫苗與流感提醒：2 人', text); self.assertIn('0-1歲｜孩子 0～1 歲：1 人', text)
            self.assertNotIn('U1', text)
            self.assertIn('僅供', main.admin_command('stranger','/客服 分眾'))
            col.return_value.where.return_value.stream.return_value = rows[:2]
            with patch('main.line_api_json', return_value={'audienceGroupId':123}) as api:
                text = main.admin_command('owner','/客服 分眾 受眾 疫苗')
                path, payload = api.call_args.args
                self.assertEqual(path, 'audienceGroup/upload')
                self.assertEqual(payload['audiences'], [{'id':'U1'},{'id':'U2'}])
                self.assertTrue(payload['description'].startswith('小幫手訂閱_疫苗與流感提醒_'))
                self.assertLessEqual(len(payload['description']), 120)
            self.assertIn('共 2 人', text)
            col.return_value.where.return_value.stream.return_value = []
            self.assertIn('沒有人訂閱', main.admin_command('owner','/客服 分眾 受眾 過敏'))
            self.assertIn('用法', main.admin_command('owner','/客服 分眾 受眾 氣喘病人'))
    def test_audience_chunks_over_limit(self):
        with patch('main.collection') as col, patch('main.line_api_json', return_value={'audienceGroupId':9}) as api, patch.object(main,'AUDIENCE_CHUNK',2):
            col.return_value.where.return_value.stream.return_value = [MagicMock(id=f'U{i}') for i in range(5)]
            self.assertEqual(main.build_audience('vaccine')[1], 5)
            self.assertEqual(api.call_count, 3)
            self.assertEqual(api.call_args_list[1].kwargs, {'method':'PUT'})
            self.assertEqual(api.call_args_list[2].args[1], {'audienceGroupId':9,'audiences':[{'id':'U4'}]})

if __name__ == '__main__':
    unittest.main()
