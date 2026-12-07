# lambda/index.py
import json
import os
import boto3
import re  # 正規表現モジュールをインポート
from datetime import datetime, timedelta, timezone
from botocore.config import Config
from botocore.exceptions import ClientError
import urllib.request
import urllib.error


# Lambda コンテキストからリージョンを抽出する関数
def extract_region_from_arn(arn):
    # ARN 形式: arn:aws:lambda:region:account-id:function:function-name
    match = re.search('arn:aws:lambda:([^:]+):', arn)
    if match:
        return match.group(1)
    return "us-east-1"  # デフォルト値

# グローバル変数としてクライアントを初期化（初期値）
bedrock_client = None
bedrock_region = None

# モデルID
MODEL_ID = os.environ.get("MODEL_ID", "us.amazon.nova-lite-v1:0")

# ------------------------------------------------------------
# 発展1：LLM の接続先を Gemini API に変える
# API キーは Secrets Manager に保存し、ARN を環境変数で受け取る（キーの値は state・Git に残さない）
# ------------------------------------------------------------
GEMINI_API_KEY_SECRET_ARN = os.environ.get("GEMINI_API_KEY_SECRET_ARN", "")
GEMINI_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
GEMINI_TIMEOUT_SECONDS = 25   # API Gateway の上限（29 秒）より短くする
gemini_api_key = None         # 毎回 Secrets Manager を読まないよう、グローバル変数に入れておく


def get_gemini_api_key():
    global gemini_api_key
    if gemini_api_key is None:
        secrets = boto3.client("secretsmanager")
        gemini_api_key = secrets.get_secret_value(SecretId=GEMINI_API_KEY_SECRET_ARN)["SecretString"].strip()
    return gemini_api_key


def invoke_gemini(messages):
    # 画面とやりとりする履歴の役割は assistant のまま。Gemini に送るときだけ model に変える
    contents = [
        {"role": "model" if msg["role"] == "assistant" else "user", "parts": [{"text": msg["content"]}]}
        for msg in messages
    ]
    request_payload = {
        "contents": contents,
        "generationConfig": {
            "maxOutputTokens": 512,
            "temperature": 0.7,
            "topP": 0.9
        }
    }
    print("Calling Gemini generateContent API with payload:", json.dumps(request_payload, ensure_ascii=False))

    request = urllib.request.Request(
        GEMINI_ENDPOINT.format(model=MODEL_ID),
        data=json.dumps(request_payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "x-goog-api-key": get_gemini_api_key()},
        method="POST"
    )
    try:
        with urllib.request.urlopen(request, timeout=GEMINI_TIMEOUT_SECONDS) as response:
            response_body = json.loads(response.read())
    except urllib.error.HTTPError as error:
        # 400（形式・キー）、403（認証）、404（モデル名）、429（レート制限）などは本文に理由が入る。
        # 本文に API キーは含まれないが、ヘッダーはログに書かない
        detail = error.read().decode("utf-8", "replace")
        raise Exception(f"Gemini API HTTP {error.code}: {detail[:500]}")

    # 思考の署名（thoughtSignature）は長いだけなので、ログには書かない
    log_body = json.loads(json.dumps(response_body))
    for candidate in log_body.get("candidates", []):
        for part in candidate.get("content", {}).get("parts", []):
            part.pop("thoughtSignature", None)
    print("Gemini response:", json.dumps(log_body, ensure_ascii=False))

    candidates = response_body.get("candidates") or []
    if not candidates:
        # 安全フィルターで止められたときなどは candidates が空で、promptFeedback に理由が入る
        raise Exception(f"No candidates from Gemini: {response_body.get('promptFeedback')}")
    parts = candidates[0].get("content", {}).get("parts") or []
    text = "".join(part.get("text", "") for part in parts if not part.get("thought"))
    if not text:
        raise Exception(f"Empty response from Gemini (finishReason={candidates[0].get('finishReason')})")
    return text

# ------------------------------------------------------------
# 共有の Bedrock への切り替え
# 第 7 回の授業のための一時的な仕組み。最終課題などでは利用不可。
# 共有のロールは宿題提出期限のあとに消える。
#
# 自分のアカウントで Bedrock がまだ使えない（アカウントの確認中、または 1 日の
# トークン数の枠が 0）ときだけ、運営のアカウントにある共有のロールを引き受けて、
# そちらの Bedrock を呼ぶ。使えるのは Amazon Nova のモデルだけ。
# ------------------------------------------------------------
SHARED_BEDROCK_ROLE_ARN = os.environ.get("SHARED_BEDROCK_ROLE_ARN", "")
use_shared_bedrock = False   # 一度切り替えたら、この Lambda が動いている間は共有のほうを使う
shared_bedrock_client = None
shared_bedrock_expiration = None


def cannot_use_own_bedrock(error):
    # 自分のアカウントの Bedrock が使えないことを表すエラーかどうか
    if not isinstance(error, ClientError):
        return False
    code = error.response.get("Error", {}).get("Code", "")
    message = error.response.get("Error", {}).get("Message", "")
    return ((code == "AccessDeniedException" and "being verified" in message)
            or (code == "ThrottlingException" and "tokens per day" in message))


