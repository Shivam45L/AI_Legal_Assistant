# Emailing a summary with Gmail

JurisAI sends saved Document Analysis summaries using Google's remote Gmail MCP server. Existing LangChain/Groq summaries are reused. No additional model call is needed.

The Gmail agent uses LangChain's MCP adapter and registers only the official
`send_message` tool. A local deterministic model supplies the approved values.
The tool guard checks the recipient, subject and body against the saved
approval before invocation. Email content is not sent to Groq.

The authenticated send endpoint requires the user's confirmation. If Google
requests another approval, JurisAI pauses and shows the prompt. Only a matching
previously approved prompt can be accepted on the next attempt. A timeout or
uncertain tool result is marked **Unknown**. Check Gmail Sent before retrying.

## Configure Google

For the full Docker stack, use `http://127.0.0.1:8080/gmail/callback` (or your configured `APP_PORT`) instead of the native-development port `8000` shown below. Compose sets the Docker callback automatically; register that exact URL with Google. Connect Gmail again in the separate Docker installation. See the [Docker guide](docker/README.md).

1. Create or select a Google Cloud project. Follow [Google's Gmail MCP setup guide](https://developers.google.com/workspace/gmail/api/guides/configure-mcp-server) to enable the Gmail API and Gmail MCP service.
2. Create a Web application OAuth client in Google Auth Platform. Select **Use this client for an AI-powered agent**. Configure the consent screen and test users if the app is in testing.
3. Add `http://127.0.0.1:8000/gmail/callback` as an authorized redirect URI for local development. Use your exact public HTTPS origin in deployment.
4. Add the following to your private `.env` using your own credentials.

```dotenv
GMAIL_MCP_URL=https://gmailmcp.googleapis.com/mcp/v1
GMAIL_MCP_OAUTH_CLIENT_ID=your-client-id
GMAIL_MCP_OAUTH_CLIENT_SECRET=your-client-secret
GOOGLE_GMAIL_REDIRECT_URI=http://127.0.0.1:8000/gmail/callback
GMAIL_TOKEN_ENCRYPTION_KEY=your-fernet-key
COOKIE_SECURE=false
```

The older GOOGLE_GMAIL_CLIENT_ID and GOOGLE_GMAIL_CLIENT_SECRET names remain
supported as fallbacks. Configure one client consistently. Register the callback
URI exactly in Google Auth Platform and enable **Use this client for an AI-powered
agent**. The authorization request asks only for
`https://www.googleapis.com/auth/gmail.send` and offline access. Existing
connections without recorded send-only scope must reconnect.

OAuth uses a user-bound, encrypted, short-lived state cookie and PKCE. PostgreSQL
stores the refresh token encrypted with the Fernet key. Access tokens are
obtained on the server when needed and are never returned to the browser.

OAuth state is also stored as a hash in `gmail_oauth_states` and consumed once.
It is bound to the current login session. Refresh tokens and delivery payloads
are bound to their owner inside the encrypted data. Connections created before
this binding was added must reconnect. The API creates the state table at
startup, so its database account needs table-creation permission.

Keep the Fernet key in a private secret store or local `.env`. If it is lost
or compromised, replace it and reconnect affected accounts. Use HTTPS and
secure cookies in deployment. Configure reverse proxies and monitoring systems
to omit callback query strings, authorization headers and request bodies.
The API redacts Uvicorn access-log query strings and filters third-party
diagnostics during Gmail requests. Do not enable external request-body tracing.

Generate a Fernet key once with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`. Keep it private and stable across restarts and replicas. Changing it invalidates stored connections. Use secure cookies and HTTPS in production.

## Run

### Standalone email API

Authenticated users with a connected Gmail account can submit
`POST /api/email/send` with JSON such as

```json
{
  "request_id": "a573680a-6401-41e9-8a2e-8ff4f60f98e9",
  "recipient": "client@example.com",
  "subject": "Contract review",
  "body": "Please review the attached agreement.",
  "confirmed": true
}
```

Generate a new UUID for each new approved message. Reuse the same UUID and
identical content when retrying a request. A changed message with the same ID
returns 409. The request requires the JurisAI session cookie and an `Origin`
header matching the configured callback origin.

HTTP 202 means the request was accepted. Poll the returned `status_url` to
check for `Sent`, `AwaitingApproval`, `Failed` or `Unknown`. Use the existing
`POST /gmail/deliveries/{id}/approval` endpoint for an explicit Google approval
decision. Check Gmail Sent before retrying an `Unknown` delivery.

At startup the API makes `gmail_deliveries.document_id` nullable if needed.
The database account must have permission to alter that table.

### Verify MCP discovery

After signing into JurisAI and connecting Gmail, open `/gmail/tools` on the
same origin. The response lists tool names and reports
`send_message_available`. The endpoint refreshes the current user's token,
opens an asynchronous FastMCP connection, lists tools and closes the connection.
It does not call any Gmail tool or send an email. Google also permits
unauthenticated tool discovery, so listing tools alone does not prove that a
user has permission to send.

Install dependencies with `python -m pip install -r requirements.txt` and restart FastAPI with `python -m uvicorn backend.main:app --reload --no-access-log` from the project root. The API creates the two Gmail tables at startup; its database account needs table creation permission. Disable or redact callback query strings in any reverse-proxy logs because they contain OAuth authorization codes.

Generate a summary, choose **Email report**, connect Gmail, review the recipient and preview, and choose **Send email**. If Google requests approval, review its prompt and choose **Allow once** or **Don't allow**.

The Gmail connection is separate from the JurisAI login. The refresh token and pending email payload are encrypted in PostgreSQL. Disconnect via the authenticated `POST /gmail/disconnect` endpoint from the same origin. To revoke Google's grant, also remove the app in your Google Account settings.

## Troubleshooting

- Use the same hostname as the configured redirect URI. `localhost` and `127.0.0.1` are different origins.
- Check the OAuth client is marked for AI agents and the Gmail MCP service is enabled.
- If Google omits a refresh token, revoke the old grant and connect again.
- Organization policy can block sending or require approval. JurisAI does not override it.
- If delivery is **Unknown**, check Gmail Sent before trying again. A network timeout can occur after Gmail accepts a message. Pending requests can also be interrupted by an API restart.
- Google can require OAuth verification for multi-user deployments. Follow Google's current user-data and scope requirements.
