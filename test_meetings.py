from pathlib import Path
import tempfile
import time
import unittest
from io import BytesIO
from datetime import datetime, timedelta
from unittest.mock import patch
import app
from assistant_tools import tick
from analysis_engine import facts

FIXTURES = app.ROOT.parent / "meeting-ref/openasr/fixtures"


class Meetings(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        data = Path(folder.name)
        paths = patch.multiple(app, DATA=data, DB=data / "test.sqlite")
        paths.start()
        self.addCleanup(paths.stop)
        app.init()
        self.client = app.app.test_client()

    def request(self, path, data=None, body=None):
        response = self.client.open(
            "/api/" + path,
            base_url="http://127.0.0.1:" + str(app.PORT),
            headers={"X-Session": app.TOKEN},
            method="POST" if data or body else "GET",
            data=data,
            json=body,
        )
        self.assertEqual(response.status_code, 200, response.json)
        result = response.json
        response.close()
        response.request.close()
        response.request.environ["wsgi.input"].close()
        return result

    def test_model_catalog(self):
        models = self.request("models/asr")["items"]
        self.assertEqual(
            {m["id"] for m in models}, {"sensevoice", *app.model_store.CATALOG}
        )
        self.assertNotIn("url", str(models))
        with app.db() as c:
            with self.assertRaises(ValueError):
                app.engine.configure(c, {"dictationAsr": "../../outside"}, True)
            self.assertEqual(app.engine.settings(c)["dictationAsr"], "sensevoice")
        with self.assertRaises(ValueError):
            app.model_store.manage("unlisted", "install")

    def test_resume_range_and_hash(self):
        from unittest.mock import MagicMock
        import hashlib, threading

        store = app.model_store
        f = {"name": "demo", "size": 6, "hash": hashlib.sha256(b"abcdef").hexdigest()}
        with tempfile.TemporaryDirectory() as folder, patch.object(
            store.requests, "get"
        ) as get:
            root = Path(folder)
            partial = root / "demo.part"
            partial.write_bytes(b"abc")
            response = MagicMock(
                status_code=206, headers={"Content-Range": "bytes 0-2/6"}
            )
            get.return_value.__enter__.return_value = response
            with self.assertRaises(ValueError):
                store.transfer(root, "https://example.invalid/", f, threading.Event())
            self.assertEqual(partial.read_bytes(), b"abc")
            response.headers = {"Content-Range": "bytes 3-5/6"}
            response.iter_content.return_value = [b"def"]
            store.transfer(root, "https://example.invalid/", f, threading.Event())
            self.assertEqual(get.call_args.kwargs["headers"], {"Range": "bytes=3-"})
            self.assertTrue(store.verified(root / "demo", f))
            (root / "demo").write_bytes(b"abcdef"[::-1])
            self.assertFalse(store.verified(root / "demo", f))
            response.status_code = 200
            response.iter_content.return_value = [b"broken"]
            with self.assertRaises(ValueError):
                store.transfer(root, "https://example.invalid/", f, threading.Event())
            self.assertFalse(partial.exists())

    def test_model_preview_is_private(self):
        for m in self.request("models/asr")["items"]:
            if m["state"] != "ready":
                continue
            result = self.request(
                "models/asr/preview",
                data={
                    "model": m["id"],
                    "file": (
                        BytesIO((FIXTURES / "zh_sample.wav").read_bytes()),
                        "sample.wav",
                    ),
                },
            )
            self.assertTrue(result["text"])
            print(m["name"], result["seconds"], result["elapsed"], result["text"][:28])
        self.assertEqual(self.request("state")["meetings"], [])

    def test_room_notes_and_summary(self):
        self.request(
            "settings/save",
            body={"provider": "rules", "threshold": 0.58, "language": "zh"},
        )
        with patch.object(app.webbrowser, "open", return_value=True) as launch:
            invite = {
                "title": "开发评审",
                "url": "https://meet.google.com/abc-defg-hij",
            }
            mid = self.request("join", body=invite)["id"]
            self.assertEqual(self.request("join", body=invite)["id"], mid)
            launch.assert_called_with(invite["url"])
        self.request(
            "room/" + mid + "/line", body={"text": "王林：我明天负责提交报告。"}
        )
        self.request("agent/" + mid + "/pause", body={"pause": True})
        self.request("meeting/" + mid + "/stop", body={"end": True})
        state = self.request("state?id=" + mid)
        self.assertTrue(state["paused"])
        self.assertEqual(state["items"][0]["owner"], "王林")
        self.assertEqual(state["settings"]["language"], "zh")
        self.request("agent/" + mid + "/resume", body={"resume": True})
        for _ in range(40):
            result = self.request("state?id=" + mid)
            if result["reports"][0]["phase"] == "已整理":
                break
            time.sleep(0.05)
        self.assertEqual(result["reports"][0]["phase"], "已整理")
        output = self.request(
            "search", body={"query": "待办有哪些", "ask": True, "id": mid}
        )
        self.assertIn("报告", output["answer"])
        note = self.request(
            "notes", body={"title": "评审", "meeting": mid, "body": output["answer"]}
        )
        note["body"] = "已更新"
        saved = self.request("notes", body=note)
        self.assertEqual(saved["version"], 2)
        self.request("meeting/" + mid + "/delete", body={"confirm": True})
        self.assertIsNone(self.request("state")["notes"][0]["meeting"])

    @unittest.skipUnless(
        (FIXTURES / "zh_sample.wav").exists(), "requires OpenASR fixtures"
    )
    def test_multiple_speakers(self):
        from speech import split_turns, SpeakerBank, embedding

        samples = app.np.concatenate(
            [
                app.mono(*app.sf.read(FIXTURES / name, dtype="float32"))
                for name in ["zh_sample.wav", "jfk.wav", "zh_sample.wav"]
            ]
        )
        bank = SpeakerBank()
        segments = list(split_turns(samples))
        labels = [bank.assign(embedding(audio)) for _, audio in segments]
        self.assertGreaterEqual(len(labels), 3)
        self.assertEqual(labels[0], labels[-1])
        self.assertNotEqual(labels[0], labels[1])
        self.assertEqual(sum(len(audio) for _, audio in segments), len(samples))
        vad = app.detector()
        for i in range(20):
            vad.accept_waveform(samples[i * 1600 : (i + 1) * 1600])
        self.assertTrue(vad.is_speech_detected())
        self.assertTrue(
            app.transcribe(app.np.array(vad.current_segment.samples, dtype="float32"))
        )

    def test_dates_and_owners(self):
        for phrase, owner, due in [
            ("周宁负责周四下午三点前完成演练。", "周宁", "周四 下午三点"),
            ("周五之前完成发布准备。", "", "周五"),
            ("请李明下周一提交报告。", "李明", "下周一"),
        ]:
            result = list(facts(phrase))[0]
            self.assertEqual(result[2:], (owner, due))
        self.assertFalse(any(i[0] == "待办" for i in facts("不用提交报告。")))

    def test_workbench(self):
        text = "林岚：决定周五开放10%。\n周宁：回滚演练我来负责。\n周宁：周四下午三点前完成演练。"
        for retract in [False, True]:
            transcript = text + (
                "\n周宁：回滚演练的时间我要撤回，周四下午三点无法承诺。"
                if retract
                else ""
            )
            mid = self.request("meeting", dict(mode="text", text=transcript))["id"]
            state = self.request("state?id=" + mid)
            tasks = [
                item
                for item in state["items"]
                if item["m"] == mid and item["kind"] == "待办"
            ]
            self.assertEqual(len(tasks), 1)
            task = tasks[0]
            self.assertEqual(task["owner"], "周宁")
            self.assertEqual(task["due"], "" if retract else "周四 下午三点")
            self.assertTrue(task["evidence"])
            task.update(state="已完成")
            self.request("item/" + str(task["id"]), body=task)
            self.assertEqual(
                next(
                    i for i in self.request("state")["items"] if i["id"] == task["id"]
                )["state"],
                "已完成",
            )
            self.request("meeting/" + mid + "/delete", body={"confirm": True})
            self.assertEqual(self.request("state")["items"], [])

    def test_agent_voice_and_archive(self):
        self.request("settings/save", body={"provider": "rules"})
        mid = self.request("join", body={"title": "复盘"})["id"]
        self.request(
            "room/" + mid + "/line", body={"text": "周宁：我负责明天提交报告。"}
        )
        with app.db() as c:
            cfg = app.agent.config(c)
        answer = app.desktop_voice.question(app.agent, cfg, mid, "待办是什么")
        self.assertIn("提交报告", answer)
        self.assertEqual(
            self.request("state?id=" + mid)["messages"][0]["answer"], answer
        )
        with app.db() as c:
            app.agent.publish(c, mid, "第一版")
        note = self.request("state")["notes"][0]
        self.assertIn("提交报告", note["body"])
        with app.db() as c:
            app.agent.publish(c,mid,"第二次整理")
            app.agent.publish(c,mid,"第三次整理")
        newer=self.request("state")["notes"][0]
        self.assertEqual(newer["version"],note["version"]+2)
        self.assertIn("第三次整理",newer["body"])
        self.request("notes", body={**newer, "body": "我的修订"})
        with app.db() as c:
            app.agent.publish(c, mid, "第二版")
        self.assertEqual(
            [n["body"] for n in self.request("state")["notes"]], ["我的修订"]
        )

    def test_native_booking(self):
        import native_meeting as native
        from assistant_tools import meeting_url

        for key in native.APPS:
            url = native.invitation(dict(platform=key, url="835 746 921"))
            self.assertEqual(native.parse(meeting_url(url)), (key, "835746921"))
        with self.assertRaises(ValueError):
            native.invitation(dict(platform="wemeet", url="1234"))
        with self.assertRaises(ValueError):
            meeting_url("https://meeting.tencent.com.other.example/j/835746921")
        due = datetime.now() + timedelta(minutes=1)
        event = self.request(
            "calendar",
            body=dict(
                title="测试",
                due=due.isoformat(),
                url="835746921",
                platform="wemeet",
                automatic="on",
                clientDefaults="on",
            ),
        )["events"][0]
        # The new adapter always checks device controls, even for legacy clientDefaults requests.
        self.assertEqual(event["auto"], 1)
        calls = []
        for i in range(2):
            tick(app.db, self.fail, due, lambda k, u: calls.append((k, u)))
        self.assertEqual(calls, [(event["id"], "echo-room:wemeet:835746921")])

    def test_scheduled_room(self):
        due = datetime.now() + timedelta(minutes=2)
        url = "https://meet.google.com/abc-defg-hij"
        event = self.request(
            "calendar",
            body={
                "title": "例会",
                "url": url,
                "due": due.isoformat(),
                "automatic": "on",
            },
        )["events"][0]
        opened = []
        for _ in range(2):
            tick(app.db, self.fail, due, lambda key, url: opened.append((key, url)))
        self.assertEqual(opened, [(event["id"], url)])
        mid = self.request("calendar")["events"][0]["mid"]
        self.assertEqual(self.request("state")["meetings"][0]["id"], mid)
        self.assertEqual(self.request("join", body={"event": event["id"]})["id"], mid)

    def test_cloud_isolation(self):
        with app.db() as c:
            cfg = app.engine.configure(
                c,
                dict(provider="ali", model="qwen-plus", key="test"),
                True,
            )
            self.assertIn("dashscope.aliyuncs.com", cfg["endpoint"])
            with self.assertRaises(ValueError):
                app.engine.configure(
                    c,
                    dict(provider="volcano", model="ep-test"),
                    False,
                )
            self.assertEqual(app.engine.configure(c,dict(provider="ali",model="qwen-plus"),False)['_key'],'test')
            app.engine.configure(c,dict(threshold=.55),True)
            self.assertEqual(app.engine.secret(c),'test')

    def test_schedule_once(self):
        now = datetime.now()
        due = now + timedelta(minutes=2)
        url = "https://meet.google.com/example"
        self.request(
            "calendar", body={"title": "test", "url": url, "due": due.isoformat()}
        )
        opened = []

        def open_link(link):
            opened.append(link)
            return True

        for instant in (now, due, due):
            tick(app.db, open_link, instant)
        self.assertEqual(opened, [url])

    @unittest.skipUnless(
        (FIXTURES / "zh_sample.wav").exists(), "requires OpenASR fixtures"
    )
    def test_models_and_capture(self):
        content = (FIXTURES / "zh_sample.wav").read_bytes()
        enrolled = self.request(
            "voice", dict(mode="enroll", name="A", file=(BytesIO(content), "a.wav"))
        )
        self.assertEqual(enrolled["dim"], 192)
        with app.db() as c:
            encrypted = c.execute("select vector from voices").fetchone()["vector"]
            self.assertNotEqual(len(encrypted), 192 * 4)
        app.init()
        other = (FIXTURES / "jfk.wav").read_bytes()
        self.assertIsNone(
            self.request("voice", dict(mode="compare", file=(BytesIO(other), "b.wav")))[
                "name"
            ]
        )
        mid = self.request(
            "meeting", dict(mode="file", file=(BytesIO(content), "a.wav"))
        )["id"]
        for _ in range(150):
            result = self.request("state?id=" + mid)
            if result["meetings"][0]["status"] != "转写中":
                break
            time.sleep(0.1)
        self.assertEqual(result["meetings"][0]["status"], "已整理")
        self.assertEqual(result["lines"][0]["speaker"], "A")
        self.assertIn("公园", result["lines"][0]["text"])
        again = self.request("rematch/" + mid, body={"run": True})
        self.assertGreater(again["count"], 0)
        # Feed a WAV through the same reader and queue used by WASAPI, without opening a real device.
        samples = app.mono(*app.sf.read(BytesIO(content), dtype="float32"))

        class Feed:
            pos = 0

            def read(self, count, **kwargs):
                block = samples[self.pos : self.pos + count]
                self.pos += count
                if self.pos >= len(samples):
                    cap.stop.set()
                return block.tobytes()

            def close(self):
                pass

        class FakeAudio:
            def get_device_info_by_index(self, index):
                return dict(
                    isLoopbackDevice=False, maxInputChannels=1, defaultSampleRate=16000
                )

            def open(self, **kwargs):
                return Feed()

            def terminate(self):
                pass

        with patch.object(app.pa, "PyAudio", FakeAudio):
            with app.db() as c:
                c.execute(
                    "insert into meetings(id,title,status) values(?, 'test', '录制中')",
                    ("c" * 32,),
                )
            cap = app.Capture("c" * 32, {"mic": 0})
            cap.open()
            cap.run()
            result = self.request("state?id=" + "c" * 32)
            self.assertEqual(
                result["meetings"][0]["status"], "已整理", result["meetings"]
            )
            self.assertIn("公园", result["lines"][0]["text"])
            self.assertEqual(result["lines"][0]["speaker"], "A")


if __name__ == "__main__":
    unittest.main()
