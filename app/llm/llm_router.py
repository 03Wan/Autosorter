import json
import logging
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from typing import Callable, Optional
from urllib.parse import urlparse

import requests

logger = logging.getLogger(__name__)

# 占位符 API Key（按需求保留）
YOUR_API_KEY = "YOUR_API_KEY"

# 固化 System Prompt：告诉模型它在 Autosorter 中的职责与输出约束
SYSTEM_PROMPT = (
	"你是一个文件分类助手。"
	"只能根据用户实际提供的文件名和可选正文片段判断，不得臆测未提供的内容。"
	"结合用户常用文件夹列表返回最合适的一个文件夹；如果都不匹配，使用‘混沌收集箱’。"
	"输出严格的 JSON 对象，字段为 folder、reason、confidence。"
	"folder 必须来自候选文件夹或为‘混沌收集箱’；reason 应简短说明实际依据；"
	"confidence 是 0 到 100 的整数。不要输出 Markdown 或额外文本。"
)


@dataclass
class LLMConfig:
	"""OpenAI 兼容接口配置。"""

	base_url: str = "https://api.openai.com/v1"
	api_key: str = YOUR_API_KEY
	model: str = "gpt-4o-mini"
	timeout: int = 20
	temperature: float = 0.0


class OpenAICompatibleClient:
	"""
	通用 OpenAI 格式客户端。

	兼容范围：
	1. OpenAI 官方接口。
	2. DeepSeek、智谱等提供 OpenAI 兼容 API 的服务。
	"""

	def __init__(self, config: LLMConfig):
		parsed = urlparse(config.base_url or "")
		if parsed.scheme.lower() != "https" or not parsed.hostname or parsed.username or parsed.password:
			raise ValueError("LLM 接口必须使用不含内嵌凭据的 HTTPS 地址")
		self.config = config
		self._session = requests.Session()

	@property
	def chat_completions_url(self) -> str:
		return f"{self.config.base_url.rstrip('/')}/chat/completions"

	def chat_completion(self, messages: list[dict], model: Optional[str] = None) -> str:
		"""同步调用 Chat Completions 接口并返回模型文本。"""
		use_model = model or self.config.model
		payload = {
			"model": use_model,
			"messages": messages,
			"temperature": self.config.temperature,
		}
		headers = {
			"Authorization": f"Bearer {self.config.api_key}",
			"Content-Type": "application/json",
		}

		try:
			resp = self._session.post(
				self.chat_completions_url,
				headers=headers,
				data=json.dumps(payload),
				timeout=self.config.timeout,
			)
			resp.raise_for_status()
			data = resp.json()

			content = (
				data.get("choices", [{}])[0]
				.get("message", {})
				.get("content", "")
				.strip()
			)
			if not content:
				raise ValueError("模型返回为空")
			return content
		except requests.RequestException as exc:
			logger.exception("LLM 请求失败: %s", exc)
			raise
		except Exception as exc:
			logger.exception("解析 LLM 响应失败: %s", exc)
			raise


