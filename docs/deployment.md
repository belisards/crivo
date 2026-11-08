# Deployment and private accounts

The same MIT-licensed code serves a public landing page at `/` and an invite-only
shared workspace at `/app`. Neither user registration nor research data is public.
No deployment secret is committed. Invite/session tokens are random and stored
as SHA-256 digests. Passwords use scrypt with random per-account salts. Sessions
last 12 hours; cookies use HttpOnly, SameSite=Strict and Secure under HTTPS.

## Docker behind Traefik

The included Compose definition expects an existing external `web` network and
a Traefik proxy with `http`/`https` entrypoints and `letsencrypt` certificate
resolver. Set `COLMEIA_DOMAIN` to the intended hostname. Do not expose port 8765
on the host. The proxy must sanitize forwarded headers; its network is trusted.

```sh
COLMEIA_DOMAIN=colmeia.example.org docker compose up -d --build
```

The container runs as non-root with a read-only root filesystem. The named
`colmeia-data` volume holds SQLite accounts, sessions, invites and review data.
It starts empty, and rebuilds preserve it. Do not use `down -v` for updates.

## First administrator

Generate a one-time owner invitation via the server terminal. It expires in
24 hours and cannot be generated while an active owner or owner invite exists.
Capture output privately; do not put it in CI logs or Git:

```sh
umask 077
docker compose exec -T colmeia python -m colmeia --db /data/colmeia.sqlite bootstrap-owner > owner-invitation.json
```

Open `https://YOUR-DOMAIN/login#invite=TOKEN` with the returned token. Choose a
username and a password of at least 12 characters. Fragments are not sent to the
server in GET requests; the browser removes the fragment and submits the token
in the enrollment POST. Do not share this administrator invitation.

After signing in, **People & invitations / Pessoas e convites** lets the admin
create reviewer invitations, inspect members and revoke invites or accounts.
Copy links privately; Colmeia does not send email. Reviewer invites expire in
72 hours. Revocation immediately invalidates all that user's sessions. All
invited accounts can access every review in this single shared instance.

There is no password recovery email service or MFA in this release. For lost
administrator access, a server operator can deactivate the old admin and unused
admin invites in a backed-up database, then issue a new bootstrap invitation.
Never disable authentication on an internet-facing instance to regain access.

## Updates, backups and rollback

Run tests, deploy a reviewed commit, then `docker compose up -d --build`.
Before updates, create a consistent SQLite backup with Python's sqlite3 backup
API from `/data/colmeia.sqlite` to a private backup file in the data volume,
then copy that file to encrypted storage. File-copying a live SQLite database
without its journal is not a backup strategy. Retain the previous code commit
and image; rebuild that commit for rollback, preserving the data volume.
This release only adds tables to schema version 1.

## Security boundaries

No public signup. JSON-only writes, origin checks, host allowlist, no CORS,
short-lived sessions, authentication attempt limits and guarded exports. Built-in
limits are suitable for a small hosted research team, not a multi-tenant service.
The proxy and Docker host are trusted. Local mode intentionally has no login;
it binds to loopback. Remote binding fails unless private mode and an HTTPS
public URL are configured. User-supplied research text is rendered as text.
