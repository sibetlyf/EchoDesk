import unittest

import app
import engine
import test_quality


class Minimal(unittest.TestCase):
    setUp = test_quality.Quality.setUp

    def switch(self, active, record=False):
        with app.app.test_request_context('/api/minimal', method='POST',
                                          json=dict(active=active, record=record)):
            app.minimal_profile()

    def test_overlay(self):
        with app.db() as c:
            original = engine.settings(c)
            c.execute("insert into triggers values('wemeet','腾讯会议','off','{}')")
        self.switch(True)
        self.assertEqual(list(app.watch.config()[0]), ['wemeet'])
        self.switch(True, True)
        rules = app.watch.config()[0]
        self.assertEqual(rules['wemeet']['mode'], 'off')
        self.assertTrue(any(x['mode']=='auto' for x in rules.values()))
        with app.db() as c:
            effective = engine.settings(c)
            self.assertTrue(effective['minimal'] and effective['autoTasks'])
            self.assertFalse(effective['suggestOnly'])
            self.assertEqual(original, engine.settings(c,base=True))
            for key in original.keys() - engine.AUTOMATED.keys():
                self.assertEqual(effective[key], original[key])
        self.switch(False)
        with app.db() as c:
            self.assertEqual(original, engine.settings(c))
        self.assertEqual(list(app.watch.config()[0]), ['wemeet'])
