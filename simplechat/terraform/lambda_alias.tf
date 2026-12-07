# ------------------------------------------------------------
# 発展2：Blue/Green（エイリアス live の重み付けで切り替え・切り戻す）
# API Gateway は関数ではなくエイリアス live を呼ぶ。
# エイリアスの指す先（stable_version と canary_weight）を変えるだけで、
# 画面や API に触らずに切り替え・切り戻しができる。
# ------------------------------------------------------------
resource "aws_lambda_alias" "live" {
  name             = "live"
  function_name    = aws_lambda_function.chat.function_name
  function_version = coalesce(var.stable_version, aws_lambda_function.chat.version)

  # canary_weight が 0 より大きいときだけ、最新のバージョンに振り分ける
  dynamic "routing_config" {
    for_each = var.canary_weight > 0 ? [1] : []
    content {
      additional_version_weights = {
        (aws_lambda_function.chat.version) = var.canary_weight
      }
    }
  }

  lifecycle {
    precondition {
      condition     = var.canary_weight == 0 || (var.stable_version != null && var.stable_version != aws_lambda_function.chat.version)
      error_message = "canary_weight を 0 より大きくするときは、stable_version に最新より前のバージョンを指定してください。"
    }
  }
}
