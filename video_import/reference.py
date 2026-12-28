# MIT · Copyright (c) 2026 like-attract, video-to-note c39a530
from __future__ import annotations
from typing import Any
class Extractor:
    @classmethod
    def _bilibili_subtitle_track(
        cls,
        bvid: str | None,
        aid: int | None,
        cid: int,
        cookie: dict[str, str] | None,
    ) -> dict[str, Any] | None:
        """拉取某个分 P（cid）的字幕清单，返回首个可用 AI 字幕轨。"""
        headers = cls._bili_headers(cookie)
        params = {"bvid": bvid, "cid": cid} if bvid else {"aid": aid, "cid": cid}
        player = cls._bilibili_get_json(
            "https://api.bilibili.com/x/player/wbi/v2",
            params,
            headers,
        )
        tracks = ((player.get("data") or {}).get("subtitle") or {}).get("subtitles") or []
        for language in cls.BILI_SUBTITLE_LANGUAGES:
            for track in tracks:
                if track.get("lan") == language and track.get("subtitle_url"):
                    subtitle_url = track["subtitle_url"]
                    if subtitle_url.startswith("//"):
                        subtitle_url = "https:" + subtitle_url
                    return {"language": language, "url": subtitle_url}
        return None
    @staticmethod
    def _url_list(value: Any) -> list[str]:
        if not isinstance(value, dict):
            return []
        raw = value.get("url_list") or []
        return [str(item) for item in raw if item]
    @classmethod
    def _find_douyin_item(cls, value: Any, depth: int = 0) -> dict[str, Any] | None:
        if depth > 12:
            return None
        if isinstance(value, dict):
            item_list = value.get("item_list")
            if isinstance(item_list, list):
                for item in item_list:
                    if isinstance(item, dict) and isinstance(item.get("video"), dict):
                        return item
            for child in value.values():
                found = cls._find_douyin_item(child, depth + 1)
                if found:
                    return found
        elif isinstance(value, list):
            for child in value:
                found = cls._find_douyin_item(child, depth + 1)
                if found:
                    return found
        return None
