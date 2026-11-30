# Safe Mind Frontend API Contract

This document describes the endpoints the frontend should use to communicate with the Safe Mind backend.

## Base URL

Local testing:

```text
http://127.0.0.1:8000
```

Production:

```text
https://qi86pazbij.execute-api.us-east-1.amazonaws.com
```

All request and response bodies are JSON.

## Authentication Model

The frontend receives a permanent token after phone verification.

When the parent-phone allowlist is enforced, an unapproved number receives
`403` from either registration step. After an approval is removed, the
device's existing token returns `401`; reapproval requires signing in again
with a fresh WhatsApp code. The request fields are unchanged.

For every authenticated request, send:

```http
Authorization: Bearer <token>
Content-Type: application/json
```

The token should be stored by the frontend and reused for future requests.

Do not use `SAFE_MIND_INTEGRATION_API_TOKEN` in the Android app. That token is a server-side/internal integration secret for `POST /v1/integrations/next/messages`, not a frontend user token.

## 1. Start Registration/Login

Sends a WhatsApp verification code to the parent phone number.

```http
POST /v1/auth/start
```

Request:

```json
{
  "deviceId": "device-unique-id-from-client",
  "name": "Parent Or Child Name",
  "phoneNumber": "+972500000001"
}
```

Response:

```json
{
  "challengeId": "5c7b0d66-4fd4-4fa4-9fd5-4ff1f0031d0c",
  "status": "verification_sent",
  "expiresAt": "2026-07-09T16:30:00Z"
}
```

Notes:

- The verification code is sent via WhatsApp.
- The code is not returned in the API response.
- `challengeId` is required for the verify step.
- `deviceId` must remain stable for this device.

Common errors:

```json
{
  "detail": "Verification code delivery failed. ..."
}
```

This means WhatsApp delivery failed. The frontend should show a retry/error state.

## 2. Verify Code And Receive Token

Completes login/registration and returns the permanent API token.

```http
POST /v1/auth/verify
```

Request:

```json
{
  "challengeId": "5c7b0d66-4fd4-4fa4-9fd5-4ff1f0031d0c",
  "phoneNumber": "+972500000001",
  "code": "123456"
}
```

Response:

```json
{
  "childUserId": "778703f1-8701-540c-af16-0fdbeb965e69",
  "deviceId": "c371f115-e27a-53b2-81fb-51fd608cca70",
  "externalDeviceId": "device-unique-id-from-client",
  "name": "Parent Or Child Name",
  "phoneNumber": "+972500000001",
  "token": "permanent-token-value"
}
```

Frontend storage:

- Store `token`.
- Store `externalDeviceId` or keep using the same local device id.
- Use the token in all authenticated requests.

Common errors:

```json
{
  "detail": "Invalid or expired verification code."
}
```

## 3. Get Current User

Returns the authenticated user.

```http
GET /v1/me
Authorization: Bearer <token>
```

Response:

```json
{
  "childUserId": "778703f1-8701-540c-af16-0fdbeb965e69",
  "deviceId": "c371f115-e27a-53b2-81fb-51fd608cca70",
  "externalDeviceId": "device-unique-id-from-client",
  "name": "Parent Or Child Name",
  "phoneNumber": "+972500000001"
}
```

Common errors:

```http
401 Unauthorized
```

## 4. Update User Name

Updates the user display name.

```http
PATCH /v1/me
Authorization: Bearer <token>
Content-Type: application/json
```

Request:

```json
{
  "name": "Updated Name"
}
```

Response:

```json
{
  "childUserId": "778703f1-8701-540c-af16-0fdbeb965e69",
  "deviceId": "c371f115-e27a-53b2-81fb-51fd608cca70",
  "externalDeviceId": "device-unique-id-from-client",
  "name": "Updated Name",
  "phoneNumber": "+972500000001"
}
```

## 5. Send Messages Batch

Use this endpoint to send messages to the backend.

```http
POST /v1/app/messages
Authorization: Bearer <token>
Content-Type: application/json
```

Request:

