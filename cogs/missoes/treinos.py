"""Treinos com relógio persistente. Só se paga tempo já cumprido."""

import random
import time

import config
from game import GameError, normalize
from utils import profile_roles

from .regras import RACES, RULES, add_stats, check_time

TITLES = {"basico": "Básico", "pesado": "Pesado", "grupo": "Em grupo"}


def duration(mode, hours):
    return 600 if mode == "pesado" else hours * 3600


def training_info(row):
    if not row:
        return "Nenhum treino ativo."
    mode, channel, start, hours, _ = row
    return f"**{TITLES[mode]}** em <#{channel}> • concluir <t:{start + duration(mode, hours)}:R>"


async def train(db, member, channel, action, hours=1, *, now=None):
    now = int(time.time()) if now is None else now
    uid = member.id
    test = config.in_test_mode(db.id)
    roles = profile_roles(member)
    active = await db.training(uid)
    action = normalize(action)
    if action in ("cancelar", "concluir", "simular"):
        if not active:
            raise GameError("Você não tem treino ativo.")
        mode, place, start, hours, group = active
        if place != channel:
            raise GameError(f"Volte ao canal <#{place}>.")
        if action == "simular" and not test:
            raise GameError("A simulação só está disponível no canal ou no servidor de testes.")
        team = await db.training_team(group) if group else [uid]
        if action == "cancelar":
            for peer in team:
                await db.stop_training(peer)
                await db.record_activity(
                    peer, now, "treino", TITLES[mode], "Cancelado", "Sem recompensa."
                )
            return "Treino cancelado."
        if action != "simular" and now < start + duration(mode, hours):
            raise GameError(training_info(active))
        if mode == "grupo" and len(team) < 2:
            raise GameError("O treino em grupo exige ao menos duas pessoas.")
        lines = []
        for peer in team:
            target = member if peer == uid else member.guild.get_member(peer)
            if not target or not profile_roles(target) & RACES:
                raise GameError("Participante sem raça ou fora do servidor. Cancele o treino.")
            listed = profile_roles(target)
            player = await db.player(peer)
            data = await db.progress(peer)
            oni = config.ONI in listed
            gain = 10
            if mode == "pesado":
                gain = 20 if int(RULES["prodigy"]) in listed else 10
                data["pesado_ate"] = now + 16 * 3600
            elif mode == "basico":
                data["basico_ate"] = now + 12 * 3600
            else:
                gain = 20 * hours
            add_stats(player, oni, gain)
            text = f"+{gain}K nos atributos"
            if mode == "grupo":
                options = (
                    (("FamOniRoll", "Família Oni"), ("KekkiRoll", "Kekkijutsu"))
                    if oni
                    else (("FamRoll", "Família"), ("RespRoll", "Respiração"))
                )
                for _ in range(hours):
                    field, name = random.choice((*options, ("SentidoRoll", "Sentido")))
                    player[field] += 1
                    text += f" • +1 {name}"
            await db.save(peer, player)
            await db.save_progress(peer, data)
            await db.stop_training(peer)
            await db.record_activity(peer, now, "treino", TITLES[mode], "Concluído", text)
            lines.append(f"<@{peer}> • {text}")
        return "\n".join(lines)
    if action not in TITLES:
        raise GameError(
            "Use `!treino basico 1`, `!treino pesado`, `!treino grupo 1`, `concluir` ou `cancelar`."
        )
    if action == "grupo":
        raise GameError("Inicie um convite de grupo pelo comando `!treino grupo 1`.")
    if active:
        raise GameError(training_info(active))
    if not roles & RACES:
        raise GameError("Registre sua raça antes do treino.")
    if await db.panel_message("luta", uid) or await db.hunting(uid):
        raise GameError("Encerre o combate antes de treinar.")
    if not 1 <= hours <= 5 or (action == "pesado" and hours != 1):
        raise GameError("O básico dura de 1 a 5 horas. O pesado dura 10 minutos.")
    check_time(await db.progress(uid), action + "_ate", now, test)
    await db.conn.execute(
        "INSERT INTO treinos VALUES (?,?,?,?,?,NULL)",
        (await db.character(uid, create=True), action, channel, now, hours),
    )
    row = await db.training(uid)
    note = (
        "\nNão envie mensagens nem use outras ações durante 10 minutos."
        if action == "pesado"
        else ""
    )
    return training_info(row) + note + "\nUse `!treino concluir` ao terminar."


async def group_start(db, members, channel, hours, now=None):
    now = int(time.time()) if now is None else now
    if (
        not 2 <= len(members) <= 10
        or len({m.id for m in members}) != len(members)
        or not 1 <= hours <= 5
    ):
        raise GameError("Escolha de 2 a 10 participantes distintos e de 1 a 5 horas.")
    for m in members:
        if m.bot or m.guild.id != db.id or not profile_roles(m) & RACES:
            raise GameError("Todos precisam de uma raça e devem pertencer ao servidor.")
        if (
            await db.training(m.id)
            or await db.panel_message("luta", m.id)
            or await db.hunting(m.id)
        ):
            raise GameError("Um participante já está treinando ou em combate.")
    group = await db.character(members[0].id, create=True)
    for m in members:
        pid = await db.character(m.id, create=True)
        await db.conn.execute(
            "INSERT INTO treinos VALUES (?,?,?,?,?,?)", (pid, "grupo", channel, now, hours, group)
        )
    return (
        training_info(await db.training(members[0].id))
        + "\nDuelo amistoso • humanos usam espada de madeira. Ao final, use `!treino concluir`."
    )
