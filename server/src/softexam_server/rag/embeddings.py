"""Pluggable embedding providers (OpenAI-compatible / DashScope + offline local fallback)."""

from __future__ import annotations

import hashlib
import math
import re
from collections import Counter
from typing import Protocol

import httpx

from softexam_server.config import ServerSettings

_ALNUM_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9_+#-]{0,24}|\d+[A-Za-z]+")
_CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]+")

# Softexam domain concept clusters for lightweight offline semantic recall
_DOMAIN_SYNONYMS: dict[str, tuple[str, ...]] = {
    "范式": ("规范化", "函数依赖", "1nf", "2nf", "3nf", "bcnf", "消除冗余"),
    "规范化": ("范式", "函数依赖", "3nf", "bcnf", "分解"),
    "bcnf": ("范式", "规范化", "3nf", "决定因素", "候选码"),
    "3nf": ("范式", "规范化", "传递依赖", "非主属性"),
    "2nf": ("范式", "规范化", "部分依赖", "候选码"),
    "事务": ("acid", "原子性", "一致性", "隔离性", "持久性", "并发控制", "封锁"),
    "acid": ("事务", "原子性", "一致性", "隔离性", "持久性"),
    "封锁": ("并发控制", "两段锁", "2pl", "死锁", "共享锁", "排他锁"),
    "关系代数": ("投影", "选择", "连接", "自然连接", "笛卡尔积", "sql"),
    "er": ("实体联系", "概念设计", "关系模式", "主键", "外键"),
    "三级模式": ("外模式", "模式", "内模式", "数据独立性", "视图"),
    "cmm": ("cmmi", "成熟度", "已定义级", "可重复级", "已管理级", "优化级", "过程改进"),
    "cmmi": ("cmm", "成熟度", "能力等级", "阶段式", "连续式", "过程域"),
    "测试": ("黑盒", "白盒", "等价类", "边界值", "路径覆盖", "mccabe", "单元测试", "集成测试"),
    "白盒": ("逻辑覆盖", "语句覆盖", "判定覆盖", "条件覆盖", "路径覆盖", "圈复杂度", "mccabe"),
    "黑盒": ("等价类", "边界值", "因果图", "决策表", "场景法"),
    "耦合": ("内聚", "模块独立性", "数据耦合", "控制耦合", "公共耦合", "内容耦合"),
    "内聚": ("耦合", "功能内聚", "顺序内聚", "通信内聚", "偶然内聚"),
    "生命周期": ("瀑布模型", "增量模型", "演化模型", "螺旋模型", "原型模型", "敏捷", "喷泉模型"),
    "维护": ("改正性维护", "适应性维护", "完善性维护", "预防性维护"),
    "pert": ("关键路径", "甘特图", "松弛时间", "活动图", "进度管理"),
    "uml": ("类图", "用例图", "序列图", "活动图", "状态图", "泛化", "依赖", "关联"),
    "设计模式": ("创建型", "结构型", "行为型", "工厂", "单例", "适配器", "装饰", "观察者", "策略"),
    "pv": ("信号量", "进程同步", "互斥", "前驱图", "死锁"),
    "死锁": ("互斥", "占有等待", "不可剥夺", "循环等待", "银行家算法"),
    "corba": ("中间件", "对象请求代理", "orb", "分布式对象"),
    "cidr": ("子网掩码", "无类域间路由", "ip地址", "超网"),
}


