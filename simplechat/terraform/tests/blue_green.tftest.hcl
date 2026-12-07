# 発展2：エイリアス live の振り分け（Blue/Green）の設定を、AWS に触らずに確かめるテスト。
# provider をモックにして plan だけを作るので、AWS のログインもリソースの作成も不要。
#   cd simplechat/terraform && terraform init -backend=false && terraform test
mock_provider "aws" {
  override_resource {
    target = aws_lambda_function.chat
    values = { version = "2" } # 最新のバージョン（Green）が 2 の想定
  }
  # ARN の形式が確かめられる属性には、それらしい値を入れる
  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::123456789012:role/simplechat-chat-lambda-role" }
  }
  mock_resource "aws_cognito_user_pool" {
    defaults = { arn = "arn:aws:cognito-idp:us-east-1:123456789012:userpool/us-east-1_example" }
  }
  mock_resource "aws_api_gateway_rest_api" {
    defaults = { execution_arn = "arn:aws:execute-api:us-east-1:123456789012:example" }
  }
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }
  mock_data "aws_caller_identity" {
    defaults = { account_id = "123456789012" }
  }
  mock_data "aws_region" {
    defaults = { region = "us-east-1" }
  }
}

variables {
  allowed_emails = ["student@example.ac.jp"]
}

run "alias_follows_latest_by_default" {
  command = apply # モックなので、apply しても AWS には何も作られない

  assert {
    condition     = aws_lambda_alias.live.function_version == "2"
    error_message = "stable_version が null のときは、最新のバージョンを指すはず"
  }
  assert {
    condition     = length(aws_lambda_alias.live.routing_config) == 0
    error_message = "canary_weight = 0 のときは routing_config を作らないはず"
  }
  assert {
    condition     = aws_lambda_permission.api_gateway.qualifier == "live"
    error_message = "API Gateway の許可はエイリアス live に付けるはず"
  }
}

run "canary_10_percent" {
  command = apply
  variables {
    stable_version = "1"
    canary_weight  = 0.1
  }

  assert {
    condition     = aws_lambda_alias.live.function_version == "1"
    error_message = "Blue（stable_version）を主に指すはず"
  }
  assert {
    condition     = aws_lambda_alias.live.routing_config[0].additional_version_weights["2"] == 0.1
    error_message = "Green（最新のバージョン 2）に 10% を流すはず"
  }
}

run "switch_to_green" {
  command = apply
  variables {
    stable_version = "2"
    canary_weight  = 0
  }

  assert {
    condition     = aws_lambda_alias.live.function_version == "2" && length(aws_lambda_alias.live.routing_config) == 0
    error_message = "全体を Green に切り替え、routing_config が消えるはず"
  }
}

run "rollback_to_blue" {
  command = apply
  variables {
    stable_version = "1"
    canary_weight  = 0
  }

  assert {
    condition     = aws_lambda_alias.live.function_version == "1"
    error_message = "stable_version を 1 に戻すと、Blue に切り戻るはず"
  }
}

run "canary_without_stable_version_is_rejected" {
  command = plan
  variables {
    canary_weight = 0.1
  }
  expect_failures = [aws_lambda_alias.live]
}

run "canary_weight_must_be_below_1" {
  command = plan
  variables {
    stable_version = "1"
    canary_weight  = 1
  }
  expect_failures = [var.canary_weight]
}
