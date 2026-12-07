"""第5回: ページ単位のベクトル検索。"""

import argparse
import json
import math
import re
import sqlite3
from contextlib import contextmanager
from collections import defaultdict, deque
from pathlib import Path

from google import genai
from google.genai import types
from pydantic_ai.exceptions import ModelHTTPError
import sqlite_vec

from app.config import (
    EMBEDDING_DIMENSIONS, EMBEDDING_MAX_TOKENS, EMBEDDING_MODEL,
    RAG_DB, RAG_DOCUMENT_IDS, RAG_SOURCE, RAG_TOP_K, RAG_TREE, get_api_key,
    RAG_GRAPH, GRAPH_START_K, GRAPH_HOPS, GRAPH_MAX_RESULTS,
    HYBRID_SEED_K, HYBRID_MAX_CANDIDATES, HYBRID_READ_LIMIT,
)


def get_all_materials() -> str:
    """全資料を、講義・章・ページの情報付きで1つの文字列にまとめる。"""
    documents = json.loads(RAG_SOURCE.read_text(encoding="utf-8"))
    return "\n\n".join(
        f"資料: {document['id']} / {document['title']}\n"
        f"章: {section['section']}\n"
        f"ページ: PDF p.{page['page']} / {page['title']}\n{page['content']}"
        for document in documents
        for section in document["content"]
        for page in section["content"]
    )

def load_pages(source: Path = RAG_SOURCE) -> list[dict]:
    """資料→章→ページのJSONを、対象資料のページ一覧に変換する。"""
    documents = json.loads(source.read_text(encoding="utf-8"))
    pages = []
    for document in documents:
        if document["id"] not in RAG_DOCUMENT_IDS:
            continue
        for section in document["content"]:
            for page in section["content"]:
                pages.append({"page_id": page["id"], "document_id": document["id"],
                              "lecture": int(document["id"][3:5]), "document_title": document["title"],
                              "section": section["section"], "title": page["title"],
                              "page": page["page"], "content": page["content"]})
    return pages


def browse_tree(node_id: str | None = None) -> dict:
    """直下のページは先頭文、指定したページ自身は全文を返す。"""
    tree = json.loads(RAG_TREE.read_text(encoding="utf-8"))
    tree["children"] = [node for node in tree["children"] if node["id"] in RAG_DOCUMENT_IDS]
    node_id = node_id or tree["id"]
    pages = {page["page_id"]: page for page in load_pages(RAG_SOURCE)}

    def describe(node, full=False):
        info = {key: node[key] for key in ("id", "kind", "title")}
        if node["kind"] == "page":
            info.update({key: value for key, value in pages[node["id"]].items() if key != "page_id"})
            if not full:
                info["content"] = re.split(r"(?<=[。！？])|\n", info["content"].strip(), maxsplit=1)[0]
        return info

    remaining = [tree]
    while remaining:
        node = remaining.pop()
        if node["id"] == node_id:
            return {
                "node": describe(node, full=True),
                "children": [describe(child) for child in node.get("children", [])],
            }
        remaining.extend(node.get("children", []))
    raise ValueError("対象の目次ノードが見つかりません。")


def read_page(page_id: str) -> dict:
    """第1〜3回の本講義から、指定した1ページの本文と引用情報を返す。"""
    for page in load_pages(RAG_SOURCE):
        if page["page_id"] == page_id:
            return page
    raise ValueError("対象のページが見つかりません。")


def normalized_vector(values: list[float]) -> list[float]:
    """ベクトルの長さを1に揃える。"""
    norm = math.hypot(*values)
    if norm == 0:
        raise ValueError("埋め込みがゼロベクトルです。")
    return [value / norm for value in values]


def embed_text(text: str, task_type: str) -> list[float]:
    """Geminiで文章を埋め込む。入力上限を超えた場合は切り捨てず停止する。"""
    with genai.Client(api_key=get_api_key()) as client:
        count = client.models.count_tokens(model=EMBEDDING_MODEL, contents=text).total_tokens
        if count is None or count > EMBEDDING_MAX_TOKENS:
            raise ValueError(f"埋め込み入力が上限を超えるか計測不能です: {count} tokens。")
        response = client.models.embed_content(
            model=EMBEDDING_MODEL, contents=text,
            config=types.EmbedContentConfig(task_type=task_type, output_dimensionality=EMBEDDING_DIMENSIONS),
        )
    embedding = response.embeddings[0]
    if embedding.statistics and embedding.statistics.truncated:
        raise ValueError("埋め込みAPIが本文を切り捨てました。")
    return normalized_vector(embedding.values)


