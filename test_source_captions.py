import unittest
from source_captions import parse_json3
class CaptionTests(unittest.TestCase):
 def test_spoken_opening_is_preserved_with_relative_word_times(self):
  data={'events':[{'tStartMs':377200,'dDurationMs':2000,'segs':[{'utf8':'Hurry,','tOffsetMs':0},{'utf8':' hurry.','tOffsetMs':600}]}]}
  words=parse_json3(data)
  self.assertEqual([w['text'] for w in words],['Hurry,','hurry.'])
  self.assertAlmostEqual(words[0]['start'],377.2)
  self.assertLessEqual(words[0]['end'],words[1]['start'])
 def test_music_and_speaker_markers_do_not_become_spoken_captions(self):
  words=parse_json3({'events':[{'tStartMs':0,'dDurationMs':3000,'segs':[{'utf8':'>> [music] Hello there.'}]}]})
  self.assertEqual([w['text'] for w in words],['Hello','there.'])
 def test_next_event_limits_display_and_append_newlines_are_ignored(self):
  words=parse_json3({'events':[{'tStartMs':0,'dDurationMs':9000,'segs':[{'utf8':'A'}]}, {'tStartMs':100,'segs':[{'utf8':'\n'}]}, {'tStartMs':500,'dDurationMs':1000,'segs':[{'utf8':'reply.'}]}]})
  self.assertEqual(len(words),2)
  self.assertLessEqual(words[0]['end'],words[1]['start'])
if __name__=='__main__':unittest.main()
