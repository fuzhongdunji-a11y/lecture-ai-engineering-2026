# 第6回 解答

## 演習

<!-- [tool call] の行は、表示された行をそのまま貼り付けてください。終わらなかった STEP は、空欄のままでかまいません。 -->

- STEP 1 のツールの名前：glossary_search_glossary（`app.agent --list-tools` は search_materials・make_quiz の2個、`app.mcp_agent --list-tools` は glossary_search_glossary の1個）
- STEP 2 の [tool call]：glossary_search_glossary({'query': '3レベル'})
- STEP 3 の [tool call]：fetch_fetch({'url': 'https://raw.githubusercontent.com/modelcontextprotocol/modelcontextprotocol/main/README.md', 'max_length': 3000})
- STEP 4 の [tool call]：aws_aws___search_documentation({'search_phrase': 'Amazon S3 versioning overview', 'topics': ['general']})
- 気づき・疑問：
  - STEP 2 は `[usage]` のモデル応答が2回（1回目でツールを呼び、2回目で答える）で、第3回の直接呼び出しと同じ流れだった
  - STEP 3 は、実行した環境（プロキシ経由）から modelcontextprotocol.io に接続できず、fetch が robots.txt を取得できないエラーになった（`Failed to fetch robots.txt ... due to a connection issue`）。そこで MCP の公式リポジトリの README（raw.githubusercontent.com）を同じ質問で要約させた。また、fetch サーバーは環境変数のプロキシ設定を使わないようで、`--proxy-url` を付けて起動する必要があった（この指定はその場だけで、`app/mcp_servers.json` には入れていない）
  - fetch が失敗したとき、エラーはモデルに返されて1回再試行し、それでも失敗するとエージェント全体が `exceeded max retries count of 1` で止まった。外部のサーバーに頼ると、ネットワークの都合でも答えられなくなる
  - STEP 4 で、aws を足すとツールが一気に5個増え（計7個）、ツール名は `aws_aws___search_documentation` のように「サーバー名_」＋元の名前（`aws___…`）になった。サーバー側の名前にすでに `aws___` が付いているので、接頭辞が二重になっている

## 宿題

<!-- 基礎・実装・発展のどれか1つに取り組めば完了です。 -->

- 取り組んだレベル：**発展**（Claude Code の MCP サーバー設定を調べ、`app/mcp_servers.json` と比べた）
- 調べた日：2026-12-07（Claude Code v2.1.337 で確認）
- 参照した公式ドキュメント：
  - https://code.claude.com/docs/en/mcp （Claude Code「Connect Claude Code to tools via MCP」）
  - https://code.claude.com/docs/ja/mcp （同じページの日本語版）

## やったこと

1. 公式ドキュメントで「設定を書く場所」「コマンドで起動する書き方」「URL で接続する書き方」「有効になる範囲」の4点を調べた
2. 演習 STEP 4 の `app/mcp_servers.json`（glossary・fetch・aws の3つ）を、そのまま Claude Code のプロジェクト設定 `.mcp.json` として置き、`claude mcp list` で読めるかを確かめた（作業用のコピーで実施。リポジトリには `.mcp.json` を置いていない）
3. `claude mcp add` で同じサーバーを登録し、Claude Code がどんな JSON を書き出すかを確かめた
4. 逆に、Claude Code 形式（`"type"` 付き）の JSON を `app/mcp_servers.json` に入れて、演習のエージェントで動くかを確かめた

## 結果

### 4つの観点での比較

| 調べること | 演習（`app/mcp_servers.json` + `app/mcp_agent.py`） | Claude Code |
|---|---|---|
| 設定を書く場所 | `app/mcp_servers.json` の1つだけ（`app/mcp_agent.py` の `MCP_CONFIG` で固定） | スコープで3か所に分かれる。**project**：リポジトリ直下の `.mcp.json`／**local**（既定）と **user**：`~/.claude.json`（local はその中の `projects["<パス>"].mcpServers`）。ファイルを手で書くほか、`claude mcp add` / `claude mcp add-json` コマンドで登録できる |
| コマンドで起動する書き方 | `"command"` と `"args"`（`"env"` も可） | 同じ `"command"` / `"args"` / `"env"`。`"type": "stdio"` は省略可。コマンドでは `claude mcp add <名前> -- uv run python -m app.mcp_server`（`--` より後ろがサーバーのコマンド） |
| URL で接続する書き方 | `"url"` だけ（`"url"` があれば Streamable HTTP として接続） | `"type": "http"` と `"url"` の**両方が必要**。コマンドでは `claude mcp add --transport http <名前> <URL>`。`"headers"` で認証ヘッダー、OAuth も設定できる。SSE（`"type": "sse"`）は非推奨 |
| 有効になる範囲 | このリポジトリの演習エージェントだけ | local：自分だけ・このプロジェクトだけ／project：`.mcp.json` をコミットすれば、リポジトリを使う全員／user：自分の全プロジェクト。同じ名前が複数にあれば local → project → user の順で優先（項目は混ぜずに、優先の1つを丸ごと使う） |

