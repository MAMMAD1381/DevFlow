# DevFlow Roadmap

English-learning application focused on learning backend engineering through a
real, expandable project.

## Principles

- Learning and understanding take priority over fast shipping and monetization.
- Implement features incrementally. Do not implement every feature in a phase at once.
- Each feature follows a vertical slice: model → migration → database operations →
  service logic → API schema and route → tests → commit.
- Routes handle HTTP concerns; services handle business logic; database operations
  handle persistence.
- Use explicit configuration, migrations, automated tests, and consistent error handling.
- Introduce infrastructure when there is a concrete reason to understand and use it.
- Avoid unnecessary abstractions and microservices.
- Every completed feature should be understood, tested, and committed before moving
  to the next one.

## Definition of done

For each feature:

- [ ] Database changes have an Alembic migration, if needed.
- [ ] Input validation and expected error responses are implemented.
- [ ] Authentication and resource ownership are checked where relevant.
- [ ] Automated tests cover normal behavior and important failure cases.
- [ ] Ruff and the existing test suite pass.
- [ ] The implementation and its design decisions are understood.
- [ ] Changes are committed separately from unrelated work.

---

## Phase 0 — Foundation

### 0.1 Finish user management

- [x] Signup and login.
- [x] JWT authentication and protected current-user endpoint.
- [x] Test infrastructure and initial authentication tests.
- [x] Custom exceptions and exception handlers.
- [x] Finish updating the current user's profile.
- [x] Implement account deletion with correct handling of dependent records.
- [x] Consolidate current-user functionality around `/users/me`; avoid maintaining
      duplicate endpoints unnecessarily.

### 0.2 Configuration

- [x] Introduce centralized application settings.
- [x] Load database URLs and secrets from environment variables.
- [x] Add `.env.example` without real credentials.
- [x] Keep development and production configuration separate from application logic.
- [x] Ensure secrets are not committed to Git.

### 0.3 Database and migrations

- [x] Configure Alembic to discover all SQLAlchemy models through `Base.metadata`.
- [x] Generate and apply the initial migration.
- [x] Verify that a fresh database can be created entirely from migrations.
- [x] Understand the difference between a model change and a database migration.

### 0.4 Testing and automation

- [x] Add tests for duplicate usernames and emails.
- [x] Add tests for invalid credentials and protected endpoints.
- [x] Test invalid, expired, and missing access tokens.
- [x] Ensure database state is isolated between tests.
- [x] Fix the existing Ruff violations so `ruff check .` passes.
- [x] Add a GitHub Actions workflow that runs Ruff and pytest.
- [x] Understand the difference between unit tests and API integration tests.

**Exit criteria:** Authentication and user management work reliably, configuration is
externalized, and tests run automatically.

---

## Phase 1 — Vocabulary learning

Build the smallest useful learning feature first. Add improvements one at a time.

### 1.1 Basic vocabulary

- [x] Define the `Word` model: English word, meaning, example sentence, user ID,
      creation timestamp.
- [x] Create the corresponding migration.
- [x] Implement database operations for creating and retrieving words.
- [x] Add `POST /words` to create a word.
- [x] Add `GET /words` to list the current user's words.
- [x] Validate requests and return appropriate error responses.
- [x] Add tests for creation, listing, validation, and authentication.

### 1.2 Complete vocabulary CRUD

- [x] Add `GET /words/{word_id}`.
- [x] Add `PATCH /words/{word_id}`.
- [x] Add `DELETE /words/{word_id}`.
- [x] Ensure users cannot access or modify another user's words.
- [x] Add tests for missing words, invalid updates, and cross-user access.

### 1.3 Search and pagination

- [x] Add word search using a query parameter.
- [x] Add pagination using `limit` and `offset`.
- [x] Set reasonable maximum page sizes.
- [x] Add indexes only where the query patterns justify them.
- [x] Inspect generated SQL and understand how indexes affect queries.

### 1.4 Word review

- [x] Add a review endpoint, such as `POST /words/{word_id}/review`.
- [x] Define a clear review-rating scheme.
- [x] Store the review result and update the next review date.
- [x] Implement a simple spaced-repetition scheduling algorithm.
- [x] Add `GET /words/due` to retrieve words ready for review.
- [x] Test scheduling rules and boundary cases.

Keep vocabulary content separate from review logic where practical. Review history
may later become its own table for statistics and progress analysis.

**Exit criteria:** A learner can maintain a vocabulary list, search it, review words,
and retrieve words due for review.

---

## Phase 2 — Production foundation

Harden the working vocabulary application before introducing external AI services.

### 2.1 PostgreSQL and Docker