```json
{
  "deviceId": "device-unique-id-from-client",
  "messages": [
    {
      "text": "I've been feeling really overwhelmed with school lately",
      "timestamp": 1752019200000
    },
    {
      "text": "That sounds really hard. Do you want to talk about what's been the most stressful?",
      "timestamp": 1752019205000
    },
    {
      "text": "I guess I just feel like nobody understands what I'm going through",
      "timestamp": 1752019260000
    }
  ]
}
```

Extended message fields:

```json
{
  "deviceId": "device-unique-id-from-client",
  "messages": [
    {
      "messageId": "local-message-id-001",
      "occurredAt": "2026-07-09T10:00:00Z",
      "sourceType": "notification",
      "sourceApp": "com.whatsapp",
      "text": "I feel overwhelmed and alone today.",
      "locale": "en"
    }
  ]
}
```

Response:

```json
{
  "received": 3,
  "accepted": 3,
  "events": [
    {
      "messageId": null,
      "eventId": "bccad0ca-b345-5eca-a181-4d4eac198994",
      "status": "accepted",
      "storedSignal": {
        "stored": true,
        "signalId": "5b4ccb62-2887-44a3-8cdf-1995834ca48c",
        "dailyScoreId": "0702ad9b-887b-4e6f-91e2-6c1e1f1387d3"
      }
    },
    {
      "messageId": null,
      "eventId": "5dbbb7f0-0eb6-53c2-92a4-1224a0a1dfb2",
      "status": "accepted",
      "storedSignal": {
        "stored": true,
        "signalId": "8f5f0478-7797-41a9-8c7f-4d32f0ddf94c",
        "dailyScoreId": "0702ad9b-887b-4e6f-91e2-6c1e1f1387d3"
      }
    }
  ]
}
```

Field rules:

- `deviceId`: required. It must match the device id used during registration/login. The token identifies the user; `deviceId` verifies that the messages are coming from the registered device.
- `messages`: 1 to 100 messages per request.
- `text`: required, 1 to 10000 characters.
- `timestamp`: required unless `occurredAt` is sent. Unix timestamp in milliseconds.
- `occurredAt`: optional alternative to `timestamp`. ISO 8601 datetime.
- `messageId`: optional but recommended. It should be stable and unique per message on the device.
- `sourceType`: optional. Defaults to `notification`. Valid values:
  - `notification`
  - `share_intent`
  - `accessibility`
  - `manual`
- `sourceApp`: optional app/package/source name.
- `locale`: optional, for example `he` or `en`.

Idempotency:

- If `messageId` is provided and the same message is sent again for the same user/device, the backend returns the same stable `eventId`.
- If `messageId` is not provided, the backend builds a stable id from `timestamp`/`occurredAt` and `text`.
- Duplicate sends should not double-count the message in the database.

Common errors:

```http
401 Unauthorized
```

Missing or invalid token.

```http
403 Forbidden
```

`deviceId` does not match the authenticated user.

```http
422 Unprocessable Entity
```

Invalid request body, missing fields, too many messages, invalid timestamp, etc.

### Conversation processing mode

When conversation processing is enabled, each existing `messages[].text` field contains one
complete transcript. Send one stable `messageId` (or `eventId`) per conversation and reuse
it when retrying. The server keeps the 10,000-character limit and scores each item once,
regardless of how many turns it contains.

- `202`: the response keeps its existing shape. In Batch mode `accepted` acknowledges
  provider intake. `storedSignal.stored` may be false until a result is saved.
- `GET /v1/app/messages/{eventId}`: use the same bearer token to check `submitting`,
  `pending`, `completed`, or `failed`. An unknown or unrelated event returns `404`.
  If `retryable` is true, resend the transcript with the same ID. There is one additional
  processing attempt per conversation.
- `429`: the request would exceed the user's UTC intake-day quota (50 by default).
  No new conversation from the request is accepted. Read `detail.remaining` and
  `Retry-After`; resend no more than the remaining allowance or wait until the reset.
  Replays of previously reserved IDs do not use another slot.
