# 第7回 解答

## 演習

<!-- アカウント ID・メールアドレス・トークン・パスワード・画面の URL は書かないでください。`aws sts get-caller-identity` の `Arn` にはメールアドレスが含まれるので貼りません。plan は、problem.md の STEP 3 の手順 5 のコマンド（`terraform show -no-color day7.tfplan | sed ...`）の結果から貼ります。終わらなかった STEP は、空欄のままでかまいません。 -->

- STEP 3 の plan の最後の行：
- STEP 3 の plan のうち、`aws_lambda_function.chat` のブロック（`# aws_lambda_function.chat will be created` の行から、対応する `}` まで）：

```text

```

- STEP 4 の apply の最後の行：
- STEP 4 の `cloudfront_distribution_id`：
- STEP 5 のログイン前の API の結果（`curl` の 1 行目）：
- STEP 5 の Lambda のログ（STEP 5 の手順 7 のコマンドで表示された行）：

```text

```

- 気づき・疑問：

## 宿題

<!-- 基礎・実装・発展1・発展2の順に進め、できたところまで書いて提出します。 -->

- どこまで進んだか：発展1 / 発展2（コードと設定まで。AWS への apply が必要な記録は空欄）
- やったこと：
  - 発展1：`simplechat/lambda/index.py` の LLM 呼び出しを Bedrock から Gemini API（`gemini-3.5-flash-lite`）に書き換え、`lambda.tf` に Secrets Manager のシークレットを読む権限と ARN の環境変数を追加した（コミット「第7回 発展1: …」）。Gemini API は実際に呼び出し、Lambda の `lambda_handler` も手元で（Secrets Manager だけ差し替えて）実行して確かめた。記録を書いたあと、手順どおり `git restore --source=<発展1 の前> …` で元に戻した（コミット「第7回 発展1 を元に戻す」）
  - 発展2：problem.md の 2-1 の手順 1 の 4 か所（`publish = true`、`lambda_alias.tf`、`variables.tf`・`outputs.tf`、`api_gateway.tf`）を変更した。AWS に触らずに振り分けの設定を確かめるため、provider をモックにした `terraform test`（`simplechat/terraform/tests/blue_green.tftest.hcl`）を書き、既定・カナリア 10%・切り替え・切り戻し・誤った設定の拒否の 6 ケースが通ることを確かめた
  - 講義用の AWS アカウント（SSO ログイン）にはこの環境から入れないため、plan・apply・ログ・カナリアの実測は行っていない。該当欄は空欄にし、実行するコマンドを残した
- 基礎の記録（動作・公開範囲・構成・月額試算。実装・発展1・発展2 は下の欄に書きます）：
- AI ツールを使った箇所と、自分で確かめた範囲：コードの書き換え・テストの作成・answer.md の下書きに AI（Claude Code）を使った。Gemini API の応答と失敗の形（下の表）は、実際にリクエストを送って確かめた。`terraform fmt -check`・`terraform validate`・`terraform test`（モック）は Terraform 1.14.3 と、ロックファイルどおりの provider（aws 6.73.0、archive 2.8.1）で実行して通ることを確かめた
- 気づき・疑問：
  - Gemini は、ドキュメントの表では役割が `user`・`model` だが、`assistant` のまま送っても 200 が返った（2026-12-07 時点）。受け付けられても仕様外なので、送るときだけ `model` に変えた
  - `gemini-3.5-flash-lite` の応答には、本文の横に長い `thoughtSignature` が付く。ログが読みにくくなるので、ログに書くときだけ取り除いた

### 実装 の記録

<!-- 実装まで進んだら書きます。 -->

- 変更したところと理由：
- plan の差分（最後の行と、変わるリソース）：
- 変更の前後の結果（同じ質問での違い）：
- 戻し方と、戻した結果：

### 発展1 の記録

<!-- 発展1 まで進んだら書きます。API キーは書きません。 -->