def get_shared_bedrock_client():
    # 共有のロールを引き受け、その一時的な認証情報で Bedrock のクライアントを作る。
    # 認証情報は 1 時間で切れるので、残りが 5 分を切ったら作り直す
    global shared_bedrock_client, shared_bedrock_expiration
    now = datetime.now(timezone.utc)
    if shared_bedrock_client is None or shared_bedrock_expiration - now < timedelta(minutes=5):
        sts = boto3.client('sts', region_name=bedrock_region)
        credentials = sts.assume_role(
            RoleArn=SHARED_BEDROCK_ROLE_ARN,
            RoleSessionName="simplechat-shared-bedrock"
        )["Credentials"]
        shared_bedrock_client = boto3.client(
            'bedrock-runtime',
            region_name=bedrock_region,
            aws_access_key_id=credentials["AccessKeyId"],
            aws_secret_access_key=credentials["SecretAccessKey"],
            aws_session_token=credentials["SessionToken"]
        )
        shared_bedrock_expiration = credentials["Expiration"]
    return shared_bedrock_client


def invoke_bedrock(**kwargs):
    # まず自分のアカウントの Bedrock を呼び、使えないときだけ共有のほうに切り替える
    global use_shared_bedrock
    if not use_shared_bedrock:
        try:
            return bedrock_client.invoke_model(**kwargs)
        except ClientError as error:
            if not SHARED_BEDROCK_ROLE_ARN or not cannot_use_own_bedrock(error):
                raise
            print("This account cannot use Bedrock yet:", error.response["Error"]["Code"])
            print("Switching to the shared Bedrock role (temporary, for lecture 7):", SHARED_BEDROCK_ROLE_ARN)
            use_shared_bedrock = True
    return get_shared_bedrock_client().invoke_model(**kwargs)

# 1 回のリクエストで受け付ける量の上限（Bedrock の料金が増えすぎないようにする）
MAX_MESSAGE_CHARS = 4000     # 1 つのメッセージの文字数
MAX_HISTORY_MESSAGES = 20    # モデルに送る会話の履歴の数（古いものから捨てる）

# 画面に返す HTTP ヘッダー（CORS）
RESPONSE_HEADERS = {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Content-Type,X-Amz-Date,Authorization,X-Api-Key,X-Amz-Security-Token",
    "Access-Control-Allow-Methods": "OPTIONS,POST"
}


# リクエストの内容に誤りがあるときに使う例外（400 を返す）
class BadRequest(Exception):
    pass


def make_response(status_code, body):
    return {
        "statusCode": status_code,
        "headers": RESPONSE_HEADERS,
        "body": json.dumps(body)
    }


# リクエストボディを確かめ、メッセージと会話履歴を取り出す
def parse_request(event):
    try:
        body = json.loads(event.get('body') or '')
    except json.JSONDecodeError:
        raise BadRequest("request body must be JSON")
    if not isinstance(body, dict):
        raise BadRequest("request body must be a JSON object")

    message = body.get('message')
    if not isinstance(message, str) or not message.strip():
        raise BadRequest("message must be a non-empty string")
    if len(message) > MAX_MESSAGE_CHARS:
        raise BadRequest(f"message must be at most {MAX_MESSAGE_CHARS} characters")

    conversation_history = body.get('conversationHistory', [])
    if not isinstance(conversation_history, list):
        raise BadRequest("conversationHistory must be a list")
    for msg in conversation_history:
        if (not isinstance(msg, dict)
                or msg.get("role") not in ("user", "assistant")
                or not isinstance(msg.get("content"), str)
                or len(msg["content"]) > MAX_MESSAGE_CHARS):
            raise BadRequest("conversationHistory has an invalid message")

    # 新しいほうから MAX_HISTORY_MESSAGES 件だけ使う。
    # 会話はユーザーの発言から始める必要があるので、先頭の assistant は捨てる
    history = conversation_history[-MAX_HISTORY_MESSAGES:]
    while history and history[0]["role"] != "user":
        history = history[1:]

    return message, history


def lambda_handler(event, context):
    try:
        # 発展1：Bedrock の代わりに Gemini API を呼ぶので、Bedrock のクライアントは作らない

        # event には、ログインのトークン（Authorization ヘッダー）やメールアドレスが
        # 含まれるため、ログにはそのまま書かない

        # リクエストボディの解析
        message, conversation_history = parse_request(event)

        print("Processing message:", message)
        print("Using model:", MODEL_ID)

        # 会話履歴を使用
        messages = conversation_history.copy()

        # ユーザーメッセージを追加
        messages.append({
            "role": "user",
            "content": message
        })

        # Gemini API を呼び出す（Bedrock も共有の Bedrock も使わない）
        assistant_response = invoke_gemini(messages)

        # アシスタントの応答を会話履歴に追加
        messages.append({
            "role": "assistant",
            "content": assistant_response
        })

        # 成功レスポンスの返却
        return make_response(200, {
            "success": True,
            "response": assistant_response,
            "conversationHistory": messages
        })

    except BadRequest as error:
        print("Bad request:", str(error))
        return make_response(400, {
            "success": False,
            "error": str(error)
        })

    except Exception as error:
        # 詳しい内容はログにだけ書く（ロールの ARN などを画面に返さない）
        print("Error:", str(error))
        return make_response(500, {
            "success": False,
            "error": "Internal server error"
        })
