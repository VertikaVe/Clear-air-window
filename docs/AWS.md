# AWS integration

**What it does.** An hourly Lambda (`aws/template.yaml`, `backend/lambda_collector.py`) records one reading per
saved place into DynamoDB (model estimate, plus the nearest fresh station's PM readings when `OPENAQ_API_KEY`
is set). Provider APIs give a model history but no history of station readings you saw, so this
builds a record the dashboard shows under "Recorded readings". The web app uses the same storage code with
`STORAGE_BACKEND=dynamodb`.

**Services:** AWS SAM CLI (open source), Lambda, EventBridge schedule, DynamoDB (+TTL), CloudWatch Logs.

## Local, no AWS account

```powershell
python -m pip install -r requirements-dev.txt
python scripts/local_dynamodb.py            # terminal 1: in-memory DynamoDB emulator on :8000 (moto)
$env:STORAGE_BACKEND="dynamodb"; $env:DYNAMODB_ENDPOINT_URL="http://127.0.0.1:8000"
python run.py                               # terminal 2: save a place in the UI
python -c "import sys; sys.path.insert(0,'backend'); import lambda_collector as l; print(l.handler({}, None))"
```
AWS's own emulator also works: `docker compose -f aws/docker-compose.yml up` (image `amazon/dynamodb-local`).
With Docker and SAM CLI: copy `aws/env.local.example.json` to `aws/env.local.json`, then
`sam build -t aws/template.yaml` and `sam local invoke CollectorFunction -e aws/events/schedule.json --env-vars aws/env.local.json`.

## Deploy (needs an AWS account; Winter Hacks says new accounts get free credits)
```powershell
sam build -t aws/template.yaml
sam deploy --guided --template-file .aws-sam/build/template.yaml --parameter-overrides OpenAQApiKey=<key>
```
Cost is near zero at this scale (720 invocations a month, pay-per-request table), but you are responsible for your
account's billing. Delete with `sam delete`. Entering the key as a CloudFormation parameter (NoEcho) places it in the
function configuration; for production use SSM Parameter Store or Secrets Manager.

**Verified in development:** `sam validate --lint` and `sam build` succeed; the Lambda handler is tested against a
DynamoDB-compatible emulator over HTTP. **Not verified:** `sam local invoke`, `sam deploy` and a real DynamoDB
(Docker images and AWS were unreachable from the build environment). Winter Hacks requires AWS use to appear in
the demo video: show the deployment or the local SAM/emulator run.
