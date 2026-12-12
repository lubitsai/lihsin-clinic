"""外語（英／日）回覆：院長 2026-12-12 核可 internal/三系統外語介面_三語對照稿_20261212.md §1。"""
import json
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import MagicMock

import main
from core import Catalog, decide, detect_lang

ROOT = Path(__file__).parent
CAT = Catalog(json.loads((ROOT / 'faq.json').read_text(encoding='utf-8')))
LEGACY = json.loads((ROOT / 'legacy_messages.json').read_text(encoding='utf-8'))
TODAY = date(2026, 12, 14)
INTL = json.loads((ROOT / 'replies_intl.json').read_text(encoding='utf-8'))


def route(text, pending=False):
    return decide(text, pending, CAT, LEGACY, set(), TODAY)


class DetectTests(unittest.TestCase):
    def test_languages(self):
        for t, want in [('What are your opening hours?', 'en'), ('Thanks!', 'en'), ('Hi', 'en'),
                        ('診療時間を教えてください', 'ja'), ('ありがとう', 'ja'), ('スタッフ', 'ja'),
                        ('請問電話', 'zh'), ('Tdap', 'zh'), ('OK', 'zh'), ('流感疫苗 Tdap', 'zh'),
                        ('帶狀疱疹疫苗・Shingrix', 'zh')]:
            self.assertEqual(detect_lang(t), want, t)

    def test_replies_embedded_in_faq_json(self):
        self.assertEqual(set(CAT.replies_intl), {'en', 'ja'})
        for lang in ('en', 'ja'):
            self.assertEqual(CAT.replies_intl[lang], {k: v for k, v in INTL[lang].items()})


class UrgentTests(unittest.TestCase):
    def test_english_and_japanese_emergencies(self):
        for t, lang in [("My baby can't breathe!", 'en'), ('she is not breathing', 'en'),
                        ('his lips are turning blue', 'en'),
                        ('My 2 months old has a fever', 'en'), ('息ができない', 'ja'), ('けいれんしています', 'ja'),
                        ('生後2ヶ月で熱があります', 'ja')]:
            action, text = route(t)
            self.assertEqual(action, 'urgent', t)
            self.assertEqual(text, INTL[lang]['urgent'], t)

    def test_self_harm_adds_tail(self):
        action, text = route('I want to die')
        self.assertEqual(action, 'urgent')
        self.assertTrue(text.endswith(INTL['en']['selfharm_tail']))
        action, text = route('死にたい')
        self.assertTrue(text.endswith(INTL['ja']['selfharm_tail']))

    def test_no_false_alarm(self):
        for t in ('Do you have a fitting room?', 'Is the clinic open on Sunday morning?'):
            self.assertNotEqual(route(t)[0], 'urgent', t)

    def test_urgent_even_while_pending(self):
        self.assertEqual(route('He is not breathing', pending=True)[0], 'urgent')


class RoutingTests(unittest.TestCase):
    def test_info_card(self):
        for t, lang in [('What are your opening hours?', 'en'), ('Where is the clinic?', 'en'),
                        ('診療時間を教えてください', 'ja')]:
            action, card = route(t)
            self.assertEqual(action, 'answer', t)
            self.assertEqual(card['type'], 'flex', t)
            uris = [b['action']['uri'] for b in card['contents']['footer']['contents']]
            self.assertIn('tel:+88662516086', uris)
            self.assertTrue(uris[-1].endswith(INTL[lang]['card_page']), t)

    def test_fee_never_quotes_numbers(self):
        action, ans = route('How much does it cost?')
        self.assertEqual((action, ans['text']), ('answer', INTL['en']['fee']))

    def test_handoff_words_and_phrases(self):
        for t, lang in [('staff', 'en'), ('Can I talk to a person?', 'en'), ('スタッフ', 'ja'),
                        ('担当者と話したいです', 'ja')]:
            self.assertEqual(route(t), ('handoff', lang), t)
        self.assertEqual(route('end staff', pending=True), ('resume', 'en'))
        self.assertEqual(route('スタッフ終了')[1]['text'], INTL['ja']['not_pending'])

    def test_suggestions_stay_in_language(self):
        action, payload = route('Do you speak English?')
        self.assertEqual(action, 'suggest')
        self.assertEqual(payload['lang'], 'en')
        self.assertTrue(payload['items'])
        for it in payload['items']:
            self.assertEqual(detect_lang(it['title']), 'en', it['title'])
        action, payload = route('予約したいです')
        for it in payload['items'] if action == 'suggest' else []:
            self.assertEqual(detect_lang(it['title']), 'ja', it['title'])

    def test_unknown(self):
        self.assertEqual(route('asdf qwer zxcv'), ('unknown', 'en'))

    def test_greetings(self):
        self.assertEqual(route('Thanks!')[1]['text'], INTL['en']['thanks'])
        self.assertEqual(route('ありがとう')[1]['text'], INTL['ja']['thanks'])


class MessageTests(unittest.TestCase):
    def test_handoff_message_language(self):
        self.assertIn('ABCD', main.handoff_message('ABCD', 'en')['text'])
        self.assertEqual(main.handoff_message('ABCD', 'en')['text'], INTL['en']['handoff'].format(case='ABCD'))
        self.assertIn('案件編號', main.handoff_message('ABCD')['text'])

    def test_staff_button_language(self):
        msg = main.with_staff_button(main.message('x'), (), 'ja')
        self.assertEqual(msg['quickReply']['items'][-1]['action']['text'], INTL['ja']['staff_word'])
        msg = main.with_staff_button(main.message('x'))
        self.assertEqual(msg['quickReply']['items'][-1], main.STAFF_BUTTON)

    def test_suggestion_labels_fit_line_limits(self):
        _, payload = route('Do you speak English?')
        items = main.suggestion_message(payload['items'], 'en')['quickReply']['items']
        for it in items:
            self.assertLessEqual(len(it['action']['label']), 20)


class PlanEventTests(unittest.TestCase):
    """plan_event 是 firestore.transactional：用 to_wrap 以假交易跑一次。"""
    def run_event(self, text, state=None):
        tx = MagicMock()
        event_ref, session_ref = MagicMock(), MagicMock()
        event_ref.get.return_value.exists = False
        session_ref.get.return_value.to_dict.return_value = state or {}
        fn = main.plan_event.to_wrap
        msgs = fn(tx, event_ref, session_ref, 'U1', text, {'webhookEventId': 'E1'})
        return msgs, tx

    def test_welcome_once(self):
        msgs, tx = self.run_event('What are your opening hours?')
        self.assertEqual(msgs[0]['text'], INTL['en']['welcome'])
        self.assertEqual(msgs[1]['type'], 'flex')
        msgs, _ = self.run_event('What are your opening hours?', {'intl_welcome': True, 'lang': 'en'})
        self.assertEqual(msgs[0]['type'], 'flex')

    def test_no_welcome_on_emergency(self):
        msgs, _ = self.run_event("My baby can't breathe")
        self.assertEqual([m['text'] for m in msgs], [INTL['en']['urgent']])

    def test_chinese_unchanged(self):
        msgs, _ = self.run_event('請問診所電話？')
        self.assertNotIn(INTL['en']['welcome'], [m.get('text') for m in msgs])


if __name__ == '__main__':
    unittest.main()