- `503`: submission is unconfirmed or an attempt failed and can be retried. Honor
  `Retry-After` and reuse IDs. Other events in that request may already be pending or
  completed. `502` indicates processing failed and the retry allowance is exhausted.

### Android grouped capture

With `SAFE_MIND_CONVERSATION_APP_GROUPING=true` in `batch` or `direct` mode,
requests whose items all have `sourceType: "accessibility"` and a `sender`
use grouped capture. Continue sending individual messages with stable
`messageId`, `timestamp`, `sourceApp`, `sender` and `text`. The sender values
used by Android are `user`, `assistant` and `unknown`. The request and
per-message size limits still apply. The server groups new turns by source and
UTC capture day within the request, orders them by time, and only splits a
group when the redacted input exceeds its configured context budget.

- `202` keeps `received`, `accepted` and one `events` entry per input message.
  `accepted` counts messages whose every associated unit is pending at the
  provider or completed. Each entry lists all associated `eventIds` and keeps
  `eventId` as the first one. A skipped, failed or still-submitting unit
  can reduce the accepted count. A successful HTTP response lets Android
  release the request even if some messages were skipped or failed.
- The limit is 50 new analysis units per child per UTC intake day by default.
  Above the limit, units are marked `skipped` with reason
  `daily_conversation_limit` and do not consume quota. Replays reuse their
  previous assignments, including skips, even after the quota resets.
- For a recoverable submission, `503` includes `Retry-After`. The status
  endpoint exposes pending, completed, failed and skipped units. A retryable
  failure needs every original member message with its original ID and
  content. A failure after `202` is recorded and is not automatically retried
  without the original input. An eligible missing score excludes that day
  from the baseline and alert decisions under the existing closure rules.

The full-transcript contract above remains available. Its items should omit
`sender` to continue using that contract when grouping is enabled.

## 6. App Check-In

```http
POST /v1/app/ping
Authorization: Bearer <token>
Content-Type: application/json
```

```json
{"deviceId":"device-unique-id-from-client"}
```

Send the original registration device ID (returned as `externalDeviceId` at
verification). A successful request returns `204 No Content`. The server
records the time in UTC. Missing or invalid credentials return `401`, a device
mismatch returns `403`, and an invalid request body returns `422`.

Send the first check-in after verification. Schedule background check-ins with
enough margin before the 24-hour deadline for delays and retries, and retry
transient failures with the same body. The endpoint accepts repeated check-ins.

Once a device has checked in, the alert worker can notify its registered parent
after 24 hours without a successful check-in. Each outage can trigger one
automatic WhatsApp attempt. A new successful check-in starts a fresh period.

## 7. Health Check

Useful for connectivity checks.

```http
GET /health
```

Response:

```json
{
  "status": "ok",
  "service": "safe_mind"
}
```

Readiness check:

```http
GET /health/ready
```

Response:

```json
{
  "status": "ready",
  "service": "safe_mind",
  "checks": {
    "env": "production",
    "signal_store_provider": "mongodb",
    "storage": "ok"
  }
}
```

## Frontend Flow Summary

1. Call `POST /v1/auth/start`.
2. User receives code in WhatsApp.
3. Call `POST /v1/auth/verify` with the code.
4. Store the returned `token`.
5. Use `Authorization: Bearer <token>` for all future calls.
6. Send messages with `POST /v1/app/messages`.
7. Use `PATCH /v1/me` if the user changes name.
8. Send periodic app check-ins with `POST /v1/app/ping`.

## Endpoints Not Intended For Frontend

These endpoints exist for internal/backend/debug use and should not be used by the frontend app:

```text
POST /v1/ingest/messages
POST /v1/integrations/next/messages
GET /eval
POST /eval/run
POST /eval/datasets/run
GET /metrics
```

The legacy Eval endpoints on the production API Lambda require Basic Auth.
The team console uses its own browser session for `/admin/api`. Both are
internal tools outside the Android app contract. See the
[team console guide](eval-ui.md).

`POST /v1/integrations/next/messages` requires `SAFE_MIND_INTEGRATION_API_TOKEN` and is only for backend-to-backend legacy integration/testing. Do not embed that secret in Android or any client-side app.
