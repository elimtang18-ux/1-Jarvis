#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
LM Studio 桥接模块
通过 LM Studio 本地 OpenAI 兼容 API 与模型对话

LM Studio 默认地址: http://127.0.0.1:1234/v1
用法: 在 .env 中设置 LM_STUDIO_API_URL=http://127.0.0.1:1234/v1
"""

import json
import logging
import os
import threading
import uuid

import requests

logger = logging.getLogger(__name__)

DEFAULT_LM_STUDIO_URL = "http://127.0.0.1:1234/v1"
DEFAULT_TIMEOUT = None  # 无超时限制


class LmStudioBridge:
    """LM Studio 桥接 — OpenAI 兼容 API"""

    def __init__(
        self,
        api_url=None,
        timeout=DEFAULT_TIMEOUT,
        agent_id="main",
        namespace="main",
    ):
        self.api_url = (api_url or os.environ.get(
            "LM_STUDIO_API_URL", DEFAULT_LM_STUDIO_URL
        )).rstrip("/")
        self.timeout = timeout
        self.agent_id = agent_id
        self.namespace = namespace
        self.model = os.environ.get("LM_STUDIO_MODEL", "auto")
        self.available_tools = []
        self._current_request_id = None
        self._lock = threading.Lock()
        self._stop_sending = False

    def precheck_async(self):
        """异步预检：连通性"""
        threading.Thread(target=self._run_precheck, daemon=True).start()

    def _run_precheck(self):
        try:
            resp = requests.get(
                f"{self.api_url}/models",
                timeout=5,
            )
            if resp.status_code == 200:
                data = resp.json()
                models = data.get("data", [])
                if models:
                    model_ids = [m.get("id", "?") for m in models[:5]]
                    print(f"[LM Studio] ✓ 已连接 | 模型: {', '.join(model_ids)}")
                    logger.info(f"LM Studio 可用模型: {model_ids}")
                else:
                    print("[LM Studio] ✓ 已连接 | 请先在 LM Studio 中加载模型")
            else:
                print(f"[LM Studio] ✗ 响应异常: HTTP {resp.status_code}")
        except Exception as e:
            print(f"[LM Studio] ✗ 不可达: {e}")
            logger.error(f"LM Studio 不可达: {e}")

    def start_request(self) -> str:
        """开始一个新请求，返回请求ID用于取消"""
        request_id = str(uuid.uuid4())
        with self._lock:
            self._current_request_id = request_id
        return request_id

    def cancel_current_request(self) -> bool:
        """取消当前正在进行的请求"""
        with self._lock:
            if self._current_request_id is not None:
                logger.info(f"取消请求: {self._current_request_id}")
                self._current_request_id = None
                return True
        return False

    def send_stop_command(self) -> bool:
        """中断当前生成（本地取消，LM Studio 不支持服务端 /stop）"""
        self._stop_sending = True
        threading.Thread(target=self._send_stop_sync, daemon=True).start()
        return True

    def _send_stop_sync(self):
        """尝试调用 LM Studio 的停止端点（如果支持）"""
        try:
            resp = requests.post(
                f"{self.api_url}/chat/completions/stop",
                timeout=3,
            )
            if resp.status_code == 200:
                logger.info("已发送 stop 命令到 LM Studio")
            else:
                logger.debug(f"LM Studio stop 端点不可用 (HTTP {resp.status_code})，使用本地取消")
        except Exception:
            # LM Studio 可能没有 stop 端点，用本地取消即可
            pass
        finally:
            self._stop_sending = False

    def send_and_wait_stream(
        self, text: str, on_chunk=None, on_start=None, on_end=None
    ) -> str | None:
        """流式发送消息，接收 LLM 回复"""
        if not text or not text.strip():
            return None

        request_id = self.start_request()
        logger.info(f"[LM Studio] 发送: {text}")

        try:
            resp = requests.post(
                f"{self.api_url}/chat/completions",
                headers={"Content-Type": "application/json"},
                json={
                    "model": self.model,
                    "messages": [
                        {"role": "system", "content": "You are Jarvis, a helpful AI assistant. Keep responses concise."},
                        {"role": "user", "content": text},
                    ],
                    "stream": True,
                    "temperature": 0.7,
                },
                stream=True,
                timeout=self.timeout,
            )

            if resp.status_code != 200:
                logger.error(f"HTTP {resp.status_code}: {resp.text[:300]}")
                return None

            full_reply = ""
            started = False

            for line in resp.iter_lines(decode_unicode=True):
                with self._lock:
                    if self._current_request_id != request_id:
                        logger.info(f"请求 {request_id} 已被取消")
                        break

                if not line or not line.strip():
                    continue
                if line.startswith("data: "):
                    line = line[6:]
                if line == "[DONE]":
                    break

                try:
                    chunk_data = json.loads(line)
                    delta = chunk_data.get("choices", [{}])[0].get("delta", {})
                    content = delta.get("content", "")

                    if content:
                        if not started:
                            started = True
                            if on_start:
                                on_start()

                        full_reply += content
                        if on_chunk:
                            on_chunk(content)

                except json.JSONDecodeError:
                    continue

            with self._lock:
                if self._current_request_id == request_id:
                    self._current_request_id = None

            if on_end:
                on_end()

            if full_reply:
                logger.info(f"[LM Studio] 回复: {full_reply[:100]}...")

            return full_reply if full_reply else None

        except requests.exceptions.Timeout:
            logger.error("LM Studio 请求超时")
            return None
        except Exception as e:
            logger.error(f"LM Studio 请求异常: {e}")
            return None
