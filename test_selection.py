import unittest
from selection import chapter_segments, scene_segments, moment_segments, rank_segments, choose_segments


def word(start, end, text):
    return dict(start=start, end=end, text=text)


class SelectionTests(unittest.TestCase):
    def test_short_moments_stay_bounded_inside_long_cartoon_chapters(self):
        chapters = chapter_segments([dict(start_time=0,end_time=360,title='First cartoon'),
                                     dict(start_time=360,end_time=720,title='Second cartoon')],720)
        words = [word(t,t+27,'Setup and payoff.') for t in range(0,720,30)]
        moments = moment_segments(words,[],[],[],720,chapters)
        self.assertTrue(moments)
        chosen = choose_segments(rank_segments(moments,words,[],720),3,[30,60,90])
        self.assertEqual(len(chosen),3)
        for c in chosen:
            self.assertLessEqual(c['end']-c['start'],120)
            self.assertFalse(c['start'] < 360 < c['end'])
            for w in words:
                self.assertFalse(w['start'] < c['start'] < w['end'])
                self.assertFalse(w['start'] < c['end'] < w['end'])

    def test_no_long_fallback_or_cut_through_unbroken_dialogue(self):
        self.assertEqual(moment_segments([word(0,359,'Unbroken dialogue.')],[],[60,120],[],360),[])

    def test_visual_gags_can_use_clear_shot_changes(self):
        moments=moment_segments([],[],[30,60,90,120,150],[],180)
        self.assertTrue(any(c['start']==30 and c['end']==90 for c in moments))
        self.assertTrue(all(c['end']-c['start']<=120 for c in moments))

    def test_chapter_keeps_full_story_despite_short_target(self):
        chapters = chapter_segments([dict(start_time=0, end_time=102, title='Check-in at Dry Gulch'),
                                     dict(start_time=102, end_time=473, title='The mouse in the room')], 500)
        ranked = rank_segments(chapters, [], [], 500)
        selected = choose_segments(ranked, 2, [15, 20])
        self.assertEqual({(c['start'], c['end']) for c in selected}, {(0, 102), (102, 473)})

    def test_breath_and_reverse_shot_do_not_split_exchange(self):
        words = [word(2, 9, 'Setup.'), word(10, 22, 'Reply.'), word(23, 45, 'Payoff!')]
        candidates = scene_segments(words, [(9, 10), (22, 23)], [9.5, 22.5], [], 50)
        self.assertEqual([(c['start'], c['end']) for c in candidates], [(0, 50)])

    def test_black_fade_preserves_both_sides_without_crossing_words(self):
        words = [word(1, 23, 'Setup and payoff.'), word(27, 53, 'Next story.')]
        candidates = scene_segments(words, [], [], [(24, 26)], 55)
        self.assertEqual([(c['start'], c['end']) for c in candidates], [(0, 25), (25, 55)])
        blocked = scene_segments([word(22, 28, 'Still speaking.')], [], [], [(24, 26)], 55)
        self.assertEqual(len(blocked), 1)

    def test_fewer_real_scenes_never_fabricates_extra_clips(self):
        ranked = rank_segments(scene_segments([], [], [], [], 40), [], [], 40)
        self.assertEqual(len(choose_segments(ranked, 6, [20] * 6)), 1)

    def test_short_closing_payoff_is_kept_with_its_setup(self):
        words = [word(0, 250, 'The setup.'), word(270, 275, 'The payoff!')]
        scenes = scene_segments(words, [(259, 263)], [261], [], 277)
        self.assertEqual([(c['start'], c['end']) for c in scenes], [(0, 277)])

    def test_overlapping_candidates_are_not_both_exported(self):
        pool = [dict(start=s, end=e, score=score) for s,e,score in [(0,60,10),(20,70,9),(70,100,8)]]
        chosen = choose_segments(pool, 3, [30]*3)
        self.assertEqual(len(chosen), 2)
        a,b = sorted(chosen, key=lambda c:c['start'])
        self.assertLessEqual(a['end'], b['start'])

    def test_series_stays_chronological_and_keeps_enclosing_setup(self):
        pool = [dict(start=0,end=60,score=1), dict(start=60,end=120,score=10)]
        chosen = choose_segments(pool,2,[15]*2,series=True,series_start=10)
        self.assertEqual([c['start'] for c in chosen],[0,60])

    def test_invalid_or_promotional_chapters_are_ignored(self):
        chapters = [dict(start_time=0,end_time=30,title='Intro'),
                    dict(start_time=30,end_time=100,title='A real story'),
                    dict(start_time=90,end_time=110,title='Overlapping'),
                    dict(start_time=float('nan'),end_time=120,title='Invalid')]
        result = chapter_segments(chapters,120)
        self.assertEqual([c['label'] for c in result],['A real story'])


if __name__ == '__main__': unittest.main()
