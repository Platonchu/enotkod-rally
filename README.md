# EnotKOD Rally server

Standalone UDP server for the EnotKOD Rally homebrew game's own multiplayer protocol.
Requires Python 3; it has no third-party package dependencies.

## Run

```sh
python3 server.py --host 0.0.0.0 --port 27015
```

Allow inbound UDP traffic on port `27015` in the host firewall. Build the game client
with the server's public IP or hostname:

```sh
make clean all RACE_SERVER_HOST=YOUR_PUBLIC_HOST RACE_SERVER_PORT=27015
```

This is a prototype for a small private game server. It has no accounts, encryption,
or anti-cheat protection; do not use it for sensitive data or treat it as production
infrastructure.
