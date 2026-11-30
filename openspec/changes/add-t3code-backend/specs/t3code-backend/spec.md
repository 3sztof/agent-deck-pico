# Spec Delta

## Purpose

Follow T3 Code threads on the deck: status, activity and questions, read over T3 Code's MCP
endpoint with read-only access, without ever approving a permission request.

## ADDED Requirements

### Requirement: One screen per thread

The backend SHALL show each active T3 Code thread as a deck screen, grouped by project, with
the thread's title as its task, its agent and model, your last prompt and the agent's last
reply.

#### Scenario: Two threads in one project

- **WHEN** a project has a thread running Claude Code and one settled thread from Codex
- **THEN** the deck shows one screen per thread under the project's name, the first working,
  the second idle

### Requirement: Thread states

The backend SHALL map T3 Code's thread state to the deck's states: running is working, a
waiting approval or question is needs you, a completed turn not yet settled or seen is your
turn, a failed or stopped run is failed, a settled thread is idle.

#### Scenario: A turn finishes

- **WHEN** a thread's run completes
- **THEN** its screen shows "your turn" until the thread settles in T3 Code

### Requirement: Questions answered from the deck

The backend SHALL let the deck answer a pending question that has listed options, when T3
Code accepts that answer from this client; it SHALL send only the listed options.

#### Scenario: Question with options

- **WHEN** a thread asks "Which database?" with options Postgres and SQLite, and you pick
  SQLite on the deck
- **THEN** T3 Code receives the answer SQLite for that request id
- **AND** if T3 Code refuses the answer, the deck shows it failed and the question stays in T3 Code

### Requirement: No approvals from the deck

The backend SHALL NOT approve or deny permission requests. A waiting approval SHALL show as
"needs you" with a note to answer it in T3 Code.

#### Scenario: Waiting approval

- **WHEN** a thread waits for approval to run a command
- **THEN** its screen shows "needs you", the command, and "answer in T3 Code"
- **AND** the deck offers no allow or deny button for it

### Requirement: Read-only access

The backend SHALL sign in to T3 Code with the Read only access level and SHALL keep its token
out of logs and outside the repo.

#### Scenario: Token expired

- **WHEN** T3 Code's 30-day sign-in expires or is revoked
- **THEN** the menu says "T3 Code: sign in again" and the setup guide offers the sign-in