- [x] Set up PostgreSQL using Docker Compose.
- [x] Configure the application to connect through `DATABASE_URL`.
- [x] Apply all Alembic migrations to a fresh PostgreSQL database.
- [x] Verify that tests work against PostgreSQL.
- [x] Dev and tests run on SQLite for the fast local loop; production and a dedicated
      CI job run the same test suite against PostgreSQL. Both must stay green, and in
      Phase 2 we decide whether tests permanently move to PostgreSQL.

### 2.2 Production configuration and deployment

- [x] Create a production Docker image.
- [x] Configure secrets and environment variables outside the image.
- [ ] Deploy the API to a suitable server.
- [x] Configure a reverse proxy and HTTPS.
- [x] Add liveness and readiness health-check endpoints.
- [x] Verify that the application can restart without losing persistent database data.

### 2.3 Reliability and observability

- [ ] Add structured application logging.
- [ ] Include request identifiers to trace errors across requests.
- [ ] Handle unexpected errors without exposing internal details to clients.
- [ ] Add basic error monitoring.
- [ ] Configure and test database backups.
- [ ] Understand connection pooling and configure it appropriately.
- [ ] Add rate limiting to sensitive endpoints.
- [ ] Extend CI to test against PostgreSQL.

### 2.4 Security review

- [ ] Review authorization for every user-owned resource.
- [ ] Check password handling, token expiry, and secret management.
- [ ] Validate user input and request sizes.
- [ ] Verify that logs do not contain passwords, tokens, or other secrets.

**Exit criteria:** The core application is deployable, repeatable to set up, tested
against its production database engine, and observable when things go wrong.

---

## Phase 3 — AI-assisted word learning

Add AI as an extension of the existing vocabulary feature.

### 3.1 AI integration

- [ ] Select one AI provider and implement a minimal working integration.
- [ ] Store its API key in environment configuration.
- [ ] Keep external provider calls out of API route handlers.
- [ ] Create a focused AI service with typed inputs and outputs.
- [ ] Configure request timeouts and handle provider failures.
- [ ] Mock the AI provider in automated tests.

### 3.2 Word assistance

- [ ] Generate example sentences for a saved word.
- [ ] Explain word meanings at an appropriate learner level.
- [ ] Provide synonyms and usage distinctions.
- [ ] Offer additional examples on request.
- [ ] Validate that requests refer to words the current user may access.
- [ ] Store generated results only when persistence provides a clear benefit.

### 3.3 Ask questions about a word

- [ ] Add a question-and-answer endpoint scoped to a word.
- [ ] Supply relevant word information as context to the AI.
- [ ] Return the answer in a predictable response schema.
- [ ] Add tests for provider errors and invalid requests.
- [ ] Record basic AI request status, latency, and usage information.

### Engineering concepts

External API integration, provider boundaries, timeouts, failure handling, structured
outputs, mocking, observability, and responsible usage limits.

**Exit criteria:** A learner can request useful AI assistance for a word without
disrupting the normal vocabulary features when the AI provider is unavailable.

---

## Phase 4 — Text-based AI tutor

Expand from single-word questions into persistent learning conversations.

### 4.1 Conversation persistence

- [ ] Create `Conversation` and `Message` models.
- [ ] Define relationships between users, conversations, and messages.
- [ ] Add migrations and database constraints.
- [ ] Implement conversation creation and listing.
- [ ] Implement message retrieval with pagination.
- [ ] Ensure users can access only their own conversations.
- [ ] Add tests for ownership, ordering, and persistence.

### 4.2 Text tutor

- [ ] Add an endpoint to send a message to a conversation.
- [ ] Persist user messages and assistant responses.
- [ ] Handle provider failures without corrupting conversation history.
- [ ] Support grammar explanations and corrections.
- [ ] Add writing-practice mode.
- [ ] Add guided English conversation mode.
- [ ] Support feedback settings, such as immediate correction versus feedback after
      a response.
- [ ] Pass relevant learner and conversation context to the AI.

### 4.3 Longer conversations and streaming

- [ ] Control how much conversation history is sent to the model.
- [ ] Learn when to summarize older conversation messages.
- [ ] Add streaming responses using Server-Sent Events (SSE).
- [ ] Handle client disconnections and incomplete responses.
- [ ] Test streaming behavior and provider failures.
- [ ] Introduce prompt and response evaluations to detect regressions.

**Exit criteria:** Learners can hold persistent conversations with the tutor, receive
useful writing and grammar feedback, and use streaming without compromising message
history.

---

## Phase 5 — Speech and pronunciation