class EmbeddingProvider(Protocol):
    """Protocol for dense embedding generators."""

    @property
    def dim(self) -> int: ...

    def embed_texts(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


def extract_search_terms(text: str) -> tuple[list[str], list[str]]:
    """Extract normalized technical alphanumeric tokens and CJK n-grams."""
    alnum_tokens = [m.group(0).lower() for m in _ALNUM_TOKEN_RE.finditer(text)]
    cjk_grams: list[str] = []
    for run in _CJK_RUN_RE.findall(text):
        n = len(run)
        for i in range(n):
            cjk_grams.append(run[i])
            if i + 2 <= n:
                cjk_grams.append(run[i : i + 2])
            if i + 3 <= n:
                cjk_grams.append(run[i : i + 3])
    return alnum_tokens, cjk_grams


class LocalDeterministicEmbeddingProvider:
    """Offline 1024-dim unit-normalized feature-hashing embedder tuned for Chinese CS exams."""

    def __init__(self, dim: int = 1024) -> None:
        self._dim = dim

    @property
    def dim(self) -> int:
        return self._dim

    def _hash_feature(self, feature: str) -> tuple[int, float]:
        digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
        val = int.from_bytes(digest[:4], "little")
        idx = val % self._dim
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        return idx, sign

    def _embed_one(self, text: str) -> list[float]:
        vec = [0.0] * self._dim
        if not text or not text.strip():
            return vec

        alnum_tokens, cjk_grams = extract_search_terms(text)
        weights: Counter[str] = Counter()

        for tok in alnum_tokens:
            weights[f"a:{tok}"] += 3.0
            if tok in _DOMAIN_SYNONYMS:
                for syn in _DOMAIN_SYNONYMS[tok]:
                    weights[f"s:{syn}"] += 1.2

        for gram in cjk_grams:
            length = len(gram)
            if length == 1:
                weights[f"c1:{gram}"] += 0.55
            elif length == 2:
                weights[f"c2:{gram}"] += 1.6
            else:
                weights[f"c3:{gram}"] += 1.9
            if gram in _DOMAIN_SYNONYMS:
                for syn in _DOMAIN_SYNONYMS[gram]:
                    weights[f"s:{syn}"] += 1.25

        # Also check multi-char domain triggers directly in lowercased text
        lower_text = text.lower()
        for key, syns in _DOMAIN_SYNONYMS.items():
            if len(key) >= 2 and key in lower_text:
                weights[f"k:{key}"] += 2.2
                for syn in syns:
                    weights[f"s:{syn}"] += 1.0

        for feat, raw_w in weights.items():
            idx, sign = self._hash_feature(feat)
            vec[idx] += sign * math.log1p(raw_w)

        norm = math.sqrt(sum(v * v for v in vec))
        if norm > 1e-12:
            inv = 1.0 / norm
            vec = [v * inv for v in vec]
        return vec

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_one(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed_one(text)


class OpenAICompatibleEmbeddingProvider:
    """OpenAI-compatible / DashScope embeddings API client."""

    def __init__(
        self,
        *,
        api_base: str,
        api_key: str,
        model: str,
        dim: int = 1024,
        timeout: float = 30.0,
    ) -> None:
        self.api_base = api_base.rstrip("/")
        self.api_key = api_key
        self.model = model
        self._dim = dim
        self.timeout = timeout

    @property
    def dim(self) -> int:
        return self._dim

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        url = f"{self.api_base}/embeddings"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        results: list[list[float]] = []
        batch_size = 24
        with httpx.Client(timeout=self.timeout) as client:
            for start in range(0, len(texts), batch_size):
                batch = [t[:4000] if t.strip() else " " for t in texts[start : start + batch_size]]
                payload: dict[str, object] = {
                    "model": self.model,
                    "input": batch,
                }
                if self._dim:
                    payload["dimensions"] = self._dim
                resp = client.post(url, headers=headers, json=payload)
                resp.raise_for_status()
                body = resp.json()
                data_sorted = sorted(body["data"], key=lambda x: x["index"])
                for item in data_sorted:
                    vec = [float(x) for x in item["embedding"]]
                    norm = math.sqrt(sum(v * v for v in vec))
                    if norm > 1e-12:
                        vec = [v / norm for v in vec]
                    results.append(vec)
        return results

    def embed_query(self, text: str) -> list[float]:
        return self.embed_texts([text])[0]


def cosine_similarity(a: list[float] | None, b: list[float] | None) -> float:
    """Compute cosine similarity between two dense vectors."""
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    return float(dot)


def build_embedding_provider(settings: ServerSettings) -> EmbeddingProvider:
    """Instantiate configured embedding provider, defaulting cleanly to offline local mode."""
    if (
        settings.embedding_provider in ("openai", "dashscope")
        and settings.embedding_api_base
        and settings.embedding_api_key
    ):
        return OpenAICompatibleEmbeddingProvider(
            api_base=settings.embedding_api_base,
            api_key=settings.embedding_api_key,
            model=settings.embedding_model,
            dim=settings.embedding_dim,
        )
    return LocalDeterministicEmbeddingProvider(dim=settings.embedding_dim)
