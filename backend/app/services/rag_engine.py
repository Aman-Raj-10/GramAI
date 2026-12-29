from __future__ import annotations

import math
import re
from collections import Counter
from typing import Dict, List, Optional, Tuple

from app.models import RetrievedChunk, Scheme
from app.services.knowledge_base import KnowledgeBase, get_knowledge_base

# Keeps Latin letters, digits, Devanagari (\u0900-\u097F), and Gujarati (\u0A80-\u0AFF)
_TOKEN_RE = re.compile(r"[a-zA-Z0-9\u0900-\u097F\u0A80-\u0AFF]+")

_STOPWORDS = {
    "the", "is", "are", "for", "and", "or", "to", "of", "in", "on", "a", "an", "my",
    "me", "i", "we", "our", "how", "what", "which", "can", "get", "about", "tell",
    "please", "scheme", "yojana", "government", "govt", "want", "need", "help", "apply",
    "है", "हैं", "का", "की", "के", "में", "से", "को", "मुझे", "मेरा", "मेरी", "क्या", "कैसे", "और", "योजना", "सरकारी", "बताओ", "चाहिए",
    "છે", "ના", "ની", "નું", "માં", "થી", "ને", "મને", "મારા", "મારી", "શું", "કેવી", "અને", "યોજના", "સરકારી", "કહો", "જોઈએ",
}


def tokenize(text: str) -> List[str]:
    tokens = [t.lower() for t in _TOKEN_RE.findall(text or "")]
    filtered = [t for t in tokens if len(t) > 1 and t not in _STOPWORDS]
    return filtered or tokens


def char_ngrams(text: str, n: int = 3) -> List[str]:
    cleaned = re.sub(r"\s+", " ", (text or "").lower()).strip()
    if len(cleaned) < n:
        return [cleaned] if cleaned else []
    return [cleaned[i : i + n] for i in range(len(cleaned) - n + 1)]


