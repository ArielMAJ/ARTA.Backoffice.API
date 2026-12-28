# ARTA.Backoffice.API

The server of the backoffice of the ARTA projects: one place to register an app, give it keys, change its credits and limits, turn its features on and off, and see how much it uses. The site is [ARTA.Backoffice.WEB](https://github.com/ArielMAJ/ARTA.Backoffice.WEB).

It has no data of its own. It knows who is asking, and asks the services that every app uses:

| Service | What the backoffice changes there |
|---|---|
| [ARTA.SSO](https://github.com/ArielMAJ/ARTA.SSO) | apps and keys, the accounts of the people of each one, opening an app as one of them, how people log in, where they come back to, and if emails tell about new accounts and limits that were reached |
| [ARTA.Credits](https://github.com/ArielMAJ/ARTA.Credits) | apps and keys, prices, limits, and the credits of each owner |
| [ARTA.Billing](https://github.com/ArielMAJ/ARTA.Billing) | apps and keys, the plans with their prices and limits, coupons, and if anything is sold |
| [ARTA.Flags](https://github.com/ArielMAJ/ARTA.Flags) | apps and keys, and the features of each app |
| [ARTA.Gestao.API](https://github.com/ArielMAJ/ARTA.Gestao.API) | its companies, how its AI is doing, and what can be sent to the AI. Only with `GESTAO_ADMIN_KEY` |

How it works inside: [docs/architecture.md](docs/architecture.md).

## Start

```bash
cp .env.example .env   # and fill it in
make up                # http://localhost:3000/health
```

Without Docker: `make install` and `make run`, with a Redis. `make check` runs the tests, which need only Redis.

## Who gets in

People log in with their ARTA account, and only the ones in `ADMIN_IDS` get in. It has ids of accounts and never emails, because an email can pass to someone else. The login page shows the id of who isn't in the list yet.

Creating an app, its keys, what it sells, how people log in, changing an account and opening an app as someone ask for the password again in the ARTA account, which counts for 15 minutes.

## Settings

All of them, with what they do, are in [.env.example](.env.example).

## Release

Changes go to `dev` by pull request. A `release/x.y.z` branch goes to `main`, which is production, and its tag and release come out by themselves. The version is in `pyproject.toml` and `src/config/env.py`.
