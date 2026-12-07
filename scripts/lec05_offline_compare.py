"""第5回 宿題（発展）: GraphとHybridの「取得段階」をAPIキーなしで比べる。

本番のベクトル検索は質問の埋め込みにGemini APIを使うため、ここでは代わりに
文字2-gramの簡易スコア（BM25風）で入口ページを決め、同じ入口から
既存の search_graph と search_hybrid がどのページを返すかを比べる。
回答の正しさ・時間・トークン数は分からないので、それらは app.agent で実測すること。

    uv run python -m scripts.lec05_offline_compare
"""

import math
import re
from collections import Counter
from unittest import mock

from app import retrieval

QUESTIONS = [
    ("第2回の説明では、LoRAは何を固定し何を学習しますか？ QLoRAは何を加えますか？",
     {"lec02-main-p052"}),
    ("第3回の例では、コンパクションとセッションをまたぐメモリはどう違いますか。日々のメモはすべて長期メモリに入りますか",
     {"lec03-main-p013", "lec03-main-p039", "lec03-main-p040"}),
]


def bigrams(text: str) -> list[str]:
    text = re.sub(r"[\s　、。！？「」（）()・/：:]+", "", text).casefold()
    return [text[i:i + 2] for i in range(len(text) - 1)]


def lexical_search(pages: list[dict], query: str, k: int) -> list[dict]:
    docs = {p["page_id"]: Counter(bigrams(p["title"] + p["content"])) for p in pages}
    df = Counter(g for c in docs.values() for g in c)
    avg = sum(sum(c.values()) for c in docs.values()) / len(docs)
    q = set(bigrams(query))
    scores = {}
    for pid, c in docs.items():
        length = sum(c.values())
        s = 0.0
        for g in q:
            if g in c:
                idf = math.log((len(docs) - df[g] + 0.5) / (df[g] + 0.5) + 1)
                s += idf * c[g] * 2.2 / (c[g] + 1.2 * (0.25 + 0.75 * length / avg))
        scores[pid] = s
    by_id = {p["page_id"]: p for p in pages}
    ranked = sorted(scores, key=lambda pid: -scores[pid])[:k]
    return [{**by_id[pid], "distance": round(1 / (1 + scores[pid]), 4)} for pid in ranked]


def label(page_id: str) -> str:
    return f"第{int(page_id[3:5])}回 p.{int(page_id.split('-p')[-1])}"


def main() -> None:
    pages = retrieval.load_pages()
    for question, evidence in QUESTIONS:
        seeds = lexical_search(pages, question, retrieval.RAG_TOP_K)
        with mock.patch.object(retrieval, "search", lambda _q, seeds=seeds: seeds):
            graph = retrieval.search_graph(question)
            hybrid = retrieval.search_hybrid(question)
        graph_ids = [p["page_id"] for p in graph["seeds"] + graph["expanded"]]
        graph_chars = sum(len(p["content"]) for p in graph["seeds"] + graph["expanded"])
        seed_ids = [p["page_id"] for p in hybrid["seeds"]]
        cand_ids = [c["page_id"] for c in hybrid["candidates"]]
        hybrid_chars = sum(len(p["content"]) for p in hybrid["seeds"]) + sum(
            len(c["first_sentence"]) for c in hybrid["candidates"])
        print("=" * 70)
        print(question)
        print("根拠ページ:", ", ".join(label(p) for p in sorted(evidence)))
        print("入口（簡易検索の上位）:", ", ".join(label(s["page_id"]) for s in seeds))
        print(f"[Graph ] 全文で返す {len(graph_ids)}件 / 本文 {graph_chars:,}文字")
        print("         ", ", ".join(label(p) for p in graph_ids))
        print("          根拠を含む:", ", ".join(label(p) for p in graph_ids if p in evidence) or "なし")
        print(f"[Hybrid] 全文 {len(seed_ids)}件＋先頭文 {len(cand_ids)}件 / {hybrid_chars:,}文字"
              f"（質問の用語: {', '.join(hybrid['query_terms']) or 'なし'}）")
        print("          入口:", ", ".join(label(p) for p in seed_ids))
        for c in hybrid["candidates"]:
            mark = " ★根拠" if c["page_id"] in evidence else ""
            print(f"          候補 {label(c['page_id'])} score={c['score']} {'/'.join(c['reasons'])}{mark}")
        reach = [p for p in seed_ids + cand_ids if p in evidence]
        print("          根拠を含む:", ", ".join(label(p) for p in reach) or "なし")


if __name__ == "__main__":
    main()
