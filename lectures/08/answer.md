# 第8回 解答

## 演習

<!-- 終わらなかった STEP は、空欄のままでかまいません。 -->
<!--
  実行環境のメモ：Claude Code のクラウド環境で実行した。この環境には GEMINI_API_KEY がないため、
  段階0（テスト。LLM を呼ばない）までは実際に動かして表示を貼り、段階1（退行ケース。LLM を呼ぶ）は実行できていない（2026-12-14 に API キーを使って再実行したが、Gemini API が 402（前払いクレジット切れ）を返して段階1で止まった）。
  段階1を埋めるには、Codespaces で次のコマンドを実行して表示を貼る：
    uv run --with mlflow==3.18.0 python -m app.gate                          # STEP 1
    （app/agent.py の INSTRUCTIONS から「根拠ごとに「第N回・PDF p.N」を付ける。資料に記載された例…」の1行を消す）
    uv run --with mlflow==3.18.0 python -m app.gate --name 出典の指示なし ; echo $?   # STEP 2
    git restore app/agent.py
    uv run --with mlflow==3.18.0 python -m app.gate --name 元に戻した               # STEP 3
-->

- STEP 1〜3 の判定（合格／不合格）：段階0（テスト）は STEP 1〜3 のすべてで合格（40 passed）。段階1（退行ケース）は GEMINI_API_KEY がない環境のため未実行で、最終の合格／不合格はまだ出せていない。

STEP 1（変更なし）の表示：

```text
[条件] モデル gemini-3.5-flash-lite ／ 指示 b922c00126d0 ／ 評価セット data/eval/lec08_regression.jsonl v1 ／ コミット 077a87e
[段階0] テストを実行します（LLM を呼びません）
  40 passed in 3.30s
  ベースラインから変わったもの: 行動（ツール）（答えが変わりうるので、段階1で測る必要があります）
環境変数 GEMINI_API_KEY が見つかりません。
```

STEP 2（出典の指示を 1 行消した状態。`uv run pytest -q` も `40 passed in 3.66s`）：

```text
[条件] モデル gemini-3.5-flash-lite ／ 指示 f5b3ae3f5037 ／ 評価セット data/eval/lec08_regression.jsonl v1 ／ コミット 077a87e（未コミットの変更あり）
[段階0] テストを実行します（LLM を呼びません）
  40 passed in 3.09s
  ベースラインから変わったもの: 指示、行動（ツール）（答えが変わりうるので、段階1で測る必要があります）
[判定] 段階0は合格です（段階1は走らせていません）
```

STEP 3（`git restore app/agent.py` のあと）：

```text
[条件] モデル gemini-3.5-flash-lite ／ 指示 b922c00126d0 ／ 評価セット data/eval/lec08_regression.jsonl v1 ／ コミット 077a87e
[段階0] テストを実行します（LLM を呼びません）
  40 passed in 3.32s
  ベースラインから変わったもの: 行動（ツール）（答えが変わりうるので、段階1で測る必要があります）
[判定] 段階0は合格です（段階1は走らせていません）
```

- STEP 2 で不合格になった原因（run の比較とトレースから分かったこと）：段階1を走らせていないので、トレースでの確認はできていない。段階0の時点で分かったことは、STEP 1 と STEP 2 で条件の指紋が違うのは `instructions_sha`（b922c00126d0 → f5b3ae3f5037）だけで、テストは 40 件とも通ったこと。つまりこの変更はテストでは見つからず、指示が変わったことはゲートが気づくが、品質が落ちたかどうかは段階1で回答を作るまで分からない。STEP 3 で元に戻すと指紋はベースラインと同じ b922c00126d0 に戻った。
- 気づき・疑問：
  - 自分の fork では、ベースラインから「行動（ツール）」が変わったと毎回出る。第2・3回の宿題で `app/tools.py` に `make_quiz` などのツールを足したため、モデルに見えるツール一覧の指紋（`tools_sha`）が講師のベースライン（a56c8c139d05）と違うのが原因。指示を変えていなくても段階0だけでは「段階1を省ける」と言えない状態なので、自分の fork 用にベースラインを取り直す（`--save-baseline`）か、宿題で足したツールを別ブランチに分けるほうがよいと思った。
  - 指示を消すときに、`app/agent.py` には同じ「根拠ごとに「第N回・PDF p.N」を付ける」行が 4 か所（INSTRUCTIONS・TREE・GRAPH・HYBRID の各指示）ある。ゲートの `instructions_sha` は `INSTRUCTIONS` だけの指紋なので、他の 3 つを消しても「指示」の変化として出ない点は注意が要ると思った（確かめたのは指紋の計算のコードを読んだところまで）。

