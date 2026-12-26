# EduScholar AI — AI Frontend Integration Contract

This document defines the HTTP API contracts expected by the EduScholar AI React frontend for:

1. **AI Scholarship Assistant Chatbot** (`/student/ai-assistant`)
2. **Personalized AI Scholarship Recommendations** (`/student/recommendations`)

> **Status:** All three FastAPI AI endpoints are implemented and integrated with the React frontend (`VITE_AI_USE_MOCK=false`). Production builds always use the live backend.
> **Never** place Groq API keys, LLM credentials, or secrets in frontend code or `VITE_*` environment variables.

---

## 1. Authentication & Authorization Requirements

All AI endpoints require an authenticated `STUDENT` session using the existing JWT flow:

- Header: `Authorization: Bearer <access_token>`
- Frontend client: `frontend/src/api/axiosClient.js` (automatically attaches the access token and refreshes once via `POST /api/v1/auth/refresh` on `401`).
- Role enforcement: Backend must restrict these routes to `STUDENT` accounts (`403 Forbidden` for other roles, `401 Unauthorized` when missing/invalid token).
- Student data isolation: Personalized recommendations and profile-aware answers must be scoped strictly to the authenticated `current_user`. Never accept a `student_id` override from the client to access another student's data.

---

## 2. Backend Endpoints

| Method | Endpoint | Purpose | Auth | Backend Status |
| --- | --- | --- | --- | --- |
| `POST` | `/api/v1/ai/chat` | Submit a scholarship question and receive a grounded answer with optional citations and excerpts | `STUDENT` Bearer JWT | **Implemented** |
| `GET` | `/api/v1/ai/recommendations` | Fetch personalized scholarship recommendations for the current student | `STUDENT` Bearer JWT | **Implemented** |
| `POST` | `/api/v1/ai/recommendations/refresh` | Recompute and return fresh personalized recommendations for the current student | `STUDENT` Bearer JWT | **Implemented** |

Existing backend endpoints reused directly by the recommendations page:

- `GET /api/v1/saved-scholarships/` (check saved state)
- `POST /api/v1/saved-scholarships/{scholarship_id}` (save scholarship)
- `DELETE /api/v1/saved-scholarships/{scholarship_id}` (unsave scholarship)
- `GET /api/v1/scholarships/{scholarship_id}` (opened via `/scholarships/:scholarshipId` detail page)

---

## 3. Chatbot API Contract

### `POST /api/v1/ai/chat`

#### Request Body

```json
{
  "message": "Which scholarships match my student profile?",
  "context": [
    { "role": "user", "content": "Hello" },
    { "role": "assistant", "content": "Ask me about scholarships, eligibility, or required documents." }
  ]
}
```

| Field | Type | Required | Notes |
| --- | --- | --- | --- |
| `message` | `string` | Yes | Current user prompt (non-empty). |
| `context` | `Array<{ role: "user" \| "assistant", content: string }>` | No | Ephemeral current-session window only (frontend sends at most the last 6 messages). No persistent conversation memory is stored. |

#### Response Body (`200 OK`)

```json
{
  "answer": "Based on your verified scholarship database, two published scholarships match your education level and state criteria.",
  "sources": [
    {
      "title": "Official Scheme Guidelines",
      "url": "https://example.gov.in/scholarship-guidelines",
      "last_verified": "2026-12-01T00:00:00Z"
    }
  ],
  "supporting_excerpts": [
    {
      "title": "Eligibility Section",
      "excerpt": "Applicants must have secured at least 60% marks in the previous qualifying examination.",
      "source_url": "https://example.gov.in/scholarship-guidelines",
      "last_verified": "2026-12-01T00:00:00Z"
    }
  ],
  "related_scholarships": [
    {
      "id": "675f1a2b3c4d5e6f7a8b9c0d",
      "title": "Sample Published Scholarship"
    }
  ],
  "last_verified": "2026-12-01T00:00:00Z",
  "follow_up_suggestions": [
    "What documents are required to apply?",
    "When is the application deadline?"
  ]
}
```

*(Note: URLs and IDs in the example above are illustrative schema examples only.)*

| Field | Type | Required | Notes |
| --- | --- | --- | --- |
| `answer` | `string` | Yes | Grounded response text. When information cannot be verified, state that clearly instead of guessing. |
| `sources` | `Array<SourceRef>` | No (default `[]`) | Official source links rendered under **Official Sources**. |
| `supporting_excerpts` | `Array<ExcerptRef>` | No (default `[]`) | Short supporting passages rendered under **Supporting Excerpts**. |
| `related_scholarships` | `Array<{ id: string \| null, title: string }>` | No (default `[]`) | When `id` is present, frontend links to `/scholarships/{id}`. |
| `last_verified` | `string \| null` (ISO 8601) | No | Optional overall verification date. |
| `follow_up_suggestions` | `Array<string>` | No (default `[]`) | Rendered as clickable quick-reply buttons. |
| `is_mock` | `boolean` | No | Set only by frontend mock data (`true`) to display the `Preview / Mock` badge. Live backend should omit or return `false`. |

---

