# Architecture

## Context

```mermaid
flowchart LR
    admin([Who takes care<br>of the platform]) --> web[ARTA.Backoffice.WEB]
    web --> api[ARTA.Backoffice.API]
    admin -->|logs in| sso[ARTA.SSO]
    api -->|who is it?| sso
    api -->|admin key| credits[ARTA.Credits]
    api -->|admin key| flags[ARTA.Flags]
    api -->|admin key| billing[ARTA.Billing]
    api -->|admin key| sso
    api -->|admin key| gestao[ARTA.Gestao.API]
    apps[Each app] -->|its own key| credits
    apps -->|its own key| flags
    apps -->|its own key| billing
```

Apps never talk to the backoffice, and go on without it. If it stops, only changes wait.

## Parts

```mermaid
flowchart TB
    subgraph api [ARTA.Backoffice.API]
        protection[protection<br>size, limits, headers] --> entrypoints
        entrypoints[entrypoints<br>login, apps, people, companies,<br>flags, credits, billing, alerts] --> access[access<br>who is asking]
        access --> session[session]
        entrypoints --> sso_client[sso<br>OpenID Connect]
        entrypoints --> services[services<br>one client for all]
    end
    session --> redis[(Redis)]
    sso_client --> redis
    services --> others[Credits, Flags, Billing, SSO<br>and what only one app has]
```

There is no database. Redis has the logins, and everything else belongs to a service, so there are never two versions of the same thing.

## Login

```mermaid
sequenceDiagram
    actor P as Person
    participant W as Site
    participant A as API
    participant R as Redis
    participant S as ARTA.SSO
    P->>W: Continue with ARTA
    W->>A: GET /login
    A->>R: keeps state, nonce and PKCE for one hour
    A-->>P: goes to ARTA.SSO, with a cookie of this browser
    P->>S: logs in
    S-->>P: comes back with a code
    P->>A: GET /login/arta
    A->>R: takes the state, which works once
    A->>S: changes the code for a token, with the secret and PKCE
    A->>A: checks signature, issuer, audience, nonce and time
    alt the id is in ADMIN_IDS
        A->>R: starts the login
        A-->>P: cookie that scripts can't read
    else
        A-->>P: login page, with their id
    end
```

- The login ends after 30 minutes without use, and after 8 hours. A new one ends the one before.
- The API answers `/login/arta` with a page that opens the site, instead of a redirect. The form of ARTA.SSO may only end in the address of the API, and a redirect to the site would still be part of it.
- `ADMIN_IDS` is read in every request, so who leaves the list is out at once.
- Without Redis nobody gets in.

## A change

```mermaid
sequenceDiagram
    participant W as Site
    participant A as API
    participant C as ARTA.Credits
    W->>A: PUT /apps/gestao/credits/rules
    A->>A: login, origin, limits, format of every id
    A->>C: PUT /rules, admin key, X-PROJECT gestao, changed_by
    C->>C: checks the values, saves
    C-->>W: the new rules
```

Who made the change is written by the API, whatever the site sends. Credits keep the id of the ARTA account, and features keep the name, because each app shows it to its own admins.

A new key is shown once, and nobody can see it again. The service keeps only its fingerprint. When an app is created in two services and the second fails, the answer has the first key and says which one is missing.

## People, and opening an app as one of them

The accounts of every app are in ARTA.SSO. The companies of Gestao are in Gestao, which is asked with a key of its own (`services/own.py`). If it doesn't answer, the account can still be seen and changed. ARTA accounts, which open this backoffice, aren't of any app and never appear.

```mermaid
sequenceDiagram
    actor P as Who takes care of the platform
    participant W as Site
    participant A as API
    participant S as ARTA.SSO
    participant G as The app, in a new tab
    P->>W: opens as Maria, only to look, with a reason
    W->>A: POST /people/gestao/41/visits
    A->>A: the password was written in the last 15 minutes?
    A->>S: the same, and who asks
    S->>S: is it on for this app? writes the visit
    S-->>W: a code that works once, for a minute
    W-->>G: opens it, with the code after the #
    G->>S: changes the code for a login with a mark
```

The code never opens the backoffice, and the login of the visit never comes here. The app can be opened like this only when it is turned on in its logins, and turning it off ends the ones that are open.

## Production

```mermaid
flowchart LR
    branch[branch] -->|pull request, checks| dev --> release[release/x.y.z] -->|pull request, checks, preview| main
    main --> vercel[Vercel, São Paulo]
    main --> tag[tag and release]
```
