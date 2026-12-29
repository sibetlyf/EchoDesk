import unittest
import harness_tools,analysis_engine

class Retrieval(unittest.TestCase):
    def test_preserve_token_boundaries(self):
        for phrase in ['下次会议安排复核','你帮我整理项目进度','demo会议example','明天我们去哪讨论']:
            self.assertTrue(all(t in phrase for t in analysis_engine.terms(phrase)))
            self.assertGreater(harness_tools.rank(phrase,phrase),0)
        self.assertNotIn('次安',analysis_engine.terms('下次会议安排'))