- 接続先と、使ったモデル：A：外部の LLM API。Gemini API（`generateContent`）、モデル `gemini-3.5-flash-lite`（`terraform.tfvars` の `model_id` で渡す）
- API の仕様（認証・リクエストとレスポンスの形）：
  - 呼び出し先：`POST https://generativelanguage.googleapis.com/v1beta/models/<MODEL_ID>:generateContent`。HTTP は標準ライブラリの `urllib.request`（Lambda に追加のパッケージを入れなくてよい）
  - 認証：ヘッダー `x-goog-api-key`（Bedrock のような IAM ではない）
  - リクエスト：`{"contents":[{"role":"user"|"model","parts":[{"text":...}]}],"generationConfig":{"maxOutputTokens":512,"temperature":0.7,"topP":0.9}}`。画面とやりとりする `conversationHistory` は `assistant` のままにし、送るときだけ `model` に変える
  - レスポンス：回答は `candidates[0].content.parts[0].text`、終わった理由は `candidates[0].finishReason`（`STOP` など）、トークン数は `usageMetadata`（`promptTokenCount`・`candidatesTokenCount`・`totalTokenCount`）。安全フィルターで止まると `candidates` が空になり `promptFeedback` に理由が入るので、その場合もエラーとして扱う
  - 時間：`urlopen(..., timeout=25)` にして、API Gateway の上限（29 秒）より先に Lambda 側で打ち切る
- API キーの渡し方：Terraform を通さず `aws secretsmanager create-secret --name simplechat/gemini-api-key --secret-string "$GEMINI_API_KEY"` で保存する。`lambda.tf` では `data "aws_secretsmanager_secret"` で名前から ARN だけを読み（キーの値は state に入らない）、このシークレットだけを対象にした `secretsmanager:GetSecretValue` を実行ロールに付け、環境変数 `GEMINI_API_KEY_SECRET_ARN` で ARN を渡す。`index.py` は初回だけ `get_secret_value` で読み、グローバル変数に入れて使い回す。キーはコード・Git・ログに書かない
- 観測した失敗と、その原因・修正の根拠（curl と、手元で実行した `lambda_handler` で確かめた。Lambda は 500 を返し、詳しい理由はログの `Error:` の行にだけ出す）：

| 試したこと | 結果 | 原因・直し方 |
|---|---|---|
| キーのヘッダーなし | 403 `PERMISSION_DENIED` | 認証。`x-goog-api-key` を付ける（Secrets Manager の権限・ARN を確かめる） |
| 間違ったキー | 400 `INVALID_ARGUMENT`（`API_KEY_INVALID`） | 認証の失敗でも 401/403 ではなく 400 になる。本文の `reason` で見分ける |
| 存在しないモデル名 | 404 `NOT_FOUND` | 接続。URL の `models/<MODEL_ID>` を確かめる |
| Bedrock の形（`messages`）のまま送る | 400 `Unknown name "messages"` | 入力。`contents`・`parts` の形に変える |
| 役割を `assistant` のまま送る | 200（受け付けられた） | 仕様の表は `model`。仕様に合わせて変換した |
| 空のメッセージ | 400（Lambda の入力チェック） | Gemini を呼ぶ前に止まる（元のコードのまま） |

  - 429（レート制限）は、今回の回数では起きなかった
- 動作の結果（Lambda のログなど）：AWS には apply していないため、Lambda のログは未取得。手元で `lambda_handler` を実行したときのログ（Secrets Manager だけを差し替え、Gemini API は実際に呼んだ）：

```text
Using model: gemini-3.5-flash-lite
Gemini response: {"candidates": [{"content": {"parts": [{"text": "Hello! How can I help you today?"}], "role": "model"}, "finishReason": "STOP", "index": 0}], "usageMetadata": {"promptTokenCount": 2, "candidatesTokenCount": 9, "totalTokenCount": 11, ...}, "modelVersion": "gemini-3.5-flash-lite", ...}
STATUS 200
（続けて「今の挨拶を日本語に訳して」と送ると、履歴の role が model に変換されて送られ、前の回答を踏まえた日本語訳が返った）
```