ほかに違った点：

- **ツール名**：演習は `サーバー名_ツール名`（例：`glossary_search_glossary`）。Claude Code は `mcp__サーバー名__ツール名` の形で、権限ルールやフックではこの名前で指定する
- **承認**：Claude Code は、リポジトリの `.mcp.json` に書かれたサーバーを、対話モードでは使う前に利用者に承認を求める（`claude mcp list` でも `⏸ Pending approval` と出た）。演習のエージェントは、設定ファイルに書いてあれば確認なしに起動する
- **環境変数**：Claude Code の `.mcp.json` は `${VAR}` や `${VAR:-既定値}` を展開できるので、APIキーをファイルに書かずに共有できる。演習の `read_config()` は展開しない
- **タイムアウト**：Claude Code は `MCP_TIMEOUT`（起動）や `"timeout"`（ツール実行、ミリ秒）を設定できる

### 実際に試した結果

**(1) 演習の設定をそのまま `.mcp.json` にした場合** — `aws` だけが読み込まれなかった。

```text
$ claude mcp list
glossary: uv run python -m app.mcp_server - ⏸ Pending approval (run `claude` to approve)
fetch: uvx mcp-server-fetch==2026.11.11 --no-readability-js - ⏸ Pending approval (run `claude` to approve)
[Has warnings] Project config (shared via .mcp.json)
 └ [Warning] [aws] mcpServers.aws: Skipped — MCP server "aws" has a "url" but no "type"; add "type": "http" (or "sse" / "ws") to this entry
```

`command` 型の glossary・fetch はそのまま読めた。`url` だけの aws は、Claude Code では「type がない＝stdio」と扱われるため、設定の誤りとしてスキップされる。

**(2) `"aws": {"type": "http", "url": "https://knowledge-mcp.global.api.aws"}` に直した場合** — 3つとも認識された。

```text
aws: https://knowledge-mcp.global.api.aws (HTTP) - ⏸ Pending approval (run `claude` to approve)
```

**(3) `claude mcp add --scope project` で登録した場合**に書き出された `.mcp.json`：

```json
{
  "mcpServers": {
    "aws": { "type": "http", "url": "https://knowledge-mcp.global.api.aws" },
    "glossary": { "type": "stdio", "command": "uv", "args": ["run", "python", "-m", "app.mcp_server"], "env": {} }
  }
}
```

`--scope` を付けない（local）と、リポジトリには何も書かれず、`~/.claude.json` の `projects["/そのディレクトリ"].mcpServers` に入った。

**(4) 逆向き：(2) の `"type"` 付き JSON を `app/mcp_servers.json` に入れた場合** — 演習のエージェントは `"type"` を無視するので、そのまま動いた。

```text
$ uv run python -m app.mcp_agent --list-tools
[server] glossary: コマンドで起動（uv run python -m app.mcp_server）
[server] fetch: コマンドで起動（uvx mcp-server-fetch==2026.11.11 --no-readability-js）
[server] aws: URL に接続（https://knowledge-mcp.global.api.aws）
モデルに見えているツール: 7 個
```

同じ設定で質問もした（Gemini、`--trace`）：

```text
[tool call]   aws_aws___search_documentation({'search_phrase': 'Amazon S3 versioning overview', 'topics': ['general']})
[usage] 入力 6,457 tokens / 出力 112 tokens / モデル応答 2 回
```

→ **`"type"` を明示しておけば、同じ JSON を演習のエージェントと Claude Code の両方で使える**。

## 気づき・疑問

- `"mcpServers"` という形は同じでも、`url` の扱いが違った。演習は「`url` があれば HTTP」と中身から推測するが、Claude Code は `type` で明示させ、ないものは stdio とみなす。推測しない分、間違いがエラーとして見える
- Claude Code は「どこに書いたか」で共有される範囲が決まる。`.mcp.json` はコミットすれば全員に配られるので、他人が足したサーバーが勝手に起動しないよう承認を挟んでいる。演習の補足「足す前に、信頼できるか・リスクを確認する」を、ツール側が仕組みで支えていると感じた
- 疑問：演習の `app/mcp_servers.json` もリポジトリにコミットされて共有される。演習エージェントにも、初めて見るサーバーを起動する前に確認する仕組みがあった方が安全ではないか
