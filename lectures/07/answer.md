# 第7回 解答

## 演習

<!-- アカウント ID・メールアドレス・トークン・パスワード・画面の URL は書かないでください。`aws sts get-caller-identity` の `Arn` にはメールアドレスが含まれるので貼りません。plan は、problem.md の STEP 3 の手順 5 のコマンド（`terraform show -no-color day7.tfplan | sed ...`）の結果から貼ります。終わらなかった STEP は、空欄のままでかまいません。 -->

- STEP 3 の plan の最後の行：Plan: 36 to add, 0 to change, 0 to destroy.
- STEP 3 の plan のうち、`aws_lambda_function.chat` のブロック（`# aws_lambda_function.chat will be created` の行から、対応する `}` まで）：

```text
  # aws_lambda_function.chat will be created
  + resource "aws_lambda_function" "chat" {
      + architectures                  = (known after apply)
      + arn                            = (known after apply)
      + code_sha256                    = (known after apply)
      + filename                       = "./.build/chat_lambda.zip"
      + function_name                  = "simplechat-chat"
      + handler                        = "index.lambda_handler"
      + id                             = (known after apply)
      + invoke_arn                     = (known after apply)
      + last_modified                  = (known after apply)
      + memory_size                    = 128
      + package_type                   = "Zip"
      + publish                        = false
      + qualified_arn                  = (known after apply)
      + qualified_invoke_arn           = (known after apply)
      + region                         = "us-east-1"
      + reserved_concurrent_executions = -1
      + response_streaming_invoke_arn  = (known after apply)
      + role                           = (known after apply)
      + runtime                        = "python3.14"
      + signing_job_arn                = (known after apply)
      + signing_profile_version_arn    = (known after apply)
      + skip_destroy                   = false
      + source_code_hash               = "97za2F2JQ5p2DkQFhVZZKgsRebHPG5rElraaqnXIPoM="
      + source_code_size               = (known after apply)
      + tags_all                       = {
          + "Environment" = "Dev"
          + "ManagedBy"   = "Terraform"
          + "Project"     = "simplechat"
        }
      + timeout                        = 30
      + version                        = (known after apply)

      + environment {
          + variables = {
              + "MODEL_ID"                = "us.amazon.nova-lite-v1:0"
              + "SHARED_BEDROCK_ROLE_ARN" = "arn:aws:iam::<ACCOUNT_ID>:role/simplechat-shared-bedrock"
            }
        }

      + ephemeral_storage (known after apply)

      + logging_config (known after apply)

      + tracing_config (known after apply)
    }
```

- STEP 4 の apply の最後の行：Apply complete! Resources: 36 added, 0 changed, 0 destroyed.
- STEP 4 の `cloudfront_distribution_id`：E2EQJXHO8F7LZJ
- STEP 5 のログイン前の API の結果（`curl` の 1 行目）：HTTP/2 401
- STEP 5 の Lambda のログ（STEP 5 の手順 7 のコマンドで表示された行）：

```text
2026-12-07T04:54:26.627000+00:00 2026/12/07/[$LATEST]fcaae5c963e84034ba78060d4e27633e Using model: us.amazon.nova-lite-v1:0
2026-12-07T04:54:28.461000+00:00 2026/12/07/[$LATEST]fcaae5c963e84034ba78060d4e27633e Switching to the shared Bedrock role (temporary, for lecture 7): arn:aws:iam::<ACCOUNT_ID>:role/simplechat-shared-bedrock
2026-12-07T04:54:29.995000+00:00 2026/12/07/[$LATEST]fcaae5c963e84034ba78060d4e27633e Bedrock response: {"output": {"message": {"content": [{"text": "Hello! How can I assist you today? If you have any questions or need information on a particular topic, feel free to ask. Whether it's about science, technology, history, or something else, I'm here to help. If you're looking for advice or just want to chat, I'm all ears! What would you like to discuss?"}], "role": "assistant"}}, "stopReason": "end_turn", "usage": {"inputTokens": 1, "outputTokens": 76, "totalTokens": 77, "cacheReadInputTokenCount": 0, "cacheWriteInputTokenCount": 0}}
2026-12-07T04:54:30.006000+00:00 2026/12/07/[$LATEST]fcaae5c963e84034ba78060d4e27633e REPORT RequestId: 0af267d6-a40c-4b67-9ff1-e3c1105ca95f     Duration: 5233.27 ms    Billed Duration: 5587 ms        Memory Size: 128 MB      Max Memory Used: 92 MB  Init Duration: 352.96 ms
```

- 気づき・疑問：自分のアカウントではまだ Bedrock を使えず、ログに `Switching to the shared Bedrock role` が出て、運営の共有の Bedrock に切り替わって回答が返った。そのため 1 回目は約 5.2 秒（コールドスタート 0.35 秒を含む）かかった。ログイン前の API は API Gateway が 401 を返し、Lambda のログには出ないことも確かめた。