@contextmanager
def open_index(path: Path):
    """既存の検索DBを読み取り専用で開き、終了時に閉じる。"""
    if not path.is_file():
        raise FileNotFoundError("検索DBがありません。")
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        db.row_factory = sqlite3.Row
        db.enable_load_extension(True)
        sqlite_vec.load(db)
        db.enable_load_extension(False)
        yield db
    finally:
        db.close()


def search(query: str) -> list[dict]:
    """質問を埋め込み、近いページを最大RAG_TOP_K件返す。"""
    if not isinstance(query, str) or not query.strip():
        raise ValueError("検索語が空です。")
    with open_index(RAG_DB) as db:
        vector = embed_text(query.strip(), "RETRIEVAL_QUERY")
        rows = db.execute("""
            SELECT page_id, document_id, lecture, document_title, section, title, page, content,
                   vec_distance_cosine(embedding, ?) AS distance
            FROM chunks ORDER BY distance, page_id LIMIT ?
        """, (sqlite_vec.serialize_float32(vector), RAG_TOP_K))
        return [dict(row) for row in rows]


def search_graph(query: str) -> dict:
    """ベクトル検索を入口に、前後ページと共通用語で候補を広げる。"""
    pages = {page["page_id"]: page for page in load_pages(RAG_SOURCE)}
    graph = json.loads(RAG_GRAPH.read_text(encoding="utf-8"))
    nodes = {node["id"]: node for node in graph["nodes"]
             if node["kind"] == "term" or node["id"] in pages}
    adjacent = defaultdict(set)
    for edge in graph["edges"]:
        a, b = edge["source"], edge["target"]
        if edge["relation"] in ("next_page", "mentions") and a in nodes and b in nodes:
            adjacent[a].add(b)
            adjacent[b].add(a)

    seeds = [hit for hit in search(query) if hit["page_id"] in pages][:min(GRAPH_START_K, GRAPH_MAX_RESULTS)]
    seed_ids = {seed["page_id"] for seed in seeds}
    results, candidates = [], {}
    for rank, seed in enumerate(seeds):
        root = seed["page_id"]
        results.append({**pages[root], "distance": seed["distance"], "hops": 0,
                        "path": [{"id": root, "title": pages[root]["title"]}]})
        queue = deque([(root, [root])])
        visited = {root}
        while queue:
            current, path = queue.popleft()
            if len(path) - 1 >= GRAPH_HOPS:
                continue
            # 同じ深さなら、接続先が少ない用語からたどる。
            neighbors = sorted(adjacent[current], key=lambda n: (len(adjacent[n]), n))
            for neighbor in neighbors:
                if neighbor in visited:
                    continue
                visited.add(neighbor)
                route = path + [neighbor]
                queue.append((neighbor, route))
                if neighbor not in pages or neighbor in seed_ids:
                    continue
                frequency = max((len(adjacent[n]) for n in route if nodes[n]["kind"] == "term"), default=0)
                priority = (len(route) - 1, frequency, rank, neighbor)
                candidate = {**pages[neighbor], "hops": len(route) - 1,
                             "path": [{"id": n, "title": nodes[n]["title"]} for n in route]}
                if neighbor not in candidates or priority < candidates[neighbor][0]:
                    candidates[neighbor] = (priority, candidate)
    expanded = [candidate for _, candidate in sorted(candidates.values())]
    return {"seeds": results, "expanded": expanded[:max(0, GRAPH_MAX_RESULTS - len(results))],
            "max_hops": GRAPH_HOPS}



# ---------------------------------------------------------------------------
# 第5回 宿題（発展）: Hybrid 取得
#
# 既存のGraphは、入口ページから「共通用語」を2 hopたどる。用語が「AIエージェント」
# 「ツール」のような多くのページに出るものでも同じように広がり、質問と関係の薄い
# ページの本文が最大10件そのまま返る。そこで次の3点を変える。
#   1. 用語の重み: 質問文に出てくる用語を優先し、多くのページに出る用語は IDF で弱める
#   2. Treeの章: 入口と同じ章（tree.json の section）の近いページを候補に足す
#   3. 返し方: 入口だけ全文、追加候補は章名と先頭文だけ返し、必要なページを
#      read_pages で読ませる（Treeの「目次→本文」の読み方を借りる）
# ---------------------------------------------------------------------------