- 元に戻した結果（発展2 に進む場合。plan の最後の行と、ログの `Using model:`）：コードは `git restore --source=<発展1 の前のコミット> simplechat/lambda/index.py simplechat/terraform/lambda.tf simplechat/terraform/variables.tf` で戻した（コミット「第7回 発展1 を元に戻す」）。plan の最後の行とログは、AWS に apply していないため未取得

### 発展2 の記録

<!-- 発展2 まで進んだら書きます。plan やログは、必要な部分を貼り付けてかまいません（アカウント ID・メールアドレスは伏せます。plan は STEP 3 の手順 5 のコマンドの結果から貼ります）。 -->

- 2-1 判断の基準（Green を出す前に決めたもの）：
  - 切り替える条件：Green のエラー（`Error:` の行・500）が 0 件、`stopReason` が `max_tokens` でない、Green の応答時間（コールドスタートの行を除いた `Duration` の中央値）が Blue の 2 倍を超えない、回答が質問に沿っている
  - 1 つでも満たさなければ切り戻す。Green が 3 件未満なら判断せず、もう 30 回呼ぶ
- 2-1 Green の変更：`terraform.tfvars` の `model_id` を `us.amazon.nova-micro-v1:0` に変える（ほかは変えない）。`stable_version = "1"`、`canary_weight = 0.1`。構成の変更（エイリアス化）は `lambda.tf`（`publish = true`）・`lambda_alias.tf`（新規）・`variables.tf`・`outputs.tf`・`api_gateway.tf` で行った。振り分けの設定は `terraform test`（モック）で、次の 6 ケースが通ることを確かめた：既定はエイリアスが最新を指し `routing_config` なし／許可は `qualifier = "live"`、10% のカナリアで Blue=1・Green=2 に 0.1、切り替えで 2 だけを指す、切り戻しで 1 に戻る、`stable_version` なしのカナリアは precondition で止まる、`canary_weight = 1` は validation で止まる
- 2-1 各段階の plan の最後の行（エイリアス化・カナリア・切り替え・切り戻し）：
<!-- 想定：エイリアス化 Plan: 3 to add, 3 to change, 2 to destroy. ／ カナリア Plan: 0 to add, 2 to change, 0 to destroy. ／ 切り替え・切り戻し 1 to change。実測は terraform show -no-color day7.tfplan | sed ... の結果から貼る -->
- 2-1 カナリアの結果（バージョンごとの回数、ログで見た違い）：
<!-- problem.md の手順 4 の for ループ（aws lambda invoke --function-name "${FN}:live" ...）と aws logs tail の結果から書く -->
- 2-1 切り替えたか、切り戻したか、その理由：
- 2-1 切り戻しにかかった時間：
<!-- time terraform apply day7.tfplan の real の値 -->
- 2-1 Terraform を通さずに切り戻したときの plan と、どちらにそろえたか：（考察）`aws lambda update-alias` で直接戻すと、plan に `function_version` のずれが出る。緊急時は CLI で先に戻してよいが、そのあと `terraform.tfvars` の `stable_version` を実物と同じ値に書き換えて plan が `No changes.` になるようにそろえる（コードに合わせて実物を戻すと、緊急で戻した判断を Terraform が上書きしてしまうため）。実測の plan は未取得
- 2-2 使った AI と、指示（貼り付け）：
- 2-2 ① デプロイの報告と、自分の判断：
- 2-2 ② カナリアの状況の報告と、自分の判断：
- 2-2 ③ 切り替えの報告と、自分の判断：
- 2-2 AI の誤り・ルールに反した動き、自分で行った 2-1 との違い：

## 片付け

<!-- 宿題まで書き終え、もう AWS を使わないと決めたときに片付けて、この欄を書いて push します。
     期限を過ぎても発展を続ける場合は「後で行う」を選んで予定の時期を書き、片付けたらこの欄を書き直して push します。 -->

- 片付けの状況：済 / 後で行う（予定の時期：　　）
- `terraform destroy` の最後の行：
- state 用のバケットの削除（`delete-state-bucket.sh` の最後の行。バケット名に含まれるアカウント ID は伏せます）：
