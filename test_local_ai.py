import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from io import BytesIO
import local_ai


class FreeAIWorkflowTests(unittest.TestCase):
    def test_empty_success_response_for_free_and_interrupt(self):
        with patch.object(local_ai.urllib.request,'urlopen',return_value=BytesIO(b'')):
            self.assertEqual(local_ai.request('/free',{'unload_models':True}),{})

    def test_graph_stays_local_and_contains_no_paid_api_nodes(self):
        graph=local_ai.video_graph('An original game avatar waves.',frames=33)
        self.assertEqual(local_ai.BASE,'http://127.0.0.1:8188')
        self.assertEqual(graph['encoder']['inputs']['clip_name'],'umt5-xxl-encoder-Q3_K_M.gguf')
        self.assertEqual(graph['latent']['inputs']['length'],33)
        self.assertEqual({n['class_type'] for n in graph.values()},
                         {'UNETLoader','ModelSamplingSD3','CLIPLoaderGGUF','VAELoader','CLIPTextEncode','EmptyHunyuanLatentVideo','KSampler','VAEDecode','SaveWEBM'})

    def test_invalid_video_lengths_do_not_start_a_model(self):
        for frames in (0,32,82,1000):
            with self.assertRaises(ValueError):local_ai.video_graph('test',frames=frames)

    def test_saved_request_is_reused_after_a_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp);receipt={'prompt_id':'existing-request'}
            (folder/'comfy-request.json').write_text(json.dumps(receipt))
            with patch.object(local_ai,'start',side_effect=AssertionError('Must not restart submission')):
                self.assertEqual(local_ai.submit(folder,'test'),receipt)

    def test_lost_request_does_not_wait_forever_or_generate_again(self):
        with patch.object(local_ai,'request',side_effect=[{}, {'queue_running':[],'queue_pending':[]}, {}]) as request:
            self.assertEqual(local_ai.outcome('lost')['status'],'error')
            self.assertFalse(any(c.args[0]=='/prompt' for c in request.call_args_list))

    def test_queued_request_is_still_working_before_history_exists(self):
        with patch.object(local_ai,'request',side_effect=[{}, {'queue_running':[[0,'mine']]}]):
            self.assertEqual(local_ai.outcome('mine')['status'],'working')


if __name__=='__main__':unittest.main()