def _normalize_text(text: str) -> str:
    return re.sub(r"[\s　]+", "", text).casefold()


def _first_sentence(text: str) -> str:
    return re.split(r"(?<=[。！？])|\n", text.strip(), maxsplit=1)[0]


def load_page_sections() -> dict[str, dict]:
    """tree.json から、ページID → 所属する章（section）のIDとタイトル を作る。"""
    tree = json.loads(RAG_TREE.read_text(encoding="utf-8"))
    sections = {}

    def walk(node, section):
        if node["kind"] == "section":
            section = {"id": node["id"], "title": node["title"]}
        if node["kind"] == "page":
            # 章に属さないページ（表紙・アジェンダなど）は、そのページだけの章として扱う
            sections[node["id"]] = section or {"id": node["id"], "title": node["title"]}
        for child in node.get("children", []):
            walk(child, section if node["kind"] != "document" else None)

    walk(tree, None)
    return sections


def load_term_index(page_ids: set[str]) -> tuple[dict, dict, dict]:
    """graph.json から、用語ノード・ページ→用語・用語→ページ を作る（対象資料のページだけ）。"""
    graph = json.loads(RAG_GRAPH.read_text(encoding="utf-8"))
    terms = {node["id"]: node for node in graph["nodes"] if node["kind"] == "term"}
    page_terms, term_pages = defaultdict(set), defaultdict(set)
    for edge in graph["edges"]:
        if edge["relation"] == "mentions" and edge["source"] in page_ids and edge["target"] in terms:
            page_terms[edge["source"]].add(edge["target"])
            term_pages[edge["target"]].add(edge["source"])
    return terms, page_terms, term_pages


def match_query_terms(query: str, terms: dict) -> set[str]:
    """質問文に、用語のタイトルか別名がそのまま含まれる用語IDを返す（APIは使わない）。"""
    q = _normalize_text(query)
    found = set()
    for term_id, node in terms.items():
        names = [node["title"], *node.get("aliases", [])]
        # 括弧書きを除いた名前（例: 「LLM（大規模言語モデル）」→「LLM」）も使う
        names += [re.sub(r"[（(].*?[）)]", "", name) for name in names]
        if any(len(n) >= 2 and _normalize_text(n) in q for n in names):
            found.add(term_id)
    return found


RARE_TERM_PAGES = 5