Implement this in separate, testable steps. Speech recognition, speech generation,
pronunciation assessment, and real-time conversation are different capabilities.

### 5.1 Speech recognition

- [ ] Accept short audio recordings.
- [ ] Validate file types, duration, and size.
- [ ] Integrate a speech-to-text provider.
- [ ] Return a transcript and provider status.
- [ ] Handle unsupported audio and provider errors.
- [ ] Define whether audio is retained and when it is deleted.

### 5.2 Spoken learning practice

- [ ] Feed transcripts into existing grammar-feedback logic.
- [ ] Compare a transcript against a target sentence where applicable.
- [ ] Add text-to-speech for words, examples, and tutor responses.
- [ ] Keep speech provider integration separate from tutoring logic.
- [ ] Test audio-processing failures and transcription edge cases.

### 5.3 Pronunciation feedback

- [ ] Integrate a provider that explicitly supports pronunciation assessment.
- [ ] Return pronunciation results separately from grammar feedback.
- [ ] Explain uncertainty instead of presenting inaccurate scores as facts.
- [ ] Evaluate results against a set of representative test recordings.

### 5.4 Longer-running audio processing — Optional, advanced

- [ ] Introduce a background job queue when audio processing is too long for a
      normal request.
- [ ] Run jobs in separate worker processes.
- [ ] Track job states: pending, running, succeeded, and failed.
- [ ] Add safe retry behavior and prevent duplicate processing.
- [ ] Store larger audio objects in object storage when needed.

### 5.5 Real-time voice tutor — Optional, advanced

- [ ] Design a voice-session lifecycle.
- [ ] Learn WebSockets or an appropriate real-time streaming transport.
- [ ] Coordinate incoming audio, transcription, AI responses, and audio playback.
- [ ] Handle interruptions, disconnects, and expired sessions.
- [ ] Measure response latency and reliability.

**Exit criteria:** Learners can practise speaking, receive transcripts and feedback,
hear generated speech, and (if 5.5 is pursued) hold voice conversations.

---

## Phase 6 — Review sessions and assessments

Extend the existing learning records instead of building a disconnected exam system.

### 6.1 Review dashboard

- [ ] Show vocabulary due for review.
- [ ] Show review history and accuracy.
- [ ] Identify words that are repeatedly answered incorrectly.
- [ ] Recommend what to review next.

### 6.2 Quiz sessions

- [ ] Define reusable exercise types and grading rules.
- [ ] Implement vocabulary recall and multiple-choice questions.
- [ ] Create quiz sessions with persisted attempts and answers.
- [ ] Calculate scores using deterministic rules wherever possible.
- [ ] Show results and explanations after completion.
- [ ] Add tests for scoring and incomplete attempts.

### 6.3 Broader assessments — Optional, advanced

- [ ] Add fill-in-the-blank and sentence-construction exercises.
- [ ] Add grammar-focused question sets.
- [ ] Add timed exams and randomized question selection.
- [ ] Add writing assessment with a defined rubric.
- [ ] Integrate speaking assessment with the Phase 5 speech features.
- [ ] Store assessment results so learner progress can be compared over time.

**Exit criteria:** The app can measure vocabulary and grammar performance, track
completed assessments, and direct learners toward areas that need improvement.

---

## Cross-cutting engineering topics

These concepts are introduced when the corresponding feature gives you a real reason
to learn them.

- **Database performance:** query plans, indexing, connection pooling, pagination,
  and transaction boundaries.
- **Security:** authentication, authorization, rate limiting, input validation,
  secret management, and data retention.
- **Testing:** unit tests, API integration tests, database integration tests, and
  provider mocks.
- **Background processing:** queues, workers, retry strategies, and idempotency.
- **Caching:** cache invalidation, expiration, and deciding what is worth caching.
- **Redis:** when rate limiting or caching outgrows a single process.
- **Observability:** structured logs, request tracing, metrics, and error monitoring.
- **Deployment:** Docker, reverse proxies, HTTPS, CI/CD, health checks, and backups.
- **AI engineering:** provider failures, latency, structured outputs, context
  management, evaluation, and usage tracking.
- **Maintainability:** migrations, typed interfaces, code organization,
  documentation, and meaningful commits.

## Working rules

- Do not start a phase merely because its predecessor has a heading marked complete;
  verify the actual exit criteria.
- Within a phase, implement one small slice at a time.
- A phase may contain optional or deferred features. Implement the ones that support
  the current learning goal first.
- Do not introduce a queue, cache, microservice, or abstraction without understanding
  the problem it solves.
- Revisit this roadmap when a design decision materially changes, and commit roadmap
  changes with the related implementation.
