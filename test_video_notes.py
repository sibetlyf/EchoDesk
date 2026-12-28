import unittest
import sqlite3
from contextlib import contextmanager
from video_notes import normalize, parse, library


class VideoNotes(unittest.TestCase):
    def test_formats(self):
        raw='1\r\n00:01:05,250 --> 00:01:08,000\r\n测试 &amp; 输入\r\n'
        result=normalize(parse(raw))[0]
        self.assertEqual((result['start'],result['text']),(65.25,'测试 & 输入'))
        self.assertEqual(normalize(parse('[01:01.20]早上好'))[0]['start'],61.2)
        self.assertEqual(normalize(parse('{"body":[{"from":1,"to":5,"content":"再见"}]}'))[0]['text'],'再见')
        self.assertEqual(normalize(parse('WEBVTT\n\n01:01.000 --> 01:04.000\n<v 王>讨论'))[0]['speaker'],'王')

    def test_overlap(self):
        self.assertEqual(len(normalize([
            dict(start=1,end=3,text='重复'),dict(start=2,end=4,text='重复'),
            dict(start=2,end=4,text='重复',speaker='陈'),dict(start=9,text='重复')])),3)

    def test_invalid(self):
        for value in [[],[dict(start=-1,text='a')],[dict(start=5,end=2,text='a')],[dict(start='NaN',text='a')]]:
            with self.assertRaises(ValueError):normalize(value)

    def test_store(self):
        connection=sqlite3.connect(':memory:')
        self.addCleanup(connection.close)
        connection.row_factory=sqlite3.Row
        @contextmanager
        def db():
            with connection:yield connection
        doc=library(db,dict(action='import',raw='00:01 我们决定今天发版。'))
        key=doc['id']
        self.assertEqual(library(db,dict(action='read',id=key)),doc)
        self.assertEqual(library(db,dict(action='pin',id=key))[0]['pinned'],1)
        self.assertEqual(library(db,dict(action='delete',id=key)),[])
        with self.assertRaises(ValueError):library(db,dict(action='read',id=key))