def rank_hybrid_candidates(seeds: list[dict], query: str, pages: dict) -> tuple[list[dict], list[str]]:
    """入口ページから、章の近さと用語の重みで追加候補に点数を付ける。"""
    sections = load_page_sections()
    terms, page_terms, term_pages = load_term_index(set(pages))
    query_terms = match_query_terms(query, terms)
    n_pages = len(pages)
    idf = {t: math.log((n_pages + 1) / (len(ps) + 1)) for t, ps in term_pages.items()}
    seed_ids = {seed["page_id"] for seed in seeds}

    scores = defaultdict(float)
    reasons = defaultdict(list)

    def add(page_id, score, reason):
        if page_id in seed_ids or page_id not in pages or score <= 0:
            return
        scores[page_id] += score
        if reason not in reasons[page_id]:
            reasons[page_id].append(reason)

    for rank, seed in enumerate(seeds):
        weight = 1 / (1 + rank)  # 上位の入口ほど強く
        seed_page = pages[seed["page_id"]]
        seed_section = sections.get(seed["page_id"], {})
        # (1) Tree: 同じ章で、ページ番号が近いほど高い
        for page_id, page in pages.items():
            if page["document_id"] != seed_page["document_id"]:
                continue
            if sections.get(page_id, {}).get("id") != seed_section.get("id"):
                continue
            gap = abs(page["page"] - seed_page["page"])
            if gap:
                add(page_id, weight * 1.0 / gap, f"同じ章「{seed_section.get('title', '')}」")
        # (2) Graph: 入口と共通の用語。質問に出た用語はIDFで重み付けしてたどる。
        #     質問に出ない用語は、ごく少数のページにしか出ない用語（RARE_TERM_PAGES以下）だけ弱くたどる。
        #     「AIエージェント」（約100ページ）のようなハブ用語で無関係なページが増えるのを防ぐ。
        for term in page_terms[seed["page_id"]]:
            if term in query_terms:
                factor = 1.0
            elif len(term_pages[term]) <= RARE_TERM_PAGES:
                factor = 0.3
            else:
                continue
            for page_id in term_pages[term]:
                add(page_id, weight * factor * idf[term], f"共通用語「{terms[term]['title']}」")
    # (3) 質問に出た用語を含むページは、入口と共通でなくても候補にする（別の章・回へ渡る）。
    #     ページの見出しにその用語があれば、そのページの主題とみなして加点する（Treeの見出しの考え方）。
    for term in query_terms:
        names = [_normalize_text(n) for n in [terms[term]["title"], *terms[term].get("aliases", [])]]
        for page_id in term_pages[term]:
            add(page_id, 0.5 * idf[term], f"質問の用語「{terms[term]['title']}」")
            if any(n and n in _normalize_text(pages[page_id]["title"]) for n in names):
                add(page_id, 1.0 * idf[term], f"見出しに「{terms[term]['title']}」")

    ranked = sorted(scores, key=lambda pid: (-scores[pid], pid))
    candidates = [{
        "page_id": pid,
        "lecture": pages[pid]["lecture"], "page": pages[pid]["page"],
        "section": sections.get(pid, {}).get("title", pages[pid]["section"]),
        "title": pages[pid]["title"],
        "first_sentence": _first_sentence(pages[pid]["content"]),
        "score": round(scores[pid], 3),
        "reasons": reasons[pid][:3],
    } for pid in ranked[:HYBRID_MAX_CANDIDATES]]
    return candidates, sorted(terms[t]["title"] for t in query_terms)


def search_hybrid(query: str) -> dict:
    """ベクトル検索の上位を入口に、章と用語で候補を広げる。入口は全文、候補は先頭文だけ返す。"""
    pages = {page["page_id"]: page for page in load_pages(RAG_SOURCE)}
    hits = [hit for hit in search(query) if hit["page_id"] in pages]
    seeds = hits[:HYBRID_SEED_K]
    candidates, query_terms = rank_hybrid_candidates(seeds, query, pages)
    return {
        "seeds": [{**pages[s["page_id"]], "distance": s["distance"]} for s in seeds],
        "candidates": candidates,
        "query_terms": query_terms,
    }


def read_pages(page_ids: list[str]) -> dict:
    """指定したページ（最大HYBRID_READ_LIMIT件）の本文と引用情報を返す。"""
    pages = {page["page_id"]: page for page in load_pages(RAG_SOURCE)}
    if not page_ids:
        raise ValueError("ページIDを1つ以上指定してください。")
    unique = list(dict.fromkeys(page_ids))[:HYBRID_READ_LIMIT]
    return {
        "pages": [pages[pid] for pid in unique if pid in pages],
        "not_found": [pid for pid in unique if pid not in pages],
    }


def run_full_context(agent, question: str, model, instructions: str, prompt_template: str):
    """全資料を一括投入し、検索ツールを使わずに回答する。"""
    prompt = prompt_template.format(materials=get_all_materials(), question=question)
    print(f"[full-context] 入力{len(prompt):,}文字")
    try:
        with agent.override(tools=[], instructions=instructions):
            return agent.run_sync(prompt, model=model)
    except ModelHTTPError as e:
        print(f"[full-context] APIエラー HTTP {e.status_code}: {e.body}")
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="エージェントを使わず、講義資料の検索だけを実行する")
    parser.add_argument("query", help="調べたい内容")
    parser.add_argument("--hybrid", action="store_true", help="第5回 発展: Hybrid取得の入口と候補を表示する")
    args = parser.parse_args()
    if args.hybrid:
        print(json.dumps(search_hybrid(args.query), ensure_ascii=False, indent=2))
        raise SystemExit(0)
    for i, result in enumerate(search(args.query), 1):
        print(f"\n{'=' * 60}\n検索結果 {i}\n{'=' * 60}")
        print(f"講義: {result['document_title']}")
        print(f"章: {result['section']}")
        print(f"タイトル: {result['title']}")
        print(f"ページ: {result['page']}")
        print(f"\n{result['content']}")