## 宿題

<!-- 基礎・実装・発展1・発展2の順に進め、できたところまで書いて提出します。 -->

- どこまで進んだか：基礎 / 発展1 / 発展2（発展1・発展2 はコードと設定まで。AWS への apply が必要な記録は空欄）
- やったこと：
  - 発展1：`simplechat/lambda/index.py` の LLM 呼び出しを Bedrock から Gemini API（`gemini-3.5-flash-lite`）に書き換え、`lambda.tf` に Secrets Manager のシークレットを読む権限と ARN の環境変数を追加した（コミット「第7回 発展1: …」）。Gemini API は実際に呼び出し、Lambda の `lambda_handler` も手元で（Secrets Manager だけ差し替えて）実行して確かめた。記録を書いたあと、手順どおり `git restore --source=<発展1 の前> …` で元に戻した（コミット「第7回 発展1 を元に戻す」）
  - 発展2：problem.md の 2-1 の手順 1 の 4 か所（`publish = true`、`lambda_alias.tf`、`variables.tf`・`outputs.tf`、`api_gateway.tf`）を変更した。AWS に触らずに振り分けの設定を確かめるため、provider をモックにした `terraform test`（`simplechat/terraform/tests/blue_green.tftest.hcl`）を書き、既定・カナリア 10%・切り替え・切り戻し・誤った設定の拒否の 6 ケースが通ることを確かめた
  - 講義用の AWS アカウント（SSO ログイン）にはこの環境から入れないため、plan・apply・ログ・カナリアの実測は行っていない。該当欄は空欄にし、実行するコマンドを残した
- 基礎の記録（動作・公開範囲・構成・月額試算。実装・発展1・発展2 は下の欄に書きます）：
  - 動作：2026-12-07 04:54 UTC に画面から「Hello」を送り、回答が返った。ログでは `Using model: us.amazon.nova-lite-v1:0`、自分のアカウントの Bedrock が使えず共有の Bedrock に切り替え（`Switching to the shared Bedrock role`）、`usage` は入力 1・出力 76 トークン、`stopReason` は `end_turn`、`REPORT` は Duration 5233 ms（Init Duration 353 ms のコールドスタートを含む）、メモリ 92/128 MB
  - 公開範囲：画面の URL（CloudFront）は誰でも開けるが、使えるのは `allowed_emails` に書いた自分のアドレスだけ。画面からのサインアップはできない（`allow_admin_create_user_only = true`）。API はログインのトークンがないと API Gateway が 401 を返し、Lambda は呼ばれない（curl で確認）。画面ファイルの S3 は一般公開を禁止し、CloudFront（OAC）からだけ読める
  - 構成：画面の配信＝`aws_cloudfront_distribution.website`（＋`aws_cloudfront_origin_access_control.website`）、画面ファイルの保存＝`aws_s3_bucket.website` と `aws_s3_object.*`、認証＝`aws_cognito_user_pool.chatbot`・`aws_cognito_user_pool_client.chatbot`・`aws_cognito_user.allowed[0]`、API の入口＝`aws_api_gateway_rest_api.chatbot`・`aws_api_gateway_authorizer.cognito`・`aws_api_gateway_method/integration.chat_post`・`aws_api_gateway_stage.prod`、アプリの処理＝`aws_lambda_function.chat`（`aws_iam_role.chat_lambda`）、回答の生成＝`aws_iam_role_policy.chat_lambda_bedrock` の権限と環境変数 `MODEL_ID`、ログ＝`aws_cloudwatch_log_group.chat_lambda`（plan の 36 件から対応づけた）
  - 月額試算（推論だけ）：利用者 100 人 × 1 日 10 回 × 20 日 = 20,000 回。1 回あたり入力 1・出力 76 トークン（ログの `usage`）。Nova Lite の単価は入力 $0.00006／1K トークン、出力 $0.00024／1K トークン（Bedrock の料金ページ、us-east-1 のオンデマンド）。20,000 ×（1 × 0.00006 ＋ 76 × 0.00024）÷ 1,000 ≒ 0.37 ドル／月。実際は質問が長く、会話を続けると履歴も入力に入るので、入力トークンはこれより大きくなる。Lambda・API Gateway・CloudFront・S3・CloudWatch Logs の料金と無料利用枠は含めていない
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

- 片付けの状況：済（2026-12-07）
- `terraform destroy` の最後の行：Destroy complete! Resources: 36 destroyed.
- state 用のバケットの削除（`delete-state-bucket.sh` の最後の行。バケット名に含まれるアカウント ID は伏せます）：バケット simplechat-tfstate-<ACCOUNT_ID>-us-east-1 を削除しました。
