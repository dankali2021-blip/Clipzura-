import unittest
import json
import tempfile
from pathlib import Path
from unittest.mock import patch
import studio_jobs
from studio_jobs import validate, TEMPLATES, clean_text


class StudioTests(unittest.TestCase):
    def test_stop_does_not_interrupt_other_users_comfy_jobs(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(studio_jobs,'JOBS',Path(tmp)):
            jid='c'*24
            studio_jobs.write_state(jid,status='working',kind='story')
            for i,identity in enumerate(('mine','mine-pending')):
                p=Path(tmp)/jid/f'ai-scene-{i}';p.mkdir()
                (p/'comfy-request.json').write_text(json.dumps({'prompt_id':identity}))
            queue={'queue_running':[[0,'mine'],[1,'other']],'queue_pending':[[2,'mine-pending'],[3,'other-pending']]}
            with patch('local_ai.request',return_value=queue) as request:
                self.assertEqual(studio_jobs.stop(jid)['status'],'stopped')
                self.assertEqual(request.call_args_list[1].args,('/interrupt',{'prompt_id':'mine'}))
                self.assertEqual(request.call_args_list[2].args,('/queue',{'delete':['mine-pending']}))
            self.assertEqual(studio_jobs.write_state(jid,status='done')['status'],'stopped')

    def test_shop_requires_real_media_and_product_details(self):
        form=dict(kind='shop',product='Canvas tote',features='Cotton canvas',voice='Samantha')
        with self.assertRaises(ValueError): validate(form)
        self.assertEqual(validate(form,True),'shop')
        with self.assertRaises(ValueError):validate(dict(form,features=''),True)

    def test_unsafe_product_links_and_unknown_voices_are_rejected(self):
        form=dict(kind='shop',product='Tote',features='Two straps')
        for link in ('javascript:alert(1)','http://example.com','https:'):
            with self.assertRaises(ValueError):validate(dict(form,product_url=link),True)
        with self.assertRaises(ValueError):validate(dict(kind='story',voice='not a local voice'))

    def test_templates_have_four_short_narration_beats(self):
        for key,template in TEMPLATES.items():
            self.assertEqual(len(template['beats']),4)
            self.assertLess(sum(len(b.split()) for b in template['beats']),190)
            self.assertEqual(validate(dict(kind='story',template=key,story_engine='comfy')),'story')

    def test_unsupported_avatar_scenes_do_not_export_unrelated_actions(self):
        for template in ('name_coins','promise_shadow'):
            with self.assertRaises(ValueError):validate(dict(kind='story',template=template,story_engine='basic'))
        with self.assertRaises(ValueError):validate(dict(kind='story',template='truth_hair',avatar_style='unknown'))

    def test_long_scripts_are_rejected_and_overlay_control_codes_are_removed(self):
        with self.assertRaises(ValueError):validate(dict(kind='story',script='word '*191))
        self.assertNotIn('\\',clean_text('{\\pos(0,0)}name\n'))
        self.assertNotIn('{',clean_text('{\\pos(0,0)}name\n'))


if __name__=='__main__':unittest.main()