## 宿題

<!-- 基礎・実装・発展のどれか1つに取り組めば完了です。 -->

### 発展

- 取り組んだレベル：発展
- やったこと：
  1. `lectures/08/gate.yml` を `.github/workflows/gate.yml` として `lec08` ブランチに commit・push した（GitHub の画面ではなく git で push）。
  2. `lec08` から `lec08-gate-test` ブランチを作り、`app/agent.py` の `INSTRUCTIONS` から STEP 2 と同じ 1 行だけを消して push し、`lec08-gate-test` → `lec08` の PR（#14）を fork の中で作った。
  3. PR の画面のチェック（品質ゲート / gate）の結果を確かめた。
- 結果：
  - PR #14（出典の指示を消した変更）のチェックは **✓（success）** になり、止まらなかった。実行は約 17 秒。
  - Actions の注釈に `GEMINI_API_KEY が Actions の secret に登録されていないので、段階1は走らせていません` と出ていた。fork の Actions の secret に GEMINI_API_KEY を登録していないため、段階0（テスト）だけが走り、40 件とも通ったので ✓ になった。演習の STEP 2 と同じく、テストだけではこの変更を止められないことが CI でも確かめられた。
  - ✗ になることの確認は、secret の登録後に PR #14 の **Re-run jobs** で行う予定（未完了）。そのあと `git revert --no-edit HEAD` → push で ✓ に戻ることを確かめ、PR はマージせずに閉じる。
- 気づき・疑問：
  - API キーがないときに段階1を「飛ばして ✓」にする作りなので、secret の登録を忘れると、品質の落ちる変更も素通りする。本番で使うなら、キーがないときは警告ではなく ✗ にする（`exit 1`）ほうが安全だと思った。
  - `pull_request` で動く workflow は PR 側のブランチの `.github/workflows/gate.yml` を使う。変更する側が gate.yml や `data/eval/` を書き換えれば、ゲートを弱められる。これを防ぐには、(1) ブランチ保護（またはルールセット）で main への直接 push を禁止し、「品質ゲート / gate」を必須のステータスチェックにする、(2) `CODEOWNERS` に `/.github/workflows/`・`/data/eval/`・`/app/gate.py` の担当者を書き、ブランチ保護の「Require review from Code Owners」を有効にして、その人の承認なしにはマージできないようにする、が必要（GitHub の CODEOWNERS とブランチ保護のドキュメントで確認。このリポジトリでは設定まではしていない）。

### 基礎

- 取り組んだレベル：基礎
- やったこと：予備のモデル `gemini-3.1-flash-lite` でゲートを 3 回まわすコマンドを実行した（2026-12-14）。段階0までは進み、「ベースラインから変わったもの」に `モデル` が出ることは確かめた。段階1は、Gemini API が `402: Your prepayment credits are depleted`（前払いのクレジット切れ）を返して止まり、3 回分の測定はできていない。元のモデル（gemini-3.5-flash-lite）の STEP 1 も同じ 402 で止まったので、モデルの問題ではなく API キーのプロジェクトの請求設定の問題。

```text
[条件] モデル gemini-3.1-flash-lite ／ 指示 b922c00126d0 ／ 評価セット data/eval/lec08_regression.jsonl v1 ／ コミット 77f8ba7
[段階0] テストを実行します（LLM を呼びません）
  ベースラインから変わったもの: モデル、行動（ツール）（答えが変わりうるので、段階1で測る必要があります）
[段階1] 退行ケース 3 件で回答を作り、ルールで判定します（LLM を呼びます）
APIエラー（402）: ... Your prepayment credits are depleted. ...
```
<!-- Codespaces で次を実行し、[集計] の行と MLflow の値を貼る：
  AIE_MODEL=gemini-3.1-flash-lite uv run --with mlflow==3.18.0 python -m app.gate --repeat 3 --name 予備モデル
-->
- 結果：
- 気づき・疑問：比べる相手のベースライン（講師が gemini-3.5-flash-lite で 3 回まわした値）は、合格率 1.00・出典付与率 1.00・検索エラー 0・モデル応答 2.33 回・平均 2.59 秒・入力 31,980／出力 1,864 トークン。予備モデルがこれと同じ合格率・出典付与率を保ち、中央値・最大の時間が大きく悪化しなければ、切り替え先として使えると判断する予定。
