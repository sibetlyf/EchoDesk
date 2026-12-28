"""Run with python -m unittest discover -s tests -p test_video_sources.py."""
import json
import unittest
from unittest.mock import patch

import requests

import video_sources as vs


WAI = 'https://www.w3.org/WAI/perspective-videos/captions/'
BV = 'https://www.bilibili.com/video/BV1MU411S7iJ/?p=2&share=secret'
YT = 'https://youtu.be/iWO5N3n1DXU?si=secret'
VID = 'iWO5N3n1DXU'


class TestSources(unittest.TestCase):
    @patch('video_sources._read')
    def test_only_approved_links(self, read):
        for url in ['https://localhost/foo', 'https://www.youtube.com@localhost/watch?v='+VID,
                    'https://www.w3.org/WAI/wai-videos/../other.vtt', WAI+'../../admin',
                    'https://www.w3.org:9090/WAI/wai-videos/x.vtt', YT.replace('https:', 'http:'),
                    'https://www.bilibili.com/video/BV1MU411S7iJ/?p=0',
                    'https://youtu.be\\@127.0.0.1/'+VID, 'https://[abc', None]:
            with self.subTest(url=url), self.assertRaises(ValueError):
                vs.fetch(url)
        read.assert_not_called()

    @patch('video_sources._read')
    def test_wai(self, read):
        read.side_effect = ['<title>Captions | WAI</title><track kind="descriptions" src="/skip">'
                            '<track srclang="en" kind="captions" src="/WAI/wai-videos/a.en.vtt">',
                            'WEBVTT\r\n\r\n1\r\n00:00:04.000 --> 00:00:06.120 align:start\r\n'
                            '<v Sam><i>A</i>\r\n&amp; B\r\n']
        self.assertEqual(vs.fetch(WAI)['cues'], [dict(start=4.0, end=6.12, speaker='Sam', text='A & B')])

    @patch('video_sources._read')
    def test_bili(self, read):
        read.side_effect = [json.dumps(dict(code=0, data=dict(title='示例', pages=[
            dict(cid=42, part='上'), dict(cid=43, part='下')]))),
            json.dumps(dict(code=0, data=dict(subtitle=dict(subtitles=[
                dict(lan='en', subtitle_url='//aisubtitle.hdslb.com/bfs/subtitle/en.json'),
                dict(lan='zh-CN', subtitle_url='//aisubtitle.hdslb.com/bfs/subtitle/zh.json')])))),
            '{"body":[{"from":1.2,"to":2.3,"content":"示例"}]}']
        result = vs.fetch(BV)
        self.assertEqual(result['title'], '示例 · 下')
        self.assertEqual(result['url'], BV.split('&')[0])
        self.assertIn('cid=43', read.call_args_list[1].args[0])
        read.assert_called_with('https://aisubtitle.hdslb.com/bfs/subtitle/zh.json')

    def _yt(self, link):
        return 'var ytInitialPlayerResponse = ' + json.dumps(dict(playabilityStatus=dict(status='OK'),
            videoDetails=dict(title='Test', videoId=VID),
            captions=dict(playerCaptionsTracklistRenderer=dict(captionTracks=[
                dict(languageCode='en', baseUrl=link)])))) + ';'

    @patch('video_sources._read')
    def test_youtube(self, read):
        for xml in ['<transcript><text start="0.1" dur="0.2">test</text></transcript>',
                    '<timedtext><body><p t="100" d="200"><s>test</s></p></body></timedtext>',
                    '{"events":[{"tStartMs":100,"dDurationMs":200,"segs":[{"utf8":"test"}]}]}']:
            read.side_effect = [self._yt('https://www.youtube.com/api/timedtext?v='+VID), xml]
            data = vs.fetch(YT)
            self.assertEqual(data['url'], 'https://www.youtube.com/watch?v='+VID)
            self.assertAlmostEqual(data['cues'][0]['end'], .3)
            self.assertEqual(data['cues'][0]['text'], 'test')

    @patch('video_sources._read')
    def test_external_track_rejected(self, read):
        read.return_value = self._yt('https://127.0.0.1/api/timedtext?v='+VID)
        with self.assertRaises(ValueError):
            vs.fetch(YT)
        read.assert_called_once()

    @patch('requests.Session.get')
    def test_redirect_and_network(self, get):
        get.return_value.__enter__.return_value.status_code = 302
        with self.assertRaisesRegex(ValueError, 'HTTP 302'):
            vs.fetch(WAI)
        self.assertFalse(get.call_args.kwargs['allow_redirects'])
        get.side_effect = requests.ConnectionError('network')
        with self.assertRaisesRegex(ValueError, '连接失败'):
            vs.fetch(YT)

    @patch('video_sources._read')
    def test_needs_login(self, read):
        read.side_effect = ['{"code":0,"data":{"pages":[{},{"cid":43}]}}',
                            '{"code":0,"data":{"need_login_subtitle":true}}']
        with self.assertRaisesRegex(ValueError, '登录'):
            vs.fetch(BV)
        self.assertEqual(read.call_count, 2)


if __name__ == '__main__':
    unittest.main()
