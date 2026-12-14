#!/usr/bin/env python3
"""Standalone authoritative UDP server for EnotKOD Rally."""
import argparse
import asyncio
import time
from dataclasses import dataclass

MAX_PLAYERS = 8
MAX_PLAYERS_PER_IP = 4
FINISH_DISTANCE = 2500.0
HAZARD_INTERVAL = 300.0
TICK_SECONDS = 0.05
PLAYER_TIMEOUT = 15.0
MIN_PACKET_INTERVAL = 0.05
PACKET_BURST = 400.0
PACKETS_PER_SECOND = 200.0
SOLO_WAIT_SECONDS = 12.0
COUNTDOWN_SECONDS = 3.0
REMATCH_DELAY = 10.0
MAX_PACKET = 128


@dataclass
class Player:
    player_id: int
    address: tuple
    lane: int = 1
    throttle: int = 0
    distance: float = 0.0
    speed: float = 0.0
    crashes: int = 0
    last_seen: float = 0.0
    last_packet: float = 0.0


class RaceServer(asyncio.DatagramProtocol):
    def __init__(self):
        self.transport = None
        self.players = {}
        self.next_id = 1
        self.waiting_since = None
        self.countdown_at = None
        self.started = False
        self.winner_id = -1
        self.finished_at = None
        self.packet_tokens = PACKET_BURST
        self.packet_token_time = time.monotonic()

    def connection_made(self, transport):
        self.transport = transport
        print(f"Race server listening on {transport.get_extra_info('sockname')}")

    def datagram_received(self, data, address):
        if len(data) > MAX_PACKET:
            return
        try:
            message = data.decode("ascii").strip()
        except UnicodeDecodeError:
            return

        now = time.monotonic()
        elapsed = max(0.0, now - self.packet_token_time)
        self.packet_tokens = min(
            PACKET_BURST, self.packet_tokens + elapsed * PACKETS_PER_SECOND
        )
        self.packet_token_time = now
        if self.packet_tokens < 1.0:
            return
        self.packet_tokens -= 1.0

        player = self.players.get(address)
        if message == "HELLO":
            if player is None:
                ip_players = sum(
                    current.address[0] == address[0]
                    for current in self.players.values()
                )
                if (
                    len(self.players) >= MAX_PLAYERS
                    or ip_players >= MAX_PLAYERS_PER_IP
                ):
                    return
                player = Player(self.next_id, address, last_seen=now)
                self.next_id += 1
                self.players[address] = player
                if self.waiting_since is None:
                    self.waiting_since = now
                print(f"Racer {player.player_id} joined from {address[0]}")
            elif now - player.last_packet < MIN_PACKET_INTERVAL:
                return
            player.last_seen = now
            player.last_packet = now
            self.transport.sendto(f"WELCOME|{player.player_id}".encode("ascii"), address)
            return

        if player is None or now - player.last_packet < MIN_PACKET_INTERVAL:
            return

        parts = message.split()
        if len(parts) != 3 or parts[0] != "INPUT":
            return
        try:
            lane = int(parts[1])
            throttle = int(parts[2])
        except ValueError:
            return
        if lane not in (0, 1, 2) or throttle not in (-1, 0, 1):
            return
        player.last_packet = now
        player.last_seen = now
        player.lane = lane
        player.throttle = throttle

    def _expire_players(self, now):
        expired = [
            address for address, player in self.players.items()
            if now - player.last_seen > PLAYER_TIMEOUT
        ]
        for address in expired:
            player = self.players.pop(address)
            print(f"Racer {player.player_id} timed out")
        if not self.players:
            self.waiting_since = None
            self.countdown_at = None
            self.started = False
            self.winner_id = -1
            self.finished_at = None

    @staticmethod
    def _hazard_lane(gate):
        return (gate * 2 + 1) % 3

    def _advance_race(self, now):
        if self.winner_id >= 0:
            if self.finished_at is not None and now - self.finished_at >= REMATCH_DELAY:
                for player in self.players.values():
                    player.distance = 0.0
                    player.speed = 0.0
                    player.crashes = 0
                    player.throttle = 0
                self.started = False
                self.winner_id = -1
                self.finished_at = None
                self.countdown_at = None
                self.waiting_since = now
            return

        if self.waiting_since is None and self.players:
            self.waiting_since = now

        if not self.started and self.countdown_at is None:
            enough_players = len(self.players) >= 2
            solo_waited = (
                self.players
                and self.waiting_since is not None
                and now - self.waiting_since >= SOLO_WAIT_SECONDS
            )
            if enough_players or solo_waited:
                self.countdown_at = now + COUNTDOWN_SECONDS

        if self.countdown_at is not None and now >= self.countdown_at:
            self.started = True
            self.countdown_at = None

        if not self.started:
            return

        for player in self.players.values():
            old_distance = player.distance
            if player.throttle > 0:
                player.speed = min(150.0, player.speed + 75.0 * TICK_SECONDS)
            elif player.throttle < 0:
                player.speed = max(0.0, player.speed - 120.0 * TICK_SECONDS)
            else:
                player.speed = max(0.0, player.speed - 20.0 * TICK_SECONDS)

            new_distance = min(
                FINISH_DISTANCE, old_distance + player.speed * TICK_SECONDS
            )
            first_gate = int(old_distance // HAZARD_INTERVAL) + 1
            last_gate = int(new_distance // HAZARD_INTERVAL)
            for gate in range(first_gate, last_gate + 1):
                if player.lane == self._hazard_lane(gate):
                    player.crashes += 1
                    player.speed *= 0.4
                    break
            player.distance = new_distance

            if player.distance >= FINISH_DISTANCE:
                self.winner_id = player.player_id
                self.finished_at = now
                print(f"Racer {player.player_id} won")
                break

    def _send_states(self, now):
        if not self.players:
            return

        if self.winner_id >= 0:
            phase = "FINISHED"
            countdown = 0
        elif self.started:
            phase = "RACE"
            countdown = 0
        elif self.countdown_at is not None:
            phase = "COUNTDOWN"
            countdown = max(0, int(self.countdown_at - now + 0.999))
        else:
            phase = "WAIT"
            countdown = max(
                0, int(SOLO_WAIT_SECONDS - (now - self.waiting_since) + 0.999)
            ) if self.waiting_since is not None else 0

        racers = ";".join(
            f"{player.player_id},{player.lane},{int(player.distance)},"
            f"{int(player.speed)},{player.crashes}"
            for player in self.players.values()
        )
        packet = (
            f"STATE|{phase}|{countdown}|{self.winner_id}|{racers}"
        ).encode("ascii")
        for player in self.players.values():
            self.transport.sendto(packet, player.address)

    async def run(self):
        while True:
            now = time.monotonic()
            self._expire_players(now)
            self._advance_race(now)
            self._send_states(now)
            await asyncio.sleep(TICK_SECONDS)


async def main():
    parser = argparse.ArgumentParser(description="EnotKOD Rally UDP race server")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=27015)
    args = parser.parse_args()

    loop = asyncio.get_running_loop()
    transport, server = await loop.create_datagram_endpoint(
        RaceServer, local_addr=(args.host, args.port)
    )
    try:
        await server.run()
    finally:
        transport.close()


if __name__ == "__main__":
    asyncio.run(main())