class LLMRouter:
	"""
	Autosorter 的 LLM 路由入口。

	功能：
	1. 固化分类提示词模板。
	2. 提供同步调用与线程异步调用两种方式。
	3. 输出兜底为“混沌收集箱”，避免上层流程被异常中断。
	"""

	def __init__(self, client: OpenAICompatibleClient, max_workers: int = 4):
		self.client = client
		self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="llm-router")

	def _build_messages(
		self,
		file_name: str,
		user_folders: list[str],
		content_excerpt: str = "",
	) -> list[dict]:
		folders = "、".join(user_folders) if user_folders else "技术代码、实证数据、财务票据"
		excerpt = (content_excerpt or "")[:12_000]
		user_prompt = (
			f"文件名: {file_name}\n"
			f"用户常用文件夹: {folders}\n"
			+ (f"用户已授权发送的本地提取片段:\n{excerpt}\n" if excerpt else "")
			+
			("请基于文件名和正文片段判断。" if excerpt else "当前没有正文片段，只能基于文件名判断。")
		)
		return [
			{"role": "system", "content": SYSTEM_PROMPT},
			{"role": "user", "content": user_prompt},
		]

	def classify_file(
		self,
		file_name: str,
		user_folders: list[str],
		model: Optional[str] = None,
		content_excerpt: str = "",
	) -> str:
		"""
		同步分类（可用于后台线程内部）。
		任意异常都会兜底返回“混沌收集箱”。
		"""
		return self.classify_file_details(file_name, user_folders, model, content_excerpt)["folder"]

	def classify_file_details(
		self,
		file_name: str,
		user_folders: list[str],
		model: Optional[str] = None,
		content_excerpt: str = "",
	) -> dict:
		"""返回可解释的结构化分类结果，并兼容旧模型的纯文件夹名响应。"""
		scope = "文件名与正文片段" if content_excerpt else "仅文件名"
		fallback = {
			"ok": False,
			"folder": "混沌收集箱",
			"reason": f"模型未能基于{scope}给出可靠分类",
			"confidence": 0,
			"evidence_scope": scope,
		}
		try:
			if not file_name:
				return fallback
			raw = self.client.chat_completion(
				messages=self._build_messages(file_name, user_folders, content_excerpt),
				model=model,
			).strip()
			cleaned = raw.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
			try:
				parsed = json.loads(cleaned)
			except json.JSONDecodeError:
				parsed = {"folder": raw.splitlines()[0].strip().strip("` ")}
			if not isinstance(parsed, dict):
				return fallback
			folder = str(parsed.get("folder") or "").strip()
			if not folder or (user_folders and folder not in user_folders and folder != "混沌收集箱"):
				return fallback
			reason = str(parsed.get("reason") or f"模型基于{scope}选择该目录").strip()[:240]
			try:
				confidence = max(0, min(100, int(round(float(parsed.get("confidence", 50))))))
			except (TypeError, ValueError):
				confidence = 50
			return {
				"ok": True,
				"folder": folder,
				"reason": reason,
				"confidence": confidence,
				"evidence_scope": scope,
			}
		except Exception as exc:
			logger.exception("LLM 分类失败，降级混沌收集箱: %s", exc)
			return fallback

	def classify_file_async(
		self,
		file_name: str,
		user_folders: list[str],
		model: Optional[str] = None,
		content_excerpt: str = "",
	) -> Future:
		"""
		线程异步分类。
		UI 层可以直接拿 Future，不会阻塞主线程。
		"""
		return self._executor.submit(self.classify_file, file_name, user_folders, model, content_excerpt)

	def classify_file_details_async_with_callback(
		self,
		file_name: str,
		user_folders: list[str],
		callback: Callable[[dict], None],
		model: Optional[str] = None,
		content_excerpt: str = "",
	) -> Future:
		future = self._executor.submit(
			self.classify_file_details, file_name, user_folders, model, content_excerpt
		)

		def _on_done(fut: Future):
			try:
				callback(fut.result())
			except Exception as exc:
				logger.exception("LLM 结构化分类回调失败: %s", exc)

		future.add_done_callback(_on_done)
		return future

	def classify_file_async_with_callback(
		self,
		file_name: str,
		user_folders: list[str],
		callback: Callable[[str], None],
		model: Optional[str] = None,
		content_excerpt: str = "",
	) -> Future:
		"""
		线程异步 + 回调。
		注意：此回调运行在线程池线程里；若更新 UI，请在 UI 主线程中转。
		"""
		future = self.classify_file_async(
			file_name=file_name,
			user_folders=user_folders,
			model=model,
			content_excerpt=content_excerpt,
		)

		def _on_done(fut: Future):
			try:
				result = fut.result()
			except Exception:
				result = "混沌收集箱"
			try:
				callback(result)
			except Exception as cb_exc:
				logger.exception("异步回调执行失败: %s", cb_exc)

		future.add_done_callback(_on_done)
		return future

	def close(self) -> None:
		"""关闭线程池，建议在应用退出时调用。"""
		try:
			self._executor.shutdown(wait=False, cancel_futures=True)
		except Exception as exc:
			logger.exception("关闭 LLMRouter 线程池失败: %s", exc)


def build_default_router(
	base_url: str,
	model: str,
	api_key: str = YOUR_API_KEY,
	timeout: int = 20,
) -> LLMRouter:
	"""快速构建默认路由器，便于业务层接入。"""
	cfg = LLMConfig(base_url=base_url, api_key=api_key, model=model, timeout=timeout)
	client = OpenAICompatibleClient(cfg)
	return LLMRouter(client)
