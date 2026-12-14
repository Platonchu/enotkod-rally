# EnotKOD Rally server

Standalone UDP server for the EnotKOD Rally homebrew game's own multiplayer protocol.
Requires Python 3; it has no third-party package dependencies.

## Run

```sh
python3 server.py --host 0.0.0.0 --port 27015
```

Allow inbound UDP traffic on port `27015` in the host firewall. In the separate
`Switch-Racer` client project, rebuild the `.nro` with the server's public IP or hostname:

```sh
make clean all RACE_SERVER_HOST=YOUR_PUBLIC_HOST RACE_SERVER_PORT=27015
```

The lobby is open to anyone who can reach the server; it has no accounts or encryption.
The server bounds packet size, player count, per-IP players and input rate, but this is
still a small-game prototype, not DDoS protection or production infrastructure.

## Start after Linux login

The included user service starts the server after your desktop account logs in:

```sh
mkdir -p ~/.config/systemd/user
cp systemd/enotkod-rally.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now enotkod-rally.service
```

Check it with `systemctl --user status enotkod-rally.service`; stop it with
`systemctl --user disable --now enotkod-rally.service`. The unit file uses the
`~/Desktop/esp32/EnotRally-Server` path; edit it if you cloned this repository elsewhere.

The service listens on all computer network interfaces but does not change firewall or
router settings. For internet play, configure UDP port forwarding on your router and
allow UDP `27015` in the host firewall. Keep the server updated and stop it when not in use.
