import json
from pathlib import Path
import tempfile
import unittest
import automation as a


class QueueTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.oldroot,self.oldruns=a.ROOT,a.RUNS
        a.ROOT=Path(self.tmp.name);a.RUNS=a.ROOT/'auto-runs'
        (a.ROOT/'automation-config.json').write_text(json.dumps({'account':'outtacontext67'}))
        self.job='b'*24;d=a.ROOT/'jobs'/self.job;d.mkdir(parents=True)
        (d/'ClipZura-01.mp4').write_bytes(b'local media fixture')
        (d/'state.json').write_text(json.dumps({'status':'done','clips':[{'name':'ClipZura-01.mp4'}]}))
    def tearDown(self):a.ROOT,a.RUNS=self.oldroot,self.oldruns;self.tmp.cleanup()
    def prepared(self,mode='publish',evidence=True):
        r=a.create({'mode':mode,'count':1});rid=r['id'];a.claim(rid);a.attach_job(rid,self.job)
        tags=['#BugsBunny','#LooneyTunes']
        row=dict(file='ClipZura-01.mp4',description='Bugs has a plan.',hashtags=tags,
                 hashtag_evidence=[dict(tag=t,observed='TikTok suggestion',url='https://www.tiktok.com/tiktokstudio/upload') for t in tags] if evidence else [])
        a.set_plan(rid,[row]);return rid
    def test_start_is_one_request_and_not_a_post(self):
        r=a.create({'mode':'publish','count':3});self.assertEqual(r['status'],'queued');self.assertFalse(r['receipts'])
        with self.assertRaises(ValueError):a.create({})
    def test_missing_or_malformed_hashtags_cannot_post(self):
        rid=self.prepared(evidence=False)
        a.attempt(rid,'ClipZura-01.mp4')
        with self.assertRaises(ValueError):a.ready_to_post(rid,'ClipZura-01.mp4')
        row=dict(file='ClipZura-01.mp4',description='Bugs.',hashtags=['#bugs bunny','#LooneyTunes'])
        with self.assertRaises(ValueError):a.set_plan(rid,[row])
    def test_no_completion_without_real_receipt(self):
        rid=self.prepared();a.attempt(rid,'ClipZura-01.mp4');a.ready_to_post(rid,'ClipZura-01.mp4')
        with self.assertRaises(ValueError):a.finish(rid)
        caption=a.read(rid)['plan'][0]['caption']
        with self.assertRaises(ValueError):a.receipt(rid,'ClipZura-01.mp4',caption,url='https://www.tiktok.com/@wrong/video/123')
        with self.assertRaises(ValueError):a.receipt(rid,'ClipZura-01.mp4','Bugs has a plan.',url='https://www.tiktok.com/@outtacontext67/video/123')
        a.receipt(rid,'ClipZura-01.mp4',caption,url='https://www.tiktok.com/@outtacontext67/video/123')
        with self.assertRaises(ValueError):a.finish(rid)
        with self.assertRaises(ValueError):a.confirm_public(rid,'ClipZura-01.mp4','Only me')
        a.confirm_public(rid,'ClipZura-01.mp4','Everyone')
        self.assertEqual(a.finish(rid)['status'],'done')
    def test_uncertain_attempt_cannot_be_repeated(self):
        rid=self.prepared();a.attempt(rid,'ClipZura-01.mp4')
        with self.assertRaises(ValueError):a.attempt(rid,'ClipZura-01.mp4')
        with self.assertRaises(ValueError):a.set_plan(rid,[])
    def test_stop_prevents_further_uploads(self):
        rid=self.prepared();a.stop(rid)
        with self.assertRaises(ValueError):a.attempt(rid,'ClipZura-01.mp4')
    def test_test_mode_never_uploads(self):
        rid=self.prepared(mode='test',evidence=False)
        with self.assertRaises(ValueError):a.attempt(rid,'ClipZura-01.mp4')
        self.assertEqual(a.finish(rid)['message'],'Test complete — no uploads or posts.')
    def test_drafts_need_verified_saved_entry(self):
        rid=self.prepared(mode='drafts');a.attempt(rid,'ClipZura-01.mp4');a.ready_to_post(rid,'ClipZura-01.mp4');caption=a.read(rid)['plan'][0]['caption']
        with self.assertRaises(ValueError):a.receipt(rid,'ClipZura-01.mp4',caption)
        a.receipt(rid,'ClipZura-01.mp4',caption,draft_title='Bugs has a plan.')
        self.assertEqual(a.finish(rid)['status'],'done')


if __name__=='__main__':unittest.main()