## 4. Source Reference & Excerpt Structures

### `SourceRef`

```json
{
  "title": "Official Scholarship Portal",
  "url": "https://example.gov.in/portal",
  "last_verified": "2026-12-01T00:00:00Z"
}
```

- `url` may be `null` if no verified official URL exists; frontend renders plain text instead of a dead link.

### `ExcerptRef`

```json
{
  "title": "Section Title",
  "excerpt": "Verbatim excerpt retrieved from the verified source.",
  "source_url": "https://example.gov.in/portal",
  "last_verified": "2026-12-01T00:00:00Z"
}
```

---

## 5. Personalized Recommendations API Contract

### `GET /api/v1/ai/recommendations`
Returns the student's current recommendations.

### `POST /api/v1/ai/recommendations/refresh`
Re-runs recommendation generation and returns the updated list using the same response shape.

#### Response Body (`200 OK`)

```json
{
  "generated_at": "2026-12-25T12:00:00Z",
  "refreshed": false,
  "disclaimer": "Recommendations assist discovery and do not guarantee final award approval.",
  "items": [
    {
      "scholarship_id": "675f1a2b3c4d5e6f7a8b9c0d",
      "title": "State Merit Undergraduate Grant",
      "provider": "Department of Higher Education",
      "amount": 50000,
      "application_deadline": "2027-01-31T23:59:59Z",
      "eligibility_status": "ELIGIBLE",
      "relevance_score": 0.91,
      "explanation": "Matches your state, undergraduate level, and family income criteria.",
      "official_url": "https://example.gov.in/scheme",
      "last_verified": "2026-12-01T00:00:00Z"
    }
  ]
}
```

#### Recommendation Item Fields

| Field | Type | Required | Notes |
| --- | --- | --- | --- |
| `scholarship_id` | `string \| null` | Yes | MongoDB scholarship ID. When non-null, enables **View Details** and **Save/Saved** actions. |
| `title` | `string` | Yes | Scholarship title. |
| `provider` | `string` | Yes | Provider or department name. |
| `amount` | `number \| null` | No | Displayed formatted as INR currency. |
| `application_deadline` | `string \| null` (ISO 8601) | No | Used with `getDeadlineStatus()` for Open / Closing Soon / Closed badge. |
| `eligibility_status` | `string` | Yes | Allowed values: `ELIGIBLE` (or `MATCHED`), `POTENTIALLY_ELIGIBLE`, `INCOMPLETE_PROFILE` (or `INCOMPLETE`), `NOT_ELIGIBLE` (or `UNMATCHED`). |
| `relevance_score` | `number \| null` | No | Either `0..1` (displayed as `91%`) or `0..100` (displayed as `91%`). **Automatically hidden by the UI when status is `NOT_ELIGIBLE`/`UNMATCHED`.** |
| `explanation` | `string \| null` | No | Plain-language reason referencing actual matching or missing criteria. |
| `official_url` | `string \| null` | No | Shown as **Official Source** external link only when provided. |
| `last_verified` | `string \| null` (ISO 8601) | No | Optional verification timestamp. |

### Eligibility Precedence Rule

AI relevance scores must **never** override mandatory rule-based eligibility checks from the backend eligibility engine:

- Missing student profile fields -> `INCOMPLETE_PROFILE` (never auto-reject).
- Failed mandatory criterion -> `NOT_ELIGIBLE` (never display as eligible; UI also hides `relevance_score`).
- Satisfied mandatory criteria with optional/unverified nuance -> `POTENTIALLY_ELIGIBLE`.
- All checked criteria satisfied -> `ELIGIBLE`.

---

## 6. Error Response Format

Matches standard FastAPI error responses handled by `getApiErrorMessage()` in `frontend/src/utils/format.js`:

```json
{
  "detail": "AI recommendation service is temporarily unavailable."
}
```

Recommended status codes:

- `401 Unauthorized` — missing/expired/invalid JWT (triggers single refresh attempt via Axios interceptor).
- `403 Forbidden` — authenticated user is not a `STUDENT`.
- `422 Unprocessable Entity` — invalid request body (e.g., empty `message` or unexpected fields).
- `500 Internal Server Error` — unexpected server error (no stack traces or secrets in production).
- `502 Bad Gateway` — AI provider returned an unexpected/invalid response.
- `503 Service Unavailable` — AI service disabled, unconfigured, or provider unreachable.
- `504 Gateway Timeout` — AI provider request timed out.

---

## 7. Live Backend Mode vs Development Mock Mode

Mock preview data is isolated in `frontend/src/api/aiMockData.js` and is strictly disabled in production (`import.meta.env.PROD`).

- **Default & Production:** `isAiMockMode()` returns `false`, so `aiApi.js` always calls the live FastAPI endpoints (`VITE_AI_USE_MOCK=false` in `frontend/.env` and `frontend/.env.example`).
- **Dev-only fallback testing:** Setting `VITE_AI_USE_MOCK=true` during local Vite development (`npm run dev`) enables `aiMockData.js` without modifying UI components. Production builds (`npm run build`) ignore mock mode and always hit the live API.