class HybridRAGEngine:
    """
    Lightweight, zero-C-dependency multilingual RAG retriever combining:
    - Okapi BM25 over word tokens (en/hi/gu + keywords)
    - Cosine similarity over character 3-gram TF-IDF (resilient to typos & Indic morphology)
    """

    def __init__(self, kb: Optional[KnowledgeBase] = None) -> None:
        self.kb = kb or get_knowledge_base()
        self._schemes: List[Scheme] = []
        self._doc_tokens: List[List[str]] = []
        self._doc_tf: List[Counter] = []
        self._idf_bm25: Dict[str, float] = {}
        self._avgdl: float = 1.0
        self._tfidf_vecs: List[Dict[str, float]] = []
        self._idf_ngram: Dict[str, float] = {}
        self.build_index()

    @staticmethod
    def _scheme_to_index_text(scheme: Scheme) -> str:
        parts = [
            scheme.id.replace("-", " "),
            scheme.short_name,
            scheme.category,
            scheme.name.en, scheme.name.hi, scheme.name.gu,
            scheme.summary.en, scheme.summary.hi, scheme.summary.gu,
            " ".join(scheme.benefits.en + scheme.benefits.hi + scheme.benefits.gu),
            " ".join(scheme.eligibility_summary.en + scheme.eligibility_summary.hi + scheme.eligibility_summary.gu),
            " ".join(scheme.documents.en + scheme.documents.hi + scheme.documents.gu),
            " ".join(scheme.keywords),
            scheme.source.portal_name,
            " ".join(scheme.states),
        ]
        # Repeat short_name and keywords to boost exact intent matching
        parts.extend([scheme.short_name, " ".join(scheme.keywords)])
        return " ".join(parts)

    def build_index(self) -> None:
        self._schemes = self.kb.all()
        n_docs = len(self._schemes)
        if n_docs == 0:
            return

        doc_texts = [self._scheme_to_index_text(s) for s in self._schemes]
        self._doc_tokens = [tokenize(t) for t in doc_texts]
        self._doc_tf = [Counter(toks) for toks in self._doc_tokens]
        self._avgdl = sum(len(t) for t in self._doc_tokens) / n_docs

        # BM25 IDF
        df_tok: Counter = Counter()
        for tf in self._doc_tf:
            for term in tf:
                df_tok[term] += 1
        self._idf_bm25 = {
            term: math.log(1.0 + (n_docs - freq + 0.5) / (freq + 0.5))
            for term, freq in df_tok.items()
        }

        # Character 3-gram TF-IDF vectors
        doc_ngrams = [Counter(char_ngrams(t, 3)) for t in doc_texts]
        df_ng: Counter = Counter()
        for cnt in doc_ngrams:
            for ng in cnt:
                df_ng[ng] += 1
        self._idf_ngram = {
            ng: math.log((1.0 + n_docs) / (1.0 + freq)) + 1.0
            for ng, freq in df_ng.items()
        }

        self._tfidf_vecs = []
        for cnt in doc_ngrams:
            vec: Dict[str, float] = {}
            norm_sq = 0.0
            for ng, freq in cnt.items():
                w = (1.0 + math.log(freq)) * self._idf_ngram[ng]
                vec[ng] = w
                norm_sq += w * w
            norm = math.sqrt(norm_sq) or 1.0
            for ng in vec:
                vec[ng] /= norm
            self._tfidf_vecs.append(vec)

    def _bm25_scores(self, query: str, k1: float = 1.5, b: float = 0.75) -> List[float]:
        q_tokens = tokenize(query)
        scores = [0.0] * len(self._schemes)
        for i, tf in enumerate(self._doc_tf):
            dl = len(self._doc_tokens[i]) or 1
            s = 0.0
            for qt in q_tokens:
                freq = tf.get(qt, 0)
                if freq == 0:
                    continue
                idf = self._idf_bm25.get(qt, 0.0)
                denom = freq + k1 * (1.0 - b + b * dl / self._avgdl)
                s += idf * (freq * (k1 + 1.0)) / denom
            scores[i] = s
        return scores

    def _tfidf_scores(self, query: str) -> List[float]:
        q_cnt = Counter(char_ngrams(query, 3))
        if not q_cnt:
            return [0.0] * len(self._schemes)
        q_vec: Dict[str, float] = {}
        norm_sq = 0.0
        for ng, freq in q_cnt.items():
            idf = self._idf_ngram.get(ng)
            if idf is None:
                continue
            w = (1.0 + math.log(freq)) * idf
            q_vec[ng] = w
            norm_sq += w * w
        norm = math.sqrt(norm_sq) or 1.0
        for ng in q_vec:
            q_vec[ng] /= norm

        scores: List[float] = []
        for d_vec in self._tfidf_vecs:
            dot = sum(w * d_vec.get(ng, 0.0) for ng, w in q_vec.items())
            scores.append(dot)
        return scores

    def search(
        self,
        query: str,
        language: str = "en",
        top_k: int = 5,
        category: Optional[str] = None,
        state: Optional[str] = None,
    ) -> List[RetrievedChunk]:
        if not self._schemes or not query.strip():
            return []

        bm25_raw = self._bm25_scores(query)
        tfidf_raw = self._tfidf_scores(query)

        max_bm25 = max(bm25_raw) or 1.0
        max_tfidf = max(tfidf_raw) or 1.0

        ranked: List[Tuple[float, float, float, Scheme]] = []
        for i, scheme in enumerate(self._schemes):
            if category and scheme.category.lower() != category.strip().lower():
                continue
            if state and scheme.states and not any(
                st.lower() == state.strip().lower() for st in scheme.states
            ):
                continue

            b_norm = bm25_raw[i] / max_bm25 if max_bm25 > 0 else 0.0
            t_norm = tfidf_raw[i] / max_tfidf if max_tfidf > 0 else 0.0
            combined = 0.65 * b_norm + 0.35 * t_norm
            if combined > 0.05 or bm25_raw[i] > 0:
                ranked.append((combined, bm25_raw[i], tfidf_raw[i], scheme))

        ranked.sort(key=lambda x: x[0], reverse=True)
        results: List[RetrievedChunk] = []
        for combined, b_score, t_score, s in ranked[:top_k]:
            results.append(
                RetrievedChunk(
                    scheme_id=s.id,
                    short_name=s.short_name,
                    name=s.name.get(language),
                    score=round(combined, 4),
                    bm25_score=round(b_score, 4),
                    tfidf_score=round(t_score, 4),
                    snippet=s.summary.get(language),
                    portal_url=s.source.portal_url,
                    helplines=s.source.helplines,
                )
            )
        return results


_rag_instance: Optional[HybridRAGEngine] = None


def get_rag_engine() -> HybridRAGEngine:
    global _rag_instance
    if _rag_instance is None:
        _rag_instance = HybridRAGEngine()
    return _rag_instance
